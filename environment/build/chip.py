"""The processor of the task: what it does, clock by clock, and what a logic analyser sees of it.

Two units work side by side. The bus unit owns the pins: it fetches the bytes
that follow in the program into a queue, and carries out the reads and writes
of the execution unit. The execution unit takes instructions out of the queue.
Every bus cycle takes two clocks, so what happens when depends on both.

The tables at the top hold everything that could as well have been different.
dev/check_captures.py changes them one by one to show that the captures given
to the agent leave none of it open.
"""

from __future__ import annotations

import copy
from collections import deque

FLAGS = "CZNVHD"  # carry, zero, negative, overflow, half carry, last operation was a subtraction
F_BIT = {"C": 0, "I": 2, "D": 3, "H": 4, "V": 5, "Z": 6, "N": 7}  # bit 1 always reads as 1

BINARY = ["mov", "add", "adc", "sub", "sbc", "and", "or", "xor", "cmp", "bit", "st", "addm", "andm", "orm", "xch", "rsb"]
MODES = ["reg", "imm", "ptr", "inc", "dec", "disp", "abs", "page"]
UNARY = ["inc", "dec", "neg", "com", "shl", "shr", "sar", "rol", "ror", "rlc", "rrc", "swap", "clr", "tst", "daa", "exts"]
UNARY_MODES = ["reg", "ptr", "disp", "abs"]
CONDITIONS = ["ra", "rn", "cs", "cc", "eq", "ne", "mi", "pl", "vs", "vc", "ge", "lt", "gt", "le", "hi", "ls"]

RULES = {
    # the first byte of an instruction is stored xor one of these, chosen by bits 1 and 4 of its address
    "key": [0x21, 0x84, 0x5A, 0x0C],
    # what each operation does to the flags, in the order of FLAGS: * by the result, - nothing, 0 or 1
    "flags": {
        "mov": "-**---", "add": "*****0", "adc": "*****0", "sub": "*****1", "sbc": "*****1", "and": "-**0--",
        "or": "-**0--", "xor": "-**0--", "cmp": "*****1", "bit": "-**0--", "st": "------", "addm": "*****0",
        "andm": "-**0--", "orm": "-**0--", "xch": "------", "rsb": "*****1",
        "inc": "-***-0", "dec": "-***-1", "neg": "*****1", "com": "1**0--", "shl": "****--", "shr": "****--",
        "sar": "****--", "rol": "****--", "ror": "****--", "rlc": "****--", "rrc": "****--", "swap": "-**---",
        "clr": "0100--", "tst": "0**0--", "daa": "***---", "exts": "-**---", "mul": "**-0--", "div": "****--",
    },
    # clocks of the execution unit, on top of one for every byte it takes from the queue
    "clocks": {
        "decode": 1,  # every instruction
        "ptr": 2, "inc": 3, "dec": 3, "disp": 4, "abs": 2, "page": 1,  # to form an address
        "alu": 2,  # per byte of the operands
        "shift": 2,  # before the first bit; then one per bit and byte
        "daa": 4, "mul": 5, "div": 7, "branch": 3, "count": 2, "test": 3, "call": 2, "sp": 2, "copy": 3, "copy nothing": 0,
        "interrupt": 6, "reset": 5,
    },
    # bus unit
    "queue": 4,  # bytes
    "bus": 2,  # clocks per bus cycle
    "slow": 1,  # more for the peripherals in the short page
    "refresh": 96,  # clocks between two refresh cycles for dynamic memory
    "refresh_rows": 128,
    "page": 0x7F,  # high byte of a short address
    "vectors": {"reset": 0xFFFE, "nmi": 0xFFFC, "irq": 0xFFFA, "trap": 0xFF80},
    "low_first": True,  # words go over the bus low byte first
    "posted_writes": True,  # the execution unit does not wait for its writes
    "ei_delay": "INT1",  # which interrupts wait for the instruction after EI
    "wait_ends": "taken",  # by an interrupt that is taken, not by one that is masked
    "wait_least": 0,  # clocks that WAIT takes when the interrupt is there already
    "own_pointer": "loaded",  # what a load leaves in a pointer that it was also to move on
    "word_half_carry": 12,  # the half carry of a word comes out of this bit
    "shift_overflow": "sign xor carry",
    "sub_carry": "borrow",
    "div_carry": "quotient bit 0",
    "daa_after_subtraction": "flags",  # only half carry and carry count then, not the digits
    "copy_nothing": 0,  # bytes that are copied when the count is zero
}


def rules() -> dict:
    return copy.deepcopy(RULES)


def key(address: int, how: dict = RULES) -> int:
    """What the first byte of an instruction at an address is xored with."""
    return how["key"][address >> 1 & 1 | address >> 3 & 2]


class Chip:
    """Runs a memory image. `log` collects the bus cycles: (clock of the strobe, address, data, "R" or "W")."""

    def __init__(self, memory: bytes, irq=(), nmi=(), ram: int = 0x8000, how: dict | None = None):
        self.memory, self.ram, self.how = bytearray(memory), ram, how or RULES
        self.irq, self.nmi = [tuple(i) for i in irq], sorted(start for start, _ in nmi)
        self.r = [0] * 8
        self.sp = self.pc = 0
        self.flag = dict.fromkeys("CZNVHD", 0) | {"I": 1}
        self.log: list[tuple[int, int, int, str]] = []
        self.seen: set = set()  # what has been executed, for coverage
        self.started: list[tuple[int, int]] = []  # (clock, address) of every instruction, for the figure
        # bus unit
        self.queue: deque[int] = deque()
        self.fetch_at = 0
        self.fetching = False  # nothing is fetched before the first jump
        self.cycle = None  # the bus cycle under way: [kind, data, clock at which it is over, still wanted]
        self.to_read: int | None = None
        self.to_write: tuple[int, int] | None = None
        self.latch: int | None = None
        self.refresh_due, self.row = self.how["refresh"], 0

    def run(self, clocks: int) -> list[tuple[int, int, int, str]]:
        unit = self._execute()
        for self.clock in range(clocks):
            self._bus()
            next(unit)
        return self.log

    # --- bus unit -----------------------------------------------------------

    def _bus(self):
        """One clock of the bus unit: finish a cycle, start another.

        A refresh that is due comes first, then writes, then reads, then the queue.
        """
        if self.cycle and self.cycle[2] <= self.clock:
            kind, data, _, wanted = self.cycle
            self.cycle = None
            if kind == "fetch" and wanted:
                self.queue.append(data)
            elif kind == "read":
                self.latch = data
        if self.cycle:
            return
        if self.clock >= self.refresh_due:
            self.refresh_due += self.how["refresh"]
            row, self.row = self.row, (self.row + 1) % self.how["refresh_rows"]
            self._start("refresh", row, self.memory[row])
        elif self.to_write:
            address, data = self.to_write
            self.to_write = None
            if address < self.ram:
                self.memory[address] = data
            self._start("write", address, data)
        elif self.to_read is not None:
            address, self.to_read = self.to_read, None
            self._start("read", address, self.memory[address])
        elif self.fetching and len(self.queue) < self.how["queue"]:
            address, self.fetch_at = self.fetch_at, (self.fetch_at + 1) & 0xFFFF
            self._start("fetch", address, self.memory[address])

    def _start(self, kind: str, address: int, data: int):
        clocks = self.how["bus"] + (self.how["slow"] if address >> 8 == self.how["page"] else 0)
        self.cycle = [kind, data, self.clock + clocks, True]
        self.log.append((self.clock, address, data, "W" if kind == "write" else "R"))

    # --- execution unit: every yield is one clock ---------------------------

    def _wait(self, clocks: int):
        for _ in range(clocks):
            yield

    def _byte(self):
        """The next byte of the program."""
        while not self.queue:
            yield
        self.pc = (self.pc + 1) & 0xFFFF
        value = self.queue.popleft()
        yield
        return value

    def _jump(self, target: int):
        self.queue.clear()
        if self.cycle and self.cycle[0] == "fetch":
            self.cycle[3] = False
        self.pc = self.fetch_at = target & 0xFFFF
        self.fetching = True

    def _order(self, size: int):
        """Offsets of the bytes of an operand in the order they are moved, with their weight."""
        order = [(size - 1 - k, 8 * k) for k in range(size)]
        return order if self.how["low_first"] else order[::-1]

    def _load(self, address: int, size: int):
        value = 0
        for offset, weight in self._order(size):
            self.to_read, self.latch = (address + offset) & 0xFFFF, None
            yield
            while self.latch is None:
                yield
            value |= self.latch << weight
        return value

    def _store(self, address: int, value: int, size: int):
        for offset, weight in self._order(size):
            while self.to_write:
                yield
            self.to_write = (address + offset) & 0xFFFF, value >> weight & 0xFF
            yield
            if not self.how["posted_writes"]:
                while self.to_write or self.cycle and self.cycle[0] == "write":
                    yield

    def _push(self, value: int, size: int):
        self.sp = (self.sp - size) & 0xFFFF
        yield from self._store(self.sp, value, size)

    def _pop(self, size: int):
        value = yield from self._load(self.sp, size)
        self.sp = (self.sp + size) & 0xFFFF
        return value

    # --- registers and flags ------------------------------------------------

    def get(self, n: int, size: int) -> int:
        return self.r[n] if size == 1 else self.r[n & 6] << 8 | self.r[n | 1]

    def put(self, n: int, value: int, size: int):
        if size == 1:
            self.r[n] = value & 0xFF
        else:
            self.r[n & 6], self.r[n | 1] = value >> 8 & 0xFF, value & 0xFF

    @property
    def f(self) -> int:
        return 2 | sum(self.flag[name] << bit for name, bit in F_BIT.items())

    @f.setter
    def f(self, value: int):
        for name, bit in F_BIT.items():
            self.flag[name] = value >> bit & 1

    def _flags(self, operation: str, value: int, size: int, c=0, v=0, h=0, **given):
        found = {"C": c, "Z": value == 0, "N": value >> (8 * size - 1) & 1, "V": v, "H": h, "D": 0, **given}
        for name, rule in zip(FLAGS, self.how["flags"][operation]):
            if rule == "*":
                self.flag[name] = int(found[name])
            elif rule != "-":
                self.flag[name] = int(rule)

    # --- arithmetic ---------------------------------------------------------

    def _add(self, operation: str, a: int, b: int, size: int, carry: int = 0) -> int:
        bits, half = 8 * size, (1 << (4 if size == 1 else self.how["word_half_carry"])) - 1
        total = a + b + carry
        result = total & ((1 << bits) - 1)
        self._flags(operation, result, size, c=total >> bits, v=(a ^ result) & (b ^ result) & 1 << (bits - 1) != 0,
                    h=(a & half) + (b & half) + carry > half)
        return result

    def _sub(self, operation: str, a: int, b: int, size: int, borrow: int = 0) -> int:
        bits, half = 8 * size, (1 << (4 if size == 1 else self.how["word_half_carry"])) - 1
        result = (a - b - borrow) & ((1 << bits) - 1)
        c = a - b - borrow < 0
        self._flags(operation, result, size, c=c if self.how["sub_carry"] == "borrow" else not c,
                    v=(a ^ b) & (a ^ result) & 1 << (bits - 1) != 0, h=(a & half) - (b & half) - borrow < 0)
        return result

    def _carry_in(self, subtract: bool) -> int:
        c = self.flag["C"]
        return c if not subtract or self.how["sub_carry"] == "borrow" else 1 - c

    def _binary(self, operation: str, a: int, b: int, size: int) -> int:
        """Result of `a operation b`; a is the first operand in the instruction."""
        if operation in ("add", "addm"):
            return self._add(operation, a, b, size)
        if operation == "adc":
            return self._add(operation, a, b, size, self._carry_in(False))
        if operation in ("sub", "cmp"):
            return self._sub(operation, a, b, size)
        if operation == "sbc":
            return self._sub(operation, a, b, size, self._carry_in(True))
        if operation == "rsb":
            return self._sub(operation, b, a, size)
        result = {"mov": b, "and": a & b, "andm": a & b, "bit": a & b, "or": a | b, "orm": a | b, "xor": a ^ b}[operation]
        self._flags(operation, result, size)
        return result

    def _unary(self, operation: str, a: int, n: int, size: int) -> int:
        bits = 8 * size
        mask, top = (1 << bits) - 1, bits - 1
        if operation == "inc":
            return self._add("inc", a, n, size)
        if operation == "dec":
            return self._sub("dec", a, n, size)
        if operation == "neg":
            return self._sub("neg", 0, a, size)
        if operation in ("com", "swap", "clr", "tst", "exts"):
            half = bits // 2
            result = {"com": a ^ mask, "swap": (a << half | a >> half) & mask, "clr": 0, "tst": a,
                      "exts": (a & 0xFF ^ 0x80) - 0x80 & mask}[operation]
            self._flags(operation, result, size)
            return result
        if operation == "daa":
            c, low, fix = self.flag["C"], a & 0x0F, 0
            digits = {"flags": "", "low digit": "low", "high digit": "high"}[self.how["daa_after_subtraction"]]
            if self.flag["H"] or (not self.flag["D"] or digits == "low") and low > 9:
                fix += 0x06
            if c or (not self.flag["D"] or digits == "high") and a > 0x99:
                fix, c = fix + 0x60, 1
            result = (a - fix if self.flag["D"] else a + fix) & 0xFF
            self._flags(operation, result, size, c=c)
            return result
        c = self.flag["C"]
        for _ in range(n):
            if operation == "shl":
                c, a = a >> top, a << 1 & mask
            elif operation == "shr":
                c, a = a & 1, a >> 1
            elif operation == "sar":
                c, a = a & 1, a >> 1 | a & 1 << top
            elif operation == "rol":
                c, a = a >> top, a << 1 & mask | a >> top
            elif operation == "ror":
                c, a = a & 1, a >> 1 | (a & 1) << top
            elif operation == "rlc":
                c, a = a >> top, a << 1 & mask | c
            elif operation == "rrc":
                c, a = a & 1, a >> 1 | c << top
        v = {"sign xor carry": a >> top ^ c, "zero": 0}[self.how["shift_overflow"]]
        self._flags(operation, a, size, c=c, v=v)
        return a

    def _condition(self, n: int) -> bool:
        c, z, sign, v = (self.flag[k] for k in "CZNV")
        value = [1, c, z, sign, v, sign == v, not z and sign == v, not c and not z][n >> 1]
        return bool(value) != bool(n & 1)

    # --- instructions -------------------------------------------------------

    def _line(self, name: str) -> bool:
        if name == "irq":
            return any(a <= self.clock < b for a, b in self.irq)
        return bool(self.nmi) and self.nmi[0] <= self.clock

    def _interrupt(self, after_ei: bool = False) -> str | None:
        """The interrupt that is taken now, if any."""
        waits = self.how["ei_delay"] if after_ei else ""
        if self._line("nmi") and "INT2" not in waits:
            return "nmi"
        return "irq" if self._line("irq") and not self.flag["I"] and "INT1" not in waits else None

    def _enter(self, vector: int):
        yield from self._wait(self.how["clocks"]["interrupt"])
        yield from self._push(self.pc, 2)
        yield from self._push(self.f, 1)
        self.flag["I"] = 1
        self._jump((yield from self._load(vector, 2)))

    def _execute(self):
        yield from self._wait(self.how["clocks"]["reset"])
        self._jump((yield from self._load(self.how["vectors"]["reset"], 2)))
        after_ei = False
        while True:
            taken = self._interrupt(after_ei)
            if after_ei and self._line("nmi"):
                self.seen.add("INT2 during EI")
            if taken:
                if taken == "nmi":
                    while self.nmi and self.nmi[0] <= self.clock:
                        self.nmi.pop(0)
                self.seen.add(("interrupt", taken))
                yield from self._enter(self.how["vectors"][taken])
                after_ei = False
                continue
            self.started.append((self.clock, self.pc))
            op = key(self.pc, self.how)
            op ^= yield from self._byte()
            yield from self._wait(self.how["clocks"]["decode"])
            if op >= 0x80:
                yield from self._two_operands(BINARY[op >> 3 & 15], MODES[op & 7])
            elif op >= 0x40:
                yield from self._one_operand(UNARY[op >> 2 & 15], UNARY_MODES[op & 3])
            else:
                yield from self._other(op)
            after_ei = op == 0x33

    def _address(self, mode: str, pointer: int, size: int):
        """Effective address of a memory operand."""
        extra = []
        for _ in range({"disp": 1, "abs": 2, "page": 1}.get(mode, 0)):
            extra.append((yield from self._byte()))
        yield from self._wait(self.how["clocks"][mode])
        if mode == "abs":
            return extra[0] << 8 | extra[1]
        if mode == "page":
            return self.how["page"] << 8 | extra[0]
        base = self.get(2 * pointer, 2)
        if mode == "disp":
            return (base + (extra[0] ^ 0x80) - 0x80) & 0xFFFF
        if mode == "inc":
            self.put(2 * pointer, base + size, 2)
        elif mode == "dec":
            base = (base - size) & 0xFFFF
            self.put(2 * pointer, base, 2)
        return base

    def _alu(self, size: int):
        yield from self._wait(self.how["clocks"]["alu"] * size)

    def _two_operands(self, operation: str, mode: str):
        fields = yield from self._byte()
        reg, other, size = fields >> 5, fields >> 2 & 7, 1 + (fields & 1)
        self.seen.add((operation, mode, size))
        address = None
        if mode == "imm":
            operand = 0
            for _ in range(size):
                operand = operand << 8 | (yield from self._byte())
        elif mode == "reg":
            operand = self.get(other, size)
        else:
            address = yield from self._address(mode, other >> 1, size)
            operand = 0 if operation == "st" else (yield from self._load(address, size))
            own = mode in ("inc", "dec") and reg >> 1 == other >> 1
        mine = self.get(reg, size)
        if operation == "st":
            self._flags("st", mine, size)
            if address is not None:
                yield from self._store(address, mine, size)
            else:
                yield from self._alu(size)
                self.put(other, mine, size)
        elif operation == "xch":
            self._flags("xch", operand, size)
            yield from self._alu(size)
            self.put(reg, operand, size)
            if address is None:
                self.put(other, mine, size)
            else:
                yield from self._store(address, mine, size)
        elif operation in ("addm", "andm", "orm"):
            result = self._binary(operation, operand, mine, size)
            yield from self._alu(size)
            if address is None:
                self.put(other, result, size)
            else:
                yield from self._store(address, result, size)
        else:
            result = self._binary(operation, mine, operand, size)
            yield from self._alu(size)
            if operation not in ("cmp", "bit"):
                if address is not None and own:
                    self.seen.add("load into its own pointer")
                if address is None or not own or self.how["own_pointer"] == "loaded":
                    self.put(reg, result, size)

    def _one_operand(self, operation: str, mode: str):
        fields = yield from self._byte()
        reg, count, size = fields >> 5, (fields >> 2 & 7) + 1, 1 + (fields & 1)
        self.seen.add((operation, mode, size))
        address = None
        if mode == "reg":
            value = self.get(reg, size)
        else:
            count = 1
            address = yield from self._address(mode, fields >> 3 & 3, size)
            value = yield from self._load(address, size)
        result = self._unary(operation, value, count, size)
        if operation in ("shl", "shr", "sar", "rol", "ror", "rlc", "rrc"):
            yield from self._wait(self.how["clocks"]["shift"] + count * size)
        elif operation == "daa":
            self.seen.add((f"daa after {'a subtraction' if self.flag['D'] else 'an addition'}",
                           f"half carry {self.flag['H']}, carry {self.flag['C']}, digits {(value & 15 > 9) + 2 * (value > 0x99)}"))
            yield from self._wait(self.how["clocks"]["daa"])
        else:
            yield from self._alu(size)
        if operation == "tst":
            return
        if address is None:
            self.put(reg, result, size)
        else:
            yield from self._store(address, result, size)

    def _branch(self, taken: bool):
        """Takes the displacement and jumps, or not."""
        offset = yield from self._byte()
        if taken:
            yield from self._wait(self.how["clocks"]["branch"])
            self._jump(self.pc + (offset ^ 0x80) - 0x80)

    def _other(self, op: int):
        clocks = self.how["clocks"]
        self.seen.add(op)
        if op < 0x10:
            taken = self._condition(op)
            self.seen.add((CONDITIONS[op], taken))
            yield from self._branch(taken)
        elif op < 0x18:
            n = op & 7
            yield from self._wait(clocks["count"])
            self.put(n, self.r[n] - 1, 1)
            self.seen.add(("djnz", self.r[n] != 0))
            yield from self._branch(self.r[n] != 0)
        elif op < 0x1C:
            yield from self._push(self.get(2 * (op & 3), 2), 2)
        elif op < 0x20:
            self.put(2 * (op & 3), (yield from self._pop(2)), 2)
        elif op < 0x28:
            self.put(op & 7, (yield from self._byte()), 1)
        elif op < 0x2C:
            high = yield from self._byte()
            self.put(2 * (op & 3), high << 8 | (yield from self._byte()), 2)
        elif op < 0x30:
            fields = yield from self._byte()
            n, bit = fields >> 5, fields >> 2 & 7
            if op < 0x2E:  # bbs, bbc
                yield from self._wait(clocks["test"])
                taken = (self.r[n] >> bit & 1) != (op & 1)
                self.seen.add((op, taken))
                yield from self._branch(taken)
            else:  # bset, bclr
                yield from self._wait(clocks["test"])
                self.r[n] = self.r[n] | 1 << bit if op == 0x2E else self.r[n] & ~(1 << bit)
        elif op == 0x30:
            pass
        elif op in (0x31, 0x32):  # ret, reti
            if op == 0x32:
                self.f = yield from self._pop(1)
            self._jump((yield from self._pop(2)))
        elif op in (0x33, 0x34):  # ei, di
            self.flag["I"] = op & 1 ^ 1
        elif op == 0x35:  # pushf
            yield from self._push(self.f, 1)
        elif op == 0x36:  # popf
            self.f = yield from self._pop(1)
        elif op == 0x37:  # wait
            if found := self._interrupt():
                self.seen.add(("WAIT finds", found))
                yield from self._wait(self.how["wait_least"])
            while not self._interrupt() and not (self.how["wait_ends"] == "active" and self._line("irq")):
                if self._line("irq"):
                    self.seen.add("WAIT with INT1 masked")
                yield
        elif op in (0x38, 0x39):  # jmp, call
            high = yield from self._byte()
            target = high << 8 | (yield from self._byte())
            if op == 0x39:
                yield from self._wait(clocks["call"])
                yield from self._push(self.pc, 2)
            self._jump(target)
        elif op == 0x3A:  # jmp, call through a pointer
            fields = yield from self._byte()
            target = self.get(2 * (fields >> 3 & 3), 2)
            self.seen.add((op, fields & 1))
            if fields & 1:
                yield from self._wait(clocks["call"])
                yield from self._push(self.pc, 2)
            self._jump(target)
        elif op == 0x3B:  # stack pointer from or to a pointer
            fields = yield from self._byte()
            yield from self._wait(clocks["sp"])
            self.seen.add((op, fields & 1))
            if fields & 1:
                self.put(2 * (fields >> 3 & 3), self.sp, 2)
            else:
                self.sp = self.get(2 * (fields >> 3 & 3), 2)
        elif op == 0x3C:  # mul
            fields = yield from self._byte()
            pair, factor = fields >> 5, self.r[fields >> 2 & 7]
            yield from self._wait(clocks["mul"] + 8 + factor.bit_count())
            result = self.r[pair | 1] * factor
            self._flags("mul", result, 2, c=result > 0xFF)
            self.put(pair, result, 2)
        elif op == 0x3D:  # div
            fields = yield from self._byte()
            pair, divisor = fields >> 5, self.r[fields >> 2 & 7]
            value = self.get(pair, 2)
            yield from self._wait(clocks["div"])
            if value >> 8 >= divisor:
                self.flag["V"] = 1
                self.seen.add((op, "overflow"))
                return
            quotient, rest = divmod(value, divisor)
            yield from self._wait(16 + quotient.bit_count())
            self._flags("div", quotient, 1, c={"quotient bit 0": quotient & 1, "rest": rest != 0}[self.how["div_carry"]])
            self.put(pair, rest << 8 | quotient, 2)
        elif op == 0x3E:  # copy
            left = self.how["copy_nothing"] if not self.get(4, 2) else 0
            self.seen.add((op, "nothing" if not self.get(4, 2) else "bytes"))
            if not self.get(4, 2):
                yield from self._wait(clocks["copy nothing"])
            while self.get(4, 2) or left:
                left = 0
                value = yield from self._load(self.get(0, 2), 1)
                yield from self._store(self.get(2, 2), value, 1)
                yield from self._wait(clocks["copy"])
                self.put(0, self.get(0, 2) + 1, 2)
                self.put(2, self.get(2, 2) + 1, 2)
                self.put(4, self.get(4, 2) - 1, 2)
                if self.get(4, 2) and self._interrupt():
                    self.seen.add((op, "interrupted"))
                    self._jump(self.pc - 1)  # once more after the interrupt
                    return
        else:  # trap
            number = yield from self._byte()
            yield from self._enter(self.how["vectors"]["trap"] + 2 * number & 0xFFFF)

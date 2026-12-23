"""Does on the bus what the processor of the board does.

    python emulator.py CASE_DIR OUTPUT

What the captures show: an 8-bit processor with eight registers r0..r7, which
serve in pairs as four words or pointers (r0:r1 is w0, high byte first), a stack
pointer and six flags besides the interrupt mask. The first byte of every
instruction is scrambled with a key that depends on its address. The processor
has two halves. One owns the bus and reads ahead, up to four bytes; the other
executes. Both are timed here to the clock.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

KEY = (0x21, 0x84, 0x5A, 0x0C)  # by bits 1 and 4 of the address
AHEAD = 4  # bytes read ahead
REFRESH, ROWS = 96, 128  # a refresh cycle is due every 96 clocks; the row counts from 0 to 127
PERIPHERALS = 0x7F  # page of the short addresses; its bus cycles take 3 clocks, all others 2
ROM = 0x80  # first page that cannot be written

C, U, I, D, H, V, Z, N = (1 << k for k in range(8))  # flags as they are pushed; U is always 1


class Bus:
    """The half of the processor that owns the bus. Time runs only as far as the other half asks for."""

    def __init__(self, memory: bytes):
        self.memory = bytearray(memory)
        self.log: list[tuple[int, int, int, str]] = []
        self.free = 0  # clock from which the next bus cycle can start
        self.refresh, self.row = REFRESH, 0
        self.fetch: int | None = None  # address of the next byte to read ahead
        self.ahead: list[tuple[int, int]] = []  # (clock at which it is there, byte)
        self.write: tuple[int, int, int] | None = None  # (address, byte, clock of the request)
        self.read: tuple[int, int] | None = None  # (address, clock of the request)
        self.answer: tuple[int, int] | None = None  # (clock at which it is there, byte)

    def until(self, now: int):
        """Everything the bus does up to and including clock `now`. A request is seen one clock after it was made."""
        while self.free <= now:
            t = self.free
            if t >= self.refresh:
                self.refresh += REFRESH
                self._cycle(t, self.row, "R")
                self.row = (self.row + 1) % ROWS
            elif self.write and self.write[2] < t:
                address, value, _ = self.write
                self.write = None
                if address >> 8 < ROM:
                    self.memory[address] = value
                self._cycle(t, address, "W", value)
            elif self.read and self.read[1] < t:
                address, self.read = self.read[0], None
                self.answer = self._cycle(t, address, "R")
            elif self.fetch is not None and len(self.ahead) < AHEAD:
                self.ahead.append(self._cycle(t, self.fetch, "R"))
                self.fetch = self.fetch + 1 & 0xFFFF
            else:
                self.free += 1

    def _cycle(self, t: int, address: int, kind: str, value: int | None = None) -> tuple[int, int]:
        value = self.memory[address] if value is None else value
        self.log.append((t, address, value, kind))
        self.free = t + 2 + (address >> 8 == PERIPHERALS)
        return self.free, value

    def jump(self, target: int):
        self.ahead, self.fetch = [], target


class Processor:
    def __init__(self, memory: bytes, int1, int2):
        self.bus = Bus(memory)
        self.now = 0
        self.r = [0] * 8
        self.pc = self.sp = 0
        self.f = U | I
        self.int1 = int1
        self.edges = sorted(start for start, _ in int2)

    # --- time, program and memory -------------------------------------------

    def next_byte(self) -> int:
        while True:
            self.bus.until(self.now)
            if self.bus.ahead and self.bus.ahead[0][0] <= self.now:
                break
            self.now += 1
        self.now += 1
        self.pc = self.pc + 1 & 0xFFFF
        return self.bus.ahead.pop(0)[1]

    def next_word(self) -> int:
        return self.next_byte() << 8 | self.next_byte()

    def load(self, address: int, size: int) -> int:
        """Low byte first, whatever is loaded."""
        value = 0
        for k in range(size):
            self.bus.until(self.now)
            self.bus.read, self.bus.answer = (address + size - 1 - k & 0xFFFF, self.now), None
            self.now += 1
            self.bus.until(self.now)
            while not self.bus.answer or self.bus.answer[0] > self.now:
                self.now += 1
                self.bus.until(self.now)
            value |= self.bus.answer[1] << 8 * k
        return value

    def store(self, address: int, value: int, size: int):
        """Leaves the bytes with the bus and goes on, unless the byte before is still waiting there."""
        for k in range(size):
            self.bus.until(self.now)
            while self.bus.write:
                self.now += 1
                self.bus.until(self.now)
            self.bus.write = address + size - 1 - k & 0xFFFF, value >> 8 * k & 0xFF, self.now
            self.now += 1

    def push(self, value: int, size: int):
        self.sp = self.sp - size & 0xFFFF
        self.store(self.sp, value, size)

    def pop(self, size: int) -> int:
        value = self.load(self.sp, size)
        self.sp = self.sp + size & 0xFFFF
        return value

    def jump(self, target: int):
        self.bus.until(self.now)  # what has started by now is lost
        self.pc = target & 0xFFFF
        self.bus.jump(self.pc)

    # --- registers and flags ------------------------------------------------

    def get(self, n: int, size: int = 1) -> int:
        return self.r[n] if size == 1 else self.r[n & 6] << 8 | self.r[n | 1]

    def put(self, n: int, value: int, size: int = 1):
        if size == 1:
            self.r[n] = value & 0xFF
        else:
            self.r[n & 6], self.r[n | 1] = value >> 8 & 0xFF, value & 0xFF

    def flags(self, changed: int, value: int):
        self.f = self.f & ~changed | value & changed

    def nz(self, value: int, size: int) -> int:
        return (N if value >> 8 * size - 1 & 1 else 0) | (0 if value else Z)

    def add(self, a: int, b: int, carry: int, size: int, changed: int = C | Z | N | V | H | D) -> int:
        top, low = 1 << 8 * size - 1, 0xF if size == 1 else 0xFFF
        total = a + b + carry
        value = total & 2 * top - 1
        self.flags(changed, self.nz(value, size) | (C if total >= 2 * top else 0)
                   | (V if ~(a ^ b) & (a ^ value) & top else 0) | (H if (a & low) + (b & low) + carry > low else 0))
        return value

    def subtract(self, a: int, b: int, borrow: int, size: int, changed: int = C | Z | N | V | H | D) -> int:
        top, low = 1 << 8 * size - 1, 0xF if size == 1 else 0xFFF
        value = a - b - borrow & 2 * top - 1
        self.flags(changed, self.nz(value, size) | D | (C if a < b + borrow else 0)
                   | (V if (a ^ b) & (a ^ value) & top else 0) | (H if a & low < (b & low) + borrow else 0))
        return value

    def holds(self, condition: int) -> bool:
        c, z, n, v = (bool(self.f & k) for k in (C, Z, N, V))
        return (True, c, z, n, v, n == v, not z and n == v, not c and not z)[condition >> 1] != bool(condition & 1)

    # --- interrupts ---------------------------------------------------------

    def pending(self, after_ei: bool = False) -> int | None:
        """Vector of the interrupt that would be taken now. INT1 waits for the instruction after EI."""
        if self.edges and self.edges[0] <= self.now:
            return 0xFFFC
        if not self.f & I and not after_ei and any(a <= self.now < b for a, b in self.int1):
            return 0xFFFA
        return None

    def enter(self, vector: int):
        self.now += 6
        self.push(self.pc, 2)
        self.push(self.f, 1)
        self.f |= I
        self.jump(self.load(vector, 2))

    # --- instructions -------------------------------------------------------

    def run(self, clocks: int) -> list[tuple[int, int, int, str]]:
        self.end, self.now = clocks, 5
        self.jump(self.load(0xFFFE, 2))
        after_ei = False
        while self.now < clocks:
            vector = self.pending(after_ei)
            after_ei = False
            if vector is not None:
                while self.edges and self.edges[0] <= self.now and vector == 0xFFFC:
                    self.edges.pop(0)
                self.enter(vector)
                continue
            key = KEY[self.pc >> 1 & 1 | self.pc >> 3 & 2]
            op = self.next_byte() ^ key
            self.now += 1
            if op >= 0x80:
                self.two_operands(op >> 3 & 15, op & 7)
            elif op >= 0x40:
                self.one_operand(op >> 2 & 15, op & 3)
            else:
                self.other(op)
                after_ei = op == 0x33
        self.bus.until(clocks - 1)
        return [entry for entry in self.bus.log if entry[0] < clocks]

    def address(self, mode: int, pointer: int, size: int) -> int:
        """Modes: 2 [w], 3 [w]+, 4 -[w], 5 [w+d], 6 [absolute], 7 [short]"""
        if mode == 6:
            address = self.next_word()
            self.now += 2
            return address
        if mode == 7:
            address = PERIPHERALS << 8 | self.next_byte()
            self.now += 1
            return address
        if mode == 5:
            offset = (self.next_byte() ^ 0x80) - 0x80
            self.now += 4
            return self.get(2 * pointer, 2) + offset & 0xFFFF
        self.now += 2 if mode == 2 else 3
        address = self.get(2 * pointer, 2)
        if mode == 3:
            self.put(2 * pointer, address + size, 2)
        elif mode == 4:
            address = address - size & 0xFFFF
            self.put(2 * pointer, address, 2)
        return address

    def two_operands(self, operation: int, mode: int):
        """0 mov, add, adc, sub, sbc, and, or, xor, 8 cmp, bit, store, add to, 12 and to, or to, exchange, subtract from"""
        fields = self.next_byte()
        reg, other, size = fields >> 5, fields >> 2 & 7, 1 + (fields & 1)
        at = None
        if mode == 0:
            operand = self.get(other, size)
        elif mode == 1:
            operand = self.next_byte() if size == 1 else self.next_word()
        else:
            at = self.address(mode, other >> 1, size)
            operand = self.load(at, size) if operation != 10 else 0
        mine, carry = self.get(reg, size), self.f & C
        if operation == 10:
            result = mine
        elif operation == 14:
            self.put(reg, operand, size)
            result = mine
        elif operation in (1, 2, 11):
            result = self.add(mine, operand, carry if operation == 2 else 0, size)
        elif operation in (3, 4, 8):
            result = self.subtract(mine, operand, carry if operation == 4 else 0, size)
        elif operation == 15:
            result = self.subtract(operand, mine, 0, size)
        else:
            result = (operand if operation == 0 else mine | operand if operation in (6, 13) else
                      mine ^ operand if operation == 7 else mine & operand)
            self.flags(Z | N | (V if operation else 0), self.nz(result, size))
        if operation != 10 or at is None:
            self.now += 2 * size
        if operation in (10, 11, 12, 13, 14):
            if at is None:
                self.put(other, result, size)
            else:
                self.store(at, result, size)
        elif operation not in (8, 9):
            self.put(reg, result, size)

    def one_operand(self, operation: int, mode: int):
        """0 inc, dec, neg, com, 4 shl, shr, sar, rol, 8 ror, rlc, rrc, swap, 12 clr, tst, daa, exts"""
        fields = self.next_byte()
        reg, count, size = fields >> 5, (fields >> 2 & 7) + 1, 1 + (fields & 1)
        at = None
        if mode == 0:
            a = self.get(reg, size)
        else:
            count = 1
            at = self.address({1: 2, 2: 5, 3: 6}[mode], fields >> 3 & 3, size)
            a = self.load(at, size)
        bits = 8 * size
        full = (1 << bits) - 1
        if operation == 0:
            a = self.add(a, count, 0, size, Z | N | V | D)
        elif operation == 1:
            a = self.subtract(a, count, 0, size, Z | N | V | D)
        elif operation == 2:
            a = self.subtract(0, a, 0, size)
        elif operation == 3:
            a ^= full
            self.flags(C | Z | N | V, self.nz(a, size) | C)
        elif operation <= 10:
            self.now += 2 + count * size
            carry = self.f & C
            for _ in range(count):
                out = a >> bits - 1 if operation in (4, 7, 9) else a & 1
                into = {4: 0, 5: 0, 6: a >> bits - 1, 7: out, 8: out, 9: carry, 10: carry}[operation]
                a = (a << 1 | into) & full if operation in (4, 7, 9) else a >> 1 | into << bits - 1
                carry = out
            self.flags(C | Z | N | V, self.nz(a, size) | carry | (V if carry != a >> bits - 1 else 0))
        elif operation == 11:
            a = (a << bits // 2 | a >> bits // 2) & full
            self.flags(Z | N, self.nz(a, size))
        elif operation == 12:
            a = 0
            self.flags(C | Z | N | V, Z)
        elif operation == 13:
            self.flags(C | Z | N | V, self.nz(a, size))
        elif operation == 14:
            self.now += 4
            adding = not self.f & D
            fix = 6 if self.f & H or adding and a & 15 > 9 else 0
            carry = C if self.f & C or adding and a > 0x99 else 0
            fix += 0x60 if carry else 0
            a = a + (fix if adding else -fix) & 0xFF
            self.flags(C | Z | N, self.nz(a, 1) | carry)
        else:
            a = (a & 0xFF ^ 0x80) - 0x80 & full
            self.flags(Z | N, self.nz(a, size))
        if operation < 4 or operation in (11, 12, 13, 15):
            self.now += 2 * size
        if operation == 13:
            return
        if at is None:
            self.put(reg, a, size)
        else:
            self.store(at, a, size)

    def branch(self, taken: bool):
        offset = (self.next_byte() ^ 0x80) - 0x80
        if taken:
            self.now += 3
            self.jump(self.pc + offset)

    def other(self, op: int):
        n = op & 7
        if op < 0x10:
            self.branch(self.holds(op))
        elif op < 0x18:  # decrement and branch if not zero
            self.now += 2
            self.put(n, self.r[n] - 1)
            self.branch(self.r[n] != 0)
        elif op < 0x1C:
            self.push(self.get(2 * (op & 3), 2), 2)
        elif op < 0x20:
            self.put(2 * (op & 3), self.pop(2), 2)
        elif op < 0x28:
            self.put(n, self.next_byte())
        elif op < 0x2C:
            self.put(2 * (op & 3), self.next_word(), 2)
        elif op < 0x30:  # branch if a bit is set or clear, set or clear a bit
            fields = self.next_byte()
            reg, bit = fields >> 5, 1 << (fields >> 2 & 7)
            self.now += 3
            if op < 0x2E:
                self.branch(bool(self.r[reg] & bit) != bool(op & 1))
            else:
                self.r[reg] = self.r[reg] & ~bit | (0 if op & 1 else bit)
        elif op == 0x31:
            self.jump(self.pop(2))
        elif op == 0x32:
            self.f = self.pop(1) | U
            self.jump(self.pop(2))
        elif op == 0x33:
            self.f &= ~I
        elif op == 0x34:
            self.f |= I
        elif op == 0x35:
            self.push(self.f, 1)
        elif op == 0x36:
            self.f = self.pop(1) | U
        elif op == 0x37:  # wait for an interrupt
            while self.pending() is None and self.now < self.end:
                self.now += 1
        elif op in (0x38, 0x39, 0x3A):
            if op == 0x3A:
                fields = self.next_byte()
                target, call = self.get(fields >> 2 & 6, 2), fields & 1
            else:
                target, call = self.next_word(), op & 1
            if call:
                self.now += 2
                self.push(self.pc, 2)
            self.jump(target)
        elif op == 0x3B:
            fields = self.next_byte()
            self.now += 2
            if fields & 1:
                self.put(fields >> 2 & 6, self.sp, 2)
            else:
                self.sp = self.get(fields >> 2 & 6, 2)
        elif op == 0x3C:
            fields = self.next_byte()
            pair, factor = fields >> 5, self.r[fields >> 2 & 7]
            self.now += 13 + factor.bit_count()
            product = self.r[pair | 1] * factor
            self.flags(C | Z | V, (C if product > 0xFF else 0) | (0 if product else Z))
            self.put(pair, product, 2)
        elif op == 0x3D:
            fields = self.next_byte()
            pair, divisor = fields >> 5, self.r[fields >> 2 & 7]
            value = self.get(pair, 2)
            self.now += 7
            if value >> 8 >= divisor:
                self.f |= V
                return
            quotient, rest = divmod(value, divisor)
            self.now += 16 + quotient.bit_count()
            self.flags(C | Z | N | V, self.nz(quotient, 1) | quotient & C)
            self.put(pair, rest << 8 | quotient, 2)
        elif op == 0x3E:  # copy w2 bytes from [w0]+ to [w1]+
            while self.get(4, 2):
                self.store(self.get(2, 2), self.load(self.get(0, 2), 1), 1)
                self.now += 3
                for pointer, step in ((0, 1), (2, 1), (4, -1)):
                    self.put(pointer, self.get(pointer, 2) + step, 2)
                if self.get(4, 2) and self.pending() is not None:
                    self.jump(self.pc - 1)  # the rest after the interrupt
                    return
        elif op == 0x3F:
            number = self.next_byte()
            self.enter(0xFF80 + 2 * number & 0xFFFF)


def main():
    folder = Path(sys.argv[1])
    case = json.loads((folder / "case.json").read_text())
    log = Processor((folder / "memory.bin").read_bytes(), case["int1"], case["int2"]).run(case["clocks"])
    Path(sys.argv[2]).write_text("".join(f"{t} {address:04X} {value:02X} {kind}\n" for t, address, value, kind in log))


if __name__ == "__main__":
    main()

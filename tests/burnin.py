"""Writes random test programs, as a factory would burn in its boards with.

A program is an endless loop of small pieces: arithmetic on registers and
memory, counted loops, branches, subroutines, block copies, traps. Pointers stay
inside a data area of the RAM, and what is pushed is popped again.
"""

from __future__ import annotations

import itertools
import random

from chip import BINARY, CONDITIONS, MODES, UNARY, UNARY_MODES, Chip

DATA, SIZE = 0x2000, 0x1000
STACK = 0x7E00
TESTED = [(op, flag) for op in dict.fromkeys(BINARY + UNARY + ["mul", "div"]) if op != "daa" for flag in "ZNVC"]
TESTED += [("daa", k) for k in range(32)]  # after every way to set flags, for every kind of digits
BEFORE = [  # ways to set flags, and those that are set then
    (("ldi {}, #0", "cmp {}, #0"), "ZD"),
    (("ldi {}, #0", "sub {}, #0x10"), "CND"),
    (("ldi {}, #0x10", "sub {}, #1"), "HD"),
    (("ldi {}, #0", "sub {}, #1"), "CNHD"),
    (("ldi {}, #1", "add {}, #1"), ""),
    (("ldi {}, #0x80", "add {}, #0x80"), "CZV"),
    (("ldi {}, #0x7F", "add {}, #1"), "NVH"),
    (("ldi {}, #0xFF", "add {}, #1"), "CZH"),
]
DECIMAL = [(0x00, 0x35, 0x99), (0x0A, 0x3C, 0x8F), (0xA0, 0xC4, 0xF9), (0x9A, 0xAB, 0xEF)]  # which digits exceed 9
COUNTED = ("inc", "dec", "shl", "shr", "sar", "rol", "ror", "rlc", "rrc")
EVERY = [(op, mode) for op in BINARY for mode in MODES
         if mode not in ("reg", "imm") or op not in ("st", "addm", "andm", "orm") and (op, mode) != ("xch", "imm")]
EVERY += [(op, mode) for op in UNARY if op not in ("daa", "exts") for mode in UNARY_MODES]
EVERY += 12 * [("ldi", "")] + 5 * [("decimal", ""), ("exts", ""), ("mul", ""), ("div", ""), ("bit in register", "")] + [("nop", "")]


def dealt(what: str, cards: list, first: int):
    """All cards in one fixed random order, again and again, from the given one on. Programs with neighbouring seeds
    start where the one before has stopped, so a few of them together leave nothing out."""
    order = random.Random(what).sample(cards, len(cards))
    return itertools.islice(itertools.cycle(order), first % len(order), None)


class Writer:
    def __init__(self, seed: int, interrupts: bool = False, blocks: int = 110, tests: float = 0.5):
        self.rng = random.Random(f"burn-in {seed}")
        self.lines: list[str] = []
        self.labels = 0
        self.pointers: set[int] = set()  # registers that hold an address now
        self.kept: set[int] = set()  # and those that count a loop
        self.flag_tests = dealt("flags", TESTED, 42 * seed)
        self.instructions = dealt("instructions", EVERY, 140 * seed)
        self.conditions = dealt("conditions", CONDITIONS, 9 * seed)
        self.bit_tests = dealt("bit tests", ["bbs", "bbc"], seed)
        self.lengths = dealt("lengths of copies", [0, 38, 1, 21], 3 * seed)
        self.counters = dealt("counters", range(8), 2 * seed)
        self.interrupts, self.blocks, self.tests = interrupts, blocks, tests  # tests: share of pieces that show flags

    # --- small choices ------------------------------------------------------

    def label(self) -> str:
        self.labels += 1
        return f"L{self.labels}"

    def out(self, text: str):
        self.lines.append(text)

    def free(self, size: int) -> str:
        """A register that may be overwritten."""
        while True:
            n = self.rng.randrange(0, 8, size)
            if not {n, n + size - 1} & (self.pointers | self.kept):
                return f"r{n}" if size == 1 else f"w{n // 2}"

    def any(self, size: int) -> str:
        n = self.rng.randrange(0, 8, size)
        return f"r{n}" if size == 1 else f"w{n // 2}"

    def number(self, size: int) -> str:
        if self.rng.random() < 0.3:
            v = self.rng.choice([0, 1, 0x7F, 0x80, 0xFF] if size == 1 else [0, 1, 0xFF, 0x7FFF, 0x8000, 0xFFFF, 0x100])
        else:
            v = self.rng.randrange(256**size)
        return f"#0x{v:X}"

    def address(self) -> int:
        return DATA + self.rng.randrange(0x90, SIZE - 0x90)

    def memory(self, size: int, mode: str) -> str:
        """A memory operand; sets up a pointer first if it needs one."""
        if mode == "page":
            return f"<0x{self.rng.randrange(255):X}"
        ready = [n // 2 for n in self.pointers if not n & 1]
        room = [n for n in range(4) if not {2 * n, 2 * n + 1} & (self.pointers | self.kept)]
        if mode == "abs" or not ready and len(room) < 2:
            return f"[0x{self.address():X}]"
        if ready and (self.rng.random() < 0.7 or len(room) < 2):
            p = self.rng.choice(ready)
        else:
            p = self.rng.choice(room)
            self.out(f"ldi w{p}, #0x{self.address():X}")
            self.pointers |= {2 * p, 2 * p + 1}
        return {"disp": f"[w{p}{self.rng.randrange(-128, 128):+d}]", "ptr": f"[w{p}]", "inc": f"[w{p}]+", "dec": f"-[w{p}]"}[mode]

    # --- instructions -------------------------------------------------------

    def simple(self):
        """One instruction that computes something, and what it needs."""
        rng = self.rng
        op, mode = next(self.instructions)
        size = 1 + (rng.random() < 0.4)
        if op in UNARY and mode:
            if mode == "reg":
                count = f", #{rng.randrange(1, 9)}" if op in COUNTED else ""
                self.out(f"{op} {self.any(size) if op == 'tst' else self.free(size)}{count}")
            else:
                self.out(f"{op}.{'bw'[size - 1]} {self.memory(size, mode)}")
        elif op in BINARY:
            if mode == "reg":
                other = self.any(size) if op != "xch" else self.free(size)
            else:
                other = self.number(size) if mode == "imm" else self.memory(size, mode)
            if op in ("st", "addm", "andm", "orm"):
                self.out(f"{op} {other}, {self.any(size)}")
            else:
                self.out(f"{op} {self.any(size) if op in ('cmp', 'bit') else self.free(size)}, {other}")
        elif op == "ldi":
            self.out(f"ldi {self.free(size)}, {self.number(size)}")
        elif op == "decimal":
            r = self.free(1)
            self.out(f"{rng.choice(['add', 'adc', 'sub', 'sbc'])} {r}, {self.number(1) if rng.random() < 0.5 else self.any(1)}")
            self.out(f"daa {r}")
        elif op == "exts":
            self.out(f"exts {self.free(2)}")
        elif op == "mul":
            self.out(f"mul {self.free(2)}, {self.any(1)}")
        elif op == "div":
            pair = self.free(2)
            if rng.random() < 0.7:
                self.out(f"and {pair}, #0x{rng.choice([0xFFF, 0x3FFF, 0x7FF]):X}")
            self.out(f"div {pair}, {self.any(1)}")
        elif op == "bit in register":
            self.out(f"{rng.choice(['bset', 'bclr'])} {self.free(1)}, {rng.randrange(8)}")
        else:
            self.out("nop")

    def flags(self):
        """Shows the flags on the bus."""
        self.out("pushf")
        self.out("popf")

    def test(self):
        """One operation on numbers that make its flags interesting, after others have set them, and the flags."""
        rng = self.rng
        op, goal = next(self.flag_tests)
        size = 1 if op == "daa" else 2 if op in ("exts", "mul", "div") else 1 + (rng.random() < 0.35)
        edge = [0, 1, 0x0F, 0x10, 0x7F, 0x80, 0xFF] if size == 1 else [0, 1, 0xFF, 0x100, 0x0FFF, 0x7FFF, 0x8000, 0xFFFF]
        if op == "daa":
            before, edge = goal >> 2, DECIMAL[goal & 3]
        else:  # over the four flags, each flag has been set before the operation, and cleared
            before = {"Z": 4, "N": 5, "V": 3, "C": 6}[goal]
        for _ in range(80):  # numbers that raise the flag, if any do
            a, b = (rng.choice(edge) if op == "daa" or rng.random() < 0.7 else rng.randrange(256**size) for _ in range(2))
            if op == "daa" or self.outcome(op, a, b, size, BEFORE[before][1])[goal]:
                break
        self.pointers.clear()
        reg = self.free(size)
        taken = set(range(int(reg[1]) * size, int(reg[1]) * size + size))
        kept, self.kept = self.kept, self.kept | taken
        self.out(f"ldi {reg}, #0x{a:X}")
        other = self.free(1)
        for line in BEFORE[before][0]:
            self.out(line.format(other))
        self.kept = kept
        if op in ("mul", "div"):
            self.out(f"ldi {other}, #0x{b & 0xFF:X}")
            self.out(f"{op} {reg}, {other}")
        elif op in ("addm", "andm", "orm"):
            where = f"[0x{self.address():X}]"
            self.out(f"st {where}, {reg}")
            self.out(f"ldi {reg}, #0x{b:X}")
            self.out(f"{op} {where}, {reg}")
        elif op in ("xch", "st"):
            self.out(f"{op} {reg}, [0x{self.address():X}]" if op == "xch" else f"st [0x{self.address():X}], {reg}")
        elif op in BINARY and op not in UNARY:
            self.out(f"{op} {reg}, #0x{b:X}")
        else:
            self.out(f"{op} {reg}")
        self.flags()
        if rng.random() < 0.6:  # and in a branch
            end = self.label()
            self.out(f"b{next(self.conditions)} {end}")
            self.out(f"inc {self.free(1)}, #1")
            self.out(f"{end}:")

    def outcome(self, op: str, a: int, b: int, size: int, flags: str) -> dict:
        """The flags after an operation, given those that are set before."""
        chip = Chip(bytes(65536))
        chip.flag.update(dict.fromkeys(flags, 1))
        if op == "mul":
            return {"Z": not (a & 0xFF) * (b & 0xFF), "C": (a & 0xFF) * (b & 0xFF) > 0xFF, "N": 0, "V": 0}
        if op == "div":
            over = a >> 8 >= b & 0xFF
            q = 0 if over else a // (b & 0xFF)
            return {"Z": not over and not q, "N": q >> 7, "V": over, "C": q & 1}
        if op in UNARY:
            chip._unary(op, a, 1, size)
        elif op not in ("xch", "st"):
            chip._binary(op, a, b, size)
        return chip.flag

    def piece(self, depth: int = 0):
        rng = self.rng
        kind = rng.random()
        if rng.random() < self.tests:
            self.test()
        elif kind < 0.60 or depth > 2:
            for _ in range(rng.randrange(2, 6)):
                self.simple()
            if rng.random() < 0.35:
                self.flags()
        elif kind < 0.76:  # a branch over a few instructions
            end = self.label()
            if rng.random() < 0.6:
                self.out(f"b{next(self.conditions)} {end}")
            else:
                self.out(f"{next(self.bit_tests)} {self.any(1)}, {rng.randrange(8)}, {end}")
            before = set(self.pointers)
            for _ in range(rng.randrange(1, 4)):
                self.simple()
            self.pointers &= before  # not set up if the branch was taken
            self.out(f"{end}:")
        elif kind < 0.83 and not self.kept:  # a counted loop
            n = next(self.counters)
            self.pointers -= {n & 6, n | 1}
            self.kept |= {n}
            top = self.label()
            self.out(f"ldi r{n}, #{rng.randrange(2, 7)}")
            self.pointers.clear()
            self.out(f"{top}:")
            for _ in range(rng.randrange(1, 3)):
                self.piece(depth + 2)
            self.out(f"djnz r{n}, {top}")
            self.kept.clear()
        elif kind < 0.87 and not self.kept:
            self.out(f"call {self.subroutine()}")
            self.pointers.clear()
        elif kind < 0.89:  # save registers, use them, restore them
            saved = rng.sample(range(4), rng.randrange(1, 4))
            self.out("; ")
            for p in saved:
                self.out(f"push w{p}")
            before = set(self.pointers)
            self.pointers.clear()
            kept, self.kept = self.kept, self.kept | {n for p in range(4) if p not in saved for n in (2 * p, 2 * p + 1)}
            if len(saved) > 1:
                for _ in range(rng.randrange(1, 4)):
                    self.simple()
            self.pointers, self.kept = before, kept
            for p in reversed(saved):
                self.out(f"pop w{p}")
        elif kind < 0.94 and not self.kept:
            self.pointers.clear()
            self.out(f"ldi w0, #0x{self.address():X}")
            self.out(f"ldi w1, #0x{self.address():X}")
            self.out(f"ldi w2, #{next(self.lengths)}")
            self.out("copy")
            self.out(f"{rng.choice(['rol', 'ror', 'shl', 'sar'])} {self.free(2)}, #8")  # long enough to show when it began
        elif kind < 0.955 and not self.kept:  # a load that changes the pointer it uses
            p = rng.randrange(4)
            self.pointers -= {2 * p, 2 * p + 1}
            self.out(f"ldi w{p}, #0x{self.address():X}")
            self.out(f"mov w{p}, {rng.choice([f'[w{p}]+', f'-[w{p}]'])}")
            self.out(f"st [0x{self.address():X}], w{p}")
        elif kind < 0.965:
            self.out(f"trap #{rng.randrange(8)}")
        elif kind < 0.98:  # what lies on the stack
            saved, p = rng.sample(range(4), 2)
            if not {2 * p, 2 * p + 1} & self.kept:
                self.pointers -= {2 * p, 2 * p + 1}
                self.out(f"push w{saved}")
                self.out(f"rdsp w{p}")
                self.out(rng.choice([f"add w{p}, [w{p}]", f"xor r{2 * p}, [w{p}+1]", f"inc.w [w{p}]", f"st [0x{self.address():X}], w{p}"]))
                self.out(f"rdsp w{p}")
                self.out(f"inc w{p}, #2")
                self.out(f"ldsp w{p}")
        elif not self.kept:  # through a pointer
            p = rng.randrange(4)
            self.pointers -= {2 * p, 2 * p + 1}
            if rng.random() < 0.5:
                target = self.label()
                self.out(f"ldi w{p}, #{target}")
                self.out(f"jmp [w{p}]")
                self.out(f".byte {', '.join(str(rng.randrange(256)) for _ in range(rng.randrange(1, 6)))}")
                self.out(f"{target}:")
            else:
                self.out(f"ldi w{p}, #{self.subroutine()}")
                self.out(f"call [w{p}]")
                self.pointers.clear()

    def subroutine(self) -> str:
        return f"sub{self.rng.randrange(6)}"

    # --- the whole program --------------------------------------------------

    def program(self) -> str:
        rng = self.rng
        self.out("start:")
        for what in ("push w0", "push w1", "push w2", "push w3", "pushf"):  # what a reset leaves
            self.out(what)
        self.out(f"ldi w3, #0x{STACK:X}")
        self.out("ldsp w3")
        for n in range(4):
            self.out(f"ldi w{n}, {self.number(2)}")
        if self.interrupts:
            self.out("ei")
        self.out("again:")
        for _ in range(self.blocks):
            self.piece()
            if self.interrupts and rng.random() < 0.15:  # interrupts wait for a while, or the program waits for one
                self.out("di")
                for _ in range(rng.randrange(0, 4)):
                    self.simple()
                if rng.random() < 0.2:
                    self.out("wait")  # for INT2, the only one that can come now
                self.out("ei")
                if rng.random() < 0.15:
                    self.out("wait")
        if self.interrupts:
            self.out("ei")
        self.out("jmp again")
        subroutines = rng.sample(range(6), 6)
        for k in subroutines:
            self.pointers.clear()
            self.out(f"sub{k}:")
            self.kept = {rng.randrange(8)}
            for _ in range(rng.randrange(2, 6)):
                self.simple()
            self.kept = set()
            self.out("ret")
        for k in range(8):
            self.pointers.clear()
            self.out(f"trap{k}:")
            for n in range(4):
                self.out(f"push w{n}")
            for _ in range(rng.randrange(1, 4)):
                self.simple()
            for n in reversed(range(4)):
                self.out(f"pop w{n}")
            self.out("reti")
        for name in ("irq", "nmi"):
            self.pointers.clear()
            self.out(f"{name}:")
            used = rng.sample(range(4), rng.randrange(1, 4))
            for n in used:
                self.out(f"push w{n}")
            self.kept = {n for p in range(4) if p not in used for n in (2 * p, 2 * p + 1)}
            for _ in range(rng.randrange(1, 4) if len(used) > 1 else 0):
                self.simple()
            self.kept = set()
            self.out(f"inc.w [0x{DATA + (0 if name == 'irq' else 2):X}]")
            for n in reversed(used):
                self.out(f"pop w{n}")
            self.out("reti")
        self.out(".org 0xFF80")
        self.out(".word " + ", ".join(f"trap{k}" for k in range(8)))
        self.out(".org 0xFFFA")
        self.out(".word irq, nmi, start")
        return "\n".join(self.lines)


def random_ram(seed: int, memory: bytes) -> bytes:
    """The RAM as it happens to be at power-on."""
    noise = random.Random(f"ram {seed}").randbytes(0x8000)
    return noise + memory[0x8000:]

"""A small assembler for the processor in chip.py: text in, 64 KB memory image out.

    label:  mnemonic operands        ; comment

Operands: r0..r7 (bytes), w0..w3 (words, w0 = r0:r1), #expression, [w1], [w1]+, -[w1], [w1+expression],
[expression], <expression (short address). Operations on memory alone take .b or .w. Directives: .org, .byte,
.word, .ascii, .space, name = expression.
"""

from __future__ import annotations

import re

from chip import BINARY, CONDITIONS, MODES, UNARY, UNARY_MODES, key

ONE_BYTE = {"nop": 0x30, "ret": 0x31, "reti": 0x32, "ei": 0x33, "di": 0x34, "pushf": 0x35, "popf": 0x36, "wait": 0x37,
            "copy": 0x3E}


def _operands(text: str) -> list[str]:
    parts, depth, now = [], 0, ""
    for ch in text:
        depth += (ch in "[(") - (ch in "])")
        if ch == "," and not depth:
            parts.append(now.strip())
            now = ""
        else:
            now += ch
    return parts + [now.strip()] if now.strip() else parts


class Assembler:
    def __init__(self):
        self.names: dict[str, int] = {}
        self.memory = bytearray(65536)
        self.used: set[int] = set()

    def value(self, text: str) -> int:
        try:
            return int(eval(text, {"__builtins__": {}, "ord": ord, "hi": lambda x: x >> 8 & 255, "lo": lambda x: x & 255},
                            {**self.names, "here": self.at}))
        except NameError:
            if self.last:
                raise
            return 0x100

    def assemble(self, source: str) -> bytes:
        for self.last in (False, True):
            self.at = 0x8000
            for number, line in enumerate(source.splitlines(), 1):
                try:
                    self._line(line.split(";")[0].strip())
                except Exception as e:
                    raise ValueError(f"line {number}: {line.strip()!r}: {e!r}") from e
        return bytes(self.memory)

    def _line(self, line: str):
        while m := re.match(r"(\w+):\s*", line):
            self.names[m[1]] = self.at
            line = line[m.end():]
        if m := re.fullmatch(r"(\w+)\s*=\s*(.+)", line):
            self.names[m[1]] = self.value(m[2])
        elif line:
            mnemonic, _, rest = line.partition(" ")
            if mnemonic[0] == ".":
                code = self._directive(mnemonic, rest.strip())
            else:
                code = self.encode(mnemonic, _operands(rest))
                code[0] ^= key(self.at)
            for b in code:
                if self.last and self.at in self.used:
                    raise ValueError(f"address {self.at:04X} is used twice")
                if self.last:
                    self.used.add(self.at)
                self.memory[self.at] = b & 255
                self.at += 1

    def _directive(self, name: str, rest: str) -> list[int]:
        if name == ".org":
            self.at = self.value(rest)
            return []
        if name == ".space":
            self.at += self.value(rest)
            return []
        if name == ".ascii":
            return list(eval(rest).encode())
        values = [self.value(x) for x in _operands(rest)]
        return values if name == ".byte" else [b for v in values for b in (v >> 8, v)]

    # --- instructions -------------------------------------------------------

    def _relative(self, text: str, length: int) -> int:
        offset = self.value(text) - (self.at + length)
        if self.last and not -128 <= offset <= 127:
            raise ValueError(f"branch too far: {offset}")
        return offset & 255

    def _memory(self, text: str) -> tuple[str, int, list[int]] | None:
        """(mode, pointer, extra bytes) of a memory operand."""
        if text.startswith("<"):
            return "page", 0, [self.value(text[1:]) & 255]
        m = re.fullmatch(r"(-?)\[(.+)\](\+?)", text)
        if not m:
            return None
        p = re.fullmatch(r"w([0-3])(?:\s*([+-].+))?", m[2])
        if not p:
            address = self.value(m[2])
            return "abs", 0, [address >> 8 & 255, address & 255]
        if p[2]:
            offset = self.value(p[2])
            if self.last and not -128 <= offset <= 127:
                raise ValueError(f"offset too large: {offset}")
            return "disp", int(p[1]), [offset & 255]
        return ("dec" if m[1] else "inc" if m[3] else "ptr"), int(p[1]), []

    @staticmethod
    def _register(text: str) -> tuple[int, int] | None:
        """(number, size)"""
        m = re.fullmatch(r"r([0-7])|w([0-3])", text)
        return m and ((int(m[1]), 1) if m[1] else (2 * int(m[2]), 2))

    def encode(self, name: str, args: list[str]) -> list[int]:
        name, _, suffix = name.partition(".")
        if name in ONE_BYTE and not args:
            return [ONE_BYTE[name]]
        if name[0] == "b" and name[1:] in CONDITIONS:
            return [CONDITIONS.index(name[1:]), self._relative(args[0], 2)]
        reg = self._register(args[0]) if args else None
        if name == "djnz":
            return [0x10 | reg[0], self._relative(args[1], 2)]
        if name in ("push", "pop"):
            return [(0x18 if name == "push" else 0x1C) | reg[0] >> 1]
        if name == "ldi":
            v = self.value(args[1].lstrip("#"))
            return [0x20 | reg[0], v & 255] if reg[1] == 1 else [0x28 | reg[0] >> 1, v >> 8 & 255, v & 255]
        if name in ("bbs", "bbc"):
            return [0x2C + (name == "bbc"), reg[0] << 5 | self.value(args[1]) << 2, self._relative(args[2], 3)]
        if name in ("bset", "bclr"):
            return [0x2E + (name == "bclr"), reg[0] << 5 | self.value(args[1]) << 2]
        if name in ("jmp", "call"):
            if m := re.fullmatch(r"\[w([0-3])\]", args[0]):
                return [0x3A, int(m[1]) << 3 | (name == "call")]
            v = self.value(args[0])
            return [0x38 + (name == "call"), v >> 8 & 255, v & 255]
        if name == "ldsp":
            return [0x3B, reg[0] << 2]
        if name == "rdsp":
            return [0x3B, reg[0] << 2 | 1]
        if name in ("mul", "div"):
            return [0x3C + (name == "div"), reg[0] << 5 | self._register(args[1])[0] << 2]
        if name == "trap":
            return [0x3F, self.value(args[0].lstrip("#"))]
        if name in UNARY:
            count = self.value(args[1].lstrip("#")) - 1 if len(args) > 1 else 0
            op = 0x40 | UNARY.index(name) << 2
            if reg:
                return [op, reg[0] << 5 | count << 2 | reg[1] - 1]
            mode, pointer, extra = self._memory(args[0])
            return [op | UNARY_MODES.index(mode), pointer << 3 | (suffix == "w")] + extra
        # two operands
        op = 0x80 | BINARY.index(name) << 3
        first, second = args
        if name in ("st", "addm", "andm", "orm"):  # memory comes first
            first, second = second, first
        mine, size = self._register(first)
        if other := self._register(second):
            return [op, mine << 5 | other[0] << 2 | size - 1]
        if second.startswith("#"):
            v = self.value(second[1:])
            return [op | 1, mine << 5 | size - 1] + ([v & 255] if size == 1 else [v >> 8 & 255, v & 255])
        mode, pointer, extra = self._memory(second)
        return [op | MODES.index(mode), mine << 5 | pointer << 3 | size - 1] + extra


def assemble(source: str) -> bytes:
    return Assembler().assemble(source)

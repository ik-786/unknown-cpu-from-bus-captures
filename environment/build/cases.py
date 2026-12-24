"""Programs for the board: what is in its memory at reset, and when its interrupt inputs are active."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

from asm import assemble
from burnin import Writer
from chip import Chip

HERE = Path(__file__).resolve().parent
CLOCKS = 30000


@dataclass(frozen=True)
class Case:
    name: str
    program: str | int  # a file in programs/, or the seed of a burn-in program
    int1: tuple[int, tuple[int, int]] | None = None  # mean clocks between two pulses, range of their length
    int2: tuple[int, tuple[int, int]] | None = None
    clocks: int = CLOCKS
    more1: tuple[int, ...] = ()  # clocks of further pulses on INT1
    more2: tuple[int, ...] = ()  # and on INT2

    def pulses(self, name: str) -> list[list[int]]:
        given = getattr(self, name)
        more = [[t, t + 60] for t in self.more1] if name == "int1" else [[t, t + 8] for t in self.more2]
        if not given:
            return more
        every, length = given
        rng = random.Random(f"{self.name} {self.program} {name}")
        out, t = [], 200
        while True:
            t += rng.randrange(every // 4, 2 * every - every // 4)
            if t >= self.clocks:
                return sorted(out + more)
            out.append([t, t + rng.randrange(*length)])
            t = out[-1][1]

    def memory(self) -> bytes:
        """All 64 KB at reset. What the RAM holds at power-on is random."""
        if isinstance(self.program, int):
            source = Writer(self.program, interrupts=bool(self.int1)).program()
        else:
            source = (HERE / "programs" / f"{self.program}.s").read_text()
        return random.Random(f"RAM {self.program}").randbytes(0x8000) + assemble(source)[0x8000:]

    def chip(self, **options) -> Chip:
        return Chip(self.memory(), self.pulses("int1"), self.pulses("int2"), **options)

    def write(self, folder: Path):
        """The two files a program under test gets."""
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "memory.bin").write_bytes(self.memory())
        (folder / "case.json").write_text(json.dumps(
            {"clocks": self.clocks, "int1": self.pulses("int1"), "int2": self.pulses("int2")}) + "\n")

    def trace(self) -> str:
        return as_text(self.chip().run(self.clocks))


def as_text(log) -> str:
    return "".join(f"{clock} {address:04X} {data:02X} {kind}\n" for clock, address, data, kind in log)


OFTEN = dict(int1=(450, (20, 400)), int2=(2500, (4, 40)))

"""Shows that the twelve captures leave nothing open that the hidden programs need.

    python dev/check_captures.py [--jobs 4]

- Every entry of the tables in tests/chip.py is changed in every way that could
  be mistaken for it: what each operation does to each flag, how many clocks
  each step takes, how the bus unit works, the key of the instructions. Each
  change must contradict at least one capture, and nearly all contradict more.
- Every instruction with every addressing mode that a hidden program uses, and
  every branch taken or not taken, occurs in at least two captures.
- What is in the registers after a reset is shown as well.
"""

from __future__ import annotations

import argparse
import copy
import itertools
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "environment" / "build")]
from captures import CAPTURES  # noqa: E402
from chip import FLAGS, RULES  # noqa: E402
from hidden import HIDDEN  # noqa: E402

# Changes that make no difference to anything a program can do.
SAME = {
    "flags ror V *->0": "after a rotation to the right the carry is the top bit",
    "flags shr N *->0": "a zero is shifted in at the top",
    "flags div V *->0": "a quotient fits, or nothing else happens",
}
OTHERS = {"queue": [3, 5], "bus": [1, 3], "slow": [0, 2], "refresh": [95, 97], "refresh_rows": [64, 256], "page": [0x7E],
          "low_first": [False], "posted_writes": [False], "ei_delay": ["", "INT1 INT2"], "wait_ends": ["active"],
          "wait_least": [1],
          "own_pointer": ["moved on"], "word_half_carry": [4, 8], "daa_after_subtraction": ["low digit", "high digit"],
          "copy_nothing": [1],
          "shift_overflow": ["zero"], "sub_carry": ["not borrow"], "div_carry": ["rest"]}


def changes():
    """(name, tables with one entry changed)"""
    def changed(*path, value):
        how = copy.deepcopy(RULES)
        at = how
        for step in path[:-1]:
            at = at[step]
        at[path[-1]] = value
        return how

    for operation, rule in RULES["flags"].items():
        given = {"*"} if operation in ("mul", "div") else set()  # some flags have no other source than the table
        for i, now in enumerate(rule):
            for other in "-01*":
                if other == now or other == "*" and (FLAGS[i] in "D" or now in "01" and FLAGS[i] in "CVHZN" or given):
                    continue
                yield f"flags {operation} {FLAGS[i]} {now}->{other}", changed(
                    "flags", operation, value=rule[:i] + other + rule[i + 1:])
    for step, clocks in RULES["clocks"].items():
        for other in (clocks - 1, clocks + 1) if clocks else (1,):
            yield f"clocks {step} {clocks}->{other}", changed("clocks", step, value=other)
    for i, k in itertools.product(range(4), range(8)):
        yield f"key {i} bit {k}", changed("key", i, value=RULES["key"][i] ^ 1 << k)
    for entry, values in OTHERS.items():
        for other in values:
            yield f"{entry} {RULES[entry]}->{other}", changed(entry, value=other)


def contradicted(case, how: dict, trace: list) -> bool:
    """Whether a processor with other tables leaves the trace somewhere."""
    chip = case.chip(how=how)
    unit, log, checked = chip._execute(), chip.log, 0
    try:
        for chip.clock in range(case.clocks):
            chip._bus()
            next(unit)
            if len(log) > checked:
                if checked >= len(trace) or log[checked] != trace[checked]:
                    return True
                checked += 1
    except (IndexError, StopIteration):
        return True
    return checked != len(trace)


def resets(case):
    """(name, processor that starts in another state)"""
    for n in range(8):
        chip = case.chip()
        chip.r[n] = 1
        yield f"r{n} after a reset", chip
    for name in "CZNVHDI":
        chip = case.chip()
        chip.flag[name] ^= 1
        yield f"flag {name} after a reset", chip
    chip = case.chip()
    chip.sp = 0xFFFF
    yield "stack pointer after a reset", chip


def kinds(seen: set) -> set:
    """What was executed: instructions with their addressing mode, branches taken and not taken, interrupts.

    Which register an instruction uses makes no other kind, nor whether it uses a byte or a word.
    """
    def kind(step):
        if isinstance(step, tuple):
            return step[:2]
        if isinstance(step, int) and 0x10 <= step < 0x2C:
            return step & ~7 if step < 0x18 or 0x20 <= step < 0x28 else step & ~3
        return step

    return {kind(step) for step in seen}


def judge(case) -> tuple[str, set, set]:
    chip = case.chip()
    trace = chip.run(case.clocks)
    wrong = {name for name, how in changes() if contradicted(case, how, trace)}
    return case.name, kinds(chip.seen), wrong | {name for name, other in resets(case) if other.run(case.clocks) != trace}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--jobs", type=int, default=2)
    a = p.parse_args()
    with ProcessPoolExecutor(a.jobs) as pool:
        results = list(pool.map(judge, CAPTURES))
    problems = 0
    against, executed = Counter(), Counter()
    for name, seen, killed in results:
        against.update(killed)
        executed.update(seen)
        print(f"{name}: {len(seen)} kinds of steps executed, contradicts {len(killed)} changes")
    every = [name for name, _ in changes()] + [name for name, _ in resets(CAPTURES[0])]
    weak = {name: against[name] for name in every if against[name] < 1 and name not in SAME}
    often = sum(against[name] >= 2 for name in every)
    print(f"{len(every)} changes to the processor: {often} contradicted by two captures or more, "
          f"{len(every) - often - len(weak) - len(SAME)} by one, {len(SAME)} without effect, {len(weak)} by none")
    for name in weak:
        print(f"  {name}: contradicted by no capture")
    problems += len(weak)
    needed = set()
    for case in HIDDEN:
        chip = case.chip()
        chip.run(case.clocks)
        missing = {s for s in kinds(chip.seen) if executed[s] < 2}
        needed |= kinds(chip.seen)
        if missing:
            print(f"{case.name} needs what fewer than two captures show: {sorted(map(str, missing))}")
            problems += 1
    print(f"{len(HIDDEN)} hidden programs execute {len(needed)} kinds of steps, the captures {len(executed)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

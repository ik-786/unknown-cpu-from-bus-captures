"""Runs the task's verifier on this machine, without Docker.

    python scripts/run_local.py --oracle          # reference solution, expect reward 1
    python scripts/run_local.py --null            # no program, expect reward 0
    python scripts/run_local.py --wrong NAME      # reference with one mistake, expect reward 0
    python scripts/run_local.py --solution FILE   # any candidate program
    python scripts/run_local.py --matrix          # which program catches which mistake

It mirrors the container layout in a scratch directory (APP_DIR, TESTS_DIR,
LOGS_DIR). A run takes some seconds. The matrix also compares every wrong
emulator with the captures: whoever makes the mistake can see it there.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import types
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "validation"), str(ROOT / "tests"), str(ROOT / "environment" / "build")]
import wrong_solutions  # noqa: E402
from captures import CAPTURES  # noqa: E402
from hidden import HIDDEN  # noqa: E402

REFERENCE = ROOT / "solution" / "emulator.py"


def variant(name: str) -> str:
    source = REFERENCE.read_text()
    if name == "reference":
        return source
    return wrong_solutions.apply(source, [w for w in wrong_solutions.WRONG if w.name == name])


def run(mode: str, name: str | None = None, candidate: Path | None = None) -> int:
    with tempfile.TemporaryDirectory(prefix="board_task_") as tmp:
        tmp = Path(tmp)
        app, tests, logs = tmp / "app", tmp / "tests", tmp / "logs"
        shutil.copytree(ROOT / "environment" / "app", app)
        shutil.copytree(ROOT / "tests", tests)
        env = {**os.environ, "APP_DIR": str(app), "TESTS_DIR": str(tests), "LOGS_DIR": str(logs),
               "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"}
        if mode == "oracle":
            subprocess.run(["bash", str(ROOT / "solution" / "solve.sh")], env=env, check=True)
        elif mode == "wrong":
            (app / "emulator.py").write_text(variant(name))
        elif mode == "candidate":
            shutil.copy(candidate, app / "emulator.py")
        proc = subprocess.run(["bash", str(tests / "test.sh")], env=env, capture_output=True, text=True)
        print(proc.stdout[-4000:])
        return int((logs / "reward.txt").read_text().strip())


def judge(name: str) -> tuple[str, list[str], list[str]]:
    """The hidden programs and the captures in which an emulator differs from the processor."""
    module = types.ModuleType(name)
    exec(compile(variant(name), name, "exec"), module.__dict__)
    failed = []
    for case in HIDDEN + CAPTURES:
        try:
            log = module.Processor(case.memory(), case.pulses("int1"), case.pulses("int2")).run(case.clocks)
        except Exception:  # noqa: BLE001  (whatever a wrong emulator runs into)
            log = None
        if log != case.chip().run(case.clocks):
            failed.append(case)
    return name, [c.name.split("_")[0] for c in failed if c in HIDDEN], [c.name for c in failed if c in CAPTURES]


def matrix(jobs: int) -> int:
    names = ["reference"] + [w.name for w in wrong_solutions.WRONG]
    print("| emulator | hidden programs it fails | captures that show it |")
    print("|---|---|---|")
    problems = 0
    with ProcessPoolExecutor(jobs) as pool:
        for name, hidden, shown in pool.map(judge, names):
            some = " ".join(hidden[:6]) + (" ..." if len(hidden) > 6 else "")
            print(f"| `{name}` | {len(hidden)} of {len(HIDDEN)}{': ' * bool(some)}{some} | {len(shown)} of {len(CAPTURES)} |", flush=True)
            problems += bool(hidden or shown) if name == "reference" else not hidden or not shown
    return 1 if problems else 0


def main() -> int:
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--oracle", action="store_true")
    g.add_argument("--null", action="store_true")
    g.add_argument("--wrong", choices=[w.name for w in wrong_solutions.WRONG])
    g.add_argument("--solution", type=Path)
    g.add_argument("--matrix", action="store_true")
    p.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    a = p.parse_args()
    if a.matrix:
        return matrix(a.jobs)
    if a.solution:
        reward, want = run("candidate", candidate=a.solution), None
    elif a.wrong:
        reward, want = run("wrong", a.wrong), 0
    else:
        reward, want = run("oracle" if a.oracle else "null"), int(a.oracle)
    print(f"reward: {reward}")
    return 0 if want is None or reward == want else 1


if __name__ == "__main__":
    sys.exit(main())

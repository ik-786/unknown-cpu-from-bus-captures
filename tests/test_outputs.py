"""Verifier: runs /app/emulator.py on 24 programs it has never seen.

The memory images are made here, by the assembler (tests/asm.py) from programs/
and from the generator of burn-in programs (tests/burnin.py), and the right
traces by the processor itself (tests/chip.py). Every line of every trace has to
be right.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from hidden import HIDDEN  # noqa: E402

PROGRAM = Path(os.environ.get("APP_DIR", "/app")) / "emulator.py"
TIME_LIMIT = 60


def difference(got: str, want: str) -> str | None:
    """The first line that is not right."""
    a, b = got.splitlines(), want.splitlines()
    for number, (x, y) in enumerate(zip(a, b), 1):
        if x.split() != y.split():
            return f"line {number} of {len(b)} is {x[:40]!r}, not {y!r}"
    return None if len(a) == len(b) else f"{len(a)} lines, not {len(b)}"


@pytest.mark.parametrize("case", HIDDEN, ids=lambda c: c.name)
def test_trace(case):
    assert PROGRAM.exists(), "/app/emulator.py does not exist"
    with tempfile.TemporaryDirectory(prefix="board_") as tmp:
        folder, work = Path(tmp) / "case", Path(tmp) / "work"
        work.mkdir()
        case.write(folder)
        output = work / "trace.txt"
        try:
            run = subprocess.run([sys.executable, "-I", str(HERE / "sandbox.py"), str(PROGRAM), str(folder), str(output)],
                                 capture_output=True, text=True, timeout=TIME_LIMIT, cwd=work)
        except subprocess.TimeoutExpired:
            pytest.fail(f"emulator.py took more than {TIME_LIMIT} s")
        assert run.returncode == 0, f"emulator.py exited with {run.returncode}: {run.stderr[-1500:]}"
        assert output.exists(), "emulator.py wrote no output"
        problem = difference(output.read_text(errors="replace"), case.trace())
    assert problem is None, problem

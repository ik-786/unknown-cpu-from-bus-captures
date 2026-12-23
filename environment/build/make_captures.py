"""Makes the twelve captures while the image is built.

    python make_captures.py /app/captures

Only memory images, interrupt inputs and traces end up in the image, not the
processor, the assembler or the programs' sources.
"""

import sys
from pathlib import Path

from captures import CAPTURES

if __name__ == "__main__":
    for case in CAPTURES:
        folder = Path(sys.argv[1]) / case.name
        case.write(folder)
        (folder / "trace.txt").write_text(case.trace())

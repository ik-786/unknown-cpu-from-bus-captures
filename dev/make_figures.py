"""Draws docs/two_halves.svg: a few instructions, and what both halves of the processor do meanwhile.

    python dev/make_figures.py
"""

from __future__ import annotations

import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from asm import assemble  # noqa: E402
from chip import Chip  # noqa: E402

LINES = ["mul w0, r3", "st [w1+5], w0", "add r4, <0x20", "djnz r7, loop"]
PROGRAM = f"""
start:  ldi w3, #0x7E03
        ldsp w3
        ldi w1, #0x2105
        ldi w0, #0x0011
        nop
        nop
        nop
loop:   {LINES[0]}
        {LINES[1]}
        {LINES[2]}
        {LINES[3]}
        .org 0xFFFE
        .word start
"""
COLOURS = {"ahead": ("#ddf4ff", "#54aeff"), "lost": ("#f6f8fa", "#afb8c1"), "data": ("#dafbe1", "#4ac26b"),
           "refresh": ("#fff1e5", "#fb8f44"), "instruction": ("#fbefff", "#c297ff")}


def main():
    chip = Chip(assemble(PROGRAM))
    chip.refresh_due = 104
    chip.run(260)
    names = {}
    loop = chip.started[7][1]
    begins = [i for i, (_, at) in enumerate(chip.started) if at == loop]
    first, last = begins[0], begins[1] + 1
    t0, t1 = chip.started[first][0] - 4, chip.started[last][0] + 6
    for i, (clock, _) in enumerate(chip.started[first:last]):
        names[clock] = LINES[(i) % 4]
    x0, step = 118, (960 - 118 - 30) / (t1 - t0)

    def x(clock):
        return x0 + (clock - t0) * step

    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="250" viewBox="0 0 960 250" '
           "font-family=\"-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif\">",
           '<rect width="960" height="250" rx="14" fill="#ffffff"/>']

    def box(a, b, y, h, kind, text, size=12, weight="normal"):
        fill, edge = COLOURS[kind]
        out.append(f'<rect x="{x(a) + 0.75:.1f}" y="{y}" width="{(b - a) * step - 1.5:.1f}" height="{h}" rx="4" fill="{fill}" '
                   f'stroke="{edge}"/>')
        out.append(f'<text x="{(x(a) + x(b)) / 2:.1f}" y="{y + h / 2 + size * 0.36:.1f}" font-size="{size}" font-weight="{weight}" '
                   f'text-anchor="middle" fill="#1f2328">{escape(text)}</text>')

    out.append('<text x="24" y="66" font-size="13" font-weight="600" fill="#1f2328">executes</text>')
    out.append('<text x="24" y="136" font-size="13" font-weight="600" fill="#1f2328">owns the bus</text>')
    starts = [clock for clock, _ in chip.started[first:last + 1]]
    for a, b in zip(starts, starts[1:]):
        box(a, b, 42, 38, "instruction", names[a])
    code = range(0x8000, 0x8100)
    jumps = [starts[4]]
    for clock, address, data, kind in chip.log:
        if not t0 <= clock < t1 - 2:
            continue
        length = 3 if address >> 8 == 0x7F else 2
        if address in code:
            taken = address <= loop + 9
            box(clock, clock + length, 112, 38, "ahead" if taken else "lost", f"{data:02X}", 11)
        elif address < 0x80:
            box(clock, clock + length, 112, 38, "refresh", "", 11)
        else:
            box(clock, clock + length, 112, 38, "data", f"{data:02X}", 11, "600")
    for clock in range(t0 + (-t0) % 10, t1, 10):
        out.append(f'<text x="{x(clock):.1f}" y="172" font-size="11" text-anchor="middle" fill="#57606a">{clock}</text>')
        out.append(f'<line x1="{x(clock):.1f}" y1="152" x2="{x(clock):.1f}" y2="160" stroke="#afb8c1"/>')
    out.append(f'<text x="{x0 - 8}" y="172" font-size="11" text-anchor="end" fill="#57606a">clock</text>')
    legend = [("ahead", "byte of the program, read ahead"), ("lost", "read ahead in vain"), ("data", "operand, low byte first"),
              ("refresh", "refresh of the RAM")]
    at = 118
    for kind, text in legend:
        fill, edge = COLOURS[kind]
        out.append(f'<rect x="{at}" y="203" width="16" height="16" rx="4" fill="{fill}" stroke="{edge}"/>')
        out.append(f'<text x="{at + 23}" y="215.5" font-size="12" fill="#1f2328">{text}</text>')
        at += 46 + 6.6 * len(text)
    out.append("</svg>")
    (ROOT / "docs" / "two_halves.svg").write_text("\n".join(out) + "\n")
    print("docs/two_halves.svg", jumps)


if __name__ == "__main__":
    main()

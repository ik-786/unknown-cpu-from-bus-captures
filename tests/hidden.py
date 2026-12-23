"""The 24 programs an emulator is graded on."""

from cases import OFTEN, Case

HIDDEN = [Case(f"h{k:02d}_burnin", 500 + k, **(OFTEN if k % 2 == 0 else {})) for k in range(1, 17)] + [
    Case("h17_queens", "queens"),
    Case("h18_life", "life"),
    Case("h19_crc", "crc"),
    Case("h20_maths", "maths"),
    Case("h21_threads", "threads"),
    Case("h22_filter", "filter"),
    Case("h23_serial", "serial", int1=(500, (10, 60))),
    Case("h24_traffic", "traffic", int1=(2500, (20, 60)), int2=(350, (5, 30))),
]

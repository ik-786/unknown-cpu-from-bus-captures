"""The twelve recordings the agent gets."""

from cases import OFTEN, Case

# more pulses on INT2: during a block copy, and three that begin while the processor executes an EI
CHOSEN = {26: (4971, 11947, 15876, 20275), 28: (7331, 13980, 16167, 21515), 30: (6447, 11547, 15507, 20138),
          32: (15289, 19046, 21211, 27450)}

CAPTURES = [Case(f"{k:02d}", 24 + k, **(OFTEN if k % 2 == 0 else {}), more2=CHOSEN.get(24 + k, ())) for k in range(1, 9)] + [
    Case("09", "sort"),
    Case("10", "clock", int2=(1500, (10, 60))),
    Case("11", "text"),
    Case("12", "patch"),
]

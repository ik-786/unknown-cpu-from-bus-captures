"""The twelve recordings the agent gets."""

from cases import OFTEN, Case

# more pulses on INT1 and INT2: they begin during a block copy, while the processor executes an EI, or just before a WAIT
CHOSEN = {
    26: dict(more1=(21952, 25246), more2=(4971, 11947, 15876, 20275, 23165, 29369)),
    28: dict(more2=(7331, 13980, 16167, 21515, 26691, 27500)),
    30: dict(more1=(23274, 25713), more2=(6447, 11547, 15507, 20138, 23048, 24926)),
    32: dict(more1=(28145,), more2=(15289, 19046, 21211, 27450, 27601)),
}

CAPTURES = [Case(f"{k:02d}", 24 + k, **(OFTEN if k % 2 == 0 else {}), **CHOSEN.get(24 + k, {})) for k in range(1, 9)] + [
    Case("09", "sort"),
    Case("10", "clock", int2=(1500, (10, 60))),
    Case("11", "text"),
    Case("12", "patch"),
]

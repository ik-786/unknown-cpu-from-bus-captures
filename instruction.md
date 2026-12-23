# Emulate a processor nobody has a manual for

A controller board from about 1980 has to be replaced by software. Its EPROMs can still be read, but the
processor carries no type number, and no manual, no chip and no tool for it can be found. What there is are
recordings: a logic analyser was clipped to the pins of the processor while it ran twelve programs, and noted
every bus cycle.

Work out how the processor works and write `/app/emulator.py`, a program that takes its place:

```
python /app/emulator.py CASE_DIR OUTPUT
```

Given the contents of the memory and the state of the interrupt inputs, it must write down the bus cycles the
processor would make: each with its clock, address and data.

- `/app/docs/SPEC.md` describes the board, the files and how the result is graded.
- `/app/captures` has the twelve recordings.

Your program will be run on 24 other programs for the same board. Every line it writes has to be right in all of
them.

Use a single file and the Python 3.11 standard library only.

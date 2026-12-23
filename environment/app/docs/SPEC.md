# The board and the recordings

## 1. The board

One processor, nothing else drives the bus. The maker had the processor built for this board alone and took
care that its programs would be of little use on any other. These are its pins:

| pins | |
|---|---|
| A0 to A15 | address, out |
| D0 to D7 | data, in and out |
| RD, WR | strobes of a bus cycle that reads or writes one byte |
| CLK | clock; everything happens in step with it |
| RESET | the processor starts when it is released |
| INT1, INT2 | interrupt inputs |

| addresses | |
|---|---|
| 0000 to 7EFF | dynamic RAM, refreshed by the processor |
| 7F00 to 7FFF | peripheral chips; for the recordings they were replaced by RAM |
| 8000 to FFFF | EPROM; writing to it has no effect |

## 2. A case

A case is a directory with two files:

- `memory.bin`: 65536 bytes, what is at each address when RESET is released. RAM holds random bytes after
  power-on.
- `case.json`: `clocks` is the length of the recording in clocks. `int1` and `int2` list when the two
  inputs are active, as pairs [a, b]: active in clocks a to b - 1.

```json
{"clocks": 30000, "int1": [[643, 760], [1101, 1408]], "int2": [[2914, 2933]]}
```

Clocks are counted from the release of RESET, which is clock 0.

## 3. A trace

The directories in `/app/captures` also have `trace.txt`, the bus cycles recorded in this case, one per line in
the order in which they happened:

```
6 FFFF 00 R
```

- the clock in which RD or WR becomes active, decimal;
- the address, four hexadecimal digits;
- the byte on the data pins, two hexadecimal digits;
- `R` for a read, `W` for a write.

There is no line for a clock in which no bus cycle starts. The processor starts every recording in the same
state, so the same case always gives the same trace.

Captures 1 to 8 were made with test programs that a generator had put together to burn in the boards, 9 to 12 with
programs that do something.

## 4. What to write

`python /app/emulator.py CASE_DIR OUTPUT` reads `memory.bin` and `case.json` and writes the trace to the file
`OUTPUT`, in the format above: all bus cycles that start before the clock given by `clocks`.

## 5. Grading

The program is run on 24 cases of 30000 clocks, 16 of them generated and 8 written by hand. A case passes if the
trace is right in every line. All cases must pass.

The 24 programs use no instruction, no way of addressing and no operand size that does not occur in the
captures.

A run may take 60 seconds. The program may import only the standard library, may not start other processes and
reads nothing but the two files of the case.

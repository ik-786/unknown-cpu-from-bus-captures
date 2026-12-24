# unknown-cpu-from-bus-captures

[![CI](https://github.com/ik-786/unknown-cpu-from-bus-captures/actions/workflows/ci.yml/badge.svg)](https://github.com/ik-786/unknown-cpu-from-bus-captures/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.11-blue) ![format](https://img.shields.io/badge/format-Terminal--Bench%20%2F%20Harbor-lightgrey) ![license](https://img.shields.io/badge/license-MIT-lightgrey)

**A processor without a name, without a manual, and twelve recordings of its pins. Write a program that does on the bus what it does, to the clock.**

An agent benchmark task in the [Terminal-Bench](https://www.tbench.ai/) / Harbor format, from computer
engineering. The setting is an everyday one in industry: a controller board has outlived its maker, its
EPROMs can still be read, and nobody knows the processor any more. The agent gets what a logic analyser saw
while the board ran twelve programs, and has to work out the rest: registers, instructions, flags,
interrupts, and how the two halves of the processor share the bus.

![What both halves of the processor do during a loop of four instructions](docs/two_halves.svg)

Its emulator is then run on 24 programs it has never seen. Every bus cycle of every program has to be there,
in the right clock, with the right address and the right data.

**What an agent made of it.** A frontier model (Opus 5.6) has tried it twice, each time in a fresh session with the
documents and the captures and nothing else.

| run | time | captures reproduced | hidden programs | score |
|---|---|---|---|---|
| first | 52 minutes | 12 of 12 | 19 of 24 | 0 |
| second, on the captures as extended since | 83 minutes | 12 of 12 | 24 of 24 | 1 |

After the first run the agent had named the reason for the five failures itself. It had tried its own changes on the
captures and listed what they left open, and three of those points decided the five programs: decimal adjust after a
subtraction, a block copy of length zero, and an interrupt during EI. That was a fault of the task, not of the agent,
so I extended the captures until they showed all three. The list of the second run had one more rule that six hidden
programs use and no capture showed: a WAIT that finds its interrupt there already. The agent had guessed it right, and
the captures show it now as well (see [Is it fair?](#is-it-fair)). So the task can be solved from the captures alone,
by whoever is thorough enough: an emulator that fits all twelve of them and has one rule wrong still scores 0.

## Why it is hard

- **There is nothing to look up.** The processor was invented for this task. It resembles several real ones and
  equals none, so knowing the 6809, the Z80 or the 8088 by heart suggests ideas, not answers.
- **The programs are scrambled.** The first byte of every instruction is stored xor a key that depends on two
  bits of its address, a protection that arcade boards of the time really used. One instruction has four
  faces, and nothing in the recordings says so.
- **What is seen is not what is executed.** One half of the processor reads ahead up to four bytes while the other
  executes. Bytes are read that never run, a write appears in the middle of the next instruction, and a
  program that changes itself still runs the old bytes.
- **Time is an equation with two unknowns.** When a bus cycle starts depends on how long the execution takes
  *and* on what the bus is busy with: reading ahead, operands, writes that were left with it, a refresh that is
  due every 96 clocks, peripherals that need a clock more. The duration of an instruction shows only when
  nothing else hides it.
- **Registers and flags never show themselves.** They are known only by what they cause: an address, a byte that
  is written, a branch that is taken.
- **Nearly right is wrong.** A trace has about 11,000 lines. An emulator that errs in one flag of one instruction,
  or by one clock in one kind of multiplication, leaves the right path sooner or later and never returns.

## What there is to find out

| part | |
|---|---|
| instructions | 16 operations with two operands in 8 addressing modes, 16 with one in 4, bytes and words, and some 25 others, among them branches, bit tests, block copy, decimal adjust, multiplication and division |
| flags | carry, zero, negative, overflow, half carry, and whether the last operation was a subtraction |
| interrupts | one input with a mask that looks at the level and waits for one more instruction after it is enabled, one without a mask that looks at the edge, block copies that are interrupted and go on afterwards |
| bus | four bytes ahead, writes that are not waited for, priorities, refresh, slow peripherals, words low byte first |
| time | clocks for every step of the execution, some of which depend on the data |

## How it is graded

![How the task is graded](docs/grading.svg)

[`tests/test_outputs.py`](tests/test_outputs.py) assembles each program ([`tests/asm.py`](tests/asm.py)), runs
`/app/emulator.py` on the memory image through [`tests/sandbox.py`](tests/sandbox.py), and compares its output
with the trace of the processor itself ([`tests/chip.py`](tests/chip.py)), line by line.

| hidden programs | |
|---|---|
| `h01` to `h16` | burn-in programs from [`tests/burnin.py`](tests/burnin.py): random arithmetic, loops, branches, subroutines, block copies and traps; every second one with interrupts |
| `h17_queens` | backtracking: queens on a board of 5 by 5 |
| `h18_life` | Conway's game of life |
| `h19_crc` | CRC-16 bit by bit and by table |
| `h20_maths` | 32-bit products, square roots, greatest common divisors |
| `h21_threads` | an interpreter for threaded code that counts prime numbers |
| `h22_filter` | a digital filter with signed numbers |
| `h23_serial` | a receiver with a ring buffer, driven by interrupts |
| `h24_traffic` | traffic lights: a table of states, a timer tick, a push button, traps as system calls |

## Is it fair?

A puzzle like this is worth something only if the recordings really hold the answer.
[`dev/check_captures.py`](dev/check_captures.py) shows that they do, and CI repeats it:

- **Nothing is left open.** Everything about the processor that could as well have been different is an entry in a
  table of [`tests/chip.py`](tests/chip.py): what each operation does to each flag, the clocks of each step, the
  rules of the bus and of the interrupts, the key, the corner cases. The check changes these entries one by one,
  675 changes in all, and runs the captures again. 671 changes contradict two captures or more, one contradicts
  one, and three make no difference to anything a program can do. The last entries came from the lists of the agent.
- **Nothing new is asked.** Every instruction with every addressing mode that a hidden program uses, and every
  branch taken or not taken, occurs in at least two captures.
- **Two independent models agree.** The processor that makes the traces is simulated clock by clock, both halves
  side by side. The reference solution is written the other way round: it runs instruction by instruction and lets
  the bus catch up. They agree on every line.

## Validation

The reference scores 1, an empty submission 0. 33 wrong emulators, each the reference with one edit
([`validation/wrong_solutions.py`](validation/wrong_solutions.py)), all score 0, and for each of them at least
one capture shows that it is wrong:

| emulator | hidden programs it fails | captures that show it |
|---|---|---|
| `reference` | 0 of 24 | 0 of 12 |
| `key_from_one_address_bit` | 24 of 24: h01 h02 h03 h04 h05 h06 ... | 12 of 12 |
| `operands_scrambled_too` | 24 of 24: h01 h02 h03 h04 h05 h06 ... | 12 of 12 |
| `displacement_without_sign` | 16 of 24: h01 h02 h03 h04 h05 h06 ... | 8 of 12 |
| `pointers_step_by_one` | 18 of 24: h01 h02 h03 h04 h05 h06 ... | 7 of 12 |
| `count_from_zero` | 24 of 24: h01 h02 h03 h04 h05 h06 ... | 11 of 12 |
| `store_changes_flags` | 12 of 24: h02 h03 h06 h07 h09 h10 ... | 6 of 12 |
| `constants_change_flags` | 17 of 24: h01 h02 h03 h04 h05 h06 ... | 7 of 12 |
| `carry_is_no_borrow` | 22 of 24: h01 h02 h03 h04 h05 h06 ... | 10 of 12 |
| `counting_changes_carry` | 16 of 24: h01 h02 h03 h04 h05 h06 ... | 6 of 12 |
| `logic_clears_carry` | 16 of 24: h01 h02 h03 h04 h05 h06 ... | 8 of 12 |
| `half_carry_from_low_byte` | 10 of 24: h01 h02 h05 h07 h08 h09 ... | 5 of 12 |
| `shift_without_overflow` | 18 of 24: h01 h02 h03 h04 h05 h06 ... | 8 of 12 |
| `decimal_adjust_after_addition_only` | 16 of 24: h01 h02 h03 h04 h05 h06 ... | 8 of 12 |
| `decimal_adjust_looks_at_the_digit` | 14 of 24: h01 h02 h03 h04 h05 h06 ... | 6 of 12 |
| `copy_of_nothing` | 12 of 24: h01 h03 h04 h05 h06 h08 ... | 4 of 12 |
| `int2_waits_after_ei` | 1 of 24: h24 | 4 of 12 |
| `division_carry` | 8 of 24: h01 h02 h05 h06 h09 h13 ... | 5 of 12 |
| `interrupt_right_after_ei` | 10 of 24: h02 h04 h06 h08 h10 h12 ... | 4 of 12 |
| `wait_takes_a_clock` | 6 of 24: h06 h08 h12 h14 h16 h24 | 4 of 12 |
| `int2_can_be_masked` | 9 of 24: h02 h04 h06 h08 h10 h12 ... | 5 of 12 |
| `int1_first` | 1 of 24: h24 | 1 of 12 |
| `copy_to_the_end` | 6 of 24: h02 h04 h06 h10 h12 h16 | 4 of 12 |
| `three_bytes_ahead` | 24 of 24: h01 h02 h03 h04 h05 h06 ... | 12 of 12 |
| `writes_are_waited_for` | 24 of 24: h01 h02 h03 h04 h05 h06 ... | 12 of 12 |
| `changed_instructions_are_seen` | 1 of 24: h19 | 1 of 12 |
| `refresh_from_the_last_one` | 24 of 24: h01 h02 h03 h04 h05 h06 ... | 12 of 12 |
| `refresh_when_nothing_else` | 24 of 24: h01 h02 h03 h04 h05 h06 ... | 12 of 12 |
| `refresh_of_256_rows` | 24 of 24: h01 h02 h03 h04 h05 h06 ... | 12 of 12 |
| `peripherals_at_full_speed` | 22 of 24: h01 h02 h03 h04 h05 h06 ... | 12 of 12 |
| `multiplication_in_fixed_time` | 19 of 24: h01 h02 h03 h04 h05 h06 ... | 8 of 12 |
| `division_in_fixed_time` | 16 of 24: h01 h02 h03 h04 h05 h06 ... | 9 of 12 |
| `shifts_in_fixed_time` | 18 of 24: h01 h02 h03 h04 h05 h06 ... | 8 of 12 |
| `branch_target_for_free` | 24 of 24: h01 h02 h03 h04 h05 h06 ... | 12 of 12 |

## Layout

```text
instruction.md                  the task statement the agent sees
task.toml                       metadata and limits
environment/Dockerfile          python:3.11-slim; makes the captures in a first stage
environment/app/docs/SPEC.md    pins, memory map, file formats, grading
environment/build/              programs of the captures and a copy of the processor (not in the final image)
solution/emulator.py            reference solution (oracle)
tests/chip.py                   the processor, clock by clock
tests/asm.py                    its assembler
tests/burnin.py                 generator of burn-in programs
tests/programs/                 programs written by hand
tests/cases.py, hidden.py       memory images, interrupt inputs, the 24 hidden cases
tests/test_outputs.py           runs and compares
tests/sandbox.py                the case and the standard library, nothing else
validation/wrong_solutions.py   the wrong emulators, as exact edits of the reference
dev/                            fairness check, figure
scripts/run_local.py            runs the task and the matrix without Docker
```

`tests/chip.py` and `solution/emulator.py` give everything away. Read them last if you want to try it yourself.

## Running it

With Docker:

```bash
docker build -t task-env environment
# reference solution, expect 1
docker run --rm -v "$PWD/tests:/tests" -v "$PWD/solution:/solution" task-env \
  bash -c "bash /solution/solve.sh && bash /tests/test.sh; cat /logs/verifier/reward.txt"
# no program, expect 0
docker run --rm -v "$PWD/tests:/tests" task-env bash -c "bash /tests/test.sh; cat /logs/verifier/reward.txt"
```

Without Docker (Python 3.11 and pytest), from the repository root:

```bash
python scripts/run_local.py --oracle
python scripts/run_local.py --matrix
python scripts/run_local.py --solution my_emulator.py
python environment/build/make_captures.py /tmp/captures    # the twelve recordings the agent gets
python dev/check_captures.py --jobs 4                      # the fairness check, some minutes
```

## Notes

- The processor is public in this repository, so the task suits demonstration and agent development, not
  contamination-free evaluation. For a private benchmark, change the tables at the top of `tests/chip.py` and the
  seeds; `dev/check_captures.py` tells whether the new captures still determine everything.
- Left out because a recording of the bus cannot settle them: instructions that no program uses, and what a
  real chip does at the limits of its voltage or clock.

## Related

- [can-dbc-decoder-task](https://github.com/ik-786/can-dbc-decoder-task): decoding frames of a car's CAN bus.
- [centimetre-gps-from-raw-samples](https://github.com/ik-786/centimetre-gps-from-raw-samples): the vector between
  two GPS antennas from raw radio samples.
- [spice-transient-solver](https://github.com/ik-786/spice-transient-solver): a SPICE transient simulator graded
  against ngspice.

## License

MIT

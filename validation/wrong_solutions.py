"""Plausible but wrong emulators, each one edit away from the reference solution.

Each misses one property of the processor. scripts/run_local.py builds every
variant from solution/emulator.py and requires two things: it fails at least one
hidden program, and at least one capture shows that it is wrong.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Wrong:
    name: str
    fixed: str
    broken: str
    what: str


WRONG = [
    # --- instructions
    Wrong("key_from_one_address_bit",
          "key = KEY[self.pc >> 1 & 1 | self.pc >> 3 & 2]", "key = KEY[self.pc >> 1 & 1]",
          "Notices that the first bytes of instructions depend on bit 1 of their address, not that bit 4 counts too."),
    Wrong("operands_scrambled_too",
          "fields = self.next_byte()\n        reg, other, size = fields >> 5, fields >> 2 & 7, 1 + (fields & 1)",
          "fields = KEY[self.pc >> 1 & 1 | self.pc >> 3 & 2] ^ self.next_byte()\n"
          "        reg, other, size = fields >> 5, fields >> 2 & 7, 1 + (fields & 1)",
          "Takes the key off the second byte of an instruction as well."),
    Wrong("displacement_without_sign",
          "            offset = (self.next_byte() ^ 0x80) - 0x80\n            self.now += 4",
          "            offset = self.next_byte()\n            self.now += 4",
          "Adds the displacement of [w+d] as a number from 0 to 255."),
    Wrong("pointers_step_by_one",
          "self.put(2 * pointer, address + size, 2)", "self.put(2 * pointer, address + 1, 2)",
          "Moves a pointer on by one after every access, also after a word."),
    Wrong("count_from_zero",
          "reg, count, size = fields >> 5, (fields >> 2 & 7) + 1, 1 + (fields & 1)",
          "reg, count, size = fields >> 5, fields >> 2 & 7, 1 + (fields & 1)",
          "Shifts by the number in the instruction, which is one less than what the processor does."),
    Wrong("store_changes_flags",
          "        if operation == 10:\n            result = mine",
          "        if operation == 10:\n            result = mine\n            self.flags(Z | N, self.nz(mine, size))",
          "Lets a store set the zero and the negative flag, as a load does."),
    Wrong("constants_change_flags",
          "            self.put(n, self.next_byte())\n",
          "            self.put(n, self.next_byte())\n            self.flags(Z | N, self.nz(self.r[n], 1))\n",
          "Lets the short form of loading a constant set flags, as the long form does."),
    Wrong("carry_is_no_borrow",
          "D | (C if a < b + borrow else 0)", "D | (C if a >= b + borrow else 0)",
          "Sets carry after a subtraction when there was no borrow."),
    Wrong("counting_changes_carry",
          "a = self.add(a, count, 0, size, Z | N | V | D)", "a = self.add(a, count, 0, size, C | Z | N | V | D)",
          "Lets an increment change the carry flag."),
    Wrong("logic_clears_carry",
          "self.flags(Z | N | (V if operation else 0), self.nz(result, size))",
          "self.flags(Z | N | (V | C if operation else 0), self.nz(result, size))",
          "Lets AND, OR and XOR clear the carry flag."),
    Wrong("half_carry_from_low_byte",
          "top, low = 1 << 8 * size - 1, 0xF if size == 1 else 0xFFF\n        total",
          "top, low = 1 << 8 * size - 1, 0xF\n        total",
          "Takes the half carry of a word from its low byte. The processor adds bytes, so what stays is that of the high one."),
    Wrong("shift_without_overflow",
          "carry | (V if carry != a >> bits - 1 else 0)", "carry",
          "Clears the overflow flag after a shift."),
    Wrong("decimal_adjust_after_addition_only",
          "adding = not self.f & D", "adding = True",
          "Forgets that the processor remembers whether it added or subtracted last."),
    Wrong("decimal_adjust_looks_at_the_digit",
          "carry = C if self.f & C or adding and a > 0x99 else 0", "carry = C if self.f & C or a > 0x99 else 0",
          "Corrects the high digit after a subtraction whenever it is larger than 9, as the Z80 does."),
    Wrong("copy_of_nothing",
          "            while self.get(4, 2):\n                self.store", "            once = True\n            while once or self.get(4, 2):\n"
          "                once = False\n                self.store",
          "Copies before it looks at the count."),
    Wrong("int2_waits_after_ei",
          "if self.edges and self.edges[0] <= self.now:", "if self.edges and self.edges[0] <= self.now and not after_ei:",
          "Holds INT2 back after EI as well."),
    Wrong("division_carry",
          "self.nz(quotient, 1) | quotient & C", "self.nz(quotient, 1) | (C if rest else 0)",
          "Takes the carry after a division for the sign of a remainder."),
    # --- interrupts
    Wrong("interrupt_right_after_ei",
          "vector = self.pending(after_ei)", "vector = self.pending()",
          "Takes INT1 right after EI. The processor executes one more instruction first."),
    Wrong("wait_takes_a_clock",
          "            while self.pending() is None and self.now < self.end:",
          "            self.now += 1\n            while self.pending() is None and self.now < self.end:",
          "Lets WAIT take a clock also when the interrupt is there already."),
    Wrong("int2_can_be_masked",
          "if self.edges and self.edges[0] <= self.now:", "if self.edges and self.edges[0] <= self.now and not self.f & I:",
          "Treats INT2 like INT1."),
    Wrong("int1_first",
          """        if self.edges and self.edges[0] <= self.now:
            return 0xFFFC
        if not self.f & I and not after_ei and any(a <= self.now < b for a, b in self.int1):
            return 0xFFFA
        return None""",
          """        if not self.f & I and not after_ei and any(a <= self.now < b for a, b in self.int1):
            return 0xFFFA
        if self.edges and self.edges[0] <= self.now:
            return 0xFFFC
        return None""",
          "Serves INT1 before INT2 when both are due."),
    Wrong("copy_to_the_end",
          "if self.get(4, 2) and self.pending() is not None:", "if False:",
          "Finishes a block copy before it looks at the interrupts."),
    # --- the bus
    Wrong("three_bytes_ahead",
          "AHEAD = 4", "AHEAD = 3",
          "Reads three bytes ahead."),
    Wrong("writes_are_waited_for",
          "            self.bus.write = address + size - 1 - k & 0xFFFF, value >> 8 * k & 0xFF, self.now\n            self.now += 1\n",
          "            self.bus.write = address + size - 1 - k & 0xFFFF, value >> 8 * k & 0xFF, self.now\n            self.now += 1\n"
          "            self.bus.until(self.now)\n"
          "            while self.bus.write:\n"
          "                self.now += 1\n"
          "                self.bus.until(self.now)\n"
          "            self.now = self.bus.free\n",
          "Stops the instruction until a write is done. The processor leaves it with the bus and goes on."),
    Wrong("changed_instructions_are_seen",
          "                if address >> 8 < ROM:\n                    self.memory[address] = value\n",
          "                if address >> 8 < ROM:\n                    self.memory[address] = value\n"
          "                if self.fetch is not None and (self.fetch - 1 - address & 0xFFFF) < len(self.ahead):\n"
          "                    k = len(self.ahead) - 1 - (self.fetch - 1 - address & 0xFFFF)\n"
          "                    self.ahead[k] = self.ahead[k][0], value\n",
          "Lets a write reach bytes of the program that have been read already."),
    Wrong("refresh_from_the_last_one",
          "self.refresh += REFRESH", "self.refresh = t + REFRESH",
          "Counts the time to the next refresh from the last one, which may have been late."),
    Wrong("refresh_when_nothing_else",
          "            if t >= self.refresh:", "            if t >= self.refresh and not (self.write or self.read):",
          "Refreshes only when the program does not need the bus."),
    Wrong("refresh_of_256_rows",
          "REFRESH, ROWS = 96, 128", "REFRESH, ROWS = 96, 256",
          "Refreshes 256 rows."),
    Wrong("peripherals_at_full_speed",
          "self.free = t + 2 + (address >> 8 == PERIPHERALS)", "self.free = t + 2",
          "Overlooks that a bus cycle to a peripheral takes a clock longer."),
    # --- time inside the processor
    Wrong("multiplication_in_fixed_time",
          "self.now += 13 + factor.bit_count()", "self.now += 17",
          "Gives a multiplication its average time. It takes a clock more for every 1 in the factor."),
    Wrong("division_in_fixed_time",
          "self.now += 16 + quotient.bit_count()", "self.now += 20",
          "Gives a division its average time."),
    Wrong("shifts_in_fixed_time",
          "self.now += 2 + count * size", "self.now += 2 + size",
          "Lets a shift by several bits take as long as a shift by one."),
    Wrong("branch_target_for_free",
          "        if taken:\n            self.now += 3\n", "        if taken:\n",
          "Overlooks the clocks it takes to work out where a branch goes."),
]


def apply(source: str, wrong: list[Wrong]) -> str:
    """The reference solution with the given mistakes made. Every edit must match exactly once."""
    for w in wrong:
        if source.count(w.fixed) != 1:
            raise ValueError(f"{w.name}: expected exactly one match in the reference solution, found {source.count(w.fixed)}")
        source = source.replace(w.fixed, w.broken)
    return source

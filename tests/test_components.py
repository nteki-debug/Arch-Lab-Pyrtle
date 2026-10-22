import itertools
import random
import unittest

import pyrtl

from components import (
    brent_kung_adder,
    kogge_stone_adder,
    pipelined_multiplier,
    register_file,
    ripple_carry_adder,
    round_robin_arbiter,
    secded_decode,
    secded_encode,
)


class ComponentTests(unittest.TestCase):
    def test_adders_exhaustively(self):
        total_cases = 0
        for width in (1, 2, 4, 8):
            pyrtl.reset_working_block()
            a = pyrtl.Input(bitwidth=width, name="a")
            b = pyrtl.Input(bitwidth=width, name="b")
            carry_in = pyrtl.Input(bitwidth=1, name="carry_in")
            outputs = {
                "ripple": ripple_carry_adder(a, b, carry_in),
                "kogge": kogge_stone_adder(a, b, carry_in),
                "brent": brent_kung_adder(a, b, carry_in),
            }
            named_outputs = {}
            for name, wire in outputs.items():
                output = pyrtl.Output(bitwidth=width + 1, name=name)
                output <<= wire
                named_outputs[name] = output.name

            sim = pyrtl.Simulation()
            for left in range(1 << width):
                for right in range(1 << width):
                    for cin in range(2):
                        sim.step({"a": left, "b": right, "carry_in": cin})
                        expected = left + right + cin
                        for output_name in named_outputs.values():
                            self.assertEqual(sim.inspect(output_name), expected)
                        total_cases += len(named_outputs)
        self.assertEqual(total_cases, 394872)

    def test_register_file_addressing_and_read_during_write(self):
        pyrtl.reset_working_block()
        we = pyrtl.Input(bitwidth=1, name="we")
        wa = pyrtl.Input(bitwidth=3, name="wa")
        wd = pyrtl.Input(bitwidth=8, name="wd")
        ra = pyrtl.Input(bitwidth=3, name="ra")
        rb = pyrtl.Input(bitwidth=3, name="rb")
        read_a, read_b = register_file(we, wa, wd, ra, rb, data_width=8, address_width=3)
        out_a = pyrtl.Output(bitwidth=8, name="read_a")
        out_b = pyrtl.Output(bitwidth=8, name="read_b")
        out_a <<= read_a
        out_b <<= read_b
        sim = pyrtl.Simulation()

        for address in range(8):
            sim.step(
                {
                    "we": 1,
                    "wa": address,
                    "wd": 0x30 + address,
                    "ra": address,
                    "rb": 7 - address,
                }
            )

        read_cases = 0
        for address_a, address_b in itertools.product(range(8), repeat=2):
            sim.step(
                {"we": 0, "wa": 0, "wd": 0, "ra": address_a, "rb": address_b}
            )
            self.assertEqual(sim.inspect("read_a"), 0x30 + address_a)
            self.assertEqual(sim.inspect("read_b"), 0x30 + address_b)
            read_cases += 1

        sim.step({"we": 1, "wa": 3, "wd": 0xEE, "ra": 3, "rb": 3})
        self.assertEqual(sim.inspect("read_a"), 0x33)
        self.assertEqual(sim.inspect("read_b"), 0x33)
        sim.step({"we": 0, "wa": 3, "wd": 0, "ra": 3, "rb": 3})
        self.assertEqual(sim.inspect("read_a"), 0xEE)
        self.assertEqual(sim.inspect("read_b"), 0xEE)
        self.assertEqual(read_cases, 64)

    def test_multiplier_all_8_bit_products_and_pipeline_timing(self):
        pyrtl.reset_working_block()
        a = pyrtl.Input(bitwidth=8, name="a")
        b = pyrtl.Input(bitwidth=8, name="b")
        valid_in = pyrtl.Input(bitwidth=1, name="valid_in")
        product, valid_out = pipelined_multiplier(a, b, valid_in)
        product_output = pyrtl.Output(bitwidth=16, name="product")
        valid_output = pyrtl.Output(bitwidth=1, name="valid")
        product_output <<= product
        valid_output <<= valid_out

        pairs = list(itertools.product(range(256), repeat=2))
        sim = pyrtl.Simulation()
        for left, right in pairs:
            sim.step({"a": left, "b": right, "valid_in": 1})
        for _ in range(3):
            sim.step({"a": 0, "b": 0, "valid_in": 0})

        valid_trace = sim.tracer.trace["valid"]
        product_trace = sim.tracer.trace["product"]
        for cycle, (left, right) in enumerate(pairs):
            self.assertEqual(valid_trace[cycle + 2], 1)
            self.assertEqual(product_trace[cycle + 2], left * right)
        self.assertEqual(valid_trace[-1], 0)
        self.assertEqual(len(pairs), 65536)

    def test_round_robin_all_masks_from_each_priority(self):
        cases = 0
        for initial_priority in range(4):
            pyrtl.reset_working_block()
            requests = pyrtl.Input(bitwidth=4, name="requests")
            grant, valid = round_robin_arbiter(
                requests, 4, name="arbiter", reset_index=initial_priority
            )
            grant_output = pyrtl.Output(bitwidth=4, name="grant")
            valid_output = pyrtl.Output(bitwidth=1, name="valid")
            grant_output <<= grant
            valid_output <<= valid
            sim = pyrtl.Simulation()
            priority = initial_priority
            for mask in range(16):
                sim.step({"requests": mask})
                winner = next(
                    (
                        (priority + offset) % 4
                        for offset in range(4)
                        if mask & (1 << ((priority + offset) % 4))
                    ),
                    None,
                )
                expected_grant = 0 if winner is None else 1 << winner
                self.assertEqual(sim.inspect("grant"), expected_grant)
                self.assertEqual(sim.inspect("valid"), int(winner is not None))
                if winner is not None:
                    priority = (winner + 1) % 4
                cases += 1
        self.assertEqual(cases, 64)

    def test_round_robin_randomized_fairness(self):
        pyrtl.reset_working_block()
        requests = pyrtl.Input(bitwidth=4, name="requests")
        grant, valid = round_robin_arbiter(requests, 4)
        grant_output = pyrtl.Output(bitwidth=4, name="grant")
        valid_output = pyrtl.Output(bitwidth=1, name="valid")
        grant_output <<= grant
        valid_output <<= valid
        sim = pyrtl.Simulation()
        priority = 0
        rng = random.Random(0xA11CE)

        for _ in range(10000):
            mask = rng.randrange(16)
            sim.step({"requests": mask})
            winner = next(
                (
                    (priority + offset) % 4
                    for offset in range(4)
                    if mask & (1 << ((priority + offset) % 4))
                ),
                None,
            )
            expected_grant = 0 if winner is None else 1 << winner
            actual_grant = sim.inspect("grant")
            self.assertEqual(actual_grant, expected_grant)
            self.assertEqual(sim.inspect("valid"), int(winner is not None))
            self.assertEqual(actual_grant & (actual_grant - 1), 0)
            if winner is not None:
                priority = (winner + 1) % 4

        for _ in range(8):
            sim.step({"requests": 0b1111})
            self.assertEqual(sim.inspect("grant"), 1 << priority)
            priority = (priority + 1) % 4

    def test_secded_all_8_bit_data_single_and_double_bit_errors(self):
        pyrtl.reset_working_block()
        data = pyrtl.Input(bitwidth=8, name="data")
        fault_mask = pyrtl.Input(bitwidth=13, name="fault_mask")
        encoded = secded_encode(data)
        decoded, single_error, double_error = secded_decode(encoded ^ fault_mask, 8)
        decoded_output = pyrtl.Output(bitwidth=8, name="decoded")
        single_output = pyrtl.Output(bitwidth=1, name="single_error")
        double_output = pyrtl.Output(bitwidth=1, name="double_error")
        decoded_output <<= decoded
        single_output <<= single_error
        double_output <<= double_error
        sim = pyrtl.Simulation()

        fault_masks = [0]
        fault_masks.extend(1 << bit for bit in range(13))
        fault_masks.extend(
            (1 << first) | (1 << second)
            for first, second in itertools.combinations(range(13), 2)
        )
        self.assertEqual(len(fault_masks), 92)

        cases = 0
        for value in range(256):
            for mask in fault_masks:
                sim.step({"data": value, "fault_mask": mask})
                if mask == 0:
                    self.assertEqual(sim.inspect("decoded"), value)
                    self.assertEqual(sim.inspect("single_error"), 0)
                    self.assertEqual(sim.inspect("double_error"), 0)
                elif mask & (mask - 1) == 0:
                    self.assertEqual(sim.inspect("decoded"), value)
                    self.assertEqual(sim.inspect("single_error"), 1)
                    self.assertEqual(sim.inspect("double_error"), 0)
                else:
                    self.assertEqual(sim.inspect("single_error"), 0)
                    self.assertEqual(sim.inspect("double_error"), 1)
                cases += 1
        self.assertEqual(cases, 23552)


if __name__ == "__main__":
    unittest.main()

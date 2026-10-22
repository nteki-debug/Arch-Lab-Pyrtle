"""Parameterized PyRTL implementations of common datapath components."""

import math

import pyrtl


def _require_width(wire, expected, label):
    if len(wire) != expected:
        raise ValueError(f"{label} must be {expected} bits wide")


def register_file(
    write_enable,
    write_address,
    write_data,
    read_address_a,
    read_address_b,
    *,
    data_width=32,
    address_width=5,
    name="register_file",
):
    """Build a two-read, one-write register file and return its read wires.

    Reads are asynchronous. A read concurrent with a write to the same address
    returns the old value in the current cycle.
    """
    if data_width < 1 or address_width < 1:
        raise ValueError("data_width and address_width must be positive")
    _require_width(write_enable, 1, "write_enable")
    _require_width(write_address, address_width, "write_address")
    _require_width(write_data, data_width, "write_data")
    _require_width(read_address_a, address_width, "read_address_a")
    _require_width(read_address_b, address_width, "read_address_b")

    memory = pyrtl.MemBlock(
        bitwidth=data_width,
        addrwidth=address_width,
        name=name,
        max_read_ports=2,
        max_write_ports=1,
    )
    memory[write_address] <<= pyrtl.MemBlock.EnabledWrite(
        write_data, enable=write_enable
    )
    return memory[read_address_a], memory[read_address_b]


def _check_adder_inputs(a, b, carry_in):
    if len(a) != len(b):
        raise ValueError("adder operands must have equal bitwidths")
    if len(a) < 1:
        raise ValueError("adder operands must be at least one bit wide")
    carry_in = pyrtl.as_wires(carry_in)
    _require_width(carry_in, 1, "carry_in")
    return carry_in


def _xor_all(bits):
    result = pyrtl.Const(0, bitwidth=1)
    for bit in bits:
        result = result ^ bit
    return result


def ripple_carry_adder(a, b, carry_in=0):
    """Return the full-width sum (including carry-out) of two equal-width wires."""
    carry = _check_adder_inputs(a, b, carry_in)
    sums = []
    for index in range(len(a)):
        propagate = a[index] ^ b[index]
        sums.append(propagate ^ carry)
        carry = (a[index] & b[index]) | (propagate & carry)
    return pyrtl.concat(carry, *reversed(sums))


def _prefix_adder(a, b, carry_in, topology):
    carry_in = _check_adder_inputs(a, b, carry_in)
    original_propagates = [a[i] ^ b[i] for i in range(len(a))]
    groups = [
        (
            (a[i] & b[i]) | (original_propagates[i] & carry_in)
            if i == 0
            else a[i] & b[i],
            original_propagates[i],
        )
        for i in range(len(a))
    ]

    def combine(index, lower_index):
        high_generate, high_propagate = groups[index]
        low_generate, low_propagate = groups[lower_index]
        groups[index] = (
            high_generate | (high_propagate & low_generate),
            high_propagate & low_propagate,
        )

    if topology == "kogge_stone":
        distance = 1
        while distance < len(groups):
            previous = groups[:]
            for index in range(distance, len(groups)):
                high_generate, high_propagate = previous[index]
                low_generate, low_propagate = previous[index - distance]
                groups[index] = (
                    high_generate | (high_propagate & low_generate),
                    high_propagate & low_propagate,
                )
            distance *= 2
    else:
        padded_width = 1 << (len(groups) - 1).bit_length()
        groups.extend(
            (pyrtl.Const(0, bitwidth=1), pyrtl.Const(1, bitwidth=1))
            for _ in range(padded_width - len(groups))
        )
        distance = 1
        while distance < padded_width:
            for index in range(2 * distance - 1, padded_width, 2 * distance):
                combine(index, index - distance)
            distance *= 2
        distance = padded_width // 4
        while distance:
            for index in range(3 * distance - 1, padded_width, 2 * distance):
                combine(index, index - distance)
            distance //= 2
        groups = groups[: len(a)]

    sums = [original_propagates[0] ^ carry_in]
    sums.extend(
        original_propagates[index] ^ groups[index - 1][0]
        for index in range(1, len(a))
    )
    return pyrtl.concat(groups[-1][0], *reversed(sums))


def kogge_stone_adder(a, b, carry_in=0):
    """Build an O(log n)-depth, O(n log n)-node prefix adder."""
    return _prefix_adder(a, b, carry_in, "kogge_stone")


def brent_kung_adder(a, b, carry_in=0):
    """Build a work-efficient Brent-Kung prefix adder."""
    return _prefix_adder(a, b, carry_in, "brent_kung")


def pipelined_multiplier(a, b, valid_in=1, *, name="multiplier"):
    """Build a two-stage unsigned multiplier with one-result-per-cycle throughput.

    The output is a register pair ``(product, valid_out)``. Input transactions
    emerge two cycles later; product values are meaningful only when valid_out
    is asserted.
    """
    if len(a) < 1 or len(a) != len(b):
        raise ValueError("multiplier operands must have equal positive widths")
    valid_in = pyrtl.as_wires(valid_in)
    _require_width(valid_in, 1, "valid_in")
    width = len(a)
    product_width = 2 * width

    even_rows = []
    odd_rows = []
    for index in range(width):
        partial = pyrtl.select(b[index], a, pyrtl.Const(0, bitwidth=width))
        pieces = []
        if width - index:
            pieces.append(pyrtl.Const(0, bitwidth=width - index))
        pieces.append(partial)
        if index:
            pieces.append(pyrtl.Const(0, bitwidth=index))
        row = pyrtl.concat(*pieces)
        (even_rows if index % 2 == 0 else odd_rows).append(row)

    zero = pyrtl.Const(0, bitwidth=product_width)

    def sum_rows(rows):
        result = zero
        for row in rows:
            result = result + row
        return result

    even_stage = pyrtl.Register(bitwidth=product_width, name=f"{name}_even")
    odd_stage = pyrtl.Register(bitwidth=product_width, name=f"{name}_odd")
    valid_stage = pyrtl.Register(bitwidth=1, name=f"{name}_valid_stage")
    product = pyrtl.Register(bitwidth=product_width, name=f"{name}_product")
    valid_out = pyrtl.Register(bitwidth=1, name=f"{name}_valid_out")

    even_stage.next <<= sum_rows(even_rows)
    odd_stage.next <<= sum_rows(odd_rows)
    valid_stage.next <<= valid_in
    product.next <<= even_stage + odd_stage
    valid_out.next <<= valid_stage
    return product, valid_out


def round_robin_arbiter(requests, num_requesters, *, name="arbiter", reset_index=0):
    """Return a one-hot grant bus and grant-valid signal.

    The priority advances after each successful grant and holds when there are
    no requests.
    """
    if num_requesters < 1:
        raise ValueError("num_requesters must be positive")
    _require_width(requests, num_requesters, "requests")
    if not 0 <= reset_index < num_requesters:
        raise ValueError("reset_index must identify a requester")

    pointer = pyrtl.Register(
        bitwidth=num_requesters,
        name=f"{name}_priority",
        reset_value=1 << reset_index,
    )
    grants_by_start = []
    next_priority_by_start = []
    for start in range(num_requesters):
        grant_bits = [pyrtl.Const(0, bitwidth=1) for _ in range(num_requesters)]
        seen_request = pyrtl.Const(0, bitwidth=1)
        for offset in range(num_requesters):
            index = (start + offset) % num_requesters
            request = requests[index]
            grant_bits[index] = request & ~seen_request
            seen_request = seen_request | request
        grants_by_start.append(pyrtl.concat(*reversed(grant_bits)))
        selected_priority = pyrtl.Const(1, bitwidth=num_requesters)
        for index, grant_bit in enumerate(grant_bits):
            selected_priority = pyrtl.select(
                grant_bit,
                pyrtl.Const(
                    1 << ((index + 1) % num_requesters),
                    bitwidth=num_requesters,
                ),
                selected_priority,
            )
        next_priority_by_start.append(selected_priority)

    grant = grants_by_start[-1]
    next_priority = next_priority_by_start[-1]
    for start in reversed(range(num_requesters - 1)):
        grant = pyrtl.select(pointer[start], grants_by_start[start], grant)
        next_priority = pyrtl.select(
            pointer[start], next_priority_by_start[start], next_priority
        )

    grant_valid = requests != 0
    pointer.next <<= pyrtl.select(grant_valid, next_priority, pointer)
    return grant, grant_valid


def _parity_positions(data_width):
    parity_count = 0
    while (1 << parity_count) < data_width + parity_count + 1:
        parity_count += 1
    return [1 << index for index in range(parity_count)]


def secded_encode(data):
    """Encode data as an extended Hamming SECDED codeword."""
    data_width = len(data)
    if data_width < 1:
        raise ValueError("data must be at least one bit wide")
    parity_positions = _parity_positions(data_width)
    code_width = data_width + len(parity_positions)
    code_bits = [None] * code_width
    data_index = 0
    for position in range(1, code_width + 1):
        if position not in parity_positions:
            code_bits[position - 1] = data[data_index]
            data_index += 1

    for parity_position in parity_positions:
        covered = [
            code_bits[position - 1]
            for position in range(1, code_width + 1)
            if position & parity_position and position != parity_position
        ]
        code_bits[parity_position - 1] = _xor_all(covered)

    overall_parity = _xor_all(code_bits)
    return pyrtl.concat(overall_parity, *reversed(code_bits))


def secded_decode(codeword, data_width):
    """Return ``(corrected_data, single_error, double_error)`` for SECDED input."""
    if data_width < 1:
        raise ValueError("data_width must be positive")
    parity_positions = _parity_positions(data_width)
    hamming_width = data_width + len(parity_positions)
    _require_width(codeword, hamming_width + 1, "codeword")
    code_bits = [codeword[index] for index in range(hamming_width)]
    overall_error = _xor_all(
        [codeword[hamming_width], *code_bits]
    )

    syndrome_bits = [
        _xor_all(
            code_bits[position - 1]
            for position in range(1, hamming_width + 1)
            if position & parity_position
        )
        for parity_position in parity_positions
    ]
    syndrome = pyrtl.concat(*reversed(syndrome_bits))
    double_error = (syndrome != 0) & ~overall_error

    corrected_data = []
    for position in range(1, hamming_width + 1):
        if position not in parity_positions:
            bit = code_bits[position - 1]
            corrected_data.append(
                pyrtl.select(
                    overall_error & (syndrome == position),
                    ~bit,
                    bit,
                )
            )
    return (
        pyrtl.concat(*reversed(corrected_data)),
        overall_error,
        double_error,
    )

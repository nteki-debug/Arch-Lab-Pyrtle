# PyRTL Hardware Components

A small, testable PyRTL library for five fundamental hardware components inspired by Intel's [ROHD-HCL component catalog](https://github.com/intel/rohd-hcl/blob/main/doc/README.md). These are educational RTL implementations, not vendor-specific Intel IP.

## Components

| Component | Implementation | Behavior |
| --- | --- | --- |
| Register file | `register_file` | Two asynchronous read ports, one enabled synchronous write port; a same-cycle read/write returns the old value. |
| Parallel-prefix adder | `ripple_carry_adder`, `kogge_stone_adder`, `brent_kung_adder` | Equal-width unsigned operands and optional one-bit carry-in; returns `width + 1` bits including carry-out. |
| Pipelined multiplier | `pipelined_multiplier` | Unsigned, two-stage partial-product datapath; two-cycle latency and one transaction per cycle. |
| Round-robin arbiter | `round_robin_arbiter` | One-hot grant, rotating priority, and a valid bit; holds priority when requests are absent. |
| SECDED ECC | `secded_encode`, `secded_decode` | Extended Hamming code; corrects any one-bit error and detects any two-bit error. |

## Setup and tests

Use Python 3.10 or newer:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

### Verified stress-test results

`python -m unittest discover -s tests -v` passed **6 test methods** with **494,098 component-level cases**:

| Component | Cases | Coverage |
| --- | ---: | --- |
| Adders | 394,872 | Every operand and carry-in combination for widths 1, 2, 4, and 8 across all three adder architectures. |
| Register file | 66 | All 64 pairs of read addresses after filling eight entries, plus same-cycle read/write and next-cycle visibility checks. |
| Pipelined multiplier | 65,536 | Every pair of unsigned 8-bit operands, including output latency and valid-signal drain checks. |
| Round-robin arbiter | 10,072 | All 16 request masks from each of four initial priorities, 10,000 deterministic randomized cycles, and eight persistent-contention fairness cycles. |
| SECDED ECC | 23,552 | Every 8-bit payload with no fault, each of 13 single-bit faults, and each of 78 two-bit faults in the 13-bit codeword. |

The case total counts operand/request/payload vectors; individual assertions check multiple output signals in some tests. These exhaustive counts are fixed by the test loops rather than inferred from runtime.

## Usage examples

Each function adds hardware to PyRTL's current working block. Create unique wire names in a block, connect returned wires to outputs, then instantiate a `pyrtl.Simulation`.

### Register file

```python
import pyrtl
from components import register_file

we = pyrtl.Input(1, "we")
write_addr = pyrtl.Input(3, "write_addr")
write_data = pyrtl.Input(32, "write_data")
read_addr_a = pyrtl.Input(3, "read_addr_a")
read_addr_b = pyrtl.Input(3, "read_addr_b")
read_a, read_b = register_file(
    we, write_addr, write_data, read_addr_a, read_addr_b,
    data_width=32, address_width=3,
)
```

The address width sets the depth to `2 ** address_width`. Writes take effect at the clock edge; the reads are combinational from the currently stored memory.

### Adders

```python
sum_wire = kogge_stone_adder(a, b, carry_in)
```

Use `ripple_carry_adder` or `brent_kung_adder` with the same inputs to compare topology. All three return carry-out as the most significant bit.

### Pipelined multiplier

```python
product, valid_out = pipelined_multiplier(a, b, valid_in)
```

`valid_in` is a one-bit wire. Check `valid_out` before consuming `product`; its asserted cycle is two cycles after the corresponding input transaction.

### Round-robin arbiter

```python
grant, grant_valid = round_robin_arbiter(requests, num_requesters=4)
```

The least-significant request bit is requester 0. A nonzero grant is one-hot, and the rotating priority advances to the requester after the winner.

### SECDED

```python
codeword = secded_encode(data)
corrected_data, single_error, double_error = secded_decode(
    received_codeword, data_width=len(data)
)
```

The codeword contains Hamming parity bits in power-of-two positions and one overall parity bit at the most significant position. SECDED guarantees apply to zero, one, or two bit errors; behavior for three or more corrupted bits is not guaranteed.

## Existing PyRTL building blocks

PyRTL already includes generic memories, registers, multiplexers, a Kogge-Stone adder, ripple addition, and iterative/complex multiplier helpers. This library composes these primitives where appropriate and supplies a directly comparable Brent-Kung adder, partial-product pipeline, round-robin state machine, and SECDED encoder/decoder. The available PyRTL [RTL library documentation](https://pyrtl.readthedocs.io/en/latest/rtllib.html), [register/memory documentation](https://pyrtl.readthedocs.io/en/latest/regmem.html), and the Intel [ROHD-HCL component list](https://github.com/intel/rohd-hcl/blob/main/doc/README.md) were used as references.

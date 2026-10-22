import pyrtl
import random


a = pyrtl.Input(1, "a")
b = pyrtl.Input(1, "b")
c = pyrtl.Input(1, "c")

s = pyrtl.Output(1,"s")
cout = pyrtl.Output(1, "cout")

s <<= a ^ b ^ c
cout <<= (a & b) | (a & c) | (b & c)
print("--- One Bit Adder Implementation ---")
print(pyrtl.working_block())
sim = pyrtl.Simulation()
for cycle in range(15):
    sim.step(
         {"a": random.randrange(2), "b": random.randrange(2), "c": random.randrange(2)}
    )
    print("\n--- One Bit Adder Simulation ---")
sim.tracer.render_trace(symbol_len=2)
for cycle in range(15):
    add_result = (
        sim.tracer.trace["a"][cycle]
        + sim.tracer.trace["b"][cycle]
        + sim.tracer.trace["c"][cycle]
    )
    python_sum = add_result & 0x1
    python_cout = (add_result >> 1) & 0x1
    if (
        python_sum != sim.tracer.trace["s"][cycle]
        or python_cout != sim.tracer.trace["cout"][cycle]
    ):
        msg = "This Example is Broken!!!"
        raise Exception(msg)

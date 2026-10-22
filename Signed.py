import pyrtl
a = pyrtl.Input(bitwidth=2, name="a")
b = pyrtl.Input(bitwidth=2, name="b")

unsigned_s = pyrtl.Output(bitwidth=3, name="s")
unsigned_s<<= a+b

unsigned_inputs = {"a" : [0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3],
    "b": [0, 1, 2, 3, 0, 1, 2, 3, 0, 1, 2, 3, 0, 1, 2, 3]}
    
    sim = pyrtl.Simulation()
    sim.step_multiple(provided_inputs = unsigned_inputs)

    print(
    "Unsigned addition. Each cycle adds a different combination of numbers.\n"
    "unsigned_sum == a + b"
)
sim.tracer.render_trace(repr_func=int)
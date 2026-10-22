import pyrtl

x = pyrtl.Input(bitwidth=8, name="x")
y = pyrtl.Input(bitwidth=8, name="y")

gt = pyrtl.Output(bitwidth=8, name="f")
t = pyrtl.Output(bitwidth=1, name="d")

sum = x+y
gt <<= sum
t <<= sum>5

sim = pyrtl.Simulation()
sim.step_multiple({"x": [0, 1, 2, 3, 4], "y": [2, 2, 3, 3, 4]})

sim.tracer.render_trace()

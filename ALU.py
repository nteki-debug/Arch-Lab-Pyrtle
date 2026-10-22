import pyrtl

x = pyrtl.Input(bitwidth=8, name="x")
y = pyrtl.Input(bitwidth=8, name="y")

op = pyrtl.Input(bitwidth=2, name="op")
out = pyrtl.Output(bitwidth=8, name="out")
add = x+y
sub = x-y
an = x&y
o = x | y

out <<= pyrtl.select(op == 0, add, 
pyrtl.select(op == 1, sub, 
pyrtl.select(op == 2, an, o
)
)
)

sim = pyrtl.Simulation()
sim.step_multiple({'x':[1,2,3], 'y': [4,5,6], 'op': [1,2,3]})
sim.tracer.render_trace()
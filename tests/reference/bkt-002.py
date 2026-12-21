import cadquery as cq

# Parameters
flange_l, flange_w, thickness = (50, 30, 3)
hole_d = 6.6
hole_clr = 1.25 * hole_d
inner_fillet = 3.0

# Hole layout
hole_x = flange_l - (hole_clr + hole_d / 2)
hole_points = (hole_x, flange_w / 2)

# Base flange template
flange = (
    cq.Workplane("XY")
    .box(flange_l, flange_w, thickness, centered=False)
    .faces(">Z")
    .workplane()
    .center(*hole_points)
    .hole(hole_d)
)

# Position upright flange and union
upright = flange.rotate((0, 0, 0), (0, 1, 0), -90).translate((thickness, 0, 0))
bracket = flange.union(upright)

# Apply fillets
result = (
    bracket
    .edges("|Y")
    .edges(cq.NearestToPointSelector((thickness, flange_w / 2, thickness)))
    .fillet(inner_fillet)
    .edges("|Y")
    .edges(cq.NearestToPointSelector((0, flange_w / 2, 0)))
    .fillet(inner_fillet + thickness)
)

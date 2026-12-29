import cadquery as cq

# Parameters
flange_l, flange_w, thickness = (80, 100, 6)
hole_d = 11.0
hole_clr = 1.2 * hole_d
gusset_pct = 0.75
inner_fillet = 6.0

# Hole layout
hole_x = flange_l - (hole_clr + hole_d / 2)
hole_points = [
    (hole_x, flange_w / 4),
    (hole_x, 3 * flange_w / 4),
    (hole_clr + thickness + hole_d / 2, flange_w / 4),
    (hole_clr + thickness + hole_d / 2, 3 * flange_w / 4)
]

# Base flange template
flange = (
    cq.Workplane("XY")
    .box(flange_l, flange_w, thickness, centered=False)
    .faces(">Z")
    .workplane()
    .pushPoints(hole_points)
    .hole(hole_d)
)

flange_u = (
    cq.Workplane("XY")
    .box(flange_l, flange_w, thickness, centered=False)
    .faces(">Z")
    .workplane()
    .pushPoints(hole_points[:2])
    .hole(hole_d)
)


# Gusset
gusset1 = (
    cq.Workplane("XZ")
    .lineTo((flange_l - thickness) * gusset_pct, 0)
    .lineTo(0, (flange_l - thickness) * gusset_pct)
    .lineTo(0,0)
    .close()
    .extrude(-thickness)    
    .translate((thickness, 0, thickness))
)

gusset2 = (
    cq.Workplane("XZ")
    .lineTo((flange_l - thickness) * gusset_pct, 0)
    .lineTo(0, (flange_l - thickness) * gusset_pct)
    .lineTo(0,0)
    .close()
    .extrude(-thickness)    
    .translate((thickness, flange_w - thickness, thickness))
)

# Position upright flange and union
upright = flange_u.rotate((0, 0, 0), (0, 1, 0), -90).translate((thickness, 0, 0))
bracket = flange.union(upright).union(gusset1).union(gusset2)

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

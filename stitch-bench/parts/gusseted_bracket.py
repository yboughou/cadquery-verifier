import cadquery as cq

base_length = 82.0      # mm, along X
upright_height = 60.0   # mm, along Z
width = 50.0            # mm, along Y
thickness = 6.0         # mm, both plates
gusset_size = 36.0      # mm, each leg of the triangle
gusset_thickness = 6.0  # mm
hole_diameter = 9.0     # mm, clearance for M8
hole_spacing = 28.0     # mm, between centres
bend_radius = 4.0       # mm, inside corner

# L profile, drawn from the side and pulled across the width
result = (
    cq.Workplane("XZ")
    .polyline([
        (0, 0), (base_length, 0), (base_length, thickness),
        (thickness, thickness), (thickness, upright_height), (0, upright_height),
    ])
    .close()
    .extrude(width / 2, both=True)
)

# Inside corner radius
inside_corner = cq.NearestToPointSelector((thickness, 0, thickness))
result = result.edges("|Y").edges(inside_corner).fillet(bend_radius)

# Gusset down the middle
gusset = (
    cq.Workplane("XZ")
    .moveTo(thickness - 1, thickness - 1)
    .lineTo(thickness + gusset_size, thickness - 1)
    .lineTo(thickness - 1, thickness + gusset_size)
    .close()
    .extrude(gusset_thickness / 2, both=True)
)
result = result.union(gusset)

# Two holes in the base, two in the upright
result = (
    result.faces("<Z").workplane(centerOption="CenterOfBoundBox")
    .center(base_length / 2 - 16, 0)
    .pushPoints([(0, -hole_spacing / 2), (0, hole_spacing / 2)])
    .hole(hole_diameter)
)
result = (
    result.faces("<X").workplane(centerOption="CenterOfBoundBox")
    .center(0, upright_height / 2 - 14)
    .pushPoints([(-hole_spacing / 2, 0), (hole_spacing / 2, 0)])
    .hole(hole_diameter)
)

show_object(result, name="bracket")

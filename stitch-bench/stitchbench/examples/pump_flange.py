import cadquery as cq

flange_diameter = 80.0  # mm
flange_thickness = 10.0  # mm
bore = 25.0             # mm
bolt_circle = 60.0      # mm
bolt_count = 6
bolt_hole = 6.6         # mm, clearance for M6
hub_diameter = 42.0     # mm
hub_height = 18.0       # mm

flange = (
    cq.Workplane("XY")
    .circle(flange_diameter / 2)
    .extrude(flange_thickness)
    .faces(">Z").workplane()
    .circle(hub_diameter / 2)
    .extrude(hub_height)
    .faces(">Z").workplane()
    .hole(bore)
    .faces("<Z").workplane()
    .polarArray(bolt_circle / 2, 0, 360, bolt_count)
    .hole(bolt_hole)
)
flange = flange.faces(">Z").edges("%CIRCLE").chamfer(1.0)

show_object(flange, name="flange")

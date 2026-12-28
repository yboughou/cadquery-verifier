import cadquery as cq

length = 90.0      # mm
width = 45.0       # mm
thickness = 5.0    # mm
slot_length = 18.0  # mm, end to end
slot_width = 6.5   # mm
window = 20.0      # mm, sensor opening

# The Sketch API: build the whole profile, then extrude it once
plate = (
    cq.Workplane("XY")
    .sketch()
    .rect(length, width)
    .vertices().fillet(8)
    .reset()
    .rarray(length - 24, 1, 2, 1)
    .slot(slot_length - slot_width, slot_width, mode="s", angle=90)
    .reset()
    .rect(window, window, mode="s")
    .finalize()
    .extrude(thickness)
)

show_object(plate, name="plate", options={"color": "#7d9a8c"})

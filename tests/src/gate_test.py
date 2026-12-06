from verifier.geometry.gate import validity_gate
from cadquery.func import *
import cadquery as cq

def test_plate_holes():
    l, w, h = (100, 60, 10)
    hole_d = 10
    hole_diam = 8
    plate = cq.Workplane().box(l, w, h).rect(l - 2*hole_d, w-2*hole_d, forConstruction=True).vertices().circle(hole_diam/2).cutThruAll()
    result = cq.Compound.makeCompound([plate.val()])

    check = validity_gate(result)

    assert check["passed"] == True
    assert check["n_solids"] == 1

def test_plate_holes_solid():
    l, w, h = (100, 60, 10)
    hole_d = 10
    hole_diam = 8
    plate = cq.Workplane().box(l, w, h).rect(l - 2*hole_d, w-2*hole_d, forConstruction=True).vertices().circle(hole_diam/2).cutThruAll()
    result = plate.val().Solids()[0]

    check = validity_gate(result)

    assert check["passed"] == True
    assert check["n_solids"] == 1

def test_multiple_solids():
    box1 = cq.Workplane().box(1, 1, 1).val()
    box2 = cq.Workplane().center(x=4, y=4).box(2, 2, 2).val()
    result = cq.Compound.makeCompound([box1, box2])
    check = validity_gate(result)
    
    assert check["passed"] == False
    assert check["reason"] == f"2 separate solids; expected 1 solid (solids not touching?)"

def test_open_shell():
    face1 = plane(1,5)
    face6 = plane(1,5).move(z=5)
    face2 = plane(1,5).rotate((1, 0, 0), (0, 0, 0), 90).move(y=-2.5,z=2.5)
    face3 = plane(1,5).rotate((1, 0, 0), (0, 0, 0), 90).move(y=2.5,z=2.5)
    face4 = plane(5,5).rotate((0, 1, 0), (0, 0, 0), 90).move(x=-0.5,z=2.5)
    face5 = plane(5,5).rotate((0, 1, 0), (0, 0, 0), 90).move(x=0.5,z=2.5)
    result = cq.Solid.makeSolid(shell(face1, face2, face3, face4,face5))
    result = cq.Compound.makeCompound([result])

    check = validity_gate(result)
    assert check["passed"] == False
    assert check["reason"] ==  f"open shell: 1 of 1 shells has a gap in its surface"

def test_box_cavity():
    result = cq.Workplane().box(4, 4, 4)
    cavity = cq.Workplane().box(1,1,1)

    result = result.cut(cavity).val()
    result = cq.Compound.makeCompound([result])
    check = validity_gate(result)

    assert check["passed"] == True
    assert check["n_shells"] == 2


def test_thin_plate():
    box3 = cq.Workplane().box(1, 1, 0.005)
    result = cq.Compound.makeCompound([box3.val()])
    dims = (round(result.BoundingBox().xlen, 3), round(result.BoundingBox().ylen, 3), round(result.BoundingBox().zlen,3))
    dims_str = " x ".join(f"{d}" for d in dims)
    check = validity_gate(result)

    assert check["passed"] == False
    assert check["reason"] == f"implausible size ({dims_str}) mm (wrong units?)"

def test_long_plate():
    box3 = cq.Workplane().box(1, 1, 20000)
    result = cq.Compound.makeCompound([box3.val()])
    dims = (round(result.BoundingBox().xlen, 3), round(result.BoundingBox().ylen, 3), round(result.BoundingBox().zlen,3))
    dims_str = " x ".join(f"{d}" for d in dims)
    check = validity_gate(result)

    assert check["passed"] == False
    assert check["reason"] == f"implausible size ({dims_str}) mm (wrong units?)"

def test_no_solid():
    no_s = cq.Workplane().rect(3,4).val()
    result = cq.Compound.makeCompound([no_s])
    dims = (result.BoundingBox().xlen, result.BoundingBox().ylen, result.BoundingBox().zlen)
    check = validity_gate(result)

    assert check["passed"] == False
    assert check["reason"] == f"no solid produced found 0 faces and 1 wires"

def test_negative_vol():
    box_r = cq.Workplane().box(1,1,1).val()
    box_r = cq.Shape.cast(box_r.wrapped.Reversed())
    result = cq.Compound.makeCompound([box_r])
    vol = round(result.Solids()[0].Volume(), 3)
    check = validity_gate(result)

    assert check["passed"] == False
    assert check["reason"] == f"zero or negative volume got {vol} (inside-out solid?)"


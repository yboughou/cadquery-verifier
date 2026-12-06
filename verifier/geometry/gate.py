import cadquery as cq
from OCP.BRep import BRep_Tool

def validity_gate(shape):

    check = {
        "passed": True,
        "reason": "",
        "n_solids": None, 
        "n_shells": None,
        "n_wires": None,
        "n_faces": None, 
        "volume": None, 
        "bbox_dims": None,
        }
    
    if isinstance(shape, (cq.occ_impl.shapes.Compound)):
        solids = shape.Solids()
    elif isinstance(shape, (cq.occ_impl.shapes.Solid)):
        solids = [shape]
    else:
        check["passed"], check["reason"] = (False, "Result is not cq.occ_impl.shapes.Compound or cq.occ_impl.shapes.Solid instance")
        return check
    
    n_solids = len(solids)
    n_faces = len(shape.Faces())
    n_wires = len(shape.Wires())
    n_shells = len(shape.Shells())

    check["n_solids"] = n_solids
    check["n_faces"] = n_faces
    check["n_wires"] = n_wires
    check["n_shells"] = n_shells

    if n_solids == 0:
        check["passed"], check["reason"] = (False, f"no solid produced found {n_faces} faces and {n_wires} wires")
        return check

    if n_solids > 1:
        check["passed"], check["reason"] = (False, f"{n_solids} separate solids; expected 1 solid (solids not touching?)")
        return check

    s = solids[0]
    vol = round(s.Volume(), 3)
    check["volume"] = vol
    
    counter = 0
    for shell in s.Shells():
        if not BRep_Tool.IsClosed_s(shell.wrapped):
            counter += 1

    if counter > 0:   
        check["passed"], check["reason"] = (False, f"open shell: {counter} of {n_shells} shells has a gap in its surface")
        return check

    if not s.isValid():
        check["passed"], check["reason"] = (False, f"invalid B-Rep: kernel check failed")
        return check

    if vol <= 1e-6:
        check["passed"], check["reason"] = (False, f"zero or negative volume got {vol} (inside-out solid?)")
        return check

    dims = (round(s.BoundingBox().xlen, 3), round(s.BoundingBox().ylen, 3), round(s.BoundingBox().zlen,3))
    check["bbox_dims"] = dims
    
    if max(dims) > 10000 or min(dims)<0.01:
        dims_str = " x ".join(f"{d}" for d in dims)
        check["passed"], check["reason"] = (False, f"implausible size ({dims_str}) mm (wrong units?)")
        return check

    return check
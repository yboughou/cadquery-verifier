import cadquery as cq
from OCP.BRep import BRep_Tool

def check_validity(shape):
    if not isinstance(shape, (cq.occ_impl.shapes.Compound)):
        return ("FAIL", "Result is not cq.occ_impl.shapes.Compound instance")
    
    solids = shape.Solids()
    n_solids = len(solids)
    n_faces = len(shape.Faces())
    n_wires = len(shape.Wires())

    if n_solids == 0:
        return ("FAIL", f"no solid produced found {n_faces} faces and {n_wires} wires")
    
    if n_solids > 1:
        return ("FAIL", f"{n_solids} separate solids; expected 1 solid (solids not touching?)")
    
    s = solids[0]
    vol = s.Volume()

    if not s.isValid():
        return ("FAIL", f"invalid B-Rep: kernel check failed")
    
    for shell in s.Shells():
        if not BRep_Tool.IsClosed_s(shell.wrapped):
            return ("FAIL", f"open shell: the solid has a gap in its surface")
    
    if vol <= 1e-6:
        return ("FAIL", f"zero or negative volume got {vol:2f} (inside-out solid?)")
    
    dims = (s.BoundingBox().xlen, s.BoundingBox().ylen, s.BoundingBox().zlen)

    if max(dims) > 10000 or min(dims)<0.01:
        return ("FAIL", f"implausible size {dims} mm (wrong units?)")
    
    return ("PASS", [s, len(s.Shells())])
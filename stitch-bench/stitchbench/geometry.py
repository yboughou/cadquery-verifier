"""Turn OCCT shapes into plain numbers for the browser, and describe them in words."""
import math

import cadquery as cq
from cadquery import Vector


def r(x, n=4):
    x = round(float(x), n)
    return 0.0 if x == 0 else x


def vec(v, n=4):
    return [r(v.x, n), r(v.y, n), r(v.z, n)]


def polyline(edge):
    kind = edge.geomType()
    if kind == "LINE":
        n = 1
    elif kind in ("CIRCLE", "ELLIPSE"):
        a, b = edge.bounds()
        n = max(6, int(abs(b - a) / (2 * math.pi) * 64))
    else:
        n = 48
    try:
        pts = edge.positions([i / n for i in range(n + 1)])
    except Exception:
        return []
    return [c for p in pts for c in vec(p)]


def mesh_body(shape, quality=1.0):
    """Faces, edges and vertices of a shape. Index i always means shape.Faces()[i] etc."""
    diag = max(shape.BoundingBox().DiagonalLength, 1e-3)
    tol = diag * 0.0008 * quality
    shape.mesh(tol, 0.15)
    pos, idx, ranges = [], [], []
    for f in shape.Faces():
        start, base = len(idx), len(pos) // 3
        try:
            vs, ts = f.tessellate(tol, 0.15)
        except Exception:
            vs, ts = [], []
        for v in vs:
            pos += vec(v)
        for t in ts:
            idx += [base + t[0], base + t[1], base + t[2]]
        ranges.append([start, len(idx) - start])
    return {"positions": pos, "indices": idx, "faces": ranges,
            "edges": [polyline(e) for e in shape.Edges()],
            "vertices": [vec(Vector(*v.toTuple())) for v in shape.Vertices()]}


class Box:
    """Exact extents. CadQuery's own box is padded by a few microns once a part has been drawn."""

    def __init__(self, shape):
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
        b = Bnd_Box()
        BRepBndLib.AddOptimal_s(shape.wrapped, b, False, False)
        b.SetGap(0.0)
        (self.xmin, self.ymin, self.zmin, self.xmax, self.ymax, self.zmax) = b.Get()
        self.xlen, self.ylen, self.zlen = (self.xmax - self.xmin, self.ymax - self.ymin, self.zmax - self.zmin)


# -- describing single pieces ------------------------------------------------
def _axis(face_or_edge):
    try:
        g = face_or_edge._geomAdaptor()
        kind = face_or_edge.geomType()
        if kind == "CYLINDER":
            c = g.Cylinder() if hasattr(g, "Cylinder") else g.Cylinder
            ax, rad = c.Axis(), c.Radius()
        elif kind == "CIRCLE":
            c = g.Circle()
            ax, rad = c.Axis(), c.Radius()
        else:
            return None
        p, d = ax.Location(), ax.Direction()
        return Vector(p.X(), p.Y(), p.Z()), Vector(d.X(), d.Y(), d.Z()), rad
    except Exception:
        return None


def cylinder_info(face):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    c = BRepAdaptor_Surface(face.wrapped).Cylinder()
    p, d = c.Axis().Location(), c.Axis().Direction()
    org, ax, rad = Vector(p.X(), p.Y(), p.Z()), Vector(d.X(), d.Y(), d.Z()), c.Radius()
    # A hole's outward normal points towards its axis.
    ad = BRepAdaptor_Surface(face.wrapped)
    u = (ad.FirstUParameter() + ad.LastUParameter()) / 2
    v = (ad.FirstVParameter() + ad.LastVParameter()) / 2
    q = ad.Value(u, v)
    q = Vector(q.X(), q.Y(), q.Z())
    radial = (q - org) - ax * (q - org).dot(ax)
    hole = face.normalAt(q).dot(radial) < 0
    return {"origin": org, "axis": ax, "radius": rad, "hole": hole,
            "sweep": abs(ad.LastUParameter() - ad.FirstUParameter()),
            "length": abs(ad.LastVParameter() - ad.FirstVParameter())}


def circle_info(edge):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    c = BRepAdaptor_Curve(edge.wrapped).Circle()
    p, d = c.Axis().Location(), c.Axis().Direction()
    return {"origin": Vector(p.X(), p.Y(), p.Z()), "axis": Vector(d.X(), d.Y(), d.Z()),
            "radius": c.Radius()}


AXES = {"+X": Vector(1, 0, 0), "-X": Vector(-1, 0, 0), "+Y": Vector(0, 1, 0),
        "-Y": Vector(0, -1, 0), "+Z": Vector(0, 0, 1), "-Z": Vector(0, 0, -1)}


def direction(v):
    for name, a in AXES.items():
        if (v.normalized() - a).Length < 1e-5:
            return name
    n = v.normalized()
    return f"({n.x:.3f}, {n.y:.3f}, {n.z:.3f})"


def along(v):
    d = direction(v)
    return d[1:] if d[0] in "+-" else d


def fmt(x):
    s = f"{x:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def pt(v):
    return f"{fmt(v.x)}, {fmt(v.y)}, {fmt(v.z)}"


def describe(shape):
    """{'title', 'main': [[label, value]], 'more': [...]}; main is what you usually want."""
    t = shape.ShapeType()
    main, more = [], []
    if t == "Face":
        g = shape.geomType()
        c = shape.Center()
        if g == "PLANE":
            n = shape.normalAt()
            title = f"Flat face, facing {direction(n)}"
            bb = Box(shape)
            dims = sorted((d for d in (bb.xlen, bb.ylen, bb.zlen)), reverse=True)[:2]
            if direction(n)[0] in "+-":
                main.append(["Size", f"{fmt(dims[0])} × {fmt(dims[1])} mm"])
            main.append(["Area", f"{fmt(shape.Area())} mm²"])
            inner = len(shape.innerWires())
            if inner:
                main.append(["Openings", str(inner)])
        elif g == "CYLINDER":
            i = cylinder_info(shape)
            full = i["sweep"] > 2 * math.pi - 1e-4
            if full:
                title = "Hole" if i["hole"] else "Round boss"
                main.append(["Diameter", f"{fmt(2 * i['radius'])} mm"])
            else:
                title = "Inside radius" if i["hole"] else "Outside radius"
                main.append(["Radius", f"{fmt(i['radius'])} mm"])
            main.append(["Length", f"{fmt(i['length'])} mm"])
            main.append(["Axis", along(i["axis"])])
            more.append(["Area", f"{fmt(shape.Area())} mm²"])
        else:
            title = f"{g.capitalize()} face"
            main.append(["Area", f"{fmt(shape.Area())} mm²"])
        more.append(["Centre", pt(c)])
        more.append(["Edges", str(len(shape.Edges()))])
    elif t == "Edge":
        g = shape.geomType()
        if g == "LINE":
            d = shape.endPoint() - shape.startPoint()
            title = f"Straight edge along {along(d)}"
            main.append(["Length", f"{fmt(shape.Length())} mm"])
            more += [["From", pt(shape.startPoint())], ["To", pt(shape.endPoint())]]
        elif g == "CIRCLE":
            i = circle_info(shape)
            closed = shape.IsClosed()
            title = "Circle" if closed else "Arc"
            main.append(["Diameter", f"{fmt(2 * i['radius'])} mm"] if closed
                        else ["Radius", f"{fmt(i['radius'])} mm"])
            main.append(["Centre", pt(i["origin"])])
            more += [["Length", f"{fmt(shape.Length())} mm"], ["Axis", along(i["axis"])]]
        else:
            title = f"{g.capitalize()} edge"
            main.append(["Length", f"{fmt(shape.Length())} mm"])
    elif t == "Vertex":
        title = "Point"
        main.append(["Position", pt(shape.Center())])
    else:
        bb = Box(shape)
        title = "Solid" if t == "Solid" else f"{t}"
        main += [["Size", f"{fmt(bb.xlen)} × {fmt(bb.ylen)} × {fmt(bb.zlen)} mm"],
                 ["Volume", f"{fmt(shape.Volume())} mm³"]]
        n = len(shape.Solids())
        if n != 1:
            main.append(["Separate solids", str(n)])
        more += [["Surface area", f"{fmt(shape.Area())} mm²"],
                 ["Faces, edges", f"{len(shape.Faces())}, {len(shape.Edges())}"],
                 ["X range", f"{fmt(bb.xmin)} to {fmt(bb.xmax)}"],
                 ["Y range", f"{fmt(bb.ymin)} to {fmt(bb.ymax)}"],
                 ["Z range", f"{fmt(bb.zmin)} to {fmt(bb.zmax)}"]]
        try:
            if n:
                more.insert(0, ["Centre of mass", pt(cq.Shape.centerOfMass(shape))])
        except Exception:
            pass
    return {"title": title, "main": main, "more": more, "type": t.lower()}


# -- sketches and planes ------------------------------------------------------
def plane_info(plane, size=None):
    names = {"XY": cq.Plane.XY(), "XZ": cq.Plane.XZ(), "YZ": cq.Plane.YZ()}
    label = None
    for n, p in names.items():
        if abs(abs(p.zDir.dot(plane.zDir)) - 1) < 1e-6:
            off = plane.origin.dot(p.zDir)
            label = n if abs(off) < 1e-6 else f"{n} at {fmt(plane.origin.dot(_pos_axis(p.zDir)))}"
            if p.zDir.dot(plane.zDir) < 0:
                label += ", flipped"
    return {"origin": vec(plane.origin), "x": vec(plane.xDir, 6), "y": vec(plane.yDir, 6),
            "n": vec(plane.zDir, 6), "label": label or "Tilted plane",
            "main": [["Origin", pt(plane.origin)], ["Faces", direction(plane.zDir)],
                     ["Local X", direction(plane.xDir)]]}


def _pos_axis(v):
    return Vector(abs(v.x), abs(v.y), abs(v.z))


def wire_info(edges, plane, closed):
    """Recognise the usual profiles so the label says 'Circle Ø8.4', not '1 edge'."""
    kinds = [e.geomType() for e in edges]
    length = sum(e.Length() for e in edges)
    main, title = [], "Open path"
    centre = None
    if len(edges) == 1 and kinds[0] == "CIRCLE" and edges[0].IsClosed():
        i = circle_info(edges[0])
        title, centre = f"Circle ⌀{fmt(2 * i['radius'])}", i["origin"]
        main.append(["Diameter", f"{fmt(2 * i['radius'])} mm"])
    else:
        n = len(edges)
        lines = [e for e, k in zip(edges, kinds) if k == "LINE"]
        arcs = [e for e, k in zip(edges, kinds) if k == "CIRCLE"]
        bb = Box(cq.Compound.makeCompound(edges))
        centre = Vector((bb.xmin + bb.xmax) / 2, (bb.ymin + bb.ymax) / 2, (bb.zmin + bb.zmax) / 2)
        if closed and n == 4 and len(lines) == 4:
            d = [(e.endPoint() - e.startPoint()).normalized() for e in lines]
            if all(min(abs(d[0].dot(x)), abs(abs(d[0].dot(x)) - 1)) < 1e-5 for x in d):
                par = [e for e, x in zip(lines, d) if abs(x.dot(plane.xDir)) > 0.7072]
                oth = [e for e in lines if all(e is not p for p in par)]
                w, h = (par or lines)[0].Length(), (oth or lines)[0].Length()
                title = f"Rectangle {fmt(w)} × {fmt(h)}"
                main += [["Width", f"{fmt(w)} mm"], ["Height", f"{fmt(h)} mm"]]
        elif closed and n == 4 and len(lines) == 2 and len(arcs) == 2:
            rad = arcs[0].radius()
            title = f"Slot {fmt(lines[0].Length() + 2 * rad)} × {fmt(2 * rad)}"
            main += [["Overall length", f"{fmt(lines[0].Length() + 2 * rad)} mm"],
                     ["Width", f"{fmt(2 * rad)} mm"]]
        elif closed and n == 8 and len(lines) == 4 and len(arcs) == 4:
            rs = [a.radius() for a in arcs]
            corners = [plane.toLocalCoords(p) for e in edges for p in (e.startPoint(), e.endPoint())]
            w = max(c.x for c in corners) - min(c.x for c in corners)
            h = max(c.y for c in corners) - min(c.y for c in corners)
            square = all(min(abs(d.dot(plane.xDir)), abs(d.dot(plane.yDir))) < 1e-5
                         for d in ((e.endPoint() - e.startPoint()).normalized() for e in lines))
            if square and max(rs) - min(rs) < 1e-4:
                title = f"Rounded rectangle {fmt(w)} × {fmt(h)}, R{fmt(rs[0])}"
                main += [["Width", f"{fmt(w)} mm"], ["Height", f"{fmt(h)} mm"], ["Corner radius", f"{fmt(rs[0])} mm"]]
        elif closed and n == 3 and len(lines) == 3:
            sides = sorted(e.Length() for e in lines)
            title = "Triangle " + " × ".join(fmt(x) for x in sides)
            main.append(["Sides", ", ".join(fmt(x) for x in sides) + " mm"])
        if not main:
            title = f"Closed profile, {n} edges" if closed else f"Open path, {n} edge{'s' * (n != 1)}"
            main.append(["Length", f"{fmt(length)} mm"])
    more = [["Perimeter" if closed else "Length", f"{fmt(length)} mm"]]
    if centre is not None:
        lc = plane.toLocalCoords(centre)
        main.append(["Centre on plane", f"{fmt(lc.x)}, {fmt(lc.y)}"])
    main.append(["Closed", "Yes" if closed else "No, it can't be extruded yet"])
    if closed:
        try:
            w = cq.Wire.assembleEdges(edges)
            more.append(["Area inside", f"{fmt(cq.Face.makeFromWires(w).Area())} mm²"])
        except Exception:
            pass
    return {"title": title, "main": main, "more": more, "closed": closed,
            "lines": [polyline(e) for e in edges],
            "centre": vec(centre) if centre is not None else None}


# -- measuring ----------------------------------------------------------------
def _line_dir(s):
    if s.ShapeType() == "Edge" and s.geomType() == "LINE":
        return (s.endPoint() - s.startPoint()).normalized()


def _normal(s):
    if s.ShapeType() == "Face" and s.geomType() == "PLANE":
        return s.normalAt()


def _axis_of(s):
    if s.ShapeType() == "Face" and s.geomType() == "CYLINDER":
        i = cylinder_info(s)
        c = s.Center()
        return i["origin"] + i["axis"] * (c - i["origin"]).dot(i["axis"]), i["axis"]
    if s.ShapeType() == "Edge" and s.geomType() == "CIRCLE":
        i = circle_info(s)
        return i["origin"], i["axis"]


def measure(a, b):
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    d = BRepExtrema_DistShapeShape(a.wrapped, b.wrapped)
    p, q = d.PointOnShape1(1), d.PointOnShape2(1)
    p, q = Vector(p.X(), p.Y(), p.Z()), Vector(q.X(), q.Y(), q.Z())
    main, more = [["Shortest distance", f"{fmt(d.Value())} mm"]], []
    line = [vec(p), vec(q)]
    headline = f"{fmt(d.Value())} mm"

    ax, bx = _axis_of(a), _axis_of(b)
    if ax and bx:
        parallel = abs(abs(ax[1].dot(bx[1])) - 1) < 1e-6
        delta = bx[0] - ax[0]
        across = delta - ax[1] * delta.dot(ax[1])
        if parallel:
            main.insert(0, ["Centre to centre", f"{fmt(across.Length)} mm"])
            line, headline = [vec(ax[0]), vec(ax[0] + across)], f"{fmt(across.Length)} mm"
        else:
            main.append(["Between centres", f"{fmt(delta.Length)} mm"])
    elif ax or bx:
        (c, axis), other = (ax, b) if ax else (bx, a)
        if other.ShapeType() in ("Edge", "Face") and other.geomType() in ("LINE", "PLANE"):
            v = cq.Vertex.makeVertex(*c.toTuple())
            n = _normal(other)
            if n is not None:
                k = (other.Center() - c).dot(n)
                if abs(axis.dot(n)) < 1e-6:
                    main.insert(0, ["Centre to face", f"{fmt(abs(k))} mm"])
                    line, headline = [vec(c), vec(c + n * k)], f"{fmt(abs(k))} mm"
            else:
                ex = BRepExtrema_DistShapeShape(v.wrapped, other.wrapped)
                e = ex.PointOnShape2(1)
                main.insert(0, ["Centre to edge", f"{fmt(ex.Value())} mm"])
                line, headline = [vec(c), [r(e.X()), r(e.Y()), r(e.Z())]], f"{fmt(ex.Value())} mm"

    na, nb, la, lb = _normal(a), _normal(b), _line_dir(a), _line_dir(b)
    if na is not None and nb is not None:
        if abs(abs(na.dot(nb)) - 1) < 1e-6:
            gap = abs((b.Center() - a.Center()).dot(na))
            main.insert(0, ["Between faces", f"{fmt(gap)} mm"])
            if d.Value() < 1e-9 or abs(gap - d.Value()) > 1e-6:
                k = (b.Center() - a.Center()).dot(na)
                line = [vec(a.Center()), vec(a.Center() + na * k)]
            headline = f"{fmt(gap)} mm"
        else:
            ang = math.degrees(math.acos(max(-1, min(1, na.dot(nb)))))
            main.insert(0, ["Angle between normals", f"{fmt(ang)}°"])
            headline = f"{fmt(ang)}°"
    elif la is not None and lb is not None:
        ang = math.degrees(math.acos(min(1, abs(la.dot(lb)))))
        main.append(["Angle", "Parallel" if ang < 1e-4 else f"{fmt(ang)}°"])
    elif (na is not None and lb is not None) or (la is not None and nb is not None):
        n, l = (na, lb) if na is not None else (nb, la)
        main.append(["Angle to face", f"{fmt(math.degrees(math.asin(min(1, abs(n.dot(l))))))}°"])
    ca, cb = a.Center(), b.Center()
    dv = cb - ca
    more += [["ΔX, ΔY, ΔZ of centres", f"{fmt(dv.x)}, {fmt(dv.y)}, {fmt(dv.z)}"]]
    seen, uniq = set(), []
    for k, v in main:
        if v not in seen or not v.endswith("mm"):
            uniq.append([k, v])
        seen.add(v)
    return {"main": uniq, "more": more, "line": line, "headline": headline}

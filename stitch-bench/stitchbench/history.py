"""File each recorded step under the object it builds, and work out how objects feed each other."""
import ast


class Group:
    """One statement's worth of steps: `upright = flange_u.rotate(...).translate(...)`."""

    def __init__(self, gid, var, line, earlier):
        self.id, self.var, self.line = gid, var, line
        self.steps, self.nodes = [], set()
        self.uses = earlier  # ids of the earlier groups this one mentions
        self.args = {}       # step id -> ids of groups passed in as arguments (union(upright))
        self.shape = None


def build(source, steps):
    where, groups, latest = source.statements(), [], {}
    last_stmt = None
    for i, s in enumerate(steps):
        node = source.node_at(s.pos)
        st, var = where.get(id(node), (None, None))
        if not groups or st is not last_stmt or node is None or id(node) in groups[-1].nodes:
            if groups:
                latest[groups[-1].var] = groups[-1].id
            found = [n for n in ast.walk(st) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)] if st is not None else []
            names = [n.id for n in sorted(found, key=lambda n: (n.lineno, n.col_offset))]
            uses = list(dict.fromkeys(latest[n] for n in names if n in latest))
            groups.append(Group(len(groups), var or "unnamed", st.lineno if st is not None else s.pos[0], uses))
            last_stmt = st
        g = groups[-1]
        g.steps.append(i)
        if node is not None:
            g.nodes.add(id(node))
            args = [a.id for a in list(node.args) + [k.value for k in node.keywords] if isinstance(a, ast.Name)]
            joined = [latest[a] for a in args if a in latest]
            if joined:
                g.args[i] = joined
        if s.solid is not None:
            g.shape = s.solid
    return groups


def sources(groups, gid):
    """The separate objects that were joined to make this one. [itself] when nothing was joined."""
    g = groups[gid]
    if not g.args:
        if len(g.uses) == 1:
            up = sources(groups, g.uses[0])
            if len(up) > 1:
                return up
        return [gid]
    out = []
    for u in g.uses:
        out += sources(groups, u)
    out = list(dict.fromkeys(out))
    return out if len(out) > 1 else [gid]


def around(groups, step):
    """Groups finished before this step that are still waiting to be used: the rest of the scene."""
    now = next(g for g in groups if step in g.steps)
    done = [g for g in groups if g.id < now.id and g.shape is not None]
    used = {u for g in groups if g.id < now.id for u in g.uses}
    passed = {u for ids in now.args.values() for u in ids}
    base = [u for u in now.uses if u not in passed]
    joined = {u for i, ids in now.args.items() if i <= step for u in ids}
    newest = {}
    for g in done:
        newest[g.var] = g.id
    return now, [g for g in done if g.id not in used and g.id not in base and g.id not in joined
                 and newest[g.var] == g.id and g.var != now.var], [groups[i] for i in now.args.get(step, [])]


def face_owner(shape, candidates):
    """For each face of `shape`, the index in `candidates` of the object it came from, or -1."""
    import cadquery as cq
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
    from OCP.BRep import BRep_Tool

    boxes = [c.BoundingBox() for c in candidates]
    skins = [cq.Compound.makeCompound(c.Faces()) for c in candidates]
    out = []
    for f in shape.Faces():
        owner = -1
        try:
            vs, ts = f.tessellate(0.2, 0.3)
            a, b, c = max(ts, key=lambda t: (vs[t[1]] - vs[t[0]]).cross(vs[t[2]] - vs[t[0]]).Length)
            mid = (vs[a] + vs[b] + vs[c]) / 3
            pr = GeomAPI_ProjectPointOnSurf(mid.toPnt(), BRep_Tool.Surface_s(f.wrapped))
            if pr.NbPoints():
                q = pr.NearestPoint()
                mid = cq.Vector(q.X(), q.Y(), q.Z())
            v = cq.Vertex.makeVertex(*mid.toTuple())
            for i, (bb, skin) in enumerate(zip(boxes, skins)):
                if all(lo - 1e-3 <= x <= hi + 1e-3 for lo, x, hi in (
                        (bb.xmin, mid.x, bb.xmax), (bb.ymin, mid.y, bb.ymax), (bb.zmin, mid.z, bb.zmax))):
                    if BRepExtrema_DistShapeShape(v.wrapped, skin.wrapped).Value() < 1e-4:
                        owner = i
                        break
        except Exception:
            pass
        out.append(owner)
    return out


def fingerprint(step):
    """What a selector picked, in terms that shouldn't change when a part is only resized."""
    from .geometry import cylinder_info, direction
    if step.solid is None:
        return None
    picked = [o for o in step.objects if hasattr(o, "ShapeType") and o.ShapeType() in ("Face", "Edge")][:20]
    if not picked:
        return [f"{len(step.objects)} items"]

    def face(f):
        g = f.geomType()
        if g == "PLANE":
            return "flat " + direction(f.normalAt())
        if g == "CYLINDER":
            return "hole" if cylinder_info(f)["hole"] else "round"
        return g.lower()

    out = []
    for o in picked:
        if o.ShapeType() == "Face":
            out.append(face(o))
            continue
        near = o.ancestors(step.solid, "Face").Faces()
        text = o.geomType().lower() + " between " + " and ".join(sorted(face(f) for f in near))
        if len(near) == 2 and o.geomType() == "LINE" and all(f.geomType() == "PLANE" for f in near):
            text += ", inside corner" if inside_corner(o, *near) else ", outside corner"
        out.append(text)
    return sorted(out)


def inside_corner(edge, a, b):
    """True where two flat faces meet like the inside of an L. Steps a hair onto one face and looks back."""
    import cadquery as cq
    mid, along = edge.positionAt(0.5), edge.tangentAt(0.5)
    d = b.normalAt().cross(along).normalized() * 1e-3
    off = min((mid + d, mid - d), key=lambda p: cq.Vertex.makeVertex(*p.toTuple()).distance(b))
    return (off - mid).dot(a.normalAt()) > 1e-7


def holes(shape):
    """How many complete round holes there are. Drops when holes merge or run off an edge."""
    import math
    from .geometry import cylinder_info
    n = 0
    for f in shape.Faces():
        if f.geomType() == "CYLINDER":
            i = cylinder_info(f)
            n += i["hole"] and i["sweep"] > 2 * math.pi - 1e-4 and len(f.Wires()) <= 2
    return n

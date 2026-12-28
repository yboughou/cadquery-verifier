"""Work out CadQuery selectors that pick exactly what was clicked.

Every selector offered has been run against the real shape. Nothing is guessed.
"""
import cadquery as cq

from .geometry import fmt

FACE_TYPES = ["PLANE", "CYLINDER", "CONE", "SPHERE", "TORUS", "BSPLINE"]
EDGE_TYPES = ["LINE", "CIRCLE", "ELLIPSE", "BSPLINE"]
METHOD = {"face": "faces", "edge": "edges", "vertex": "vertices"}


def subshapes(shape, kind):
    return {"face": shape.Faces, "edge": shape.Edges, "vertex": shape.Vertices}[kind]()


class Picker:
    def __init__(self, shape):
        self.shape = shape
        self.wp = cq.Workplane("XY").newObject([shape])
        self.items = {k: subshapes(shape, k) for k in METHOD}
        self.lookup = {k: _index(v) for k, v in self.items.items()}
        self.atoms = {}

    def indices(self, kind, shapes):
        out = set()
        for s in shapes:
            i = _find(self.lookup[kind], s)
            if i is not None:
                out.add(i)
        return out

    def run(self, expr):
        """Evaluate '.faces(">Z").edges()' and say what it picked."""
        res = eval("wp" + expr, {"wp": self.wp, "cq": cq, "cadquery": cq})
        vals = res.vals()
        for kind, t in (("face", "Face"), ("edge", "Edge"), ("vertex", "Vertex")):
            if vals and all(isinstance(v, cq.Shape) and v.ShapeType() == t for v in vals):
                return kind, sorted(self.indices(kind, vals))
        if vals and all(isinstance(v, cq.Shape) for v in vals):
            es = [e for v in vals for e in v.Edges()]
            return "edge", sorted(self.indices("edge", es))
        return None, []

    # -- single-selector results, cached because they are combined many times --
    def atom_sets(self, kind):
        if kind in self.atoms:
            return self.atoms[kind]
        objs, out = self.items[kind], {}

        def test(text, cost):
            try:
                got = self.indices(kind, cq.StringSyntaxSelector(text).filter(list(objs)))
            except Exception:
                return
            if got:
                out[text] = (frozenset(got), cost)

        for ax in "XYZ":
            test(f">{ax}", 1), test(f"<{ax}", 1)
            if kind != "vertex":
                test(f"|{ax}", 1.2), test(f"#{ax}", 1.6)
            if kind == "face":
                test(f"+{ax}", 1.3), test(f"-{ax}", 1.3)
        if kind != "vertex":
            for t in FACE_TYPES if kind == "face" else EDGE_TYPES:
                test(f"%{t}", 1.4)
            for ax in "XYZ":
                for i in (-2, -3, 1, 2):
                    test(f">{ax}[{i}]", 2.4)
        self.atoms[kind] = out
        return out

    def suggest(self, kind, idxs):
        """Exact matches first (most robust at the top), then wider groups that include them."""
        want, exact, wider = frozenset(idxs), {}, {}

        def offer(expr, got, cost):
            if got == want:
                if expr not in exact or exact[expr] > cost:
                    exact[expr] = cost
            elif want < got and len(got) < max(len(self.items[kind]), 2):
                key = got
                if key not in wider or wider[key][1] > cost:
                    wider[key] = (expr, cost)

        m, atoms = METHOD[kind], self.atom_sets(kind)
        for t, (got, c) in atoms.items():
            offer(f'.{m}("{t}")', got, c)
        useful = [(t, g, c) for t, (g, c) in atoms.items() if want <= g]
        for i, (t1, g1, c1) in enumerate(useful):
            for t2, g2, c2 in useful[i + 1:]:
                both = g1 & g2
                if len(both) < min(len(g1), len(g2)):
                    offer(f'.{m}("{t1} and {t2}")', both, c1 + c2 + 1.2)
        for t1, g1, c1 in useful:
            if len(g1) == len(self.items[kind]):
                continue
            for t2, (g2, c2) in atoms.items():
                if g1 - g2 == want and g2 & g1:
                    offer(f'.{m}("({t1}) exc ({t2})")', want, c1 + c2 + 5)
        if len(want) > 1:
            parts = [(t, g, c) for t, (g, c) in atoms.items() if g < want]
            for i, (t1, g1, c1) in enumerate(parts):
                for t2, g2, c2 in parts[i + 1:]:
                    if g1 | g2 == want:
                        offer(f'.{m}("{t1} or {t2}")', want, c1 + c2 + 1.4)

        if kind != "face":
            self._via_faces(kind, want, offer)
        self._by_size(kind, want, offer)

        ranked = sorted(exact.items(), key=lambda x: (x[1], len(x[0])))
        if not any(c < 8 for _, c in ranked):
            ranked += [(e, 20) for e in self._by_position(kind, sorted(want))]
        out = []
        for e, c in ranked[:16]:
            if self._verified(e, kind, want):
                out.append({"expr": e, "count": len(want), "fragile": c >= 20})
            if len(out) == 4:
                break
        groups = []
        for got, (e, c) in sorted(wider.items(), key=lambda x: (x[1][1], len(x[0])))[:12]:
            if self._verified(e, kind, got):
                groups.append({"expr": e, "count": len(got), "ids": sorted(got)})
            if len(groups) == 4:
                break
        return {"exact": out, "wider": groups}

    def _via_faces(self, kind, want, offer):
        """'the circles on the top face' style two-step selections."""
        m = METHOD[kind]
        inner = ["", "%CIRCLE", "%LINE", ">X", "<X", ">Y", "<Y", ">Z", "<Z", "|X", "|Y", "|Z",
                 "|X and >Y", "|X and <Y", "|Y and >X", "|Y and <X", "|Z and >X", "|Z and <X"]
        if kind == "vertex":
            inner = ["", ">X", "<X", ">Y", "<Y", ">Z", "<Z", ">X and >Y", ">X and <Y",
                     "<X and >Y", "<X and <Y", ">X and >Z", ">X and <Z", "<X and >Z", "<X and <Z",
                     ">Y and >Z", ">Y and <Z", "<Y and >Z", "<Y and <Z"]
        singles = [(t, g, c) for t, (g, c) in self.atom_sets("face").items() if len(g) <= 4]
        for t, g, c in singles:
            subs, seen = [], set()
            for i in g:
                for s in subshapes(self.items["face"][i], kind):
                    j = _find(self.lookup[kind], s)
                    if j is not None and j not in seen:
                        seen.add(j)
                        subs.append((j, s))
            if not want <= seen:
                continue
            shapes = [s for _, s in subs]
            for sel in inner:
                if sel:
                    try:
                        got = self.indices(kind, cq.StringSyntaxSelector(sel).filter(shapes))
                    except Exception:
                        continue
                else:
                    got = seen
                if want <= got:
                    arg = f'"{sel}"' if sel else ""
                    offer(f'.faces("{t}").{m}({arg})', frozenset(got),
                          c + 1.1 + (0.9 if sel else 0) + (1.2 if " and " in sel else 0))

    def _by_size(self, kind, want, offer):
        objs = self.items[kind]
        tests = []
        if kind == "face":
            tests = [("cq.selectors.AreaNthSelector", n) for n in (-1, 0, -2, 1)]
            tests += [("cq.selectors.RadiusNthSelector", n) for n in (0, -1, 1)]
        elif kind == "edge":
            tests = [("cq.selectors.RadiusNthSelector", n) for n in (0, -1, 1, -2)]
            tests += [("cq.selectors.LengthNthSelector", n) for n in (-1, 0)]
        for name, n in tests:
            try:
                sel = getattr(cq.selectors, name.rsplit(".", 1)[1])(n)
                got = frozenset(self.indices(kind, sel.filter(list(objs))))
            except Exception:
                continue
            offer(f".{METHOD[kind]}({name}({n}))", got, 6)

    def _by_position(self, kind, ids):
        """Last resort: fixed coordinates. Always works now, may not after a resize."""
        if len(ids) > 8:
            return []
        m, near = METHOD[kind], []
        for i in ids:
            c = self.items[kind][i].Center()
            near.append(f"cq.NearestToPointSelector(({fmt(c.x)}, {fmt(c.y)}, {fmt(c.z)}))")
        out = [f".{m}({' + '.join(near)})"]
        if len(ids) == 1 and kind != "vertex":
            # Concentric circles share a centre, so narrow by radius first.
            for n in range(12):
                out.append(f".{m}(cq.selectors.RadiusNthSelector({n})).{m}({near[0]})")
        return out

    def _verified(self, expr, kind, want):
        try:
            k, got = self.run(expr)
        except Exception:
            return False
        return k == kind and frozenset(got) == want


def _index(shapes):
    d = {}
    for i, s in enumerate(shapes):
        d.setdefault(s.hashCode(), []).append((i, s))
    return d


def _find(index, s):
    for i, o in index.get(s.hashCode(), ()):
        if o.isSame(s):
            return i

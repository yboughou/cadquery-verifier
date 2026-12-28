"""Record every CadQuery call a script makes, so each one can be replayed as a step.

Only calls written in the user's script are recorded. Calls CadQuery makes to
itself (fillet calling newObject, for example) are ignored.
"""
import functools
import sys
import types

import cadquery as cq

SCRIPT = "<part>"

SELECT = {"faces", "edges", "wires", "vertices", "solids", "shells", "compounds",
          "end", "first", "last", "item", "filter", "sort", "tag", "ancestors", "siblings",
          "add", "newObject", "reset", "select", "delete"}
PLANE = {"Workplane", "workplane", "center", "transformed", "workplaneFromTagged",
         "copyWorkplane", "sketch", "Sketch", "finalize", "split_plane"}
SKETCH = {"rect", "circle", "ellipse", "ellipseArc", "polyline", "polygon", "slot2D", "line",
          "lineTo", "hLine", "vLine", "hLineTo", "vLineTo", "polarLine", "polarLineTo",
          "moveTo", "move", "threePointArc", "sagittaArc", "radiusArc", "tangentArcPoint",
          "spline", "bezier", "parametricCurve", "close", "wire", "offset2D", "rarray",
          "polarArray", "pushPoints", "eachpoint", "each", "mirrorX", "mirrorY", "placeSketch",
          "toPending", "consolidateWires", "interpPlate"}


def kind_of(name, is_sketch):
    if name in PLANE:
        return "plane"
    if is_sketch:
        return "select" if name in SELECT else "sketch"
    if name in SELECT:
        return "select"
    if name in SKETCH:
        return "sketch"
    return "feature"


class Step:
    __slots__ = ("name", "kind", "pos", "objects", "solid", "wires", "edges", "plane",
                 "error", "sketch_faces", "var")

    def __init__(self, name, kind, pos):
        self.name, self.kind, self.pos = name, kind, pos
        self.objects, self.solid, self.wires, self.edges = [], None, [], []
        self.plane, self.error, self.sketch_faces, self.var = None, None, [], None


class Tracer:
    MAX_STEPS = 600

    def __init__(self, on_call=None):
        self.depth = 0
        self.active = False
        self.steps = []
        self.on_call = on_call or (lambda line: None)
        self._install(cq.Workplane)
        self._install(cq.Sketch)
        for cls in (cq.Shape, cq.Vertex, cq.Edge, cq.Wire, cq.Face, cq.Shell, cq.Solid, cq.Compound):
            self._install_direct(cls)

    # -- wrapping -----------------------------------------------------------
    def _install(self, cls):
        names = set()
        for klass in cls.__mro__:
            if klass is not object:
                names |= {n for n, v in vars(klass).items() if callable(v)}
        for n in names:
            if n.startswith("_") and n != "__init__":
                continue
            raw = cls.__dict__.get(n) or getattr(cls, n)
            if isinstance(raw, (staticmethod, classmethod, type)):
                continue
            setattr(cls, n, self._wrap(cls, n, getattr(cls, n)))

    def _wrap(self, cls, name, fn):
        tracer = self
        label = cls.__name__ if name == "__init__" else name

        @functools.wraps(fn)
        def wrapper(obj, *a, **k):
            if not tracer.active or tracer.depth:
                return fn(obj, *a, **k)
            frame = sys._getframe(1)
            if frame.f_code.co_filename != SCRIPT:
                return fn(obj, *a, **k)
            pos = _position(frame)
            tracer.on_call(pos[0])
            tracer.depth += 1
            try:
                res = fn(obj, *a, **k)
                out = obj if name == "__init__" else res
                if isinstance(out, (cq.Workplane, cq.Sketch)):
                    tracer._record(label, cls, pos, out)
                return res
            except Exception as exc:
                step = Step(label, kind_of(label, cls is cq.Sketch), pos)
                step.error = str(exc) or type(exc).__name__
                tracer._snapshot(step, obj)
                tracer.steps.append(step)
                raise
            finally:
                tracer.depth -= 1

        return wrapper

    def _install_direct(self, cls):
        """The layer just above OCC: Solid.makeBox(...), shape.fuse(...). Kept to plain functions."""
        for name, raw in list(vars(cls).items()):
            if name.startswith("_") or name in ("cast", "copy", "mesh", "geomType", "hashCode"):
                continue
            kind = type(raw) if isinstance(raw, (classmethod, staticmethod)) else None
            fn = raw.__func__ if kind else raw
            if isinstance(fn, types.FunctionType):
                w = self._wrap_direct(cls, name, fn, bool(kind))
                setattr(cls, name, kind(w) if kind else w)

    def _wrap_direct(self, cls, name, fn, on_class):
        tracer = self
        label = f"{cls.__name__}.{name}" if on_class else name

        @functools.wraps(fn)
        def wrapper(*a, **k):
            if not tracer.active or tracer.depth:
                return fn(*a, **k)
            frame = sys._getframe(1)
            if frame.f_code.co_filename != SCRIPT:
                return fn(*a, **k)
            pos = _position(frame)
            tracer.on_call(pos[0])
            tracer.depth += 1
            try:
                res = fn(*a, **k)
                if isinstance(res, cq.Shape) and len(tracer.steps) < tracer.MAX_STEPS:
                    step = Step(label, "occ", pos)
                    step.objects = [res]
                    if res.Solids():
                        step.solid = res
                    elif res.ShapeType() == "Wire":
                        step.wires = [res]
                    elif res.ShapeType() == "Edge":
                        step.edges = [res]
                    elif res.ShapeType() in ("Face", "Shell"):
                        step.sketch_faces = res.Faces()
                    tracer.steps.append(step)
                return res
            except Exception as exc:
                step = Step(label, "occ", pos)
                step.error = str(exc) or type(exc).__name__
                tracer.steps.append(step)
                raise
            finally:
                tracer.depth -= 1

        return wrapper

    # -- recording ----------------------------------------------------------
    def _record(self, label, cls, pos, out):
        if len(self.steps) >= self.MAX_STEPS:
            return
        step = Step(label, kind_of(label, cls is cq.Sketch), pos)
        self._snapshot(step, out)
        self.steps.append(step)

    def _snapshot(self, step, out):
        """Keep references to the state. Tessellation happens later, on demand."""
        try:
            if isinstance(out, cq.Sketch):
                self._snapshot_sketch(step, out)
            elif isinstance(out, cq.Workplane):
                step.objects = list(out.objects)
                step.plane = out.plane
                step.wires = list(out.ctx.pendingWires)
                step.edges = list(out.ctx.pendingEdges)
                for o in out.objects:
                    if isinstance(o, cq.Sketch):
                        step.sketch_faces += [f.moved(l) for l in o.locs for f in o._faces.Faces()]
                try:
                    step.solid = out.findSolid()
                except ValueError:
                    step.solid = None
        except Exception:  # a half-built object must never break the user's script
            pass

    def _snapshot_sketch(self, step, sk):
        parent = sk.parent if isinstance(sk.parent, cq.Workplane) else None
        locs = sk.locs or [cq.Location()]
        step.plane = parent.plane if parent is not None else cq.Plane.XY()
        step.sketch_faces = [f.moved(l) for l in locs for f in sk._faces.Faces()]
        step.edges = [e.moved(l) for l in locs for e in sk._edges]
        step.wires = [w.moved(l) for l in locs for w in sk._wires]
        sel = getattr(sk, "_selection", None) or []
        step.objects = [o.moved(locs[0]) for o in sel if isinstance(o, cq.Shape)]
        if parent is not None:
            try:
                step.solid = parent.findSolid()
            except ValueError:
                pass


def _position(frame):
    """(line, col, end line, end col) of the call being made; columns are UTF-8 bytes."""
    line = frame.f_lineno
    try:
        import itertools
        p = next(itertools.islice(frame.f_code.co_positions(), frame.f_lasti // 2, None))
        if None not in p:
            return (p[0], p[2], p[1], p[3])
    except (AttributeError, StopIteration):
        pass
    return (line, None, None, None)

"""The CadQuery process. Kept separate so a kernel crash or endless loop can't take the app down."""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import traceback


def main():
    out = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    inp = os.fdopen(os.dup(0), "r", encoding="utf-8")
    os.dup2(2, 1)  # anything the kernel prints must not corrupt the protocol
    sys.stdin = io.StringIO("")

    def send(msg):
        out.write(json.dumps(msg) + "\n")
        out.flush()

    engine = Engine(lambda line: send({"at": line}))
    send({"ready": True})
    for raw in inp:
        req = json.loads(raw)
        try:
            res = getattr(engine, "do_" + req["op"])(**req.get("args", {}))
            send({"ok": True, "result": res})
        except UserError as e:
            send({"ok": False, "error": str(e)})
        except Exception as e:
            traceback.print_exc()
            send({"ok": False, "error": plain(e)})


class UserError(Exception):
    pass


HINTS = [
    ("Cannot find a solid on the stack", "This operation needs an existing solid. Create one first, for example with box() or extrude()."),
    ("No pending wires present", "There is no closed sketch waiting to be used. Draw one first, for example with rect() or circle()."),
    ("BRep_API: command not done", "The geometry kernel couldn't build this. A radius or chamfer larger than the neighbouring faces is the usual cause."),
    ("StdFail_NotDone", "The geometry kernel couldn't build this. A radius or chamfer larger than the neighbouring faces is the usual cause."),
    ("Fillets requires that edges be selected", "The selector found no edges. Check it in the selector box."),
    ("Chamfer requires that edges be selected", "The selector found no edges. Check it in the selector box."),
    ("If multiple objects selected, they all must be planar", "workplane() needs flat faces that lie in one plane. Narrow the selection to one flat face."),
    ("Workplane object must have at least one", "The selector before this found nothing."),
    ("Cannot build face(s): wires not planar", "The sketch isn't flat, so it can't be turned into a face."),
]


def plain(e):
    text = str(e).strip() or type(e).__name__
    for key, hint in HINTS:
        if key in text or key in type(e).__name__:
            return f"{hint} ({text.splitlines()[0]})"
    return text


class Engine:
    def __init__(self, progress):
        import cadquery as cq
        from . import geometry, history, selecting, source, tracing
        self.h, self.groups = history, []
        self.cq, self.g, self.sel, self.src, self.tr = cq, geometry, selecting, source, tracing
        self.tracer = tracing.Tracer(progress)
        self.steps, self.shown, self.pickers = [], [], {}
        self.source, self.ns = None, {}

    # -- running ------------------------------------------------------------
    def do_run(self, code, folder):
        t0 = time.time()
        self.steps, self.shown, self.pickers, self.source, self.groups = [], [], {}, None, []
        try:
            self.source = src = self.src.Source(code)
        except SyntaxError as e:
            return {"error": {"message": f"Python can't read this line: {e.msg}", "line": e.lineno or 1},
                    "steps": [], "bodies": [], "dims": [], "calc": [], "groups": [], "output": "", "seconds": 0}
        shown, self.ns = [], {}

        def show_object(obj, name=None, options=None, **kw):
            frame = sys._getframe(1)
            shown.append((obj, name, {**(options or {}), **kw}, frame.f_lineno))

        ns = {"__name__": "__main__", "__file__": os.path.join(folder, "part.py"), "cq": self.cq,
              "show_object": show_object, "show": show_object, "debug": show_object,
              "log": lambda *a: print(*a)}
        for m, v in list(sys.modules.items()):  # pick up edits to the user's own helper files
            if own_module(getattr(v, "__file__", None), folder):
                del sys.modules[m]
        if folder not in sys.path:
            sys.path.insert(0, folder)
        buf, err = io.StringIO(), None
        tr = self.tracer
        tr.steps, tr.depth, tr.active = [], 0, True
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                exec(compile(code, self.tr.SCRIPT, "exec"), ns)
        except SystemExit:
            pass
        except BaseException as e:
            line = 1
            for f in traceback.extract_tb(e.__traceback__):
                if f.filename == self.tr.SCRIPT:
                    line = f.lineno
            err = {"message": plain(e), "line": line, "type": type(e).__name__}
        finally:
            tr.active = False
        self.steps, self.ns = tr.steps, ns
        self._collect(shown, ns, src)
        self.groups = self.h.build(src, self.steps)
        steps = [self._step_summary(i, s) for i, s in enumerate(self.steps)]
        return {"error": err, "steps": steps, "dims": src.dimensions(),
                "calc": src.calculated(ns), "groups": self._group_summary(),
                "bodies": [self._body_summary(i) for i in range(len(self.shown))],
                "output": buf.getvalue()[-20000:], "seconds": round(time.time() - t0, 2)}

    def _collect(self, shown, ns, src):
        cq, where = self.cq, src.shown()
        if not shown:
            # Nothing shown explicitly: use `result`, or the last thing that was built.
            names = src.last_assigned()
            names.sort(key=lambda n: n[0] != "result")
            for n, line in names:
                if isinstance(ns.get(n), (cq.Workplane, cq.Shape, cq.Assembly, cq.Sketch)):
                    where = {line: {"var": n, "line": line + 1, "end": line}}
                    shown = [(ns[n], n, {}, line)]
                    break
        for obj, name, opts, line in shown:
            info = where.get(line, {})
            color, alpha = parse_color(cq, opts)
            if isinstance(obj, cq.Assembly):
                for shape, nm, loc, col in obj:
                    c = col.toTuple() if col else None
                    self._add(shape.moved(loc),
                              nm.split("/")[-1], hexcolor(c) if c else color,
                              c[3] if c else alpha, None, None, group=name or obj.name)
                continue
            shape, base = None, info.get("var")
            if isinstance(obj, cq.Workplane):
                vals = [v for v in obj.vals() if isinstance(v, cq.Shape)]
                sk = [f.moved(l) for v in obj.vals() if isinstance(v, cq.Sketch)
                      for l in v.locs for f in v._faces.Faces()]
                vals += sk
                if vals and all(v.Solids() for v in vals):
                    shape = vals[0] if len(vals) == 1 else cq.Compound.makeCompound(vals)
                else:
                    try:
                        shape = obj.findSolid()
                        if base:
                            base = f'cq.Workplane("XY").newObject([{base}.findSolid()])'
                    except ValueError:
                        shape = cq.Compound.makeCompound(vals) if vals else None
            elif isinstance(obj, cq.Sketch):
                shape, base = obj._faces, None
            elif isinstance(obj, cq.Shape):
                shape = obj
                base = f'cq.Workplane("XY").newObject([{base}])' if base else None
            if shape is not None:
                self._add(shape, name or info.get("var") or f"Object {len(self.shown) + 1}",
                          color, alpha, base, info)

    def _add(self, shape, name, color, alpha, base, info, group=None):
        self.shown.append({"shape": shape, "name": str(name), "color": color, "alpha": alpha,
                           "base": base, "var": (info or {}).get("var") if base else None,
                           "line": (info or {}).get("line"), "group": group})

    def _step_summary(self, i, s):
        info = self.source.call_info(s.pos)
        d = {"id": i, "name": s.name, "kind": s.kind, "line": info["line"], "args": info["args"],
             "error": plain(Exception(s.error)) if s.error else None,
             "count": len(s.objects), "solid": s.solid is not None}
        return d

    def _group_summary(self):
        by_id = {g.id: g for g in self.groups}
        return [{"id": g.id, "var": g.var, "line": g.line, "steps": g.steps, "solid": g.shape is not None,
                 "uses": list(dict.fromkeys(by_id[u].var for u in g.uses if by_id[u].var != g.var)),
                 "joins": {i: [by_id[u].var for u in ids] for i, ids in g.args.items()}} for g in self.groups]

    def _origins(self, shape, gid, only=None):
        """Colour information: which original object each face of a joined part came from."""
        ids = [i for i in self.h.sources(self.groups, gid) if self.groups[i].shape is not None]
        if len(ids) < 2 or len(shape.Faces()) > 400:
            return None
        own = self.h.face_owner(shape, [self.groups[i].shape for i in ids])
        names = [self.groups[i].var for i in ids]
        return {"names": [n for i, n in enumerate(names) if i in own], "faces": [names[i] if i >= 0 else None for i in own]}

    def _final_group(self, var):
        return next((g.id for g in reversed(self.groups) if g.var == var and g.shape is not None), None)

    def _body_summary(self, i):
        b = self.shown[i]
        return {"id": i, "name": b["name"], "color": b["color"], "alpha": b["alpha"], "assembly": b["group"],
                "canEdit": bool(b["base"] and b["line"]), "var": b["var"]}

    # -- scenes ---------------------------------------------------------------
    def do_scene(self, step=None, origin=True):
        """What to draw: the finished part (step=None) or the model as it was at one step."""
        g = self.g
        if step is None:
            bodies = []
            for i, b in enumerate(self.shown):
                m = g.mesh_body(b["shape"])
                gid = self._final_group(b["var"]) if b["var"] else None
                bodies.append({**self._body_summary(i), **m, "valid": safe_valid(b["shape"]),
                               "origin": self._origins(b["shape"], gid) if origin and gid is not None else None})
            return {"bodies": bodies, "sketches": [], "planes": self._planes(), "picked": None}
        s = self.steps[step]
        now, waiting, joining = self.h.around(self.groups, step)
        bodies = []
        if s.solid is not None:
            bodies.append({"id": 0, "name": now.var, "origin": self._origins(s.solid, now.id) if now.args else None, "color": None, "alpha": 1,
                           "assembly": None, "canEdit": False, **g.mesh_body(s.solid), "valid": True})
        picked = {"kind": None, "ids": [], "points": []}
        if s.solid is not None:
            p = self._picker({"step": step, "body": 0})
            shapes = [o for o in s.objects if isinstance(o, self.cq.Shape)]
            for kind, t in (("face", "Face"), ("edge", "Edge"), ("vertex", "Vertex")):
                if shapes and all(o.ShapeType() == t for o in shapes):
                    picked["kind"], picked["ids"] = kind, sorted(p.indices(kind, shapes))
            if shapes and all(o.ShapeType() == "Wire" for o in shapes):
                es = [e for o in shapes for e in o.Edges()]
                picked["kind"], picked["ids"] = "edge", sorted(p.indices("edge", es))
        for o in s.objects:
            if isinstance(o, self.cq.Vector):
                picked["points"].append(g.vec(o))
            elif isinstance(o, self.cq.Location):
                picked["points"].append(list(o.toTuple()[0]))
        sketches = self._sketches(s)
        plane = g.plane_info(s.plane) if s.plane is not None else None
        others, seen = [], [box_key(s.solid)] if s.solid is not None else []
        for o in waiting:
            key = box_key(o.shape)
            if key not in seen:  # a copy sitting exactly on top of another would only flicker
                seen.append(key)
                others.append({"name": o.var, **g.mesh_body(o.shape), "centre": centre(o.shape)})
        return {"bodies": bodies, "sketches": sketches, "planes": [plane] if plane else [], "picked": picked,
                "others": others, "joining": [{"name": o.var, "centre": centre(o.shape)} for o in joining if o.shape is not None]}

    def _sketches(self, s):
        g, plane, out = self.g, s.plane or self.cq.Plane.XY(), []

        def attempt(edges, closed):
            try:
                out.append(g.wire_info(edges, plane, closed))
            except Exception:
                pass

        for f in s.sketch_faces:
            for w in f.Wires():
                attempt(w.Edges(), True)
        wires = list(s.wires)
        if s.kind == "sketch":
            wires += [o for o in s.objects if isinstance(o, self.cq.Shape) and o.ShapeType() == "Wire"
                      and not any(o.isSame(w) for w in wires)]
        for w in wires:
            attempt(w.Edges(), w.IsClosed())
        if s.edges:
            attempt(list(s.edges), False)
        return out[:200]

    def _planes(self):
        """Each distinct work plane the script used, with the step that introduced it."""
        out, seen = [], set()
        for i, s in enumerate(self.steps):
            if s.kind != "plane" or s.plane is None or s.error:
                continue
            p = self.g.plane_info(s.plane)
            key = (tuple(p["origin"]), tuple(p["n"]), tuple(p["x"]))
            if key not in seen:
                seen.add(key)
                out.append({**p, "step": i})
        return out[:60]

    # -- picking, selectors, measuring ------------------------------------------
    def _shape(self, ref):
        if ref.get("step") is None:
            return self.shown[ref["body"]]["shape"]
        return self.steps[ref["step"]].solid

    def _picker(self, ref):
        key = (ref.get("step"), ref["body"])
        if key not in self.pickers:
            if len(self.pickers) > 40:
                self.pickers.clear()
            self.pickers[key] = self.sel.Picker(self._shape(ref))
        return self.pickers[key]

    def _piece(self, ref):
        if ref["kind"] == "body":
            return self._shape(ref)
        return self._picker(ref).items[ref["kind"]][ref["id"]]

    def do_inspect(self, ref):
        s = self._piece(ref)
        d = self.g.describe(s)
        d["valid"] = safe_valid(s) if ref["kind"] == "body" else None
        d["flat"] = ref["kind"] == "face" and s.geomType() == "PLANE"
        d["normal"] = self.g.vec(s.normalAt(), 6) if d["flat"] else None
        return d

    def do_suggest(self, refs):
        ref = refs[0]
        same = all(q["kind"] == ref["kind"] and q["body"] == ref["body"] for q in refs)
        if not same or ref["kind"] == "body":
            return {"exact": [], "wider": []}
        return self._picker(ref).suggest(ref["kind"], [q["id"] for q in refs])

    def do_select(self, expr, body=0, step=None):
        """Try a selector the user typed. Accepts >Z, faces(">Z") or a whole chain."""
        e = expr.strip()
        if not e:
            return {"kind": None, "ids": []}
        if "(" not in e.split('"')[0] or e[0] in "<>|#+-%(":
            e = '.faces("%s")' % e.replace('"', "'")
        elif not e.startswith("."):
            e = "." + e
        try:
            kind, ids = self._picker({"step": step, "body": body}).run(e)
        except Exception as ex:
            raise UserError("CadQuery can't read that selector: " + str(ex).splitlines()[0])
        return {"kind": kind, "ids": ids, "expr": e}

    def do_measure(self, a, b):
        return self.g.measure(self._piece(a), self._piece(b))

    # -- adding features ----------------------------------------------------------
    def do_feature(self, body, selector, op, values):
        """Build the line of code, run it on the real shape, and only then hand it over."""
        b = self.shown[body]
        if not b["base"] or not b["line"]:
            raise UserError("Features can only be added to something shown as show_object(name).")
        v = Values(values, self.ns)
        tail = selector + build_feature(op, v, self._kind_of(selector, body))
        return self._try_tail(b, tail, f"{b['var']} = {b['base']}{tail}")

    def _try_tail(self, b, tail, code):
        """Run the new operation on the real shape. The user's file only changes if it works."""
        cq = self.cq
        env = {**self.ns, "wp": cq.Workplane("XY").newObject([b["shape"]]), "cq": cq}
        try:
            new = eval("(wp" + tail + ")", env).findSolid()
        except Exception as e:
            raise UserError("That didn't work on this part, so nothing was changed. " + plain(e))
        if not safe_valid(new) or new.Volume() <= 0:
            raise UserError("That would leave a broken solid, so nothing was changed. Try a smaller size.")
        dv = new.Volume() - b["shape"].Volume()
        if abs(dv) < 1e-6:
            raise UserError("That wouldn't change the part. Check the position and size.")
        return {"line": b["line"], "code": code, "change": round(dv, 3)}

    # -- drawing on a face --------------------------------------------------------
    def do_face_plane(self, body, selector):
        """The plane a drawing on this face will use, plus the points worth snapping to."""
        cq, g = self.cq, self.g
        p = self._picker({"body": body})
        wp = eval("wp" + selector, {"wp": p.wp, "cq": cq})
        face = wp.val()
        plane = wp.workplane(centerOption="CenterOfBoundBox").plane
        snaps = [[0.0, 0.0, "centre"]]
        for e in face.Edges():
            if e.geomType() == "CIRCLE":
                c = plane.toLocalCoords(g.circle_info(e)["origin"])
                snaps.append([g.r(c.x), g.r(c.y), "circle centre"])
            elif e.geomType() == "LINE":
                c = plane.toLocalCoords(e.Center())
                snaps.append([g.r(c.x), g.r(c.y), "middle of edge"])
        for v in face.Vertices():
            c = plane.toLocalCoords(v.Center())
            snaps.append([g.r(c.x), g.r(c.y), "corner"])
        pts = [plane.toLocalCoords(self.cq.Vector(*v.toTuple())) for v in face.Vertices()] or [cq.Vector()]
        size = max([abs(q.x) for q in pts] + [abs(q.y) for q in pts] + [face.BoundingBox().DiagonalLength / 2])
        return {**g.plane_info(plane), "snaps": snaps, "size": g.r(size)}

    def do_draw(self, body, selector, shapes, op, depth):
        """Turn shapes drawn on a face into CadQuery."""
        b = self.shown[body]
        if not b["base"] or not b["line"]:
            raise UserError("Features can only be added to something shown as show_object(name).")
        if not shapes:
            raise UserError("Draw at least one shape first.")
        rows = ['.workplane(centerOption="CenterOfBoundBox")']
        for sh in shapes:
            rows += draw_rows(sh, self.ns)
        d = Values({"depth": depth}, self.ns)
        if op == "boss":
            rows.append(f".extrude({d.size('depth')})")
        elif d.blank("depth"):
            rows.append(".cutThruAll()")
        else:
            rows.append(f".cutBlind({d.negative('depth')})")
        tail = selector + "".join(rows)
        body_code = "\n".join("    " + r for r in rows)
        return self._try_tail(b, tail, f"{b['var']} = (\n    {b['base']}{selector}\n{body_code}\n)")

    # -- trying a range of values -----------------------------------------------------
    def do_sweep(self, code, folder, values):
        """Rebuild with some dimensions changed. Returns the picture too, but leaves the open part alone."""
        keep = (self.steps, self.shown, self.pickers, self.source, self.ns, self.groups)
        try:
            dims = {d["name"]: d for d in self.src.Source(code).dimensions()}
            missing = [n for n in values if n not in dims]
            if missing:
                raise UserError(f"{missing[0]} isn't in the code any more.")
            lines = code.split("\n")
            for name in sorted(values, key=lambda n: dims[n]["span"], reverse=True):
                l1, c1, l2, c2 = dims[name]["span"]
                v = float(values[name])
                text = repr(int(v)) if dims[name]["int"] and v.is_integer() else repr(v)
                lines[l1 - 1] = lines[l1 - 1][:c1] + text + lines[l2 - 1][c2:]
            r = self.do_run("\n".join(lines), folder)
            if r["error"]:
                return {"ok": False, "message": r["error"]["message"], "line": r["error"]["line"]}
            if not self.shown:
                return {"ok": False, "message": "Nothing was made."}
            shapes = [b["shape"] for b in self.shown]
            ok = all(safe_valid(s) for s in shapes)
            picks = []
            for i, s in enumerate(self.steps):
                nxt = self.steps[i + 1] if i + 1 < len(self.steps) else None
                narrowed = nxt is not None and nxt.name in ("faces", "edges")
                if s.kind == "select" and s.name in ("faces", "edges") and not narrowed:  # judge only what gets used
                    try:
                        picks.append([r["steps"][i]["line"], self.h.fingerprint(s)])
                    except Exception:
                        picks.append([r["steps"][i]["line"], None])
            out = {"ok": ok, "volume": round(sum(s.Volume() for s in shapes), 3),
                   "solids": sum(len(s.Solids()) for s in shapes), "picks": picks,
                   "holes": sum(self.h.holes(s) for s in shapes),
                   "checks": self.do_checks(folder)}
            if not ok:
                out["message"] = "It builds, but the solid has geometry errors."
            out["scene"] = self.do_scene(origin=False)
            return out
        finally:
            self.steps, self.shown, self.pickers, self.source, self.ns, self.groups = keep

    def do_vocab(self):
        """Method names, signatures and first lines of the docs, for completion in the editor."""
        import inspect
        out = {}
        cq, plane = self.cq, self.tr.PLANE
        for cls in (cq.Workplane, cq.Sketch, cq.Assembly, cq.Solid, cq.Face, cq.Wire, cq.Edge, cq.Compound, cq.Shell, cq.Vertex):
            for n in dir(cls):
                f = getattr(cls, n)
                if n.startswith("_") or not callable(f):
                    continue
                try:
                    ps = list(inspect.signature(f).parameters.values())[1:]
                    sig = ", ".join(p.name if p.default is p.empty else f"{p.name}={p.default!r}" for p in ps)
                except (TypeError, ValueError):
                    sig = "…"
                doc = (inspect.getdoc(f) or "").split("\n\n")[0].replace("\n", " ")[:220]
                group = "plane" if n in plane else "fluent" if cls in (cq.Workplane, cq.Sketch, cq.Assembly) else "occ"
                if group == "occ" and any(o["group"] == "occ" for o in out.get(n, [])):
                    continue
                out.setdefault(n, []).append({"on": cls.__name__, "group": group, "sig": sig[:160], "doc": doc})
        return out

    def _kind_of(self, selector, body):
        return self._picker({"body": body}).run(selector)[0]

    # -- the user's own checks ---------------------------------------------------------
    def do_checks(self, folder):
        """Run check(shape, dims) from checks.py in the parts folder, if there is one."""
        path = os.path.join(folder, "checks.py")
        if not os.path.exists(path) or not self.shown:
            return {"found": os.path.exists(path), "rows": []}
        with open(path, encoding="utf-8") as f:
            code = f.read()
        shapes = [b["shape"] for b in self.shown]
        shape = shapes[0] if len(shapes) == 1 else self.cq.Compound.makeCompound(shapes)
        shape = shape.copy()  # a drawn shape carries a mesh, which pads CadQuery's BoundingBox()
        dims = {d["name"]: d["value"] for d in self.source.dimensions()}
        rows = []
        try:
            ns = {"__name__": "checks", "__file__": path, "cq": self.cq}
            with contextlib.redirect_stdout(io.StringIO()):
                exec(compile(code, path, "exec"), ns)
                for r in ns["check"](shape, dims):
                    name, ok, *note = r
                    rows.append({"name": str(name), "ok": bool(ok), "note": str(note[0]) if note else ""})
        except KeyError as e:
            return {"found": True, "rows": rows, "error": "checks.py needs a function called check(shape, dims)."
                    if e.args == ("check",) and "check" not in ns else f"checks.py stopped: {e!r}"}
        except Exception as e:
            line = next((f.lineno for f in reversed(traceback.extract_tb(e.__traceback__)) if f.filename == path), None)
            return {"found": True, "rows": rows, "error": f"checks.py stopped{f' at line {line}' if line else ''}: {e}"}
        return {"found": True, "rows": rows}

    # -- turning a value into a dimension -------------------------------------------------
    def do_promote(self, code, span, name):
        """Replace a number in the script with a named dimension defined at the top."""
        import ast
        import keyword
        if not name.isidentifier() or keyword.iskeyword(name):
            raise UserError("Use letters, numbers and underscores, starting with a letter.")
        src = self.src.Source(code)
        if any(isinstance(n, ast.Name) and n.id == name for n in ast.walk(src.tree)):
            raise UserError(f"{name} is already used in this script.")
        l1, c1, l2, c2 = span
        if l1 != l2:
            raise UserError("Only a single number can become a dimension.")
        lines = code.split("\n")
        value = lines[l1 - 1][c1:c2]
        try:
            if self.src.number(ast.parse(value.strip(), mode="eval").body) is None:
                raise ValueError
        except (ValueError, SyntaxError):
            raise UserError("Only a single number can become a dimension.")
        dims = [d for d in src.dimensions() if d["span"][0] < l1]
        if dims:
            # Join the first block of dimensions rather than one defined further down.
            at = dims[0]["span"][0]
            rows = {d["span"][0] for d in dims}
            while at + 1 in rows:
                at += 1
        else:
            at = max([n.end_lineno for n in src.tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) and n.end_lineno < l1], default=0)
        lines[l1 - 1] = lines[l1 - 1][:c1] + name + lines[l1 - 1][c2:]
        lines.insert(at, f"{name} = {value.strip()}  # mm" if dims else f"\n{name} = {value.strip()}  # mm")
        return {"code": "\n".join(lines)}

    # -- export ---------------------------------------------------------------------
    def do_export(self, fmt):
        if not self.shown:
            raise UserError("There's nothing to export yet. Run the part first.")
        cq = self.cq
        shapes = [b["shape"] for b in self.shown]
        shape = shapes[0] if len(shapes) == 1 else cq.Compound.makeCompound(shapes)
        fd, path = tempfile.mkstemp(suffix="." + fmt)
        os.close(fd)
        cq.exporters.export(cq.Workplane("XY").newObject([shape]), path)
        return {"path": path}


def own_module(path, folder):
    """True for the user's helper files, not packages in a .venv that happens to sit inside the folder."""
    if not path:
        return False
    norm = lambda p: os.path.normcase(os.path.abspath(p))
    path, folder = norm(path), norm(folder)
    inside = lambda p, d: p.startswith(d.rstrip(os.sep) + os.sep)
    here = norm(os.path.dirname(__file__))
    parts = path.split(os.sep)
    return inside(path, folder) and not inside(path, here) and not inside(path, norm(sys.prefix)) \
        and "site-packages" not in parts and "dist-packages" not in parts


def box_key(shape):
    b = shape.BoundingBox()
    return tuple(round(x, 1) for x in (b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax))


def centre(shape):
    b = shape.BoundingBox()
    return [round(x, 4) for x in ((b.xmin + b.xmax) / 2, (b.ymin + b.ymax) / 2, (b.zmin + b.zmax) / 2)]


class Values:
    """Form values: plain numbers, or sums using the script's own names, like width / 2."""

    def __init__(self, raw, ns):
        self.raw, self.ns = raw, ns

    def blank(self, key):
        return str(self.raw.get(key) if self.raw.get(key) is not None else "").strip() == ""

    def get(self, key):
        import ast
        text = str(self.raw.get(key) if self.raw.get(key) is not None else "").strip() or "0"
        try:
            tree = ast.parse(text, mode="eval")
        except SyntaxError:
            raise UserError(f"“{text}” isn't a number or a sum.")
        allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Name, ast.Load, ast.Constant,
                   ast.Add, ast.Sub, ast.Mult, ast.Div, ast.USub, ast.UAdd)
        for n in ast.walk(tree):
            if not isinstance(n, allowed) or (isinstance(n, ast.Constant) and type(n.value) not in (int, float)):
                raise UserError(f"“{text}” isn't a number or a sum.")
            if isinstance(n, ast.Name) and type(self.ns.get(n.id)) not in (int, float):
                raise UserError(f"There's no dimension called {n.id}.")
        try:
            x = float(eval(compile(tree, "value", "eval"), {"__builtins__": {}}, dict(self.ns)))
        except ZeroDivisionError:
            raise UserError(f"“{text}” divides by zero.")
        if x != x or abs(x) > 1e6:
            raise UserError("Enter a sensible number.")
        if isinstance(tree.body, (ast.Constant, ast.UnaryOp)) and not any(isinstance(n, ast.Name) for n in ast.walk(tree)):
            from .geometry import fmt
            return fmt(x), x, True
        return text, x, isinstance(tree.body, ast.Name)

    def size(self, key):
        code, x, _ = self.get(key)
        if x <= 0:
            raise UserError("Sizes must be greater than zero.")
        return code

    def negative(self, key):
        code, x, simple = self.get(key)
        if x <= 0:
            raise UserError("Sizes must be greater than zero.")
        return f"-{code}" if simple else f"-({code})"

    def half(self, key):
        from .geometry import fmt
        code, x, simple = self.get(key)
        if x <= 0:
            raise UserError("Sizes must be greater than zero.")
        if simple and not code.isidentifier():
            return fmt(x / 2)
        return f"{code} / 2" if simple else f"({code}) / 2"

    def neg(self, key):
        code, x, simple = self.get(key)
        if simple and not code.isidentifier():
            from .geometry import fmt
            return fmt(-x)
        return f"-{code}" if simple else f"-({code})"


def build_feature(op, v, kind):
    edges = ".edges()" if kind == "face" else ""
    if op == "fillet":
        return f"{edges}.fillet({v.size('size')})"
    if op == "chamfer":
        return f"{edges}.chamfer({v.size('size')})"
    if kind != "face":
        raise UserError("Select a flat face for this.")
    if op == "shell":
        return f".shell({v.negative('size')})"
    on = '.workplane(centerOption="CenterOfBoundBox")'
    (x, xv, _), (y, yv, _) = v.get("x"), v.get("y")
    if (x, y) != ("0", "0"):
        on += f".center({x}, {y})"
    through = v.blank("depth")
    if op == "hole":
        return f"{on}.hole({v.size('size')}{'' if through else ', ' + v.size('depth')})"
    round_ = v.raw.get("shape") == "circle"
    shape = f".circle({v.half('size')})" if round_ else f".rect({v.size('size')}, {v.size('height')})"
    if op == "boss":
        return f"{on}{shape}.extrude({v.size('depth')})"
    if op == "pocket":
        return f"{on}{shape}." + ("cutThruAll()" if through else f"cutBlind({v.negative('depth')})")
    raise UserError("Unknown feature.")


def draw_rows(sh, ns):
    v, kind = Values(sh, ns), sh.get("kind")
    if kind == "path":
        pts = [Values({"x": p[0], "y": p[1]}, ns) for p in sh.get("points", [])]
        if len(pts) < 3:
            raise UserError("A closed shape needs at least three corners.")
        return [".polyline([" + ", ".join(f"({p.get('x')[0]}, {p.get('y')[0]})" for p in pts) + "]).close()"]
    x, y = v.get("x")[0], v.get("y")[0]
    pts = [(x, y)]
    if sh.get("mirror") in ("x", "both") and v.get("x")[1] != 0:
        pts.append((v.neg("x"), y))
    if sh.get("mirror") in ("y", "both") and v.get("y")[1] != 0:
        pts += [(px, v.neg("y")) for px, _ in list(pts)]
    at = ".pushPoints([" + ", ".join(f"({a}, {b})" for a, b in pts) + "])"
    if kind == "circle":
        return [at + f".circle({v.half('size')})"]
    if kind == "rect":
        return [at + f".rect({v.size('size')}, {v.size('height')})"]
    if kind == "slot":
        if v.get("size")[1] <= v.get("height")[1]:
            raise UserError("A slot's length must be greater than its width.")
        ang = v.get("angle")[0]
        return [at + f".slot2D({v.size('size')}, {v.size('height')}{'' if ang == '0' else ', ' + ang})"]
    raise UserError("Unknown shape.")


def safe_valid(s):
    try:
        return bool(s.isValid())
    except Exception:
        return False


def hexcolor(c):
    c = [x * 255 if isinstance(x, float) and x <= 1 else x for x in c[:3]]
    return "#" + "".join(f"{max(0, min(255, round(x))):02x}" for x in c)


def parse_color(cq, opts):
    c, alpha = opts.get("color"), 1 - float(opts.get("alpha", 0) or 0)
    if c is None:
        return None, alpha
    try:
        if isinstance(c, str):
            if c.startswith("#"):
                return c[:7], alpha
            return hexcolor(cq.Color(c).toTuple()), alpha
        if isinstance(c, cq.Color):
            t = c.toTuple()
            return hexcolor(t), t[3]
        return hexcolor(c), alpha
    except Exception:
        return None, alpha


if __name__ == "__main__":
    main()

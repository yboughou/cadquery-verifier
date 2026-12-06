"""Count which CadQuery calls a set of scripts actually uses.

Static only: scripts are parsed with ast and never executed.

Usage (stdlib only):
    python usage_scan.py PATH [PATH ...] -o usage.json [--repo ~/cadquery-verifier]

PATH can be
    a directory         every *.py inside it (recursive), e.g. CADPrompt
    a .json / .jsonl    chat format {"messages":[{"role":..,"content":..}, ..]}
                        (CAD-Coder), or records with a code-like field
    a .csv              needs --field NAME for the code column
Use --field to name the code field if the automatic guess is wrong.
--repo points at your cadquery-verifier checkout so the scan also counts how
many scripts your screen_source() accepts, and why it rejects the rest.
"""
import argparse, ast, collections, csv, json, re, statistics, sys
from pathlib import Path

CODE_FIELDS = ("code", "cadquery", "cadquery_code", "completion", "output", "response", "answer", "script")
FENCE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)


# ----------------------------------------------------------------- loading
def strip_fence(text):
    m = FENCE.search(text)
    return m.group(1) if m else text


def code_from_record(rec, field=None):
    if field and isinstance(rec, dict) and field in rec:
        return rec[field]
    if isinstance(rec, dict) and isinstance(rec.get("messages"), list):
        msgs = [m for m in rec["messages"] if m.get("role") == "assistant"]
        return msgs[-1]["content"] if msgs else None
    if isinstance(rec, dict):
        for k in CODE_FIELDS:
            if isinstance(rec.get(k), str):
                return rec[k]
    return None


def load_scripts(paths, field=None, glob="*.py"):
    out = []
    for p in map(Path, paths):
        files = sorted(p.rglob("*")) if p.is_dir() else [p]
        if p.is_dir():
            files = [f for f in files if f.suffix != ".py" or f.match(glob)]
        for f in files:
            if f.suffix == ".py":
                out.append((str(f), f.read_text(errors="replace")))
            elif f.suffix == ".json":
                data = json.loads(f.read_text())
                data = data if isinstance(data, list) else data.get("data", [data])
                out += [(f"{f.name}[{i}]", c) for i, r in enumerate(data) if (c := code_from_record(r, field))]
            elif f.suffix == ".jsonl":
                for i, line in enumerate(f.open()):
                    if line.strip() and (c := code_from_record(json.loads(line), field)):
                        out.append((f"{f.name}[{i}]", c))
            elif f.suffix == ".csv":
                csv.field_size_limit(10**9)
                for i, r in enumerate(csv.DictReader(f.open(newline=""))):
                    if c := code_from_record(r, field):
                        out.append((f"{f.name}[{i}]", c))
    return [(n, strip_fence(c)) for n, c in out]


# ---------------------------------------------------------- type guessing
# CadQuery chains do not say what they are working on, so we guess the type of
# the receiver from where the chain starts: cq.Workplane(...) -> "Workplane".
CLASSES = {"Workplane", "Sketch", "Assembly", "Solid", "Compound", "Shell", "Face", "Wire", "Edge",
           "Vertex", "Vector", "Location", "Plane", "Shape"}


class Scan(ast.NodeVisitor):
    def __init__(self):
        self.cq_aliases = set()      # names bound to the cadquery module
        self.cq_names = {}           # local name -> cadquery name (from cadquery import X)
        self.modules = set()
        self.env = {}                # variable -> guessed type
        self.calls = []              # (type, method)
        self.dotted = []             # "cq.exporters.export"
        self.inner = set()           # attribute nodes that are part of a longer dotted name

    # which cadquery class does this expression start from?
    def type_of(self, node):
        if isinstance(node, ast.Name):
            if node.id in self.cq_names and self.cq_names[node.id] in CLASSES:
                return self.cq_names[node.id]
            return self.env.get(node.id)
        if isinstance(node, ast.Call):
            f = node.func
            # cq.Workplane(...)  /  Workplane(...)
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in self.cq_aliases and f.attr in CLASSES:
                return f.attr
            if isinstance(f, ast.Name) and self.cq_names.get(f.id) in CLASSES:
                return self.cq_names[f.id]
            # cq.Solid.makeBox(...)  -> a Solid
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Attribute) and isinstance(f.value.value, ast.Name) \
                    and f.value.value.id in self.cq_aliases and f.value.attr in CLASSES:
                return f.value.attr
            if isinstance(f, ast.Attribute) and f.attr in ("val", "vals", "toOCC", "findSolid"):
                return "Shape"                        # leaves the fluent chain: a plain shape now
            if isinstance(f, ast.Attribute):          # method call: keep the receiver's type
                return self.type_of(f.value)
        if isinstance(node, ast.Attribute):
            return self.type_of(node.value)
        if isinstance(node, ast.Subscript):
            return self.type_of(node.value)
        return None

    def visit_Import(self, n):
        for a in n.names:
            root = a.name.split(".")[0]
            if root == "cadquery":
                self.cq_aliases.add(a.asname or root)
            self.modules.add(root)

    def visit_ImportFrom(self, n):
        root = (n.module or "").split(".")[0]
        self.modules.add(root)
        if root == "cadquery":
            for a in n.names:
                self.cq_names[a.asname or a.name] = a.name

    def visit_Assign(self, n):
        self.generic_visit(n)
        t = self.type_of(n.value)
        if t:
            for tgt in n.targets:
                if isinstance(tgt, ast.Name):
                    self.env[tgt.id] = t

    def visit_AnnAssign(self, n):
        self.generic_visit(n)
        if n.value is not None and isinstance(n.target, ast.Name):
            t = self.type_of(n.value) or (self.type_of(n.annotation) if isinstance(n.annotation, ast.Attribute) and n.annotation.attr in CLASSES else None)
            if t:
                self.env[n.target.id] = t

    def visit_Attribute(self, n):
        # dotted references that start at the cadquery module: cq.exporters.export, cq.Vector ...
        if id(n) in self.inner:                 # cq.exporters inside cq.exporters.export: count once
            return self.generic_visit(n)
        parts, cur = [], n
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr); cur = cur.value
            if isinstance(cur, ast.Attribute):
                self.inner.add(id(cur))
        if isinstance(cur, ast.Name) and cur.id in self.cq_aliases:
            self.dotted.append("cq." + ".".join(reversed(parts[-3:])))
        self.generic_visit(n)

    def visit_Call(self, n):
        f = n.func
        if isinstance(f, ast.Attribute):
            t = self.type_of(f.value)
            base = f.value
            is_mod = isinstance(base, ast.Name) and (base.id in self.cq_aliases or base.id in self.modules)
            root = base
            while isinstance(root, ast.Attribute):
                root = root.value
            from_cq = isinstance(root, ast.Name) and root.id in self.cq_aliases
            if isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name) \
                    and base.value.id in self.cq_aliases and base.attr in CLASSES:
                self.calls.append((base.attr, f.attr))            # cq.Solid.makeBox(...)
            elif from_cq:
                pass                                              # cq.Workplane(...), cq.exporters.export(...): see dotted
            elif t:
                self.calls.append((t, f.attr))
            elif is_mod:
                self.calls.append(("module:" + base.id, f.attr))
            else:
                self.calls.append(("?", f.attr))
        self.generic_visit(n)


def chain_methods(tree, scan):
    """Method names along each fluent chain, outermost call last."""
    seen, chains = set(), []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and id(n) not in seen:
            names, cur = [], n
            while isinstance(cur, ast.Call) and isinstance(cur.func, ast.Attribute):
                seen.add(id(cur))
                t = scan.type_of(cur.func.value)
                root = cur.func.value
                if isinstance(root, ast.Name) and root.id in scan.cq_aliases:
                    names.append(f"cq.{cur.func.attr}")          # the chain starts here: cq.Workplane(...)
                else:
                    names.append(f"{t or '?'}.{cur.func.attr}")
                cur = cur.func.value
            if len(names) > 1:
                chains.append(list(reversed(names)))
    return chains


# ------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("-o", "--out", default="usage.json")
    ap.add_argument("--field")
    ap.add_argument("--glob", default="*.py", help="which .py files to take from a directory, e.g. Python_Code.py")
    ap.add_argument("--repo", help="cadquery-verifier checkout, to also run screen_source()")
    ap.add_argument("--name", default="")
    a = ap.parse_args()

    screen = None
    if a.repo:
        sys.path.insert(0, str(Path(a.repo).expanduser()))
        from verifier.runner.screen import screen_source as screen

    scripts = load_scripts(a.paths, a.field, a.glob)
    calls, scripts_with = collections.Counter(), collections.defaultdict(set)
    dotted, dotted_with = collections.Counter(), collections.defaultdict(set)
    bigrams, planes, modules, last_var = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    screen_ok, screen_err, parse_err, lines = 0, collections.Counter(), [], []
    n_parsed = n_result = 0

    for i, (name, src) in enumerate(scripts):
        lines.append(len(src.splitlines()))
        try:
            tree = ast.parse(src)
        except SyntaxError as e:
            parse_err.append(f"{name}: {e.msg} (line {e.lineno})")
            continue
        n_parsed += 1
        sc = Scan()
        sc.visit(tree)
        sc.visit(tree)           # second pass so variables assigned late are typed
        sc.calls, sc.dotted = [], []
        sc.visit(tree)
        for t, m in sc.calls:
            calls[f"{t}.{m}"] += 1; scripts_with[f"{t}.{m}"].add(i)
        for d in sc.dotted:
            dotted[d] += 1; dotted_with[d].add(i)
        for mod in sc.modules:
            modules[mod] += 1
        for ch in chain_methods(tree, sc):
            for x, y in zip(ch, ch[1:]):
                bigrams[(x, y)] += 1
        for n in ast.walk(tree):     # first positional literal of Workplane("XY")
            if isinstance(n, ast.Call) and sc.type_of(n) == "Workplane" and isinstance(n.func, ast.Attribute) \
                    and n.func.attr == "Workplane" and n.args and isinstance(n.args[0], ast.Constant):
                planes[str(n.args[0].value)] += 1
        assigned = [t.id for s in tree.body if isinstance(s, (ast.Assign, ast.AnnAssign))
                    for t in (s.targets if isinstance(s, ast.Assign) else [s.target]) if isinstance(t, ast.Name)]
        if assigned:
            last_var[assigned[-1]] += 1
        n_result += "result" in assigned
        if screen:
            errs, _ = screen(src)
            if errs:
                screen_err[re.sub(r"\d+", "N", str(errs[0]))[:110]] += 1
            else:
                screen_ok += 1

    def table(counter, with_):
        return {k: {"calls": v, "scripts": len(with_[k])} for k, v in counter.most_common()}

    out = {
        "source": a.name or ", ".join(a.paths),
        "n_scripts": len(scripts), "n_parsed": n_parsed, "parse_errors": parse_err[:5],
        "lines": {"median": statistics.median(lines) if lines else 0,
                  "p90": sorted(lines)[int(.9 * len(lines))] if lines else 0, "max": max(lines, default=0)},
        "calls": table(calls, scripts_with),
        "dotted": table(dotted, dotted_with),
        "modules": dict(modules.most_common()),
        "bigrams": [[x, y, n] for (x, y), n in bigrams.most_common(80)],
        "planes": dict(planes.most_common(12)),
        "last_assigned": dict(last_var.most_common(10)),
        "assigns_result": n_result,
        "screen": {"ran": bool(screen), "accepted": screen_ok, "rejected_by": dict(screen_err.most_common(15))} if screen else None,
    }
    Path(a.out).write_text(json.dumps(out, separators=(",", ":")))
    print(f"{len(scripts)} scripts, {n_parsed} parsed, {len(parse_err)} syntax errors")
    print("top calls:", ", ".join(f"{k} {v['scripts']}" for k, v in list(out["calls"].items())[:12]))
    print("assign `result`:", n_result, "| last assigned name:", out["last_assigned"])
    if screen:
        print("screen_source accepted:", screen_ok, "| rejected for:", out["screen"]["rejected_by"])
    print("wrote", a.out)


if __name__ == "__main__":
    main()

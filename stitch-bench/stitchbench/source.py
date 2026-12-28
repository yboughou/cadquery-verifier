"""Read and edit the user's script without disturbing anything else in it."""
import ast
import io
import tokenize


class Source:
    def __init__(self, text):
        self.text = text
        self.lines = text.split("\n")
        self.tree = ast.parse(text)
        self.calls = {(n.end_lineno, n.end_col_offset): n
                      for n in ast.walk(self.tree) if isinstance(n, ast.Call)}

    def char(self, line, col):
        """AST columns count UTF-8 bytes; editors count characters."""
        return len(self.lines[line - 1].encode()[:col].decode(errors="ignore"))

    def span(self, node):
        return [node.lineno, self.char(node.lineno, node.col_offset),
                node.end_lineno, self.char(node.end_lineno, node.end_col_offset)]

    def comments(self):
        out = {}
        try:
            for t in tokenize.generate_tokens(io.StringIO(self.text).readline):
                if t.type == tokenize.COMMENT:
                    out[t.start[0]] = t.string.lstrip("# ").strip()
        except (tokenize.TokenError, IndentationError):
            pass
        return out

    def _assignments(self):
        """Every top-level (name, value) pair, with `a, b = 1, 2` taken apart."""
        for n in self.tree.body:
            if isinstance(n, ast.Assign):
                target, value = n.targets[0], n.value
            elif isinstance(n, ast.AnnAssign) and n.value is not None:
                target, value = n.target, n.value
            else:
                continue
            if isinstance(target, ast.Name):
                yield target.id, value, n.lineno
            elif isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)) \
                    and len(target.elts) == len(value.elts) \
                    and not any(isinstance(e, ast.Starred) for e in target.elts + value.elts):
                for t, v in zip(target.elts, value.elts):
                    if isinstance(t, ast.Name):
                        yield t.id, v, n.lineno

    def dimensions(self):
        """Names given a plain number at the top level. These become sliders."""
        notes, out, seen = self.comments(), [], set()
        for name, value, line in self._assignments():
            v = number(value)
            if v is not None and name not in seen:
                seen.add(name)
                out.append({"name": name, "value": v, "int": isinstance(v, int),
                            "span": self.span(value), "note": notes.get(line, "")})
        return out

    def calculated(self, ns):
        """Names worked out from others, like `clearance = 1.2 * hole_d` or a list of hole positions.

        Each number written inside the sum can be edited; the result itself is read from the run.
        """
        out, plain = [], {d["name"] for d in self.dimensions()}
        for name, value, line in self._assignments():
            v = numbers(ns.get(name))
            if v is None or name in plain or number(value) is not None:
                continue
            parts = []

            def walk(n):
                if number(n) is not None:
                    parts.append({"value": number(n), "span": self.span(n)})
                    return
                for c in ast.iter_child_nodes(n):
                    walk(c)

            walk(value)
            parts.sort(key=lambda p: p["span"])
            uses = sorted({n.id for n in ast.walk(value) if isinstance(n, ast.Name)})
            out = [o for o in out if o["name"] != name]
            out.append({"name": name, "value": v, "line": line, "span": self.span(value),
                        "parts": parts, "uses": uses})
        return out

    def statements(self):
        """{id(call node): (statement, name it builds)} so each step can be filed under its object."""
        out = {}

        def visit(body, func):
            for st in body:
                name = None
                if isinstance(st, ast.Assign) and isinstance(st.targets[0], ast.Name):
                    name = st.targets[0].id
                elif isinstance(st, (ast.AnnAssign, ast.AugAssign)) and isinstance(st.target, ast.Name):
                    name = st.target.id
                elif isinstance(st, ast.Return):
                    name = func
                for c in ast.walk(st):
                    if isinstance(c, ast.Call):
                        out[id(c)] = (st, name)
                inner = st.name if isinstance(st, ast.FunctionDef) else func
                for field in ("body", "orelse", "finalbody"):
                    visit([s for s in getattr(st, field, []) or [] if isinstance(s, ast.stmt)]
                          if isinstance(getattr(st, field, None), list) else [], inner)
                for h in getattr(st, "handlers", []):
                    visit(h.body, inner)

        visit(self.tree.body, None)
        return out

    def node_at(self, pos):
        return self.calls.get((pos[2], pos[3])) if pos[2] else None

    def call_info(self, pos):
        """The arguments of a recorded call, with where each one sits in the file."""
        node = self.calls.get((pos[2], pos[3])) if pos[2] else None
        if node is None:
            return {"args": [], "line": pos[0]}
        args = []
        for i, a in enumerate(node.args):
            args.append(self._arg(None, i, a))
        for k in node.keywords:
            args.append(self._arg(k.arg, None, k.value))
        line = node.func.end_lineno if isinstance(node.func, ast.Attribute) else node.lineno
        return {"args": args, "line": line}

    def _arg(self, name, i, node):
        code = ast.get_source_segment(self.text, node) or ""
        v = number(node)
        text = isinstance(node, ast.Constant) and isinstance(node.value, str)
        return {"name": name, "index": i, "code": code, "span": self.span(node),
                "value": v, "editable": v is not None or text}

    def shown(self):
        """Top-level show_object(x) calls: [(variable or None, line)]."""
        out = {}
        for n in self.tree.body:
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) \
                    and isinstance(n.value.func, ast.Name) and n.value.func.id in ("show_object", "show"):
                a = n.value.args[0] if n.value.args else None
                out[n.lineno] = {"var": a.id if isinstance(a, ast.Name) else None,
                                 "line": n.lineno, "end": n.end_lineno}
        return out

    def last_assigned(self):
        names = []
        for n in self.tree.body:
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        names.append((t.id, n.end_lineno))
        return names[::-1]


def number(node):
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        v = number(node.operand)
        return None if v is None else -v
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    return None


def numbers(v, depth=0):
    """A number, or a short nested list of numbers; None for anything else."""
    if type(v) in (int, float):
        return round(v, 6) if v == v and abs(v) < 1e12 else None
    if isinstance(v, (list, tuple)) and v and len(v) <= 60 and depth < 2:
        out = [numbers(x, depth + 1) for x in v]
        return None if any(x is None for x in out) else out
    return None

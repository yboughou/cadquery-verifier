from __future__ import annotations

import builtins
import contextlib
import math
import traceback
from verifier.runner.screen import ALLOWED_MODULES, BANNED_ATTRS as BANNED_SUBMODULES
import cadquery as cq

# --------------------------------------------------------------------------
# 1. What the script is allowed to use
# --------------------------------------------------------------------------

SAFE_BUILTIN_NAMES = [
    "abs", "all", "any", "bool", "dict", "enumerate", "float", "int",
    "isinstance", "len", "list", "map", "max", "min", "pow", "print",
    "range", "reversed", "round", "sorted", "str", "sum", "tuple", "zip",
    "Exception", "ValueError", "TypeError", "ZeroDivisionError",
]


def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
    parts = name.split(".")
    if level != 0:  # relative imports like `from . import x`
        raise ImportError("relative imports are not allowed")
    if parts[0] not in ALLOWED_MODULES:
        raise ImportError(f"import of '{name}' is not allowed")
    # Block `import cadquery.occ_impl.exporters` and
    # `from cadquery import exporters`.
    requested = set(parts) | set(fromlist or ())
    blocked = requested & BANNED_SUBMODULES
    if blocked:
        raise ImportError(f"import of '{sorted(blocked)[0]}' is not allowed")
    # Delegate to the real import machinery for anything that passes.
    return builtins.__import__(name, globals, locals, fromlist, level)


def _safe_builtins() -> dict:
    safe = {name: getattr(builtins, name) for name in SAFE_BUILTIN_NAMES}
    safe["__import__"] = _guarded_import
    return safe


# --------------------------------------------------------------------------
# 2. Capturing print output without letting it grow forever
# --------------------------------------------------------------------------

class _CappedWriter:
    def __init__(self, limit: int = 10_000):
        self.limit = limit
        self.parts: list[str] = []
        self.size = 0
        self.truncated = False

    def write(self, text: str) -> int:
        room = self.limit - self.size
        if room > 0:
            kept = text[:room]
            self.parts.append(kept)
            self.size += len(kept)
        if len(text) > max(room, 0):
            self.truncated = True
        return len(text)

    def flush(self) -> None:
        pass

    def getvalue(self) -> str:
        return "".join(self.parts)


# --------------------------------------------------------------------------
# 3. Turning `result` into exactly one Shape
# --------------------------------------------------------------------------

class UnwrapError(Exception):
    pass


def to_single_shape(obj) -> cq.Shape:
    if isinstance(obj, cq.Workplane):
        shapes = [v for v in obj.vals() if isinstance(v, cq.Shape)]
        solids = [solid for shape in shapes for solid in shape.Solids()]
        # With no solids, keep the loose faces or wires so the gate can report them.
        return cq.Compound.makeCompound(solids or shapes)
    if isinstance(obj, cq.Assembly):
        raise UnwrapError("assemblies are not supported in v1; return a single part")
    if isinstance(obj, cq.Shape):
        return obj
    raise UnwrapError(
        f"`result` must be a cq.Workplane or cq.Shape, got {type(obj).__name__}"
    )


# --------------------------------------------------------------------------
# 4. Running one script
# --------------------------------------------------------------------------

SCRIPT_FILENAME = "<generated>"  # appears in tracebacks, so we can find
                                 # which line of the SCRIPT failed


def _first_line(err: BaseException, limit: int = 200) -> str:
    text = str(err).strip().splitlines()[0] if str(err).strip() else ""
    return text[:limit]


def _script_line(err: BaseException) -> int | None:
    if isinstance(err, SyntaxError):
        return err.lineno
    line = None
    for frame in traceback.extract_tb(err.__traceback__):
        if frame.filename == SCRIPT_FILENAME:
            line = frame.lineno
    return line


def execute(src: str, output_limit: int = 10_000) -> dict:
    # The namespace the script runs in. Only these names exist for it,
    # plus whatever it defines itself.
    namespace = {
        "__builtins__": _safe_builtins(),
        "__name__": "__generated__",  # so `if __name__ == "__main__"` is False
        "cq": cq,      # pre-imported, so scripts work with or without
        "math": math,  # their own import lines
    }
    out = _CappedWriter(output_limit)

    def failure(stage: str, err: BaseException) -> dict:
        return {
            "ok": False,
            "stage": stage,
            "error": type(err).__name__,
            "message": _first_line(err),
            "line": _script_line(err),
            "stdout": out.getvalue(),
        }

    # compile() separately from exec() so a syntax error is reported as its
    # own stage, with its line number.
    try:
        code = compile(src, SCRIPT_FILENAME, "exec")
    except (SyntaxError, ValueError, RecursionError, MemoryError) as err:
        return failure("compile", err)

    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            exec(code, namespace)
    except Exception as err:  # MemoryError is an Exception too.
        # BaseException subclasses (KeyboardInterrupt, SystemExit) are NOT
        # caught here on purpose: they should stop the worker, and the
        # supervisor will notice and restart it.
        return failure("execute", err)

    if "result" not in namespace:
        return {
            "ok": False,
            "stage": "execute",
            "error": "NoResult",
            "message": "script finished without setting `result`",
            "line": None,
            "stdout": out.getvalue(),
        }

    try:
        shape = to_single_shape(namespace["result"])
    except Exception as err:
        return failure("unwrap", err)

    return {"ok": True, "shape": shape, "stdout": out.getvalue()}
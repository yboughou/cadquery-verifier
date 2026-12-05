"""
Runner, build step 2: execute an untrusted CadQuery script in-process with
restricted builtins and a guarded import, then unwrap `result` into one Shape.

There is no multiprocessing here yet (that is step 3). The worker process in
step 3 will import `execute` from this module and call it once per job.

Layers of protection, from weakest to strongest:
  1. screen_source (AST check, written separately) rejects obvious misuse.
  2. THIS module: the script only sees a short list of builtins, and its
     `import` statements go through a gatekeeper.
  3. The worker process limits (memory, CPU, files) - step 4.
  4. The Docker container: no network, read-only filesystem - see Dockerfile.
No single layer is enough on its own. Python sandboxes can always be escaped
by a determined script; layers 3 and 4 are what contain the damage.
"""
from __future__ import annotations

import builtins
import contextlib
import math
import traceback

import cadquery as cq

# --------------------------------------------------------------------------
# 1. What the script is allowed to use
# --------------------------------------------------------------------------

ALLOWED_MODULES = {"cadquery", "math"}

# Parts of CadQuery that touch the filesystem. Blocked at import time here,
# and as attribute names in screen_source.
BANNED_SUBMODULES = {"exporters", "importers"}

# Builtins a CAD script plausibly needs. Start short and add a name only when
# a real script fails without it - every name is a possible way out.
# (True, False and None are keywords, so they need no entry.)
SAFE_BUILTIN_NAMES = [
    "abs", "all", "any", "bool", "dict", "enumerate", "float", "int",
    "isinstance", "len", "list", "map", "max", "min", "pow", "print",
    "range", "reversed", "round", "sorted", "str", "sum", "tuple", "zip",
    # Exceptions a script may legitimately raise or catch.
    "Exception", "ValueError", "TypeError", "ZeroDivisionError",
]


def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
    """Replacement for __import__.

    Every `import x` or `from x import y` statement in the script calls
    __builtins__["__import__"] behind the scenes. If we left __import__ out of
    the builtins entirely, even `import cadquery as cq` would fail. So we
    provide our own version that only lets allowed modules through.
    """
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
    """Build a fresh builtins dict for each job.

    The script receives this dict as its __builtins__. Python looks up any
    name the script uses that isn't defined in the script itself (print, len,
    open, ...) in this dict, and only here. So `open` simply doesn't exist
    for the script: using it raises NameError.

    A fresh dict per job means one script can't modify the builtins and
    affect the next job run by the same worker.
    """
    safe = {name: getattr(builtins, name) for name in SAFE_BUILTIN_NAMES}
    safe["__import__"] = _guarded_import
    return safe


# --------------------------------------------------------------------------
# 2. Capturing print output without letting it grow forever
# --------------------------------------------------------------------------

class _CappedWriter:
    """A file-like object that keeps the first `limit` characters and throws
    away the rest. A script that prints in a tight loop can't fill memory or
    a pipe.

    Note: this only captures Python-level print(). OpenCASCADE's own C++
    messages go straight to file descriptor 1; the worker in step 3 will
    redirect that at the OS level with os.dup2.
    """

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
    """Normalise whatever the script assigned to `result`.

    - A Workplane holds a stack of objects (solids, but also possibly wires,
      points or sketches). We keep the Shapes, take all their solids, and
      combine them into one Compound. The validity gate (Phase 2) then
      decides whether "one compound of 2 solids" is acceptable (it isn't).
    - A Shape (Solid, Compound, ...) is used as is.
    - Anything else is an error with a clear message.
    """
    if isinstance(obj, cq.Workplane):
        shapes = [v for v in obj.vals() if isinstance(v, cq.Shape)]
        solids = [solid for shape in shapes for solid in shape.Solids()]
        return cq.Compound.makeCompound(solids)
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
    """Line number in the script where the error happened, if any.

    For a SyntaxError Python records the line directly. For a runtime error,
    walk the traceback and pick the last frame that belongs to the script
    (frames inside CadQuery itself are not useful to the script's author).
    """
    if isinstance(err, SyntaxError):
        return err.lineno
    line = None
    for frame in traceback.extract_tb(err.__traceback__):
        if frame.filename == SCRIPT_FILENAME:
            line = frame.lineno
    return line


def execute(src: str, output_limit: int = 10_000) -> dict:
    """Run one script and return a plain dict describing what happened.

    On success:  {"ok": True,  "shape": <cq.Shape>, "stdout": "..."}
    On failure:  {"ok": False, "stage": ..., "error": ..., "message": ...,
                  "line": ..., "stdout": "..."}

    `shape` is a live CadQuery object, so this dict must NOT be sent across
    processes as is. In step 3 the worker turns it into a fact sheet first.
    """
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
    except (SyntaxError, ValueError) as err:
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
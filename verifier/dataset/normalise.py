"""
Make dataset scripts follow the script contract: the final shape is assigned
to a variable called `result`.

Two modes:

  mode="final_target"  Rename the target of the last top-level assignment:
                       `r = extrusion`  ->  `result = extrusion`.
                       For SFT targets: the output reads like hand-written code.
                       Skips the sample when the rename is not safe.

  mode="append"        Add `result = <name>` as a new last line.
                       For verification runs only: works on more scripts, but
                       the extra line is not something a model should learn.

Both modes first delete trailing statements that only display or export the
shape (show_object(r), print(r), a bare `r`, cq.exporters.export(r, ...)),
when every statement after the final assignment is one of those. The reason
is then "ok_stripped" instead of "ok".

Both modes edit the original text, never ast.unparse, so comments survive.
normalise() returns (new_src, reason); new_src is None when skipped.
"""
import ast
import re

OK = "ok"
ALREADY_RESULT = "already_result"
SYNTAX_ERROR = "syntax_error"
NO_ASSIGNMENT = "no_assignment"
COMPLEX_TARGET = "complex_target"        # a, b = ...   or   a = b = ...
NAME_USED_AFTER = "name_used_after"      # e.g. show_object(r) after the assignment
RESULT_NAME_TAKEN = "result_name_taken"  # `result` already means something else
OK_STRIPPED = "ok_stripped"              # ok, after deleting trailing display/export calls

# Calls that only show or save the shape. When every statement after the final
# assignment is one of these (or the bare name), they are deleted.
DISPLAY_CALLS = {"show_object", "show", "display", "debug", "print",
                 "cq.exporters.export", "exporters.export"}

MODES = ("final_target", "append")
LINE_END = re.compile(rb"\r\n|\r|\n")    # the three line endings Python's parser accepts


def normalise(script, mode="final_target"):
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")

    try:
        script_ast = ast.parse(script)
    except SyntaxError:
        return (None, SYNTAX_ERROR)

    last_node = None
    last_id = None
    for i, node in enumerate(script_ast.body):
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            last_node = node
            last_id = i

    if last_node is None:
        return (None, NO_ASSIGNMENT)

    if isinstance(last_node, ast.Assign):
        if len(last_node.targets) > 1:
            return (None, COMPLEX_TARGET)
        target = last_node.targets[0]
    elif isinstance(last_node, ast.AnnAssign) and last_node.value is None:
        return (None, NO_ASSIGNMENT)         # `r: int` declares, assigns nothing
    else:                                    # AnnAssign with a value, or AugAssign
        target = last_node.target

    if not isinstance(target, ast.Name):
        return (None, COMPLEX_TARGET)

    # Contract already met only if `result` is the LAST thing assigned. If it is
    # assigned earlier and something else comes after, `result` holds an old shape:
    # append mode fixes that by appending; final_target skips (RESULT_NAME_TAKEN).
    if target.id == "result":
        return (script, ALREADY_RESULT)

    # Trailing `show_object(r)`, `print(r)`, a bare `r`, or an export: safe to delete.
    trailing = script_ast.body[last_id + 1:]
    strip = bool(trailing) and all(is_display_only(n, target.id) for n in trailing)

    script_utf = bytearray(script.encode("utf-8"))
    linestarts = [0] + [m.end() for m in LINE_END.finditer(script_utf)]
    first_end = LINE_END.search(script_utf)
    newline = first_end.group(0) if first_end else b"\n"   # keep the script's line-ending style

    if strip:
        # Cut everything after the final assignment, including comments there.
        cut = linestarts[last_node.end_lineno - 1] + last_node.end_col_offset
        del script_utf[cut:]
        script_utf += newline

    ok = OK_STRIPPED if strip else OK

    if mode == "append":
        if not script_utf.endswith((b"\n", b"\r")):
            script_utf += newline
        script_utf += b"result = " + target.id.encode("utf-8") + newline
        return (script_utf.decode("utf-8"), ok)

    # ---- final_target mode ----

    if isinstance(last_node, ast.AugAssign):
        return (None, NAME_USED_AFTER)       # `result += 1` would read an unassigned name

    # `result` exists but means something else (read, a function, an import...).
    if uses_name(script_ast, "result"):
        return (None, RESULT_NAME_TAKEN)

    # The name must not be read after the final assignment (unless stripped above).
    if not strip:
        for node in trailing:
            for n in ast.walk(node):
                if isinstance(n, ast.Name) and n.id == target.id:
                    return (None, NAME_USED_AFTER)

    # Replace exactly the target's bytes. ast offsets are UTF-8 byte offsets.
    # The target sits before the cut, so stripping did not move it.
    start = linestarts[target.lineno - 1] + target.col_offset
    end = linestarts[target.end_lineno - 1] + target.end_col_offset
    assert script_utf[start:end] == target.id.encode("utf-8"), "offset mismatch"
    script_utf[start:end] = b"result"

    return (script_utf.decode("utf-8"), ok)


def is_display_only(stmt, name):
    """True if `stmt` is a bare `name`, or a call on DISPLAY_CALLS whose
    arguments use no variable other than `name` (constants are fine)."""
    if not isinstance(stmt, ast.Expr):
        return False
    v = stmt.value
    if isinstance(v, ast.Name):
        return v.id == name
    if not (isinstance(v, ast.Call) and ast.unparse(v.func) in DISPLAY_CALLS):
        return False
    args = v.args + [k.value for k in v.keywords]
    return all(n.id == name
               for a in args for n in ast.walk(a) if isinstance(n, ast.Name))


def uses_name(tree, name):
    """True if `name` appears anywhere as an identifier.

    Attribute names (x.result), keyword arguments (f(result=1)), strings and
    comments are not identifiers, so they never match.
    """
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id == name:
            return True
        if isinstance(n, ast.arg) and n.arg == name:
            return True
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == name:
            return True
        if isinstance(n, ast.alias) and (n.asname or n.name.split(".")[0]) == name:
            return True
    return False
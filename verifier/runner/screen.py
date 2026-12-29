import ast

ALLOWED_MODULES = {"cadquery", "math"}
BANNED_NAMES = {"open", "eval", "exec", "compile", "__import__", "globals",
                "locals", "vars", "getattr", "setattr", "delattr",
                "input", "breakpoint"}
BANNED_ATTRS = {"exporters", "importers", "save", "format", "format_map",
                # Other modules that CadQuery has loaded. They lead to `sys`,
                # and from there to `os`.
                "warnings", "ca", "nlopt", "sys", "modules", "os"}

BANNED_ATTR_PREFIXES = ("__", "export", "import")

def _assigns_result(target) -> bool:
    if isinstance(target, ast.Name):
        return target.id == "result"
    if isinstance(target, (ast.Tuple, ast.List)):
        return any(_assigns_result(t) for t in target.elts)
    if isinstance(target, ast.Starred):
        return _assigns_result(target.value)
    return False  # Subscript, Attribute: not a top-level result

def screen_source(src: str) -> tuple[list[str], ast.AST | None]:
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return [f"Syntax error at line {e.lineno}: {e.msg}"], None
    except ValueError as e:  # e.g. null bytes in the source
        return [f"Invalid source: {e}"], None
    except (RecursionError, MemoryError):
        return ["Invalid source: nested too deeply"], None

    errors: list[str] = []
    has_result = False

    for n in ast.walk(tree):
        line = getattr(n, "lineno", "?")
        if isinstance(n, ast.Import):
            for alias in n.names:
                if alias.name.split(".")[0] not in ALLOWED_MODULES:
                    errors.append(f"line {line}: import of '{alias.name}' is not allowed")
        elif isinstance(n, ast.Name):
            if n.id in BANNED_NAMES or n.id.startswith("__"):
                errors.append(f"line {line}: use of '{n.id}' is not allowed")
        elif isinstance(n, ast.Attribute):
            if n.attr.startswith(BANNED_ATTR_PREFIXES) or n.attr in BANNED_ATTRS:
                errors.append(f"line {line}: access to '.{n.attr}' is not allowed")
            # Scripts share one worker, so a changed module or class would
            # still be changed when the next script runs.
            if not isinstance(n.ctx, ast.Load):
                errors.append(f"line {line}: changing '.{n.attr}' is not allowed")
        elif isinstance(n, ast.ImportFrom):
            root = (n.module or "").split(".")[0]
            if n.level > 0 or root not in ALLOWED_MODULES:
                errors.append(f"line {line}: import from '{n.module}' is not allowed")
            for alias in n.names:
                if alias.name == "*" or alias.name in BANNED_ATTRS:
                    errors.append(f"line {line}: importing '{alias.name}' is not allowed")
        elif isinstance(n, ast.Assign):
            if any(_assigns_result(t) for t in n.targets):
                has_result = True
        elif isinstance(n, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
            if _assigns_result(n.target):
                has_result = True

    if not has_result:
        errors.append("script never assigns `result`")

    return list(dict.fromkeys(errors)), tree  # remove duplicates, keep order
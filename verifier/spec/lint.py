"""Check a bracket spec: format (JSON schema), then the rules a schema can't express.

    python -m verifier.spec.lint tests/reference/spec-bkt-*.json
"""
import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA = json.loads((Path(__file__).parent / "bracket.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)

# Conventions section 8: ISO 273 hole sizes (fine, medium, coarse) and ISO 286 upper limits (H12, H13, H14)
ISO_273 = {
    "M4": (4.3, 4.5, 4.8), "M5": (5.3, 5.5, 5.8), "M6": (6.4, 6.6, 7.0),
    "M8": (8.4, 9.0, 10.0), "M10": (10.5, 11.0, 12.0), "M12": (13.0, 13.5, 14.5),
}
ISO_286 = ((6, (0.12, 0.18, 0.30)), (10, (0.15, 0.22, 0.36)), (18, (0.18, 0.27, 0.43)))

ABSENT = object()


def clearance_sizes(bolt):
    """Allowed hole sizes for a bolt, in the form a `standard` assumption uses."""
    sizes = []
    for series, nominal in enumerate(ISO_273[bolt]):
        upper = next(limits for largest, limits in ISO_286 if nominal <= largest)[series]
        sizes.append({"nominal": nominal, "tol": [0, upper]})
    return {"allowed": sizes}


def lint(spec):
    """Return a list of error messages; empty if the spec is fine."""
    errors = [_describe(e) for e in VALIDATOR.iter_errors(spec)]
    if errors:
        return errors  # the checks below rely on the format being right
    return _compare_values(spec) + _check_assumptions(spec)


def _describe(error):
    if error.validator == "not" and error.validator_value == {}:  # the schema's `not_allowed`
        return f"{error.json_path}: this field isn't allowed here"
    return f"{error.json_path}: {error.message}"


def _compare_values(spec):
    errors = []
    leg_ids = [leg["id"] for leg in spec["legs"]]

    for path, size in _sizes(spec):
        if "min" in size and "max" in size and size["min"] > size["max"]:
            errors.append(f"{path}: min is larger than max")

    if spec.get("mounting_leg", "base") not in leg_ids:
        errors.append("mounting_leg: no such leg")
    if "load" in spec and spec["load"]["on_leg"] not in leg_ids:
        errors.append("load.on_leg: no such leg")

    for leg in spec["legs"]:
        for kind in ("holes", "slots"):
            group = leg.get(kind, {})
            path = f"legs[{leg['id']}].{kind}"
            if group.get("layout") == "grid" and group["rows"] * group["cols"] != group["count"]:
                errors.append(f"{path}: rows x cols doesn't equal count")
            if "positions" in group and len(group["positions"]) != group["count"]:
                errors.append(f"{path}: number of positions doesn't equal count")
            if "coaxial_with" in group and group["coaxial_with"] not in set(leg_ids) - {leg["id"]}:
                errors.append(f"{path}.coaxial_with: must name another leg")
    return errors


def _sizes(node, path="spec"):
    """Yield every size object in the spec, skipping assumptions."""
    if isinstance(node, dict):
        if {"nominal", "min", "max"} & node.keys():
            yield path, node
        for key, value in node.items():
            if key != "assumptions":
                yield from _sizes(value, f"{path}.{key}")
    elif isinstance(node, list):
        for k, value in enumerate(node):
            yield from _sizes(value, f"{path}[{k}]")


def _check_assumptions(spec):
    errors, listed = [], set()
    for entry in spec["assumptions"]:
        field, kind = entry["field"], entry["kind"]
        if entry["snippet"] not in spec["prompt"]:
            errors.append(f"{field}: snippet isn't in the prompt: {entry['snippet']!r}")
        if field == "units":
            continue
        for path in _expand(field, spec):
            if path in listed:
                errors.append(f"{path}: listed twice")
            listed.add(path)
            value = _get(spec, path)
            if kind == "free":
                if value is not ABSENT:
                    errors.append(f"{path}: listed as free but set in the spec")
            elif kind == "standard":
                bolt = _get(spec, path.rsplit(".", 1)[0] + ".bolt")
                if bolt is ABSENT or entry["value"] != clearance_sizes(bolt):
                    errors.append(f"{path}: allowed sizes don't match the bolt")
            elif value is ABSENT:
                errors.append(f"{path}: has an assumption but isn't set in the spec")
            elif value != entry["value"]:
                errors.append(f"{path}: assumption says {entry['value']}, spec says {value}")

    for path in _must_be_accounted_for(spec):
        if path not in listed and _get(spec, path) is ABSENT:
            errors.append(f"{path}: not in the spec and not listed as free")
    return errors


def _must_be_accounted_for(spec):
    """Conventions section 12, Completeness: each is set in the spec or listed as free."""
    paths = ["thickness", "width", "material"]
    for leg in spec["legs"]:
        base = f"legs[{leg['id']}]"
        paths.append(f"{base}.length")
        if "holes" not in leg and "slots" not in leg:
            paths.append(f"{base}.holes")
        if leg.get("holes", {}).get("count"):
            paths += [f"{base}.holes.diameter", f"{base}.holes.positions"]
        if "slots" in leg:
            paths += [f"{base}.slots.width", f"{base}.slots.positions"]
    for k in range(len(spec["bends"])):
        paths += [f"bends[{k}].angle", f"bends[{k}].inner_radius"]
    if spec["type"] != "flat":
        paths.append("construction")
    if spec["type"] in ("L", "L_angled"):
        paths.append("gussets")
    if spec["type"] == "L_gusset":
        gussets = spec["gussets"]
        paths += ["gussets.thickness", "gussets.size"]
        if not (gussets["count"].get("nominal") == 1 and gussets.get("symmetric_v")):
            paths.append("gussets.positions")
    return paths


def _expand(field, spec):
    """legs[*].x and bends[*].x -> one path per leg or bend."""
    if field.startswith("legs[*]"):
        rest = field[len("legs[*]"):]
        parts = rest.split(".")  # ".holes.diameter" -> ["", "holes", "diameter"]
        legs = spec["legs"]
        if len(parts) == 3:  # about holes or slots: only the legs that have some
            legs = [leg for leg in legs if leg.get(parts[1], {}).get("count")]
        return [f"legs[{leg['id']}]{rest}" for leg in legs]
    if field.startswith("bends[*]"):
        return [f"bends[{k}]{field[len('bends[*]'):]}" for k in range(len(spec["bends"]))]
    return [field]


def _get(spec, path):
    """Value at a path such as legs[base].holes.bolt, or ABSENT."""
    node = spec
    for part in path.split("."):
        match = re.fullmatch(r"(legs|bends)\[(\w+)\]", part)
        if match and match[1] == "legs":
            node = next((leg for leg in node["legs"] if leg["id"] == match[2]), ABSENT)
        elif match:
            k = int(match[2])
            node = node["bends"][k] if k < len(node["bends"]) else ABSENT
        else:
            node = node.get(part, ABSENT) if isinstance(node, dict) else ABSENT
        if node is ABSENT:
            return ABSENT
    return node


def main(files):
    failed = 0
    for file in files:
        errors = lint(json.loads(Path(file).read_text(encoding="utf-8")))
        failed += bool(errors)
        for error in errors:
            print(f"{Path(file).name}: {error}")
    print(f"{len(files)} specs, {failed} with errors")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

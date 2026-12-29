"""Every spec in tests/reference is valid, and the lint catches broken ones."""
import json
from pathlib import Path

import pytest

from verifier.spec.lint import lint

SPECS = sorted((Path(__file__).parents[1] / "reference").glob("spec-bkt-*.json"))


def load(number):
    path = next(p for p in SPECS if p.stem.endswith(number))
    return json.loads(path.read_text(encoding="utf-8"))


def test_there_are_50_specs():
    assert len(SPECS) == 50


@pytest.mark.parametrize("path", SPECS, ids=lambda p: p.stem)
def test_spec_is_valid(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    assert lint(spec) == []
    assert path.stem == f"spec-{spec['id']}"


def holes(spec, leg=0):
    return spec["legs"][leg]["holes"]


def assumption(spec, kind):
    return next(a for a in spec["assumptions"] if a["kind"] == kind)


# (what is broken, spec to start from, how to break it, text expected in the error)
BROKEN = [
    # format: caught by the schema
    ("misspelt field", "010", lambda s: s.update(widht=s.pop("width")), "widht"),
    ("size as text", "010", lambda s: s.update(width="40mm"), "40mm"),
    ("gussets on type L", "003", lambda s: s.update(type="L"), "gussets"),
    ("L_gusset without gussets", "003", lambda s: s.pop("gussets"), "gussets"),
    ("U with two legs", "043", lambda s: s["legs"].pop(), "legs"),
    ("Z legs out of order", "048", lambda s: s["legs"].reverse(), "legs"),
    ("construction on a flat plate", "004", lambda s: s.update(construction="bent"), "construction"),
    ("type L at 120 degrees", "010", lambda s: s["bends"][0].update(angle={"nominal": 120}), "angle"),
    ("type L_angled at 90 degrees", "037", lambda s: s["bends"][0].update(angle={"nominal": 90}), "angle"),
    ("grid without rows", "003", lambda s: holes(s).pop("rows"), "rows"),
    ("no holes but a bolt size", "035", lambda s: holes(s).update(bolt="M8"), "holes"),
    ("bolt and diameter", "010", lambda s: holes(s).update(diameter={"nominal": 9}), "holes"),
    ("tolerance upper limit first", "002", lambda s: s["legs"][0]["length"].update(tol=[5, -5]), "tol"),
    ("leg thickness on a bent bracket", "030", lambda s: s["legs"][0].update(thickness={"nominal": 8}), "construction"),
    ("free assumption with a value", "010", lambda s: assumption(s, "free").update(value=1), "value"),
    ("vague assumption without a rule", "011", lambda s: assumption(s, "vague").pop("rule"), "rule"),
    # comparisons: caught by the lint
    ("min above max", "018", lambda s: s["legs"][0]["length"].update(min=99), "min is larger"),
    ("grid doesn't match count", "003", lambda s: holes(s).update(count=5), "rows x cols"),
    ("positions don't match count", "005", lambda s: holes(s).update(count=3), "number of positions"),
    ("coaxial with itself", "043", lambda s: holes(s, 2).update(coaxial_with="upright_2"), "coaxial_with"),
    ("load on a missing leg", "001", lambda s: s["load"].update(on_leg="web"), "on_leg"),
    ("snippet not in the prompt", "030", lambda s: s["assumptions"][0].update(snippet="90 by 90"), "snippet"),
    ("field missing and not listed", "010", lambda s: s.pop("width"), "width: not in the spec"),
    ("free field filled in", "018", lambda s: s.update(thickness={"nominal": 2}), "listed as free"),
    ("value changed in one place only", "011", lambda s: s["legs"][0]["length"].update(max=70), "assumption says"),
    ("bolt changed in one place only", "019", lambda s: holes(s).update(bolt="M12"), "don't match the bolt"),
]


@pytest.mark.parametrize("number, break_it, expected", [b[1:] for b in BROKEN], ids=[b[0] for b in BROKEN])
def test_broken_spec_is_caught(number, break_it, expected):
    spec = load(number)
    assert lint(spec) == []
    break_it(spec)
    assert any(expected in error for error in lint(spec)), lint(spec)

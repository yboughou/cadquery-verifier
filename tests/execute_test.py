import pytest

from verifier.geometry.gate import validity_gate
from verifier.runner.execute import execute

def test_box_runs():
    r = execute("result = cq.Workplane().box(100, 60, 10)\n")
    assert r["ok"]
    assert abs(r["shape"].Volume() - 60_000) < 1e-6

def test_import_os_blocked_at_runtime():
    r = execute("import os\nresult = 1\n")
    assert not r["ok"] and r["error"] == "ImportError"

def test_missing_result():
    r = execute("x = 1\n")
    assert not r["ok"] and r["error"] == "NoResult"


@pytest.mark.parametrize("source, found", [
    ("result = cq.Workplane().box(9, 9, 9).faces('>Z')", "found 1 faces and 1 wires"),
    ("result = cq.Workplane().rect(5, 5)", "found 0 faces and 1 wires"),
])
def test_result_without_a_solid_says_what_it_found(source, found):
    gate = validity_gate(execute(source)["shape"])
    assert not gate["passed"]
    assert found in gate["reason"]

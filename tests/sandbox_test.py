from verifier.runner.screen import screen_source

def test_plain_box_is_accepted():
    errors, tree = screen_source("import cadquery as cq\nresult = cq.Workplane().box(1, 1, 1)\n")
    assert errors == []

def test_import_os_is_rejected():
    errors, _ = screen_source("import os\nresult = 1\n")
    assert any("os" in e for e in errors)

import pytest

BOX = "import cadquery as cq\nb = cq.Workplane().box(1, 1, 1)\n"

@pytest.mark.parametrize("line", [
    "b.val().exportStl('/tmp/pwn.stl')",
    "b.export('/tmp/x.step')",
    "b.val().exportBrep('/tmp/x.brep')",
    "cq.Shape.importBrep('/etc/passwd')",
    "cq.Sketch().importDXF('/tmp/x.dxf')",
    "cq.Assembly().save('/tmp/x.step')",
    "'{0.__class__.__mro__}'.format(1)",
    "'{x.__class__}'.format_map({'x': 1})",
])
def test_file_access_and_format_tricks_are_rejected(line):
    errors, _ = screen_source(BOX + line + "\nresult = b\n")
    assert errors, line

def test_fstrings_are_still_allowed():
    errors, _ = screen_source(BOX + "label = f'size {1 + 1}'\nresult = b\n")
    assert errors == []


@pytest.mark.parametrize("line", [
    "cq.Shape.Volume = lambda self, tol=None: 42.0",
    "math.pi = 3",
    "math.pi += 1",
    "del cq.Workplane.box",
    "for cq.Shape.Volume in [1]: pass",
    "cq.Shape.Volume, x = 1, 2",
])
def test_changing_shared_objects_is_rejected(line):
    errors, _ = screen_source(f"import math\n{line}\nresult = cq.Workplane().box(1, 1, 1)\n")
    assert any("changing" in e for e in errors), errors


@pytest.mark.parametrize("line", [
    "cq.occ_impl.shapes.warnings.sys.modules['os'].getpid()",
    "from cadquery.occ_impl.shapes import warnings",
    "cq.occ_impl.solver.ca",
    "cq.occ_impl.sketch_solver.nlopt",
])
def test_routes_to_system_modules_are_rejected(line):
    errors, _ = screen_source(f"{line}\nresult = cq.Workplane().box(1, 1, 1)\n")
    assert errors


@pytest.mark.parametrize("source", [
    "result = " + "-" * 50_000 + "1",
    "result = " + "+".join(["1"] * 20_000),
])
def test_deeply_nested_source_is_reported_not_raised(source):
    errors, tree = screen_source(source)
    assert errors == ["Invalid source: nested too deeply"]
    assert tree is None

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

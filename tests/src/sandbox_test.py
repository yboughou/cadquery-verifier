from verifier.runner.screen import screen_source

def test_plain_box_is_accepted():
    errors, tree = screen_source("import cadquery as cq\nresult = cq.Workplane().box(1, 1, 1)\n")
    assert errors == []

def test_import_os_is_rejected():
    errors, _ = screen_source("import os\nresult = 1\n")
    assert any("os" in e for e in errors)
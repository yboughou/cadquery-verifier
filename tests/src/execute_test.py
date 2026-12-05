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
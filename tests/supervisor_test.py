import os

import pytest

from verifier.runner.supervisor import Supervisor

BOX = "result = cq.Workplane('XY').box(100, 60, 10)\n"
FAILED = "box_r = cq.Workplane().box(1,1,1).val()\nbox_r = cq.Shape.cast(box_r.wrapped.Reversed())\nresult = cq.Compound.makeCompound([box_r])"

@pytest.fixture(scope="module")
def sup():
    # One supervisor for the whole file: starting a worker imports CadQuery,
    # which takes a few seconds, so we don't want to do it for every test.
    with Supervisor(timeout=5) as s:
        yield s


def test_runs_in_a_different_process(sup):
    r = sup.run(BOX)
    assert r["ok"], r
    assert r["worker_pid"] != os.getpid()

def test_result_with_fail(sup):
    r = sup.run(FAILED)
    print(r)
    assert r["summary"]["gate"] ==  {
       'passed': False,
       'reason': 'zero or negative volume got -1.0 (inside-out solid?)',
        'n_solids': 1,
       'n_shells': 1,
       'n_wires': 6,
       'n_faces': 6,
        'volume': -1.0,
       'bbox_dims': None,
    }
    assert "shape" not in r 

def test_result_is_plain_data_with_summary(sup):
    r = sup.run(BOX)
    assert r["summary"]["gate"] ==  {
       'passed': True,
       'reason': '',
        'n_solids': 1,
       'n_shells': 1,
       'n_wires': 6,
       'n_faces': 6,
        'volume': 60000.0,
       'bbox_dims': (
           100.0,
           60.0,
           10.0,
       ),
    }
    assert "shape" not in r  # live CadQuery objects never cross processes


def test_screen_rejects_before_the_worker(sup):
    r = sup.run("import os\nresult = 1\n")
    assert not r["ok"] and r["stage"] == "screen"
    assert "os" in r["message"]


def test_script_error_reports_line(sup):
    r = sup.run("a = 1\nresult = cq.Workplane().box(1, 1, 1).fillet(5)\n")
    assert not r["ok"] and r["stage"] == "execute"
    assert r["line"] == 2


def test_timeout_kills_and_recovers(sup):
    old_pid = sup.worker_pid
    r = sup.run("while True:\n    pass\nresult = 1\n", timeout=2)
    assert not r["ok"] and r["stage"] == "timeout"
    assert sup.worker_pid != old_pid       # a fresh worker replaced it
    assert sup.run(BOX)["ok"]              # and it works


def test_crash_mid_job_is_reported_and_recovers(sup):
    # Simulate a kernel crash: kill the worker from outside while it's busy.
    import signal
    import threading

    victim = sup.worker_pid
    threading.Timer(1.0, os.kill, args=(victim, signal.SIGTERM)).start()
    r = sup.run("while True:\n    pass\nresult = 1\n", timeout=10)
    assert not r["ok"] and r["stage"] == "crash"
    assert sup.worker_pid != victim
    assert sup.run(BOX)["ok"]


def test_worker_retires_after_max_jobs():
    with Supervisor(max_jobs=3) as s:
        pids = [s.run(BOX)["worker_pid"] for _ in range(7)]
    # Jobs 1-3 on the first worker, 4-6 on the second, 7 on the third.
    assert len(set(pids)) == 3
    assert pids[0] == pids[1] == pids[2] != pids[3]


def test_a_tampering_script_does_not_affect_the_next_one(sup):
    r = sup.run("cq.Shape.Volume = lambda self, tol=None: 42.0\n" + BOX)
    assert r["stage"] == "screen"
    assert sup.run(BOX)["summary"]["gate"]["volume"] == 60_000


def test_deeply_nested_source_does_not_stop_the_batch(sup):
    assert sup.run("result = " + "-" * 50_000 + "1")["stage"] == "screen"
    assert sup.run(BOX)["ok"]

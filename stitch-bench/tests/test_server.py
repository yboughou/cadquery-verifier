import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from stitchbench.server import serve


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    httpd, app, port = serve(tmp_path_factory.mktemp("parts"), 8931, 6)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def call(_op, headers=None, **body):
        h = {"Content-Type": "application/json", **(headers or {})}
        req = urllib.request.Request(f"http://localhost:{port}/api/{_op}", json.dumps(body).encode(), h)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    call.port, call.app = port, app
    yield call
    app.worker.kill()
    httpd.shutdown()


GOOD = "import cadquery as cq\nr = cq.Workplane().box(4,4,4)\nshow_object(r)\n"


def test_run_feature_and_export(app):
    assert app("run", code=GOOD)[1]["bodies"]
    assert app("feature", body=0, selector='.faces(">Z")', op="hole", values={"size": 1})[1]["code"].startswith("r = r.faces")
    for f in ("step", "stl", "3mf"):
        with urllib.request.urlopen(f"http://localhost:{app.port}/export?format={f}&name=x") as r:
            assert len(r.read()) > 300


def test_kernel_crash_names_the_line_and_recovers(app):
    bad = 'import cadquery as cq\nimport os\nr = cq.Workplane().box(1,1,1)\nr = (r\n  .each(lambda s: os.abort()))\n'
    e = app("run", code=bad)[1]["error"]
    assert "crashed" in e["message"] and e["line"] == 5
    assert app("run", code=GOOD)[1]["error"] is None


def test_endless_loop_is_stopped(app):
    t = time.time()
    e = app("run", code="while True: pass")[1]["error"]
    assert "Stopped" in e["message"] and time.time() - t < 12
    threading.Timer(1.5, lambda: app("stop")).start()
    assert app("run", code="while True: pass")[1]["error"]["message"] == "Stopped."
    assert app("run", code=GOOD)[1]["error"] is None


def test_files_and_conflicts(app):
    s = app("save", name="a.py", code=GOOD, new=True)[1]["stamp"]
    assert app("save", name="a.py", code="x", new=True)[0] == 400
    time.sleep(0.02)
    (app.app.folder / "a.py").write_text("# someone else")
    assert app("save", name="a.py", code="y", stamp=s)[1] == {"conflict": True}
    assert app("open", name="a.py")[1]["code"] == "# someone else"
    for n in ("../a.py", "/etc/passwd", "a.txt", "..py", "x\\y.py"):
        assert app("save", name=n, code="x")[0] == 400


def test_other_sites_cannot_run_code(app):
    assert app("run", {"Origin": "http://evil.example"}, code=GOOD)[0] == 403
    assert app("run", {"Host": "evil.example"}, code=GOOD)[0] == 403
    assert app("run", {"Content-Type": "text/plain"}, code=GOOD)[0] == 404


def test_a_second_copy_gets_its_own_port_and_can_name_the_first(app, tmp_path):
    from stitchbench import __version__
    from stitchbench.server import running_at
    assert running_at(app.port)["version"] == __version__
    httpd, second, port = serve(tmp_path, app.port, 6)
    try:
        assert port != app.port
    finally:
        httpd.server_close()
        time.sleep(3)
        second.worker.kill()
    assert running_at(8999) is None

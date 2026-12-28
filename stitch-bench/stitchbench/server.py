"""Local web server. Standard library only; listens on this computer and nowhere else."""
import json
import mimetypes
import os
import queue
import re
import socket
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__

STATIC = Path(__file__).parent / "static"
PACKAGE_ROOT = Path(__file__).parent.parent
TYPES = {".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml"}


WORKER_OPS = {"scene", "inspect", "suggest", "select", "measure", "feature", "face_plane", "draw", "vocab", "promote"}


class WorkerError(Exception):
    pass


class Worker:
    """One CadQuery process, restarted whenever it crashes, hangs or is stopped."""

    def __init__(self, timeout):
        self.timeout, self.lock, self.proc, self.stopped = timeout, threading.Lock(), None, False

    def _start(self):
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        env["PYTHONPATH"] = os.pathsep.join([str(PACKAGE_ROOT), env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
        self.proc = subprocess.Popen([sys.executable, "-m", "stitchbench.worker"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, encoding="utf-8", env=env)
        self.inbox = queue.Queue()
        threading.Thread(target=self._pump, args=(self.proc, self.inbox), daemon=True).start()
        if self._next(120) is None:
            if self.stopped:
                raise Crash("Stopped.", None)
            raise WorkerError("CadQuery didn't start. Check it's installed: python -m pip install cadquery")

    @staticmethod
    def _pump(proc, inbox):
        for line in proc.stdout:
            inbox.put(json.loads(line))
        inbox.put(None)

    def _next(self, timeout):
        try:
            return self.inbox.get(timeout=timeout)
        except queue.Empty:
            return "timeout"

    def warm(self):
        with self.lock:
            if self.proc is None or self.proc.poll() is not None:
                self._start()

    def call(self, _op, **args):
        with self.lock:
            self.stopped = False
            fresh = self.proc is None or self.proc.poll() is not None
            if fresh:
                self._start()
                if _op != "run":
                    raise WorkerError("CadQuery had to restart. Run the part again.")
            line = None
            try:
                self.proc.stdin.write(json.dumps({"op": _op, "args": args}) + "\n")
                self.proc.stdin.flush()
            except OSError:
                raise WorkerError("CadQuery had to restart. Run the part again.")
            while True:
                msg = self._next(self.timeout)
                if msg == "timeout":
                    self.kill()
                    raise Crash(f"Stopped after {self.timeout} seconds without finishing a step.", line)
                if msg is None:
                    self.proc.wait()
                    if self.stopped:
                        raise Crash("Stopped.", line)
                    raise Crash("This line crashed the geometry kernel. Zero or extreme sizes are the usual cause.", line)
                if "at" in msg:
                    line = msg["at"]
                    continue
                if msg["ok"]:
                    return msg["result"]
                raise WorkerError(msg["error"])

    def kill(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(10)  # so the next call knows it needs a new one

    def stop(self):
        self.stopped = True
        self.kill()


class Crash(WorkerError):
    def __init__(self, msg, line):
        super().__init__(msg)
        self.line = line


class App:
    def __init__(self, folder, timeout=60):
        self.folder = Path(folder).resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.worker = Worker(timeout)

    def path(self, name):
        if not re.fullmatch(r"[^/\\:*?\"<>|\x00-\x1f]{1,120}\.py", name or "") or name.startswith("."):
            raise WorkerError("Use a plain file name ending in .py")
        p = (self.folder / name).resolve()
        if p.parent != self.folder:
            raise WorkerError("That file is outside your parts folder.")
        return p

    def files(self, _):
        fs = sorted(self.folder.glob("*.py"), key=lambda p: -p.stat().st_mtime)
        return {"files": [p.name for p in fs if p.name != "checks.py"], "folder": str(self.folder)}

    def open(self, q):
        p = self.path(q.get("name"))
        if not p.exists():
            raise WorkerError(f"{p.name} isn't in your parts folder any more.")
        return {"name": p.name, "code": p.read_text(encoding="utf-8"), "stamp": str(p.stat().st_mtime_ns)}

    def stamp(self, q):
        p = self.path(q.get("name"))
        return {"stamp": str(p.stat().st_mtime_ns) if p.exists() else None}

    def save(self, q):
        p = self.path(q.get("name"))
        if q.get("new") and p.exists():
            raise WorkerError(f"{p.name} already exists. Pick another name.")
        if p.exists() and q.get("stamp") and q["stamp"] != str(p.stat().st_mtime_ns) and not q.get("force"):
            return {"conflict": True}
        fd, tmp = tempfile.mkstemp(dir=self.folder, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(q["code"])
        os.replace(tmp, p)
        return {"stamp": str(p.stat().st_mtime_ns)}

    def run(self, q):
        try:
            return self.worker.call("run", code=q["code"], folder=str(self.folder))
        except Crash as e:
            return {"error": {"message": str(e), "line": e.line or 1}, "steps": [], "bodies": [],
                    "dims": None, "output": "", "seconds": 0}

    def checks(self, _):
        return self.worker.call("checks", folder=str(self.folder))

    def sweep(self, q):
        """Rebuild the part at one value of one dimension. A crash counts as a failed value."""
        try:
            return self.worker.call("sweep", code=q["code"], folder=str(self.folder), values=q["values"])
        except Crash as e:
            return {"ok": False, "message": str(e), "crashed": True}

    def stop(self, _):
        self.worker.stop()
        return {}

    def __getattr__(self, op):
        if op in WORKER_OPS:
            return lambda q: self.worker.call(op, **q)
        raise AttributeError(op)


OPS = {"files", "open", "stamp", "save", "run", "stop", "sweep", "checks"} | WORKER_OPS


def handler(app, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="application/json", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Stitch-Bench", __version__)
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            """Running a part runs Python, so other websites must not be able to reach this."""
            origin = self.headers.get("Origin")
            ok = self.headers.get("Host") in hosts and (
                origin is None or origin in {"http://" + h for h in hosts})
            if not ok:
                self.close_connection = True
                self.reply(403, b'{"error":"Not allowed"}')
            return ok

        def do_GET(self):
            if not self.allowed():
                return
            u = urlparse(self.path)
            if u.path == "/version":
                return self.reply(200, json.dumps({"app": "stitch-bench", "version": __version__,
                                                   "folder": str(app.folder), "pid": os.getpid()}).encode())
            if u.path == "/export":
                return self.export(parse_qs(u.query))
            p = (STATIC / (u.path.lstrip("/") or "index.html")).resolve()
            if not p.is_relative_to(STATIC.resolve()) or not p.is_file():
                return self.reply(404, b"Not found", "text/plain")
            t = TYPES.get(p.suffix) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            self.reply(200, p.read_bytes(), t)

        def export(self, q):
            fmt = q.get("format", [""])[0]
            name = re.sub(r"[^\w .-]", "", q.get("name", ["part"])[0]) or "part"
            if fmt not in ("step", "stl", "3mf"):
                return self.reply(400, b"Unknown format", "text/plain")
            try:
                path = app.worker.call("export", fmt=fmt)["path"]
            except WorkerError as e:
                return self.reply(400, str(e).encode(), "text/plain; charset=utf-8")
            data = Path(path).read_bytes()
            os.unlink(path)
            self.reply(200, data, "application/octet-stream",
                       {"Content-Disposition": f'attachment; filename="{name.encode("ascii", "ignore").decode()}.{fmt}"'})

        def do_POST(self):
            if not self.allowed():
                return
            op = self.path.removeprefix("/api/")
            if op not in OPS or "application/json" not in self.headers.get("Content-Type", ""):
                self.close_connection = True
                return self.reply(404, b'{"error":"Unknown request"}')
            q = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            try:
                res, code = getattr(app, op)(q), 200
            except WorkerError as e:
                res, code = {"error": str(e)}, 400
            except Exception as e:
                res, code = {"error": f"Unexpected problem: {e}"}, 500
            self.reply(code, json.dumps(res).encode())

    return Handler


class Server(ThreadingHTTPServer):
    """One program per port. Windows otherwise lets a second copy share a port with one still running,
    and the browser can end up talking to the old one."""
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def running_at(port):
    """What's already on this port: a dict for Stitch Bench 0.3.1+, {} for an older copy, None for neither."""
    import http.client
    for path in ("/version", "/"):
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            c.request("GET", path, headers={"Host": f"localhost:{port}"})
            body = c.getresponse().read(4000)
            c.close()
        except (OSError, http.client.HTTPException):
            return None
        if path == "/version":
            try:
                d = json.loads(body)
                if isinstance(d, dict) and d.get("app") == "stitch-bench":
                    return d
            except ValueError:
                pass
        elif b"<title>Stitch Bench</title>" in body:
            return {}
    return None


def serve(folder, port, timeout):
    app = App(folder, timeout)
    for p in range(port, port + 20):
        try:
            httpd = Server(("127.0.0.1", p), handler(app, p))
            break
        except OSError:
            continue
    else:
        raise SystemExit("No free port found. Try --port 9000")
    threading.Thread(target=lambda: _quiet(app.worker.warm), daemon=True).start()
    return httpd, app, p


def _quiet(f):
    try:
        f()
    except Exception as e:
        print(e, file=sys.stderr)

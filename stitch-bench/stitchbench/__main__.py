import argparse
import sys
import shutil
import threading
import webbrowser
from importlib.util import find_spec
from pathlib import Path


def main():
    a = argparse.ArgumentParser(prog="stitchbench", description="A browser workbench for CadQuery")
    a.add_argument("folder", nargs="?", default="parts", help="folder holding your .py parts (default: parts)")
    a.add_argument("--port", type=int, default=8765)
    a.add_argument("--timeout", type=int, default=60, help="seconds before a stuck part is stopped")
    a.add_argument("--no-browser", action="store_true")
    o = a.parse_args()
    if sys.version_info < (3, 11):
        raise SystemExit(f"Stitch Bench needs Python 3.11 or newer. This is {sys.version.split()[0]}.")
    if find_spec("cadquery") is None:
        raise SystemExit("CadQuery isn't installed for this Python.\nRun:  python -m pip install cadquery")
    from importlib.metadata import version
    from .server import running_at, serve
    from . import __version__
    was = running_at(o.port)
    folder = Path(o.folder)
    folder.mkdir(parents=True, exist_ok=True)
    if not any(folder.glob("*.py")):
        for ex in (Path(__file__).parent / "examples").glob("*.py"):
            shutil.copy(ex, folder)
    httpd, app, port = serve(folder, o.port, o.timeout)
    url = f"http://localhost:{port}"
    if was is not None and port != o.port:
        print(f"Another copy ({was.get('version', 'an older version')}) is still running on port {o.port}. "
              "Close its window when you're done with it.")
    print(f"Stitch Bench {__version__} is running at {url}\nCadQuery: {version('cadquery')}\n"
          f"Parts folder: {app.folder}\nPress Ctrl+C to stop.", flush=True)
    if not o.no_browser:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.worker.kill()


main()

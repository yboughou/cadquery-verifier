"""
Runner, build step 3: the supervisor, which runs in YOUR process.

It owns one worker process and talks to it through two queues:
    job_queue     supervisor -> worker   {"id": ..., "src": ...}
    result_queue  worker -> supervisor   {"type": "result", "id": ..., ...}

For each script it:
  1. screens the source here, before any CadQuery code runs,
  2. sends the job to the worker,
  3. waits for the result, but never forever:
       - if the worker takes too long  -> kill it, report "timeout"
       - if the worker dies             -> report "crash"
  4. replaces the worker when it retires or is killed.

Step 5 turns this single worker into a pool. The interface (`run`) stays
the same, so code that uses the supervisor won't need to change.
"""
from __future__ import annotations

import itertools
import multiprocessing as mp
import queue
import time

from verifier.runner.screen import screen_source
from verifier.runner.worker import worker_main

# "spawn" starts each worker as a fresh Python interpreter. It is the default
# on Windows and macOS, and the safe choice on Linux too: "fork" copies the
# parent process, which can deadlock if the parent has loaded OpenCASCADE.
_CTX = mp.get_context("spawn")

POLL_SECONDS = 0.05  # how often we check whether the worker is still alive


class WorkerStartError(RuntimeError):
    pass


class Supervisor:
    """Run scripts in a separate worker process.

    Use as a context manager so the worker is always stopped:

        with Supervisor() as sup:
            report = sup.run(src)
    """

    def __init__(self, timeout: float = 5.0, max_jobs: int = 200,
                 startup_timeout: float = 120.0, quiet: bool = True):
        self.timeout = timeout                  # per-job limit, seconds
        self.max_jobs = max_jobs                # jobs before a worker retires
        self.startup_timeout = startup_timeout  # importing CadQuery can be slow
        self.quiet = quiet
        self._ids = itertools.count(1)
        self._proc = None
        self.worker_pid = None

    # ---- worker lifecycle --------------------------------------------------

    def start(self) -> None:
        """Start a fresh worker and wait until it says it's ready.

        New queues every time: if a worker is killed while writing to a
        queue, that queue can be left corrupted, so we never reuse one.
        """
        self._jobs = _CTX.Queue()
        self._results = _CTX.Queue()
        self._proc = _CTX.Process(
            target=worker_main,
            args=(self._jobs, self._results, self.max_jobs, self.quiet),
            daemon=True,  # dies with your process if you forget to stop it
        )
        self._proc.start()

        deadline = time.monotonic() + self.startup_timeout
        while time.monotonic() < deadline:
            try:
                msg = self._results.get(timeout=POLL_SECONDS)
            except queue.Empty:
                if not self._proc.is_alive():
                    raise WorkerStartError(
                        f"worker exited during start-up "
                        f"(exit code {self._proc.exitcode}); "
                        f"run with quiet=False to see why")
                continue
            if msg.get("type") == "ready":
                self.worker_pid = msg["pid"]
                return
        self._kill()
        raise WorkerStartError("worker did not become ready in time")

    def stop(self) -> None:
        """Ask the worker to finish, then make sure it's gone."""
        if self._proc is None:
            return
        if self._proc.is_alive():
            try:
                self._jobs.put(None)          # the stop sentinel
                self._proc.join(timeout=5)
            except Exception:
                pass
        self._kill()

    def _kill(self) -> None:
        if self._proc is not None and self._proc.is_alive():
            self._proc.kill()
        if self._proc is not None:
            self._proc.join(timeout=5)
        self._proc = None
        self.worker_pid = None

    def _restart(self) -> None:
        self._kill()
        self.start()

    def __enter__(self) -> "Supervisor":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    # ---- running a script --------------------------------------------------

    def run(self, src: str, timeout: float | None = None) -> dict:
        """Screen, run and return a plain-dict report for one script."""
        errors, _tree = screen_source(src)
        if errors:
            return {"ok": False, "stage": "screen", "error": "ScreenError",
                    "message": errors[0], "all_errors": errors}

        if self._proc is None or not self._proc.is_alive():
            self.start()

        job_id = next(self._ids)
        self._jobs.put({"id": job_id, "src": src})

        limit = self.timeout if timeout is None else timeout
        deadline = time.monotonic() + limit
        while True:
            try:
                msg = self._results.get(timeout=POLL_SECONDS)
            except queue.Empty:
                if not self._proc.is_alive():
                    code = self._proc.exitcode
                    self._restart()
                    return {"ok": False, "stage": "crash", "error": "WorkerCrash",
                            "message": f"worker died (exit code {code}): "
                                       f"kernel crash or memory limit"}
                if time.monotonic() > deadline:
                    self._restart()
                    return {"ok": False, "stage": "timeout", "error": "Timeout",
                            "message": f"script ran longer than {limit:g} s"}
                continue

            # Ignore anything that isn't the answer to THIS job.
            if msg.get("type") != "result" or msg.get("id") != job_id:
                continue

            if msg.pop("retiring", False):
                self._restart()  # worker has exited; start its replacement
            msg.pop("type", None)
            return msg
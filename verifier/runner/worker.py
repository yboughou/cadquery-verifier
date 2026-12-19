"""
Runner, build step 3: the worker process.

A worker is a separate Python process that:
  1. imports CadQuery once at start-up (slow, so we only want to pay it once),
  2. tells the supervisor it is ready,
  3. then loops: take a job from job_queue, run it with `execute`,
     put a plain-dict result on result_queue,
  4. retires after `max_jobs` jobs, because OpenCASCADE leaks memory.

Everything that crosses between processes goes through a multiprocessing
Queue, which pickles it. So results must be plain data (dicts, lists, str,
int, float, bool, None) - never CadQuery objects.

The supervisor (supervisor.py) starts and stops workers. You never call
`worker_main` yourself.
"""
from __future__ import annotations
import os


def summarise(shape) -> dict:
    """Turn a live CadQuery shape into plain data.

        gate = validity_gate(shape)
        sheet = probe(shape) if gate.passed else None # TO IMPLEMENT
    For now, just enough to prove the pipeline works end to end.
    """
    from verifier.geometry.gate import validity_gate

    gate = validity_gate(shape) 

    return {"gate": gate, "sheet": None}

def handle_job(job: dict) -> dict:
    """Run one job and return a result that is safe to pickle."""
    # Imported here, not at the top of the file, so that importing this module
    # in the supervisor process does NOT import CadQuery there. Only workers
    # pay for (and are exposed to) CadQuery.
    from verifier.runner.execute import execute

    r = execute(job["src"])
    if r["ok"]:
        shape = r.pop("shape")  # live object: summarise it, never send it
        r["summary"] = summarise(shape)
    return r


def _silence_os_level_output() -> None:
    """Point file descriptors 1 and 2 (stdout, stderr) at the null device.

    execute() already captures Python-level print() calls. But OpenCASCADE is
    C++ and writes straight to the operating system's stdout, bypassing
    Python. Without this, its messages would spill into your terminal or, once
    the worker talks over pipes, corrupt the data stream.

    Downside: you also lose the worker's own crash tracebacks. Pass
    quiet=False to worker_main while debugging.
    """
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)


def _forbid_file_writes() -> None:
    """OS-level backstop behind the source screen: no file may grow past 0
    bytes. Writes to regular files then fail with EFBIG. Pipes (which the
    queues use) and /dev/null are not regular files, so they still work.

    By default, exceeding RLIMIT_FSIZE sends SIGXFSZ, which KILLS the process.
    Ignoring it turns the write into an OSError the script sees instead, so
    one bad script fails cleanly rather than costing us a worker.

    An open(path, "w") still creates an empty file; only its contents are
    blocked. The container's read-only filesystem covers the rest.

    POSIX only: Windows has no `resource` module, so this is a no-op there.
    """
    try:
        import resource
        import signal
    except ImportError:
        return
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))


def worker_main(job_queue, result_queue, max_jobs: int = 200,
                quiet: bool = True) -> None:
    """Entry point of a worker process. The supervisor passes this function
    to multiprocessing.Process; it must be a top-level function in a module
    so the "spawn" start method can find it (the default on Windows).
    """
    if quiet:
        _silence_os_level_output()

    # Pay the slow import once, before saying we're ready. That way the
    # supervisor's per-job timeout never includes start-up time.
    import verifier.runner.execute  # noqa: F401  (imports cadquery)

    # After the import, so any cache CadQuery writes at start-up still works.
    _forbid_file_writes()

    result_queue.put({"type": "ready", "pid": os.getpid()})

    jobs_done = 0
    while True:
        job = job_queue.get()
        if job is None:  # sentinel: supervisor asked us to stop
            return

        try:
            result = handle_job(job)
        except Exception as err:  # a bug in OUR code, not the script's
            result = {"ok": False, "stage": "worker",
                      "error": type(err).__name__, "message": str(err)[:200]}

        jobs_done += 1
        retiring = jobs_done >= max_jobs
        result.update({
            "type": "result",
            "id": job["id"],
            "worker_pid": os.getpid(),
            # Tell the supervisor this is our last result, so it starts a
            # fresh worker instead of sending the next job to one that is
            # about to exit.
            "retiring": retiring,
        })
        result_queue.put(result)

        if retiring:
            return
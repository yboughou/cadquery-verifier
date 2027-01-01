from __future__ import annotations
import os

def summarise(shape) -> dict:
    from verifier.geometry.gate import validity_gate
    from verifier.geometry.probe import find_holes 

    gate = validity_gate(shape) 

    return {"gate": gate, "sheet": {"holes": find_holes(shape)} if gate["passed"] else None}

def handle_job(job: dict) -> dict:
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
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)


def _forbid_file_writes() -> None:
    try:
        import resource
        import signal
    except ImportError:
        return
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))


def worker_main(job_queue, result_queue, max_jobs: int = 200,
                quiet: bool = True) -> None:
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
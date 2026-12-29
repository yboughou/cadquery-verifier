# cadquery-verifier

Runs untrusted CadQuery scripts safely and reports facts about the shape each one builds.

## Rules

* Units: mm and degrees. Round reported values to 3 decimal places.
* Script contract: the script must assign its final shape to `result`. Anything else is an error, not a guess.
* Versions: the fact sheet schema and the check library each have a version number. Every report records both, plus the CadQuery and OpenCASCADE versions.
* Determinism: no randomness anywhere in the verifier. If you sample points (for wall thickness), use a fixed grid or a fixed seed.

## Running a script

```sh
uv run python -m verifier.run_one < script.py        # local, only for scripts you trust
docker build -t cadquery-verifier .
./run_sandboxed.sh < script.py                       # model output: inside the locked-down container
```

Both read the script from stdin and print a JSON report on stdout. Both go through the full supervisor path: the source screen, then a separate worker process with a timeout.

## How a script is run

The supervisor (`verifier/runner/supervisor.py`) runs in the caller's process and owns one worker process. For each script it:

1. screens the source before any CadQuery code runs,
2. sends the job to the worker (`job_queue`: `{"id", "src"}`),
3. waits for the result (`result_queue`), but never forever: a slow worker is killed and reported as `timeout`, a dead one as `crash`,
4. replaces the worker when it retires or is killed.

Defaults: `timeout=5.0` seconds per job, `max_jobs=200` per worker, `startup_timeout=120.0` seconds (importing CadQuery is slow, and start-up never counts toward a job's timeout).

The worker (`verifier/runner/worker.py`) imports CadQuery once at start-up, then runs jobs with `execute`. It retires after `max_jobs` jobs because OpenCASCADE leaks memory. Workers start with `spawn`, because `fork` can deadlock once the parent has loaded OpenCASCADE. Results cross between processes by pickling, so they must be plain data, never CadQuery objects.

## Layers of protection

From weakest to strongest:

1. `screen_source` (`verifier/runner/screen.py`): an AST check that rejects obvious misuse.
2. `execute` (`verifier/runner/execute.py`): the script sees only a short list of builtins, a fresh copy per job, and its imports go through an allow-list.
3. Worker process limits: `RLIMIT_FSIZE` is 0, so the worker cannot write files (Linux and macOS; skipped on Windows).
4. The Docker container (`run_sandboxed.sh`): no network, read-only filesystem, no capabilities, PID, memory and CPU limits, unprivileged user.

No single layer is enough. A Python sandbox can always be escaped by a determined script; layers 3 and 4 contain the damage.

## Dataset tools

`normalise()` (`verifier/dataset/normalise.py`) makes dataset scripts follow the script contract. It returns `(new_src, reason)`; `new_src` is `None` when the sample is skipped.

* `mode="final_target"` renames the target of the last top-level assignment (`r = extrusion` becomes `result = extrusion`). Use it for SFT targets: the output reads like hand-written code. Skips the sample when the rename is not safe.
* `mode="append"` adds `result = <name>` as a new last line. Use it for verification runs only: it works on more scripts, but the extra line is not something a model should learn.

Both modes first delete trailing statements that only display or export the shape (`show_object(r)`, `print(r)`, a bare `r`, `cq.exporters.export(r, ...)`); the reason is then `ok_stripped` instead of `ok`. Both edit the original text rather than using `ast.unparse`, so comments survive.

Count `normalise()` reasons over a dataset, in both modes:

```sh
uv run python -m verifier.dataset.scan_normalise cad_data_train_high.json
uv run python -m verifier.dataset.scan_normalise path/to/CADPrompt --glob "**/Python_Code.py" --show 5
```

A `.json` file is read as CAD-Coder format (code in `messages[1].content`); a directory as one script per file matching `--glob`. `--show N` prints up to N skipped scripts per reason.

Count which CadQuery calls a set of scripts uses (static only, scripts are never executed):

```sh
uv run python -m verifier.dataset.usage_scan PATH [PATH ...] -o usage.json [--screen]
```

`PATH` can be a directory (`*.py` inside it, recursive, filtered by `--glob`), a `.json`/`.jsonl` file in chat format or with a code-like field, or a `.csv` (name the code column with `--field`). `--screen` also counts how many scripts `screen_source()` accepts and why it rejects the rest.

## Benchmark

`benchmark/` holds the 50 prompt/spec pairs and the hand-written reference scripts. They are the test set: keep them out of any training data. Check the specs after editing them:

```sh
uv run python -m verifier.spec.lint benchmark/spec-bkt-*.json
```

## Tests

```sh
uv run pytest
```

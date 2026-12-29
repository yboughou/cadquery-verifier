# Recommended changes

Audit of the whole repo, 2026-12-29, using the ponytail rules: correct first, then safe, then small. Nothing here has been implemented.

**What this repo does:** It runs CadQuery scripts written by a model, in a separate worker process, and reports facts about the shape each one builds. It also holds 50 bracket specs with a lint for them, tools for cleaning a training dataset, and Stitch Bench, a local browser workbench for CadQuery.

**Load assumed:** One person running batches of thousands of untrusted scripts, with many scripts sharing one worker.

**State today:** All tests pass (169 in `tests/`, 44 in `stitch-bench/tests/`). All 50 specs pass the lint. The three reference scripts pass the validity gate.

## Must fix

1. **One script can change the results of the next ones** (`verifier/runner/screen.py:40-42`)
   - **What this is:** One worker runs up to 200 scripts. They all share the same loaded `cadquery` and `math` modules.
   - **Problem:** A script may assign to those modules. I ran `cq.Shape.Volume = lambda self, tol=None: 42.0`. The next, normal 10 x 10 x 10 box reported a volume of 42 instead of 1000. `math.pi = 3` also carried over. A script can fake its own measurements the same way.
   - **Fix:** In the existing `ast.Attribute` branch, also reject the node when `not isinstance(n.ctx, ast.Load)`. That blocks assigning to or deleting any attribute. None of the 8,177 scripts in `dataset/` do this, so nothing there is lost. Add one test. This closes the direct route only: changing a shared list or dict inside CadQuery is still possible, and only `max_jobs=1` stops all carry-over, at the cost of a slow start per script.
   - **If we skip it:** Scores can be wrong with no error, for scripts that did nothing wrong.

2. **A deeply nested script crashes the caller** (`verifier/runner/screen.py:21-26`, `verifier/dataset/normalise.py:25-28`)
   - **What this is:** Both functions parse the script in the caller's process, before the worker is involved.
   - **Problem:** They don't catch the errors Python raises for very deep code. `"result = " + "-" * 50000 + "1"` raises `MemoryError`, and a sum of 20,000 ones raises `RecursionError`. Both escape from `Supervisor.run()`.
   - **Fix:** Add `RecursionError` and `MemoryError` to the `except` clauses. Return the normal screen error, or `SYNTAX_ERROR` in `normalise`. Add one test for each function.
   - **If we skip it:** One runaway model output stops a whole batch.

3. **A script can reach `os` when run without Docker** (`verifier/runner/screen.py:3-9`, `README.md:15`)
   - **What this is:** The screen blocks `import os`, but not modules that CadQuery itself has loaded.
   - **Problem:** `cq.occ_impl.shapes.warnings.sys.modules['os'].getpid()` passes the screen and runs. From there a script can run any command. On Windows there is no write limit either. The README says a sandbox like this can be escaped, but still shows the local command as an equal option.
   - **Fix:** Say in the README that the local command is only for scripts you trust, and use `run_sandboxed.sh` for model output. Adding `warnings`, `sys` and `modules` to `BANNED_ATTRS` closes this one path. Don't try to list every path: Docker is the real barrier.
   - **If we skip it:** A bad script run locally has full access to your files.

4. **Typo in the uncommitted conventions change** (`docs/conventions.md:469`)
   - **What this is:** The example that shows how to write an assumption.
   - **Problem:** Your working copy changes `symmetric_v` to `vsymmetric_v`. That field does not exist.
   - **Fix:** Put `symmetric_v` back before you commit. The same uncommitted edit changed `GD&T` to `GD&amp;T` at line 36, probably from a formatter; undo that too.
   - **If we skip it:** People and models that copy the example write broken specs.

## Should fix

5. **There are two copies of the bracket schema** (`verifier/schemas/bracket.schema.json`)
   - **What this is:** The format rules for a spec. `lint.py` loads the copy in `verifier/spec/`.
   - **Problem:** Nothing loads the copy in `verifier/schemas/`, and it is the older version. The two already differ.
   - **Fix:** Delete `verifier/schemas/`. It is not in git yet, so just don't commit it.
   - **If we skip it:** Someone edits the wrong file and sees no effect.

6. **The lint accepts assumptions about fields that don't exist** (`verifier/spec/bracket.schema.json:261`, `verifier/spec/lint.py`)
   - **What this is:** Each assumption names a spec field.
   - **Problem:** The pattern allows any lowercase name after `legs[...]`. Entries marked `free` for `legs[base].banana`, and for `legs[top].length` on an L bracket with no `top` leg, both pass. The typo in item 4 would pass too if marked `free`.
   - **Fix:** List the real field names in the pattern instead of `[a-z_]+`. In `_check_assumptions`, report a leg or bend that the spec doesn't have. Add both cases to `BROKEN` in `spec_test.py`.
   - **If we skip it:** Misspelt entries stay in the benchmark specs unnoticed.

7. **`run_one` reports success for a part that failed the gate** (`verifier/run_one.py:16`)
   - **What this is:** The exit code tells a shell script whether the run worked.
   - **Problem:** `result = cq.Workplane().rect(1,1)` has no solid. The gate says `passed: false`, but the output says `"ok": true` and the exit code is 0.
   - **Fix:** Return 0 only when `ok` and `summary.gate.passed` are both true. If `ok` is meant to say only "the script ran", keep it and state that in the README.
   - **If we skip it:** Anything that relies on the exit code counts bad parts as good.

8. **`normalise` can break a script that uses a helper function** (`verifier/dataset/normalise.py:86-90`)
   - **What this is:** `final_target` mode renames the last variable to `result`, and skips the script if the old name is used later.
   - **Problem:** It only looks at code below the assignment. `def helper(): use(r)`, then `r = 1`, then `helper()` is renamed and marked `ok`. `helper()` then fails because `r` is gone.
   - **Fix:** Also return `NAME_USED_AFTER` when a function or lambda above the assignment reads the name. Add that case to the skip tests.
   - **If we skip it:** Broken scripts can enter the training data labelled as good.

9. **No test runs the reference scripts** (`tests/reference/bkt-001.py` to `bkt-003.py`)
   - **What this is:** Hand-written correct answers for the first three specs.
   - **Problem:** The specs are tested, the scripts are not. Commit `2e675eb` already had to fix hole positions in one of them.
   - **Fix:** Add one parametrized test that runs each script through the existing `sup` fixture and asserts that the gate passed. Compare against the spec once the checker exists.
   - **If we skip it:** A broken reference looks like a checker bug later.

10. **`usage_scan.py` depends on the Windows text encoding** (`usage_scan.py:35`, `37`, `41`, `46`)
    - **What this is:** The script that counts CadQuery calls in a dataset.
    - **Problem:** It opens files without `encoding="utf-8"`. On Windows, Python 3.12 then uses the system code page, so characters such as `Ø` or `°` are garbled or stop the script. `scan_normalise.py` already does this correctly.
    - **Fix:** Add `encoding="utf-8"` to the four reads.
    - **If we skip it:** Results can differ between Windows and Linux.

11. **The README promises version numbers that reports don't contain** (`README.md:9`, `docs/conventions.md:3`)
    - **What this is:** The rule that every report records the schema, check library, CadQuery and OpenCASCADE versions.
    - **Problem:** No report contains any version. The fact sheet and check library don't exist yet either (`"sheet": None` in `worker.py:10`).
    - **Fix:** Mark the rule as planned. Add the versions when you build the fact sheet, not before.
    - **If we skip it:** Readers trust old results that can't be traced to a version.

12. **`uv run pytest` skips the Stitch Bench tests** (`pyproject.toml:27`, `README.md:72-76`)
    - **What this is:** The documented way to run the tests.
    - **Problem:** It only covers `tests/`. The 44 tests in `stitch-bench/tests/` need a separate command, and the main README doesn't say so.
    - **Fix:** Add that command to the README: `cd stitch-bench`, then `python -m pytest tests`. Keep the suites separate, because this one takes over a minute.
    - **If we skip it:** Stitch Bench can break while the tests look green.

## Nice to have

13. **Stitch Bench examples are stored twice** (`stitch-bench/parts/`, `stitch-bench/stitchbench/examples/`)
    - **What this is:** Four sample parts. The app copies them into `parts/` when that folder is empty.
    - **Problem:** Both folders are in git, so trying out a part shows up as a code change. That is why `gusseted_bracket.py` is modified now.
    - **Fix:** Stop tracking `parts/` with `git rm -r --cached stitch-bench/parts` and add it to `.gitignore`. Your local files stay.
    - **If we skip it:** Experiments keep appearing in commits.

14. **The HTML copy of the conventions is out of date** (`docs/conventions-preview.html`)
    - **What this is:** A 1,389-line rendered copy of `conventions.md`.
    - **Problem:** It already misses changes, such as `thickness` in the `legs[]` row. Nothing in the repo rebuilds it.
    - **Fix:** Delete it and use a Markdown preview.
    - **If we skip it:** Someone reads old rules.

15. **Two listed dependencies are never imported** (`pyproject.toml:11`, `18`)
    - **What this is:** `numpy` (runtime) and `hypothesis` (dev).
    - **Problem:** No Python file or notebook here imports them. If CadQuery needs `numpy`, it installs it itself.
    - **Fix:** `uv remove numpy` and `uv remove --dev hypothesis`. Add them back when code needs them.
    - **If we skip it:** Two extra version limits to maintain.

16. **The bkt-001 script doesn't match its written description** (`tests/reference/bkt-001.py:6`, `docs/conventions.md` section 13)
    - **What this is:** The worked example says the reference has a gusset with 30 mm legs.
    - **Problem:** The script builds `(60 - 3) * 0.75 = 42.75` mm legs.
    - **Fix:** Decide which is right and change the other.
    - **If we skip it:** The main example in the docs contradicts its own reference.

17. **The new spec files have docstrings** (`verifier/spec/lint.py`, `tests/src/spec_test.py`)
    - **What this is:** You removed docstrings from the project in commit `a95b18a`.
    - **Problem:** These two uncommitted files bring them back.
    - **Fix:** Remove them. Keep the usage line for the lint by moving it to the README, which doesn't mention the lint yet.
    - **If we skip it:** Only the style is inconsistent.

## Summary

**Verdict:** The design is sound, but fix 1 and 2 before you trust any batch results. Fix 4 and 5 before your next commit.

**Lean:** about -1,850 lines (283 schema, 178 example parts, 1,389 HTML), -2 direct dependencies possible.

**Not checked:**
- The Docker image was not built or run.
- In Stitch Bench I read the server and start-up code and ran the tests. I did not review the geometry, worker or browser code.
- `test.ipynb` (43 cells) was only skimmed. It holds old copies of `screen_source`, but it has uncommitted work, so I don't recommend deleting it without a look.
- Items 10 and 16 come from reading the code. I did not run them.
- I did not check whether each spec is a fair reading of its prompt.

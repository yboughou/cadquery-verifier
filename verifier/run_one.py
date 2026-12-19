"""
Run one CadQuery script read from stdin and print its report as JSON.

    python -m verifier.run_one < script.py

This is the container's entry point (see Dockerfile and run_sandboxed.sh).
The script still goes through the full supervisor path: source screen, then
a separate worker process with a timeout.
"""
from __future__ import annotations
import json
import sys

from verifier.runner.supervisor import Supervisor


def main() -> int:
    src = sys.stdin.read()
    with Supervisor() as sup:
        report = sup.run(src)
    # default=str: anything that is not plain JSON is printed as text, never
    # a crash at the very last step.
    json.dump(report, sys.stdout, default=str)
    sys.stdout.write("\n")
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())

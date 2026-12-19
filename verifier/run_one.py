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

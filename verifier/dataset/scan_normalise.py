"""
Count normalise() reasons over a dataset, in both modes.

    uv run python -m verifier.dataset.scan_normalise cad_data_train_high.json
    uv run python -m verifier.dataset.scan_normalise path/to/CADPrompt --glob "**/Python_Code.py"

A .json file is read as CAD-Coder format (code in messages[1].content).
A directory is read as one script per file matching --glob.
--show N prints up to N skipped scripts per reason, to read by hand.
"""
import argparse
import collections
import json
import re
from pathlib import Path

from verifier.dataset.normalise import MODES, normalise

FENCE = re.compile(r"^\s*```(?:python)?\s*\n(.*?)\n?```\s*$", re.DOTALL)


def strip_fence(src):
    m = FENCE.match(src)
    return m.group(1) if m else src


def load(path, glob):
    p = Path(path)
    if p.is_dir():
        return [f.read_text(encoding="utf-8") for f in sorted(p.glob(glob))]
    data = json.loads(p.read_text(encoding="utf-8"))
    return [strip_fence(d["messages"][1]["content"]) for d in data]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--glob", default="**/*.py")
    ap.add_argument("--show", type=int, default=0)
    args = ap.parse_args()

    scripts = load(args.path, args.glob)
    print(f"{len(scripts)} scripts")
    for mode in MODES:
        counts = collections.Counter()
        examples = collections.defaultdict(list)
        for src in scripts:
            _, reason = normalise(src, mode)
            counts[reason] += 1
            if len(examples[reason]) < args.show:
                examples[reason].append(src)
        print(f"\n{mode}:")
        for reason, n in counts.most_common():
            print(f"  {reason:<20} {n:>6}  ({100 * n / len(scripts):.1f}%)")
        for reason, srcs in examples.items():
            if reason == "ok":
                continue
            for src in srcs:
                print(f"\n--- {mode} / {reason} ---\n{src}")


if __name__ == "__main__":
    main()

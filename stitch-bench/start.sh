#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "First start: setting up CadQuery. This takes a few minutes."
  python3 -m venv .venv || exit 1
fi
.venv/bin/python -c "import cadquery" 2>/dev/null || .venv/bin/python -m pip install --disable-pip-version-check "cadquery==2.8.0" || exit 1
exec .venv/bin/python -m stitchbench "$@"

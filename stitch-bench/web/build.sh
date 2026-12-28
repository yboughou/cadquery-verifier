#!/bin/sh
# Rebuild the interface after changing web/src. Needs Node: npm install, then ./build.sh
cd "$(dirname "$0")"
V=$(sed -n 's/.*"\(.*\)".*/\1/p' ../stitchbench/__init__.py)
npx esbuild src/main.js "--define:VERSION=\"$V\"" --bundle --minify --format=esm --outfile=../stitchbench/static/app.js
npx esbuild src/app.css --bundle --minify --loader:.woff2=file --loader:.woff=empty --asset-names=[name] --outfile=../stitchbench/static/app.css

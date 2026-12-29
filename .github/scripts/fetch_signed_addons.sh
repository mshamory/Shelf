#!/usr/bin/env bash
# Puts the add-ons signed for Firefox in src/shelf/addons/, so the build bundles them: for
# each extension, the .xpi of its manifest version from the newest release that has it. An
# extension whose version hasn't been released yet is left unsigned. Needs GH_TOKEN.
set -euo pipefail

out=src/shelf/addons
tags=$(gh release list --limit 30 --json tagName --jq '.[].tagName')
for kind in desktop android; do
  read -r name _ version < <(PYTHONPATH=src python3 -m shelf.extensions info "$kind")
  file="$name-$version.xpi"
  found=""
  for tag in $tags; do
    if gh release download "$tag" --pattern "$file" --dir "$out" --clobber 2>/dev/null; then
      found=$tag
      break
    fi
  done
  if [ -n "$found" ]; then
    echo "Bundling $file from $found"
  else
    echo "::notice::No release has $file yet: this build offers that extension unsigned"
  fi
done

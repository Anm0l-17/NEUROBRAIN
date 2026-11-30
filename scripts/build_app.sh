#!/bin/sh
# Build the NeuroBrain Dock app (and the screen reader it needs) into .neurobrain/ of
# this checkout. Nothing is launched or installed.
# An app that already exists is kept: rebuilding changes its signature, and macOS then
# asks for Screen Recording permission again. Delete the app to rebuild it.
# NEUROBRAIN_DATA_ROOT is the checkout whose memory and notes the app uses (default: the
# main checkout, as on the 30 November demo). Its .venv/bin/python runs the app.
set -e
cd "$(dirname "$0")/.."
ROOT=$(pwd -P)
DATA=${NEUROBRAIN_DATA_ROOT:-$(git worktree list --porcelain | sed -n '1s/^worktree //p')}
PYTHON=$DATA/.venv/bin/python
[ -x "$PYTHON" ] || { echo "No Python at $PYTHON; set NEUROBRAIN_DATA_ROOT."; exit 1; }
OUT=.neurobrain
APP=$OUT/NeuroBrain.app
mkdir -p "$OUT"

if [ -e "$OUT/window-probe" ]; then echo "Kept $OUT/window-probe"; else
  swiftc -parse-as-library -module-cache-path "$OUT/swift-cache" scripts/window_probe.swift -o "$OUT/window-probe"
  echo "Built $OUT/window-probe"
fi

if [ -d "$APP" ]; then
  # A copied checkout would otherwise run another checkout's code.
  if [ "$(plutil -extract NeuroBrainRoot raw "$APP/Contents/Info.plist")" != "$ROOT" ]; then
    echo "$APP was built for another checkout; delete it and build again."; exit 1
  fi
  echo "Kept $APP"; exit 0
fi
rm -rf "$APP.partial"
mkdir -p "$APP.partial/Contents/MacOS"
swiftc -parse-as-library -module-cache-path "$OUT/swift-cache" scripts/neurobrain_app.swift -o "$APP.partial/Contents/MacOS/NeuroBrain"
plist="$APP.partial/Contents/Info.plist"
plutil -create xml1 "$plist"
plutil -insert CFBundleExecutable -string NeuroBrain "$plist"
plutil -insert CFBundleIdentifier -string in.neurobrain.app "$plist"
plutil -insert CFBundleName -string NeuroBrain "$plist"
plutil -insert CFBundlePackageType -string APPL "$plist"
plutil -insert NeuroBrainRoot -string "$ROOT" "$plist"
plutil -insert NeuroBrainPython -string "$PYTHON" "$plist"
plutil -insert NeuroBrainData -string "$DATA" "$plist"
codesign --force --sign - "$APP.partial"
mv "$APP.partial" "$APP"
echo "Built $APP (uses the memory in $DATA)"

#!/bin/sh
# Build the window probe, the menu-bar capture app and the gate's stub apps into
# .neurobrain/ of this checkout. Nothing is launched or installed.
# An app that already exists is kept: rebuilding changes its signature, and macOS
# then asks for Screen Recording permission again. Delete the app to rebuild it.
# NEUROBRAIN_PYTHON chooses the interpreter the app runs (default: python3 on PATH).
set -e
cd "$(dirname "$0")/.."
ROOT=$(pwd -P)
PYTHON=$(command -v "${NEUROBRAIN_PYTHON:-python3}") || PYTHON=
case $PYTHON in
  /*) ;;
  *) echo "Python not found; set NEUROBRAIN_PYTHON to an absolute path."; exit 1 ;;
esac
OUT=.neurobrain
mkdir -p "$OUT"

compile() {
  swiftc -parse-as-library -module-cache-path "$OUT/swift-cache" "$1" -o "$2"
}

# app NAME BUNDLE_ID SOURCE MENU_BAR_ONLY
app() {
  dir="$OUT/$1.app"
  if [ -d "$dir" ]; then
    # A copied checkout would otherwise keep using the original one's database.
    if [ "$(plutil -extract NeuroBrainRoot raw "$dir/Contents/Info.plist")" != "$ROOT" ]; then
      echo "$dir was built for another checkout; delete it and build again."; exit 1
    fi
    echo "Kept $dir"; return
  fi
  rm -rf "$dir.partial"
  mkdir -p "$dir.partial/Contents/MacOS"
  compile "$3" "$dir.partial/Contents/MacOS/$1"
  plist="$dir.partial/Contents/Info.plist"
  plutil -create xml1 "$plist"
  plutil -insert CFBundleExecutable -string "$1" "$plist"
  plutil -insert CFBundleIdentifier -string "$2" "$plist"
  plutil -insert CFBundleName -string "$1" "$plist"
  plutil -insert CFBundlePackageType -string APPL "$plist"
  plutil -insert LSUIElement -bool "$4" "$plist"
  plutil -insert NeuroBrainRoot -string "$ROOT" "$plist"
  plutil -insert NeuroBrainPython -string "$PYTHON" "$plist"
  codesign --force --sign - "$dir.partial"
  mv "$dir.partial" "$dir"
  echo "Built $dir"
}

compile scripts/window_probe.swift "$OUT/window-probe"
echo "Built $OUT/window-probe"
app NeuroBrainCapture in.neurobrain.capture scripts/capture_app.swift YES
app VaultFixture com.example.fixture.vault scripts/stub_app.swift NO
app TerminalFixture com.example.fixture.terminal scripts/stub_app.swift NO

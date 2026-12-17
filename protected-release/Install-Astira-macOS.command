#!/bin/bash
set -euo pipefail

REPOSITORY="FatihMakes/Mark-LVIII"
RELEASE="https://github.com/${REPOSITORY}/releases/latest/download"
ARCH="$(uname -m)"
case "$ARCH" in
    arm64) ASSET="Astira-macos-arm64.zip" ;;
    x86_64) ASSET="Astira-macos-x64.zip" ;;
    *) echo "Unsupported Mac architecture: $ARCH"; read -r -p "Press Return to close."; exit 1 ;;
esac

TMP="$(mktemp -d)"
trap 'status=$?; rm -rf "$TMP"; if [ "$status" -ne 0 ]; then echo "Astira setup failed."; read -r -p "Press Return to close."; fi' EXIT

echo "Downloading Astira for macOS..."
curl --fail --location --retry 3 --output "$TMP/$ASSET" "$RELEASE/$ASSET"
curl --fail --location --retry 3 --output "$TMP/SHA256SUMS" "$RELEASE/SHA256SUMS"

EXPECTED="$(awk -v file="$ASSET" '$2 == file || $2 == "*" file {print $1; exit}' "$TMP/SHA256SUMS")"
if [ -z "$EXPECTED" ]; then
    echo "The release checksum for $ASSET is missing."
    exit 1
fi
ACTUAL="$(shasum -a 256 "$TMP/$ASSET" | awk '{print $1}')"
if [ "$ACTUAL" != "$EXPECTED" ]; then
    echo "The downloaded package failed its SHA-256 check."
    exit 1
fi

mkdir -p "$TMP/unpacked" "$HOME/Applications"
ditto -x -k "$TMP/$ASSET" "$TMP/unpacked"
APP="$TMP/unpacked/Astira.app"
if [ ! -d "$APP" ]; then
    echo "The download is missing Astira.app."
    exit 1
fi

ditto "$APP" "$HOME/Applications/Astira.app"
APP="$HOME/Applications/Astira.app"
mkdir -p "$APP/Contents/MacOS/config" "$APP/Contents/MacOS/memory" \
    "$APP/Contents/MacOS/plugins" "$APP/Contents/MacOS/reports"
if [ ! -f "$APP/Contents/MacOS/config/api_keys.json" ]; then
    printf '{}\n' > "$APP/Contents/MacOS/config/api_keys.json"
fi

echo "Astira is installed in ~/Applications."
echo "macOS may ask you to approve microphone, camera, or accessibility access when you use those features."
echo "This build is not signed/notarized; Gatekeeper may require approval in Privacy & Security."
open "$APP"

#!/usr/bin/env bash
set -euo pipefail

REPOSITORY="FatihMakes/Mark-LVIII"
RELEASE="https://github.com/${REPOSITORY}/releases/latest/download"
ASSET="Astira-linux-x64.tar.gz"
for command in curl tar sha256sum; do
    if ! command -v "$command" >/dev/null 2>&1; then
        echo "Required system command not found: $command"
        exit 1
    fi
done

TMP="$(mktemp -d)"
trap 'status=$?; rm -rf "$TMP"; if [ "$status" -ne 0 ]; then echo "Astira setup failed."; fi' EXIT
INSTALL_DIR="${HOME}/.local/opt/Astira"

echo "Downloading Astira for Linux..."
curl --fail --location --retry 3 --output "$TMP/$ASSET" "$RELEASE/$ASSET"
curl --fail --location --retry 3 --output "$TMP/SHA256SUMS" "$RELEASE/SHA256SUMS"

EXPECTED="$(awk -v file="$ASSET" '$2 == file || $2 == "*" file {print $1; exit}' "$TMP/SHA256SUMS")"
if [ -z "$EXPECTED" ]; then
    echo "The release checksum for $ASSET is missing."
    exit 1
fi
ACTUAL="$(sha256sum "$TMP/$ASSET" | awk '{print $1}')"
if [ "$ACTUAL" != "$EXPECTED" ]; then
    echo "The downloaded package failed its SHA-256 check."
    exit 1
fi

mkdir -p "$TMP/unpacked" "$INSTALL_DIR"
tar -xzf "$TMP/$ASSET" -C "$TMP/unpacked"
PAYLOAD="$TMP/unpacked/Astira"
if [ ! -x "$PAYLOAD/Astira" ]; then
    echo "The download is missing the Astira executable."
    exit 1
fi

cp -a "$PAYLOAD/." "$INSTALL_DIR/"
mkdir -p "$INSTALL_DIR/config" "$INSTALL_DIR/memory" "$INSTALL_DIR/plugins" "$INSTALL_DIR/reports"
if [ ! -f "$INSTALL_DIR/config/api_keys.json" ]; then
    printf '{}\n' > "$INSTALL_DIR/config/api_keys.json"
fi
mkdir -p "$HOME/.local/bin"
ln -sf "$INSTALL_DIR/Astira" "$HOME/.local/bin/astira"

echo "Astira is installed in $INSTALL_DIR."
echo "Launching Astira now..."
"$INSTALL_DIR/Astira"

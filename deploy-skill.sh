#!/usr/bin/env bash
# Deploy the canonical SKILL.md from this repo into the openclaw skills dir
# where Optimus (running in openclaw-tzrl-openclaw-1) will pick it up via
# skills.load.extraDirs in openclaw.json.
#
# Run as root (the openclaw data tree is owned by ubuntu:ubuntu, but chown
# requires root).
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)/skill/SKILL.md"
DEST_DIR="/docker/openclaw-tzrl/data/.openclaw/skills/docker-observer"
DEST="$DEST_DIR/SKILL.md"

if [[ ! -f "$SRC" ]]; then
  echo "missing canonical SKILL.md at $SRC" >&2
  exit 1
fi

mkdir -p "$DEST_DIR"
cp "$SRC" "$DEST"
chown -R ubuntu:ubuntu "$DEST_DIR"
echo "deployed: $SRC -> $DEST"
echo "owner: $(stat -c '%U:%G' "$DEST") size: $(stat -c '%s' "$DEST")B"
echo
echo "Note: openclaw must be restarted (or hot-reloaded) to pick up changes."
echo "      docker compose -f /docker/openclaw-tzrl/docker-compose.yml up -d openclaw"

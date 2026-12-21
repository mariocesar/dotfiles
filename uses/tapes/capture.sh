#!/usr/bin/env bash
# Regenerate all /uses highlight screenshots into uses/assets/.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"

export PATH="$HOME/.local/share/mise/shims:$PATH"
mkdir -p uses/assets

vhs uses/tapes/git-punchcard.tape
vhs uses/tapes/worldclock.tape
vhs uses/tapes/cctop.tape
python3 uses/tapes/share-shot.py

rm -rf /tmp/vhs-git-punchcard.gif /tmp/vhs-worldclock.gif /tmp/vhs-cctop.gif \
    /tmp/vhs-xdg /tmp/vhs-cctop-demo /tmp/vhs-cctop-home

ls -lh uses/assets/

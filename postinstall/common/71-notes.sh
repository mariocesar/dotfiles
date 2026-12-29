#!/bin/sh
set -eu

command -v uv >/dev/null 2>&1 || { echo "No uv, skipping"; exit 0; }

# pytest goes in the tool's venv, where `just test` runs it.
uv tool install --quiet --editable "$DOTFILES_ROOT/notes" --with pytest

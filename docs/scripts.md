# Scripts

Conventions for commands in `home/*/.local/bin/`. Which bucket a script goes in
is in `AGENTS.md`; how its Python is written is in `docs/python.md`.

## Names

- One English word for one job, reading as a sentence with its arguments: `share
  ~/Downloads`, `ask "…"`, `agenda`.
- More than one word: verb first, hyphenated: `update-preferences`,
  `setup-snapshot`.
- A helper for one tool leads with that tool's name: `git-watch` (runs as `git
  watch`), `nvim-pipe`, `tmux-log`.
- Check for collisions before creating the file: `command -v <name>`, and
  `pacman -F usr/bin/<name>` on Arch. Avoid near-twins of existing scripts:
  `browse` next to `browser` reads as "open the browser".

## Header

- Line 2 is one sentence saying what the script does: `# Print the current USDT
  price of …`. `uses/uses.py` publishes it on the /uses page, and skips a script
  without it.
- In a uv script the sentence still goes on line 2, above `# /// script`.

## Language

- Shell starts with `set -eu`, or `set -euo pipefail` when a failure inside a
  pipe matters. Helper functions read as English: `command_exists`,
  `load_if_exists`.
- Python with only the stdlib: `#!/usr/bin/env python3`.
- Python with dependencies: a uv inline script, `#!/usr/bin/env -S uv run
  --quiet --script` plus a `# /// script` block. No venv, no requirements file.
- A uv script that outgrows one file, like `cctop`, keeps its header and imports
  a package of its name at the root of the repo.
- A tool that needs its own tests, pinned dependencies and checks, like `notes`,
  is a uv project at the root of the repo instead, with no script in `home/`. A
  `postinstall/common/` hook installs it with `uv tool install --editable`.

## Behavior

- A uv script that serves a page carries its HTML, CSS and JS inside, so it
  stays one file. The page follows `docs/ui.md`.
- Ctrl+C exits quietly, without a traceback.

## Shell functions

- They live in `home/common/.config/zsh/functions.zsh`, or in `linux.zsh` and
  `macos.zsh` for one OS. `.aliases` holds only aliases.
- A function is small enough not to deserve a file. One that grows becomes a
  script, unless it needs the shell itself, as `keepchecking` needs its aliases.
- Directly above it goes one sentence saying what it does, as on line 2 of a
  script. `uses/uses.py` publishes it, and skips a function without it.
- A helper starts with `_`: it gets its sentence too, but is never published.

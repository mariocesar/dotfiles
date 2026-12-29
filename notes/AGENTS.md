# AGENTS.md

`notes`: plain Markdown notebooks under `~/.notes`, resolved from the current
directory. An experiment: the interface and the filesystem semantics are what is
being tested; the Python is disposable. It is a uv project of its own inside the
dotfiles, whose root `AGENTS.md` still applies.

## Goals and principles

This is a personal note-taking tool. Test everyday ergonomics and filesystem
semantics through actual use; add features when that use demonstrates a need.
Python is disposable, while the command interface and ordinary files are the
durable parts.

The filesystem is the database. `~/.notes/` is the library, a notebook is a
directory, and a note is a Markdown file. Notes must remain readable, editable,
and searchable without the CLI. No database or notebook registry is required.

Notebook identity is portable across operating systems:
`/Users/mario/Projects/foo` and `/home/mario/Projects/foo` both map to
`~/.notes/home/Projects/foo`. Use the logical path relative to `$HOME`,
preserving symlinks rather than resolving physical locations. Do not hash paths,
flatten them, or use Git remotes as identities. A directory inside the library
is its own notebook, also when reached through a project's `.notes` link.

Git only discovers the filesystem container: use the working-tree root inside a
repository, otherwise cwd. Mirror that container's home-relative path beneath
`home/`. The only write into a repository is `link` excluding its own `.notes`
in `.git/info/exclude`. Explicit notebooks live under `named/NAME` and are
independent of cwd; `global`, `journal`, and host names are ordinary names.
Paths outside `$HOME` and special host resolution are outside the MVP.

## Note workflows

- `path` prints the notebook directory. Bare `notes` prints help, so scripts and
  shortcuts name the command.
- `list` prints every Markdown file in the notebook, sorted, one path per line;
  it recurses, so nested notebooks' notes are included.
- `file` resolves or creates `notes.md` for ongoing notes that are updated over
  time.
- `today` resolves or creates the day's file in the `journal` notebook,
  `YYYY/MM/YYYY-MM-DD.md`, whatever the current notebook: there is one journal.
  Repeated calls return the same file without appending content.
- `today --entry` appends `## HH:MM` followed by a blank line using local time,
  preserving existing text. Every call appends an entry, even within the same
  minute. `nj --entry` does this and opens the editor.
- `link` resolves or creates `.notes` in the container, a symlink to the
  notebook, so tools that only read the project (coding agents) can read the
  notes. Repeated calls change nothing; anything else named `.notes` is an
  error, never replaced.
- `config` resolves or creates the user's `config.toml`, without parsing it.
  `notesrc` edits it with `$EDITOR`, not `notes editor`, which a broken config
  breaks.

Daily naming is a file policy, not another notebook type. Multiple daily entries
belong in the same daily file; timestamped standalone-note commands are outside
the current scope.

Core path operations print only the resulting path to stdout; errors go to
stderr. The CLI owns notebook resolution, file creation, and entry conventions.
It never launches an editor or renders Markdown. Shell helpers compose those
paths with an editor, a viewer, `rg`, `fd`, and `fzf` for editing, browsing,
searching, and selection. `editor`, `viewer`, `preview` and `zsh` explicitly
print their respective command and shell code.

## Files

- `src/notes/` — the `notes` command, as a package. Typer is the only runtime
  dependency; the rest is stdlib.
  - `cli.py` — the Typer app: arguments in, one path out. Reports a `NotesError`
    as `notes: <message>` on stderr, exit 1.
  - `notebooks.py` — the service: resolves a notebook, creates its files,
    appends entries, links it into the project. `today --entry` appends `##
    HH:MM` and a blank line using local time, preserving existing text; plain
    `today` only resolves/creates the daily file. `nj --entry` forwards the
    flag.
  - `config.py` — reads the user's config file, creates it for `notes config`,
    and holds the viewer table.
  - `doctor.py` — `notes doctor`: one line per check of the install, `ok`,
    `warn` or `FAIL`. It asks an interactive zsh whether it loads the shortcuts.
  - `utils.py` — `NotesError`, `logical_cwd` and `git`, shared by the others.
  - `notes.zsh` — the shortcuts (`n`, `nj`, `ns`, `nsa`, `nb`, `ne`, `ncd`,
    `notesrc`) and completion: Typer's for `notes`, which the app answers, and
    its own for the shortcuts. Its header holds the principles: read it before
    changing either file.
- `tests/` — pytest, one file per module. Every test runs in a throwaway
  `$HOME`.
- `pyproject.toml`, `uv.lock` — the uv project: the `notes` entry point, pytest
  in the dev group. `notes.zsh` ships inside the package; `notes zsh` prints it.
- `Justfile` — `just test` (pytest from the tool's venv), `just check` (ruff and
  ty) and `just format [FILE...]` (ruff), both through `uv tool run`. Ruff's
  rules are the dotfiles' `ruff.toml`, which `pyproject.toml` extends.
- `.claude/settings.json`, `.claude/hooks/format-ruff.sh` — a hook that runs
  `just format` on every Python file Claude Code writes or edits, in sessions
  started in `notes/`.
- `../postinstall/common/71-notes.sh` — installs the command, on every
  `install.py` run.
- `${XDG_CONFIG_HOME:-~/.config}/notes/config.toml` — the user's config,
  `../home/common/.config/notes/config.toml` here; `notes config` prints its
  path. `editor`, read by `notes editor`, which prints it (else `$EDITOR`, else
  `vi`), and `viewer`, a name from the `VIEWERS` table in `config.py` (`plain`,
  `nvim`, `glow` or `leaf`, else `glow`): `notes viewer` prints its command to
  open a note and `notes preview` its command to render one into fzf's preview;
  the shortcuts run what they print.

Notebook resolution, file creation, and entry conventions belong in
`notebooks.py`; ways to edit, browse, search, or select belong in `notes.zsh`.
Keep external-tool composition in the shell helpers; the one exception is the
viewer table in `config.py`, which holds each viewer's commands as data, printed
and never run. This file is authoritative for goals and principles; the shell
header is a reminder.

## Deferred on purpose

Waiting on usage, not anticipation: `nt`/`ng` shortcuts, host-specific notebooks
(use `-n prod-api`), calendar as a notebook kind. Outside the MVP: indexing,
SQLite, tags, backlinks, frontmatter, git history, sync, registries, TUI/GUI,
MCP. Check this list before extending.

## Install

`install.py` runs `postinstall/common/71-notes.sh`, the same on Linux and macOS:
an editable `uv tool install` into `~/.local/bin/notes`. `--with pytest` puts
pytest in the tool's venv, the only venv: there is no project `.venv`. Editable:
`src/notes`, `notes.zsh` included, runs from this folder, so edits are live (a
new shell for `notes.zsh`); run `install.py` again only when `pyproject.toml`
changes.

`.zshrc` loads `notes.zsh` with `eval "$(notes zsh)"`, after `compinit` so the
completion registers.

uv supplies Python 3.12+ to the tool, so the Mac's system `python3` (3.9) does
not matter.

## Verify

`just test`, not `uv run pytest`, which would create a `.venv`. By hand, run the
install against a throwaway home, so the real `~/.notes` gets nothing:

```
HOME=$(mktemp -d) notes today --entry
```

After installing: `notes doctor`. It runs an interactive zsh, so it checks the
real `.zshrc`.

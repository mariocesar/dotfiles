# AGENTS.md

`notes` is a uv project of its own inside the dotfiles: Markdown notebooks under
`~/.notes`, resolved from the current directory. The repo root `AGENTS.md` still
applies. This file adds what is specific to notes.

- `TELOS.md` says what notes is for. Check a new command, option or rule against
  it.
- `ONTOLOGY.md` has the words the telos and the code depend on. They are working
  words: when one is wrong, change it there.

`TELOS.md` lists what is still open. An open item is the owner's to decide: ask,
don't settle it in code. A change that settles one updates the file with it.

## Resolving a notebook

`/Users/mario/Projects/foo` and `/home/mario/Projects/foo` both map to
`~/.notes/home/Projects/foo`: use the logical path, not the physical one. A
symlink to a folder inside a repository gives that repository's notebook. A
linked worktree gives the main worktree's, or its own when the main one can't be
reached on the shell's path. A directory inside the library is its own notebook,
also when reached through a project's `.notes` link.

The only writes into a repository are `link`'s: the `.notes` symlink, and its
line in `.git/info/exclude`. Paths outside `$HOME` are an error.

## Note workflows

- `path` prints the notebook directory. Bare `notes` prints help, so scripts and
  shortcuts name the command.
- `list` prints every Markdown file in the notebook, sorted, one path per line;
  it recurses, so nested notebooks' notes are included.
- `file` resolves or creates `notes.md` for ongoing notes that are updated over
  time.
- `todo` resolves or creates `TODO.md`, the notebook's open work: a list of
  entries, or an index to the notes that hold them. A new one gets a title and
  `## Quick entries`; an existing one is never reformatted.
- `todo --add TEXT` adds `- [ ] TEXT` after the last of the quick entries, and
  adds that heading at the end of a file without it.
- `journal` resolves or creates `JOURNAL.md`, the notebook's dated entries.
- `journal --add TEXT` adds TEXT at the end, under a `## YYYY-MM-DD` heading for
  the local date, which is added once a day.
- `history` resolves or creates `HISTORY.md`. `history --add TEXT` adds `- TEXT`
  under the local date's heading, added above the older days.
- `--add` without TEXT leaves an empty entry to fill in, one at most: the next
  one without TEXT uses it. TEXT never does, since the owner may be typing in
  it. TEXT that starts with a dash goes after `--`.
- A notebook is locked while an entry goes in, so agents can add at once. A
  special note is not created beside a file whose name differs only in case.
- `--line` prints the entry's line instead of the path. `n` uses it to open the
  editor there, with `+LINE`, and nvim in insert mode when the entry is empty.
- `link` resolves or creates `.notes` in the checkout, a symlink to the
  notebook, so tools that only read the project (coding agents) can read the
  notes. Repeated calls change nothing; anything else named `.notes` is an
  error, never replaced.
- `config` resolves or creates the user's `config.toml`, without parsing it.
  `notesrc` edits it with `$EDITOR`, not `notes editor`, which a broken config
  breaks.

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
    appends entries, links it into the project.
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
and never run. The header of `notes.zsh` is a reminder of the principles; the
files named above are authoritative.

## Deferred on purpose

Waiting on usage, not anticipation: `nt`/`ng` shortcuts, host-specific notebooks
(use `-n prod-api`), calendar as a notebook kind, a command for a note with its
own timestamp. Outside the MVP: indexing, SQLite, tags, backlinks, frontmatter,
git history, sync, registries, TUI/GUI, MCP. Check this list before extending.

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
HOME=$(mktemp -d) notes journal --add test
```

After installing: `notes doctor`. It runs an interactive zsh, so it checks the
real `.zshrc`.

# notes

Plain Markdown notebooks under `~/.notes`, resolved from the current directory.
The filesystem is the database: `notes` prints a path, and everything else is
your editor, `rg`, `fd`, `fzf` and `glow`.

I built it for my own use, so it follows how I work. I share it for others to
see and learn from, with no promise that it will work for them.

```
notes path                 # ~/.notes/home/<git root relative to $HOME>
notes file                 # that notebook's notes.md
notes todo                 # that notebook's TODO.md
notes list                 # every note in it, one path per line
notes journal              # that notebook's JOURNAL.md
notes history              # that notebook's HISTORY.md
notes link                 # <git root>/.notes, a link to the notebook
```

`link` puts the notebook inside the project so tools that only read the project,
like coding agents, can read the notes. In a git repository it adds `/.notes` to
`.git/info/exclude`, so the link is never committed.

`TODO.md`, `JOURNAL.md` and `HISTORY.md` are special notes: every notebook can
have one of each, so there is no file name to remember. `--add` puts an entry in
its place, and never changes what is already written:

```sh
notes todo --add "call the ISP"  # - [ ] call the ISP, under ## Quick entries
notes journal --add "an idea"    # under today's date, at the end
notes history --add "v2 is out"  # - v2 is out, under today's date, on top
n todo --add                     # open the editor on a new entry
n journal --add                  # or on a new line under today's date
nj --add                         # the same for the journal notebook, from anywhere
```

`notes --help` lists the zsh shortcuts in `notes.zsh`. They open the editor from
`~/.config/notes/config.toml`, else `$EDITOR`, else `vi`; `notesrc` edits that
file, always with `$EDITOR`; `nb` and `ne` pick a note with fzf: `nb` views it
and `ne` edits it. The viewer, which also renders the fzf preview, is `plain`,
`nvim`, `glow` or `leaf` in the same file, else `glow`:

```toml
editor = "nvim"
viewer = "leaf"
```

## Install

The dotfiles' `install.py` installs it on Linux and macOS alike, with
[uv](https://docs.astral.sh/uv/), as an editable tool: it runs from this folder,
so edits are live. `.zshrc` loads the shortcuts and completion, after
`compinit`:

```
command_exists notes && eval "$(notes zsh)"
```

The shortcuts use the viewer (`glow` by default), `rg`, `fd` and `fzf`; `git`
makes notebooks follow the repository root. `notes doctor` checks the install
and all of these.

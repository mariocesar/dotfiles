"""The notes command: parse the arguments, print one path. Shortcuts: notes.zsh."""

import sys
from collections.abc import Callable
import datetime as dt
from functools import partial
from pathlib import Path
from typing import Annotated

import typer

from . import config, doctor, notebooks
from .utils import NotesError


# \b keeps the next paragraph's lines as written instead of rewrapping them
DESCRIPTION = """\
Resolve a notebook and print a path inside it. Notes are plain Markdown files.

\b
  ~/.notes/home/<path>   the git root (else cwd) relative to $HOME; the default,
                         and one for all of a repository's worktrees
  ~/.notes/named/NAME    an explicit notebook, with -n NAME
"""

EPILOG = """\
\b
zsh shortcuts (eval "$(notes zsh)" in .zshrc):
  n [-n NAME]        edit the notebook's notes.md
  n todo             edit its TODO.md; n journal and n history, the others
  n todo --add       the same, on a new entry
  nj                 edit the journal notebook's JOURNAL.md; nj --add as above
  ns PATTERN         search the notebook
  nsa PATTERN        search the whole library
  nb [-n NAME]       pick a note with fzf and view it
  ne [-n NAME]       pick a note with fzf and edit it
  ncd [-n NAME]      cd into the notebook
  they open `notes editor`: editor in ~/.config/notes/config.toml, else $EDITOR
  nb opens with, and nb and ne preview with, the viewer in config.toml:
  viewer = "plain", "nvim", "glow" or "leaf"; glow if not set
  notesrc            edit that config.toml with $EDITOR, else vi

\b
with other tools:
  nvim "$(notes file)"                    edit the persistent note
  notes todo --add "call the ISP"         add an entry without opening the file
  glow -a "$(notes path)"                 browse the notebook
  rg --hidden postgres "$(notes path)"    search the notebook
  rg --hidden postgres ~/.notes           search everything
  rg -tmd -m1 -d1 '^# ' "$(notes path)"   each note's title
  ls ~/.notes/named                       the named notebooks
  notes list | fzf                        pick a note
  cd "$(notes path)"

\b
Mirrored dot-dirs (home/.ssh) are hidden: pass --hidden to rg, -H to fd, -a to glow.
`notes link` puts .notes in the git root (else cwd) for tools that only read the project.
"""

# add_completion also registers the completion notes.zsh calls into
app = typer.Typer(
    help=DESCRIPTION,
    epilog=EPILOG,
    rich_markup_mode="rich",
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)


def complete_name(incomplete: str) -> list[str]:
    return sorted(
        path.name
        for path in (notebooks.library() / "named").glob(f"{incomplete}*")
        if path.is_dir()
    )


@app.callback()
def notebook(
    ctx: typer.Context,
    name: Annotated[
        str | None,
        typer.Option(
            "-n",
            "--name",
            metavar="NAME",
            help="a named notebook instead of the one for cwd",
            autocompletion=complete_name,
        ),
    ] = None,
) -> None:
    ctx.obj = name


@app.command()
def path(ctx: typer.Context) -> None:
    """the notebook directory"""
    print(notebooks.resolve(ctx.obj))


@app.command()
def file(ctx: typer.Context) -> None:
    """the notebook's notes.md"""
    print(notebooks.notes_file(notebooks.resolve(ctx.obj)))


# what every special note's command takes
Text = Annotated[str | None, typer.Argument(help="with --add, the entry")]
Add = Annotated[bool, typer.Option("--add", help="add TEXT, or an empty entry to fill in")]
Line = Annotated[bool, typer.Option("--line", help="print the entry's line, not the path")]


def special(  # noqa: PLR0913
    ctx: typer.Context,
    text: str | None,
    *,
    add: bool,
    line: bool,
    file: Callable[[Path], Path],
    put: Callable[[Path, str], int],
) -> None:
    """Print the note's path, or its new entry's line."""
    if (text or line) and not add:
        raise NotesError("TEXT and --line go with --add")
    notebook = notebooks.resolve(ctx.obj)
    with notebooks.alone(notebook):
        at = put(notebook, text or "") if add else None
        print(at if line else file(notebook))


@app.command()
def todo(ctx: typer.Context, text: Text = None, *, add: Add = False, line: Line = False) -> None:
    """the notebook's TODO.md, its open work; --add: in its quick entries"""
    special(ctx, text, add=add, line=line, file=notebooks.todo_file, put=notebooks.add_todo)


@app.command()
def journal(ctx: typer.Context, text: Text = None, *, add: Add = False, line: Line = False) -> None:
    """the notebook's JOURNAL.md, what you did and thought; --add: at the end of today"""
    put = partial(notebooks.add_journal, today=dt.date.today())
    special(ctx, text, add=add, line=line, file=notebooks.journal_file, put=put)


@app.command()
def history(ctx: typer.Context, text: Text = None, *, add: Add = False, line: Line = False) -> None:
    """the notebook's HISTORY.md, what others would want to know; --add: under today, on top"""
    put = partial(notebooks.add_history, today=dt.date.today())
    special(ctx, text, add=add, line=line, file=notebooks.history_file, put=put)


@app.command("list")
def list_notes(ctx: typer.Context) -> None:
    """the notebook's Markdown files, one path per line"""
    for note in notebooks.note_files(notebooks.resolve(ctx.obj)):
        print(note)


@app.command()
def link(ctx: typer.Context) -> None:
    """link the notebook into the project as .notes, hidden from git"""
    print(notebooks.link(notebooks.resolve(ctx.obj)))


@app.command("config")
def config_file() -> None:
    """the config file, config.toml; created empty if missing"""
    print(config.config_file())


@app.command()
def editor() -> None:
    """the command to edit notes with; prints it, never runs it"""
    print(config.editor())


@app.command()
def viewer() -> None:
    """the viewer's command to open a note; prints it, never runs it"""
    print(config.viewer().open)


@app.command()
def preview() -> None:
    """the viewer's command to preview a note in fzf; prints it, never runs it"""
    print(config.viewer().preview)


@app.command()
def zsh() -> None:
    """shortcuts and completion, for eval "$(notes zsh)" in .zshrc"""
    print(Path(__file__).with_name("notes.zsh").read_text(), end="")


@app.command("doctor")
def run_doctor() -> None:
    """check that notes is installed correctly; exits 1 if a check is FAIL"""
    if not doctor.report():
        raise typer.Exit(1)


def main(argv: list[str] | None = None) -> None:
    try:
        app(argv, prog_name="notes")
    except NotesError as error:
        print(f"notes: {error}", file=sys.stderr)
        sys.exit(1)

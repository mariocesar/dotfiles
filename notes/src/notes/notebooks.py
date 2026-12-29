"""Notebooks: resolve one from context, create its files, append entries."""

import re
import datetime as dt
from functools import cache
from pathlib import Path

from .utils import NotesError, git, logical_cwd


NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


@cache
def library() -> Path:
    return Path.home() / ".notes"


def container() -> Path:
    """The git root, else cwd, as the shell sees it."""
    cwd = logical_cwd()
    lines = git("rev-parse", "--show-prefix", "--show-toplevel")
    if lines:
        prefix, toplevel = lines
        parts = Path(prefix).parts
        if parts and cwd.parts[-len(parts) :] == parts:
            return Path(*cwd.parts[: -len(parts)])  # strip git's physical prefix lexically
        if parts:
            return Path(toplevel)  # cwd reached through a symlink inside the repo
    return cwd


def home_notebook() -> Path:
    """home/<path>: the git root, else cwd, relative to $HOME."""
    cwd = logical_cwd()
    if cwd.is_relative_to(library()):
        return cwd  # a directory inside the library is its own notebook, never mirrored again
    if Path.cwd().is_relative_to(library().resolve()):
        return Path.cwd()  # same, reached through a link like <project>/.notes
    root = container()
    try:
        rel = root.relative_to(Path.home())
    except ValueError:
        raise NotesError(f"{root} is outside $HOME") from None
    return library() / "home" / rel


def named_notebook(name: str) -> Path:
    """named/NAME, independent of cwd."""
    if not NAME.fullmatch(name):
        raise NotesError(f"invalid notebook name {name!r}")
    return library() / "named" / name


def resolve(name: str | None = None) -> Path:
    """The notebook directory, created if missing: named/NAME, else the one for cwd."""
    notebook = named_notebook(name) if name else home_notebook()
    notebook.mkdir(parents=True, exist_ok=True)
    return notebook


def link(notebook: Path) -> Path:
    """<container>/.notes, a link to the notebook, created if missing and excluded from git."""
    if Path.cwd().is_relative_to(library().resolve()):
        raise NotesError("inside the library, there is no project to link")
    path = container() / ".notes"
    if not path.is_symlink() and not path.exists():
        path.symlink_to(notebook)
    elif path.resolve() != notebook.resolve():
        raise NotesError(f"{path} exists and is not a link to {notebook}")
    lines = git("rev-parse", "--git-path", "info/exclude")
    if lines:
        exclude = Path(lines[0])  # relative to cwd
        exclude.parent.mkdir(parents=True, exist_ok=True)
        text = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        if "/.notes" not in text.splitlines():
            separator = "" if not text or text.endswith("\n") else "\n"
            with exclude.open("a", encoding="utf-8") as file:
                file.write(f"{separator}/.notes\n")
    return path


def notes_file(notebook: Path) -> Path:
    """The notebook's notes.md, created if missing."""
    target = notebook / "notes.md"
    target.touch()
    return target


def note_files(notebook: Path) -> list[Path]:
    """Every Markdown file in the notebook, sorted; nested notebooks' too."""
    return sorted(notebook.rglob("*.md"))


def today_file(notebook: Path, now: dt.datetime, *, entry: bool = False) -> Path:
    """One file per day, YYYY/MM/YYYY-MM-DD.md; entry appends a ## HH:MM heading."""
    target = notebook / f"{now:%Y}/{now:%m}/{now:%Y-%m-%d}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not entry:
        target.touch()
        return target
    with target.open("a+", encoding="utf-8") as note:
        note.seek(0)
        content = note.read()
        separator = (
            ""
            if not content or content.endswith("\n\n")
            else ("\n" if content.endswith("\n") else "\n\n")
        )
        note.write(f"{separator}## {now:%H:%M}\n\n")
    return target

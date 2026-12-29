"""Notebooks: resolve one from context, create its files, append entries."""

import re
import datetime as dt
from functools import cache
import os
from pathlib import Path

from .utils import NotesError, git, logical_cwd


NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


@cache
def library() -> Path:
    return Path.home() / ".notes"


def checkout() -> Path:
    """The git root, a linked worktree's included, else cwd, as the shell sees it."""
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


def container() -> Path:
    """The checkout; from a linked worktree, the main one's."""
    root = checkout()
    lines = git(
        "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-dir", "--git-common-dir"
    )
    if lines:
        toplevel, git_dir, common_dir = lines
        if git_dir != common_dir and Path(common_dir).name == ".git":
            main = Path(common_dir).parent
            # git's paths are physical: walk from one to the other on the shell's path instead
            seen = Path(os.path.normpath(root / os.path.relpath(main, toplevel)))
            if seen.is_relative_to(Path.home()) and seen.exists() and seen.samefile(main):
                return seen
    return root


def home_notebook() -> Path:
    """home/<path>: the main worktree's root, else cwd, relative to $HOME."""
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
    """<checkout>/.notes, a link to the notebook, created if missing and excluded from git."""
    if Path.cwd().is_relative_to(library().resolve()):
        raise NotesError("inside the library, there is no project to link")
    path = checkout() / ".notes"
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


def todo_file(notebook: Path) -> Path:
    """The notebook's TODO.md, created with its first heading if missing."""
    target = notebook / "TODO.md"
    if not target.exists():
        target.write_text(f"# TODO: {notebook.name}\n\n## Quick entries\n", encoding="utf-8")
    return target


def add_todo(notebook: Path, text: str) -> int:
    """Put text in the next entry under Quick entries, the empty one if there is one; its line."""
    target = todo_file(notebook)
    text = " ".join(text.split())  # an entry is one line
    lines = target.read_text(encoding="utf-8").rstrip("\n").split("\n")
    if "## Quick entries" not in lines:
        lines += ["", "## Quick entries"]
    start = lines.index("## Quick entries") + 1
    end = start
    while end < len(lines) and not lines[end].startswith(("# ", "## ")):
        end += 1
    empty = [at for at in range(start, end) if lines[at].strip() == "- [ ]"]
    if empty:
        at = empty[0]
        lines[at] = f"- [ ] {text}"
    else:
        at = max((at + 1 for at in range(start, end) if lines[at].strip()), default=start)
        gap = [""] if at == start else []  # between the heading and its first entry
        lines[at:at] = [*gap, f"- [ ] {text}"]
        at += len(gap)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return at + 1


def journal_file(notebook: Path) -> Path:
    """The notebook's JOURNAL.md, created with its title if missing."""
    target = notebook / "JOURNAL.md"
    if not target.exists():
        target.write_text(f"# Journal: {notebook.name}\n", encoding="utf-8")
    return target


def add_journal(notebook: Path, text: str, today: dt.date) -> int:
    """Put text, or a line to write on, at the end under today's heading; its line."""
    target = journal_file(notebook)
    content = target.read_text(encoding="utf-8").rstrip("\n")
    if f"\n## {today}" not in f"\n{content}":
        content += f"\n\n## {today}"
    content = f"{content}\n\n{text}\n".lstrip("\n")
    target.write_text(content, encoding="utf-8")
    return content.count("\n")


def note_files(notebook: Path) -> list[Path]:
    """Every Markdown file in the notebook, sorted; nested notebooks' too."""
    return sorted(notebook.rglob("*.md"))

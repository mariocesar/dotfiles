"""Notebooks: resolve one from context, create its files, append entries."""

import re
import datetime as dt
from functools import cache
import os
from pathlib import Path

from .utils import NotesError, git, logical_cwd


NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
DAY = re.compile(r"## \d{4}-\d\d-\d\d")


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


def add_item(lines: list[str], heading: str, bullet: str, text: str) -> int:
    """Put text in the heading's next list item, the empty one if there is one; its line."""
    item = f"{bullet} {' '.join(text.split())}"  # an entry is one line
    start = next(at for at, line in enumerate(lines) if line.startswith(heading)) + 1
    end = start
    while end < len(lines) and not lines[end].startswith(("# ", "## ")):
        end += 1
    empty = [at for at in range(start, end) if lines[at].strip() == bullet]
    if empty:
        lines[empty[0]] = item
        return empty[0] + 1
    at = max((at + 1 for at in range(start, end) if lines[at].strip()), default=start)
    if at == start:  # the first one goes after a blank line
        lines.insert(at, "")
        at += 1
    lines.insert(at, item)
    return at + 1


def add_todo(notebook: Path, text: str) -> int:
    """Add text, or an empty item to fill in, to the quick entries; its line."""
    target = todo_file(notebook)
    lines = target.read_text(encoding="utf-8").rstrip("\n").split("\n")
    if not any(line.startswith("## Quick entries") for line in lines):
        lines += ["", "## Quick entries"]
    at = add_item(lines, "## Quick entries", "- [ ]", text)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return at


def history_file(notebook: Path) -> Path:
    """The notebook's HISTORY.md, created with its title if missing."""
    target = notebook / "HISTORY.md"
    if not target.exists():
        target.write_text(f"# History: {notebook.name}\n", encoding="utf-8")
    return target


def add_history(notebook: Path, text: str, today: dt.date) -> int:
    """Add text, or an empty item to fill in, under today's heading, the newest first; its line."""
    target = history_file(notebook)
    lines = target.read_text(encoding="utf-8").rstrip("\n").split("\n")
    if not any(line.startswith(f"## {today}") for line in lines):
        days = [at for at, line in enumerate(lines) if DAY.match(line)]
        if days:
            lines[days[0] : days[0]] = [f"## {today}", ""]
        else:
            lines += ["", f"## {today}"]
    at = add_item(lines, f"## {today}", "-", text)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return at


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

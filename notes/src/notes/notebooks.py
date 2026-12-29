"""Notebooks: resolve one from context, create its files, append entries."""

import re
from collections.abc import Generator
from contextlib import contextmanager
import datetime as dt
import fcntl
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


@contextmanager
def alone(notebook: Path) -> Generator[None]:
    """Hold the notebook, since two adds at once would lose one."""
    handle = os.open(notebook, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def special_note(notebook: Path, name: str, start: str) -> Path:
    """One of the special notes, created with its starting text if missing."""
    target = notebook / name
    same = [path.name for path in notebook.iterdir() if path.name.lower() == name.lower()]
    if not same:
        target.write_text(start, encoding="utf-8")
    elif name not in same:  # the same file on macOS, another one on Linux
        raise NotesError(f"{notebook / same[0]} is in the way of {name}: rename it")
    return target


def todo_file(notebook: Path) -> Path:
    return special_note(notebook, "TODO.md", f"# TODO: {notebook.name}\n\n## Quick entries\n")


def journal_file(notebook: Path) -> Path:
    return special_note(notebook, "JOURNAL.md", f"# Journal: {notebook.name}\n")


def history_file(notebook: Path) -> Path:
    return special_note(notebook, "HISTORY.md", f"# History: {notebook.name}\n")


def headings(lines: list[str]) -> list[int]:
    """Where the # and ## headings are, not counting comments in code blocks."""
    found, fence = [], ""
    for at, line in enumerate(lines):
        mark = re.match(r"\s*(`{3,}|~{3,})", line)
        if mark and not fence:
            fence = mark[1]
        elif mark and mark[1].startswith(fence):
            fence = ""
        elif not fence and line.startswith(("# ", "## ")):
            found.append(at)
    return found


def find_heading(lines: list[str], text: str) -> int | None:
    """Where the last heading that starts with text is."""
    return max((at for at in headings(lines) if lines[at].startswith(text)), default=None)


def append(lines: list[str], text: str) -> int:
    """Put text at the end after one blank line; where it is."""
    while lines and not lines[-1].strip():
        lines.pop()
    lines += ["", text] if lines else [text]
    return len(lines) - 1


def add_item(lines: list[str], heading: int, bullet: str, text: str) -> int:
    """Put text after the heading's last item, or without text, one empty item; its line."""
    end = next((at for at in headings(lines) if at > heading), len(lines))
    section = range(heading + 1, end)
    if not text:
        for at in section:
            if lines[at].rstrip() == bullet:
                return at + 1
    at = max((at + 1 for at in section if lines[at].strip()), default=heading + 1)
    if at == heading + 1:  # the first one goes after a blank line
        lines.insert(at, "")
        at += 1
    lines.insert(at, f"{bullet} {' '.join(text.split())}")  # an item is one line
    return at + 1


def add_todo(notebook: Path, text: str) -> int:
    """Add text, or an empty item to fill in, to the quick entries; its line."""
    target = todo_file(notebook)
    lines = target.read_text(encoding="utf-8").rstrip("\n").split("\n")
    heading = find_heading(lines, "## Quick entries")
    if heading is None:
        heading = append(lines, "## Quick entries")
    at = add_item(lines, heading, "- [ ]", text)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return at


def add_history(notebook: Path, text: str, today: dt.date) -> int:
    """Add text, or an empty item to fill in, under today's heading, the newest first; its line."""
    target = history_file(notebook)
    lines = target.read_text(encoding="utf-8").rstrip("\n").split("\n")
    heading = find_heading(lines, f"## {today}")
    if heading is None:
        heading = next((at for at in headings(lines) if DAY.match(lines[at])), None)
        if heading is None:
            heading = append(lines, f"## {today}")
        else:
            lines[heading:heading] = [f"## {today}", ""]
    at = add_item(lines, heading, "-", text)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return at


def add_journal(notebook: Path, text: str, today: dt.date) -> int:
    """Put text, or a line to write on, at the end of today, dated if it is new; its line."""
    target = journal_file(notebook)
    lines = target.read_text(encoding="utf-8").rstrip("\n").split("\n")
    heading = find_heading(lines, f"## {today}")
    if heading is None:
        heading = append(lines, f"## {today}")
    # a day ends at the next one, not at the headings written in it
    days = [at for at in headings(lines) if at > heading and DAY.match(lines[at])]
    later = lines[days[0] :] if days else []
    del lines[days[0] if days else len(lines) :]
    at = append(lines, text)
    lines += ["", *later] if later else []
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return at + 1


def note_files(notebook: Path) -> list[Path]:
    """Every Markdown file in the notebook, sorted; nested notebooks' too."""
    return sorted(notebook.rglob("*.md"))

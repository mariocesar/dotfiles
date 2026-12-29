"""notes doctor: whether notes is installed correctly on this machine."""

import sys
from collections.abc import Iterator
from pathlib import Path
import shutil
import subprocess

from . import config


def checks() -> Iterator[tuple[str, str]]:  # noqa: C901, PLR0912
    """Each check's result, ok, warn or FAIL, and what to say about it."""
    package = Path(__file__).parent
    if "site-packages" in package.parts:
        yield "FAIL", f"runs from a copy, {package}, where edits are not live: run install.py"
    else:
        yield "ok", f"editable, runs from {package}"

    found = shutil.which("notes")
    if found and Path(found).samefile(sys.argv[0]):
        yield "ok", f"on PATH: {found}"
    else:
        yield "FAIL", f"notes on PATH is {found or 'missing'}, want {sys.argv[0]}"

    try:
        editor = config.editor()
        if shutil.which(editor.split()[0]):
            yield "ok", f"editor: {editor}"
        else:
            yield "FAIL", f"editor not found: {editor}"

        viewer = config.viewer().open
        if shutil.which(viewer.split()[0]):
            yield "ok", f"viewer: {viewer}"
        else:
            yield "warn", f"viewer not found: {viewer}, used by nb"
    except Exception as error:  # not only NotesError: editor can be any TOML type
        yield "FAIL", f"config: {error}"

    # two digits: the n shortcut is defined, the completion is registered
    probe = "print ${+functions[n]}${+_comps[notes]}"
    zsh = shutil.which("zsh")
    loaded = ""
    if zsh:
        done = subprocess.run([zsh, "-ic", probe], capture_output=True, text=True, check=False)  # noqa: S603
        loaded = done.stdout.strip()[-2:]
    if loaded[:1] == "1":
        yield "ok", "zsh loads the shortcuts"
    else:
        yield "FAIL", 'zsh does not load the shortcuts: eval "$(notes zsh)" in ~/.zshrc'
    if loaded[1:] == "1":
        yield "ok", "zsh completes notes"
    else:
        yield "FAIL", 'zsh does not complete notes: eval "$(notes zsh)" after compinit in ~/.zshrc'

    for tool, use in (
        ("git", "notebooks, which follow the git root"),
        ("rg", "ns and nsa"),
        ("fd", "nb and ne"),
        ("fzf", "nb and ne"),
    ):
        if shutil.which(tool):
            yield "ok", tool
        else:
            yield "warn", f"{tool} not found, used by {use}"


def report() -> bool:
    """Print the checks; whether none is a FAIL."""
    colors = {"ok": 32, "warn": 33, "FAIL": 31}
    healthy = True
    for result, text in checks():
        label = f"{result:4}"
        if sys.stdout.isatty():
            label = f"\033[{colors[result]}m{label}\033[0m"
        print(f"{label}  {text}")
        healthy = healthy and result != "FAIL"
    return healthy

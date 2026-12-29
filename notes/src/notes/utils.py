"""Shared by the other modules: the error the command reports, the shell's cwd, and git."""

import os
from pathlib import Path
import shutil
import subprocess


class NotesError(Exception):
    """Reported by the command as `notes: <message>`, with exit status 1."""


def logical_cwd() -> Path:
    # Path.cwd() is physical; $PWD is the shell's view, trusted while it still points here
    pwd = os.environ.get("PWD", "")
    try:
        if pwd and Path(pwd).samefile("."):
            return Path(os.path.normpath(pwd))
    except OSError:
        pass
    return Path.cwd()


def git(*args: str) -> list[str] | None:
    """git's output lines; None without git or outside a repository."""
    exe = shutil.which("git")
    if not exe:
        return None
    proc = subprocess.run([exe, *args], capture_output=True, text=True, check=False)  # noqa: S603
    return proc.stdout.splitlines() if proc.returncode == 0 else None

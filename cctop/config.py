import os
from pathlib import Path


CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
STATE = Path.home() / ".local/state/cctop"


def recall(name: str) -> str:
    """A view setting kept from the last run, one small text file each, or ""."""
    path = STATE / name
    return path.read_text().strip() if path.exists() else ""


def remember(name: str, value: object) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    # written beside it and renamed: another cctop reading it never gets half a file
    fresh = STATE / f"{name}.{os.getpid()}"
    fresh.write_text(f"{value}\n")
    fresh.replace(STATE / name)

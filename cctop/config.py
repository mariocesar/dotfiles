import argparse
import os
from pathlib import Path


CONFIG_DIR = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
CONFIG_DIR.add_argument(
    "-C",
    "--config-dir",
    metavar="DIR",
    type=Path,
    help="Claude's config directory (default: $CLAUDE_CONFIG_DIR, else ~/.claude)",
)
# read ahead of the other options: every path below hangs from it
if GIVEN := CONFIG_DIR.parse_known_args()[0].config_dir:
    if not GIVEN.expanduser().is_dir():
        raise SystemExit(f"cctop: no directory {GIVEN}")
    # in the environment, so a claude started from here looks there too
    os.environ["CLAUDE_CONFIG_DIR"] = str(GIVEN.expanduser().absolute())
CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


STATE = Path.home() / ".local/state/cctop"


def recall(name: str) -> str:
    """A view setting kept from the last run, one small text file each, or ""."""
    path = STATE / name
    return path.read_text().strip() if path.exists() else ""


def remember(name: str, value: object) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / name).write_text(f"{value}\n")

"""The user's config, ${XDG_CONFIG_HOME:-~/.config}/notes/config.toml: `editor` and `viewer`."""

from functools import cache
import os
from pathlib import Path
import tomllib
from typing import Any, NamedTuple

from .utils import NotesError


class Viewer(NamedTuple):
    """How to open a note, and how to render it into fzf's preview pane."""

    open: str
    preview: str


VIEWERS = {
    "plain": Viewer("less", "fold -s -w $FZF_PREVIEW_COLUMNS"),
    "nvim": Viewer("nvim -R", "fold -s -w $FZF_PREVIEW_COLUMNS"),
    "glow": Viewer("glow -p", "glow -s dark -w $FZF_PREVIEW_COLUMNS"),
    "leaf": Viewer("leaf", "leaf --inline ansi:$FZF_PREVIEW_COLUMNS"),
}


def config_path() -> Path:
    """Where the config file lives, whether or not it exists."""
    return (
        Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "notes" / "config.toml"
    )


def config_file() -> Path:
    """The config file, created empty if missing; empty is valid TOML."""
    target = config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.touch()
    return target


@cache
def read() -> dict[str, Any]:
    """The config file as a dict, empty when there is no file."""
    target = config_path()
    try:
        return tomllib.loads(target.read_text())
    except FileNotFoundError:
        return {}
    except tomllib.TOMLDecodeError as error:
        raise NotesError(f"{target}: {error}") from error


def editor() -> str:
    """The command to edit notes with: the config's editor, else $EDITOR, else vi."""
    return read().get("editor") or os.environ.get("EDITOR") or "vi"


def viewer() -> Viewer:
    """The viewer the config names, else glow."""
    name = read().get("viewer") or "glow"

    if name not in VIEWERS:
        raise NotesError(f'{config_path()}: viewer = "{name}", want one of: {", ".join(VIEWERS)}')

    return VIEWERS[name]

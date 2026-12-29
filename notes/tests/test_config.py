import pytest

from notes import config
from notes.utils import NotesError


def write_config(directory, text):
    file = directory / "notes/config.toml"
    file.parent.mkdir(parents=True)
    file.write_text(text)
    return file


def test_file_is_created_empty(home):
    assert config.config_file() == home / ".config/notes/config.toml"
    assert config.config_file().read_text() == ""


def test_file_keeps_its_content(home):
    write_config(home / ".config", 'editor = "hx"\n')
    assert config.config_file().read_text() == 'editor = "hx"\n'


def test_file_reads_xdg_config_home(home, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "xdg"))
    assert config.config_file() == home / "xdg/notes/config.toml"


def test_editor_defaults_to_vi():
    assert config.editor() == "vi"


def test_editor_falls_back_to_the_environment(monkeypatch):
    monkeypatch.setenv("EDITOR", "nano")
    assert config.editor() == "nano"


def test_editor_from_the_config_wins(home, monkeypatch):
    monkeypatch.setenv("EDITOR", "nano")
    write_config(home / ".config", 'editor = "nvim -u NONE"\n')
    assert config.editor() == "nvim -u NONE"


def test_editor_reads_xdg_config_home(home, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "xdg"))
    write_config(home / "xdg", 'editor = "hx"\n')
    assert config.editor() == "hx"


def test_config_without_editor_falls_back(home, monkeypatch):
    monkeypatch.setenv("EDITOR", "nano")
    write_config(home / ".config", "")
    assert config.editor() == "nano"


def test_viewer_defaults_to_glow():
    assert config.viewer() == config.VIEWERS["glow"]


def test_viewer_from_the_config(home):
    write_config(home / ".config", 'viewer = "leaf"\n')
    assert config.viewer() == config.VIEWERS["leaf"]


def test_unknown_viewer_names_the_file_and_the_viewers(home):
    file = write_config(home / ".config", 'viewer = "bat"\n')
    with pytest.raises(NotesError) as error:
        config.viewer()
    assert str(error.value) == f'{file}: viewer = "bat", want one of: plain, nvim, glow, leaf'


def test_invalid_config_names_the_file(home):
    file = write_config(home / ".config", "editor = \n")
    with pytest.raises(NotesError, match=str(file)):
        config.editor()

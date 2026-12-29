import pytest

from notes import config, notebooks


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """A throwaway $HOME as cwd, so the real ~/.notes gets nothing."""
    config.read.cache_clear()  # cached per process, each test has its own config
    notebooks.library.cache_clear()  # and its own $HOME
    home = tmp_path.resolve() / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PWD", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("EDITOR", raising=False)
    monkeypatch.chdir(home)
    return home


@pytest.fixture
def cd(monkeypatch):
    """Change directory as a shell does: $PWD keeps the logical path."""

    def cd(path):
        path.mkdir(parents=True, exist_ok=True)
        monkeypatch.chdir(path)
        monkeypatch.setenv("PWD", str(path))

    return cd

from pathlib import Path
import subprocess

from notes.utils import git, logical_cwd


def test_git_returns_the_output_lines(home, cd):
    subprocess.run(["git", "init", "--quiet", home / "repo"], check=True)
    cd(home / "repo")
    assert git("rev-parse", "--show-toplevel") == [str(home / "repo")]


def test_git_outside_a_repository_is_none(home):
    assert git("rev-parse", "--show-toplevel") is None


def test_git_without_git_is_none(home, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert git("rev-parse", "--show-toplevel") is None


def test_logical_cwd_keeps_the_symlink(home, cd):
    (home / "real").mkdir()
    (home / "link").symlink_to("real")
    cd(home / "link")
    assert logical_cwd() == home / "link"
    assert Path.cwd() == home / "real"


def test_logical_cwd_ignores_a_stale_pwd(home, monkeypatch):
    monkeypatch.setenv("PWD", str(home.parent))
    assert logical_cwd() == home


def test_logical_cwd_ignores_a_missing_pwd(home, monkeypatch):
    monkeypatch.setenv("PWD", str(home / "gone"))
    assert logical_cwd() == home


def test_logical_cwd_without_pwd(home, monkeypatch):
    monkeypatch.delenv("PWD")
    assert logical_cwd() == home

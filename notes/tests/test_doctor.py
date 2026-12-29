import pytest
from typer.testing import CliRunner

from notes import cli, doctor


def stub(path, script=""):
    path.write_text(f"#!/bin/sh\n{script}\n")
    path.chmod(0o755)


@pytest.fixture(autouse=True)
def tools(home, monkeypatch):
    """The only directory on PATH, with a stub for each tool: a machine where all is well."""
    tools = home.parent / "bin"
    tools.mkdir()
    for name in ["notes", "nvim", "glow", "git", "rg", "fd", "fzf"]:
        stub(tools / name)
    stub(tools / "zsh", "echo 11")
    monkeypatch.setenv("PATH", str(tools))
    monkeypatch.setenv("EDITOR", "nvim")
    monkeypatch.setattr("sys.argv", [str(tools / "notes")])
    return tools


def run_doctor():
    """The exit code, and the lines grouped by result."""
    done = CliRunner().invoke(cli.app, ["doctor"], catch_exceptions=False)
    lines = {"ok": [], "warn": [], "FAIL": []}
    for line in done.stdout.splitlines():
        result, text = line.split(maxsplit=1)
        lines[result].append(text)
    return done.exit_code, lines


def test_all_good():
    code, lines = run_doctor()
    assert code == 0
    assert lines["ok"][-1] == "fzf"
    assert lines["warn"] == lines["FAIL"] == []


def test_a_missing_tool_only_warns(tools):
    (tools / "fzf").unlink()
    code, lines = run_doctor()
    assert code == 0
    assert lines["warn"] == ["fzf not found, used by nb and ne"]


def test_a_missing_editor_fails(monkeypatch):
    monkeypatch.setenv("EDITOR", "nano -w")
    code, lines = run_doctor()
    assert code == 1
    assert lines["FAIL"] == ["editor not found: nano -w"]


@pytest.mark.parametrize("text", ["editor = \n", 'viewer = "bat"\n', 'editor = ["nvim"]\n'])
def test_a_broken_config_fails_and_the_other_checks_run(home, text):
    file = home / ".config/notes/config.toml"
    file.parent.mkdir(parents=True)
    file.write_text(text)
    code, lines = run_doctor()
    assert code == 1
    assert len(lines["FAIL"]) == 1
    assert lines["FAIL"][0].startswith("config: ")
    assert lines["ok"][-1] == "fzf"


def test_another_notes_earlier_on_path_fails(home, tools, monkeypatch):
    (home / "bin").mkdir()
    stub(home / "bin/notes")
    monkeypatch.setenv("PATH", f"{home}/bin:{tools}")
    code, lines = run_doctor()
    assert code == 1
    assert lines["FAIL"] == [f"notes on PATH is {home}/bin/notes, want {tools}/notes"]


def test_a_copy_in_site_packages_fails(monkeypatch):
    monkeypatch.setattr(doctor, "__file__", "/venv/site-packages/notes/doctor.py")
    code, lines = run_doctor()
    assert code == 1
    assert "/venv/site-packages/notes" in lines["FAIL"][0]


def test_zsh_without_the_completion_fails(tools):
    stub(tools / "zsh", "echo 10")
    code, lines = run_doctor()
    assert code == 1
    assert "zsh loads the shortcuts" in lines["ok"]
    assert len(lines["FAIL"]) == 1

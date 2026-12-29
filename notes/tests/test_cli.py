import re
import sys
import subprocess

import pytest
from typer.testing import CliRunner

from notes import cli, notebooks
from notes.utils import NotesError


def notes(*args):
    """The command's stdout; exceptions propagate instead of becoming exit codes."""
    return CliRunner().invoke(cli.app, args, catch_exceptions=False).stdout


def test_bare_notes_prints_help(home):
    assert "Usage:" in notes()
    assert not (home / ".notes").exists()


def test_path(home, cd):
    cd(home / "Projects/foo")
    assert notes("path") == f"{home}/.notes/home/Projects/foo\n"
    assert notes("-n", "scratch", "path") == f"{home}/.notes/named/scratch\n"
    assert (home / ".notes/named/scratch").is_dir()


def test_file(home):
    assert notes("-n", "scratch", "file") == f"{home}/.notes/named/scratch/notes.md\n"
    assert (home / ".notes/named/scratch/notes.md").is_file()


def test_todo(home, cd):
    cd(home / "Projects/foo")
    assert notes("todo") == f"{home}/.notes/home/Projects/foo/TODO.md\n"
    assert notes("-n", "scratch", "todo") == f"{home}/.notes/named/scratch/TODO.md\n"


def test_journal(home, cd):
    cd(home / "Projects/foo")
    assert notes("journal") == f"{home}/.notes/home/Projects/foo/JOURNAL.md\n"
    assert notes("-n", "journal", "journal") == f"{home}/.notes/named/journal/JOURNAL.md\n"


def test_add_prints_the_path_or_the_line(home):
    todo = home / ".notes/named/scratch/TODO.md"
    assert notes("-n", "scratch", "todo", "--add", "one") == f"{todo}\n"
    assert notes("-n", "scratch", "todo", "--add", "two", "--line") == "6\n"
    assert todo.read_text().endswith("\n- [ ] one\n- [ ] two\n")


def test_history(home):
    file = home / ".notes/named/scratch/HISTORY.md"
    assert notes("-n", "scratch", "history") == f"{file}\n"
    assert notes("-n", "scratch", "history", "--add", "one", "--line") == "5\n"
    assert re.fullmatch(r"# History: scratch\n\n## \d{4}-\d\d-\d\d\n\n- one\n", file.read_text())


@pytest.mark.parametrize("args", [["todo", "one"], ["journal", "--line"], ["history", "one"]])
def test_text_and_line_need_add(home, args):
    with pytest.raises(NotesError, match="--add"):
        notes("-n", "scratch", *args)
    assert not (home / ".notes").exists()


def test_an_add_waits_for_the_one_before():
    notebook = notebooks.resolve("scratch")
    run = "import sys; from notes.cli import main; main(sys.argv[1:])"
    command = [sys.executable, "-c", run, "-n", "scratch", "todo", "--add", "theirs"]
    with notebooks.alone(notebook):
        theirs = subprocess.Popen(command, stdout=subprocess.DEVNULL)
        with pytest.raises(subprocess.TimeoutExpired):
            theirs.wait(timeout=1)
        notebooks.add_todo(notebook, "ours")
    assert theirs.wait(timeout=10) == 0
    assert (notebook / "TODO.md").read_text().endswith("\n- [ ] ours\n- [ ] theirs\n")


def test_list(home):
    notes("-n", "scratch", "file")
    assert notes("-n", "scratch", "list") == f"{home}/.notes/named/scratch/notes.md\n"


def test_link(home, cd):
    cd(home / "Projects/foo")
    assert notes("link") == f"{home}/Projects/foo/.notes\n"
    assert (home / "Projects/foo/.notes").readlink() == home / ".notes/home/Projects/foo"


def test_config(home):
    assert notes("config") == f"{home}/.config/notes/config.toml\n"
    assert (home / ".config/notes/config.toml").is_file()


def test_config_prints_a_broken_config_to_fix_it(home):
    file = home / ".config/notes/config.toml"
    file.parent.mkdir(parents=True)
    file.write_text("editor = \n")
    assert notes("config") == f"{file}\n"


def test_editor(monkeypatch):
    monkeypatch.setenv("EDITOR", "nano")
    assert notes("editor") == "nano\n"


def test_viewer():
    assert notes("viewer") == "glow -p\n"


def test_preview():
    assert notes("preview") == "glow -s dark -w $FZF_PREVIEW_COLUMNS\n"


def test_zsh_prints_the_shell_code():
    out = notes("zsh")
    assert "function n {" in out
    assert "compdef _notes_completion notes" in out


def test_zsh_completes_notes_as_typer_does():
    # the script --show-completion prints, without guessing the shell from the parent process
    env = {"_NOTES_COMPLETE": "source_zsh"}
    script = CliRunner().invoke(cli.app, env=env, prog_name="notes").stdout
    call = next(line.strip() for line in script.splitlines() if "_NOTES_COMPLETE" in line)
    assert call in notes("zsh")


def test_name_completes_named_notebooks(home):
    for name in ["journal", "jobs", "global"]:
        (home / ".notes/named" / name).mkdir(parents=True)
    env = {"_NOTES_COMPLETE": "complete_zsh", "_TYPER_COMPLETE_ARGS": "notes -n j"}
    out = CliRunner().invoke(cli.app, env=env, prog_name="notes").stdout
    assert '"jobs"\n"journal"' in out
    assert "global" not in out


def test_errors_go_to_stderr_with_status_1(capsys):
    with pytest.raises(SystemExit) as exit:
        cli.main(["-n", "bad name", "path"])
    assert exit.value.code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "notes: invalid notebook name 'bad name'\n"

import datetime as dt
import subprocess

import pytest

from notes import notebooks
from notes.utils import NotesError


TODAY = dt.date(2026, 10, 3)


def git_init(path):
    subprocess.run(["git", "init", "--quiet", path], check=True)


def git_worktree(repo, path):
    git_init(repo)
    subprocess.run(["git", "worktree", "add", "--quiet", "--orphan", path], cwd=repo, check=True)


def test_home_notebook_mirrors_cwd(home, cd):
    cd(home / "Projects/foo")
    assert notebooks.home_notebook() == home / ".notes/home/Projects/foo"


def test_home_notebook_is_the_git_root(home, cd):
    git_init(home / "Projects/foo")
    cd(home / "Projects/foo/src/deep")
    assert notebooks.home_notebook() == home / ".notes/home/Projects/foo"


def test_home_notebook_keeps_the_logical_path_of_a_symlinked_repo(home, cd):
    git_init(home.parent / "elsewhere/repo")
    (home / "work").symlink_to(home.parent / "elsewhere/repo")
    cd(home / "work/sub")
    assert notebooks.home_notebook() == home / ".notes/home/work"


def test_home_notebook_through_a_symlink_inside_the_repo(home, cd):
    git_init(home / "repo")
    (home / "repo/real/deep").mkdir(parents=True)
    (home / "repo/link").symlink_to("real/deep")
    cd(home / "repo/link")
    assert notebooks.home_notebook() == home / ".notes/home/repo"


@pytest.mark.parametrize("place", ["Projects/foo-fix", "Projects/foo/.trees/fix", ".codex/a/foo"])
def test_home_notebook_from_a_worktree_is_the_main_ones(home, cd, place):
    git_worktree(home / "Projects/foo", home / place)
    cd(home / place / "src")
    assert notebooks.home_notebook() == home / ".notes/home/Projects/foo"


def test_home_notebook_from_a_worktree_keeps_the_logical_path(home, cd):
    git_worktree(home.parent / "elsewhere/foo", home.parent / "elsewhere/foo-fix")
    (home / "work").symlink_to(home.parent / "elsewhere")
    cd(home / "work/foo-fix")
    assert notebooks.home_notebook() == home / ".notes/home/work/foo"


def test_home_notebook_from_a_worktree_whose_main_one_is_out_of_sight(home, cd):
    git_worktree(home.parent / "elsewhere/foo", home / "foo-fix")
    cd(home / "foo-fix")
    assert notebooks.home_notebook() == home / ".notes/home/foo-fix"


def test_home_notebook_without_git_is_cwd(home, cd, monkeypatch):
    git_init(home / "repo")
    cd(home / "repo/sub")
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert notebooks.home_notebook() == home / ".notes/home/repo/sub"


def test_home_notebook_inside_the_library_is_itself(home, cd):
    cd(home / ".notes/named/journal/2026")
    assert notebooks.home_notebook() == home / ".notes/named/journal/2026"


def test_home_notebook_through_the_project_link_is_the_notebook(home, cd):
    git_init(home / "Projects/foo")
    cd(home / "Projects/foo")
    cd(notebooks.link(notebooks.resolve()))
    assert notebooks.home_notebook() == home / ".notes/home/Projects/foo"
    assert not (home / ".notes/home/Projects/foo/.notes").exists()


def test_home_notebook_outside_home_fails(home, cd):
    cd(home.parent / "outside")
    with pytest.raises(NotesError, match=r"outside is outside \$HOME"):
        notebooks.home_notebook()


def test_named_notebook(home):
    assert notebooks.named_notebook("prod-api.v2") == home / ".notes/named/prod-api.v2"


@pytest.mark.parametrize("name", ["", "bad name", "../escape", ".hidden", "a/b"])
def test_named_notebook_rejects_invalid_names(name):
    with pytest.raises(NotesError, match="invalid notebook name"):
        notebooks.named_notebook(name)


def test_resolve_creates_the_notebook(home, cd):
    assert notebooks.resolve("scratch") == home / ".notes/named/scratch"
    assert (home / ".notes/named/scratch").is_dir()
    cd(home / "Projects/foo")
    assert notebooks.resolve() == home / ".notes/home/Projects/foo"
    assert (home / ".notes/home/Projects/foo").is_dir()


def test_link_is_at_the_git_root_and_excluded(home, cd):
    git_init(home / "Projects/foo")
    cd(home / "Projects/foo/src")
    notebook = notebooks.resolve()
    assert notebooks.link(notebook) == home / "Projects/foo/.notes"
    assert (home / "Projects/foo/.notes").readlink() == notebook
    assert "/.notes" in (home / "Projects/foo/.git/info/exclude").read_text().splitlines()


def test_link_from_a_worktree_is_in_the_worktree(home, cd):
    git_worktree(home / "Projects/foo", home / "Projects/foo-fix")
    cd(home / "Projects/foo-fix/src")
    assert notebooks.link(notebooks.resolve()) == home / "Projects/foo-fix/.notes"
    assert (home / "Projects/foo-fix/.notes").readlink() == home / ".notes/home/Projects/foo"
    assert "/.notes" in (home / "Projects/foo/.git/info/exclude").read_text().splitlines()


def test_link_twice_changes_nothing(home, cd):
    git_init(home / "Projects/foo")
    cd(home / "Projects/foo")
    notebook = notebooks.resolve()
    assert notebooks.link(notebook) == notebooks.link(notebook)
    assert (home / "Projects/foo/.git/info/exclude").read_text().splitlines().count("/.notes") == 1
    assert list(notebook.iterdir()) == []


def test_link_without_git_is_in_cwd(home, cd):
    cd(home / "Projects/foo")
    assert notebooks.link(notebooks.resolve()) == home / "Projects/foo/.notes"


def test_link_never_replaces_a_directory(home, cd):
    cd(home / "Projects/foo/.notes")
    cd(home / "Projects/foo")
    with pytest.raises(NotesError, match=r"foo/\.notes exists and is not a link to"):
        notebooks.link(notebooks.resolve())
    assert not (home / "Projects/foo/.notes").is_symlink()


def test_link_never_replaces_a_link_to_another_notebook(home, cd):
    cd(home / "Projects/foo")
    notebooks.link(notebooks.resolve("global"))
    with pytest.raises(NotesError, match=r"foo/\.notes exists and is not a link to"):
        notebooks.link(notebooks.resolve())
    assert (home / "Projects/foo/.notes").readlink() == home / ".notes/named/global"


def test_link_inside_the_library_fails(home, cd):
    cd(home / ".notes/named/journal")
    with pytest.raises(NotesError, match="inside the library"):
        notebooks.link(notebooks.resolve())


def test_notes_file_keeps_existing_text():
    notebook = notebooks.resolve("scratch")
    file = notebooks.notes_file(notebook)
    assert file == notebook / "notes.md"
    file.write_text("kept\n")
    assert notebooks.notes_file(notebook).read_text() == "kept\n"


def test_todo_file_starts_with_a_place_for_entries():
    file = notebooks.todo_file(notebooks.resolve("scratch"))
    assert file.read_text() == "# TODO: scratch\n\n## Quick entries\n"


def test_todo_file_keeps_existing_text():
    notebook = notebooks.resolve("scratch")
    (notebook / "TODO.md").write_text("- mine\n")
    assert notebooks.todo_file(notebook).read_text() == "- mine\n"


def test_note_files_are_the_markdown_files_sorted():
    notebook = notebooks.resolve("scratch")
    notes = notebooks.notes_file(notebook)
    todo = notebooks.todo_file(notebook)
    (notebook / "plans").mkdir()
    (notebook / "plans/one.md").touch()
    (notebook / "todo.txt").touch()
    assert notebooks.note_files(notebook) == [todo, notes, notebook / "plans/one.md"]


def add_todos(before, *texts):
    """TODO.md after adding each text to it, and the lines they went to."""
    notebook = notebooks.resolve("scratch")
    file = notebooks.todo_file(notebook)
    if before is not None:
        file.write_text(before)
    lines = [notebooks.add_todo(notebook, text) for text in texts]
    return file.read_text(), lines


def test_add_todo_to_a_new_file():
    text, lines = add_todos(None, "one", "two")
    assert text == "# TODO: scratch\n\n## Quick entries\n\n- [ ] one\n- [ ] two\n"
    assert lines == [5, 6]


def test_add_todo_goes_after_the_last_quick_entry():
    before = "# T\n\n## Quick entries\n\n- [ ] one\n  more\n\n## Later\n\n- [ ] far\n"
    after = "# T\n\n## Quick entries\n\n- [ ] one\n  more\n- [ ] two\n\n## Later\n\n- [ ] far\n"
    assert add_todos(before, "two") == (after, [7])


def test_add_todo_without_quick_entries_adds_them_at_the_end():
    assert add_todos("# Ideas\n- loose", "one") == (
        "# Ideas\n- loose\n\n## Quick entries\n\n- [ ] one\n",
        [6],
    )


def test_add_todo_without_text_leaves_one_empty_entry_that_text_does_not_take():
    text, lines = add_todos(None, "", "")
    assert text == "# TODO: scratch\n\n## Quick entries\n\n- [ ] \n"
    assert lines == [5, 5]
    assert add_todos(None, "one") == (f"{text}- [ ] one\n", [6])


def test_add_todo_is_one_line():
    assert add_todos(None, "one\n## two")[0].endswith("\n- [ ] one ## two\n")


def test_journal_file_is_one_per_notebook():
    notebook = notebooks.resolve("scratch")
    file = notebooks.journal_file(notebook)
    assert file == notebook / "JOURNAL.md"
    assert file.read_text() == "# Journal: scratch\n"
    file.write_text("kept\n")
    assert notebooks.journal_file(notebook).read_text() == "kept\n"


def add_journal(before, *texts):
    """JOURNAL.md after adding each text to it on TODAY, and the lines they went to."""
    notebook = notebooks.resolve("scratch")
    file = notebooks.journal_file(notebook)
    if before is not None:
        file.write_text(before)
    lines = [notebooks.add_journal(notebook, text, TODAY) for text in texts]
    return file.read_text(), lines


def test_add_journal_adds_the_date_once_a_day():
    text, lines = add_journal(None, "one", "two")
    assert text == "# Journal: scratch\n\n## 2026-10-03\n\none\n\ntwo\n"
    assert lines == [5, 7]


@pytest.mark.parametrize("before", ["## 2026-10-02\n\nold", "## 2026-10-02\n\nold\n\n\n"])
def test_add_journal_goes_after_other_days(before):
    assert add_journal(before, "new") == ("## 2026-10-02\n\nold\n\n## 2026-10-03\n\nnew\n", [7])


def test_add_journal_without_text_leaves_one_line_to_write_on():
    text, lines = add_journal(None, "", "")
    assert text == "# Journal: scratch\n\n## 2026-10-03\n\n\n"
    assert lines == [5, 5]
    assert text.split("\n")[lines[0] - 1] == ""
    assert add_journal(None, "one")[0] == "# Journal: scratch\n\n## 2026-10-03\n\none\n"


def add_history(before, *texts):
    """HISTORY.md after adding each text to it on TODAY, and the lines they went to."""
    notebook = notebooks.resolve("scratch")
    file = notebooks.history_file(notebook)
    if before is not None:
        file.write_text(before)
    lines = [notebooks.add_history(notebook, text, TODAY) for text in texts]
    return file.read_text(), lines


def test_add_history_puts_the_newest_day_first():
    before = "# H\n\nIntro.\n\n## 2026-10-02\n\n- old\n"
    after = "# H\n\nIntro.\n\n## 2026-10-03\n\n- one\n- two\n\n## 2026-10-02\n\n- old\n"
    assert add_history(before, "one", "two") == (after, [7, 8])


def test_add_history_without_text_leaves_one_empty_entry_that_text_does_not_take():
    text, lines = add_history(None, "", "")
    assert text == "# History: scratch\n\n## 2026-10-03\n\n- \n"
    assert lines == [5, 5]
    assert add_history(None, "one") == (f"{text}- one\n", [6])


def test_add_todo_keeps_an_indented_empty_item():
    before = "## Quick entries\n\n- [ ] a\n  - [ ]\n- [ ] b\n"
    assert add_todos(before, "") == (f"{before}- [ ] \n", [6])


@pytest.mark.parametrize("fence", ["```", "~~~", "````"])
def test_add_goes_after_a_code_block_with_comments(fence):
    block = f"{fence}sh\nls\n# comment\n## 2026-10-03\n{fence}\n"
    before = f"## Quick entries\n\n- [ ] a\n{block}\n## Later\n"
    assert add_todos(before, "b")[0] == before.replace("\n\n## Later", "\n- [ ] b\n\n## Later")
    text, _ = add_journal(f"## 2026-10-02\n\n{block}", "new")
    assert text == f"## 2026-10-02\n\n{block}\n## 2026-10-03\n\nnew\n"


def test_add_journal_goes_under_today_when_a_later_day_is_there():
    before = "## 2026-10-03\n\none\n\n## A topic\n\nmore\n\n## 2026-10-04\n\nplan\n"
    after = before.replace("more\n", "more\n\nnew\n")
    assert add_journal(before, "new") == (after, [9])


def test_add_journal_keeps_blank_lines_at_the_start():
    assert add_journal("\n\nold\n", "new")[0] == "\n\nold\n\n## 2026-10-03\n\nnew\n"


def test_a_special_note_never_takes_an_ordinary_one():
    notebook = notebooks.resolve("scratch")
    (notebook / "history.md").write_text("mine\n")
    with pytest.raises(NotesError, match=r"history\.md is in the way of HISTORY\.md"):
        notebooks.add_history(notebook, "new", TODAY)
    assert (notebook / "history.md").read_text() == "mine\n"

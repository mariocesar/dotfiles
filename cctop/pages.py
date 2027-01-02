import re
import io
import json
import mmap
import os
from pathlib import Path
import shlex
import subprocess

from rich.cells import cell_len
from rich.console import Console, RenderableType
from rich.segment import Segment
from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual import work
from textual.app import ComposeResult, SuspendNotSupported
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.message import Message
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from .context import page
from .records import ODD, age, clip, mtime, read_text, tilde
from .render import safe
from .sessions import Item


# the record of a session being given its memory index: the path's key, and what follows the path
AUTOMEM = (b'"path":"', b'","type":"AutoMem"')
# an index line: its title, the file it links, and the hook a session reads
INDEX_LINE = re.compile(r"\s*(?:[-*+] )?\[(.+?)\]\(([^)]+)\)(.*)")
MEMORY_TYPE = re.compile(r"^\s*type:\s*(\S+)", re.MULTILINE)


class Rows(OptionList):
    BINDINGS = [
        Binding("j", "cursor_down", "Down", show=False),
        Binding("k", "cursor_up", "Up", show=False),
        Binding("g", "first", "Top", show=False),
        Binding("G", "last", "Bottom", show=False),
    ]

    def render_line(self, y: int) -> Strip:
        """The cursor row with none of its cells dim: they would fade into its fill."""
        strip = super().render_line(y)
        first = next((s.style for s in strip if s.style), Style())
        if self.highlighted is None or first.meta.get("option") != self.highlighted:
            return strip
        lit = [Segment(text, style and style + Style(dim=False)) for text, style, _ in strip]
        return Strip(lit, strip.cell_length)


class SearchAsked(Message):
    """A page wants a text to look for."""


class Body(Static):
    """A page's text, with what / found marked in it."""

    def __init__(self) -> None:
        super().__init__()
        # each match's line and cells, in two parts or more when a wrap splits it
        self.found: list[list[tuple[int, int, int]]] = []
        self.at = 0

    def render_line(self, y: int) -> Strip:
        strip = super().render_line(y)
        for n, parts in enumerate(self.found):
            style = Style.parse("black on yellow" if n == self.at else "underline yellow")
            for start, end in [(a, b) for line, a, b in parts if line == y]:
                hit = [Segment(t, (st or Style()) + style) for t, st, _ in strip.crop(start, end)]
                strip = Strip.join([strip.crop(0, start), Strip(hit), strip.crop(end)])
        return strip

    def on_resize(self) -> None:
        self.parent.look()  # another width wraps it at other places


class Page(VerticalScroll):
    """A text to read whole: / finds in it as in nvim, y copies it."""

    BINDINGS = [
        Binding("j", "scroll_down", "Down", show=False),
        Binding("k", "scroll_up", "Up", show=False),
        Binding("g", "scroll_home", "Top", show=False),
        Binding("G", "scroll_end", "Bottom", show=False),
        Binding("slash", "search", "Search", tooltip="find in this text; a capital matches case"),
        Binding("n", "next(1)", "Next", tooltip="the next match"),
        Binding("N", "next(-1)", "Previous", tooltip="the match before"),
        Binding(
            "y",
            "copy(0)",
            "Copy",
            tooltip="copy the command, the message, the memory or the context",
        ),
        Binding("Y", "copy(1)", "Copy output", tooltip="copy what the command printed"),
    ]

    def __init__(self, frame: Widget | None = None, **options: str) -> None:
        super().__init__(**options)
        # whose border says what was found
        self.frame = frame or self
        self.term = ""
        # the scroll a search started from
        self.origin = 0
        # what y copies and what Y does: its name and its text
        self.copies: list[tuple[str, str]] = []

    def compose(self) -> ComposeResult:
        yield Body()

    def show(self, content: RenderableType, copies: list[tuple[str, str]]) -> None:
        self.copies = copies
        self.query_one(Body).update(content)
        self.call_after_refresh(self.look)

    def look(self) -> None:
        """Finds the term in the lines as they are drawn, also where a wrap splits it."""
        body = self.query_one(Body)
        text, where, lines = "", [], []
        for y in range(body.size.height if self.term else 0):
            line = Static.render_line(body, y).text
            lines.append(line)
            words = line.strip()
            lead = len(line) - len(line.lstrip())
            # a line that fills the width may go on in the next one, in the middle of a word
            text += words + ("\n" if cell_len(line.rstrip()) >= body.size.width else " ")
            where += [(y, lead + n) for n in range(len(words) + 1)]
        pattern = r"\n?".join(r"[ \n]" if c == " " else re.escape(c) for c in self.term)
        case = 0 if self.term != self.term.lower() else re.IGNORECASE
        body.found = []
        for m in re.finditer(pattern, text, case) if self.term else ():
            spans = {}
            for y, x in where[m.start() : m.end()]:
                spans[y] = (spans.get(y, (x, x))[0], x + 1)
            body.found.append(
                [(y, cell_len(lines[y][:a]), cell_len(lines[y][:b])) for y, (a, b) in spans.items()]
            )
        body.at = min(body.at, max(len(body.found) - 1, 0))
        self.tell()

    def tell(self) -> None:
        body = self.query_one(Body)
        count = f"{body.at + 1} of {len(body.found)}" if body.found else "not found"
        self.frame.border_subtitle = safe(f"/{self.term}  {count}") if self.term else ""
        body.refresh()
        self.screen.refresh_bindings()

    def find(self, term: str) -> None:
        """The first match from where the search started, as it is typed; none goes back there."""
        self.term = term
        self.look()
        body = self.query_one(Body)
        ahead = (n for n, parts in enumerate(body.found) if parts[0][0] >= self.origin)
        body.at = next(ahead, 0)
        self.scroll_to(y=self.origin, animate=False, immediate=True)
        self.action_next(0)

    def action_next(self, step: int) -> None:
        body = self.query_one(Body)
        if body.found:
            body.at = (body.at + step) % len(body.found)
            line, height = body.found[body.at][0][0], self.scrollable_content_region.height
            if not 0 <= line - round(self.scroll_y) < height:
                self.scroll_to(y=line - height // 2, animate=False, immediate=True)
        self.tell()

    def action_search(self) -> None:
        self.origin = round(self.scroll_y)
        self.post_message(SearchAsked())

    def action_copy(self, which: int) -> None:
        if which >= len(self.copies):
            self.notify("no output to copy", severity="warning")
            return
        name, text = self.copies[which]
        # as it is shown, and with no last newline, which a shell would run
        text = safe(text).plain.strip("\n")
        self.app.copy_to_clipboard(text)
        lines = text.count("\n") + 1
        self.notify(f"copied the {name}, {lines} line{'s' if lines > 1 else ''}")


class Context(Page):
    """What fills the context of a session or a subagent, read again as it grows."""

    def __init__(self) -> None:
        super().__init__(id="context")
        self.border_title = "context"
        self.item: Item | None = None
        self.read_at: float | None = None

    def on_mount(self) -> None:
        self.set_interval(2, self.poll)

    def open(self, item: Item | None) -> None:
        if not (item and self.item and item.key == self.item.key):
            self.term, self.read_at = "", None
            self.show("", [])
            self.scroll_home(animate=False)
        self.item = item
        self.poll()

    def poll(self) -> None:
        if not self.display:
            return
        host = self.item.info.get("host") if self.item else ""
        if host or not self.item:
            why = f"its context is on {host}: cctop reads only this machine's"
            self.show(safe(why if host else "no session selected", "dim"), [])
        elif (at := mtime(self.item.path)) != self.read_at or at is None:
            self.read_at = at
            self.load(self.item)

    @work(thread=True, exclusive=True)
    def load(self, item: Item) -> None:
        """Apart from the keys, which would wait for a long session."""
        try:
            shown = page(item.path, squares=True)
        except OSError:
            shown = None
        except ODD:
            shown = Text("(a record of a shape cctop does not know)", "dim")
        self.app.call_from_thread(self.fill, item, shown)

    def fill(self, item: Item, shown: RenderableType | None) -> None:
        if self.item is None or item.key != self.item.key:
            return  # another one was selected meanwhile
        console = Console(width=100, file=io.StringIO())
        console.print(shown or "")
        text = re.sub(r" +$", "", console.file.getvalue(), flags=re.MULTILINE)
        none = Text("no request is recorded in its transcript yet", "dim")
        self.show(shown or none, [("context", text)] if shown else [])


class Memory(Vertical):
    """The memory a session was given: its index line by line, one file on Enter. Never written."""

    BINDINGS = [
        Binding("e", "edit", "Edit", tooltip="open the index at this memory's line in $EDITOR"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.session: Item | None = None
        self.dir: Path | None = None
        # the directory's files and their mtimes when it was last listed
        self.seen: dict[str, float] = {}
        # each row's line in the index, 0 without one, and the file it names
        self.entries: list[tuple[int, str]] = []
        self.reading = ""

    def compose(self) -> ComposeResult:
        yield Rows()
        yield Page(frame=self)

    def on_mount(self) -> None:
        # the session list's own pace
        self.set_interval(2, self.poll)

    @property
    def pane(self) -> Widget:
        """The list, or the page while one memory is read: what takes the keys."""
        return self.query_one(Page if self.reading else Rows)

    def open(self, session: Item | None) -> None:
        if session and self.session and session.key == self.session.key and self.dir:
            return
        self.session = session
        # after this frame: without a record to find, the whole transcript is searched
        self.call_after_refresh(self.locate)

    def locate(self) -> None:
        """The directory of the last index the session was given, never guessed from its cwd."""
        s, self.dir = self.session, None
        if s and not s.info.get("host"):
            try:
                with s.path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
                    key, after = AUTOMEM
                    end = m.rfind(after)
                    start = m.rfind(key, 0, max(end, 0))
                    if start >= 0:
                        path = json.loads(b'"' + m[start + len(key) : end] + b'"')
                        self.dir = Path(path).parent
            except (OSError, ValueError):
                pass  # no transcript, an empty one, which cannot be mapped, or another record shape
        self.read("")

    def files(self) -> dict[str, float]:
        try:
            found = os.scandir(self.dir or "")
        except OSError:
            return {}
        # a file a session is replacing can be gone before its mtime is read
        stamps = ((e.name, mtime(Path(e.path))) for e in found if e.is_file())
        return {name: at for name, at in stamps if at is not None}

    def poll(self) -> None:
        if self.display and self.dir and self.files() != self.seen:
            self.fill()

    def read(self, name: str) -> None:
        """That file whole, from its top, or the list again for no name."""
        page = self.query_one(Page)
        page.term = ""
        self.reading = name
        self.fill()
        page.scroll_home(animate=False)

    def fill(self) -> None:
        """Lists the directory as it is now; the cursor stays on its file."""
        rows, page = self.query_one(Rows), self.query_one(Page)
        at = rows.highlighted
        cursor = self.entries[at][1] if at is not None and at < len(self.entries) else ""
        self.seen = files = self.files()
        index = read_text(self.dir / "MEMORY.md") if "MEMORY.md" in files else ""
        found = [(n, INDEX_LINE.match(line)) for n, line in enumerate(index.splitlines(), 1)]
        listed = [(n, m[1], m[2], m[3]) for n, m in found if m]
        named = {"MEMORY.md", *(name for _, _, name, _ in listed)}
        # a file the index does not name is one whose line was deleted: removed, to be swept
        loose = [(0, "", name, "not in the index") for name in sorted(files) if name not in named]
        self.entries, options = [], []
        for n, title, name, rest in [*listed, *loose]:
            head = read_text(self.dir / name, 2000) if name in files else ""
            kind = MEMORY_TYPE.search(head.partition("\n---")[0] if head.startswith("---") else "")
            grid = Table.grid(padding=(0, 2), expand=True)
            grid.add_column(ratio=1)
            grid.add_column(width=9, no_wrap=True)
            grid.add_column(width=5, no_wrap=True)
            grid.add_row(
                Text.assemble(safe(title or f"{name}  ", "bold" if n else "dim"), safe(rest)),
                safe(clip(kind[1], 9) if kind else "" if name in files else "missing", "dim"),
                Text(age(files[name]) if name in files else "-", "dim"),
            )
            self.entries.append((n, name))
            options.append(grid)
        if not options:
            s = self.session
            if s is None:
                why = "no session selected"
            elif host := s.info.get("host"):
                why = f"its memory is on {host}: cctop reads only this machine's"
            elif self.dir is None:
                why = "its transcript does not record which memory it was given"
            else:
                why = "no memory in it" if self.dir.is_dir() else "that directory is gone"
            options = [Option(Text(why, "dim"), disabled=True)]
        rows.set_options(options)
        names = [name for _, name in self.entries]
        rows.highlighted = names.index(cursor) if cursor in names else 0 if names else None
        if self.reading not in files:
            self.reading = ""
        if self.reading:
            # plain text and never Markdown: a memory can carry a link, and nothing in it acts
            text = read_text(self.dir / self.reading)
            page.show(safe(text), [("memory", text)])
        where = self.reading or tilde(str(self.dir or ""))
        self.border_title = safe(f"memory  {where}".strip())
        if not self.reading:
            self.border_subtitle = ""
        within = self.has_focus_within
        rows.display, page.display = not self.reading, bool(self.reading)
        if within:
            self.pane.focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.read(self.entries[event.option_index][1])

    def action_edit(self) -> None:
        at = self.query_one(Rows).highlighted
        if at is None or not self.entries:
            return
        n, name = self.entries[at]
        # the index first and at the memory's line: the line is what a session reads
        files = [*([f"+{n}"] if n else []), "MEMORY.md", *([name] if name in self.seen else [])]
        failed = ""
        try:
            with self.app.suspend():
                try:
                    editor = shlex.split(os.environ.get("EDITOR") or "vi")
                    subprocess.run([*editor, *files], cwd=self.dir, check=False)  # noqa: S603
                except (OSError, ValueError) as e:
                    # raised through the block it would leave the terminal with the editor
                    failed = str(e)
        except SuspendNotSupported:
            failed = "this terminal cannot be handed to an editor"
        if failed:
            self.notify(failed, severity="error")
        self.fill()

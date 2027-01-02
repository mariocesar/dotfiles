from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from datetime import datetime
import json
import time

from rich.console import Group, RenderableType
from rich.segment import Segment
from rich.style import Style
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.content import Content
from textual.events import Click, Resize
from textual.message import Message
from textual.reactive import reactive
from textual.strip import Strip
from textual.timer import Timer
from textual.widget import Widget
from textual.widgets import Input, RichLog, Static

from .config import recall
from .pages import (
    FIND_KEYS,
    Context,
    FrameChanged,
    Memory,
    Page,
    SearchAsked,
    marked,
    matches,
)
from .records import (
    Transcript,
    age,
    blocks,
    clip,
    entry_key,
    kilo,
    mtime,
    read_jsonl,
    result_text,
    script_meta,
    tilde,
)
from .render import (
    DETAILS,
    STATE_STYLE,
    hms,
    output_tail,
    record_lines,
    render_block,
    render_value,
    safe,
)
from .sessions import Item


# records the viewer writes per step; a step stays under ~40 ms, so keys don't queue behind it
DRAW_SLICE = 10


TABS = ("transcript", "memory", "context")
# the shortest name of what is read in a tab that is worth showing in it
CRUMB_MIN = 6


def button(label: str, action: str, style: str) -> Content:
    """A word of the border, and what a click on it runs."""
    return Content.from_markup(f"[{style} @click={action}]$label[/]", label=label)


# the cells before an entry's glyph in line(): the time and a space
GUTTER = 9


class EntryOpened(Message):
    """The feed's cursor entry was asked for whole."""


def entry_of(strip: Strip) -> str | None:
    return next((s.style.meta.get("entry") for s in strip if s.style and s.style.meta), None)


class Feed(RichLog):
    """Scrolling back pauses following; reaching the bottom resumes it, and drops the cursor.

    What / looks for is found in each entry shown, also in what is cut from it: Enter shows that.
    """

    BINDINGS = [
        Binding("j,down", "move(1)", "Next entry", show=False),
        Binding("k,up", "move(-1)", "Previous entry", show=False),
        Binding("enter", "entry", "Open", tooltip="show this entry whole: a command, its output"),
        Binding("g", "scroll_home", "Top", show=False),
        Binding("G", "scroll_end", "Bottom", show=False),
        *FIND_KEYS,
    ]

    follow: reactive[bool] = reactive(True)  # noqa: FBT003
    # the key of the entry under the cursor
    cursor: reactive[str] = reactive("")

    def __init__(self, **options: object) -> None:
        super().__init__(**options)
        self.transcript: Transcript | None = None
        self.term = self.found = ""
        # the line of each match, or the last of an entry that has it in what is cut
        self.stops: list[int] = []
        self.at = 0
        # by line, the cells to mark and the stop they are of
        self.marks: dict[int, list[tuple[int, int, int]]] = {}
        # where a search started, and where the last jump left the panel
        self.origin = (True, 0, "")
        self.landed: tuple[int, str] | None = None
        # each entry's whole text, as it is and in lower case, and the size it was read at
        self.whole: dict[str, tuple[str, str]] = {}
        self.whole_at = -1

    def render_line(self, y: int) -> Strip:
        """A bar beside each line of the cursor's entry, over the time when the line has one."""
        strip = super().render_line(y)
        for stop, start, end in self.marks.get(round(self.scroll_y) + y, ()):
            strip = marked(strip, start, end, now=stop == self.at)
        if not self.cursor or not self.has_focus or entry_of(strip) != self.cursor:
            return strip
        gutter, rest = strip.divide([GUTTER, strip.cell_length])
        text = gutter.text
        blank = "" if text.strip() else text[:-1]
        bar = Segment(text[len(blank) :], Style.parse("black on blue"))
        return Strip.join([Strip([Segment(blank), bar]), rest])

    def spans(self) -> dict[str, tuple[int, int]]:
        """Each entry's first and last line; an output away from its call is not counted."""
        found = {}
        for y, strip in enumerate(self.lines):
            if (key := entry_of(strip)) is None:
                continue
            first, last = found.get(key, (y, y))
            if last >= y - 1:
                found[key] = (first, y)
        return found

    def place(self) -> tuple[str, int]:
        """The cursor's entry, or the first on screen, and the row of the panel it starts on."""
        spans, top = self.spans(), round(self.scroll_y)
        on_screen = (k for k, (_, last) in spans.items() if last >= top)
        key = self.cursor if self.cursor in spans else next(on_screen, "")
        return key, spans[key][0] - top if key else 0

    def action_move(self, step: int) -> None:
        spans, height = self.spans(), self.scrollable_content_region.height
        if not spans:  # a command's output, a workflow
            return self.action_scroll_down() if step > 0 else self.action_scroll_up()
        if self.follow and step > 0:
            return None
        top = round(self.scroll_y)
        bottom = top + height - 1
        seen = [k for k, (first, last) in spans.items() if first <= bottom and last >= top]
        if self.cursor not in seen:
            # it starts from what is on screen, not from where a scroll left it
            if seen:
                self.point(seen[0 if step > 0 else -1])
            return None
        first, last = spans[self.cursor]
        # an entry taller than the panel is read through before the next
        if hidden := max(last - bottom, 0) if step > 0 else max(top - first, 0):
            y = top + step * min(hidden, height // 2)
            return self.scroll_to(y=y, animate=False, immediate=True)
        keys = list(spans)
        at = keys.index(self.cursor) + step
        if at == len(keys):
            self.follow = True
        elif at >= 0:
            self.point(keys[at])
        return None

    def read_whole(self) -> None:
        t, self.whole = self.transcript, {}
        for rec in t.records if t else ():
            for n, b in enumerate(blocks(rec)):
                match b.get("type"):
                    case "tool_use":
                        given = b.get("input")
                        text = [str(v) for v in given.values()] if isinstance(given, dict) else []
                    case "tool_result":
                        text = [result_text(b.get("content"))]
                    case "thinking":
                        text = [str(b.get("thinking"))]
                    case "text" if rec.get("type") == "user":
                        text = [str(b.get("text"))]
                    case _:  # a reply is never cut
                        continue
                key = entry_key(rec, n, b)
                text = " ".join([self.whole.get(key, ("",))[0], *" ".join(text).split()])
                self.whole[key] = text, text.lower()

    def look(self) -> None:
        """Finds the term again in the lines, which another detail, width or record changed."""
        was = self.stops[self.at] if self.stops else -1
        self.stops, self.marks, self.at = [], {}, 0
        if self.term:
            width = self.scrollable_content_region.width
            found = matches([strip.text for strip in self.lines], width, self.term)
            shown = {entry_of(self.lines[parts[0][0]]) for parts in found}
            if self.transcript and self.whole_at != self.transcript.pos:
                self.whole_at = self.transcript.pos
                self.read_whole()
            low = self.term == self.term.lower()
            cut = [
                [(last, 0, 0)]
                for key, (_, last) in self.spans().items()
                if key not in shown and self.term in self.whole.get(key, ("", ""))[low]
            ]
            for n, parts in enumerate(sorted([*found, *cut])):
                self.stops.append(parts[0][0])
                for y, start, end in parts:
                    self.marks.setdefault(y, []).append((n, start, end))
            first, last = self.spans().get(self.cursor, (round(self.scroll_y), -1))
            at = bisect_left(self.stops, was if first <= was <= last else first)
            self.at = max(min(at, len(self.stops) - 1), 0)
            # the cursor's entry has it: n goes on from there
            on_it = self.stops and first <= self.stops[self.at] <= last
            self.landed = (round(self.scroll_y), self.cursor) if on_it else None
        self.tell()

    def tell(self) -> None:
        count = f"{self.at + 1} of {len(self.stops)}"
        if not self.stops:
            part = self.transcript and self.transcript.unshown
            count = "not found in the part loaded" if part else "not found"
        self.found = f"/{self.term}  {count}" if self.term else ""
        self.refresh()
        self.post_message(FrameChanged())
        self.screen.refresh_bindings()

    def find(self, term: str) -> None:
        """The first match from where the search started, or the last before; none goes back."""
        self.term = term
        self.look()
        follow, y, cursor = self.origin
        if self.stops:
            y = self.spans().get(cursor, (y, y))[0]
            self.at = min(bisect_left(self.stops, y), len(self.stops) - 1)
            self.land()
        else:
            self.scroll_to(y=y, animate=False, immediate=True)
            self.follow, self.cursor = follow, cursor

    def land(self) -> None:
        """Puts the cursor on the match's entry, in the middle of the panel if it was off it."""
        y, height = self.stops[self.at], self.scrollable_content_region.height
        self.follow = False
        self.cursor = entry_of(self.lines[y]) or ""
        if not 0 <= y - round(self.scroll_y) < height:
            self.scroll_to(y=y - height // 2, animate=False, immediate=True)
        self.landed = (round(self.scroll_y), self.cursor)
        self.tell()

    def action_next(self, step: int) -> None:
        if not self.stops:
            return
        if self.landed == (top := round(self.scroll_y), self.cursor):
            self.at = (self.at + step) % len(self.stops)
        else:
            # moved since: from the cursor, or from the top of the screen when it is not on it
            first, last = self.spans().get(self.cursor, (top, top))
            y = first if last >= top and first < top + self.size.height else top
            after = bisect_right(self.stops, y) if step > 0 else bisect_left(self.stops, y) - 1
            self.at = after % len(self.stops)
        self.land()

    def action_search(self) -> None:
        self.origin = (self.follow, round(self.scroll_y), self.cursor)
        self.post_message(SearchAsked())

    def point(self, key: str) -> None:
        """Puts the cursor on an entry and scrolls only as far as it takes to show it."""
        self.follow = False
        self.cursor = key
        if (span := self.spans().get(key)) is None:
            return
        (first, last), top = span, round(self.scroll_y)
        end = last - self.scrollable_content_region.height + 1
        if first < top and end < top:
            self.scroll_to(y=max(first, end), animate=False, immediate=True)
        elif first > top and end > top:
            self.scroll_to(y=min(first, end), animate=False, immediate=True)

    def on_click(self, event: Click) -> None:
        # the second click counts for the entry of the first, which may have moved since
        if event.chain == 1 and (key := event.style.meta.get("entry")):
            self.follow = False
            self.cursor = key
        elif event.chain == 2 and self.cursor:  # noqa: PLR2004
            self.post_message(EntryOpened())

    def action_entry(self) -> None:
        if not self.cursor:
            self.action_move(-1)
        if self.cursor:
            self.post_message(EntryOpened())

    def watch_follow(self, follow: bool) -> None:  # noqa: FBT001
        self.auto_scroll = follow
        if follow:
            self.cursor = ""
            self.scroll_end(animate=False, immediate=True)
        self.post_message(FrameChanged())

    def _unfollow(self) -> None:
        self.follow = False

    def action_scroll_up(self) -> None:
        self._unfollow()
        super().action_scroll_up()

    def action_page_up(self) -> None:
        self._unfollow()
        super().action_page_up()

    def action_scroll_home(self) -> None:
        self._unfollow()
        super().action_scroll_home()

    def action_scroll_end(self) -> None:
        self.follow = True

    def on_mouse_scroll_up(self) -> None:
        self._unfollow()

    def on_mouse_scroll_down(self) -> None:
        self.call_after_refresh(self._refollow)

    def action_scroll_down(self) -> None:
        super().action_scroll_down()
        self.call_after_refresh(self._refollow)

    def action_page_down(self) -> None:
        super().action_page_down()
        self.call_after_refresh(self._refollow)

    def _refollow(self) -> None:
        if self.is_vertical_scroll_end:
            self.follow = True


class Viewer(Vertical):
    ALLOW_MAXIMIZE = True

    def __init__(self) -> None:
        super().__init__(id="viewer")
        self.item: Item | None = None
        # the session the item is in, whose memory the memory tab shows
        self.session: Item | None = None
        self.memory = Memory()
        self.context = Context()
        self.tab = TABS[0]
        # the entry shown whole in the feed's place, and its name
        self.reading = self.entry_name = ""
        self.transcript: Transcript | None = None
        self.journal_mtime: float | None = None
        self.detail = detail if (detail := recall("mode")) in DETAILS else DETAILS[-1]
        # the border as it was last written: writing it draws the whole panel again
        self.framed = ()
        # records a draw has yet to write, a slice per step; empty when idle
        self.drawing: list[dict] = []
        # the day of the last record written, for the divider
        self.day = ""
        # the entry a redraw comes back to and its row in the panel, and the scroll and cursor
        # it left: while they are the same, the next one comes back to that entry too
        self.place = ("", 0)
        self.settled: tuple[int, str] | None = None
        self._width = 0
        self._resize_timer: Timer | None = None

    def compose(self) -> ComposeResult:
        yield Static(id="info")
        with Vertical(id="frame"):
            # its own least width is 78, which cuts the text in a narrower panel
            yield Feed(id="feed", wrap=True, max_lines=8000, min_width=20)
            yield Page(id="entry")
            yield self.memory
            yield self.context
        yield Input(id="search", placeholder="find in this text")

    @property
    def feed(self) -> Feed:
        return self.query_one(Feed)

    @property
    def whose(self) -> Item | None:
        """Whose context the context tab shows: a subagent has its own."""
        own = self.item and self.item.kind in ("subagent", "agent")
        return self.item if own else self.session

    @property
    def pane(self) -> Widget:
        """What takes the keys: the feed or an entry shown whole, the memory or the context."""
        if self.tab == "context":
            return self.context
        if self.tab == "memory":
            return self.memory.pane
        return self.query_one("#entry") if self.reading else self.feed

    def show_tab(self) -> None:
        """Shows what the open tab is on, which has the keys if the panel had them."""
        within = self.has_focus_within
        entry = self.query_one("#entry")
        transcript = self.tab == "transcript"
        self.feed.display = transcript and not self.reading
        entry.display = transcript and bool(self.reading)
        self.memory.display = self.tab == "memory"
        self.context.display = self.tab == "context"
        if self.memory.display:
            self.memory.open(self.session)
        if self.context.display:
            self.context.open(self.whose)
        if self.feed.display:
            # after the layout: a feed that was hidden has no width until then
            self.call_after_refresh(self.rerender)
        if within:
            self.pane.focus()
        self.update_frame()
        self.app.refresh_footer()

    def open_tab(self, tab: str) -> None:
        """Another tab as it was left, or the open one back to its start."""
        if tab == self.tab:
            self.step_back()
            return
        self.tab = tab
        self.show_tab()

    def step_back(self) -> bool:
        """Closes the entry or the memory read in the open tab, and says if there was one."""
        if self.tab == "memory" and self.memory.reading:
            self.memory.read("")
            return True
        if self.tab == "transcript" and self.reading:
            self.reading = ""
            self.show_tab()
            return True
        return False

    def set_detail(self, detail: str) -> None:
        self.detail = detail
        self.rerender()
        self.update_frame()

    def on_entry_opened(self) -> None:
        self.reading = self.feed.cursor
        page = self.query_one("#entry", Page)
        page.term = self.feed.term
        self.fill_entry()
        self.show_tab()
        page.scroll_home(animate=False)
        # to what was looked for, once its lines are drawn
        self.call_after_refresh(page.action_next, 0)

    def fill_entry(self) -> None:
        title, lines, copies, waiting = "", [], [], False
        for rec in self.transcript.records if self.transcript else ():
            for n, b in enumerate(blocks(rec)):
                if entry_key(rec, n, b) != self.reading:
                    continue
                name = b.get("name") or ("message" if b.get("type") == "text" else b.get("type"))
                title = title or f"{name} {hms(rec.get('timestamp'))}"
                match b.get("type"):
                    case "tool_use":
                        given = b.get("input") or {}
                        lines += render_value(given, 0)
                        if b.get("name") == "Bash" and isinstance(given, dict):
                            copies.append(("command", str(given.get("command", ""))))
                        else:
                            whole = json.dumps(given, indent=2, ensure_ascii=False)
                            copies.append(("call", whole))
                        waiting = True
                    case "tool_result":
                        bad, body = b.get("is_error"), result_text(b.get("content"))
                        head = Text("error" if bad else "output", "bold red" if bad else "bold")
                        lines += [Text(""), head, safe(body.strip("\n") or "none")]
                        copies.append(("error" if bad else "output", body))
                        waiting = False
                    case _:
                        lines += render_block(rec, b, "whole")
                        copies.append(("message", str(b.get("text") or b.get("thinking") or "")))
        if waiting:
            lines += [Text(""), Text("no output yet", "dim")]
        if not lines:
            lines = [Text("no longer loaded: v shows the whole transcript", "dim")]
        page = self.query_one("#entry", Page)
        self.entry_name = safe(title).plain
        page.show(Group(*lines), copies)
        self.update_frame()

    def on_search_asked(self) -> None:
        search = self.query_one("#search", Input)
        with search.prevent(Input.Changed):
            search.value = ""
        search.add_class("active")
        search.focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        event.stop()  # the session list's filter listens for the same message
        self.pane.find(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.pane.focus()

    def on_input_blurred(self) -> None:
        self.query_one("#search").remove_class("active")

    def open(self, item: Item, session: Item | None) -> None:
        if self.reading:
            self.reading = ""
            self.show_tab()
        self.item, self.session = item, session
        unread = item.kind in ("workflow", "shell") or item.info.get("host")
        self.transcript = None if unread else Transcript(item.path)
        self.journal_mtime = self.settled = None
        self.feed.clear()
        self.feed.transcript, self.feed.whole_at = self.transcript, -1
        self.feed.term = ""
        self.feed.look()
        self.feed.follow = True
        self.poll(initial=True)
        if self.memory.display:
            self.memory.open(session)
        if self.context.display:
            self.context.open(self.whose)
        self.update_info()
        self.update_frame()
        self.app.refresh_footer()

    def cache_left(self) -> float | None:
        """Seconds a finished session's prompt cache stays warm, negative once cold."""
        it, t = self.item, self.transcript
        if not it or it.kind != "session" or it.info.get("live") or not t or not t.replied:
            return None
        return t.replied + t.cache_ttl - time.time()

    def update_item(self, item: Item) -> None:
        self.item = item
        self.update_info()

    def poll(self, *, initial: bool = False) -> None:
        if self.item is None:
            return
        if self.transcript is None:
            shell = self.item.kind == "shell"
            mt = mtime(self.item.path if shell else self.item.path / "journal.jsonl")
            if initial or mt != self.journal_mtime:
                self.journal_mtime = mt
                self.rerender()
            return
        new = self.transcript.read()
        if initial or new is None:
            self.rerender()
        elif self.drawing:
            self.drawing.extend(new)  # the draw in progress reaches them, in order
        elif new:
            for rec in new:
                self.write_record(rec)
            if self.feed.term:
                self.feed.look()
        else:
            return
        if self.reading:
            self.fill_entry()  # its output may have come
        self.update_info()

    def rerender(self) -> None:
        feed = self.feed
        scroll_y = feed.scroll_y
        if not self.drawing and self.settled != (round(scroll_y), feed.cursor):
            self.place = feed.place()
        feed.clear()
        feed.marks = {}
        self.drawing = []  # stops a draw still in progress
        self.day = ""
        if self.item is None:
            return
        if host := self.item.info.get("host"):
            feed.write(Text(f"runs on {host}: cctop sees its state, not its transcript", "dim"))
            return
        if self.item.kind == "shell":
            feed.write(output_tail(self.item.path), expand=True, scroll_end=False)
            self.settle(scroll_y)
            return
        if self.transcript is None:
            for r in self.render_workflow(self.item):
                feed.write(r, expand=True, scroll_end=False)
            self.settle(scroll_y)
            return
        if left := self.transcript.unshown:
            note = f"… the first {kilo(left)}B of this {kilo(self.transcript.pos)}B transcript"
            feed.write(Text(f"{note} are not shown", "dim"))
        self.drawing = list(self.transcript.records)
        self.draw(self.drawing, 0, scroll_y)

    def write_record(self, rec: dict, *, scroll_end: bool | None = None) -> None:
        self.day, lines = record_lines(rec, self.detail, self.day)
        for r in lines:
            self.feed.write(r, expand=True, scroll_end=scroll_end)

    def draw(self, records: list[dict], start: int, scroll_y: float) -> None:
        """Writes a few records per step, so keys get through while a long transcript draws."""
        if records is not self.drawing:
            return  # a newer open, detail or resize started over
        feed = self.feed
        for rec in records[start : start + DRAW_SLICE]:
            self.write_record(rec, scroll_end=False)
        start += DRAW_SLICE
        if start < len(records):
            if feed.follow:
                feed.scroll_end(animate=False)
            self.set_timer(0.001, lambda: self.draw(records, start, scroll_y))
            return
        self.drawing = []
        if not records:
            feed.write(Text("no transcript yet", "dim"))
        self.settle(scroll_y)

    def settle(self, scroll_y: float) -> None:
        feed = self.feed
        if feed.follow:
            self.settled = None
            feed.call_after_refresh(feed.scroll_end, animate=False)
            feed.call_after_refresh(feed.look)
        else:
            # another detail or width moves every line
            feed.call_after_refresh(self.come_back, scroll_y)

    def come_back(self, scroll_y: float) -> None:
        """To the entry it was on, or the last one before it when this detail hides it."""
        feed, (key, row) = self.feed, self.place
        spans = feed.spans()
        if key not in spans:
            records = self.transcript.records if self.transcript else ()
            keys = [entry_key(rec, n, b) for rec in records for n, b in enumerate(blocks(rec))]
            before = reversed(keys[: keys.index(key)] if key in keys else [])
            key = next((k for k in before if k in spans), next(iter(spans), ""))
        if key:
            first, last = spans[key]
            scroll_y = first - max(row, first - last)
        feed.scroll_to(y=scroll_y, animate=False, immediate=True)
        if feed.cursor and key:
            feed.point(key)
        feed.look()
        self.settled = (round(feed.scroll_y), feed.cursor)

    def render_workflow(self, item: Item) -> Iterator[RenderableType]:
        events = read_jsonl(item.path / "journal.jsonl")
        started = {e.get("agentId"): e for e in events if e.get("type") == "started"}
        results = [e for e in events if e.get("type") == "result"]
        if meta := script_meta(item.info.get("script")):
            meta = safe(meta).plain
            yield Syntax(meta, "javascript", theme="ansi_dark", background_color="default")
            yield Text("")
        table = Table(box=None, pad_edge=False, show_header=True, header_style="dim")
        for col in ("agent", "phase", "state"):
            table.add_column(col)
        done = {e.get("agentId") for e in results}
        for aid, e in started.items():
            state = "done" if aid in done else "running"
            label, phase = safe(e.get("label") or aid or ""), safe(e.get("phase") or "-")
            table.add_row(label, phase, Text(state, STATE_STYLE[state]))
        yield table
        for e in results:
            s = started.get(e.get("agentId"), {})
            yield Text("")
            yield Text.assemble(
                ("✓ ", "green"),
                safe(s.get("label") or e.get("agentId") or "?", "bold green"),
                safe(f"  {s.get('phase') or '-'}", "dim"),
            )
            yield from render_value(e.get("result"))

    def update_info(self) -> None:  # noqa: C901, PLR0912, PLR0915
        it = self.item
        if it is None:
            return
        info = safe(it.info.get("title", ""), "bold")
        ai_title = self.transcript.ai_title if self.transcript else ""
        # a fork's AI title is its whole fork name, already shown as name and parent
        if ai_title not in ("", it.info.get("title")) and " ⑂ " not in ai_title:
            info.append(safe(f"  {ai_title}", "italic"))
        facts = []
        match it.kind:
            case "session":
                state = it.info.get("attention") or it.info.get("status", "")
                if since := it.info.get("since"):
                    state += f" for {age(since)}"
                if waiting := it.info.get("waiting_for"):
                    state += f" on {waiting}"
                if not it.info.get("live") and (opened := it.info.get("opened")):
                    began = datetime.fromisoformat(opened).astimezone()
                    ended = datetime.fromtimestamp(it.info["mtime"])
                    until = "%H:%M" if began.date() == ended.date() else "%-d %b %H:%M"
                    state = f"ran {began:%-d %b %H:%M} to {ended.strftime(until)}"
                fork_of = it.info.get("fork_of")
                facts += [
                    state,
                    it.info.get("kind", ""),
                    f"fork of {clip(fork_of, 40)}" if fork_of else "",
                    it.info.get("host", ""),
                    tilde(it.info.get("cwd", "")),
                ]
            case "subagent" | "agent":
                facts += [it.info.get("agentType", ""), it.info.get("phase", "")]
            case "workflow":
                facts += [tilde(str(it.info.get("script") or it.path))]
            case "shell":
                command = it.info.get("command", "").strip().splitlines()
                facts += [it.info.get("state", ""), clip(command[0], 100) if command else ""]
        if t := self.transcript:
            if t.model:
                facts.append(t.model)
            if t.context:
                facts.append(f"ctx {kilo(t.context)}")
        info.append("\n")
        info.append(safe("  ·  ".join(f for f in facts if f and f != "-"), "dim"))
        if (warm := self.cache_left()) is not None and (t := self.transcript):
            info.append("\n")
            if warm > 0:
                info.append(
                    f"cache warm for {int(warm // 60) + 1}m: r or R resumes cheaply", "green"
                )
            else:
                info.append(
                    f"cache cold, last reply {age(t.replied)} ago: "
                    f"resuming re-reads {kilo(t.context)}, n in the list starts fresh",
                    "yellow",
                )
        self.query_one("#info", Static).update(info)

    def update_frame(self) -> None:  # noqa: C901
        """The border: on top the tabs, with what is read in the open one; below, how it shows it.

        Each word of it can be clicked.
        """
        room = self.size.width - 6  # its corners, and a line and a space beside each
        kind, focused = self.item.kind if self.item else "", self.has_focus_within
        lit, off = "bold not dim $foreground", "dim $foreground"
        names = {"workflow": "workflow", "shell": "output"}
        names = [names.get(kind, TABS[0]), *TABS[1:]]
        opened = {
            "transcript": self.entry_name if self.reading else "",
            "memory": self.memory.reading,
        }
        opened, at = opened.get(self.tab), TABS.index(self.tab)
        # what the tabs leave, two spaces apart and with the brackets of the open one
        spare = room - sum(len(name) + 4 for name in names)
        if opened and spare - 3 >= CRUMB_MIN:
            names[at] += f" › {clip(opened, spare - 3)}"
        elif opened:  # in place of the tab's own name
            names[at] = f"› {clip(opened, spare + len(names[at]) - 2)}"
        title = Content("  " if spare >= 0 else " ").join(
            button(f"[{n} {name}]", f"app.tab('{tab}')", lit)
            if tab == self.tab
            else button(f"{n} {name}", f"app.tab('{tab}')", off)
            for n, (tab, name) in enumerate(zip(TABS, names, strict=True), 1)
        )
        below, beside = Content(), []
        if term := getattr(self.pane, "found", ""):
            beside.append(Content.styled(term, "not dim $foreground"))
        if self.feed.display:
            follow = self.feed.follow
            label, color = ("● follow", "$success") if follow else ("‖ paused", "$warning")
            beside.append(button(label, "app.follow", f"bold not dim {color}"))
        beside = Content("  ").join(beside)
        if self.feed.display and self.transcript:
            less, more = (button(s, f"app.detail('{s.strip()}')", off) for s in ("- ", " +"))
            levels = {d: button(d, f"app.detail('{d}')", off) for d in DETAILS}
            levels[self.detail] = button(f"[{self.detail}]", f"app.detail('{self.detail}')", lit)
            all_of_them = [Content(gap).join(levels.values()) for gap in ("  ", " ")]
            for shown in (*all_of_them, levels[self.detail]):
                below = Content("").join([less, shown, more])
                if below.cell_length + beside.cell_length + 3 <= room:
                    break
        elif self.tab == "memory" and not self.memory.reading and self.memory.dir:
            left = room - beside.cell_length - 3
            below = Content.styled(clip(tilde(str(self.memory.dir)), left), off)
        line = "─" * (room - below.cell_length - beside.cell_length - 2)
        if below and beside:
            line = Content.styled(line, f"not dim {'$accent' if focused else '$panel-lighten-2'}")
            below = Content(" ").join([below, line, beside])
        frame = self.query_one("#frame")
        frame.styles.border_subtitle_align = "left" if below else "right"
        below = below or beside
        if (framed := (title.markup, below.markup)) != self.framed:
            self.framed = framed
            frame.border_title, frame.border_subtitle = title, below

    def on_frame_changed(self) -> None:
        self.update_frame()

    def on_descendant_focus(self) -> None:
        self.update_frame()

    def on_descendant_blur(self) -> None:
        self.update_frame()

    def on_resize(self, event: Resize) -> None:
        if event.size.width == self._width:
            return
        self._width = event.size.width
        self.update_frame()
        if self._resize_timer:
            self._resize_timer.stop()
        self._resize_timer = self.set_timer(0.15, self.rerender)

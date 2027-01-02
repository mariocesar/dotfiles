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
from textual.events import Click, Resize
from textual.message import Message
from textual.reactive import reactive
from textual.strip import Strip
from textual.timer import Timer
from textual.widget import Widget
from textual.widgets import Input, RichLog, Static

from .config import recall
from .pages import Context, Memory, Page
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
    MODES,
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


class FollowChanged(Message):
    pass


# the cells before an entry's glyph in line(): the time and a space
GUTTER = 9


class EntryOpened(Message):
    """The feed's cursor entry was asked for whole."""


def entry_of(strip: Strip) -> str | None:
    return next((s.style.meta.get("entry") for s in strip if s.style and s.style.meta), None)


class Feed(RichLog):
    """Scrolling back pauses following; reaching the bottom resumes it, and drops the cursor."""

    BINDINGS = [
        Binding("j,down", "move(1)", "Next entry", show=False),
        Binding("k,up", "move(-1)", "Previous entry", show=False),
        Binding("enter", "entry", "Open", tooltip="show this entry whole: a command, its output"),
        Binding("g", "scroll_home", "Top", show=False),
        Binding("G", "scroll_end", "Bottom", show=False),
    ]

    follow: reactive[bool] = reactive(True)  # noqa: FBT003
    # the key of the entry under the cursor
    cursor: reactive[str] = reactive("")

    def render_line(self, y: int) -> Strip:
        """A bar beside each line of the cursor's entry, over the time when the line has one."""
        strip = super().render_line(y)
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
        self.post_message(FollowChanged())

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
        # the session the item is in, whose memory the memory view shows
        self.session: Item | None = None
        self.memory = Memory()
        self.context = Context()
        # the entry shown whole in the feed's place
        self.reading = ""
        self.transcript: Transcript | None = None
        self.journal_mtime: float | None = None
        self.mode = mode if (mode := recall("mode")) in MODES else MODES[0]
        # records a draw has yet to write, a slice per step; empty when idle
        self.drawing: list[dict] = []
        # the day of the last record written, for the divider
        self.day = ""
        self._width = 0
        self._resize_timer: Timer | None = None

    def compose(self) -> ComposeResult:
        yield Static(id="info")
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
        """Whose context the context view shows: a subagent has its own."""
        own = self.item and self.item.kind in ("subagent", "agent")
        return self.item if own else self.session

    @property
    def view(self) -> str:
        """What is in the feed's place, if anything: "memory" or "context"."""
        shown = {"memory": self.memory, "context": self.context}
        return next((name for name, widget in shown.items() if widget.display), "")

    @property
    def pane(self) -> Widget:
        """What takes the keys: the feed, an entry shown whole, the memory or the context."""
        if self.context.display:
            return self.context
        if self.memory.display:
            return self.memory.pane
        return self.query_one("#entry") if self.reading else self.feed

    def on_entry_opened(self) -> None:
        self.reading = self.feed.cursor
        page = self.query_one("#entry", Page)
        page.term = ""
        self.feed.display, page.display = False, True
        self.fill_entry()
        page.scroll_home(animate=False)
        page.focus()
        self.update_info()
        self.app.refresh_footer()

    def fill_entry(self) -> None:
        title, lines, copies, waiting = "", [], [], False
        for rec in self.transcript.records if self.transcript else ():
            for n, b in enumerate(blocks(rec)):
                if entry_key(rec, n, b) != self.reading:
                    continue
                title = title or f"{b.get('name') or b.get('type')}  {hms(rec.get('timestamp'))}"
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
        page.border_title = safe(title)
        page.show(Group(*lines), copies)

    def on_search_asked(self) -> None:
        search = self.query_one("#search", Input)
        with search.prevent(Input.Changed):
            search.value = ""
        search.add_class("active")
        search.focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        event.stop()  # the session list's filter listens for the same message
        if isinstance(self.pane, Page):
            self.pane.find(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.pane.focus()

    def on_input_blurred(self) -> None:
        self.query_one("#search").remove_class("active")

    def open(self, item: Item, session: Item | None) -> None:
        if self.reading:
            self.set_mode(self.mode)
        self.item, self.session = item, session
        unread = item.kind in ("workflow", "shell") or item.info.get("host")
        self.transcript = None if unread else Transcript(item.path)
        self.journal_mtime = None
        self.feed.clear()
        self.feed.follow = True
        titles = {"workflow": "workflow", "session": "transcript", "shell": "output"}
        self.feed.border_title = titles.get(item.kind, "agent transcript")
        self.poll(initial=True)
        if self.memory.display:
            self.memory.open(session)
        if self.context.display:
            self.context.open(self.whose)
        self.update_info()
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
        else:
            return
        if self.reading:
            self.fill_entry()  # its output may have come
        self.update_info()

    def rerender(self) -> None:
        feed = self.feed
        scroll_y = feed.scroll_y
        feed.clear()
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
        self.day, lines = record_lines(rec, self.mode, self.day)
        for r in lines:
            self.feed.write(r, expand=True, scroll_end=scroll_end)

    def draw(self, records: list[dict], start: int, scroll_y: float) -> None:
        """Writes a few records per step, so keys get through while a long transcript draws."""
        if records is not self.drawing:
            return  # a newer open, mode or resize started over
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
            feed.call_after_refresh(feed.scroll_end, animate=False)
            return
        feed.call_after_refresh(feed.scroll_to, y=scroll_y, animate=False, immediate=True)
        if feed.cursor:
            # another mode or width moves its lines
            feed.call_after_refresh(feed.point, feed.cursor)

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
        left = safe(it.info.get("title", ""), "bold")
        ai_title = self.transcript.ai_title if self.transcript else ""
        # a fork's AI title is its whole fork name, already shown as name and parent
        if ai_title not in ("", it.info.get("title")) and " ⑂ " not in ai_title:
            left.append(safe(f"  {ai_title}", "italic"))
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
        left.append("\n")
        left.append(safe("  ·  ".join(f for f in facts if f and f != "-"), "dim"))
        if (warm := self.cache_left()) is not None and (t := self.transcript):
            left.append("\n")
            if warm > 0:
                left.append(
                    f"cache warm for {int(warm // 60) + 1}m: r or R resumes cheaply", "green"
                )
            else:
                left.append(
                    f"cache cold, last reply {age(t.replied)} ago: "
                    f"resuming re-reads {kilo(t.context)}, n starts fresh",
                    "yellow",
                )
        follow = self.feed.follow
        state = ("● FOLLOW" if follow else "‖ PAUSED", "bold green" if follow else "bold yellow")
        if not self.feed.display:
            state = ("q closes", "bold")
        shown = self.view or self.mode
        # these two apart: no modes of the transcript, but nothing else says they are there
        tabs = " ".join(f"[{m}]" if m == shown else m for m in (*MODES, "│", "memory", "context"))
        right = Text.assemble(state, "\n", (tabs, "dim"), justify="right")
        grid = Table.grid(expand=True)
        # a width keeps that much for the facts: in a narrow panel the mode line wraps instead
        grid.add_column(ratio=1, width=24)
        grid.add_column(justify="right")
        grid.add_row(left, right)
        self.query_one("#info", Static).update(grid)

    def on_follow_changed(self) -> None:
        self.update_info()

    def on_resize(self, event: Resize) -> None:
        if event.size.width == self._width:
            return
        self._width = event.size.width
        if self._resize_timer:
            self._resize_timer.stop()
        self._resize_timer = self.set_timer(0.15, self.rerender)

    def set_mode(self, mode: str) -> None:
        """A transcript mode, or a view that takes the feed's place and is never remembered."""
        memory, context = self.memory, self.context
        entry = self.query_one("#entry")
        within = memory.has_focus_within or context.has_focus or entry.has_focus
        self.reading, entry.display = "", False
        memory.display, context.display = mode == "memory", mode == "context"
        self.feed.display = not self.view
        if mode == "memory":
            memory.open(self.session)
            memory.pane.focus()
        elif mode == "context":
            context.open(self.whose)
            context.focus()
        else:
            self.mode = mode
            # after the layout: a feed that was hidden has no width until then
            self.call_after_refresh(self.rerender)
            if within:
                self.feed.focus()
        self.update_info()
        self.app.refresh_footer()

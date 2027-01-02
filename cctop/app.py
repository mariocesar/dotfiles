import re
import sys
from collections.abc import Iterable
import contextlib
from dataclasses import replace
from datetime import datetime
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import threading
import time

from rich.console import Group, RenderableType
from rich.text import Text
from rich.theme import Theme as RichTheme
from textual.actions import SkipAction
from textual.app import App, ComposeResult, SuspendNotSupported, SystemCommand
from textual.binding import ActiveBinding, Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import MouseMove, Resize
from textual.screen import ModalScreen, Screen
from textual.theme import Theme
from textual.timer import Timer
from textual.widget import Widget
from textual.widgets import Footer, Header, Input, OptionList, Static

from .cards import SessionList
from .config import recall, remember
from .pages import Page
from .records import (
    COST,
    Totals,
    _totals,
    age,
    clip,
    context_tokens,
    kilo,
    mtime,
    read_json,
    span,
    tilde,
    transcript_meta,
)
from .render import MODES, grid, safe, transcript_text
from .sessions import (
    RUNTIME,
    STATUS,
    Item,
    briefing,
    fetch_remote,
    hosts,
    look,
    scan,
    seen,
    walk,
)
from .viewer import Viewer


class Grip(Widget):
    """Drag handle that sets the session list's width."""

    def render(self) -> str:
        # a bare Widget draws its own class name
        return ""

    def on_mouse_down(self) -> None:
        self.capture_mouse()

    def on_mouse_up(self) -> None:
        if self.app.mouse_captured is self:
            self.release_mouse()
            remember("list-width", self.app.list_width)

    def on_mouse_move(self, event: MouseMove) -> None:
        if self.app.mouse_captured is self:
            left = self.app.query_one("#left")
            width = event.screen_x - left.region.x
            self.app.list_width = self.app.fit_list(width, self.app.size.width)


RATE_LIMITS = {
    "five_hour": "5 hours",
    "seven_day": "week",
    "seven_day_opus": "week opus",
    "seven_day_sonnet": "week sonnet",
}


def plan_limits(now: float) -> tuple[float, dict[str, dict]] | None:
    """The plan's limits still running, as the freshest status line reported them, and when."""
    files = sorted(STATUS.glob("*.json"), key=lambda p: mtime(p) or 0)
    for path in reversed(files):
        if limits := read_json(path).get("rate_limits"):
            # Claude Code drops a window once it resets; this file may be older
            running = {
                key: limit
                for key, limit in limits.items()
                if isinstance(limit, dict)
                and limit.get("used_percentage") is not None
                and not 0 < (limit.get("resets_at") or 0) <= now
            }
            return mtime(path) or now, running
    return None


def fills(key: str, limit: dict, reported: float, now: float) -> float | None:
    """When a week's limit is full at the pace so far, if that comes before it resets."""
    pct, resets = limit["used_percentage"], limit.get("resets_at")
    if not (key.startswith("seven_day") and resets and pct):
        return None
    start = resets - 7 * 86400
    spent = reported - start
    full = start + spent * 100 / pct
    # the first day's average swings too much to say anything
    return full if spent / 86400 > 1 and now < full < resets else None


class Usage(Static):
    """Plan limits, as the freshest status line reported them, and the use of the row selected."""

    def bar(self, pct: float, width: int = 10) -> Text:
        level = "green" if pct < 50 else "yellow" if pct < 80 else "red"  # noqa: PLR2004
        filled = round(width * min(max(pct, 0), 100) / 100)
        return Text.assemble(
            ("━" * filled, level),
            ("━" * (width - filled), "dim"),
            (f" {pct:.0f}%", "bold"),
        )

    def update_for(self, shown: Item | None, live: list[Item]) -> None:
        # after the frame: a transcript read for the first time would hold the cursor back
        if self.display:
            self.call_after_refresh(self.fill, shown, live)

    def fill(self, shown: Item | None, live: list[Item]) -> None:
        now = time.time()
        rows: list[tuple[str, Text]] = []
        header = Text("plan", "bold")
        if plan := plan_limits(now):
            reported, limits = plan
            header.append(f"  as of {age(reported)} ago", "dim")
            for key, limit in limits.items():
                resets = limit.get("resets_at")
                tail = (f" · resets in {span(resets - now)}", "dim") if resets else ""
                label = RATE_LIMITS.get(key, key.replace("_", " "))
                rows.append((label, Text.assemble(self.bar(limit["used_percentage"]), tail)))
                if full := fills(key, limit, reported, now):
                    when = datetime.fromtimestamp(full).astimezone()
                    rows.append(("", Text(f"at this pace, full {when:%a %-d %H:%M}")))
        else:
            header.append("  no status line has reported it yet", "dim")
        costs = [
            c
            for i in live
            if not i.info.get("host")
            and (c := read_json(STATUS / f"{i.info['sid']}.json").get("cost"))
        ]
        if costs:
            spent = sum(c.get("total_cost_usd") or 0 for c in costs)
            partial = (f" ({len(costs)} reported)", "dim") if len(costs) < len(live) else ""
            value = Text.assemble(f"{len(live)} sessions · ", (f"≈${spent:.2f}", "bold"), partial)
            rows.append(("live", value))
        own = self.own_rows(shown, now) if shown else []
        # one label width for both sections keeps their values aligned
        width = max(len(label) for label, _ in rows + own) if rows or own else 0
        parts: list[RenderableType] = [header, grid(rows, width)]
        if shown is not None:
            title = safe(shown.info.get("title", ""), "bold")
            title.no_wrap, title.overflow = True, "ellipsis"
            parts += ["", title, grid(own, width)]
        self.update(Group(*parts))

    def own_rows(self, shown: Item, now: float) -> list[tuple[str, Text]]:
        """A session's use, or a subagent's: its transcript says less than a status line."""
        info = shown.info
        if host := info.get("host"):
            return [("", Text(f"runs on {host}: its use stays there", "dim"))]
        t = _totals.setdefault(shown.path, Totals(shown.path))
        t.read()
        fresh, written, cached, out = (kilo(sum(u[n] for u in t.usage.values())) for n in range(4))
        tail = f" · {cached} cached, {written} written, {fresh} fresh in"
        used = ("tokens", Text.assemble((f"{out} out", "bold"), (tail, "dim")))
        if shown.kind != "session":
            meta = transcript_meta(shown.path)
            model = safe(str(info.get("model") or meta.get("model", "-")).removeprefix("claude-"))
            if effort := info.get("effort"):
                model.append_text(safe(f" · {effort} effort", "dim"))
            activity = f"{len(t.usage)} requests · {len(t.tools)} tool calls"
            if began := meta.get("opened"):
                ended = now if info.get("state") == "running" else info.get("mtime") or now
                activity += f" · ran {span(ended - datetime.fromisoformat(began).timestamp())}"
            kind = info.get("agentType")
            rows = [("type", safe(str(kind)))] if kind else []
            return [*rows, ("model", model), used, ("activity", Text(activity, "dim"))]
        s = read_json(STATUS / f"{info['sid']}.json")
        model = (s.get("model") or {}).get("display_name")
        model = model or str(info.get("model", "")).removeprefix("claude-")
        effort = (s.get("effort") or {}).get("level")
        rows = [("model", Text.assemble(model, (f" · {effort} effort", "dim") if effort else ""))]
        ctx = s.get("context_window") or {}
        current = ctx.get("current_usage") or {}
        tokens = kilo(context_tokens(current) or info.get("context", 0))
        if (pct := ctx.get("used_percentage")) is not None:
            rows.append(("context", Text.assemble(self.bar(pct), (f" · {tokens} tokens", "dim"))))
        else:
            rows.append(("context", Text(f"{tokens} tokens")))
        if cache := s.get("prompt_cache"):
            left = (cache.get("expires_at") or 0) - now
            warm = (f"warm {span(left)}", "green")
            state = warm if left > 0 else ("cold", "yellow")
            hits = cache.get("hit_ratio") or 0
            rebuild = kilo(cache.get("recache_tokens_if_cold") or 0)
            tail = f" · {hits:.0%} hits · a cold start re-reads {rebuild}"
            rows.append(("cache", Text.assemble(state, (tail, "dim"))))
        cost = s.get("cost") or {}
        # both are running sums, so the larger is the later: the transcript's once a session ended
        if info.get("totalCostUSD", 0) > (cost.get("total_cost_usd") or 0):
            cost = {name: info.get(key) for key, name in COST.items()}
        if cost:
            took = span((cost.get("total_duration_ms") or 0) / 1000)
            api = span((cost.get("total_api_duration_ms") or 0) / 1000)
            value = Text.assemble(
                (f"≈${cost.get('total_cost_usd') or 0:.2f}", "bold"),
                (f" at API prices · {took}, {api} on the API · ", "dim"),
                (f"+{cost.get('total_lines_added') or 0}", "green"),
                " ",
                (f"-{cost.get('total_lines_removed') or 0}", "red"),
            )
            rows.append(("cost", value))
        activity = f"{t.prompts} prompts · {len(t.usage)} requests · {len(t.tools)} tool calls"
        return [*rows, used, ("activity", Text(activity, "dim"))]


class Preview(ModalScreen):
    """A text to read before a key sends it somewhere."""

    BINDINGS = [Binding("escape,q", "dismiss", "Close")]
    DEFAULT_CSS = """
    Preview { align: center middle; }
    Preview VerticalScroll { width: 80%; height: 80%; border: round $accent; padding: 0 1; }
    """

    def __init__(self, title: str, text: str) -> None:
        super().__init__()
        self.heading, self.text = title, text

    def compose(self) -> ComposeResult:
        with VerticalScroll() as box:
            box.border_title = self.heading
            yield Static(safe(self.text))


class Main(Screen):
    """Its footer offers only what fits the selection; every key keeps working, and ? lists all."""

    @property
    def active_bindings(self) -> dict[str, ActiveBinding]:
        # the keys panel lists them all, the app's first; the footer skips the hidden ones
        ours = sorted(super().active_bindings.items(), key=lambda kb: kb[1].node is not self.app)
        shown = {
            k: b
            if self.app.suggests(b.binding.action)
            else b._replace(binding=replace(b.binding, show=False))
            for k, b in ours
        }
        if (q := shown.get("q")) and self.app.opened:
            shown["q"] = q._replace(binding=replace(q.binding, description="Close"))
        return shown


# the terminal's own background and palette, so its theme and its transparency show through
THEME = Theme(
    name="cctop",
    ansi=True,
    primary="ansi_blue",
    accent="ansi_blue",
    warning="ansi_yellow",
    error="ansi_red",
    success="ansi_green",
    variables={
        "ansi-background": "ansi_default",
        "ansi-foreground": "ansi_default",
        "panel-lighten-2": "ansi_bright_black",
        "scrollbar": "ansi_bright_black",
        "footer-key-foreground": "ansi_blue",
        "block-cursor-foreground": "ansi_black",
        "block-cursor-background": "ansi_blue",
        # a row's dim cells would fade into the fill
        "block-cursor-text-style": "bold not dim",
        "block-cursor-blurred-text-style": "bold",
    },
)


# macOS has no ghostty +new-window; a window opened this way starts with launchd's PATH
GHOSTTY_WINDOW = """on run argv
    tell application "Ghostty"
        set config to new surface configuration
        set initial working directory of config to item 1 of argv
        set command of config to item 2 of argv
        set environment variables of config to items 3 thru -1 of argv
        new window with configuration config
    end tell
end run"""
GHOSTTY_FOCUS = """on run argv
    set wanted to item 1 of argv
    tell application "Ghostty" to focus (first terminal whose tty is wanted)
end run"""


class Cctop(App):
    TITLE = "cctop"
    ESCAPE_TO_MINIMIZE = False
    ALLOW_IN_MAXIMIZED_VIEW = "Header, Footer"
    CSS = """
    #main { height: 1fr; }
    #left { width: 66; max-width: 50%; }
    #main.live #left { width: 1fr; max-width: 100%; }
    #main.live Grip, #main.live #viewer { display: none; }
    Grip { width: 1; height: 100%; pointer: ew-resize; }
    Grip:hover { background: $accent; }
    #filter, #search { display: none; border: round $accent; height: 3; }
    #filter.active, #search.active { display: block; }
    Usage {
        display: none;
        height: auto;
        background: $surface;
        border: round $panel-lighten-2;
        border-title-color: $text-muted;
        border-title-style: dim;
        padding: 0 1;
    }
    SessionList {
        height: 1fr;
        border: round $panel-lighten-2;
        border-title-color: $text-muted;
        border-title-style: dim;
        padding: 0;
        scrollbar-size-vertical: 1;
        scrollbar-gutter: stable;
    }
    Feed, Rows, Page {
        scrollbar-background: $surface;
        scrollbar-background-hover: $surface;
        scrollbar-background-active: $surface;
    }
    SessionList:focus { border: round $accent; }
    SessionList > .option-list--option { padding: 0 1; }
    /* a header is no dimmer for being a row the cursor skips */
    SessionList > .option-list--option-disabled { color: $foreground; }
    SessionList > .option-list--option-highlighted { color: $accent; }
    SessionList:focus > .option-list--option-highlighted { color: $block-cursor-foreground; }
    #viewer { width: 1fr; }
    #info { height: auto; padding: 0 1; background: $boost; }
    Feed, Memory, #entry {
        height: 1fr;
        border: round $panel-lighten-2;
        border-title-color: $text-muted;
        border-title-style: dim;
        padding: 0 1;
        scrollbar-size-vertical: 1;
    }
    Feed:focus, #entry:focus, Memory:focus-within { border: round $accent; }
    #entry, Memory, Memory > Page { display: none; }
    Memory > Rows { height: 1fr; border: none; padding: 0; scrollbar-size-vertical: 1; }
    Memory > Page { scrollbar-size-vertical: 1; }
    Memory > Rows > .option-list--option-highlighted { color: $accent; }
    Memory > Rows:focus > .option-list--option-highlighted {
        color: $block-cursor-foreground;
    }
    """
    # a tooltip is the key's help in the keys panel, and puts the action in the command palette
    BINDINGS = [
        Binding("q", "close", "Quit"),
        Binding("ctrl+c", "quit", "Quit", show=False, priority=True),
        Binding("z", "fullscreen", "Zoom", tooltip="show the transcript alone, or go back"),
        Binding("escape", "leave", "Back", show=False, priority=True),
        Binding("f", "follow", "Follow", tooltip="keep the transcript scrolled to its newest line"),
        Binding("m", "mode", "Mode", tooltip="show the transcript in the next mode"),
        *(
            Binding(
                str(n),
                f"mode('{m}')",
                f"Mode {m}",
                show=False,
                tooltip=f"show the transcript in {m} mode",
            )
            for n, m in enumerate(MODES, 1)
        ),
        Binding(
            "5",
            "mode('memory')",
            "Memory",
            show=False,
            tooltip="show the memory the selected session was given, or close it",
        ),
        Binding(
            "a", "all", "Show finished", tooltip="also list finished workflows and idle subagents"
        ),
        Binding(
            "A",
            "earlier",
            "Other days",
            show=False,
            tooltip="also list the sessions closed before today",
        ),
        Binding("slash", "filter", "Filter", tooltip="filter sessions by title, prompt or path"),
        Binding("r", "resume", "Resume", tooltip="resume the selected session in this terminal"),
        Binding(
            "R",
            "resume('window')",
            "Resume in window",
            tooltip="resume it in a new window, keeping cctop open",
        ),
        Binding(
            "n",
            "resume('fresh')",
            "Start fresh",
            tooltip="new session in its directory, briefed on it instead of re-reading it",
        ),
        Binding(
            "o",
            "terminal",
            "Open terminal",
            tooltip="go to a live session's window or tmux pane, or open one if it has none",
        ),
        Binding(
            "u",
            "usage",
            "Usage",
            tooltip="plan limits, and the selected session's context, cache, cost and tokens",
        ),
        Binding("ctrl+d", "page('down')", "Page down", show=False),
        Binding("ctrl+u", "page('up')", "Page up", show=False),
        Binding("v", "pager", "Pager", tooltip="read the whole transcript in $PAGER"),
        Binding("question_mark", "keys", "Keys"),
    ]

    def __init__(self, *, show_all: bool, live_only: bool) -> None:
        super().__init__()
        self.register_theme(THEME)
        self.theme = "cctop"
        # Rich paints inline code on black, a chip on any terminal that is not black
        self.console.push_theme(RichTheme({"markdown.code": "bold cyan"}))
        self.show_all = show_all
        self.live_only = live_only
        self.earlier = False
        self.groups: list[Item] = []
        self.hosts = hosts()
        # each host's live records, None while unreachable; one watcher thread per host writes it
        self.remote: dict[str, list[dict] | None] = {}
        self.query_text = ""
        self._pending: Timer | None = None
        self._offered: tuple[str, ...] = ()
        self.list_width = int(recall("list-width") or 0)

    def get_default_screen(self) -> Screen:
        return Main(id="_default")

    def suggests(self, action: str) -> bool:  # noqa: C901, PLR0911
        viewer, session = self.viewer, self.cursor_session()
        shown = viewer.item
        warm = viewer.cache_left() if session and shown and session.key == shown.key else None
        match action:
            case "resume" | "resume('window')":
                return warm is not None and warm > 0
            case "resume('fresh')":
                return warm is not None and warm <= 0
            case "terminal":
                i = session.info if session else {}
                mac = sys.platform == "darwin" and shutil.which("ghostty")
                here = os.environ.get("TMUX") or os.environ.get("NIRI_SOCKET") or mac
                return bool(here and i.get("live") and not i.get("host"))
            case "follow":
                return viewer.transcript is not None and viewer.feed.display
            case "mode":
                # also the way back from the memory view
                return viewer.transcript is not None or viewer.memory.display
            case "fullscreen":
                return viewer.item is not None
            case "pager":
                return self.cursor_transcript() is not None
            case "all" | "earlier":
                return not self.live_only
            case "next(1)" | "next(-1)":
                return bool(getattr(viewer.pane, "term", ""))
            case "copy(1)":
                return len(getattr(viewer.pane, "copies", ())) > 1
        return True

    def refresh_footer(self) -> None:
        # the footer rebuilds itself on every refresh, so only when its keys change
        offered = tuple(b.action for b in self.BINDINGS if self.suggests(b.action))
        if offered != self._offered:
            self._offered = offered
            self.refresh_bindings()

    def get_system_commands(self, screen: Screen) -> Iterable[SystemCommand]:
        yield from super().get_system_commands(screen)
        for b in self.BINDINGS:
            if b.tooltip:
                help_ = f"{self.get_key_display(b)} · {b.tooltip}"
                yield SystemCommand(b.description, help_, lambda b=b: self.run_action(b.action))
        yield SystemCommand(
            "Copy path", "copy the selected session's transcript path", self.action_copy_path
        )
        yield SystemCommand(
            "Preview briefing",
            "show what Start fresh would send, without sending it",
            self.action_preview_briefing,
        )

    def compose(self) -> ComposeResult:
        yield Header(icon="◆")
        with Horizontal(id="main", classes="live" if self.live_only else ""):
            with Vertical(id="left"):
                yield Input(id="filter", placeholder="filter by title, prompt or path")
                yield SessionList(flat=self.live_only)
                usage = Usage()
                usage.border_title = "usage"
                usage.display = recall("usage") == "shown"
                yield usage
            yield Grip()
            yield Viewer()
        yield Footer()

    @property
    def sessions(self) -> SessionList:
        return self.query_one(SessionList)

    @property
    def viewer(self) -> Viewer:
        return self.query_one(Viewer)

    def fit_list(self, width: int, total: int) -> int:
        """Size the session list, keeping 40 columns for the transcript; returns the width used."""
        width = max(30, min(width, total - 40))
        left = self.query_one("#left")
        left.styles.max_width = "100%"
        left.styles.width = width
        return width

    def on_resize(self, event: Resize) -> None:
        # self.size catches up only after this event
        if self.list_width and not self.live_only:
            self.fit_list(self.list_width, event.size.width)

    def on_mount(self) -> None:
        if self.list_width and not self.live_only:
            self.fit_list(self.list_width, self.size.width)
        self.refresh_list()
        self.sessions.focus()
        # it opens on the longest wait on you, blocked before your turn, and says so
        waits = [
            s
            for s in walk(self.groups[0].children)
            if s.info.get("status") in ("waiting", "idle") and not s.info["seen"]
        ]
        if waits:
            first = min(waits, key=lambda s: (s.info["urgency"], s.info["since"]))
            i = first.info
            self.notify(f"opened on the longest wait: {i['attention']} {age(i['since'])}")
            # the rows may come only with the first layout
            if not self.sessions.go(first.key):
                self.sessions.start = first.key
        self.set_interval(2, self.refresh_list)
        self.set_interval(0.5, self.viewer.poll)
        # daemon threads, so an ssh still waiting on a host never holds up quitting
        for host in self.hosts:
            threading.Thread(target=self.watch_host, args=(host,), daemon=True).start()

    def watch_host(self, host: str) -> None:
        while True:
            self.remote[host] = fetch_remote(host)
            time.sleep(3)

    def refresh_list(self) -> None:
        now = time.time()
        self.groups = scan(
            show_all=self.show_all,
            query=self.query_text,
            live_only=self.live_only,
            remote=dict(self.remote),
            earlier=self.earlier,
            seen=seen(),
        )
        # a limit that fills before it resets asks to slow down: a row above the sessions
        notices = []
        warn = self.theme_variables.get("warning", "yellow").removeprefix("ansi_")
        reported, limits = plan_limits(now) or (now, {})
        for key, limit in limits.items():
            if full := fills(key, limit, reported, now):
                label = f"{RATE_LIMITS.get(key, key.replace('_', ' '))} limit"
                when = datetime.fromtimestamp(full).astimezone()
                pace = f"  {limit['used_percentage']:.0f}%, full {when:%a %-d %H:%M} at this pace"
                notices.append(Text.assemble(("▲ ", warn), (label, "bold"), (pace, warn)))
        self.sessions.fill(self.groups, notices)
        live = self.groups[0].info
        counts = " · ".join(f"{n} {word}" for word, n in live["asks"].items())
        nothing = "nothing asks" if live["total"] else "no live sessions"
        self.sub_title = safe(counts).plain or nothing
        more = (("finished", self.show_all), ("earlier", self.earlier))
        title = "sessions" + "".join(f" +{word}" for word, on in more if on)
        # setting a title draws the whole panel again, changed or not
        if self.sessions.border_title != title:
            self.sessions.border_title = title
        current = self.viewer.item
        if current:
            match = next((i for i in walk(self.groups) if i.key == current.key), None)
            if match:
                self.viewer.update_item(match)
        self.refresh_footer()
        self.update_usage()

    def looked_at(self, session: Item | None) -> None:
        """The owner looked at a session: its turn, or its close, asks nothing until it changes."""
        if session and session.kind == "session":
            look(session.info["sid"], self.groups[0].info["sids"])
            self.refresh_list()

    def notify(self, message: str, **options: object) -> None:
        """Every notice as plain text: a path or an error in it is neither markup nor an escape."""
        super().notify(safe(str(message)).plain, **{**options, "markup": False})

    def show(self, item: Item | None, delay: float) -> None:
        viewer = self.viewer
        current = viewer.item
        if item is None or self.live_only:
            return
        # also when the cursor is back on the row shown: the row it passed must not open
        if self._pending:
            self._pending.stop()
        if current and current.key == item.key:
            return
        # now, while the cursor is on it: by the time the timer fires it may have moved on
        session = self.cursor_session()
        if delay:
            # the viewer's timer: a callback still queued when the app exits closes with it
            self._pending = viewer.set_timer(delay, lambda: viewer.open(item, session))
        else:
            viewer.open(item, session)

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option_list is not self.sessions:
            return
        # debounce, so holding j does not parse every transcript on the way
        self.show(self.sessions.items.get(event.option.id), 0.12)
        self.refresh_footer()
        self.update_usage()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list is not self.sessions:
            return
        event.stop()
        if self.live_only:
            self.action_terminal()
        else:
            item = self.sessions.items.get(event.option.id)
            self.show(item, 0)
            self.looked_at(item)

    def action_fullscreen(self) -> None:
        if self.screen.maximized:
            self.screen.minimize()
            self.sessions.focus()
        else:
            self.screen.maximize(self.viewer, container=False)
            self.viewer.pane.focus()
            self.looked_at(self.viewer.item)

    @property
    def opened(self) -> bool:
        """Whether something is open that was not there at the start: q closes it first."""
        over = self.screen.maximized or self.screen.query("HelpPanel")
        return bool(over) or not self.viewer.feed.display

    def action_close(self) -> None:
        """q as in nvim's man pages: it closes what was opened, the innermost first, or quits."""
        if not self.opened:
            self.exit()
        elif self.focused is self.sessions and not self.screen.query("HelpPanel"):
            self.viewer.set_mode(self.viewer.mode)
        else:
            self.action_leave()

    def action_leave(self) -> None:
        if isinstance(self.screen, ModalScreen):
            # this binding has priority, so the palette or a preview would never see its own Esc
            raise SkipAction
        if self.screen.query("HelpPanel"):
            self.action_hide_help_panel()
            return
        if self.focused is self.viewer.query_one("#search"):
            if isinstance(page := self.viewer.pane, Page):
                page.find("")
            self.viewer.pane.focus()
            return
        memory = self.viewer.memory
        if memory.has_focus_within or self.viewer.query_one("#entry").has_focus:
            # one step back: from a memory to the list, from there or an entry to the transcript
            if memory.display and memory.reading:
                memory.read("")
            else:
                self.viewer.set_mode(self.viewer.mode)
            return
        if self.screen.maximized:
            self.screen.minimize()
        elif self.query_text or self.focused is self.filter:
            self.filter.value = ""
            self.filter.remove_class("active")
        self.sessions.focus()

    @property
    def filter(self) -> Input:
        return self.query_one("#filter", Input)

    def action_filter(self) -> None:
        self.screen.minimize()
        self.filter.add_class("active")
        self.filter.focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        self.query_text = event.value
        self.refresh_list()

    def on_input_submitted(self) -> None:
        self.sessions.focus()

    def cursor_session(self) -> Item | None:
        """The session of the row under the cursor: itself, or the one it runs under."""
        rows = self.sessions
        return rows.items.get(rows.session_of[item.key]) if (item := rows.cursor) else None

    def open_window(self, cwd: str, claude: list[str], title: str = "") -> bool:
        """Runs a claude command in a new window of tmux or Ghostty; a notice says why it didn't."""
        if not (os.environ.get("TMUX") or shutil.which("ghostty")):
            self.notify("a new window needs tmux or ghostty", severity="warning")
            return False
        # a new window gets the environment of tmux or ghostty, not this one
        if config := os.environ.get("CLAUDE_CONFIG_DIR"):
            claude = ["env", f"CLAUDE_CONFIG_DIR={config}", *claude]
        if os.environ.get("TMUX"):
            # a window of it, which works over ssh too
            window = ["tmux", "new-window", "-c", cwd, *claude]
        elif sys.platform == "darwin":
            path = f"PATH={os.environ.get('PATH', '')}"
            window = ["osascript", "-e", GHOSTTY_WINDOW, cwd, shlex.join(claude), path]
        else:
            titled = [f"--title={title}"] if title else []
            window = [
                "ghostty",
                "+new-window",
                f"--working-directory={cwd}",
                *titled,
                "-e",
                *claude,
            ]
        done = subprocess.run(window, capture_output=True, check=False, text=True)  # noqa: S603
        if done.returncode:
            error = done.stderr.strip() or f"{window[0]} opened no window"
            self.notify(error, severity="error")
        return not done.returncode

    def action_resume(self, where: str = "here") -> None:
        item = self.cursor_session()
        if item is None:
            return
        info = item.info
        cwd = info.get("cwd", "")
        if info.get("live"):
            self.notify("that session is still running", severity="warning")
        elif not cwd:
            self.notify("no working directory recorded for it", severity="error")
        elif not Path(cwd).is_dir():
            self.notify(f"{tilde(cwd)} no longer exists", severity="error")
        elif where == "here":
            self.looked_at(item)
            self.exit((cwd, info["sid"]))
        else:
            title = clip(safe(info["title"]).plain, 40)
            if where == "fresh":
                args = ["--name", f"{title} (fresh)", briefing(item)]
            else:
                args = ["--resume", info["sid"]]
            if self.open_window(cwd, ["claude", *args]):
                self.notify(
                    f"starting {title} fresh in a new window"
                    if where == "fresh"
                    else f"resuming {title} in a new window"
                )
                self.looked_at(item)

    def action_terminal(self) -> None:  # noqa: C901, PLR0912, PLR0915
        item = self.cursor_session()
        if item is None:
            return
        info = item.info
        job, terminal = info.get("job"), info.get("terminal") or info["sid"]
        here = info.get("live") and not info.get("host")
        tty = pane = wid = gone = ""
        mac = sys.platform == "darwin" and shutil.which("ghostty")
        if here and (os.environ.get("TMUX") or mac):
            # the terminal the session's process sits on; ? or ?? when it has none
            ps = ["ps", "-o", "tty=,args=", "-p", str(info.get("pid"))]
            shows = ""
            if job:
                # a job's process sits on no window's terminal: its `claude attach` does
                ps, shows = ["ps", "-axo", "tty=,args="], rf".*\bclaude attach {re.escape(job)}$"
            listed = subprocess.run(ps, capture_output=True, check=False, text=True).stdout  # noqa: S603
            tty = found[1] if (found := re.search(rf"^\s*(\w\S*)\s{shows}", listed, re.M)) else ""
        if os.environ.get("TMUX") and tty:
            ls = ["tmux", "list-panes", "-a", "-F", "#{pane_tty} #{pane_id}"]
            panes = subprocess.run(ls, capture_output=True, check=False, text=True).stdout  # noqa: S603
            pane = dict(p.split() for p in panes.splitlines()).get(f"/dev/{tty}", "")
        # notify.sh records the niri window each session was last prompted from
        record = RUNTIME / f"claude-window-{terminal}"
        # a job's own record may name the window it was forked in: the title o gave its window tells
        titled = f" · {job}" if job and terminal == info["sid"] else ""
        if here and not pane and os.environ.get("NIRI_SOCKET") and (titled or record.exists()):
            out = subprocess.run(
                ["niri", "msg", "--json", "windows"],  # noqa: S607
                capture_output=True,
                check=False,
                text=True,
            )
            # a niri that fails lists nothing
            for w in json.loads(out.stdout or "[]"):
                if (
                    (w["title"] or "").endswith(titled)
                    if titled
                    else w["id"] == int(record.read_text())
                ):
                    wid = str(w["id"])
            gone = "niri did not answer" if out.returncode else "its window was closed"
        if not info.get("live"):
            self.notify("that session is not running", severity="warning")
        elif host := info.get("host"):
            self.notify(f"that session runs on {host}", severity="warning")
        elif pane:
            go = ["tmux", "switch-client", "-t", pane]
            done = subprocess.run(go, capture_output=True, check=False, text=True)  # noqa: S603
            if done.returncode:
                self.notify(done.stderr.strip() or "tmux did not switch", severity="error")
            else:
                self.looked_at(item)
        elif mac and tty.startswith("tty"):
            go = ["osascript", "-e", GHOSTTY_FOCUS, f"/dev/{tty}"]
            done = subprocess.run(go, capture_output=True, check=False, text=True)  # noqa: S603
            if done.returncode:
                self.notify("no Ghostty window shows that session", severity="warning")
            else:
                self.looked_at(item)
        elif wid:
            subprocess.run(  # noqa: S603
                ["niri", "msg", "action", "focus-window", "--id", wid],  # noqa: S607
                check=False,
            )
            self.looked_at(item)
        elif job:
            # a second attach only mirrors the first, so one that was not found does no harm
            title = clip(safe(info["title"]).plain, 40)
            cwd = info["cwd"] if Path(info["cwd"]).is_dir() else str(Path.home())
            if self.open_window(cwd, ["claude", "attach", job], f"{title} · {job}"):
                self.notify(f"attached to {title} in a new window")
                self.looked_at(item)
        else:
            self.notify(gone or "no window or tmux pane found for that session", severity="warning")

    def action_keys(self) -> None:
        if self.screen.query("HelpPanel"):
            self.action_hide_help_panel()
        else:
            self.action_show_help_panel()

    def action_copy_path(self) -> None:
        if item := self.cursor_session():
            self.copy_to_clipboard(str(item.path))
            self.notify(f"copied {tilde(str(item.path))}")

    def action_preview_briefing(self) -> None:
        item = self.cursor_session()
        if item is None or not item.info.get("cwd") or not item.path.is_file():
            self.notify("no transcript here to brief from", severity="warning")
        else:
            self.push_screen(Preview("what Start fresh would send", briefing(item)))

    def cursor_transcript(self) -> Path | None:
        """The transcript of the row under the cursor, when it has one on this machine."""
        item = self.sessions.cursor
        kinds = ("session", "subagent", "agent")
        return item.path if item and item.kind in kinds and item.path.is_file() else None

    def action_pager(self) -> None:
        path = self.cursor_transcript()
        # -+F: a LESS that leaves when the text fits one screen would flash it by
        pager = shlex.split(os.environ.get("PAGER", "")) or ["less", "-R", "-+F"]
        if path is None:
            self.notify("no transcript here to read in a pager", severity="warning")
        elif not shutil.which(pager[0]):
            self.notify(f"{pager[0]}, the pager, is not installed", severity="error")
        else:
            asked = signal.getsignal(signal.SIGINT)
            try:
                # quitting the pager before it has read everything closes the pipe
                with (
                    self.suspend(),
                    contextlib.suppress(BrokenPipeError),
                    subprocess.Popen(pager, stdin=subprocess.PIPE, text=True) as reader,  # noqa: S603
                ):
                    # Ctrl-C in the pager reaches cctop too, which would quit once back
                    signal.signal(signal.SIGINT, signal.SIG_IGN)
                    for text in transcript_text(path, color=True):
                        reader.stdin.write(text)
            except SuspendNotSupported:
                self.notify("this terminal cannot be handed to a pager", severity="warning")
            finally:
                signal.signal(signal.SIGINT, asked)

    def action_follow(self) -> None:
        # not behind another view, where the change would not show
        if self.viewer.feed.display:
            self.viewer.feed.follow = not self.viewer.feed.follow

    def action_mode(self, mode: str | None = None) -> None:
        viewer = self.viewer
        if mode == "memory" and self.live_only:
            return  # no transcript panel shows there, and a hidden list would take the keys
        if mode == "memory" and viewer.memory.display:
            mode = None
        # m steps to the next mode; from the memory view m and 5 go back to the transcript's own
        step = 0 if viewer.memory.display else 1
        viewer.set_mode(mode or MODES[(MODES.index(viewer.mode) + step) % len(MODES)])
        remember("mode", viewer.mode)

    def action_usage(self) -> None:
        usage = self.query_one(Usage)
        usage.display = not usage.display
        remember("usage", "shown" if usage.display else "hidden")
        self.update_usage()

    def update_usage(self) -> None:
        live = [i for i in walk(self.groups[:1]) if i.kind == "session"]
        item = self.sessions.cursor
        # a subagent's row shows its own use; a workflow's or a shell's, its session's
        own = item and item.kind in ("subagent", "agent")
        self.query_one(Usage).update_for(item if own else self.cursor_session(), live)

    def action_all(self) -> None:
        self.show_all = not self.show_all
        self.notify("showing finished work" if self.show_all else "hiding finished work")
        self.refresh_list()

    def action_earlier(self) -> None:
        if not self.live_only:
            self.earlier = not self.earlier
            self.notify("showing other days" if self.earlier else "hiding other days")
            self.refresh_list()

    def action_page(self, direction: str) -> None:
        pane = self.viewer.pane
        pane.action_page_down() if direction == "down" else pane.action_page_up()

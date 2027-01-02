from rich.cells import cell_len
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual._widget_navigation import find_next_enabled_no_wrap
from textual.binding import Binding
from textual.content import Content
from textual.events import Click
from textual.geometry import Region
from textual.message import Message
from textual.reactive import reactive
from textual.strip import Strip
from textual.visual import Visual
from textual.widgets.option_list import Option

from .pages import Rows
from .render import WHERE_MAX, card, row, where
from .sessions import Item, walk


class Row(Visual):
    """What one row draws: it knows its height without being drawn, and never wraps."""

    def __init__(self, *lines: Text) -> None:
        self.lines = lines

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Row) and self.lines == other.lines

    __hash__ = object.__hash__

    def get_optimal_width(self, rules: object, container_width: int) -> int:
        return container_width

    def get_height(self, rules: object, width: int) -> int:
        return len(self.lines)

    def render_strips(
        self, width: int, height: int | None, style: object, options: object
    ) -> list[Strip]:
        strips = []
        for line in self.lines:
            fitted = line.copy()
            fitted.truncate(width, overflow="ellipsis", pad=True)
            strips += Content.from_rich_text(fitted).render_strips(width, 1, style, options)
        return strips


def above(items: list[Item], key: str) -> list[Item] | None:
    """The rows a row is listed under, outermost first; None when it is not in them."""
    for item in items:
        if item.key == key:
            return []
        if (path := above(item.children, key)) is not None:
            return [item, *path]
    return None


class Entered(Message):
    """The owner goes into the panel of the session under the cursor."""


class SessionList(Rows):
    """The sessions as rows, a live one as a two-line card."""

    # it reaches into OptionList's private names: check it again before changing Textual's pin
    BINDINGS = [
        Binding("space", "fold", "Fold", show=False),
        Binding("enter", "enter", "Open", tooltip="go into the selected session's panel"),
    ]
    # not the whole panel on each move: the watchers redraw the rows it touches
    highlighted = reactive(None, repaint=False)
    _mouse_hovering_over = reactive(None, repaint=False)
    lit = False  # blocked sessions blink

    def __init__(self, *, flat: bool) -> None:
        super().__init__()
        self.flat = flat  # everything open, nothing folds
        self.groups: list[Item] = []
        self.notices: list[Text] = []
        # the item behind each row, and the session each row is under
        self.items: dict[str, Item] = {}
        self.session_of: dict[str, str] = {}
        # the rows the owner folded or opened; the others keep their own default
        self.opened: dict[str, bool] = {}
        self.blinking: frozenset[str] = frozenset()
        self.start = ""  # the row the cursor opens on, once there are rows

    def on_mount(self) -> None:
        self.set_interval(0.5, self.blink)

    def on_resize(self) -> None:
        self.draw()

    @property
    def cursor(self) -> Item | None:
        option = self.highlighted_option
        return self.items.get(option.id) if option else None

    def go(self, key: str) -> bool:
        """Puts the cursor on a row, when it is listed."""
        at = next((n for n, option in enumerate(self.options) if option.id == key), None)
        if at is not None:
            self.highlighted = at
        return at is not None

    def step(self, direction: int) -> None:
        # nvim's j and k stop at the ends; OptionList's go around
        at = find_next_enabled_no_wrap(self.options, anchor=self.highlighted, direction=direction)
        if at is not None:
            self.highlighted = at

    def action_cursor_down(self) -> None:
        self.step(1)

    def action_cursor_up(self) -> None:
        self.step(-1)

    def action_enter(self) -> None:
        self.action_select()
        self.post_message(Entered())

    def on_click(self, event: Click) -> None:
        # the second counts for the row of the first, which moves once it is seen
        if event.chain > 1:
            event.prevent_default()
            self.post_message(Entered())

    def action_fold(self) -> None:
        item = self.cursor
        if item and item.children and not self.flat:
            self.opened[item.key] = not self.opened.get(item.key, item.expand)
            self.draw()

    def fill(self, groups: list[Item], notices: list[Text]) -> None:
        self.groups, self.notices = groups, notices
        self.draw()

    def draw(self) -> None:  # noqa: C901, PLR0912, PLR0915
        """Its rows from the groups, for the width it has; none before the first layout."""
        room = self.scrollable_content_region.width - 2  # a row's padding
        if room <= 0:
            return
        theme = self.app.theme_variables
        cursor = self.cursor
        # its row went under a session that lists folded: opened, so the cursor stays on it
        for up in (cursor and above(self.groups, cursor.key)) or []:
            if up.kind != "group" and not self.opened.get(up.key, up.expand):
                self.opened[up.key] = True
        rows = [(f"N:{n}", Row(notice), True) for n, notice in enumerate(self.notices)]
        items: dict[str, Item] = {}
        session_of: dict[str, str] = {}
        live = [s for s in walk(self.groups) if s.info.get("live")]
        where_w = min(WHERE_MAX, max((cell_len(where(s.info)) for s in live), default=0))

        def add(item: Item, session: str, lead: str = "", rest: str = "") -> None:
            """A row and those under it: lead is the guide on its first line, rest on the others."""
            pad = len(lead)
            shut = not self.flat and not self.opened.get(item.key, item.expand)
            under = () if shut else item.children
            hidden = len(item.children) if shut else 0
            if item.info.get("live"):
                one, two = card(item, room - pad, where_w, theme, hidden)
                # the guide takes the two columns a card's second line leaves blank
                two = Text.assemble((rest + ("│ " if under else "  "), "dim"), two[2:])
                lines = (Text.assemble((lead, "dim"), one), two)
            else:
                lines = (Text.assemble((lead, "dim"), row(item, room - pad, pad, theme, hidden)),)
            rows.append((item.key, Row(*lines), False))
            items[item.key], session_of[item.key] = item, session
            for child in under:
                turn, down = ("└ ", "  ") if child is under[-1] else ("├ ", "│ ")
                own = child.key if child.kind == "session" else session
                add(child, own, rest + turn, rest + down)

        for group in self.groups:
            rows.append((group.key, Row(row(group, room, 0, theme)), True))
            for session in group.children:
                add(session, session.key)
        was, self.items, self.session_of = self.session_of, items, session_of
        self.blinking = frozenset(key for key, item in items.items() if item.info.get("blink"))
        old = [o.id for o in self.options]
        if [key for key, _, _ in rows] == old:
            changed = [n for n, (_, drawn, _) in enumerate(rows) if drawn != self.options[n].prompt]
            if all(len(rows[n][1].lines) == self._heights[n] for n in changed):
                # the same rows at the same heights: only the changed ones are drawn again
                for n in changed:
                    option = self.options[n]
                    option._set_prompt(rows[n][1])
                    for cached in [k for k in self._option_render_cache.keys() if k[0] is option]:  # noqa: SIM118
                        self._option_render_cache.discard(cached)
                    self.refresh_row(n)
                return
        # rows came or went: all are built again, and one row keeps its screen line
        top, height = round(self.scroll_y), self.scrollable_content_region.height
        line = {key: self._index_to_line[n] for n, key in enumerate(old)}
        new = {key: n for n, (key, _, _) in enumerate(rows)}
        on = old[self.highlighted] if self.highlighted is not None else None
        shows = on in new and top <= line[on] < top + height
        # the row that holds still: the cursor's when it shows, else the first one showing
        anchor = on if shows else next((k for k in old if line[k] >= top and k in new), None)
        held = line[anchor] - top if anchor else 0
        self.set_options(Option(drawn, id=key, disabled=off) for key, drawn, off in rows)
        if on in new:
            self.highlighted = new[on]
        elif was.get(on) in new:
            self.highlighted = new[was[on]]  # its row left: the session it was under
        elif on is not None and rows:
            self.highlighted = min(old.index(on), len(rows) - 1)
            if self.options[self.highlighted].disabled:
                self.step(1)
        if anchor:
            to = self._index_to_line[new[anchor]] - held
            self.scroll_to(y=to, animate=False, immediate=True, force=True)
        if self.highlighted is None and not self.go(self.start):
            self.action_first()

    def refresh_row(self, index: int | None) -> None:
        if index is not None and index in self._index_to_line:
            y = self._index_to_line[index] - round(self.scroll_y)
            self.refresh(Region(0, y, self.size.width, self._heights[index]))

    def watch_highlighted(self, old: int | None, new: int | None) -> None:
        self.refresh_row(old)
        self.refresh_row(new)
        super().watch_highlighted(new)
        if self.is_mounted and new is not None and all(o.disabled for o in self.options[:new]):
            # back on the first row: what is above it shows too
            self.scroll_to(y=0, animate=False, immediate=True)

    def watch__mouse_hovering_over(self, old: int | None, new: int | None) -> None:
        self.refresh_row(old)
        self.refresh_row(new)

    def blink(self) -> None:
        self.lit = not self.lit
        for n, option in enumerate(self.options):
            if option.id in self.blinking:
                self.refresh_row(n)

    def render_line(self, y: int) -> Strip:
        strip = super().render_line(y)
        at = self.scroll_offset.y + y
        if at >= len(self._lines):
            return strip
        index, offset = self._lines[at]
        if index == self.highlighted:
            # one color across the cursor's row: a state's own would not read on its fill
            over = self.get_visual_style(
                "option-list--option", "option-list--option-highlighted"
            ).rich_style
            cells = [Segment(text, style + over if style else over) for text, style, _ in strip]
            strip = Strip(cells, strip.cell_length)
        # after the cache: a blink redraws a card's first line and measures nothing
        if self.lit and offset == 0 and self.options[index].id in self.blinking:
            strip = strip.apply_style(Style(reverse=True))
        return strip

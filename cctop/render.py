import re
from collections.abc import Iterator
from datetime import datetime
import io
import json
import os
from pathlib import Path

from rich.cells import cell_len
from rich.console import Console, RenderableType
from rich.markdown import Markdown
from rich.padding import Padding
from rich.style import Style
from rich.styled import Styled
from rich.table import Table
from rich.text import Text

from .config import CLAUDE_DIR
from .records import (
    ODD,
    WANTED,
    age,
    blocks,
    clip,
    entry_key,
    is_prompt,
    kilo,
    result_text,
    tag,
    tilde,
)
from .sessions import Item


INLINE_MAX = 60
STATE_STYLE = {"running": "yellow", "done": "green", "silent": "dim"}


# every control character but tab and newline, and the carriage return, which Text drops
# half an emoji, which no output can encode, counts as one too
CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]")


def safe(text: str, style: str = "") -> Text:
    """Text read from a transcript, a record or a shell, to draw: colors stay, nothing else acts."""
    if not CONTROLS.search(text):
        return Text(text, style)
    # from_ansi keeps only what follows a line's last carriage return, which would hide the rest
    text = text.replace("\r", "")
    # an OSC writes the clipboard or the title, or hides where a link goes: it stays in sight
    out = Text.from_ansi(text.replace("\x1b]", "␛]"), style=style)
    # text made invisible is shown like the rest
    out.spans = [
        span
        for span in out.spans
        if not isinstance(st := span.style, Style)
        or not (st.conceal or (st.color and st.color == st.bgcolor))
    ]
    # what the decoder did not take for a sequence would reach the terminal as it is
    out.plain = CONTROLS.sub(lambda m: chr(0x2400 + ord(m[0])) if m[0] < " " else "�", out.plain)
    return out


def hms(ts: str | None) -> str:
    if not ts:
        return "        "
    try:
        return datetime.fromisoformat(ts).astimezone().strftime("%H:%M:%S")
    except ValueError:
        return ts[11:19]
    except TypeError:
        return "        "


# a file of Claude's memory for a project: its index, or one memory
MEMORY = re.compile(re.escape(str(CLAUDE_DIR / "projects")) + r"/[^/]+/memory/(.+)")


def tool_arg(name: str, i: dict) -> str:  # noqa: PLR0911
    match name:
        case "Bash":
            return i.get("command", "")
        case "Read" | "Edit" | "Write" | "NotebookEdit":
            path = i.get("file_path") or i.get("notebook_path") or ""
            if m := MEMORY.fullmatch(path):
                return "memory index" if m[1] == "MEMORY.md" else f"memory {m[1]}"
            return tilde(path)
        case "Grep" | "Glob":
            where = f"  in {tilde(i['path'])}" if i.get("path") else ""
            return f"{i.get('pattern', '')}{where}"
        case "WebFetch":
            return i.get("url", "")
        case "WebSearch":
            return i.get("query", "")
        case "Agent" | "Task":
            return i.get("description", "")
        case "Skill":
            return i.get("skill", "")
        case "Workflow":
            m = re.search(r"name:\s*['\"]([^'\"]+)", i.get("script") or "")
            return i.get("name") or (m and m.group(1)) or i.get("scriptPath") or ""
        case _:
            return " ".join(f"{k}={clip(v, 60)}" for k, v in i.items())


def line(ts: str, glyph: str, style: str, body: RenderableType = "", body_style: str = "") -> Table:
    # a grid, so wrapped lines keep a hanging indent under the timestamp gutter
    grid = Table.grid(padding=(0, 1), expand=True)
    grid.add_column(width=8, style="dim")
    grid.add_column(width=1)
    grid.add_column(ratio=1)
    body = safe(body, body_style) if isinstance(body, str) else body
    grid.add_row(safe(ts), Text(glyph, style), body)
    return grid


def user_text(  # noqa: C901
    rec: dict, ts: str, text: str, *, chatter: bool, whole: bool
) -> Iterator[RenderableType]:
    s = text.strip()
    if s.startswith(("<system-reminder>", "<local-command-caveat>")):
        return
    if (cmd := tag(s, "command-name")) is not None:
        yield line(ts, "❯", "bold magenta", f"{cmd} {tag(s, 'command-args') or ''}", "magenta")
    elif (cmd := tag(s, "bash-input")) is not None:
        yield line(ts, "!", "bold magenta", cmd, "magenta")
    elif s.startswith("[Request interrupted"):
        yield line(ts, "✗", "red", s, "red")
    elif not chatter:
        if is_prompt(rec, s):
            yield line(ts, "❯", "bold cyan", s, "cyan")
    elif rec.get("isCompactSummary"):
        yield line(ts, "⚑", "blue", s if whole else clip(s, 2000), "dim")
    elif "<bash-stdout>" in s or "<local-command-stdout>" in s:
        out = tag(s, "local-command-stdout") or tag(s, "bash-stdout") or ""
        err = tag(s, "bash-stderr") or ""
        if out.strip():
            yield line("", "↳", "dim", out if whole else excerpt(out, 8), "dim")
        if err.strip():
            yield line("", "↳", "red", err if whole else excerpt(err, 8), "red")
    elif "<task-notification>" in s:
        summary = tag(s, "summary") or tag(s, "status") or "task notification"
        yield line(ts, "⚑", "blue", s if whole else clip(summary, 300), "dim")
    else:
        yield line(ts, "❯", "bold cyan", s if whole else clip(s, 2000), "cyan")


MODES = ("full", "compact", "chat", "prompts")


def excerpt(value: object, lines: int, chars: int = 2000) -> str:
    rows = str(value).strip().splitlines()
    out = "\n".join(rows[:lines])[:chars]
    more = len(rows) - lines
    return out + (f"\n… {more} more lines" if more > 0 else "")


def render_block(rec: dict, b: dict, mode: str) -> Iterator[RenderableType]:  # noqa: C901, PLR0912
    role = rec.get("type")
    if rec.get("isMeta") or role not in ("user", "assistant"):
        return
    whole = mode == "whole"  # full with nothing cut, for a pipe or a pager
    full = whole or mode == "full"
    tools = full or mode == "compact"
    ts = hms(rec.get("timestamp"))
    match role, b.get("type"):
        case "user", "text":
            yield from user_text(rec, ts, b.get("text", ""), chatter=tools, whole=whole)
        case "user", "image":
            yield line(ts, "❯", "bold cyan", "[image]", "cyan")
        case "user", "tool_result" if b.get("is_error"):
            body = result_text(b.get("content"))
            if not whole:
                body = excerpt(body, 8) if full else clip(body, 160)
            yield line("", "✗", "red", body, "red")
        case "user", "tool_result" if full:
            body = result_text(b.get("content"))
            yield line("", "↳", "dim", body if whole else excerpt(body, 8), "dim")
        case "assistant", "text" if mode != "prompts" and b.get("text", "").strip():
            yield Text("")
            # without hyperlinks a link reads "its text (where it goes)"
            reply = Markdown(safe(b["text"]).plain, hyperlinks=False, code_theme="ansi_dark")
            yield line(ts, "◆", "bold magenta", reply)
            yield Text("")
        case "assistant", "thinking" if full and b.get("thinking", "").strip():
            thought = b["thinking"].strip()
            yield line(
                ts, "✻", "dim italic", thought if whole else excerpt(thought, 6), "dim italic"
            )
        case "assistant", "tool_use":
            name, i = b.get("name", "?"), b.get("input") or {}
            # a write to Claude's memory outlasts the session, so no mode hides it
            kept = name in ("Write", "Edit") and MEMORY.fullmatch(i.get("file_path") or "")
            if not (tools or kept):
                return
            arg = tool_arg(name, i)
            if not whole:
                arg = excerpt(arg, 12) if full else clip(arg, 300)
            # without its own colors: nothing in what ran can hide
            head = Text.assemble(safe(name, "bold yellow"), " ", safe(arg).plain)
            if not full:
                head.no_wrap, head.overflow = True, "ellipsis"
            yield line(ts, "⏺", "bold yellow", head)
            if whole and name != "Bash":
                # what an edit changed, what an agent was asked: under the call's text
                yield from render_value(i, 11)


def record_lines(rec: dict, mode: str, day: str) -> tuple[str, list[RenderableType]]:
    """A record's lines, under a divider when its day is not the day above, and that day."""
    lines = []
    try:
        for n, b in enumerate(blocks(rec)):
            mark = Style(meta={"entry": entry_key(rec, n, b)})
            # not the blank lines around a reply: they are no part of it
            lines += [Styled(r, mark) if r else r for r in render_block(rec, b, mode)]
    except ODD:
        lines.append(Text("(a record of a shape cctop does not know)", "dim"))
    try:
        its = f"{datetime.fromisoformat(rec.get('timestamp') or '').astimezone():%a %-d %b}"
    except ODD:
        its = day
    if not lines or its == day:
        return day, lines
    return its, [Text(f"── {its} ──", "dim"), *lines]


def transcript_text(path: Path, *, color: bool) -> Iterator[str]:
    """A whole transcript, no command or output cut, a record at a time, for a pipe or a pager."""
    # drawn into a string: Rich answers a closed pipe by silencing stdout and exiting
    console = Console(file=io.StringIO(), force_terminal=color)
    day = ""
    with path.open("rb") as f:
        for raw in f:
            if not WANTED.search(raw):
                continue
            try:
                rec = json.loads(raw)
            except ValueError:
                continue
            day, lines = record_lines(rec, "whole", day)
            with console.capture() as capture:
                for r in lines:
                    console.print(r)
            # plain text loses the spaces that fill each row to the width
            yield capture.get() if color else re.sub(r" +$", "", capture.get(), flags=re.MULTILINE)


def render_value(v: object, indent: int = 2) -> Iterator[RenderableType]:
    if isinstance(v, dict):
        for k, x in v.items():
            if isinstance(x, dict | list) or len(str(x)) > INLINE_MAX or "\n" in str(x):
                yield Padding(safe(str(k), "bold"), (0, 0, 0, indent))
                yield from render_value(x, indent + 2)
            else:
                pair = Text.assemble(safe(str(k), "bold"), "  ", safe(str(x)).plain)
                yield Padding(pair, (0, 0, 0, indent))
    elif isinstance(v, list):
        for x in v:
            if isinstance(x, dict | list):
                yield Padding(Text("•", "dim"), (0, 0, 0, indent))
                yield from render_value(x, indent + 2)
            else:
                yield Padding(Text.assemble(("• ", "dim"), safe(str(x)).plain), (0, 0, 0, indent))
    else:
        yield Padding(Text(safe(str(v)).plain), (0, 0, 0, indent))


WIDE_DIR_MAX = 32
NOTE_MIN = 20  # the narrowest last prompt worth a column
NAME_MIN = 12  # a name squeezed under this takes the room of a cell the row can do without


def fit(text: str, width: int) -> str:
    """Cut or padded to a width in cells: a wide character counts as the two it takes."""
    out = Text(text)
    out.truncate(width, overflow="ellipsis", pad=True)
    return out.plain


def row(  # noqa: C901, PLR0912, PLR0915
    item: Item, room: int, indent: int, theme: dict[str, str]
) -> Text:
    """Its row for the room it has: state and age stay whole, the name gives way.

    indent is how much deeper it starts than its group's top rows; theme resolves the colors.
    """
    # a title or a prompt is a record's text: cleaned before it is measured
    i = {k: safe(v).plain if isinstance(v, str) else v for k, v in item.info.items()}
    if item.kind == "group":
        title = (i["title"], "bold green" if i["title"] == "live" else "bold")
        label = Text.assemble(title, (f"  {i['count']}", "dim"))
        return label.append(*i["note"]) if label.cell_len + len(i["note"][0]) <= room else label
    state = (f"{i.get('state', ''):<8}", STATE_STYLE.get(i.get("state"), ""))
    stamp = i["since"] if i.get("live") else i.get("mtime")
    ago = age(stamp) if stamp else "-"
    when = (f"{ago:<5}", "dim")
    name_style, extra = "", []
    if item.kind == "workflow":
        lead, name_style, name_w = ("▸ ", "bold magenta"), "bold", 23
        cells = [state, (f"{i['progress']}  ", ""), when]
        extra = cells[1:2]
    elif item.kind == "agent":
        lead, name_w = ("", ""), 29
        cells = [(fit(clip(i["phase"], 10), 10) + " ", "dim"), state, when]
        extra = cells[:1]
    elif item.kind != "session":
        lead = ("◇ ", "cyan") if item.kind == "subagent" else ("$ ", "green")
        name_w, cells = 31, [state, when]
    else:
        longest, cwd = i["longest"], tilde(i.get("cwd", ""))
        if live := i.get("live"):
            # the theme's color for it; an ANSI theme's names are Rich's own behind a prefix
            color = theme.get(i["color"], i["color"]).removeprefix("ansi_")
            kind = "" if i["kind"] == "interactive" else i["kind"]
            lead, name_style, name_w, dir_w, gap = ("● ", color), "bold", 25, 0, 2
            cells = [(f"{i['attention']:<10}", color), (f"{kind:<4}", "dim"), when]
            extra = cells[1:2]
            waiting = i["waiting_for"]
            note, note_style = (waiting, color) if waiting else (i.get("lastPrompt", ""), "")
        else:
            lead, name_w, dir_w, gap, cells = ("○ ", "dim"), 35, 15, 1, [when]
            prompt = i.get("lastPrompt", "")
            note, note_style = ("" if prompt == i["title"] else prompt), ""
        narrow = dir_w
        spare = max(0, room + indent - 2 - name_w - dir_w - sum(len(t) for t, _ in cells))
        # spare room goes first to the whole name, then the folder, the prompt, model and context
        grow = min(spare, max(0, longest["name"] + 1 - name_w))
        # a nested row gives its extra indent back from its name, so the columns line up
        name_w, spare = name_w + grow - indent, spare - grow
        want = max(0, min(longest["dir"], WIDE_DIR_MAX) + gap - dir_w)
        if dir_w or min(spare, want) >= min(want, 12):
            grow = min(spare, want)
            dir_w, spare = dir_w + grow, spare - grow
        usage_w = longest["usage"] + 2 if spare >= longest["usage"] + 2 + NOTE_MIN else 0
        spare -= usage_w
        fits = dir_w - gap
        # a column that never grew shows the folder's own name
        if dir_w == narrow:
            folder = clip(Path(cwd).name, fits)
        else:
            folder = cwd if len(cwd) <= fits else "…" + cwd[len(cwd) - fits + 1 :]
        folder = (fit(fit(folder, fits), dir_w), "dim")
        if live:
            cells += [folder] if dir_w else []
        else:
            cells.insert(0, folder)
            extra = [folder]
        if usage_w:
            cells.append((f"{i['usage']:<{usage_w}}", "dim"))
        if note and spare >= (8 if note_style else NOTE_MIN):
            cells.append((fit(clip(note, spare), spare).rstrip(), note_style))
    if cells[-1] is when:
        cells[-1] = (f"{ago:<4}", "dim")
    left = room - len(lead[0]) - sum(cell_len(t) for t, _ in cells)
    for cell in extra:
        if left < NAME_MIN:
            cells.remove(cell)
            left += cell_len(cell[0])
    name_w = max(2, min(name_w, left))
    name = (fit(clip(i["title"], name_w - 1), name_w - 1), name_style)
    return Text.assemble(lead, name, " ", *cells)


# a shell's output is re-read whole on each write, so only its tail
OUTPUT_TAIL = 64_000


def output_tail(path: Path) -> Text:
    try:
        with path.open("rb") as f:
            size = f.seek(0, os.SEEK_END)
            f.seek(max(size - OUTPUT_TAIL, 0))
            data = f.read()
    except OSError:
        return Text("its output file is gone", "dim")
    if not data:
        return Text("no output yet", "dim")
    if size > OUTPUT_TAIL:
        data = data[data.find(b"\n") + 1 :]  # from the first whole line
    # a carriage return rewinds the line, so a progress bar shows its last state only
    text = safe(re.sub(r"[^\n]*\r(?=[^\r\n])", "", data.decode(errors="replace")))
    if size > OUTPUT_TAIL:
        note = f"… {kilo(size - len(data))}B before this, all in {path}\n"
        text = Text.assemble((note, "dim"), text)
    return text


def grid(rows: list[tuple[str, Text]], width: int) -> Table:
    """A dim label column and a value column that wraps under itself."""
    table = Table.grid(padding=(0, 2))
    table.add_column(style="dim", width=width)
    table.add_column(overflow="fold", ratio=1)
    for label, value in rows:
        table.add_row(label, value)
    return table

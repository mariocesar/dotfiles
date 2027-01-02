"""What fills a session's context: its last request, rebuilt from Claude Code's record of it."""

import re
from collections import Counter
from collections.abc import Iterator
from datetime import datetime
import hashlib
from itertools import groupby
import json
from pathlib import Path

from rich.console import Group
from rich.table import Table
from rich.text import Text

from .config import CLAUDE_DIR
from .records import (
    ODD,
    WANTED,
    blocks,
    context_tokens,
    kilo,
    read_json,
    result_text,
    tilde,
)
from .render import safe, tool_arg
from .search import REF, one_line
from .sessions import STATUS


# how each thing Claude Code adds to the conversation begins
ADDED = {
    "Codebase and user instructions": "instructions",
    "Contents of ": "instructions",
    "Auto-memory is shown": "memory",
    "The following skills": "skills",
    "Base directory for this skill": "skills",
    "# MCP Server Instructions": "MCP instructions",
    "The following deferred tools": "tools to load",
    "The following tools just": "tools to load",
    "Available agent types": "agent types",
    "This session is being continued": "summary",
    "Another Claude session": "other agents",
    "[SYSTEM NOTIFICATION": "other agents",
    "# Environment": "reminders",
}
HEADING = re.compile("^(?=" + "|".join(map(re.escape, ADDED)) + ")", re.MULTILINE)
IMAGE = 6000  # an image's weight in characters, whatever its bytes

# what a session starts with, then its conversation: the color of each part
GIVEN = {
    "system prompt": "color(244)",
    "tools": "color(111)",
    "tools to load": "color(168)",
    "MCP instructions": "color(142)",
    "instructions": "color(130)",
    "memory": "color(37)",
    "skills": "color(177)",
    "agent types": "color(85)",
}
SAID = {
    "summary": "color(211)",
    "you": "color(255)",
    "replies": "color(28)",
    "thinking": "color(134)",
    "calls": "color(220)",
    "results": "color(208)",
    "other agents": "color(116)",
    "reminders": "color(32)",
}
# where the text of a part names each thing in it
NAMED = {
    "instructions": re.compile(r"^Contents of (/\S+)", re.MULTILINE),
    "memory": re.compile(r"^Contents of (/\S+)", re.MULTILINE),
    "skills": re.compile(r"^- ([\w:-]+)(?: \([\w-]+\))?: ", re.MULTILINE),
    "MCP instructions": re.compile(r"^## (.+)", re.MULTILINE),
}
LISTED = 6  # of each kind of thing a session starts with
LARGEST = 10


def digest(message: dict) -> str:
    """The name Claude Code gives a message in its record of a request."""
    text = json.dumps(message, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def key(block: dict) -> str:
    """What tells a block in a request and in the transcript that it is the same one."""
    ids = (block.get(k) for k in ("id", "tool_use_id", "signature", "text"))
    return next((str(i) for i in ids if i), "")


def parts(role: str, block: dict, calls: dict[str, dict]) -> Iterator[dict]:
    """A block of a message as what it is, which tool it is from, and its weight in characters."""
    kind, text = block.get("type"), block.get("text") or ""
    part = {"part": "reminders", "tool": "", "key": key(block), "text": text, "weight": len(text)}
    if kind == "tool_result":
        content = block.get("content")
        images = [b for b in content if b.get("type") == "image"] if type(content) is list else []
        text = result_text(content)
        part |= {"part": "results", "tool": calls.get(part["key"], {}).get("name", "?")}
        yield part | {"text": text, "weight": len(text) + IMAGE * len(images)}
    elif kind == "tool_use":
        asked = json.dumps(block.get("input"), ensure_ascii=False)
        yield part | {"part": "calls", "tool": block["name"], "text": asked, "weight": len(asked)}
    elif kind == "tool_addition":
        added = (block.get("tool") or {}).get("definition") or {}
        text = json.dumps(block, ensure_ascii=False)
        yield part | {
            "part": "tools",
            "tool": added.get("name", ""),
            "text": text,
            "weight": len(text),
        }
    elif kind == "image":
        yield part | {"part": "you", "text": "[image]", "weight": IMAGE}
    elif role == "assistant":
        yield part | {"part": "thinking" if "thinking" in str(kind) else "replies"}
    else:
        # Claude Code joins several things in one text of its own
        pieces = HEADING.split(text) if role == "system" else [text]
        for piece in filter(None, pieces):
            start = piece.removeprefix("<system-reminder>\n")
            own = role == "system" or start != piece
            what = next((v for k, v in ADDED.items() if start.startswith(k)), "")
            what = what or ("reminders" if own else "you")
            yield part | {"part": what, "text": piece, "weight": len(piece)}


def share(tokens: int, group: list[dict]) -> None:
    """Divide the tokens known for a group among its parts, by length."""
    whole = sum(p["weight"] for p in group) or 1
    for p in group:
        p["tokens"] = tokens * p["weight"] / whole


def contents(path: Path) -> tuple[list[dict], int, str]:  # noqa: C901, PLR0912, PLR0915
    """The parts of a session's context, their tokens, and when its last request was sent.

    A reply's record has the exact size of what it read and wrote, so what came between two
    replies is exact too. Only inside one such step is the split by length.
    """
    requests: dict[str, dict] = {}
    shapes: dict[str, dict] = {}
    stored: dict[str, bytes] = {}
    records: list[dict] = []
    for raw in path.read_bytes().splitlines():
        if raw.startswith(b'{"type":"api-request-blob"'):
            # most are of requests before the last: parsed when it names them
            stored[raw.partition(b'"hash":"')[2][:64].decode()] = raw
            continue
        if not raw.startswith(b'{"type":"api-request') and not WANTED.search(raw):
            continue
        try:
            rec = json.loads(raw)
            match rec["type"]:
                case "api-request":
                    requests[rec["id"]] = rec
                case "api-request-shape":
                    shapes[rec["shapeHash"]] = rec["shape"]
                case "user" | "assistant":
                    records.append(rec)
        except ODD:
            continue

    replies: dict[str, dict] = {}  # by message id: its blocks and its use
    reply_of: dict[str, str] = {}
    calls: dict[str, dict] = {}
    for rec in records:
        if rec["type"] == "assistant" and context_tokens(rec["message"].get("usage") or {}):
            reply = replies.setdefault(rec["message"]["id"], {"blocks": []})
            reply["blocks"] += blocks(rec)
            reply |= {"usage": rec["message"]["usage"], "at": rec.get("timestamp") or ""}
            for b in blocks(rec):
                reply_of[key(b)] = rec["message"]["id"]
                if b.get("type") == "tool_use":
                    calls[b["id"]] = b

    def spent(reply: dict) -> tuple[int, int]:
        """The context a reply read, and the context with the reply in it."""
        # an advisor's pass reads it all again, and the record's total adds them up
        passes = reply["usage"].get("iterations") or [reply["usage"]]
        own = [p for p in passes if p.get("type", "message") == "message"] or passes
        return context_tokens(own[0]), context_tokens(own[-1]) + (own[-1]["output_tokens"] or 0)

    # a request names the one it continues, how many of its messages it keeps, and the new ones
    chain = [requests[next(reversed(requests))]] if requests else []
    while chain and (before := requests.get(chain[-1].get("base") or "")):
        chain.append(before)
    names: list[str] = []
    ends: list[tuple[int, dict]] = []
    for request in reversed(chain):
        names = names[: request.get("keep") or 0] + request["tail"]
        ends = [e for e in ends if e[0] <= (request.get("keep") or 0)] + [(len(names), request)]

    sent = {name: json.loads(stored[name])["message"] for name in names if name in stored}
    # a message with no part of its own is one or more records as they are
    missing = {*names} - {*sent}
    runs = groupby(reversed(records), lambda r: (r["type"], r["message"].get("id")))
    for (role, _), run in runs if missing else ():
        said = [*run][::-1]
        tries = [r["message"]["content"] for r in said]
        for i in range(len(said)):
            tries += [
                [b for r in said[i:end] for b in blocks(r)] for end in range(i + 1, len(said) + 1)
            ]
        for content in tries:
            message = {"role": role, "content": content}
            if (name := digest(message)) in missing:
                sent[name] = message
                missing.remove(name)
        if not missing:
            break
    messages = [sent.get(name, {"role": "user", "content": []}) for name in names]

    def reply_at(n: int) -> dict | None:
        if n < len(messages):
            ids = (reply_of.get(key(b)) for b in blocks({"message": messages[n]}))
            return replies.get(next(filter(None, ids), ""))
        # the last one is in no request yet
        last = max(replies.values(), key=lambda r: r["at"], default=None)
        return last if last and last["at"] >= ends[-1][1]["timestamp"] else None

    def reply_parts(reply: dict, size: int) -> list[dict]:
        group = [p for b in reply["blocks"] for p in parts("assistant", b, calls)]
        # its text is seldom kept, but its size is
        thinking = [p for p in group if p["part"] == "thinking"]
        rest = [p for p in group if p["part"] != "thinking"]
        details = reply["usage"].get("output_tokens_details") or {}
        thought = min(details.get("thinking_tokens") or 0, size) if thinking else 0
        thought = thought if rest else size
        for p in thinking:
            p["tokens"] = thought / len(thinking)
        share(size - thought, rest)
        return group

    answered = [(n, request, reply) for n, request in ends if (reply := reply_at(n))]
    # other tools or another system prompt change the size of what was there: count from then
    while len(answered) > 1 and answered[0][1]["shapeHash"] != answered[-1][1]["shapeHash"]:
        answered.pop(0)
    if not answered:
        return [], 0, ""

    shape = shapes.get(answered[0][1]["shapeHash"]) or {}
    rest = []
    for block in shape.get("system") or []:
        rest += [p | {"part": "system prompt"} for p in parts("system", block, calls)]
    for tool in shape.get("tools") or []:
        text = json.dumps(tool, ensure_ascii=False)
        name = str(tool.get("name") or tool.get("type"))
        rest.append({"part": "tools", "tool": name, "key": "", "text": text, "weight": len(text)})
    found: list[dict] = []
    for n, message in enumerate(messages[: answered[0][0]]):
        if message["role"] == "assistant" and (reply := reply_at(n)):
            start, end = spent(reply)
            found += reply_parts(reply, end - start)
        else:
            rest += [
                p for b in blocks({"message": message}) for p in parts(message["role"], b, calls)
            ]
    share(max(0, spent(answered[0][2])[0] - round(sum(p["tokens"] for p in found))), rest)
    found += rest
    for (n, _, reply), after in zip(answered, [*answered[1:], None], strict=True):
        start, end = spent(reply)
        then = spent(after[2])[0] if after else end
        # a reply sent back smaller lost its thinking
        found += reply_parts(reply, max(0, min(end, then) - start))
        if after:
            new = [
                p
                for m in messages[n + 1 : after[0]]
                for b in blocks({"message": m})
                for p in parts(m["role"], b, calls)
            ]
            share(max(0, then - end), new)
            found += new
    # a call and its result share a key, and are records of different types
    where = {(r["type"], key(b)): r.get("uuid") or "" for r in records for b in blocks(r)}
    for p in found:
        by = "assistant" if p["part"] in ("calls", "replies", "thinking") else "user"
        p["uuid"] = where.get((by, p["key"]), "")
        p["input"] = (calls.get(p["key"]) or {}).get("input") or {}
    return found, spent(answered[-1][2])[1], answered[-1][1]["timestamp"]


def window(sid: str) -> int:
    """The size a session's context can reach, 0 when its status line has not said."""
    size = (read_json(STATUS / f"{sid}.json").get("context_window") or {}).get(
        "context_window_size"
    )
    limit = read_json(CLAUDE_DIR / "settings.json").get("autoCompactWindow")
    return min(size, limit) if size and isinstance(limit, int) else size or 0


def table(*widths: int) -> Table:
    """Columns of numbers, by width, and one of text that takes what is left."""
    grid = Table.grid(padding=(0, 1), expand=True)
    for width in widths:
        grid.add_column(width=width, justify="right", no_wrap=True)
    grid.add_column(ratio=1, no_wrap=True, overflow="ellipsis")
    return grid


def page(path: Path, *, squares: bool) -> Group | None:  # noqa: C901, PLR0912, PLR0915
    """A session's context to read: how full, of what, and the largest things in it."""
    found, total, at = contents(path)
    if not found:
        return None
    size = max(window(path.stem), total)
    sums = Counter()
    for p in found:
        sums[p["part"]] += p["tokens"]
    when = datetime.fromisoformat(at).astimezone()
    full = f" of {kilo(size)} tokens, {total / size:.0%}" if size > total else " tokens"
    # whole lines: a table would cut the numbers in a narrow panel
    legend = []
    for title, colors in (("at the start", GIVEN), ("the conversation", SAID)):
        held = sorted((p for p in colors if sums[p]), key=lambda p: -sums[p])
        tokens = sum(sums[p] for p in held)
        legend += [Text()] if legend else []
        legend.append(Text(f"{kilo(round(tokens)):>5} {tokens / size:4.0%} {title}", "bold"))
        for p in held:
            share_of = (f" {sums[p] / size:4.0%} ", "dim")
            legend.append(
                Text.assemble(f"{kilo(round(sums[p])):>5}", share_of, ("■ ", colors[p]), p)
            )
    if size > total:
        left = size - total
        legend.append(Text.assemble(f"{kilo(left):>5}", (f" {left / size:4.0%} □ ", "dim"), "free"))
    lines = Text("\n", no_wrap=True, overflow="ellipsis").join(legend)
    lines.no_wrap, lines.overflow = True, "ellipsis"
    top = Table.grid(padding=(0, 2))
    if squares:
        # one for each percent, by where each part ends, so that they add up
        cells, reached = Text(), 0.0
        for p, color in (GIVEN | SAID).items():
            drawn = round(100 * reached / size)
            reached += sums[p]
            cells.append("■" * (round(100 * reached / size) - drawn), color)
        cells.append("□" * (100 - len(cells)), "dim")
        rows = [cells[n : n + 10] for n in range(0, 100, 10)]
        squared = Text("\n").join(Text(" ").join(row[i] for i in range(10)) for row in rows)
        top.add_row(squared, lines)
    else:
        top.add_row(lines)
    shown = [
        Text.assemble((kilo(total), "bold"), full, (f"  at {when:%H:%M, %-d %b}", "dim")),
        "",
        top,
    ]

    tools: dict[str, Counter] = {}
    for p in found:
        if p["part"] in ("calls", "results"):
            # an MCP server's tools count as one
            name = p["tool"].split("__")[1] if p["tool"].startswith("mcp__") else p["tool"]
            uses = tools.setdefault(name, Counter())
            uses[p["part"]] += p["tokens"]
            uses["times"] += p["part"] == "calls"
    if tools:
        used = table(6, 6, 6)
        used.add_row(*(Text(t, "dim") for t in ("calls", "asked", "got", "")))
        for name, uses in sorted(tools.items(), key=lambda t: -t[1]["calls"] - t[1]["results"]):
            asked, got = (kilo(round(uses[k])) for k in ("calls", "results"))
            used.add_row(str(uses["times"]), asked, got, safe(name))
        shown += ["", Text("tools in the conversation", "bold"), used]

    # a subagent's file is under its session's directory
    up = path.parts
    sid = up[up.index("subagents") - 1] if "subagents" in up else path.stem
    largest = table(6)
    largest.add_column(width=2 * REF + 1, no_wrap=True)
    said = [p for p in found if p["part"] in SAID]
    for p in sorted(said, key=lambda p: -p["tokens"])[:LARGEST]:
        what = (p["tool"] and tool_arg(p["tool"], p["input"])) or p["text"] or p["part"]
        kind = f"{p['tool']} {p['part'].removesuffix('s')}" if p["tool"] else p["part"]
        ref = f"{sid[:REF]}:{p['uuid'][:REF]}" if p["uuid"] else ""
        line = Text.assemble((f"{kind}  ", (GIVEN | SAID)[p["part"]]), one_line(what, 200))
        largest.add_row(kilo(round(p["tokens"])), line, Text(ref, "dim"))
    shown += ["", Text("largest in the conversation", "bold"), largest]

    things: dict[str, Counter] = {}
    for p in found:
        if p["part"] == "tools":
            name = p["tool"].split("__")[1] if p["tool"].startswith("mcp__") else p["tool"]
            things.setdefault("tools", Counter())[name] += p["tokens"]
        elif names := NAMED.get(p["part"]):
            marks = [*names.finditer(p["text"])]
            ends = [m.start() for m in marks[1:]] + [len(p["text"])]
            kind = "instructions" if p["part"] == "memory" else p["part"]
            for m, end in zip(marks, ends, strict=False):
                part = p["tokens"] * (end - m.start()) / len(p["text"])
                things.setdefault(kind, Counter())[tilde(m[1].rstrip(":"))] += part
    for kind in ("instructions", "tools", "skills", "MCP instructions"):
        if each := things.get(kind):
            listed = table(6)
            for name, tokens in each.most_common(LISTED):
                listed.add_row(kilo(round(tokens)), safe(name))
            if (more := len(each) - LISTED) > 0:
                rest = sum(each.values()) - sum(n for _, n in each.most_common(LISTED))
                listed.add_row(kilo(round(rest)), Text(f"{more} more", "dim"))
            shown += ["", Text(kind, "bold"), listed]
    return Group(*shown)

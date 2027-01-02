import re
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import datetime
import json
import math
import os
from pathlib import Path
import subprocess

from .config import CLAUDE_DIR
from .records import (
    KINDS,
    ODD,
    TOOL_ID,
    WANTED,
    clip,
    edited,
    mtime,
    parse,
    read_json,
    record_entries,
    tilde,
    transcript_meta,
    transcript_title,
)
from .render import safe


PROJECTS = CLAUDE_DIR / "projects"
REF = 8  # characters of an id: enough within the sessions kept, and what print takes


def transcripts() -> dict[str, list[Path]]:
    """Every session's files by its id: its own transcript, then its subagents'."""
    files: dict[str, list[Path]] = {}
    for path in [*PROJECTS.glob("*/*.jsonl"), *PROJECTS.glob("*/*/subagents/**/agent-*.jsonl")]:
        sid = path.relative_to(PROJECTS).parts[1].removesuffix(".jsonl")
        files.setdefault(sid, []).append(path)
    return files


def entries(sid: str, path: Path, wanted: Callable[[bytes], bool]) -> Iterator[dict]:
    """The entries of a transcript's wanted lines, each result with the call it answers."""
    calls: dict[str, bytes] = {}
    with path.open("rb") as f:
        for raw in f:
            if raw.startswith(b'{"type":"api-request'):
                continue  # copies of the conversation sent to the API
            if b'"type":"tool_use"' in raw:
                calls.update((i.decode(), raw) for i in TOOL_ID.findall(raw))
            if not wanted(raw):
                continue
            if not WANTED.search(raw) and b'"subtype":"away_summary"' not in raw:
                continue
            try:
                rec = parse(raw)
                found = [e for e in record_entries(rec) if e[1]]
                stamp = rec.get("timestamp") or ""
                when = datetime.fromisoformat(stamp).timestamp() if stamp else 0
            except ODD:
                continue
            for kind, text, block in found:
                call = block if kind == "call" else {}
                if made := calls.get(block.get("tool_use_id", "")):
                    made_by = json.loads(made)["message"]["content"]
                    call = next(b for b in made_by if b.get("id") == block["tool_use_id"])
                uuid = str(rec.get("uuid") or "")
                yield {
                    "ref": f"{sid[:REF]}:{uuid[:REF]}",
                    "session": sid,
                    "agent": path.stem if path.stem != sid else "",
                    "uuid": uuid,
                    "when": when,
                    "directory": rec.get("cwd") or "",
                    "kind": kind,
                    "text": text,
                    "tool": call.get("name", ""),
                    "input": call.get("input") or {},
                    "tool_id": block.get("tool_use_id") or block.get("id") or "",
                }


def project_dirs() -> list[Path]:
    """Where this project's work happens: its repository and worktrees, or this directory."""
    done = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],  # noqa: S607
        capture_output=True,
        check=False,
        text=True,
    )
    listed = re.findall(r"^worktree (.+)", done.stdout, re.MULTILINE)
    return [Path(d) for d in listed] or [Path.cwd()]


# a search's own calls and results would answer the next search
OWN = re.compile(r"\bcctop\b.*\b(?:search|print|brief)\b")


def search(  # noqa: C901
    terms: tuple[str, ...], *, some: bool, kinds: tuple[str, ...], since: float, dirs: list[Path]
) -> tuple[dict[str, list[dict]], int]:
    """Entries with every term, or some of them, by session under dirs; and how many elsewhere."""
    words = [t.casefold() for t in dict.fromkeys(terms)]
    # JSON writes these as they are, so a line without them needs no parsing
    plain = [w.encode() for w in words if w.isascii() and w.isprintable() and not {*w} & {*'"\\'}]
    enough = min(1, len(words)) if some else len(words)

    def wanted(raw: bytes) -> bool:
        low = raw.lower() if plain else raw
        # a term that JSON may write another way could be in any line
        return len(words) - len(plain) + sum(w in low for w in plain) >= enough

    files = transcripts()
    hits: dict[str, list[dict]] = {}
    for sid, paths in files.items():
        if sid == os.environ.get("CLAUDE_CODE_SESSION_ID"):
            continue
        for path in paths:
            if (mtime(path) or 0) < since:
                continue
            for e in entries(sid, path, wanted):
                text = e["text"].casefold()
                if (
                    e["kind"] in kinds
                    and e["when"] >= since
                    and sum(w in text for w in words) >= enough
                    and not (e["tool"] == "Bash" and OWN.search(e["input"].get("command", "")))
                ):
                    hits.setdefault(sid, []).append({**e, "score": 0.0})

    def under(directory: str) -> bool:
        return any(Path(directory).is_relative_to(d) for d in dirs)

    metas = {sid: transcript_meta(files[sid][0]) for sid in hits}
    # a fork repeats its parent's records: they count in the session opened first
    owner: dict[str, str] = {}
    inside: dict[str, list[dict]] = {}
    elsewhere = 0
    for sid in sorted(hits, key=lambda s: metas[s].get("opened") or "~"):
        own = [e for e in hits[sid] if owner.setdefault(e["uuid"], sid) == sid]
        began_here = under(metas[sid].get("cwd") or "")
        if kept := [e for e in own if began_here or under(e["directory"])]:
            title = transcript_title(metas[sid], sid)
            inside[sid] = [{**e, "title": title} for e in kept]
        elsewhere += bool(own) and not kept
    if some:
        score([e for kept in inside.values() for e in kept], words)
    return inside, elsewhere


def score(hits: list[dict], words: list[str]) -> None:
    """Weigh entries as search engines do (BM25): by rare words, and by short entries."""
    counts = [Counter({w: e["text"].casefold().count(w) for w in words}) for e in hits]
    average = sum(len(e["text"]) for e in hits) / max(len(hits), 1)
    for w in words:
        having = sum(c[w] > 0 for c in counts)
        rarity = math.log(1 + (len(hits) - having + 0.5) / (having + 0.5))
        for e, c in zip(hits, counts, strict=True):
            e["score"] += rarity * c[w] / (c[w] + 1.2 * len(e["text"]) / average)


def one_line(text: str, n: int) -> str:
    return clip(safe(text).plain, n)


def passage(e: dict, words: list[str]) -> str:
    """The part of an entry around its first match, and the call a result answers."""
    flat = " ".join(safe(e["text"]).plain.split())
    low = flat.casefold()
    start = max(0, min((i for w in words if (i := low.find(w)) >= 0), default=0) - 60)
    shown = ("…" if start else "") + clip(flat[start:], 200)
    if e["kind"] in ("error", "output") and e["tool"]:
        asked = " ".join(str(v) for v in e["input"].values())
        shown += f"  ← {one_line(e['tool'] + ' ' + asked, 100)}"
    return f"{e['tool']} {shown}" if e["kind"] == "call" else shown


SESSIONS_SHOWN = 10
PASSAGES_SHOWN = 3


def report(
    found: dict[str, list[dict]], elsewhere: int, terms: tuple[str, ...], *, some: bool
) -> Iterator[str]:
    words = [t.casefold() for t in terms]
    # the best first with --any, else the newest
    best = {sid: max((e["score"], e["when"]) for e in hits) for sid, hits in found.items()}
    for sid in sorted(found, key=lambda s: best[s], reverse=True)[:SESSIONS_SHOWN]:
        hits = sorted(found[sid], key=lambda e: (-e["score"], KINDS.index(e["kind"]), -e["when"]))
        counts = Counter(e["kind"] for e in hits)
        last = datetime.fromtimestamp(max(e["when"] for e in hits)).astimezone()
        title = one_line(hits[0]["title"], 60)
        yield f"{sid[:REF]}  {last:%Y-%m-%d}  {tilde(hits[0]['directory'])}  {title}"
        yield "  matches: " + ", ".join(f"{n} {kind}" for kind, n in counts.items())
        for e in hits[:PASSAGES_SHOWN]:
            yield f"  {e['ref']}  {e['kind']}  {passage(e, words)}"
        yield ""
    if (more := len(found) - SESSIONS_SHOWN) and more > 0:
        which, add = ("other", "") if some else ("older", "a word, ")
        yield f"{more} {which} sessions match too: add {add}-k or --since, or use --json"
    if not found:
        kept = read_json(CLAUDE_DIR / "settings.json").get("cleanupPeriodDays", 30)
        yield f"nothing found here; Claude Code keeps transcripts for {kept} days"
        if len(words) > 1 and not some:
            yield "no entry has every term: --any takes those with some, the best first"
    if elsewhere:
        yield f"{elsewhere} sessions match in other directories: -p DIR for one, -p ~ for all"


JSON_TEXT = 2000


def as_json(e: dict) -> str:
    """An entry for a program, without empty fields. Text cut short has its length: print has it."""
    asked = "\n".join(str(v) for v in e["input"].values()) if e["kind"] != "call" else ""
    out = {
        "ref": e["ref"],
        "time": datetime.fromtimestamp(e["when"]).astimezone().isoformat(timespec="seconds"),
        "kind": e["kind"],
        "text": e["text"][:JSON_TEXT],
        "length": len(e["text"]) if len(e["text"]) > JSON_TEXT else 0,
        "tool": e["tool"],
        "call": asked[:JSON_TEXT],
        "agent": e["agent"],
        "title": e["title"],
        "directory": e["directory"],
    }
    return json_line(out)


def json_line(out: dict) -> str:
    # half an emoji, which no output can encode, is written as its escape
    text = json.dumps({k: v for k, v in out.items() if v}, ensure_ascii=False)
    return re.sub(r"[\ud800-\udfff]", lambda m: f"\\u{ord(m[0]):04x}", text)


def changes(root: Path) -> dict[Path, dict[str, float]]:  # noqa: C901
    """A repository's uncommitted files, each with who edited it since its last commit, and when."""
    git = ["git", "-C", str(root)]
    listed = subprocess.run(  # noqa: S603
        [*git, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all"],
        capture_output=True,
        check=True,
    ).stdout
    files: dict[Path, dict[str, float]] = {
        root / os.fsdecode(entry[3:]): {} for entry in listed.split(b"\0") if entry
    }
    named = re.compile(b"|".join(re.escape(os.fsencode(f.name)) for f in files) or rb"(?!)")
    found: dict[str, list[tuple[str, Path, float]]] = {}
    every = transcripts()
    for sid, paths in every.items():
        for path in paths:
            with path.open("rb") as f:
                for raw in f:
                    if b'"structuredPatch"' not in raw or not named.search(raw):
                        continue
                    try:
                        rec = parse(raw)
                        # a dotfile can be edited by the link to it
                        file = Path(edited(rec)).resolve()
                        when = datetime.fromisoformat(rec["timestamp"]).timestamp()
                    except ODD:
                        continue
                    if file in files:
                        found.setdefault(sid, []).append((str(rec.get("uuid")), file, when))
    # a fork repeats its parent's records: they count in the session opened first
    owner: dict[str, str] = {}
    for sid in sorted(found, key=lambda s: transcript_meta(every[s][0]).get("opened") or "~"):
        for uuid, file, when in found[sid]:
            if owner.setdefault(uuid, sid) == sid:
                files[file][sid] = max(when, files[file].get(sid, 0))
    for file, sessions in files.items():
        if sessions:
            log = [*git, "log", "-1", "--format=%ct", "--", str(file)]
            last = subprocess.run(log, capture_output=True, check=False, text=True).stdout  # noqa: S603
            files[file] = {s: at for s, at in sessions.items() if at > int(last or 0)}
    return files


def entries_at(sid: str, paths: list[Path], uuid: str) -> list[dict]:
    """The entries of one record, with the call it answers or the results it got."""
    mark = b'"uuid":"' + uuid.encode()
    for path in paths:
        found = entries(sid, path, lambda raw: mark in raw)
        # a line can also quote another record's id
        if here := [e for e in found if e["uuid"].startswith(uuid)]:
            break
    else:
        return []
    ids = {e["tool_id"] for e in here} - {""}
    if not ids:
        return here
    linked = entries(sid, path, lambda raw: any(i.encode() in raw for i in ids))
    return [e for e in linked if e["tool_id"] in ids]


def entry_text(e: dict) -> str:
    """One entry whole, under a line that says where it is and what it is."""
    when = datetime.fromtimestamp(e["when"]).astimezone()
    head = f"── {e['ref']}  {when:%Y-%m-%d %H:%M:%S}  {e['kind']}"
    head += f"  {e['tool']}" if e["tool"] else ""
    head += f"  in {e['agent']}" if e["agent"] else ""
    text = e["text"]
    if e["kind"] == "call" and len(e["input"]) > 1:
        text = "\n".join(f"{k}: {v}" for k, v in e["input"].items())
    return f"{safe(head).plain}\n{safe(text).plain}\n\n"

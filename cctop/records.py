import re
from collections import deque
from collections.abc import Iterator
import contextlib
from datetime import datetime
import json
from pathlib import Path
import time


# cheap prefilter before json.loads; escaped quotes inside blobs never match
WANTED = re.compile(rb'"type":\s*"(?:assistant|user|ai-title|queued_command)"')
# transcripts carry multi-MB request blobs; only the tail is ever read
TAIL_BYTES = 4_000_000
MAX_RECORDS = 600


def parse(raw: bytes) -> dict:
    """A transcript's record. One sent while the agent worked is kept apart: here it is a user's."""
    rec = json.loads(raw)
    sent = rec.get("attachment") if isinstance(rec, dict) else None
    if isinstance(sent, dict) and sent.get("type") == "queued_command":
        rec |= {"type": "user", "origin": sent.get("origin"), "isMeta": sent.get("isMeta")}
        rec["message"] = {"role": "user", "content": sent.get("prompt")}
    return rec


def age(ts: float) -> str:
    s = max(0, int(time.time() - ts))
    if s < 60:  # noqa: PLR2004
        return f"{s}s"
    if s < 3600:  # noqa: PLR2004
        return f"{s // 60}m"
    if s < 86400:  # noqa: PLR2004
        return f"{s // 3600}h"
    return f"{s // 86400}d"


def span(seconds: float) -> str:
    s = max(0, int(seconds))
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    return f"{d}d{h}h" if d else f"{h}h{m}m" if h else f"{m}m"


def clip(value: object, n: int) -> str:
    s = " ".join(str(value).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def tilde(path: str) -> str:
    home = str(Path.home())
    return "~" + path[len(home) :] if path.startswith(home) else path


def kilo(n: int) -> str:
    if n >= 1_000_000:  # noqa: PLR2004
        return f"{n / 1_000_000:.1f}M"
    return f"{n / 1000:.0f}k" if n >= 1000 else str(n)  # noqa: PLR2004


def mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read_jsonl(path: Path) -> list[dict]:
    try:
        lines = path.read_bytes().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def read_text(path: Path, limit: int = -1) -> str:
    try:
        with path.open(errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


# both ends of a transcript: titles get rewritten through the session, cwd is near the start
META_BYTES = 256_000
META_LINE = re.compile(rb'^\{"type":"(?:custom-title|ai-title|last-prompt|cost-state)"')
CWD = re.compile(rb'"cwd":"((?:[^"\\]|\\.)*)"')
MODEL = re.compile(rb'"model":"(claude-[^"]+)"')
BRANCH = re.compile(rb'"gitBranch":"((?:[^"\\]|\\.)*)"')
# a fork copies its parent's records, first message id included, under its own timestamps
FIRST_UUID = re.compile(rb'"uuid":"([0-9a-f-]{36})"')
FIRST_TS = re.compile(rb'"timestamp":"([^"]+)"')
USAGE = re.compile(
    rb'"usage":\{"input_tokens":(\d+),"cache_creation_input_tokens":(\d+),'
    rb'"cache_read_input_tokens":(\d+)'
)
# a cost-state record's running sums, under the names the status line gives them
COST = {
    "totalCostUSD": "total_cost_usd",
    "totalDuration": "total_duration_ms",
    "totalAPIDuration": "total_api_duration_ms",
    "totalLinesAdded": "total_lines_added",
    "totalLinesRemoved": "total_lines_removed",
}

_meta_cache: dict[Path, tuple[tuple[int, float], dict]] = {}


def transcript_meta(path: Path) -> dict:  # noqa: C901, PLR0912, PLR0915
    try:
        st = path.stat()
    except OSError:
        return {}
    stamp = (st.st_size, st.st_mtime)
    if (hit := _meta_cache.get(path)) and hit[0] == stamp:
        return hit[1]
    try:
        with path.open("rb") as f:
            head = f.read(META_BYTES)
            f.seek(max(len(head), st.st_size - META_BYTES))
            tail = f.read()
    except OSError:
        return {}
    meta: dict = {"mtime": st.st_mtime}
    if m := CWD.search(head) or CWD.search(tail):
        with contextlib.suppress(ValueError):
            meta["cwd"] = json.loads(b'"' + m.group(1) + b'"')
    if branches := BRANCH.findall(tail) or BRANCH.findall(head):
        with contextlib.suppress(ValueError):
            meta["branch"] = json.loads(b'"' + branches[-1] + b'"')
    if models := MODEL.findall(tail) or MODEL.findall(head):
        meta["model"] = models[-1].decode()
    if (first := FIRST_UUID.search(head)) and (opened := FIRST_TS.search(head)):
        meta["family"], meta["opened"] = first.group(1).decode(), opened.group(1).decode()
    # apart only when something between them was not read
    lines = ((b"" if st.st_size <= 2 * META_BYTES else b"\n").join((head, tail))).splitlines()
    for raw in reversed(lines):
        if USAGE.search(raw):
            with contextlib.suppress(*ODD):
                meta["context"] = context_tokens(json.loads(raw)["message"]["usage"])
                break
    for raw in lines:
        if not META_LINE.match(raw):
            continue
        try:
            rec = json.loads(raw)
        except ValueError:
            continue
        for key in ("customTitle", "aiTitle", "lastPrompt", *COST):
            if rec.get(key):
                meta[key] = rec[key]
    # where it stopped: the first line of what the agent last said, never from before a gap
    end = lines if st.st_size <= 2 * META_BYTES else tail.splitlines()
    asks = False
    for raw in reversed(end):
        if b'"type":"assistant"' not in raw or b'"type":"text"' not in raw:
            continue
        try:
            rec = json.loads(raw)
        except ValueError:
            continue
        if rec.get("type") == "assistant" and not rec.get("isSidechain") and (said := texts(rec)):
            meta["lastReply"] = clip(said[-1].splitlines()[0], 200)
            asks = bool(re.search(r"\?\W*$", said[-1]))
            break
    # whom it wrote to and has no answer from, unless it ends by asking the owner
    meta["asked"] = []
    for raw in reversed([] if asks else end):
        if b'"tool_use_id"' in raw or not WANTED.search(raw):
            continue
        with contextlib.suppress(*ODD):
            rec = parse(raw)
            if rec.get("type") == "assistant":
                calls = [b for b in blocks(rec) if b.get("name") == "SendMessage"]
                meta["asked"] += [str(b["input"]["to"]) for b in calls]
            elif any("<cross-session-message" in t or is_prompt(rec, t) for t in texts(rec)):
                break
    _meta_cache[path] = (stamp, meta)
    return meta


def edited(rec: dict) -> str:
    """The file an Edit or a Write changed, when a record is the result of one that worked."""
    result = rec.get("toolUseResult")
    if isinstance(result, dict) and "structuredPatch" in result:
        return str(result.get("filePath") or "")
    return ""


def transcript_title(meta: dict, sid: str) -> str:
    return meta.get("customTitle") or meta.get("aiTitle") or meta.get("lastPrompt") or sid


def result_text(content: object) -> str:
    if isinstance(content, list):
        content = " ".join(
            b.get("text", "") if b.get("type") == "text" else f"[{b.get('type')}]"
            for b in content
            if isinstance(b, dict)
        )
    return re.sub(r"</?tool_use_error>", "", str(content or ""))


def tag(text: str, name: str) -> str | None:
    m = re.search(rf"<{name}>(.*?)</{name}>", text, re.DOTALL)
    return m.group(1).strip() if m else None


def blocks(rec: dict) -> list[dict]:
    """A record's content, which Claude Code writes as one string or as a list of blocks."""
    message = rec.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    content = [content] if isinstance(content, str) else content or []
    content = [{"type": "text", "text": b} if isinstance(b, str) else b for b in content]
    return [b for b in content if isinstance(b, dict)]


def texts(rec: dict) -> list[str]:
    return [t.strip() for b in blocks(rec) if isinstance(t := b.get("text"), str) and t.strip()]


def is_prompt(rec: dict, text: str) -> bool:
    """Typed by the owner: plain text, or a slash command, which arrives wrapped in tags."""
    entry = user_entry(rec, text)
    # an interruption and a ! command are the owner's too, and ask the agent nothing
    aside = ("[Request interrupted", "<bash-input>")
    return bool(entry and entry[0] == "me" and not text.startswith(aside))


# who wrote an entry, or what it is, in the order a search shows them
KINDS = ("me", "summary", "agent", "peer", "error", "call", "output", "thinking")
REJECTED = "The user doesn't want to "
# what Claude Code writes around a message a subagent gets while it works
MID_TURN = re.compile(r"The user sent a new message while you were working:\n(.*)\n\nThis is", re.S)


def user_entry(rec: dict, text: str) -> tuple[str, str] | None:  # noqa: C901, PLR0911
    """The kind and words of a user record's text, which is often not the owner's."""
    origin = (rec.get("origin") or {}).get("kind")
    if rec.get("isCompactSummary"):
        return "summary", text
    if origin in ("peer", "coordinator", "task-notification"):
        return "peer", text
    if origin != "human" and rec.get("isMeta"):
        return None  # skills and reminders Claude Code adds
    if origin != "human" and rec.get("isSidechain"):
        return "peer", text  # what an agent asked its subagent
    if text.startswith("<"):
        if (command := tag(text, "command-name")) is not None:
            return "me", f"{command} {tag(text, 'command-args') or ''}".strip()
        if (command := tag(text, "bash-input")) is not None:
            return "me", command
        printed = [tag(text, t) for t in ("local-command-stdout", "bash-stdout", "bash-stderr")]
        if any(printed):
            return "output", "\n".join(filter(None, printed))
        if origin != "human":
            return None
    if wrapped := MID_TURN.match(text):
        text = wrapped[1]
    return "me", text  # an interruption too


def record_entries(rec: dict) -> Iterator[tuple[str, str, dict]]:  # noqa: C901
    """What a record holds: the kind, text and block of each entry."""
    role = rec.get("type")
    if role == "system" and rec.get("subtype") == "away_summary":
        yield "summary", rec["content"], {}
    if role not in ("user", "assistant"):
        return
    for b in blocks(rec):
        match role, b.get("type"):
            case "user", "text":
                if entry := user_entry(rec, b["text"].strip()):
                    yield *entry, b
            case "user", "tool_result":
                text, result = result_text(b.get("content")), rec.get("toolUseResult")
                if isinstance(result, dict) and isinstance(result.get("answers"), dict):
                    answers = [f"{a}  (asked: {q})" for q, a in result["answers"].items()]
                    yield "me", "\n".join(answers), b
                elif text.startswith(REJECTED):
                    _, _, reason = text.partition("the user said:")
                    yield "me", f"[rejected this call] {reason.strip()}".strip(), b
                else:
                    yield "error" if b.get("is_error") else "output", text, b
            case "assistant", "text":
                yield "agent", b["text"].strip(), b
            case "assistant", "thinking":
                yield "thinking", b["thinking"].strip(), b
            case "assistant", "tool_use":
                yield "call", "\n".join(str(v) for v in b["input"].values()), b


# what reading a record raises when a Claude Code version writes it another way
ODD = (AttributeError, KeyError, TypeError, ValueError)


def entry_key(rec: dict, n: int, block: dict) -> str:
    """What a record's nth block belongs to: a tool's call and its output share one key."""
    return block.get("id") or block.get("tool_use_id") or f"{rec.get('uuid')}/{n}"


def script_meta(script: Path | None) -> str | None:
    if not script:
        return None
    try:
        src = script.read_text()
    except OSError:
        return None
    m = re.search(r"^export const meta = \{.*?^\}", src, re.DOTALL | re.MULTILINE)
    return m.group(0) if m else None


def context_tokens(usage: dict) -> int:
    """The context a request read: uncached input, cache writes and cache reads."""
    # a reply that asked the advisor read it once per pass, and its totals add them up
    passes = [p for p in usage.get("iterations") or () if p.get("type") == "message"]
    usage = passes[-1] if passes else usage
    keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    return sum(usage.get(k) or 0 for k in keys)


class Transcript:
    """Incremental reader of a transcript's tail; only complete lines are consumed."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._reset()

    def _reset(self) -> None:
        self.pos = 0
        self.ino = 0
        self.records: deque[dict] = deque(maxlen=MAX_RECORDS)
        # where each kept record begins, and the bytes above the first once any is left out
        self.starts: deque[int] = deque(maxlen=MAX_RECORDS)
        self.unshown = 0
        self.model = ""
        self.context = 0
        self.ai_title = ""
        self.replied = 0.0
        self.cache_ttl = 300

    def read(self) -> list[dict] | None:  # noqa: C901
        """New renderable records, or None when the file was replaced and must be redrawn."""
        try:
            st = self.path.stat()
        except OSError:
            return []
        if st.st_ino != self.ino or st.st_size < self.pos:
            replaced = bool(self.records)
            self._reset()
            self.ino = st.st_ino
            if replaced:
                self.read()
                return None
        if st.st_size == self.pos:
            return []
        try:
            with self.path.open("rb") as f:
                start = self.pos
                if start == 0 and st.st_size > TAIL_BYTES:
                    f.seek(st.st_size - TAIL_BYTES)
                    f.readline()
                    start = self.unshown = f.tell()
                else:
                    f.seek(start)
                data = f.read()
        except OSError:
            return []
        cut = data.rfind(b"\n") + 1
        self.pos = start + cut
        new = []
        for raw in data[:cut].splitlines(keepends=True):
            begin, start = start, start + len(raw)
            if not WANTED.search(raw):
                continue
            try:
                rec = parse(raw)
            except ValueError:
                continue
            if isinstance(rec, dict) and self.absorb(rec):
                new.append(rec)
                self.starts.append(begin)
        capped = len(self.records) + len(new) > MAX_RECORDS
        self.records.extend(new)
        if self.starts and (self.unshown or capped):
            self.unshown = self.starts[0]
        return new

    def absorb(self, rec: dict) -> bool:
        if rec.get("type") == "ai-title":
            self.ai_title = str(rec.get("aiTitle") or "")
            return False
        # facts written another way are left out: the record's text can still be read
        with contextlib.suppress(*ODD):
            msg = rec.get("message") or {}
            if rec.get("type") == "assistant" and (usage := msg.get("usage")):
                self.model = msg.get("model") or self.model
                self.context = context_tokens(usage)
                # each request renews the cache's lifetime, which only a write reports
                written = usage.get("cache_creation") or {}
                if written.get("ephemeral_1h_input_tokens"):
                    self.cache_ttl = 3600
                elif written.get("ephemeral_5m_input_tokens"):
                    self.cache_ttl = 300
                if ts := rec.get("timestamp"):
                    self.replied = datetime.fromisoformat(ts).timestamp()
        return True


MSG_ID = re.compile(rb'"id":"(msg_[0-9A-Za-z_-]+)"')
TOOL_ID = re.compile(rb'"type":"tool_use","id":"(toolu_[0-9A-Za-z_-]+)"')
OUTPUT = re.compile(rb'"output_tokens":(\d+)')
BASH_CALL = re.compile(rb'"type":"tool_use","id":"(toolu_[0-9A-Za-z_-]+)","name":"Bash","input":')
RESULT_OF = re.compile(rb'"tool_use_id":"(toolu_[0-9A-Za-z_-]+)"')
# a background shell's result names its output file
TASK_FILE = re.compile(rb"/tasks/(b[0-9a-z]+)\.output")
DECODER = json.JSONDecoder()


class Totals:
    """A transcript's lifetime use, read incrementally; a message spans records but counts once."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._reset()

    def _reset(self) -> None:
        self.pos = 0
        self.ino = 0
        # per message: uncached input, cache writes, cache reads, output
        self.usage: dict[bytes, tuple[int, int, int, int]] = {}
        self.tools: set[bytes] = set()
        self.prompts = 0
        # Bash inputs by call until their result comes, then by the shell's task id if it went on
        self.calls: dict[bytes, dict] = {}
        self.shells: dict[str, dict] = {}

    def read(self) -> None:  # noqa: C901, PLR0912
        try:
            st = self.path.stat()
            if st.st_ino != self.ino or st.st_size < self.pos:
                self._reset()
                self.ino = st.st_ino
            with self.path.open("rb") as f:
                f.seek(self.pos)
                data = f.read()
        except OSError:
            return
        cut = data.rfind(b"\n") + 1
        self.pos += cut
        for raw in data[:cut].splitlines():
            if raw.startswith(b'{"type":"api-request'):
                continue  # copies of the conversation sent to the API
            if b'"type":"assistant"' in raw:
                if (m := MSG_ID.search(raw)) and (u := USAGE.search(raw)):
                    out = OUTPUT.search(raw, u.end())
                    output = int(out.group(1)) if out else 0
                    self.usage[m.group(1)] = (*map(int, u.groups()), output)
                self.tools.update(TOOL_ID.findall(raw))
                for bash in BASH_CALL.finditer(raw):
                    try:
                        call, _ = DECODER.raw_decode(raw[bash.end() :].decode())
                    except ValueError:
                        continue
                    self.calls[bash.group(1)] = call
            elif b'"type":"user"' not in raw and b'"type":"queued_command"' not in raw:
                continue
            elif b'"tool_use_id"' in raw:
                result = RESULT_OF.search(raw)
                call = self.calls.pop(result.group(1), None) if result else None
                if call is not None and (task := TASK_FILE.search(raw)):
                    # the first result naming the file started it; later ones only read it
                    self.shells.setdefault(task.group(1).decode(), call)
            else:
                try:
                    rec = parse(raw)
                except ValueError:
                    continue
                if rec.get("isMeta") or rec.get("isSidechain"):
                    continue
                if any(is_prompt(rec, t) for t in texts(rec)):
                    self.prompts += 1


_totals: dict[Path, Totals] = {}

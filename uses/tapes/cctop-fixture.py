#!/usr/bin/env python3
# Build a synthetic, public-safe Claude Code directory for the cctop /uses screenshot.
# ruff: noqa: INP001

import re
import argparse
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import shutil
import time


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # compact, as Claude Code writes them: cctop reads some fields by their bytes
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records))


def populate(root: Path, *, pid: int) -> None:
    if root.exists():
        shutil.rmtree(root)
    (root / "sessions").mkdir(parents=True)

    now = datetime.now(UTC)
    now_s = time.time()
    now_ms = int(now_s * 1000)

    specs = [
        {
            "sid": "11111111-1111-4111-8111-111111111111",
            "cwd": "/home/demo/projects/dotfiles",
            "name": "uses-page",
            "title": "Upgrade /uses profile and VHS captures",
            "status": "waiting",
            "waitingFor": "Approve Bash: pandoc -d uses/pandoc.yaml",
            "ago_s": 24,
            "started_m": 18,
            "cost": 0.42,
            "added": 318,
            "removed": 46,
            "context": (820, 4120, 61400),
            "messages": [
                (
                    "user",
                    "Review uses/ and turn it into a public profile with Highlights, Daily stack, "
                    "DMS plugins and Claude Code skills.",
                ),
                (
                    "assistant",
                    "I reviewed uses.py, template.html and the repo metadata. I found three "
                    "issues (a local `__pycache__` crash, browser missing `[keybind]`, and four "
                    "blank mise descriptions) and drafted a Highlights + Extensions layout.",
                ),
                (
                    "user",
                    "Looks great — build it and verify every link in the generated HTML.",
                ),
                (
                    "assistant",
                    "Updated uses/uses.py, uses/template.html, uses/highlights.toml and "
                    "uses/pandoc.yaml. All 101 repo links and 6 anchor targets passed validation. "
                    "Ready to run the final pandoc build.",
                ),
            ],
            "subagents": [
                ("a1", "Verify repo links & wiring tags", True, 45),
            ],
        },
        {
            "sid": "22222222-2222-4222-8222-222222222222",
            "cwd": "/home/demo/projects/beside.nvim",
            "name": "quarto-anchors",
            "title": "Sync headings across Quarto preview splits",
            "status": "idle",
            "report": {
                "context_window": {"used_percentage": 86},
                "prompt_cache": {"expires_at": now_s + 200, "recache_tokens_if_cold": 172_000},
                "rate_limits": {
                    "seven_day": {"used_percentage": 68, "resets_at": now_s + 3 * 86400}
                },
            },
            "waitingFor": "",
            "ago_s": 135,
            "started_m": 34,
            "cost": 0.68,
            "added": 124,
            "removed": 29,
            "context": (640, 2900, 48200),
            "messages": [
                ("user", "Add anchor sync tests for .qmd files with fenced code blocks."),
                (
                    "assistant",
                    "Added 6 regression cases in test/run.lua and verified `make test` passes "
                    "cleanly.",
                ),
            ],
            "subagents": [],
        },
        {
            "sid": "33333333-3333-4333-8333-333333333333",
            "cwd": "/home/demo/projects/worldclock",
            "name": "dst-transitions",
            "title": "Handle spring-forward gaps in elapsed axis",
            "branch": "dst-gaps",
            "status": "busy",
            "waitingFor": "",
            "ago_s": 9,
            "started_m": 9,
            "cost": 0.19,
            "added": 62,
            "removed": 11,
            "context": (510, 1840, 29300),
            "messages": [
                ("user", "Check DST transition markers when home city has no DST."),
                (
                    "assistant",
                    "Tracing transitions() across America/La_Paz and Europe/Madrid boundary "
                    "instants now.",
                ),
            ],
            "subagents": [
                ("b2", "Scan IANA fold edge cases", False, 8),
            ],
        },
        {
            # closed today: a transcript with no live record
            "sid": "44444444-4444-4444-8444-444444444444",
            "cwd": "/home/demo/projects/git-punchcard",
            "name": "",
            "title": "Color the busiest hour in the punchcard",
            "status": "",
            "waitingFor": "",
            "ago_s": 2400,
            "started_m": 95,
            "cost": 0.31,
            "added": 48,
            "removed": 9,
            "context": (480, 1620, 22100),
            "messages": [
                ("user", "Shade each cell by its share of the week's commits."),
                ("assistant", "Done: five shades from the terminal's own palette, on 3 repos."),
            ],
            "subagents": [],
        },
    ]

    for spec in specs:
        sid = spec["sid"]
        cwd = spec["cwd"]
        if spec["status"]:
            session_file = root / "sessions" / f"{sid}.json"
            session_file.write_text(
                json.dumps(
                    {
                        "sessionId": sid,
                        "pid": pid,
                        "cwd": cwd,
                        "name": spec["name"],
                        "status": spec["status"],
                        "waitingFor": spec["waitingFor"],
                        "startedAt": now_ms - spec["started_m"] * 60_000,
                        "statusUpdatedAt": now_ms - spec["ago_s"] * 1000,
                    },
                    indent=2,
                )
            )
        if report := spec.get("report"):
            # what keep-status saves from the session's status line
            status = root / "keep-status" / f"{sid}.json"
            status.parent.mkdir(exist_ok=True)
            status.write_text(json.dumps(report))

        proj_dir = root / "projects" / re.sub(r"[^A-Za-z0-9]", "-", cwd)
        transcript = proj_dir / f"{sid}.jsonl"
        in_tok, cache_create, cache_read = spec["context"]

        records: list[dict] = [
            {"type": "ai-title", "aiTitle": spec["title"]},
        ]
        for idx, (role, body) in enumerate(spec["messages"]):
            ts = iso(now - timedelta(minutes=spec["started_m"] - idx * 2))
            uid = f"{sid[:24]}{idx:012d}"
            if role == "user":
                records.append(
                    {
                        "type": "user",
                        "uuid": uid,
                        "timestamp": ts,
                        "cwd": cwd,
                        "gitBranch": spec.get("branch", "main"),
                        "message": {"role": "user", "content": body},
                    }
                )
                asked = body
            else:
                records.append(
                    {
                        "type": "assistant",
                        "uuid": uid,
                        "timestamp": ts,
                        "cwd": cwd,
                        "message": {
                            "role": "assistant",
                            "model": "claude-sonnet-4-6",
                            "content": [{"type": "text", "text": body}],
                            "usage": {
                                "input_tokens": in_tok,
                                "cache_creation_input_tokens": cache_create,
                                "cache_read_input_tokens": cache_read,
                                "output_tokens": 410,
                            },
                        },
                    }
                )
        records.append({"type": "last-prompt", "lastPrompt": asked})
        records.append(
            {
                "type": "cost-state",
                "totalCostUSD": spec["cost"],
                "totalDuration": spec["started_m"] * 60_000,
                "totalAPIDuration": spec["started_m"] * 18_000,
                "totalLinesAdded": spec["added"],
                "totalLinesRemoved": spec["removed"],
            }
        )
        write_jsonl(transcript, records)
        if not spec["status"]:
            closed = now_s - spec["ago_s"]
            os.utime(transcript, (closed, closed))

        for aid, desc, finished, ago_s in spec["subagents"]:
            sub_dir = proj_dir / sid / "subagents"
            sub_jsonl = sub_dir / f"agent-{aid}.jsonl"
            write_jsonl(
                sub_jsonl,
                [
                    {
                        "type": "assistant",
                        "timestamp": iso(now - timedelta(seconds=ago_s)),
                        "message": {
                            "role": "assistant",
                            "model": "claude-haiku-4-5",
                            "content": [{"type": "text", "text": desc}],
                        },
                    }
                ],
            )
            sub_jsonl.with_name(sub_jsonl.stem + ".meta.json").write_text(
                json.dumps({"description": desc, "finished": finished})
            )
            mt = time.time() - ago_s
            os.utime(sub_jsonl, (mt, mt))


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a synthetic cctop demo directory.")
    parser.add_argument("dest", type=Path, help="target directory (e.g. /tmp/cctop-demo)")
    parser.add_argument("--pid", type=int, default=os.getppid(), help="live PID to stamp sessions")
    args = parser.parse_args()
    populate(args.dest, pid=args.pid)


if __name__ == "__main__":
    main()

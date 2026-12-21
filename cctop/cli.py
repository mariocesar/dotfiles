"""Top for Claude Code: live and recent sessions, their subagents and workflows, with a
following transcript. Keys resume a session or go to its terminal."""

import sys
import argparse
import os
from pathlib import Path
import shlex
import signal

from .config import CLAUDE_DIR, CONFIG_DIR, GIVEN
from .records import age, tilde
from .sessions import HOSTS_FILE, attention_line, fetch_remote, hosts, scan


def main() -> None:  # noqa: C901
    parser = argparse.ArgumentParser(
        description=__doc__,
        parents=[CONFIG_DIR],
        epilog=f"Sessions on other machines show up live when {tilde(str(HOSTS_FILE))}"
        " lists their ssh hosts, one per line.",
    )
    parser.add_argument(
        "-a", "--all", action="store_true", help="also list finished workflows and idle subagents"
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="only live sessions, blocked first, then waiting for you, then working;"
        " into a pipe, one line each: state, age, project, title",
    )
    parser.add_argument(
        "--format",
        choices=["tmux"],
        help="print what asks for you now as one line for tmux's status bar",
    )
    parser.add_argument(
        "--print",
        metavar="SESSION",
        help="print a session's whole transcript as text: its path, its id or the start of its id",
    )
    args = parser.parse_args()
    if args.config_dir != GIVEN:
        parser.error("give -C DIR on its own, not joined to another option")
    piped = args.live and not sys.stdout.isatty()
    if args.format or args.print is not None or piped:
        # Ctrl-C and a closed pipe end a plain output quietly, as they end cat
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    if args.format:
        print(attention_line())
        return
    # Rich and Textual load only from here on: tmux asks every few seconds
    from .app import Cctop  # noqa: PLC0415
    from .render import safe, transcript_text  # noqa: PLC0415

    if args.print is not None:
        path = Path(args.print)
        if not path.is_file():
            sessions = (CLAUDE_DIR / "projects").glob("*/*.jsonl")
            found = [f for f in sessions if f.stem.startswith(args.print)]
            if len(found) != 1:
                raise SystemExit(f"cctop: {len(found) or 'no'} sessions start with {args.print!r}")
            path = found[0]
        for text in transcript_text(path, color=sys.stdout.isatty()):
            sys.stdout.write(text)
        return
    if piped:
        remote = {host: fetch_remote(host) for host in hosts()}
        (live,) = scan(show_all=False, query="", live_only=True, remote=remote)
        if note := live.info["note"][0].strip():
            print(f"cctop: {note}", file=sys.stderr)
        for session in live.children:
            i = session.info
            ago = age(i["since"]) if i["since"] else "-"
            fields = (i["attention"], ago, Path(i["cwd"]).name, i["title"])
            print("\t".join(" ".join(safe(f).plain.split()) for f in fields))
        return
    resume = Cctop(show_all=args.all, live_only=args.live).run()
    if not resume:
        return
    cwd, sid = resume
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    env = f"CLAUDE_CONFIG_DIR={shlex.quote(config)} " if config else ""
    print(f"cd {shlex.quote(cwd)} && {env}claude --resume {sid}")
    try:
        os.chdir(cwd)
    except OSError as e:
        raise SystemExit(f"cctop: {e}") from e
    os.execvp("claude", ["claude", "--resume", sid])  # noqa: S606, S607

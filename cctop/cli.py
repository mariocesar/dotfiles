"""Top for Claude Code: live and recent sessions, their subagents and workflows, with a
following transcript. Keys resume a session or go to its terminal."""

import sys
import os
from pathlib import Path
import shlex
import signal

import click


@click.group(
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
    help=__doc__,
    epilog="Sessions on other machines show up live when ~/.config/cctop/hosts lists their ssh"
    " hosts, one per line.",
)
@click.option(
    "-C",
    "--config-dir",
    metavar="DIR",
    type=Path,
    help="Claude's config directory (default: $CLAUDE_CONFIG_DIR, else ~/.claude)",
)
@click.option(
    "-a", "--all", "show_all", is_flag=True, help="also list finished workflows and idle subagents"
)
@click.option(
    "--live",
    "live_only",
    is_flag=True,
    help="only live sessions, blocked first, then waiting for you, then working;"
    " into a pipe, one line each: state, age, project, title",
)
@click.option(
    "--format",
    "line_format",
    type=click.Choice(["tmux"]),
    help="print what asks for you now as one line for tmux's status bar",
)
@click.option(
    "--print",
    "session",
    metavar="SESSION",
    help="print a session's whole transcript as text: its path, its id or the start of its id",
)
@click.pass_context
def main(  # noqa: C901, PLR0912, PLR0913
    ctx: click.Context,
    *,
    config_dir: Path | None,
    show_all: bool,
    live_only: bool,
    line_format: str | None,
    session: str | None,
) -> None:
    if config_dir:
        if not config_dir.expanduser().is_dir():
            raise SystemExit(f"cctop: no directory {config_dir}")
        # in the environment, so a claude started from here looks there too
        os.environ["CLAUDE_CONFIG_DIR"] = str(config_dir.expanduser().absolute())
    if ctx.invoked_subcommand:
        return
    # imported here, and in each command: the paths in config hang from -C
    from .config import CLAUDE_DIR  # noqa: PLC0415
    from .records import age  # noqa: PLC0415
    from .sessions import attention_line, fetch_remote, hosts, scan  # noqa: PLC0415

    piped = live_only and not sys.stdout.isatty()
    if line_format or session is not None or piped:
        # Ctrl-C and a closed pipe end a plain output quietly, as they end cat
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    if line_format:
        print(attention_line())
        return
    # Rich and Textual load only from here on: tmux asks every few seconds
    from .app import Cctop  # noqa: PLC0415
    from .render import safe, transcript_text  # noqa: PLC0415

    if session is not None:
        path = Path(session)
        if not path.is_file():
            sessions = (CLAUDE_DIR / "projects").glob("*/*.jsonl")
            found = [f for f in sessions if f.stem.startswith(session)]
            if len(found) != 1:
                raise SystemExit(f"cctop: {len(found) or 'no'} sessions start with {session!r}")
            path = found[0]
        for text in transcript_text(path, color=sys.stdout.isatty()):
            sys.stdout.write(text)
        return
    if piped:
        remote = {host: fetch_remote(host) for host in hosts()}
        (live,) = scan(show_all=False, query="", live_only=True, remote=remote)
        if note := live.info["note"][0].strip():
            print(f"cctop: {note}", file=sys.stderr)
        for item in live.children:
            i = item.info
            ago = age(i["since"]) if i["since"] else "-"
            fields = (i["attention"], ago, Path(i["cwd"]).name, i["title"])
            print("\t".join(" ".join(safe(f).plain.split()) for f in fields))
        return
    resume = Cctop(show_all=show_all, live_only=live_only).run()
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

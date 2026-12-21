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
    help="only live sessions, blocked first, then waiting for you, then working",
)
@click.option(
    "--format",
    "line_format",
    type=click.Choice(["tmux"]),
    help="print what asks for you now as one line for tmux's status bar",
)
@click.pass_context
def main(
    ctx: click.Context,
    *,
    config_dir: Path | None,
    show_all: bool,
    live_only: bool,
    line_format: str | None,
) -> None:
    if config_dir:
        if not config_dir.expanduser().is_dir():
            raise SystemExit(f"cctop: no directory {config_dir}")
        # in the environment, so a claude started from here looks there too
        os.environ["CLAUDE_CONFIG_DIR"] = str(config_dir.expanduser().absolute())
    if line_format or ctx.invoked_subcommand:
        # Ctrl-C and a closed pipe end a plain output quietly, as they end cat
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    if ctx.invoked_subcommand:
        return
    # imported here, and in each command: the paths in config hang from -C
    if line_format:
        # tmux asks every few seconds, so Rich and Textual don't load for it
        from .sessions import attention_line  # noqa: PLC0415

        print(attention_line())
        return
    from .app import Cctop  # noqa: PLC0415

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


@main.command()
def live() -> None:
    """Print the live sessions, one line each: state, age, project, title.

    Blocked first, then waiting for you, then working.
    """
    from .records import age  # noqa: PLC0415
    from .render import safe  # noqa: PLC0415
    from .sessions import fetch_remote, hosts, scan  # noqa: PLC0415

    remote = {host: fetch_remote(host) for host in hosts()}
    (group,) = scan(show_all=False, query="", live_only=True, remote=remote)
    if note := group.info["note"][0].strip():
        print(f"cctop: {note}", file=sys.stderr)
    for session in group.children:
        i = session.info
        ago = age(i["since"]) if i["since"] else "-"
        fields = (i["attention"], ago, Path(i["cwd"]).name, i["title"])
        print("\t".join(" ".join(safe(f).plain.split()) for f in fields))


@main.command("print")
@click.argument("session")
def print_transcript(session: str) -> None:
    """Print a session's whole transcript as text.

    SESSION is its path, its id or the start of its id.
    """
    from .config import CLAUDE_DIR  # noqa: PLC0415
    from .render import transcript_text  # noqa: PLC0415

    path = Path(session)
    if not path.is_file():
        sessions = (CLAUDE_DIR / "projects").glob("*/*.jsonl")
        found = [f for f in sessions if f.stem.startswith(session)]
        if len(found) != 1:
            raise SystemExit(f"cctop: {len(found) or 'no'} sessions start with {session!r}")
        path = found[0]
    for text in transcript_text(path, color=sys.stdout.isatty()):
        sys.stdout.write(text)

---
name: audit
description: Read-only health audit of this machine, Linux (Arch/CachyOS + niri) or macOS, with its Neovim and Claude Code setups. Runs bundled scripts that check, gather and summarize, then returns a ranked list of issues, and applies the fixes the user approves.
argument-hint: "[window like 3d or 12h, or what to look at closely]"
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_SKILL_DIR}/scripts/doctor":*), Bash("${CLAUDE_SKILL_DIR}/scripts/gather-facts":*), Bash("${CLAUDE_SKILL_DIR}/scripts/summarize-logs":*), Bash(journalctl:*), Bash(coredumpctl list:*), Bash(coredumpctl info:*), Bash(systemctl status:*), Bash(systemctl --user status:*), Bash(systemctl cat:*), Bash(systemctl --user cat:*), Bash(last:*), Bash(pacman -Qi:*), Bash(tailscale status:*), Bash(resolvectl status:*), Bash(/usr/bin/log show:*), Bash(git unpushed:*)
---

# /audit

Arguments: `$ARGUMENTS`. A window like `3d` goes to `summarize-logs`. Anything
else is what to look at closely.

## Gather

Run the three scripts at once, in one message. They only read, they know the OS,
and they print little, so read all of it.

```sh
"${CLAUDE_SKILL_DIR}/scripts/doctor"
"${CLAUDE_SKILL_DIR}/scripts/gather-facts"
"${CLAUDE_SKILL_DIR}/scripts/summarize-logs"
```

- `doctor` runs the checks with a right answer. `bad` is wrong, with the fix
  when it is known. `unknown` could not be checked, which is not a pass. `ok`
  passed. `doctor PART` runs one part, like `doctor network`.
- `gather-facts` prints what has no right answer. You judge it.
- `summarize-logs` groups warnings and errors: count, last seen, pattern. macOS
  logs can take minutes: if they do, use `1d` and say the window shrank.

## Principles

1. **Change nothing until the user approves it.** The audit ends with a list.
2. **The scripts find, you diagnose.** Don't repeat their checks by hand. Before
   naming a cause, read the lines behind it: `journalctl --since -7d -g 'TEXT'
   -n 20`, `systemctl status UNIT`, or `/usr/bin/log show --last 1h --predicate
   '…'` on macOS, where a bare `log` is a zsh builtin. A cause is *likely* until
   verified.
3. **Memory first.** What is already diagnosed or accepted is *known*: one line,
   unless it got worse.
4. **Old is not current.** A count over 7 days may be something already fixed.
   Look at when it was last seen.
5. **Rank by harm**, then by what still happens, how often, and how cheap the
   fix is:
   1. Critical: data loss, failing hardware, exposure, crashes.
   2. Broken: something the user relies on doesn't work.
   3. Degraded or pending: a reboot or merge owed, slowness, a disk filling.
   4. Noise: no visible effect. Worth fixing only when cheap, to keep the next
      audit readable. Disk space to reclaim is usually here.
6. **Fix where the cause lives, and no wider.** Name the place: a package, a
   file in `/etc`, a dotfiles path, firmware, hardware.
7. **Look past the scripts** at what they can't judge, such as a listener nobody
   can explain, or a Claude hook that does heavy work on every tool call.
8. **Keep this file lean.** When you check something by hand that has a right
   answer, propose it as a `doctor` check instead of writing it here.

## Report

```
## Audit — <window the logs really cover>

1. <title>  [tier] [still happening | stale]
   Evidence: <count, rate, one sample line>
   Cause: <where it lives; likely | verified>
   Fix: <one concrete step>  (needs root: yes | no)
…

Known: <one line each>
Clean: <in one line>
Run in a terminal, needs root: <the commands doctor printed>
Could be a check: <only if something came up>
```

End by asking which to fix.

## Fix

For each one the user picks, read what the fix touches first, because a
suggested fix is a starting point. Apply it, then run that `doctor` part again
to confirm. There is no passwordless sudo, and `!` can't ask for one, so give
root commands to paste in a terminal.

If the user accepts an issue instead, save that in memory. If a check now
expects the wrong thing, correct the check.

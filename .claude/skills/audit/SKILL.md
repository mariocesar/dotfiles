---
name: audit
description: Read-only health audit of this machine — Arch/CachyOS + niri on Linux, MacBook Pro on macOS — plus the Neovim and Claude Code setups on both — returning a ranked list of issues to work on. Detects the OS and runs the matching checks.
argument-hint: "[window, e.g. -3d on Linux or 3d on macOS]"
disable-model-invocation: true
allowed-tools: Bash(uname:*), Bash(journalctl:*), Bash(systemctl --failed:*), Bash(systemctl --user --failed:*), Bash(systemctl list-timers:*), Bash(systemctl --user list-timers:*), Bash(systemctl is-active:*), Bash(systemctl show:*), Bash(coredumpctl:*), Bash(systemd-analyze:*), Bash(jq:*), Bash(sensors:*), Bash(pacdiff -o), Bash(checkupdates), Bash(yay -Qua), Bash(pacman -Qqo:*), Bash(fwupdmgr get-updates:*), Bash(df:*), Bash(free:*), Bash(ss:*), Bash(/usr/bin/log:*), Bash(launchctl list:*), Bash(last:*), Bash(nvram -p), Bash(pmset -g:*), Bash(system_profiler:*), Bash(softwareupdate --list), Bash(brew doctor), Bash(brew outdated), Bash(brew leaves), Bash(brew missing), Bash(brew cleanup -s --dry-run), Bash(pkgsync -n), Bash(sysupgrade -n), Bash(du:*), Bash(find:*), Bash(stat:*), Bash(sha256sum:*), Bash(mdfind:*), Bash(mdutil -s:*), Bash(vm_stat), Bash(memory_pressure), Bash(sysctl vm.swapusage), Bash(uptime), Bash(lsof:*), Bash(ps:*), Bash(ls:*), Bash(test:*), Bash(plutil -extract:*), Bash(pkgutil --pkgs:*), Bash(tmutil listlocalsnapshots:*), Bash(docker system df), Bash(docker ps:*), Bash(quickshell --private-check-compat), Bash(spctl --status), Bash(osascript:*), Bash(/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate), Bash(nvim --version), Bash(nvim --headless:*), Bash(mktemp:*), Bash(git -C:*), Bash(git unpushed:*), Bash(grep:*), Bash(sort:*), Bash(wc:*), Bash(which -a claude), Bash(claude --version), Bash(claude mcp list), Bash(npm ls -g:*), Bash(cat /sys/class/net/enp3s0/speed), Bash(ip -s link show:*), Bash(ip -6 addr show:*), Bash(ping -c10 -q 192.168.1.1), Bash(nmcli radio wifi), Bash(nmcli -g DHCP4.OPTION device show:*), Bash(tailscale status:*), Bash(pgrep -c notify-send)
---

# /audit

Run `uname -s` first. `Linux` → **Linux audit** below. `Darwin` → **macOS
audit** below. Follow only the matching section, but before its Rank step also
run **Repositories**, **Neovim** and **Claude Code** at the end, which apply to
both. Their findings go into the same ranked list.

**Read-only, on both.** Fix nothing, and don't ask to during the audit. There is
no passwordless sudo: list root-only checks at the end as `! <command>` for the
user to run.

`logdrain` is often not on the tool PATH; use `~/.cargo/bin/logdrain`.

Read memory for items already diagnosed or accepted (e.g. PSI IO inflated by
Ghostty's io_uring). Report them as *known*, not as new findings, unless they
got worse.

---

## Linux audit (Arch/CachyOS + niri)

Audit window: `$ARGUMENTS`, or `-7d` if empty. Call it `SINCE` below.

### 1. Hard failures

- `journalctl --list-boots | head -3`: journald is capped at 50M, so the window
  may be shorter than `SINCE`. Say so if it is.
- `systemctl --failed`; `systemctl --user --failed`
- `coredumpctl list --since SINCE`
- Unclean shutdowns: `{ last; last -f /var/log/wtmp.1; } | grep crash`, both
  files because logrotate splits them. Don't rely on the journal, where a
  crashed boot may already be rotated out. If it is still there, `journalctl -b
  <idx> -n 15 -o short-monotonic` shows how it ended.
- Restart loops, which `--failed` doesn't show: `journalctl --since SINCE -q -o
  cat -g 'restart counter is at' | cut -d: -f1 | sort | uniq -c | sort -rn |
  head`. More than about 10 for one unit is a finding.
- `journalctl _TRANSPORT=kernel -p 3 --since SINCE` (not `-k`, which implies
  `-b`): filesystem, NVMe, MCE and GPU errors go straight to tier 1.
- Out-of-memory kills: `journalctl _TRANSPORT=kernel --since SINCE -q -o cat -g
  'oom-kill:'`. `CONSTRAINT_MEMCG` is one group hitting its own limit, often a
  capped test; `CONSTRAINT_NONE` is the whole machine running out, tier 1.
- Pending reboot: `uname -r` vs `pacman -Q linux-cachyos`, and `head -1
  /proc/driver/nvidia/version` vs `pacman -Q nvidia-utils`. A mismatch is a
  reboot owed; `NVRM: API mismatch` in the journal is the same thing seen from
  the logs.

### 2. Journal patterns (logdrain)

First, which units fill the journal. One with most of the lines is what shortens
the window:

```sh
journalctl --since SINCE -o json --no-pager -q \
  | jq -r '._SYSTEMD_USER_UNIT // ._SYSTEMD_UNIT // .SYSLOG_IDENTIFIER // "?"' \
  | sort | uniq -c | sort -rn | head
```

System and user journals together, warning and above, grouped into templates:

```sh
journalctl -p 4 --since SINCE -o json --no-pager -q \
  | jq -c '{m: ((.PRIORITY // "?") + " " + (.SYSLOG_IDENTIFIER // ._COMM // "?") + ": " + (.MESSAGE|tostring)), t: (.__REALTIME_TIMESTAMP|tonumber)}' \
  | ~/.cargo/bin/logdrain --key m --time-key t --masks ipv4,uuid,hex32 --min-size 2 --format jsonl \
  | jq -r '[.size, (.eventRatePerMinute // 0 | . * 1000 | round / 1000), .eventLastSeen, .template[0:180]] | @tsv'
```

Session services (niri, dms, espanso, autostart apps) log to stdout at priority
5–6 with ANSI colours, so `-p 4` misses them:

```sh
journalctl --user -p 5..6 --since SINCE -o json --no-pager -q \
  | jq -c 'select(.MESSAGE|type=="string") | .MESSAGE |= gsub("\u001b\\[[0-9;]*m"; "")
           | select(.MESSAGE|test("WARN|ERROR|panic|fail"; "i"))
           | {m: ((._SYSTEMD_USER_UNIT // .SYSLOG_IDENTIFIER // "?") + ": " + .MESSAGE), t: (.__REALTIME_TIMESTAMP|tonumber)}' \
  | ~/.cargo/bin/logdrain --key m --time-key t --masks ipv4,uuid,hex32 --min-size 1 --format jsonl \
  | jq -r '[.size, .eventLastSeen, .template[0:180]] | @tsv'
```

For each template worth ranking, drill in before naming a cause: `journalctl
--since SINCE -g '<distinctive text>' -n 20`, and check whether `eventLastSeen` (epoch ms) is
recent (still happening) or stale.

### 3. System state

- Boot: `systemd-analyze`; `systemd-analyze blame | head -15`
- Timers: `systemctl list-timers --all`; `systemctl --user list-timers --all`.
  Look for `n/a` last runs.
- Packages: if `/var/lib/pacman/db.lck` exists, an upgrade is running, so run
  these after it ends. `pacdiff -o`; `checkupdates`; `yay -Qua` for the AUR,
  which `checkupdates` leaves out; `grep -iE 'warning|error' /var/log/pacman.log
  | tail -40`; `pacman -Qdtq`; `quickshell --private-check-compat` (exit 1:
  built against an older Qt, so rebuild `quickshell-git`)
- Backup: none exists, deferred on 2027-01-02. Report it as known, in one line,
  until memory says there is one; then its last good run should be under 7 days
  old.
- Copies in `/etc`: each file a hook copies there should match one in the repo.
  The polkit rule is always listed, since only root can read it:

  ```sh
  cd ~/.dotfiles; d=$(mktemp -d)
  find home/linux/.config -type f -exec sha256sum {} + | cut -c1-64 > "$d/repo"
  grep -ohE '/etc/[A-Za-z0-9_./@-]+' postinstall/linux/*.sh | sort -u | while read -r f; do
    sum=$(sha256sum "$f" 2>/dev/null | cut -c1-64)
    grep -qx "${sum:-none}" "$d/repo" || echo "differs, missing or unreadable: $f"
  done
  ```
- Programs run as root that no package owns, or that a user can replace:

  ```sh
  systemctl list-units --type=service --state=active --plain --no-legend | cut -d' ' -f1 | while read -r u; do
    [ -n "$(systemctl show -p User --value "$u")" ] && continue
    systemctl show -p ExecStart --value "$u" | grep -oP 'path=\K/[^ ;]+'
  done | sort -u | while read -r p; do
    [ "$(stat -Lc %U "$p")" = root ] && pacman -Qqo "$p" >/dev/null 2>&1 || echo "$(stat -Lc %U "$p") $p"
  done
  ```
- Firmware: `fwupdmgr get-updates`
- Hardware: `sensors`; `cat /proc/pressure/{cpu,memory,io}`; `df -h / /home
  /boot`; `free -h`; `journalctl --disk-usage`
- Exposure: `systemctl is-active ufw`; `ss -tulpn` for listeners not bound to
  loopback; `docker ps --format '{{.Names}} {{.Ports}}' | grep 0.0.0.0`, since
  Docker-published ports bypass UFW
- Wired link: `cat /sys/class/net/enp3s0/speed` should be `1000`; `100` means a
  bad cable or port. `ip -s link show enp3s0` should show no errors, and `ping
  -c10 -q 192.168.1.1` should stay under 1 ms.
- Wi-Fi radio: `nmcli radio wifi` should say `disabled` while tango is wired.
  The AX211 shares its 2.4 GHz radio with Bluetooth, and NetworkManager scans an
  idle card about every 7 minutes.
- IPv6: `ip -6 addr show dev enp3s0 scope global` should print nothing. IPv6 is
  off on purpose, in `99-local.conf` and the NetworkManager profile, because
  the ISP's IPv6 route is about 2.5× slower than IPv4. An address there means
  one of the two drifted.
- Router drift: `domain_name_servers` in `nmcli -g DHCP4.OPTION device show
  enp3s0` is what the router hands out: NextDNS `45.90.28.x 45.90.30.x`, then
  `8.8.8.8`, on purpose since January 2027. If the ISP's resolvers are back, the
  router lost its settings, likely through the ISP's TR-069 remote management.
  The lease renews about every 12 h, so a router change shows up here only after
  that.
- Tailscale: `tailscale status`. Each `# Health check` line is a finding. The
  "systemd-resolved and NetworkManager are wired together incorrectly" line
  comes from `/etc/resolv.conf` being a plain file, not the stub symlink. `tailscale
  status --json | jq -r '.Self, .Peer[]? | select(.KeyExpiry) | [.KeyExpiry[0:10],
  .HostName] | @tsv' | sort`: a key that expires within 30 days is a finding, since
  the machine drops off the tailnet until someone logs in on it.
- Syncthing conflicts: `find ~/.notes -name '*.sync-conflict-*'` should print
  nothing.
- Disk: `docker system df` (`docker-prune` reclaims it, named volumes apart);
  `du -sh /var/cache/pacman/pkg /var/lib/systemd/coredump`. About 25G of pacman
  cache is normal: `sysupgrade` keeps two versions.
- Cruft: `find /var/log -maxdepth 1 -type f -mtime +90`

### 4. Rank

Tiers, top to bottom:

1. **Critical**: risk of data loss, hardware fault, security exposure, crashes,
   unclean shutdowns.
2. **Broken**: something the user relies on doesn't work (failed unit,
   driver/API mismatch, audio or Bluetooth errors).
3. **Degraded / pending**: reboot pending, unmerged `.pacnew` with real changes,
   updates, slow boot, performance.
4. **Noise**: no visible effect. Worth fixing only when cheap, since silencing
   it keeps future audits readable.

Within a tier, rank higher when the issue is still happening, frequent, and
cheap to fix.

Name where the cause lives (package, `/etc` file, a dotfiles path, firmware,
hardware) and mark it *likely* unless you verified it. Don't prescribe a fix
wider than the diagnosed cause.

### Output

```
## Audit — <window actually covered>

1. <title>  [tier] [still happening | stale]
   Evidence: <count, rate, one sample line or command result>
   Cause: <where it lives; likely/verified>
   Next: <one concrete step>  (needs root: yes/no)
…

Known / accepted: <items from memory, one line each>
Clean: <checks that found nothing, one line>
Needs root, run yourself: `! sudo smartctl -H -A /dev/nvme0n1`, …
```

End by asking which item to work on.

---

## macOS audit

Audit window: `$ARGUMENTS`, or `3d` if empty. Call it `SINCE` below — it feeds
`log show --last SINCE`.

`log` is a zsh math builtin — always call `/usr/bin/log`, never bare `log`.

### 1. Hard failures

- `last reboot | head -3`: unified-log retention is disk-space-bounded, so the
  window may be shorter than `SINCE`. Say so if it is.
- `launchctl list | grep -vE '^[^[:space:]]+[[:space:]]+(0|Status)[[:space:]]'`
  — nonzero Status is a service that exited badly.
- Crash reports: `ls -lt ~/Library/Logs/DiagnosticReports/*.ips | head`. The
  system dir is root-only; list it under needs-root.
- Unclean shutdowns: interleave `last reboot | head -5` and `last shutdown |
  head -5`. A reboot with no shutdown between it and the previous boot is a
  crash or power loss.
- `nvram -p | grep -i panic` — panic flag from the last boot.
- `/usr/bin/log show --last SINCE --predicate 'messageType == 17' --style
  compact | head -40` — Faults are the macOS analog of `journalctl -p 3`; GPU,
  filesystem and driver faults go straight to tier 1.
- Pending restart: `softwareupdate --list` items marked `Action: restart` mean
  OS/firmware updates are owed a reboot.

### 2. Log patterns (logdrain)

Errors and Faults for the window, grouped into templates. ndjson timestamps are
strings, hence the strptime dance:

```sh
/usr/bin/log show --last SINCE --predicate 'messageType == 16 OR messageType == 17' --style ndjson 2>/dev/null \
  | jq -c 'select(.eventMessage != null) | {m: ((.messageType // "?") + " " + ((.processImagePath // "?") | split("/") | last) + ": " + (.eventMessage|tostring)), t: ((.timestamp | sub("\\.[0-9]+"; "") | strptime("%Y-%m-%d %H:%M:%S%z") | mktime) * 1000)}' \
  | ~/.cargo/bin/logdrain --key m --time-key t --masks ipv4,uuid,hex32 --min-size 2 --format jsonl \
  | jq -r '[.size, (.eventRatePerMinute // 0 | . * 1000 | round / 1000), .eventLastSeen, .template[0:180]] | @tsv' | sort -rn | head -30
```

`log show` gets slow past a few days; if the window drags, run it once at
`--last 1d` and say the window shrank.

For each template worth ranking, drill in before naming a cause: `/usr/bin/log
show --last 1h --predicate 'processImagePath CONTAINS "<name>"' --style compact
| head -20`, and check whether `eventLastSeen` (epoch ms) is recent (still
happening) or stale.

### 3. System state

- Homebrew: `brew doctor`; `brew outdated`; `brew missing`; `pkgsync -n` for
  Brewfile drift.
- Battery: `pmset -g batt`; `system_profiler SPPowerDataType | grep -E 'Cycle
  Count|Condition|Maximum Capacity'`.
- Thermal: `pmset -g therm` — any recorded warning level is a finding.
- Disk and memory: `df -h / /System/Volumes/Data`; `vm_stat | head -8`;
  `memory_pressure | tail -1`; `sysctl vm.swapusage`.
- Exposure: `/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate`;
  `lsof -iTCP -sTCP:LISTEN -n -P`. `rapportd`, `ControlCe`, `AirPlay` binding
  `*` is stock Apple behaviour — flag only unrecognized processes.
- Integrity: `spctl --status` (Gatekeeper); `mdutil -s /` (Spotlight).
- Zombies: `ps -axo stat,pid,comm | grep '^Z'`.

### 4. Reclaimable space & leftovers

Space is not breakage: findings here are tier 3 at most, usually tier 4.

- Cache/junk sweep: `du -sh ~/Library/Caches ~/Library/Logs ~/.Trash
  ~/Library/Developer/Xcode/DerivedData ~/Library/Developer/CoreSimulator ~/.npm
  ~/.pnpm-store ~/Library/Caches/Homebrew ~/.cargo/registry ~/go/pkg/mod
  ~/Library/Application\ Support/MobileSync/Backup 2>/dev/null`
- `brew cleanup -s --dry-run | tail -3` — reclaimable without deleting.
- `docker system df` — skip silently if the daemon is down.
- Stray installers: `find ~/Downloads \( -name '*.dmg' -o -name '*.pkg' \)
  -mtime +30 -exec ls -lh {} +`
- Project artifacts: `find ~/Projects -maxdepth 4 -type d \( -name node_modules
  -o -name target -o -name dist \) -prune -print 2>/dev/null | head -20` then
  `du -sh` the hits.
- Large files: `mdfind 'kMDItemFSSize > 1073741824' -onlyin ~ | head -15` —
  Spotlight, cheap; don't walk with `find`.
- APFS snapshots pinning space: `tmutil listlocalsnapshots /`
- Dangling launch agents: for each plist in `~/Library/LaunchAgents
  /Library/LaunchAgents /Library/LaunchDaemons`, `plutil -extract Program raw`
  (falling back to `ProgramArguments.0`) and `test -e` the binary. A missing
  binary, or a label from no app in `/Applications` or `~/Applications`, is a
  leftover.
- Login items: `osascript -e 'tell application "System Events" to get the name
  of every login item'` — flag ones for absent apps.
- Orphaned data, top-N by size only: biggest entries of `du -sh
  ~/Library/Application\ Support/* ~/Library/Containers/* 2>/dev/null | sort -rh
  | head -15` that match no installed app. Don't build a full reverse index.
- Stale receipts: `pkgutil --pkgs | head -40` entries for software no longer
  present.

### 5. Rank

Tiers, top to bottom:

1. **Critical**: risk of data loss, hardware fault, security exposure, crashes,
   unclean shutdowns.
2. **Broken**: something the user relies on doesn't work (failed unit,
   driver/API mismatch, audio or Bluetooth errors).
3. **Degraded / pending**: reboot pending, updates, slow boot, performance, disk
   filling.
4. **Noise**: no visible effect. Worth fixing only when cheap, since silencing
   it keeps future audits readable.

Within a tier, rank higher when the issue is still happening, frequent, and
cheap to fix.

Name where the cause lives (app, launchd plist, a dotfiles path, Homebrew
package, firmware, hardware) and mark it *likely* unless you verified it. Don't
prescribe a fix wider than the diagnosed cause.

### Output

```
## Audit — <window actually covered>

1. <title>  [tier] [still happening | stale]
   Evidence: <count, rate, one sample line or command result>
   Cause: <where it lives; likely/verified>
   Next: <one concrete step>  (needs root: yes/no)
…

Known / accepted: <items from memory, one line each>
Clean: <checks that found nothing, one line>
Needs root, run yourself: `! sudo sfltool dumpbtm`, `! diskutil verifyVolume /`, `! sudo pmset -g log | grep -i failure`, `! sudo ls -lt /Library/Logs/DiagnosticReports | head`
```

End by asking which item to work on.

---

## Repositories (both OSes)

- `git unpushed ~/Projects ~/.dotfiles` lists the repositories with work that is
  only on this machine. Report them as one finding, tier 1 while there is no
  backup: first how many have `none` as REMOTE, then the highest COMMITS and
  FILES. GONE is usually merged work, so give its total and don't rank it. The
  user reviews the repositories; the audit only reminds.

---

## Neovim (both OSes)

The config is `home/common/.config/nvim`, shared by both machines.
`lazy-lock.json` is a real file in `~/.config/nvim`, not tracked, so each
machine pins its own plugin commits.

- Version: `nvim --version | head -1`. It is a nightly build; checkhealth
  reports how far behind it is.
- Health, headless. Checkhealth is async on 0.12+, so wait for the buffer to
  stop growing before writing it:

  ```sh
  d=$(mktemp -d)
  nvim --headless -c checkhealth \
    -c 'lua local n=-1; vim.wait(150000, function() local c=vim.api.nvim_buf_line_count(0); local done=(c==n and c>10); n=c; return done end, 3000)' \
    -c "w! $d/health.txt" -c 'qa!' >/dev/null 2>&1
  grep -E '^- (❌|⚠️) ' "$d/health.txt" | sort | uniq -c | sort -rn
  ```

  `ERROR` lines are findings. Ignore `Graphics protocol: not supported by this
  terminal` (headless has no terminal). Missing ruby/perl/node providers are
  tier 4, fixed by `vim.g.loaded_<name>_provider = 0` if nothing uses them.
  Anything under `vim.deprecated` is a plugin or config line that breaks on a
  future release.
- Startup: run `nvim --headless --startuptime "$d/st.log" +qa` three times and
  read the `NVIM STARTED` line; take the median. Over 100 ms is a finding, and
  the slowest `sourcing`/`require` lines (`sort -k2 -rn`) name the cause.
- Lockfile drift: every plugin in `lazy-lock.json` should be checked out at its
  locked commit, and nothing should be installed that the lockfile doesn't list:

  ```sh
  cd ~/.config/nvim
  jq -r 'to_entries[] | "\(.key) \(.value.commit[0:8])"' lazy-lock.json | while read -r n c; do
    h=$(git -C ~/.local/share/nvim/lazy/"$n" rev-parse --short=8 HEAD 2>/dev/null)
    [ "$h" = "$c" ] || echo "drift $n lock=$c installed=${h:-missing}"
  done
  ls ~/.local/share/nvim/lazy | while read -r p; do jq -e --arg p "$p" 'has($p)' lazy-lock.json >/dev/null || echo "not in lock: $p"; done
  ```
- State growth: `du -sh ~/.local/state/nvim/* ~/.local/share/nvim/* | sort -rh`.
  A log over 50M (`lsp.log` grows without bound) is a finding.
- Mason: `ls ~/.local/share/nvim/mason/packages` should match the `servers` list
  in `lua/mariocesar/lsp.lua` one to one (mason-lspconfig maps `ts_ls` →
  `typescript-language-server` and so on). A package with no server is leftover
  disk, often ~95M each for the node-based ones.

---

## Claude Code (both OSes)

`~/.claude/settings.json` is a real file Claude rewrites; its `hooks` are owned
by `home/common/.claude/hooks.json` and merged in by
`postinstall/common/80-claude-hooks.sh`.

- Install: `claude --version`; `which -a claude`. The native installer links
  `~/.local/bin/claude` into `~/.local/share/claude/versions/`. A second real
  binary (e.g. `npm ls -g @anthropic-ai/claude-code` lists one) is a finding;
  the same path printed twice is not.
- Model pins: `jq '.model, .env.CLAUDE_CODE_SUBAGENT_MODEL'
  ~/.claude/settings.json`. A `model` or `CLAUDE_CODE_SUBAGENT_MODEL` naming an
  older model than the latest of its family (the Environment section of your
  system prompt lists them) is a finding: tier 3, cheap.
- Settings integrity: `jq empty ~/.claude/settings.json` must pass, and `jq -e
  --slurpfile h ~/.claude/hooks.json '.hooks == $h[0]' ~/.claude/settings.json`
  must print `true`; `false` means hooks drifted from the repo and `install.py`
  needs a run.
- MCP: `claude mcp list` (health-checks each server over the network, takes a
  few seconds). `✘ Failed to connect` is a finding: a server that can never work
  still lists its name and instructions in every session's context. `! Needs
  authentication` on a server never used is tier 4. `✔ Connected` can be stale
  for expired auth, so don't count it as proof.
- Status line runs on every redraw: time `statusLine.command` with `time (echo
  '{}' | sh -c '<cmd>')`; over 100 ms is a finding. Don't run hooks to time them
  (`notify.sh` pops a notification); read the scripts, and flag one on
  `PreToolUse`/`PostToolUse` that does network or heavy work, since it runs on
  every tool call.
- Notification waiters: `pgrep -c notify-send` should not exceed `ls
  $XDG_RUNTIME_DIR/claude-notification-*.pid | wc -l`, which is one `--wait`
  per live session. More means `notify.sh` is leaking waiters again. A "waiting
  for your input" that arrives about 60 s late is Claude's `idle_prompt` delay,
  not a fault. The instant notification comes from the `Stop` hook.
- Context size: `wc -l ~/.claude/CLAUDE.md AGENTS.md` and the project memory
  `MEMORY.md`. A CLAUDE.md over ~200 lines, or task-specific prose that belongs
  in a skill, is tier 4. `MEMORY.md` loads every session, so a line pointing to
  a missing memory file is noise to fix.
- Permissions: `jq -r '.permissions.allow[]' ~/.claude/settings.json | sort |
  uniq -d` (duplicates) and any `Bash(*)`-style blanket rule.
- Disk: `du -sh ~/.claude/{projects,debug,file-history,plugins}
  ~/.local/share/claude/versions; ls -l ~/.claude.json`. Transcripts older than
  `cleanupPeriodDays` mean cleanup isn't running: `find ~/.claude/projects -name
  '*.jsonl' -mtime +"$(jq '.cleanupPeriodDays // 30' ~/.claude/settings.json)" |
  wc -l`. `~/.claude.json` over
  1M is known to slow startup. Never suggest `cleanupPeriodDays: 0`, which
  disables transcripts instead of cleanup.

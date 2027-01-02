#!/bin/sh
set -eu

# Claude rewrites settings.json, so it can't be a symlink; its hooks are owned by hooks.json instead.
settings=~/.claude/settings.json
hooks=~/.claude/hooks.json
# notify.sh is the notifier; Claude's own channel makes Ghostty show every prompt a second time.
# Transcripts older than this are deleted (default 30 days), and cctop's history reads them.
# keep-status saves what the status line is told, for cctop's usage panel, and passes it on.
# A worktree starts from the remote's default branch unless told head, and misses unpushed commits.
# The subagent model is an alias, which follows new versions; a full model ID goes stale.
filter='.hooks = $hooks[0] | .preferredNotifChannel = "notifications_disabled" | .cleanupPeriodDays = 60
    | .worktree.baseRef = "head" | .env.CLAUDE_CODE_SUBAGENT_MODEL = "sonnet"
    | .statusLine = {type: "command", command: "~/.local/bin/keep-status | bash ~/.claude/statusline-command.sh"}'

[ -f "$settings" ] || echo '{}' > "$settings"

if jq -e --slurpfile hooks "$hooks" "($filter) == ." "$settings" >/dev/null; then
    echo "Claude hooks already match $hooks"
    exit 0
fi

trap 'rm -f "$settings.tmp"' EXIT
echo "Replacing Claude hooks with $hooks"
jq --slurpfile hooks "$hooks" "$filter" "$settings" > "$settings.tmp"
mv "$settings.tmp" "$settings"

#!/bin/sh
# Notification hook: show Claude's notifications as a DMS notification, one per session.
set -eu

event=$(cat)
session=$(printf '%s' "$event" | jq -r '.session_id')
windowfile="${XDG_RUNTIME_DIR:-/tmp}/claude-window-$session"
idfile="${XDG_RUNTIME_DIR:-/tmp}/claude-notification-$session"
pidfile="${XDG_RUNTIME_DIR:-/tmp}/claude-notification-$session.pid"
stoppedfile="${XDG_RUNTIME_DIR:-/tmp}/claude-stopped-$session"

hook=$(printf '%s' "$event" | jq -r '.hook_event_name')

if [ "$hook" = SessionEnd ]; then
    [ -f "$pidfile" ] && pkill -P "$(cat "$pidfile")" -x notify-send || true
    rm -f "$windowfile" "$idfile" "$pidfile" "$stoppedfile"
    exit 0
fi

# Ghostty is single-instance, so the window can't be found by pid; remember the one focused when the session starts or a prompt is sent.
if [ "$hook" = SessionStart ] || [ "$hook" = UserPromptSubmit ]; then
    rm -f "$stoppedfile"
    [ -n "${NIRI_SOCKET:-}" ] && niri msg --json focused-window | jq -r '.id // empty' > "$windowfile"
    exit 0
fi

project=$(printf '%s' "$event" | jq -r '.cwd | split("/") | last')
window=$(cat "$windowfile" 2>/dev/null || true)

if [ "$hook" = Stop ]; then
    # Its window in front means the reply is already seen; the idle notification 60 s later stays as the fallback.
    if [ -n "$window" ] && [ -n "${NIRI_SOCKET:-}" ] &&
        [ "$(niri msg --json focused-window | jq -r '.id // empty')" = "$window" ]; then
        exit 0
    fi
    if [ -n "${TMUX_PANE:-}" ] &&
        tmux list-clients -F '#{pane_id} #{client_flags}' 2>/dev/null | grep -q "^$TMUX_PANE .*focused"; then
        exit 0
    fi
    : > "$stoppedfile"
    message=Finished
    urgency=normal
else
    message=$(printf '%s' "$event" | jq -r '.message')
    # Prompts that block Claude stay on screen until handled; the idle one only repeats a Stop already shown.
    case $(printf '%s' "$event" | jq -r '.notification_type') in
        idle_prompt) [ ! -f "$stoppedfile" ] || exit 0; urgency=normal ;;
        permission_prompt|worker_permission_prompt|elicitation_dialog|elicitation_url_dialog|agent_needs_input) urgency=critical ;;
        *) urgency=normal ;;
    esac
fi

# Without a desktop session, as over ssh, nothing serves notifications; Ghostty shows OSC 777 on the machine it runs on.
if ! busctl --user status org.freedesktop.Notifications >/dev/null 2>&1; then
    jq -nc --arg title "Claude Code · $project" --arg message "$message" '{terminalSequence:
        "\u001b]777;notify;\($title | gsub("[[:cntrl:];]"; " "));\($message | gsub("[[:cntrl:]]"; " "))\u0007"}'
    exit 0
fi

# Reusing the session's notification id replaces its previous one instead of stacking.
id=$(cat "$idfile" 2>/dev/null || echo 0)
set -- -p -r "$id" -u "$urgency" -a "Claude Code" -i claude "Claude Code · $project" "$message"

# Neither a replace nor a DMS expiry closes a notification, so the previous waiter would block forever.
[ -f "$pidfile" ] && pkill -P "$(cat "$pidfile")" -x notify-send || true

if [ -z "$window" ]; then
    notify-send "$@" > "$idfile"
    exit 0
fi

# --wait blocks until the notification closes, so run it detached from the hook's timeout.
(
    notify-send --wait -A default=Focus "$@" | {
        read -r id && echo "$id" > "$idfile"
        read -r action && [ "$action" = default ] && niri msg action focus-window --id "$window"
    }
) >/dev/null 2>&1 &
echo $! > "$pidfile"

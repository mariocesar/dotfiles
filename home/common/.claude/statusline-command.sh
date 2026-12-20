#!/usr/bin/env bash
# Claude Code statusLine — shows:
#   - @hostname, only over ssh
#   - the current folder name (~ for $HOME)
#   - model display name + reasoning effort level
#   - context window usage (bar + %)
#   - Claude.ai 5-hour and 7-day (1w) rate-limit usage: % used, with time-to-reset when available
# It also keeps its input in $XDG_RUNTIME_DIR/claude-status-<session>.json, for cctop's usage panel.
# Managed by the statusline-setup agent — ask Claude to update it rather than
# editing by hand, so ~/.claude/settings.json stays in sync.
set -u

input=$(cat)

# One jq call: each costs ~25 ms, and this runs on every redraw.
IFS=$'\x1f' read -r sid cwd model effort ctx_pct h5_pct h5_left w1_pct w1_left dur_s < <(
  jq -r '
    def pct: tonumber? | [., 0] | max | round;
    def left: tonumber? | . - now | floor;
    [ .session_id,
      .workspace.current_dir // .cwd,
      .model.display_name,
      .effort.level,
      (.context_window.used_percentage | pct) // null,
      (.rate_limits.five_hour.used_percentage | pct) // null,
      (.rate_limits.five_hour.resets_at | left) // null,
      (.rate_limits.seven_day.used_percentage | pct) // null,
      (.rate_limits.seven_day.resets_at | left) // null,
      (.cost.total_duration_ms | tonumber? | . / 1000 | floor) // null
    ] | join("\u001f")' <<<"$input"
)

if [[ -n "$sid" ]]; then
  status="${XDG_RUNTIME_DIR:-/tmp}/claude-status-$sid.json"
  printf '%s\n' "$input" >"$status.tmp" && mv -f "$status.tmp" "$status"
fi

DIM='\033[2m'; RESET='\033[0m'; BOLD='\033[1m'
CYAN='\033[36m'; GREEN='\033[32m'; YELLOW='\033[33m'; RED='\033[31m'; MAGENTA='\033[35m'
sep="${DIM}|${RESET}"

# --- directory: just the current folder name, ~ for $HOME ---
if [[ "$cwd" == "$HOME" ]]; then
  dir_name="~"
else
  dir_name=${cwd##*/}
fi
dir_segment="${BOLD}${CYAN}${dir_name}${RESET}"

host_segment=""
if [[ -n "${SSH_CONNECTION:-}" ]]; then
  host_segment="${BOLD}${MAGENTA}@${HOSTNAME%%.*}${RESET}"
fi

# --- helpers ---
bar() {
  local pct=$1 width=10 filled empty out i
  filled=$(( (pct * width + 50) / 100 ))
  (( filled > width )) && filled=$width
  (( filled < 0 )) && filled=0
  empty=$(( width - filled ))
  out=""
  for ((i = 0; i < filled; i++)); do out+="#"; done
  for ((i = 0; i < empty; i++)); do out+="-"; done
  printf '%s' "$out"
}

pct_color() {
  local pct=$1
  if (( pct >= 85 )); then printf '%b' "$RED"
  elif (( pct >= 60 )); then printf '%b' "$YELLOW"
  else printf '%b' "$GREEN"
  fi
}

fmt_duration() {
  local secs=$1 d h m
  (( secs < 0 )) && secs=0
  d=$(( secs / 86400 )); h=$(( (secs % 86400) / 3600 )); m=$(( (secs % 3600) / 60 ))
  if (( d > 0 )); then printf '%dd%dh' "$d" "$h"
  elif (( h > 0 )); then printf '%dh%dm' "$h" "$m"
  else printf '%dm' "$m"
  fi
}

# --- model + reasoning effort ---
model_segment=""
if [[ -n "$model" ]]; then
  model_segment="${DIM}${model}${RESET}"
  if [[ -n "$effort" ]]; then
    case "$effort" in
      low)    effort_color="$GREEN" ;;
      medium) effort_color="$YELLOW" ;;
      high)   effort_color="${BOLD}${YELLOW}" ;;
      xhigh)  effort_color="$MAGENTA" ;;
      max)    effort_color="${BOLD}${RED}" ;;
      *)      effort_color="$DIM" ;;
    esac
    model_segment="${model_segment} ${effort_color}[${effort}]${RESET}"
  fi
fi

# --- context window usage ---
ctx_segment=""
if [[ -n "$ctx_pct" ]]; then
  ctx_color=$(pct_color "$ctx_pct")
  ctx_segment="${ctx_color}[$(bar "$ctx_pct")] ${ctx_pct}%${RESET}"
fi

# --- 5-hour rate limit ---
h5_segment=""
if [[ -n "$h5_pct" ]]; then
  h5_color=$(pct_color "$h5_pct")
  h5_segment="${DIM}5h${RESET} ${h5_color}${h5_pct}%${RESET}"
  if [[ -n "$h5_left" ]]; then
    h5_segment="${h5_segment} ${DIM}($(fmt_duration "$h5_left"))${RESET}"
  fi
fi

# --- 7-day (1w) rate limit ---
w1_segment=""
if [[ -n "$w1_pct" ]]; then
  w1_color=$(pct_color "$w1_pct")
  w1_segment="${DIM}1w${RESET} ${w1_color}${w1_pct}%${RESET}"
  if [[ -n "$w1_left" ]]; then
    w1_segment="${w1_segment} ${DIM}($(fmt_duration "$w1_left"))${RESET}"
  fi
fi

# --- session duration ---
dur_segment=""
if [[ -n "$dur_s" ]]; then
  dur_segment="${DIM}up $(fmt_duration "$dur_s")${RESET}"
fi

# --- assemble, skipping any segment whose data was unavailable ---
segments=()
[[ -n "$host_segment" ]] && segments+=("$host_segment")
[[ -n "$dir_segment" ]] && segments+=("$dir_segment")
[[ -n "$model_segment" ]] && segments+=("$model_segment")
[[ -n "$ctx_segment" ]] && segments+=("$ctx_segment")
[[ -n "$h5_segment" ]] && segments+=("$h5_segment")
[[ -n "$w1_segment" ]] && segments+=("$w1_segment")
[[ -n "$dur_segment" ]] && segments+=("$dur_segment")

out="${BOLD}${GREEN}>${RESET} "
first=true
for s in "${segments[@]}"; do
  if $first; then
    out+="$s"
    first=false
  else
    out+=" ${sep} $s"
  fi
done

printf '%b\n' "$out"

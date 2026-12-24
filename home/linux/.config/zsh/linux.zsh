# Open a file or URL in its default app.
function o() { setsid -f xdg-open "$@" >/dev/null 2>&1; }

# Turn sleep off for remote work, or back on.
function caffeinate() {
  # setsid makes inhibit a group leader, so killing the group takes sleep too
  local pid=$(pgrep -xf 'systemd-inhibit --what=sleep --why=remote work sleep infinity')
  if [[ -n $pid ]]; then
    kill -- -"$pid" && echo "caffeinate off"
  else
    setsid -f systemd-inhibit --what=sleep --why="remote work" sleep infinity >/dev/null
    echo "caffeinate on"
  fi
}

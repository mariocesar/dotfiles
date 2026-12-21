# Capture worldclock with a public demo city config.
Output "/tmp/vhs-worldclock.gif"
Source uses/tapes/settings.tape
Set Width 900
Set Height 640

Hide
Type "mkdir -p /tmp/vhs-xdg/worldclock && cp uses/tapes/worldclock-config.toml /tmp/vhs-xdg/worldclock/config.toml" Enter
Type "tput civis; clear; XDG_CONFIG_HOME=/tmp/vhs-xdg home/common/.local/bin/worldclock --format ansi; read -rs" Enter
Sleep 1s
Show

Screenshot uses/assets/worldclock.png
Sleep 200ms

Hide
Enter
Sleep 100ms

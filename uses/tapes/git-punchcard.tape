# Capture git-punchcard on this public dotfiles repo.
Output "/tmp/vhs-git-punchcard.gif"
Source uses/tapes/settings.tape
Set Width 1140
Set Height 420

Hide
Type "tput civis; clear; home/common/.local/bin/git-punchcard; read -rs" Enter
Sleep 1.2s
Show

Screenshot uses/assets/git-punchcard.png
Sleep 200ms

Hide
Enter
Sleep 100ms

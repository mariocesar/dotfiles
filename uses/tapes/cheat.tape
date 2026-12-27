# Capture the :Cheat popup over the config it documents.
Output "/tmp/vhs-cheat.gif"
Source uses/tapes/nvim-settings.tape
Set Width 900
Set Height 520

Hide
Type "XDG_STATE_HOME=/tmp/vhs-nvim nvim home/common/.config/nvim/lua/mariocesar/init.lua -c Cheat" Enter
Sleep 2s
Show

Screenshot uses/assets/cheat.nvim.png
Sleep 200ms

Hide
Type ":qa!" Enter
Sleep 100ms

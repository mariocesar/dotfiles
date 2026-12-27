# Capture the Procfile colors on a sample.
Output "/tmp/vhs-procfile.gif"
Source uses/tapes/nvim-settings.tape
Set Width 900
Set Height 440

Hide
Type "XDG_STATE_HOME=/tmp/vhs-nvim nvim uses/tapes/Procfile.sample" Enter
Sleep 2s
Show

Screenshot uses/assets/procfile.nvim.png
Sleep 200ms

Hide
Type ":qa!" Enter
Sleep 100ms

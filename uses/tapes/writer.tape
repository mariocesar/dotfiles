# Capture writer.nvim.png while drafting + the click-to-play writer.nvim.webp, on an invented text.
Output uses/assets/writer.nvim.webp
Source uses/tapes/nvim-settings.tape
Set Width 1280
Set Height 720
Set Framerate 15

Hide
# A copy, because nvim-autosave writes to it.
Type "mkdir -p /tmp/vhs-writer && cp uses/tapes/writer-sample.md /tmp/vhs-writer/bread.md" Enter
Type "XDG_STATE_HOME=/tmp/vhs-nvim nvim-autosave /tmp/vhs-writer/bread.md -c WriterMode" Enter
Sleep 2.5s
Show
Sleep 1.2s

# The headings and their counts follow the cursor.
Type@60ms ":WriterToc"
Enter
Sleep 600ms
Hide
Type ":"
Escape
Show
Sleep 400ms
Type "]]"
Sleep 500ms
Type "]]"
Sleep 500ms
Type "]]"
Sleep 900ms

# Drafting dims the rest.
Type "4j"
Sleep 500ms
Type "A"
Sleep 600ms
Type@55ms " Go for a walk, read, sleep in -- the dough"
Screenshot uses/assets/writer.nvim.png
Type@55ms " will not notice."
Sleep 700ms

# Reviewing brings the marks and the counts back.
Escape
Sleep 1.4s
Type "]s"
Sleep 900ms
Type "z="
Sleep 1.4s
Enter
Sleep 1.4s

Hide
Type ":qa!" Enter
Sleep 100ms

# Capture static cctop.png + animated click-to-play cctop.webp against a synthetic fixture.
Output uses/assets/cctop.webp
Source uses/tapes/settings.tape
Set Width 1280
Set Height 740
Set Padding 12
Set Framerate 15

Hide
Type "mkdir -p /tmp/vhs-cctop-home && python3 uses/tapes/cctop-fixture.py /tmp/vhs-cctop-demo --pid $$" Enter
Sleep 300ms
Type "UV_CACHE_DIR=${UV_CACHE_DIR:-$HOME/.cache/uv} XDG_DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share} HOME=/tmp/vhs-cctop-home TERM_PROGRAM=ghostty home/common/.local/bin/cctop -C /tmp/vhs-cctop-demo" Enter
Sleep 3.5s
Show

Screenshot uses/assets/cctop.png
Sleep 1.2s

# Step through the live sessions so the transcript pane updates.
Type "k"
Sleep 1.4s
Type "j"
Sleep 700ms
Type "j"
Sleep 500ms
Type "j"
Sleep 1.4s
Type "k"
Sleep 500ms
Type "k"
Sleep 1.2s

Hide
Type "q"
Sleep 300ms

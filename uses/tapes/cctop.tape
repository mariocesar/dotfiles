# Capture cctop running against a synthetic, public-safe Claude Code fixture.
Output "/tmp/vhs-cctop.gif"
Source uses/tapes/settings.tape
Set Width 1280
Set Height 740
Set Padding 12

Hide
Type "mkdir -p /tmp/vhs-cctop-home && python3 uses/tapes/cctop-fixture.py /tmp/vhs-cctop-demo --pid $$" Enter
Sleep 300ms
Type "UV_CACHE_DIR=${UV_CACHE_DIR:-$HOME/.cache/uv} HOME=/tmp/vhs-cctop-home home/common/.local/bin/cctop -C /tmp/vhs-cctop-demo" Enter
Sleep 2.5s
Show

Screenshot uses/assets/cctop.png
Sleep 300ms

Hide
Type "q"
Sleep 300ms

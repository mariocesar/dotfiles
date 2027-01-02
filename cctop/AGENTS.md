# AGENTS.md

cctop is the package behind the `cctop` command, entered by the uv script in
`home/common/.local/bin/cctop`. The repo root `AGENTS.md` still applies. This
file adds what is specific to cctop.

- `TELOS.md` says what cctop is for. Check a change to what the list shows,
  orders or hides against it.
- `ONTOLOGY.md` has the few words the telos depends on. They are working words:
  when one is wrong, change it there.

nvim's ergonomics are valued where they help the owner move efficiently: the
movements are already known. Give a new movement nvim's key before inventing one.

The open session's panel keeps two questions apart: its top border has the tabs,
what of the session is shown, and its bottom border how the open tab shows it.
Another view of a session is another tab, never a level of detail. The keys go
from the list to the panel only when the owner takes them there, with Enter, Tab,
`z` or a click. Esc and `q` go back one step, and `q` quits only from the list.
`/` looks in what has the keys. What the border says can also be clicked.

Show a thing only when it is useful to know, never by default: context length
when it is nearly full, the cache when it is about to go cold, a branch when it
is not the default one.

In the list a state is a mark in a color, in the words of `ONTOLOGY.md`, the
same for a session and for what runs under it: `■` red is blocked, `❯` yellow
is your turn, magenta is waiting and cyan is detached, a green circle is
running, `·` dim is silent, and `✓`, done, has no color. The circle is filled,
`●`, on a session and in outline, `○`, on what runs under one. A mark with thin strokes is hard
to notice. The word for a state is in the header's counts and the open
session's info bar, not in the row. A kind is told by its shape.

A Nerd Font glyph is drawn only on a terminal known to carry it; elsewhere a
standard character or a short word stands in. A character that falls back to an
emoji font fills its cell and shouts: check which font draws it first, with
`ghostty +show-face`.

`TELOS.md` lists what is still open. An open item is the owner's to decide: ask,
don't settle it in code. A change that settles one updates the file with it.

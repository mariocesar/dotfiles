---
name: note
description: Write or update a note in the user's notes library, ~/.notes — a plan, review, research write-up, decision or handoff for another session. Use for /note and when the user asks to write something up as a note, save findings for later, or leave a handoff.
argument-hint: "[what to write up, or the note to update]"
---

Write or update one note in the user's notes library: `$ARGUMENTS`. With no
argument, write up what this session just found or decided.

The reader starts cold: the user in a few months, or another session that has
none of this conversation.

## Where it goes

- What belongs to this project: its notebook, `notes path`.
- What applies across projects: `notes -n global path`.
- A handoff for a session in another project: that project's notebook. Run
  `notes path` from its directory.
- One note per topic, `<topic>.md` in kebab-case at the notebook's root. Look
  first (`notes list`, then `rg --hidden <term> ~/.notes`) and update the note
  that already covers it instead of writing a second one.
- `notes.md` and the dated journal files are the user's own: leave them unless
  the user names them.

## Shape

- The title says the conclusion or the job, not the subject: `IPv6 on the new
  ISP: works, but slower than IPv4`, not `IPv6 notes`.
- The first paragraph is the state and its date: what was done, what is
  decided, what is pending. Absolute dates.
- If the reader has something to do, the steps come next, numbered, with the
  exact commands and where to run them.
- Then what backs it: measurements, log lines, what was ruled out and why.
  Decided and not decided sit under separate headings.
- Each fact has one home. Say it where the reader needs it and link to it from
  anywhere else, another note included.
- Everything needed to act is written out: full paths, host names, versions.
  Nothing points back at "this session".
- Headings name what the section holds in this note. No fixed template, and no
  section that would be empty.

## Updating

A note says what is true now. Change the text, the title if the conclusion
moved, and the date; do not append a log of changes. If the notebook keeps an
index (`README.md`), keep the note's line there current.

## After

Reply with the note's full path and one line: its state.

---
name: note
description: Add to, write, update or read the user's notes in ~/.notes, by project or in a named notebook — a one-line entry or todo, a full note (plan, review, research write-up, decision, handoff), or what a notebook says about something. Use for /note and for requests like "add a todo in my notes", "make a note about it", "update the notebook", "create a note in the notebook X", "what does my notebook X say about this", "read the todo about X", "what's pending on X".
argument-hint: "[what to add, write up, update or look up]"
---

Do this with the user's notes: `$ARGUMENTS`. With no argument, write up what
this session just found or decided.

The `notes` command finds the notebook, and the notes in it are plain Markdown
files. Run `notes --help` first and take the operations from it: resolving a
notebook, listing titles and names, searching. The zsh shortcuts it lists open
an editor or fzf: they are the user's, not yours.

## Which notebook

- "My notes", "the notebook", "the project's notes", `.notes`, or none named:
  this project's.
- "The notebook X", "my X notebook": the named one. List the names first, since
  a misspelled one is created without a word. If X isn't there, take the obvious
  match and say so, or ask before creating it.
- What applies across projects: `global`.
- A handoff for a session in another project: that project's, resolved from its
  directory.

A notebook may have a front page, a `README.md` or a `notes.md` that introduces
it or links its notes. Read it before writing there, and follow its layout, its
language and its list of notes. A `notes.md` of loose jottings is not one: it is
the user's own, so write in it only when they name it.

A `JOURNAL.md`, and the whole `journal` notebook, is private even from you: read
it only when they name it, and leave it out of every search, whatever form
`notes --help` shows:

```
rg --hidden -g '!JOURNAL.md' TERM "$(notes path)"
rg --hidden -g '!JOURNAL.md' -g '!journal/' TERM ~/.notes
```

## How much

Do the size asked for, not the next one up.

- **Entry**: "add a todo", "make a note entry", "note to remember X". Find the
  file, add one line in the user's words, done. Don't look into whether it is
  true, already done or explained somewhere: that is for whoever picks it up. It
  goes in with `notes todo --add "…"`, unless the notebook already keeps its
  todos elsewhere (`BACKLOG.md`, a todo heading in another note): then there, in
  that file's format. Something learned or reached that others would want to
  know goes in with `notes history --add "…"`, in one or two lines; `-n global`
  when it belongs to no project.
- **Note**: a plan, a finding, a decision, a handoff. The sections below.
- **Question**: "what does my notebook X say about this". Only read. Quote the
  lines and name their file, and keep what the notes say apart from what you
  infer. If they don't say, answer that.
- **Todo lookup**: "read the todo about X", "what's pending on X". Read the
  file `notes todo` prints, whole: it is short, and X may be worded another
  way. Then read the note the entry links to. Search the notebook only if no
  entry matches. Reply with the entry and the note's state, and offer the
  check or step it calls for instead of running it.

## A note

The reader starts cold: the user in a few months, or another session that has
none of this conversation.

One note per topic, `<topic>.md` in kebab-case at the notebook's root. Look at
the titles first, then search the library, and update the note that already
covers it instead of writing a second one.

- The title says the conclusion or the job, not the subject: `IPv6 on the new
  ISP: works, but slower than IPv4`, not `IPv6 notes`. Titles are how a note is
  found later.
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
moved, and the date; do not append a log of changes. Keep its line current in
the front page and in the `TODO.md`, if they list it.

"Update the notebook with today's status" means the notes and todos that today's
work touched. Write a new note only for work that none of them covers.

## After

Reply with the file's full path and one line: the entry added, or the note's
state.

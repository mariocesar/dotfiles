---
name: dream
description: Consolidate the current project's auto memory. Report only by default; `/dream apply` writes the changes.
argument-hint: "[apply]"
disable-model-invocation: true
---

Consolidate this project's auto memory: the directory your Memory instructions
name, with its `MEMORY.md` index and topic files. If this session has no such
directory, say so and stop.

Argument: `$ARGUMENTS`. Exactly `apply` writes the changes. Anything else,
including nothing, is report mode: change no file.

## Scope

- Write only inside that memory directory, plus the backup beside it.
- Never touch another project's memory, CLAUDE.md, rules, skills or code, even
  to fix something you found. Put it in the report.
- The file format and what belongs in memory come from your Memory
  instructions. Follow them; do not invent a layout.
- Check facts with file reads and read-only commands only.

## Phases

1. **Orient.** Read `MEMORY.md` and every topic file. Record the index's line
   and byte counts and the number of topic files.
2. **Check against reality.** Compare each entry with the current code, the
   CLAUDE.md files in effect and any rules. Mark it:
   - *stale*: the code or CLAUDE.md now says otherwise. Cite the file and line,
     or the command output.
   - *duplicate*: another entry, or CLAUDE.md, already says it.
   - *contradictory*: two entries disagree. Quote both.
   - *derivable*: it only restates code, git history or CLAUDE.md.

   An entry the repo can neither confirm nor deny (machine state, preferences,
   outside services) is kept. Missing evidence is not staleness.

   A topic file with no line in `MEMORY.md` is *unlisted*: the user removes a
   memory by deleting its index line, so the missing line is their decision,
   not an oversight. Never give it a line again.
3. **Consolidate.**
   - Merge duplicates into one file that keeps every fact and its why, and
     point `[[links]]` at the survivor.
   - Resolve contradictions in favor of the current code. Against CLAUDE.md,
     CLAUDE.md wins, unless the memory is dated later and corrects it
     explicitly: then change nothing and list it under unsure. A memory that
     records a correction from the user is not newer for that reason.
   - Turn relative dates into absolute ones, anchored on the entry's
     `modified` timestamp. Without an anchor, unsure.
   - Remove what is stale or derivable only with evidence you can cite.
     Without it, leave the entry and list it under unsure.
   - Delete the `.md` files phase 2 marked unlisted, not one a merge just made.
     Their evidence is the missing line. Any other file stays.
   - Leave entries that are fine as they are. No rewording.
4. **Re-index.** `MEMORY.md` ends as one line per topic file,
   `- [Title](file.md) — hook`, about 150 characters, with no content of its
   own; detail moves to the topic file. Every file that is left has a line and
   every line has a file. Stay well under 200 lines and 25KB.

## Promotion

Entries that read like standing rules, such as feedback repeated about the same
thing, are proposed for the user's CLAUDE.md, the project's CLAUDE.md or a rule
file: quote the proposed text and name the destination. Never apply them, and
keep the entry in memory.

## Apply

- If this conversation already holds a report, apply that report and nothing
  more. Otherwise run phases 1 and 2 first.
- Nothing to change: say so and write nothing.
- Before the first write, copy the directory with `cp -a` to a sibling named
  `<name>.bak-YYYYMMDD-HHMMSS`, beside it and never inside it, then compare
  the two with `diff -r`. Stop if either fails.
- Afterwards confirm that index and files match, no relative dates remain and
  the limits hold.

## Report

Short, with items numbered straight through so they can be answered by number:

- **Kept**: count only.
- **Merged**: which files into which.
- **Removed**: the entry and the evidence.
- **Unlisted**: `.md` files with no index line, which apply deletes.
- **Unsure**: the entry and what would settle it.
- **Proposed promotions**: the text and its destination.
- **Counts**: `MEMORY.md` lines and bytes, and topic files, before and after.

In report mode write "would" and give projected counts. If memory is already
tight, say so.

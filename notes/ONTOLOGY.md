# Ontology

The few words `TELOS.md` and the code depend on. They are working words: when
one gets in the way, change it here instead of working around it.

- **Library**: `~/.notes`, the directory every notebook is in. The filesystem is
  the database: nothing else records what exists.
- **Notebook**: a directory in the library.
  - *Home*: the notebook of a container, at the same path under `home/`.
  - *Named*: chosen by name from anywhere, under `named/`. `journal`, `global`
    or a host's name are ordinary names.
- **Container**: the directory a home notebook stands for: the root of the git
  repository, else the current directory. Every worktree of a repository has the
  main one as its container. Git finds it and says nothing about who it is.
- **Checkout**: the root of the worktree the shell is in: the container, or a
  linked worktree of it.
- **Identity**: what makes a notebook the same one everywhere: the container's
  path below `$HOME`, as the shell shows it, symlinks kept. It is never a hash,
  a flattened name or a git remote.
- **Note**: a Markdown file in a notebook, named for its topic in kebab-case,
  unless it is a special one.
- **Special note**: one that any notebook can have, one of each, at its root.
  Its name is a noun in capitals that says what is in it and what it is for.
  Anything temporary, or that a notebook has several of, is an ordinary note. It
  has a command with its name, which prints its path. The command's options add
  to it, in the place and format that note uses, and never change what is
  already written.
  - *Todo*, `TODO.md`: open work, or an index to the notes that hold it.
  - *Journal*, `JOURNAL.md`: what the owner did and thought, by date. It is the
    owner's own: agents read it only when it is named.
  - *History*, `HISTORY.md`: what someone who wasn't there would want to know,
    the newest day first: a milestone, a decision, a deploy, something learned.
    Mostly written by agents, one or two lines each; what needs more is a note
    of its own, linked.
- **Loose page**: `notes.md`, for what has no place yet. It has no stated
  purpose, so it is not a special note.
- **Entry**: what is added to a special note: a `- [ ]` line in a todo, text
  under the day's `## YYYY-MM-DD` heading in a journal, a `-` line under it in a
  history. An empty one waits for the owner to fill it in.
- **Link**: `.notes` in a checkout, pointing to its container's notebook, for
  tools that read only the project.
- **Shortcut**: a shell function that hands a path from notes to another tool.

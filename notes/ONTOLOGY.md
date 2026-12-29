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
- **Note**: a Markdown file in a notebook. It is named for its purpose, in
  capitals, when any notebook can have one, else for its topic, in kebab-case.
  - *Todo*: `TODO.md`, one per notebook, its open work.
  - *Ongoing*: `notes.md`, one per notebook, updated over time.
  - *Daily*: one file per day, in the journal.
- **Entry**: a `## HH:MM` heading in the daily note and what is written under
  it.
- **Link**: `.notes` in a checkout, pointing to its container's notebook, for
  tools that read only the project.
- **Shortcut**: a shell function that hands a path from notes to another tool.

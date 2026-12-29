# Principles and scope: AGENTS.md is authoritative.
#   The filesystem is the database; notebooks are folders, notes are Markdown files.
#   home/<path> preserves logical home-relative identity; named/<name> is explicit.
#   Git discovers the container, never its identity.
#   `file` is the loose page; `todo`, `journal` and `history` are the special notes.
#   `--add` puts an entry in its place and never changes what is written; --line says where.
#   Python resolves paths, creates files, and appends entries; never launches an editor.
#   Shell helpers compose paths with tools for editing, browsing, searching, and selection.
#   Mirrored dot-dirs (home/.ssh) are hidden: rg --hidden, fd -H, glow -a.
#   The editor is what `notes editor` prints: config.toml, else $EDITOR, else vi.
#   The viewer is a name in config.toml, else glow: `notes viewer` prints its command
#   to open a note, `notes preview` its command to render one into fzf's preview.
#   notesrc edits config.toml with $EDITOR, else vi: a broken config.toml breaks `notes editor`.
#   nb and ne are one fzf picker: nb views the note, ne edits it.
#   Completion for notes is Typer's, the app answers each Tab; the shortcuts' is here.
#   Load with eval "$(notes zsh)" after compinit for completion.

# Args pass through to `notes`, so `n -n global` edits the global notebook;
# except where the wrapped tool owns them: ns and nsa (rg pattern).

# Edit this notebook's notes.md, or the note named after it: n todo, n journal --add.
function n {
  local -a name insert
  zparseopts -D n:=name -name:=name
  local note=${1:-file} f at; shift -- $(( $# > 0 ))
  zparseopts -D -K n:=name -name:=name  # n todo -n NAME too, but nothing inside an entry's text
  name=(${name/#=/})  # --name=X leaves its = in the value
  local -a editor=(${=$(notes editor)})
  # an option adds an entry: open on its line, ready to write when it is empty
  (( $# )) && { at=+$(notes $name $note --line "$@") || return }
  # after the line, or nvim inserts at its start
  [[ ${@[-1]} == --add && $editor[1] == *nvim* ]] && insert=('+startinsert!')
  f=$(notes $name $note) && $editor $at $insert "$f"
}

# Edit the journal notebook's journal, from anywhere; --add opens it on a new line under today.
function nj { n -n journal journal "$@" }

# Search this notebook.
function ns { local d; d=$(notes path) && rg --hidden -i "$@" "$d" }

# Search the whole library.
function nsa { rg --hidden -i "$@" ~/.notes }

# Pick a note with fzf; enter opens it with `notes $1`.
function _notes_pick {
  local open=$1; shift
  local d; d=$(notes "$@" path) || return
  local preview; preview=$(notes preview) || return

  (
    cd "$d"
    fd -H -e md . |
      fzf \
        --prompt='note> ' \
        --preview="$preview {}" \
        --bind="enter:become($(notes $open) {})"
  )
}

# Pick a note to view.
function nb { _notes_pick viewer "$@" }

# Pick a note to edit.
function ne { _notes_pick editor "$@" }

# cd into the notebook.
function ncd { local d; d=$(notes "$@" path) && cd "$d" }

# Edit the config file.
function notesrc { local f; f=$(notes config) && ${=EDITOR:-vi} "$f" }

# Completion for notes: what `notes --show-completion zsh` prints, kept in step by the tests.
function _notes_completion {
  eval $(env _TYPER_COMPLETE_ARGS="${words[1,$CURRENT]}" _NOTES_COMPLETE=complete_zsh notes)
}

# Completion for the shortcuts: named notebooks for -n, --add for nj.
function _notes_names {
  local -a names=(~/.notes/named/*(N/:t))
  _describe notebook names
}

function _notes_shortcut {
  _arguments '(-n --name)'{-n,--name}'[a named notebook]:notebook:_notes_names'
}

function _notes_purpose {
  _arguments '(-n --name)'{-n,--name}'[a named notebook]:notebook:_notes_names' \
    '1:note:(todo journal history)' '--add[on a new entry, or with this text]' '2:text:'
}

function _notes_journal {
  _arguments '--add[on a new line under today, or with this text]' '1:text:'
}

if (( $+functions[compdef] )); then
  compdef _notes_journal nj
  compdef _notes_completion notes
  compdef _notes_purpose n
  compdef _notes_shortcut nb ne ncd
fi

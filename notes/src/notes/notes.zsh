# Principles and scope: AGENTS.md is authoritative.
#   The filesystem is the database; notebooks are folders, notes are Markdown files.
#   home/<path> preserves logical home-relative identity; named/<name> is explicit.
#   Git discovers the container, never its identity.
#   `file` is for ongoing notes; `todo` is open work; `today` is one file per day.
#   `today --entry` appends a local-time heading to that daily file.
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

# Edit this notebook's notes.md, or with todo last, its TODO.md.
function n {
  local -a note=(file)
  # -n todo is a notebook called todo
  [[ ${@[-1]} == todo && ${@[-2]} != (-n|--name) ]] && note=()
  local f; f=$(notes "$@" $note) && ${=$(notes editor)} "$f"
}

# Edit today's journal; nj --entry appends a time heading first.
function nj { local f; f=$(notes -n journal today "$@") && ${=$(notes editor)} "$f" }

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

# Completion for the shortcuts: named notebooks for -n, --entry for nj.
function _notes_names {
  local -a names=(~/.notes/named/*(N/:t))
  _describe notebook names
}

function _notes_shortcut {
  _arguments '(-n --name)'{-n,--name}'[a named notebook]:notebook:_notes_names'
}

function _notes_purpose {
  _arguments '(-n --name)'{-n,--name}'[a named notebook]:notebook:_notes_names' '1:note:(todo)'
}

function _notes_today {
  _arguments '--entry[append a local-time heading (## HH:MM)]'
}

if (( $+functions[compdef] )); then
  compdef _notes_today nj
  compdef _notes_completion notes
  compdef _notes_purpose n
  compdef _notes_shortcut nb ne ncd
fi

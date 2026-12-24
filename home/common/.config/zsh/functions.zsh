# === Helpers ===

# Print the usage and fail when no arguments follow it.
function _assert_arguments_provided() {
  # Usage: _assert_arguments_provided "<usage>" "$@" || return 1
  local usage=$1
  shift
  if [ $# -eq 0 ]; then
    echo "Usage: $usage"
    return 1
  fi
}

# Fail outside a git repository.
function _assert_inside_git() {
  if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Error: Not inside a git repository."
    return 1
  fi
}

# Run a command, expanding its first word when it is an alias.
function _run_with_aliases() {
  # "$@" skips aliases: they expand only at parse time and unquoted, hence the eval
  local cmd=${(q)1}
  (( $+aliases[$1] )) && cmd=$1
  eval "$cmd" "${(@q)@[2,-1]}"
}

# === Files ===

# Delete Python caches and .DS_Store files under the current directory.
function cleanup() {
  (
    set -ex
    find . -type d -name __pycache__ -prune -exec rm -rf {} +
    find . -type f \( -name .DS_Store -o -name "*.pyc" \) -delete
  )
}

# === Search ===

# Pick one of the piped files, with a preview, and open it in Neovim.
function fzf-edit() {
  # Usage: find . -type f | fzf-edit
  fzf --prompt='edit> ' $fzf_file_preview --bind 'enter:become(nvim -- {})'
}

# Pick from the piped lines and copy them to the clipboard.
function fzfcopy() {
  fzf --multi | copy
}

# Print the name of the current directory, or of its project with -p.
function here() {
  local dir="$PWD"

  case "$1" in -p|--project)
    while [ -n "$dir" ] && [ ! -e "$dir/.git" ]; do dir="${dir%/*}"; done ;;
  esac

  basename "${dir:-$PWD}"
}

# Complete the flag of here.
function _here() { _arguments '(-p --project)'{-p,--project}'[return the projects name based on path]'; }
compdef _here here

# === Git ===

# Amend the last commit, with the message given or in the editor.
function amend() {
  _assert_inside_git || return 1

  if (( $# )); then
    git commit --amend -m "$*"
  else
    git commit --amend
  fi
}

# List changed and created files under the current directory.
function gchanged() {
  _assert_inside_git || return 1

  {
    git diff --name-only --relative HEAD
    git ls-files --others --exclude-standard
  } | sort -u
}

# List untracked and ignored files, minus caches and dependencies.
function guntracked() {
  _assert_inside_git || return 1

  git ls-files --others | grep -v -E "\.venv|\.pyc|\..+_cache|\.terraform|node_modules|.cache"
}

# Commit the staged changes, starting from a message drafted by a local model.
function suggest-commit-message() {
  _assert_inside_git || return 1

  if [ -z "$(git diff --staged)" ]; then
    echo "Error: No staged content to commit."
    return 1
  fi

  # Thinking took 5 min for the same message; the 4096 default context drops the start of big diffs
  local commit_message=$(git diff --staged | llm -m local -o think false -o num_ctx 16384 \
    -s "Write a git commit message for this patch. Return only the message: a short imperative subject line under 60 characters, no prefix, no quotes, no code fences.")

  git commit --edit -m "$commit_message"
}

# === Network ===

# Look up every common DNS record type of a domain.
function dig-all() {
  _assert_arguments_provided "dig-all <domain>" "$@" || return 1

  # ANY is refused (RFC 8482), so ask per type
  local type
  for type in A AAAA CNAME MX NS TXT SOA CAA; do
    dig +noall +answer "$1" $type
  done
}

# === Docker ===

# Stop every running container.
function docker-stop-all() {
  local ids=($(docker ps -q))
  if (( ! $#ids )); then
    echo "No running containers."
    return
  fi

  docker ps
  docker stop $ids
}

# List the files inside a Docker volume.
function docker-volume-ls() {
  _assert_arguments_provided "docker-volume-ls <volume>" "$@" || return 1

  docker run --rm -v ${1}:/data -it alpine find /data -type f
}

# Remove unused Docker containers, images, networks, volumes and build cache.
function docker-prune() {
  echo "→ Remove unused containers, images and networks older than 24h, all unused anonymous volumes, and the build cache of every buildx builder"

  (
    set -ex
    docker system prune --all --force --filter until=24h
    docker volume prune --force
    # no until filter: recently touched records anchor whole chains of old layers, so it matched nothing
    for builder in $(docker buildx ls --format json | jq -r .Name); do
      docker buildx inspect --bootstrap "$builder" >/dev/null
      docker buildx prune --builder "$builder" --all --force
      docker buildx stop "$builder"
    done
  )
}

# === Text ===

# Percent-encode text for a URL.
function urlencode() {
  _assert_arguments_provided "urlencode <text>" "$@" || return 1

  python3 -c '
import sys
import urllib.parse
print(urllib.parse.quote(sys.argv[1], safe=""))
' "$*"
}

# Encode text as base64.
function base64encode() {
  _assert_arguments_provided "base64encode <text>" "$@" || return 1

  python3 -c '
import base64
import sys
print(base64.b64encode(sys.argv[1].encode("utf8")).decode())
' "$*"
}

# Print a line of emojis to copy from.
function emojis() {
  echo "👍😄🎉💻🔥🚀🌟🌈🌺🍕🎶📚🌞🌍🍦🏆"
}

# === Shell ===

# Run a command until it succeeds, then ring the bell.
function keeptrying() {
  # -c clears the screen before each try
  local -a clear_each every=(-s 2)
  zparseopts -D -F -K - c=clear_each s:=every || return 1
  _assert_arguments_provided "keeptrying [-c] [-s <secs>] [-] <command>" "$@" || return 1

  while true; do
    if (( $#clear_each )); then
      clear
      echo "\$ $*"
    fi
    if _run_with_aliases "$@"; then
      printf '\a'
      return
    fi
    print -P "Failed at %D{%T}, trying again in ${every[2]}s"
    sleep $every[2] || return 1
  done
}

# Run a command until its output changes, then show what changed and ring the bell.
function keepchecking() {
  local -a every=(-s 2)
  zparseopts -D -F -K - s:=every || return 1
  _assert_arguments_provided "keepchecking [-s <secs>] [-] <command>" "$@" || return 1

  local before after
  before=$(_run_with_aliases "$@" 2>&1)
  print -r -- "$before"

  while true; do
    print -nP "\r\e[KLast check %D{%T}, every ${every[2]}s"
    sleep $every[2] || return 1
    after=$(_run_with_aliases "$@" 2>&1)
    if [[ "$after" != "$before" ]]; then
      print -P '\r\e[KChanged at %D{%T}'
      # sed drops git's header; one hunk holds the whole output
      git -c color.diff.old='red strike' diff --no-index --no-ext-diff --text \
        --color=always --word-diff=color -U1000000 \
        =(print -r -- "$before") =(print -r -- "$after") | sed '1,/@@/d'
      printf '\a'
      return
    fi
  done
}

# Print a gradient to check the terminal's 24-bit color.
function truecolor() {
  awk 'BEGIN{
    s="/\\/\\/\\/\\/\\"; s=s s s s s s s s;
    for (colnum = 0; colnum<77; colnum++) {
      r = 255-(colnum*255/76);
      g = (colnum*510/76);
      b = (colnum*255/76);
      if (g>255) g = 510-g;
      printf "\033[48;2;%d;%d;%dm", r,g,b;
      printf "\033[38;2;%d;%d;%dm", 255-r,255-g,255-b;
      printf "%s\033[0m", substr(s,colnum+1,1);
    }
    printf "\n";
  }'
}

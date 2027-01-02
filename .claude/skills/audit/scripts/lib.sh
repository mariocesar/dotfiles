# Sourced by doctor's parts and gather-facts. A check is a function that prints what is wrong:
# no lines is ok, and a failed command is unknown, so a broken check never looks like a pass.
set -Eeuo pipefail
# Only bash 4.4 and later has it; macOS ships 3.2.
shopt -s inherit_errexit 2>/dev/null || true

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

has() { command -v "$1" >/dev/null 2>&1; }

# The first eight lines as one, then how many more there are.
joined() { awk 'NR <= 8 {printf "%s%s", (NR > 1 ? "; " : ""), $0} END {if (NR > 8) printf "; and %d more", NR - 8}'; }

# check NAME [FIX]. Runs in the background because `if function` would turn errexit off inside it.
check() {
    local rc=0
    "$1" >"$tmp/$1" 2>"$tmp/$1.err" </dev/null &
    wait $! || rc=$?
    if [ $rc -ne 0 ]; then
        printf 'unknown\t%s\tcould not check, exit %s: %s\n' "$1" $rc "$(tail -n 1 "$tmp/$1.err")"
    elif [ -s "$tmp/$1" ]; then
        printf 'bad\t%s\t%s%s\n' "$1" "$(joined <"$tmp/$1")" "${2:+ | fix: $2}"
    else
        printf 'ok\t%s\n' "$1"
    fi
}

# needs_root NAME COMMAND
needs_root() { printf 'unknown\t%s\tneeds root: %s\n' "$1" "$2"; }

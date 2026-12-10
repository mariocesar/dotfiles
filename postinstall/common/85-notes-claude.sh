#!/bin/sh
set -eu

# Notebooks are private and synced outside git, so their skills and the global CLAUDE.md are linked per machine.
conflicts=0

link() {
    if [ -L "$2" ] && [ "$(readlink "$2")" = "$1" ]; then
        echo "$2 already linked to $1"
    elif [ -e "$2" ] || [ -L "$2" ]; then
        target=$(readlink "$2" || echo "a real file")
        echo "Conflict: $2 is $target, not linking $1" >&2
        conflicts=$((conflicts + 1))
    else
        ln -s "$1" "$2"
        echo "Linked $2 to $1"
    fi
}

mkdir -p ~/.claude/skills
for src in ~/.notes/named/*/skills/*/; do
    src=${src%/}
    [ -f "$src/SKILL.md" ] || continue
    link "$src" ~/.claude/skills/"${src##*/}"
done

[ -f ~/.notes/named/claude/CLAUDE.md ] && link ~/.notes/named/claude/CLAUDE.md ~/.claude/CLAUDE.md

[ "$conflicts" -eq 0 ]

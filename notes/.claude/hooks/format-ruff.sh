#!/bin/sh
# PostToolUse hook: format a Python file Claude Code wrote or edited in this repo.
# The tool call arrives as JSON on stdin.

file=$(jq -r '.tool_input.file_path')

case "$file" in
  "$CLAUDE_PROJECT_DIR"/*.py) ;;
  *) exit 0 ;;
esac

just -f "$CLAUDE_PROJECT_DIR/Justfile" format "$file" || true

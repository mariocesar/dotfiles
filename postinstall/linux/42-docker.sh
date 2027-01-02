#!/bin/sh
# Copied, not linked: systemd loads units before /home is mounted.
set -eu

command -v docker >/dev/null 2>&1 || { echo "No docker, skipping"; exit 0; }

dropin="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/system/docker.service.d/stop-supabase.conf"
if ! cmp -s "$dropin" /etc/systemd/system/docker.service.d/stop-supabase.conf; then
    sudo install -Dm 644 "$dropin" /etc/systemd/system/docker.service.d/stop-supabase.conf
    sudo systemctl daemon-reload
fi

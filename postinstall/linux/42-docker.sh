#!/bin/sh
# Copied, not linked: systemd loads units before /home is mounted.
set -eu

command -v docker >/dev/null 2>&1 || { echo "No docker, skipping"; exit 0; }

dropin="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/system/docker.service.d/stop-supabase.conf"
if ! cmp -s "$dropin" /etc/systemd/system/docker.service.d/stop-supabase.conf; then
    sudo install -Dm 644 "$dropin" /etc/systemd/system/docker.service.d/stop-supabase.conf
    sudo systemctl daemon-reload
fi

# Published ports go around UFW, so they bind to 127.0.0.1 unless a project names an address.
config="${XDG_CONFIG_HOME:-$HOME/.config}/docker/daemon.json"
if ! cmp -s "$config" /etc/docker/daemon.json; then
    dockerd --validate --config-file="$config"
    sudo install -Dm 644 "$config" /etc/docker/daemon.json
    echo "docker: restart it to apply daemon.json (stops what is running), then recreate the networks that already exist"
fi

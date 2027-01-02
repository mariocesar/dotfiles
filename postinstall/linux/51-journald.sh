#!/bin/sh
# Copied, not linked: journald starts before /home is mounted.
set -eu

src="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/journald.conf.d/99-local.conf"
dest=/etc/systemd/journald.conf.d/99-local.conf

if ! cmp -s "$src" "$dest"; then
    sudo install -D -m 644 "$src" "$dest"
    sudo systemctl reload-or-restart systemd-journald.service
fi

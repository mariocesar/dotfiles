#!/bin/sh
# logind stops the user manager with the last login, and remote-desktop.service with it, unless the user lingers.
set -eu

command -v loginctl >/dev/null 2>&1 || { echo "No loginctl, skipping"; exit 0; }

# polkit allows it for your own user, so no sudo.
loginctl enable-linger

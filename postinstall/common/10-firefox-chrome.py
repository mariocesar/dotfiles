#!/usr/bin/env python3
# Links ~/.config/firefox/{chrome,user.js} and ~/.config/zen/user.js into their default profiles.
# The profile dir name is random per machine, so it is resolved from profiles.ini.

import sys
import configparser
from pathlib import Path


HOME = Path.home()


def default_profile(root):
    ini = configparser.ConfigParser()
    ini.read(root / "profiles.ini")

    # [Install*] wins; it is what Firefox actually opens. Default=1 is the legacy marker.
    for section in ini.sections():
        if section.startswith("Install") and ini[section].get("Default"):
            return root / ini[section]["Default"]

    for section in ini.sections():
        if ini[section].get("Default") == "1":
            path = Path(ini[section]["Path"])
            return path if ini[section].get("IsRelative") == "0" else root / path

    return None


def link(source, dest):
    if dest.is_symlink() and dest.resolve() == source.resolve():
        print(f"Symlink already points to {source}")
        return

    if dest.is_symlink() or dest.exists():
        backup = dest.with_name(dest.name + ".bak")
        print(f"Moving {dest} to {backup}")
        dest.rename(backup)

    print(f"Linking {source} to {dest}")
    dest.symlink_to(source)


def link_into_default_profile(browser, *, roots, source, names):
    # A bucket may not ship them on this OS, like Zen's linux-only user.js.
    names = [name for name in names if (source / name).exists()]
    if not names:
        return 0

    roots = [root for root in roots if (root / "profiles.ini").exists()]
    if not roots:
        print(f"No profiles.ini found, launch {browser} once first")
        return 0

    profile = default_profile(roots[0])
    if not profile or not profile.is_dir():
        print(f"No default profile in {roots[0] / 'profiles.ini'}")
        return 1

    for name in names:
        link(source / name, profile / name)
    return 0


def main():
    firefox = link_into_default_profile(
        "Firefox",
        roots=(
            HOME / ".mozilla" / "firefox",
            HOME / "Library" / "Application Support" / "Firefox",
        ),
        source=HOME / ".config" / "firefox",
        names=("chrome", "user.js"),
    )
    # On Linux Zen's root is ~/.config/zen itself; it ignores a user.js outside a profile.
    zen = link_into_default_profile(
        "Zen",
        roots=(HOME / ".config" / "zen",),
        source=HOME / ".config" / "zen",
        names=("user.js",),
    )
    return firefox or zen


if __name__ == "__main__":
    sys.exit(main())

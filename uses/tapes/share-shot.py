#!/usr/bin/env python3
# Capture a headless browser screenshot of `share` serving this public dotfiles repo.
# ruff: noqa: INP001

import argparse
from pathlib import Path
import shutil
import socket
import subprocess
import time
from urllib.error import URLError
from urllib.request import urlopen


ROOT_DIR = Path(__file__).resolve().parents[2]


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_ready(url: str, *, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urlopen(url, timeout=1):  # noqa: S310
                return
        except (URLError, OSError):
            time.sleep(0.15)
    raise SystemExit(f"share-shot: server did not start at {url}")


def find_browser() -> str:
    for name in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser"):
        if path := shutil.which(name):
            return path
    raise SystemExit("share-shot: no Chromium/Chrome binary found on PATH")


def main() -> None:
    parser = argparse.ArgumentParser(description="Screenshot `share` serving the dotfiles repo.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT_DIR / "uses/assets/share.png",
        help="output PNG path",
    )
    parser.add_argument(
        "--route",
        default="#/uses/uses.py",
        help="URL hash to open (default: #/uses/uses.py)",
    )
    parser.add_argument(
        "--dark",
        action="store_true",
        default=True,
        help="capture in dark color scheme (default: true)",
    )
    args = parser.parse_args()

    browser = find_browser()
    port = free_port()
    args.output.parent.mkdir(parents=True, exist_ok=True)

    server = subprocess.Popen(  # noqa: S603
        [
            str(ROOT_DIR / "home/common/.local/bin/share"),
            f"127.0.0.1:{port}",
            "-C",
            str(ROOT_DIR),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        base = f"http://127.0.0.1:{port}/"
        wait_ready(base)
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--window-size=1280,760",
            "--virtual-time-budget=3000",
            f"--screenshot={args.output}",
            base + args.route,
        ]
        if args.dark:
            cmd.insert(2, "--force-dark-mode")
        subprocess.run(  # noqa: S603
            cmd,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    main()

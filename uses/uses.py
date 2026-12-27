#!/usr/bin/env python3
# Print the /uses page, read from this repo, as Markdown.
#   uses/uses.py | pandoc -d uses/pandoc.yaml -o index.html
# ruff: noqa: INP001, E731
# pyright: reportUnusedExpression=false

import re
import sys
from sys import stderr, stdout
import json
from pathlib import Path
import subprocess
import tomllib
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT_DIR = Path(__file__).resolve().parents[1]


class Text(str):
    # + joins words with a space, >> prints to a stream.
    def __add__(self, other):
        return Text(f"{self} {other}")

    def __radd__(self, other):
        return Text(f"{other} {self}")

    def __rshift__(self, stream):
        print(self, file=stream)


a = lambda text, href: Text(f"[{text}]({href})")
p = lambda text: Text(f"\n{text}")
h2 = lambda text: Text(f"\n## {text}")
h3 = lambda text: Text(f"\n### {text}")
li = lambda text: Text(f"- {text}")
code = lambda text: Text(f"`{text}`")
cell = lambda text: " ".join(text.replace("|", "\\|").split())
tr = lambda *cells: Text(f"| {' | '.join(cell(str(c)) for c in cells)} |")
th = lambda *cells: Text(f"\n{tr(*cells)}\n|{'---|' * len(cells)}")
nl = lambda: Text() >> stdout


def origin_url() -> str:
    raw = subprocess.run(  # noqa: S603
        ["git", "-C", str(ROOT_DIR), "remote", "get-url", "origin"],  # noqa: S607
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()
    return re.sub(r"^git@([^:]+):", r"https://\1/", raw).removesuffix(".git")


REPO = origin_url()
COMMIT_SHORT, COMMIT_FULL, COMMIT_DATE = (
    subprocess.run(  # noqa: S603
        ["git", "-C", str(ROOT_DIR), "log", "-1", "--format=%h%x00%H%x00%cs"],  # noqa: S607
        capture_output=True,
        check=True,
        text=True,
    )
    .stdout.strip()
    .split("\x00")
)


def repo_url(rel: str) -> str:
    target = ROOT_DIR / rel
    if not target.exists():
        sys.exit(f"uses.py: missing repo path: {rel}")
    kind = "tree" if target.is_dir() else "blob"
    return f"{REPO}/{kind}/main/{rel}"


def safe_url(url: str | None) -> str | None:
    if not url or not url.startswith(("https://", "http://")):
        return None
    if any(ch in url for ch in " \t\r\n()"):
        return None
    return url


def tracked_files(*paths: str) -> list[Path]:
    out = subprocess.run(  # noqa: S603
        ["git", "-C", str(ROOT_DIR), "ls-files", "--", *paths],  # noqa: S607
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    return sorted(ROOT_DIR / line for line in out.splitlines() if line)


# ── Scan repo sources ───────────────────────────────────────────────────────

highlights = tomllib.loads((ROOT_DIR / "uses/highlights.toml").read_text())["highlights"]
machines = sorted((ROOT_DIR / "uses/machines").glob("*.json"))
dms_plugins = sorted(
    (ROOT_DIR / "home/linux/.config/DankMaterialShell/plugins").glob("*/plugin.json")
)
claude_skills = sorted((ROOT_DIR / "home/common/.claude/skills").glob("*/SKILL.md"))
nvim_modules = sorted((ROOT_DIR / "home/common/.config/nvim").glob("*.nvim/README.md"))

mise_path = ROOT_DIR / "home/common/.config/mise/conf.d/dotfiles.toml"
mise_text = mise_path.read_text()
mise_tools = tomllib.loads(mise_text)["tools"]
mise_comments: dict[str, str] = {}
for line in mise_text.splitlines():
    if match := re.match(r'^\s*"?([^"\s=]+)"?\s*=[^#]+#\s*(.+)$', line):
        mise_comments[match.group(1).removeprefix("pypi:")] = match.group(2).strip()

niri_text = (ROOT_DIR / "home/linux/.config/niri/config.kdl").read_text()
niri_lines = [line.split("//", 1)[0] for line in niri_text.splitlines()]
units = ROOT_DIR / "home/linux/.config/systemd/user"
launchers = ROOT_DIR / "home/linux/.local/share/applications"
timer_stems = {path.stem for path in units.glob("*.timer")}
tmux_text = (ROOT_DIR / "home/common/.config/tmux/tmux.conf").read_text()
tmux_lines = [line for line in tmux_text.splitlines() if not line.lstrip().startswith("#")]

# Each tag with the config text that runs a script that way.
wiring = {
    "keybind": "\n".join(line for line in niri_lines if not line.startswith("spawn-at-startup")),
    "startup": "\n".join(line for line in niri_lines if line.startswith("spawn-at-startup")),
    "timer": "\n".join(
        line
        for path in units.glob("*.timer")
        for line in path.with_suffix(".service").read_text().splitlines()
        if line.startswith("Exec")
    ),
    "service": "\n".join(
        line
        for path in units.glob("*.service")
        if path.stem not in timer_stems
        for line in path.read_text().splitlines()
        if line.startswith("Exec")
    ),
    "launcher": "\n".join(
        line
        for path in launchers.glob("*.desktop")
        for line in path.read_text().splitlines()
        if line.startswith("Exec=")
    ),
    "tmux": "\n".join(tmux_lines),
    "dms": "\n".join(path.read_text() for path in dms_plugins),
}

buckets = (("common", "common"), ("linux", "only linux"), ("macos", "only macos"))
bucket_scripts: list[tuple[str, list[tuple[str, str, str, list[str]]]]] = []
script_tags: dict[str, list[str]] = {}
script_count = 0

for bucket, title in buckets:
    entries: list[tuple[str, str, str, list[str]]] = []
    for path in tracked_files(f"home/{bucket}/.local/bin"):
        lines = path.read_text().splitlines()
        if len(lines) < 2 or not lines[1].startswith("# "):  # noqa: PLR2004
            continue
        shebang, about = lines[0], lines[1][2:]
        is_module = (ROOT_DIR / path.name / "__init__.py").is_file()
        target = repo_url(path.name) if is_module else repo_url(str(path.relative_to(ROOT_DIR)))

        tags = (
            ["python", "uv"]
            if "uv run" in shebang
            else [next(name for name in ("python", "bash", "sh") if name in shebang)]
        )
        if is_module:
            tags.append("module")
        if path.name.startswith("git-"):
            tags.append("git")

        # As a path, Exec=, quoted command, or JSON dependency — not as a prefix of a longer name.
        runs = re.compile(rf"""[/="'(\s]{re.escape(path.name)}(?![\w.-])""")
        for tag, text in wiring.items():
            if runs.search(text):
                tags.append(tag)

        entries.append((path.name, target, about, tags))
        script_tags.setdefault(path.name, tags)
    bucket_scripts.append((title, entries))
    script_count += len(entries)

bucket_functions: list[tuple[str, list[tuple[str, str, str]]]] = []

for bucket, title in buckets:
    functions: list[tuple[str, str, str]] = []
    for path in tracked_files(f"home/{bucket}/.config/zsh"):
        text = path.read_text()
        target = repo_url(str(path.relative_to(ROOT_DIR)))
        # The sentence sits directly above; a _ prefix marks a helper.
        for match in re.finditer(r"^# (.+)\nfunction ([^_\s]\S*)\(\) \{", text, re.MULTILINE):
            line = text.count("\n", 0, match.start(2)) + 1
            functions.append((match[2], f"{target}#L{line}", match[1]))
    if functions:
        bucket_functions.append((title, sorted(functions)))


# ── Frontmatter & status line ───────────────────────────────────────────────

(
    Text(
        "---\n"
        f"repo: {REPO.removeprefix('https://')}\n"
        # Quoted: YAML reads a hash like 6057e67 as a number
        f'commit: "{COMMIT_SHORT}"\n'
        f'commit_full: "{COMMIT_FULL}"\n'
        f"commit_date: {COMMIT_DATE}\n"
        "---"
    )
    >> stdout
)

(
    p(
        " ".join(
            a(label, href)
            for label, href in (
                (f"{len(highlights)} highlights", "#highlights"),
                ("environment", "#environment"),
                (f"{script_count} scripts", "#scripts"),
                (f"{sum(len(f) for _, f in bucket_functions)} shell functions", "#shell-functions"),
                (f"{len(nvim_modules)} nvim plugins", "#neovim"),
                (f"{len(dms_plugins)} dms plugins", "#extensions"),
                (f"{len(claude_skills)} claude skills", "#extensions"),
                (f"{len(mise_tools)} mise tools", "#tools-installed-with-mise"),
                (f"{len(machines)} machines", "#machines"),
            )
        )
    )
    >> stdout
)


# ── Highlights ──────────────────────────────────────────────────────────────

h2("Highlights") >> stdout


def infer_highlight_tags(item: dict) -> list[str]:
    paths = [item["path"], *item.get("links", [])]
    seen: list[str] = []
    for rel in paths:
        path = Path(rel)
        for tag in script_tags.get(path.name, ()):
            if tag not in seen:
                seen.append(tag)
        if "DankMaterialShell/plugins" in rel:
            for tag in ("qml", "dms"):
                if tag not in seen:
                    seen.append(tag)
        if "ast-grep" in rel and "ast-grep" not in seen:
            seen.append("ast-grep")
        if rel.endswith(".service") and "service" not in seen:
            seen.append("service")
    return seen[:4]


def picture(name: str, *stems: str) -> Text | None:
    for stem in stems:
        png = f"assets/{stem}.png"
        webp = f"assets/{stem}.webp"
        has_png = (ROOT_DIR / "uses" / png).is_file()
        has_webp = (ROOT_DIR / "uses" / webp).is_file()
        if has_png and has_webp:
            return p(f"[![{name} demo]({png})]({webp})")
        if has_png or has_webp:
            return p(f"![{name} screenshot]({png if has_png else webp})")
    return None


def link_label(rel: str, item: dict) -> str:
    path = Path(rel)
    if (ROOT_DIR / rel).is_dir():
        return f"{path.name}/"
    if path.name == "README.md":
        return path.parent.name
    if path.name == item["name"] and (ROOT_DIR / item["path"]).is_dir():
        return "wrapper"
    return path.name


for item in highlights:
    title = a(item["name"], repo_url(item["path"]))
    tags = " ".join(code(tag) for tag in infer_highlight_tags(item))
    h3(f"{title} {tags}" if tags else title) >> stdout
    p(item["summary"]) >> stdout
    if example := item.get("example"):
        p(code(example)) >> stdout
    links = item.get("links") or [item["path"]]
    paths = [Path(rel) for rel in links]
    stems = [path.parent.name if path.name == "README.md" else path.stem for path in paths]
    if image := picture(item["name"], item["name"], *stems):
        image >> stdout
    p(" · ".join(a(link_label(rel, item), repo_url(rel)) for rel in links)) >> stdout


# ── Environment (inferred from configs) ─────────────────────────────────────

h2("Environment") >> stdout

ghostty_cfg = (ROOT_DIR / "home/common/.config/ghostty/config").read_text()
git_cfg = (ROOT_DIR / "home/common/.config/git/config").read_text()
mimeapps = (ROOT_DIR / "home/linux/.config/mimeapps.list").read_text()
zshrc = (ROOT_DIR / "home/common/.zshrc").read_text()
nvim_plugins = (ROOT_DIR / "home/common/.config/nvim/lua/mariocesar/plugins.lua").read_text()

editor = re.search(r'EDITOR\s+"([^"]+)"', niri_text).group(1)
terminal = re.search(r'TERMINAL\s+"([^"]+)"', niri_text).group(1)
desktop = re.search(r'XDG_CURRENT_DESKTOP\s+"([^"]+)"', niri_text).group(1)
font = re.search(r'^font-family\s*=\s*"([^"]+)"', ghostty_cfg, re.MULTILINE).group(1)
theme = re.search(r"^theme\s*=\s*(.+)$", ghostty_cfg, re.MULTILINE).group(1).strip()
pager = re.search(r"^\s*pager\s*=\s*(\S+)", git_cfg, re.MULTILINE).group(1)
difftool = re.search(r'^\[difftool\s+"([^"]+)"\]', git_cfg, re.MULTILINE).group(1)
browser = (
    re.search(r"^x-scheme-handler/https=([^.\s]+)", mimeapps, re.MULTILINE).group(1).capitalize()
)
zsh_hooks = re.findall(r"(?:eval \"\$\((?:command )?|source <\()(\w+)", zshrc)
dev_plugins = re.findall(r"^\s*'([^'\n]+)'[^\n]*\n\s+dev\s*=\s*true", nvim_plugins, re.MULTILINE)
tmux_bits = [
    bit
    for check, bit in (
        ("mode-keys vi", "vi copy mode"),
        ("set-clipboard on", "OSC 52"),
        ("tmux-log", "pane logging"),
    )
    if check in tmux_text
]

th("core", "inferred from configs") >> stdout
(
    tr(
        "editor",
        f"{a(editor, repo_url('home/common/.config/nvim/init.lua'))} · "
        + " · ".join(
            [
                a("plugins", repo_url("home/common/.config/nvim/lua/mariocesar/plugins.lua")),
                *(a(name.split("/")[-1], f"https://github.com/{name}") for name in dev_plugins),
            ]
        ),
    )
    >> stdout
)
(
    tr(
        "terminal",
        f"{a(terminal, repo_url('home/common/.config/ghostty/config'))} · {font}, {theme}",
    )
    >> stdout
)
(
    tr(
        "multiplexer",
        f"{a('tmux', repo_url('home/common/.config/tmux/tmux.conf'))} · {', '.join(tmux_bits)}",
    )
    >> stdout
)
(
    tr(
        "shell",
        f"{a('zsh', repo_url('home/common/.zshrc'))} · {', '.join(dict.fromkeys(zsh_hooks))}, "
        f"{a('aliases', repo_url('home/common/.aliases'))}",
    )
    >> stdout
)
(
    tr(
        "git",
        f"{a('git', repo_url('home/common/.config/git/config'))} · {pager} pager, {difftool}, "
        f"{a('worktrunk', repo_url('home/common/.config/worktrunk/config.toml'))}",
    )
    >> stdout
)
(
    tr(
        "ai",
        f"{a('Claude Code', repo_url('home/common/.claude/hooks.json'))} · "
        f"{a('cctop', repo_url('cctop'))}, {len(claude_skills)} skills",
    )
    >> stdout
)

arch_pkgs = sum(
    1
    for line in (ROOT_DIR / "home/linux/.config/pkgsync/pkglist.txt").read_text().splitlines()
    if line.strip() and not line.lstrip().startswith("#")
)
aur_pkgs = sum(
    1
    for line in (ROOT_DIR / "home/linux/.config/pkgsync/pkglist-aur.txt").read_text().splitlines()
    if line.strip() and not line.lstrip().startswith("#")
)
brew_pkgs = sum(
    1
    for line in (ROOT_DIR / "home/macos/.config/homebrew/Brewfile").read_text().splitlines()
    if re.match(r'^(?:brew|cask)\s+"', line)
)
keyboards = [
    a(label, repo_url(rel))
    for label, rel in (
        ("keyd", "home/linux/.config/keyd/default.conf"),
        ("Karabiner", "home/macos/.config/karabiner/karabiner.json"),
        ("espanso", "home/common/.config/espanso/match/base.yml"),
    )
    if (ROOT_DIR / rel).is_file()
]
postinstall_count = len(tracked_files("postinstall"))

th("desktop & ops", "linux + macos") >> stdout
(
    tr(
        "linux wm",
        f"{a(desktop, repo_url('home/linux/.config/niri/config.kdl'))} · "
        + a(
            f"{len(dms_plugins)} DankMaterialShell plugins",
            repo_url("home/linux/.config/DankMaterialShell/plugins"),
        ),
    )
    >> stdout
)
(
    tr(
        "remote",
        f"{a('sway + wayvnc', repo_url('home/linux/.config/sway-remote/config'))} · "
        f"{a('open-desktop', repo_url('home/macos/.local/bin/open-desktop'))}, "
        f"{a('bring', repo_url('home/linux/.local/bin/bring'))}",
    )
    >> stdout
)
(
    tr(
        "browser",
        f"{a(browser, repo_url('home/linux/.config/mimeapps.list'))} / Firefox · "
        f"{a('userChrome', repo_url('home/common/.config/firefox'))}",
    )
    >> stdout
)
tr("keyboard", " · ".join(keyboards)) >> stdout
(
    tr(
        "packages",
        f"{a('pkgsync', repo_url('home/common/.local/bin/pkgsync'))} · "
        f"{a(f'{arch_pkgs} Arch', repo_url('home/linux/.config/pkgsync/pkglist.txt'))}, "
        f"{a(f'{aur_pkgs} AUR', repo_url('home/linux/.config/pkgsync/pkglist-aur.txt'))}, "
        f"{a(f'{brew_pkgs} Brewfile', repo_url('home/macos/.config/homebrew/Brewfile'))}",
    )
    >> stdout
)
(
    tr(
        "installer",
        f"{a('install.py', repo_url('install.py'))} · "
        f"{a(f'{postinstall_count} postinstall hooks', repo_url('postinstall'))}",
    )
    >> stdout
)


# ── Scripts ─────────────────────────────────────────────────────────────────

h2("Scripts") >> stdout

for title, entries in bucket_scripts:
    th(title, "", "") >> stdout
    for name, target, about, tags in entries:
        tr(a(name, target), about, " ".join(code(t) for t in tags)) >> stdout

nl()

li(code("sh") + code("bash") + code("python") + "the language it is written in") >> stdout
li(code("uv") + "run by uv, which fetches its inline dependencies") >> stdout
li(code("module") + "Python package at the repo root, entered by a uv wrapper") >> stdout
li(code("git") + "a git subcommand: git-watch runs as git watch") >> stdout
li(code("keybind") + "bound to a key in niri") >> stdout
li(code("startup") + "started with the niri session") >> stdout
li(code("timer") + "run by a systemd user timer") >> stdout
li(code("service") + "invoked by a systemd user service") >> stdout
li(code("launcher") + "has an entry in the app launcher") >> stdout
li(code("tmux") + "wired into tmux.conf") >> stdout
li(code("dms") + "backend for a DankMaterialShell plugin") >> stdout


# ── Shell functions ─────────────────────────────────────────────────────────

h2("Shell functions") >> stdout

for title, functions in bucket_functions:
    th(title, "") >> stdout
    for name, target, about in functions:
        tr(a(name, target), about) >> stdout


# ── Neovim ──────────────────────────────────────────────────────────────────

h2("Neovim") >> stdout

for path in nvim_modules:
    module = path.parent
    h3(a(module.name, repo_url(str(module.relative_to(ROOT_DIR))))) >> stdout
    # The first sentence under the title.
    p(re.match(r"# [^\n]+\n\n(.+?\.)\s", path.read_text(), re.DOTALL).group(1)) >> stdout
    nl()
    for plugin in sorted(module.glob("plugin/*.lua")):
        for name, about in re.findall(
            r"(?:cmd|create_user_command)\('(\w+)'.*?desc = '([^']+)'",
            plugin.read_text(),
            re.DOTALL,
        ):
            li(code(f":{name}") + about) >> stdout
    if image := picture(module.name, module.name):
        image >> stdout


# ── Extensions (DMS plugins + Claude Code skills) ───────────────────────────

h2("Extensions") >> stdout

th("DankMaterialShell", "qml plugins", "") >> stdout
for path in dms_plugins:
    meta = json.loads(path.read_text())
    readme = path.parent / "README.md"
    target = repo_url(str((readme if readme.is_file() else path.parent).relative_to(ROOT_DIR)))
    caps = meta.get("capabilities") or [meta.get("type", "plugin")]
    tags = " ".join(code(cap) for cap in caps)
    tr(a(meta["name"], target), meta.get("description", ""), tags) >> stdout

th("Claude Code", "skills", "") >> stdout
for path in claude_skills:
    text = path.read_text()
    match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    if not match:
        continue
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fields[k.strip()] = v.strip().strip('"')
    name = fields.get("name", path.parent.name)
    # Trim the LLM routing suffix so the description reads cleanly for humans.
    desc = fields.get("description", "").split(" Use for ", 1)[0]
    tags = code("skill")
    if fields.get("disable-model-invocation") == "true":
        tags += code("manual")
    tr(a(f"/{name}", repo_url(str(path.relative_to(ROOT_DIR)))), desc, tags) >> stdout


# ── Tools installed with mise ───────────────────────────────────────────────

h2("Tools installed with mise") >> stdout
th("dotfiles.toml", "mise", "") >> stdout


def mise_href(name: str, backend: str, source: str) -> str:
    roots = {
        "core": f"https://mise.jdx.dev/lang/{name}.html",
        "gitlab": f"https://gitlab.com/{source}",
        "npm": f"https://www.npmjs.com/package/{source}",
        "cargo": f"https://crates.io/crates/{source}",
        "pipx": f"https://pypi.org/project/{source}",
        "pypi": f"https://pypi.org/project/{source}",
        "go": f"https://pkg.go.dev/{source}",
    }
    if url := roots.get(backend):
        return url
    # aqua / ubi / github: take owner/repo even if a subpath is appended.
    parts = source.split("/")
    repo = "/".join(parts[:2]) if len(parts) >= 2 else source  # noqa: PLR2004
    return f"https://github.com/{repo}"


missing_descriptions: list[str] = []

for key, raw_version in mise_tools.items():
    name = key.removeprefix("pypi:")
    version = raw_version.get("version", "latest") if isinstance(raw_version, dict) else raw_version
    if isinstance(version, list):
        version = ", ".join(str(v) for v in version)

    if key.startswith("pypi:"):
        backend = "pypi"
        about = mise_comments.get(name, "")
        href = f"https://pypi.org/project/{name}"
        try:
            req = Request(
                f"https://pypi.org/pypi/{name}/json",
                headers={"User-Agent": "mariocesar-dotfiles-uses/1.0"},
            )
            with urlopen(req, timeout=10) as response:  # noqa: S310
                info = json.load(response).get("info") or {}
            urls = {k.lower(): v for k, v in (info.get("project_urls") or {}).items()}
            about = info.get("summary") or about
            candidate = (
                info.get("home_page")
                or urls.get("homepage")
                or urls.get("repository")
                or urls.get("source")
            )
            href = safe_url(candidate) or href
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            print(f"uses.py: warning: pypi lookup failed for {name}: {exc}", file=stderr)
    else:
        result = subprocess.run(  # noqa: S603
            ["mise", "tool", "--json", name],  # noqa: S607
            capture_output=True,
            check=True,
        )
        tool = json.loads(result.stdout)
        backend, source = tool["backend"].split(":", 1)
        about = tool.get("description") or mise_comments.get(name, "")
        if not about:
            missing_descriptions.append(name)
        href = mise_href(name, backend, source)

    tags = code(backend)
    if version != "latest":
        tags += code(str(version))

    tr(a(name, href), about, tags) >> stdout

if missing_descriptions:
    rel = mise_path.relative_to(ROOT_DIR)
    lines = "\n".join(f'  {name} = "..." # <description>' for name in missing_descriptions)
    sys.exit(
        f"uses.py: mise has no description for: {', '.join(missing_descriptions)}\n"
        f"Add an inline # comment in {rel}:\n{lines}"
    )


# ── Machines ────────────────────────────────────────────────────────────────

h2("Machines") >> stdout
(
    p(
        "Named after dances — captured from fastfetch with "
        f"{a('setup-snapshot', repo_url('home/common/.local/bin/setup-snapshot'))}."
    )
    >> stdout
)

for path in machines:
    manifest = json.loads(path.read_text())
    host, board, cpu = manifest["host"], manifest["board"], manifest["cpu"]

    th(manifest["name"], host["chassis"]) >> stdout
    tr("os", manifest["os"]) >> stdout

    # On a desktop fastfetch reports the board as the host model.
    if host["model"] == board["model"]:
        tr("board", f"{board['vendor']} {board['model']}") >> stdout
    else:
        tr("model", host["model"]) >> stdout

    cores = f"{cpu['cores']} cores"
    if "threads" in cpu:
        cores += f", {cpu['threads']} threads"
    model = cpu["model"].replace("(R)", "").replace("(TM)", "")

    tr("cpu", f"{model} · {cores}") >> stdout

    for gpu in manifest["gpus"]:
        name = gpu["model"]
        if not name.startswith(gpu["vendor"]):
            name = f"{gpu['vendor']} {name}"
        if "cores" in gpu:
            name += f" · {gpu['cores']} cores"
        if "vram_gib" in gpu:
            name += f" · {gpu['vram_gib']} GB"
        tr("gpu", name) >> stdout

    tr("ram", f"{manifest['memory_gib']} GB") >> stdout

    for d in manifest["displays"]:
        # The Mac's own panel is named "Color LCD".
        name = "Built-in" if d["type"] == "Builtin" else d["model"]
        size = f"{d['width']}×{d['height']} @ {d['refresh_hz']} Hz"
        tr("display", f"{name} · {size}") >> stdout

"""cproj: pick a Claude Code project, cd into it, start Claude.

  cproj                     recent projects, with where you stopped; pick by number or type a name
  cproj api                 jump to the folder whose name matches "api"
  cproj invoice parser pdf  no folder by that name: suggests projects whose label, CLAUDE.md,
                            memory or README match the words (typos are fine)
  cproj -c api              same, continuing the last conversation there
  cproj new NAME            create a folder under your first root (or here) and start Claude
  cproj label "TEXT"        set the one-line label for the current folder ("" removes it)
  cproj setup               add the cproj status line to Claude Code's settings.json
  cproj statusline          the status line itself (Claude Code calls this)
"""
import json
import os
import shutil
import sys

from . import __version__, config, projects
from .find import find

DIM, RST = "\033[2m", "\033[0m"


def say(*a, **k):
    print(*a, file=sys.stderr, **k)


def ask(prompt):
    try:
        with open("/dev/tty") as tty:
            say(prompt, end="", flush=True)
            return tty.readline().strip()
    except OSError:
        return sys.stdin.readline().strip()


def short(path, clash=False):
    """Folder name; with its parent when another listed folder has the same name (api / v2)."""
    parts = config.tilde(path.rstrip("/ ")).split(os.sep)
    return " / ".join(parts[-2:]) if clash and len(parts) > 2 else parts[-1]


def show(items, title, with_next=True):
    say(f"\n  {title}\n")
    names = [os.path.basename(n["path"].rstrip("/ ")) for n in items]
    for i, nd in enumerate(items, 1):
        if nd["desc"] is None:
            nd["desc"] = projects.describe(nd["path"])
        star = "*" if nd["mem"] else " "
        name = short(nd["path"], names.count(names[i - 1]) > 1)
        name = name if len(name) <= 32 else name[:31] + "…"
        say(f"  {i:2} {star} {name:<32} {projects.ago(nd['t']):>5}  {nd['desc']}")
        nxt = projects.next_step(nd["path"]) if with_next else ""
        if nxt:
            say(f"       {DIM}↳ {nxt}{RST}" if sys.stderr.isatty() else f"       ↳ {nxt}")


def name_hits(picks, term):
    base = lambda n: os.path.basename(n["path"].rstrip("/ ")).lower()
    return [n for n in picks if base(n) == term] or [n for n in picks if term in base(n)] or \
           [n for n in picks if term in n["path"].lower()]


def menu(picks, cont, start=None):
    by_time = sorted(picks, key=lambda n: n["t"], reverse=True)
    recent = (by_time[:8], "Recent projects", True)
    current, title, with_next = start or recent
    say("  * = Claude has memory for this project.  Add c to a number to continue its last chat (3c).")
    while True:
        show(current, title, with_next)
        say(f"\n  [a] all projects ({len(picks)})   [r] recent   [q] quit")
        say(f"  Type a number (1-{len(current)}), a folder name, or describe the project in a few words.")
        ans = ask("  > ").lower()
        if not ans or ans in ("q", "quit", "exit"):
            sys.exit(0)
        c = ans.endswith("c") and ans[:-1].isdigit()
        num = ans[:-1] if c else ans
        if num.isdigit():
            k = int(num)
            if 1 <= k <= len(current):
                launch(current[k - 1]["path"], cont or c)
            say(f"  {k} isn't in this list.")
            continue
        if ans == "r":
            current, title, with_next = recent
            continue
        if ans == "a":
            current, title, with_next = by_time, "All projects, newest first", False
            continue
        hits = name_hits(picks, ans)
        if len(hits) == 1:
            launch(hits[0]["path"], cont)
        if hits:
            current, title, with_next = sorted(hits, key=lambda n: -n["t"]), f"Matches for '{ans}'", True
            continue
        hits = find(picks, ans)
        if not hits:
            say(f"  Nothing matches '{ans}'. Try other words, or [a] for the full list.")
            continue
        current, title, with_next = hits, f"Best guesses for '{ans}' (closest first)", True


def pick_account():
    accs = config.accounts()
    if len(accs) < 2:
        return
    keys = list(accs)
    say("\n  Claude account:  " + "   ".join(f"[{k}] {accs[k].get('name', k)}" for k in keys) + f"   (Enter = {keys[0]})")
    k = ask("  > ").lower()[:1] or keys[0]
    a = accs.get(k, accs[keys[0]])
    cfg = config.expand(a.get("config_dir", "~/.claude"))
    if cfg == config.expand("~/.claude"):
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
    else:
        os.environ["CLAUDE_CONFIG_DIR"] = cfg
    say(f"  Using {a.get('name', k)} ({config.tilde(cfg)}).")


def set_title(path):
    """Name the terminal tab after the project and stop Claude Code renaming it."""
    title = os.path.basename(path.rstrip("/ "))
    d = projects.describe(path)
    if d:
        title += f": {d}"
    sys.stderr.write(f"\033]0;{title}\007")
    os.environ["CLAUDE_CODE_DISABLE_TERMINAL_TITLE"] = "1"


def launch(path, cont):
    os.chdir(path)
    say(f"\n→ {config.tilde(path)}")
    set_title(path)
    pick_account()
    nxt = projects.next_step(path)
    if nxt and not cont:
        say(f"  {nxt}")
    cmd = list(config.settings().get("command") or ["claude"])
    prompt = config.settings().get("prompt")
    args = cmd + (["-c"] if cont else ([prompt] if prompt else []))
    if not shutil.which(args[0]):
        sys.exit(f"cproj: '{args[0]}' not found on PATH. Install Claude Code or set \"command\" in "
                 f"{config.tilde(os.path.join(config.DIR, 'config.json'))}.")
    os.execvp(args[0], args)


def new_project(name):
    name = (name or ask("  Folder name: ")).strip().replace("/", "-")
    if not name:
        sys.exit("No name given.")
    base = (config.roots() or [os.getcwd()])[0]
    path = os.path.join(base, name)
    if os.path.exists(path):
        say(f"  {config.tilde(path)} already exists; opening it.")
    else:
        os.makedirs(path)
        say(f"  Created {config.tilde(path)}")
    launch(path, False)


def setup():
    """Add the status line to Claude Code's settings.json after showing the change."""
    target = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or config.expand("~/.claude"), "settings.json")
    try:
        data = json.load(open(target))
    except FileNotFoundError:
        data = {}
    except ValueError:
        sys.exit(f"{target} is not valid JSON; not touching it.")
    exe = shutil.which("cproj") or "cproj"
    new = {"type": "command", "command": f"{exe} statusline", "padding": 0}
    if data.get("statusLine") == new:
        say("  Status line already set.")
        return
    if data.get("statusLine"):
        say(f"  Current status line: {json.dumps(data['statusLine'])}")
    say(f"  Will set statusLine in {config.tilde(target)} to:\n    {json.dumps(new)}")
    if ask("  Write it? [y/N] ").lower() != "y":
        sys.exit("  Nothing changed.")
    if os.path.isfile(target):
        shutil.copy2(target, target + ".before-cproj")
        say(f"  Backup: {config.tilde(target)}.before-cproj")
    data["statusLine"] = new
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    say("  Done. New Claude Code sessions show the project name at the bottom.")


def main():
    args = sys.argv[1:]
    if args[:1] in (["-h"], ["--help"], ["help"]):
        print(__doc__.strip())
        return
    if args[:1] in (["-V"], ["--version"]):
        print(f"cproj {__version__}")
        return
    if args[:1] == ["statusline"]:
        from .statusline import main as status
        return status()
    if args[:1] == ["setup"]:
        return setup()
    if args[:1] == ["label"]:
        text = " ".join(args[1:]).strip()
        config.set_label(os.getcwd(), text)
        say(f"  {config.tilde(os.getcwd())}: " + (f"label set to '{text}'" if text else "label removed"))
        return
    if args[:1] == ["new"]:
        return new_project(" ".join(args[1:]))
    cont = False
    if args[:1] == ["-c"]:
        cont, args = True, args[1:]
    picks = projects.all_projects()
    if not picks:
        sys.exit("cproj: no projects found yet. Run claude in a project folder once, or add \"roots\" to "
                 f"{config.tilde(os.path.join(config.DIR, 'config.json'))}.")
    if args:
        term = " ".join(args).lower()
        hits = name_hits(picks, term)
        if len(hits) == 1:
            launch(hits[0]["path"], cont)
        if hits:
            menu(picks, cont, (sorted(hits, key=lambda n: -n["t"]), f"Matches for '{term}'", True))
        hits = find(picks, term)
        if not hits:
            sys.exit(f"No project matching '{term}'.")
        menu(picks, cont, (hits, f"Best guesses for '{term}' (closest first)", True))
    menu(picks, cont)

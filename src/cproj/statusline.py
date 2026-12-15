"""`cproj statusline`: the Claude Code status line. Project name and label stay on screen.

Shows: [account] · project · label · git branch · model · handoff age
"""
import json
import os
import subprocess
import sys
import time

from . import config, projects

BOLD, DIM, RST, TAG = "\033[1m", "\033[2m", "\033[0m", "\033[30;46m"


def project_of(cwd):
    """Nearest folder at or above cwd that has a label, else cwd itself."""
    stop = {config.HOME, os.path.dirname(config.HOME), "/"} | {os.path.dirname(r) for r in config.roots()} \
        | set(config.roots())
    p = cwd
    while p and p not in stop:
        d = projects.describe(p)
        if d:
            return p, d
        p = os.path.dirname(p)
    return cwd, ""


def branch(cwd):
    try:
        return subprocess.run(["git", "-C", cwd, "branch", "--show-current"], capture_output=True,
                              text=True, timeout=1).stdout.strip()
    except Exception:
        return ""


def handoff_age(path):
    f = projects.handoff_file(path)
    if not f:
        return "no handoff"
    days = int((time.time() - os.path.getmtime(f)) // 86400)
    return "handoff today" if days == 0 else f"handoff {days}d"


def line(data):
    cwd = (data.get("workspace") or {}).get("current_dir") or data.get("cwd") or os.getcwd()
    model = (data.get("model") or {}).get("display_name", "")
    parts = []
    acc = config.account_for(os.environ.get("CLAUDE_CONFIG_DIR", "")) if config.accounts() else ""
    if acc:
        parts.append(f"{TAG} {acc} {RST}")
    if cwd in (config.HOME, "/") or cwd in config.roots():
        parts += [f"{BOLD}NO PROJECT{RST}", "run cproj to pick one"]
        root = None
    else:
        root, label = project_of(cwd)
        parts.append(f"{BOLD}{os.path.basename(root.rstrip('/ '))}{RST}")
        if label:
            parts.append(label)
    b = branch(cwd)
    if b:
        parts.append(f"{DIM}{b}{RST}")
    if model:
        parts.append(f"{DIM}{model}{RST}")
    if root:
        parts.append(f"{DIM}{handoff_age(root)}{RST}")
    return " · ".join(parts)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    print(line(data))

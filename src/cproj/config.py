"""Settings in ~/.config/cproj/config.json (all optional) and labels in labels.json beside it.

config.json:
  roots      folders to scan for projects besides the ones Claude Code already knows,
             e.g. ["~/code", "~/work"]
  command    what to start in the chosen folder, default ["claude"]
  prompt     first message for a fresh session, default none
  accounts   optional, for people with more than one Claude login:
             {"w": {"name": "work", "config_dir": "~/.claude"},
              "p": {"name": "personal", "config_dir": "~/.claude-personal"}}
"""
import json
import os

HOME = os.path.expanduser("~")
DIR = os.environ.get("CPROJ_HOME") or os.path.join(os.environ.get("XDG_CONFIG_HOME") or f"{HOME}/.config", "cproj")
_cache = {}


def tilde(path):
    return "~" + path[len(HOME):] if path == HOME or path.startswith(HOME + os.sep) else path


def expand(path):
    return os.path.abspath(os.path.expanduser(path))


def _load(name, default):
    if name not in _cache:
        try:
            _cache[name] = json.load(open(os.path.join(DIR, name)))
        except (OSError, ValueError):
            _cache[name] = default
    return _cache[name]


def settings():
    return _load("config.json", {})


def labels():
    return _load("labels.json", {})


def set_label(path, text):
    data = dict(labels())
    if text:
        data[tilde(path)] = text
    else:
        data.pop(tilde(path), None)
    os.makedirs(DIR, exist_ok=True)
    with open(os.path.join(DIR, "labels.json"), "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    _cache["labels.json"] = data


def roots():
    return [expand(r) for r in settings().get("roots", []) if os.path.isdir(expand(r))]


def accounts():
    return settings().get("accounts") or {}


def claude_dirs():
    """Every Claude config dir to read projects and memory from."""
    dirs = [expand(a["config_dir"]) for a in accounts().values() if a.get("config_dir")]
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    for d in ([expand(env)] if env else []) + [f"{HOME}/.claude"]:
        if d not in dirs:
            dirs.append(d)
    seen, out = set(), []
    for d in dirs:
        real = os.path.realpath(d)
        if real not in seen and os.path.isdir(d):
            seen.add(real)
            out.append(d)
    return out


def account_for(config_dir):
    """Account name whose config_dir matches, or ''."""
    if not config_dir:
        config_dir = f"{HOME}/.claude"
    for a in accounts().values():
        if expand(a.get("config_dir", "")) == expand(config_dir):
            return a.get("name", "")
    return ""

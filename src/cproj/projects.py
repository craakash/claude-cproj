"""Find Claude Code projects on disk and say what each one is.

Sources, merged: every folder listed in Claude Code's own `.claude.json`, plus folders
under the roots set in the config that hold a CLAUDE.md, a git repo or Claude memory.
"""
import glob
import json
import os
import re
import time

from . import config

SKIP = {"node_modules", "venv", ".venv", "env", "__pycache__", ".pytest_cache", "site-packages",
        "dist", "build", ".next", "target", "vendor"}
BAD_TITLE = re.compile(r"^(claude\.md|about the project|readme|project memory|context for claude.*)$", re.I)


def slug(path):
    """Claude Code's folder name for a project under <claude dir>/projects."""
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def project_dirs(path):
    """Every <claude dir>/projects/<slug> that exists for this path (one per account)."""
    return [d for d in (os.path.join(c, "projects", slug(path)) for c in config.claude_dirs()) if os.path.isdir(d)]


def memory_files(path):
    out = []
    for d in project_dirs(path):
        out += glob.glob(os.path.join(d, "memory", "*.md"))
    return out


def last_used(path):
    times = [os.path.getmtime(f) for d in project_dirs(path) for f in glob.glob(os.path.join(d, "*.jsonl"))]
    times += [os.path.getmtime(f) for f in memory_files(path)]
    if times:
        return max(times)
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0


def known_paths():
    """Folders Claude Code has run in, from each account's .claude.json."""
    out = set()
    for c in config.claude_dirs():
        # the default login keeps it at ~/.claude.json; a CLAUDE_CONFIG_DIR login keeps it inside the dir
        f = f"{config.HOME}/.claude.json" if c.rstrip("/") == f"{config.HOME}/.claude" else os.path.join(c, ".claude.json")
        try:
            out |= set(json.load(open(f)).get("projects", {}))
        except (OSError, ValueError):
            pass
    out |= session_paths()
    return {p for p in out if os.path.isdir(p) and "/.claude/worktrees/" not in p and p != config.HOME}


def session_paths():
    """Folders recovered from session files: the first "cwd" whose slug matches the folder name."""
    out = set()
    for c in config.claude_dirs():
        base = os.path.join(c, "projects")
        try:
            dirs = os.listdir(base)
        except OSError:
            continue
        for d in dirs:
            for f in sorted(glob.glob(os.path.join(base, d, "*.jsonl")), key=os.path.getmtime, reverse=True)[:2]:
                try:
                    head = open(f, errors="replace").read(20000)
                except OSError:
                    continue
                found = [p for p in re.findall(r'"cwd":"((?:[^"\\]|\\.)*)"', head) if slug(p) == d]
                if found:
                    out.add(found[0])
                    break
    return out


def is_project(path):
    return (os.path.isfile(os.path.join(path, "CLAUDE.md")) or os.path.isdir(os.path.join(path, ".git"))
            or bool(memory_files(path)))


def scan(root, depth=0, max_depth=3):
    try:
        entries = sorted(e.path for e in os.scandir(root) if e.is_dir(follow_symlinks=False)
                         and not e.name.startswith(".") and e.name not in SKIP)
    except OSError:
        return []
    out = []
    for p in entries:
        if is_project(p):
            out.append(p)
        elif depth + 1 < max_depth:
            out += scan(p, depth + 1, max_depth)
    return out


def all_projects():
    paths = set(known_paths())
    for root in config.roots():
        paths |= set(scan(root))
    return [{"path": p, "t": last_used(p), "mem": len([f for f in memory_files(p) if not f.endswith("MEMORY.md")]),
             "desc": None} for p in sorted(paths)]


def clean(text, name=""):
    t = text.strip().strip('"')
    t = re.sub(r"[`*#]", "", t)
    t = re.sub(r"\s*[\u2014\u2013]\s*", ": ", t)
    if name:
        loose = r"[\s_-]+".join(re.escape(w) for w in re.split(r"[\s_-]+", name) if w)
        t = re.sub(r"(?i)^" + loose + r"\s*[:\-]\s*", "", t)
    t = re.sub(r"(?i)[:\s]*(project memory|context for claude.*)$", "", t).strip(" :")
    return t if len(t) <= 50 else t[:49].rstrip(" ,:;") + "…"


def describe(path):
    """One short line saying what the project is: your label, CLAUDE.md title, project memory, README."""
    label = config.labels().get(config.tilde(path))
    if label:
        return label
    name = os.path.basename(path.rstrip("/ "))
    cands = []
    md = os.path.join(path, "CLAUDE.md")
    if os.path.isfile(md):
        cands += [l[2:] for l in open(md, errors="replace") if l.startswith("# ")][:1]
    proj = []
    for f in memory_files(path):
        if f.endswith("MEMORY.md"):
            continue
        head = open(f, errors="replace").read(1500)
        if re.search(r"^\s*type:\s*project", head, re.M):
            m = re.search(r"^description:\s*(.+)$", head, re.M)
            if m:
                proj.append((os.path.getmtime(f), m.group(1)))
    cands += [d for _, d in sorted(proj)][:1]  # the oldest project memory usually says what it is
    for rd in ("README.md", "readme.md"):
        if os.path.isfile(os.path.join(path, rd)):
            cands += [l[2:] for l in open(os.path.join(path, rd), errors="replace") if l.startswith("# ")][:1]
    for c in cands:
        c = clean(c, name)
        if c and not BAD_TITLE.match(c) and c.lower().replace(" ", "") != name.lower().replace("_", "").replace("-", ""):
            return c
    return ""


def handoff_file(path):
    for f in memory_files(path):
        if os.path.basename(f).lower() == "handoff.md":
            return f
    for name in ("HANDOFF.md", "handoff.md"):
        f = os.path.join(path, name)
        if os.path.isfile(f):
            return f
    return ""


def next_step(path):
    """First item under 'Open / next' or 'Next' in the project's handoff note, or ''."""
    f = handoff_file(path)
    if not f:
        return ""
    text = open(f, errors="replace").read()
    m = re.search(r"(?im)^\W*(?:open\s*/\s*next|next steps?|next)\W*\s*\n+\s*(?:\d+\.|[-*])\s*(.+)", text)
    if not m:
        return ""
    step = re.sub(r"\s*[\u2014\u2013]\s*", ": ", re.sub(r"[`*]", "", m.group(1))).strip()
    step = step if len(step) <= 70 else step[:69].rstrip(" ,:;") + "…"
    return f"next ({ago(os.path.getmtime(f))}): {step}"


def ago(t):
    d = (time.time() - t) / 86400
    if d < 1:
        return "today"
    if d < 60:
        return f"{int(d)}d"
    return f"{int(d / 30)}mo"

"""Tests run against a fake home folder with a fake Claude config, never the real one."""
import importlib
import json
import os
import sys

import pytest


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("CPROJ_HOME", raising=False)
    code = tmp_path / "code"
    specs = {
        "invoice-parser": ("# Invoice parser: PDF invoices to CSV", "reads supplier invoices with OCR"),
        "weather-bot": ("# Slack bot that posts the weather forecast", "uses an open weather API"),
        "shop-site": ("", "Next.js storefront for a bike shop"),
    }
    claude = tmp_path / ".claude" / "projects"
    known = {}
    for name, (md, mem) in specs.items():
        p = code / name
        p.mkdir(parents=True)
        if md:
            (p / "CLAUDE.md").write_text(md + "\n")
        slug = "".join(c if c.isalnum() else "-" for c in str(p))
        m = claude / slug / "memory"
        m.mkdir(parents=True)
        (m / "project.md").write_text(f"---\nname: p\ndescription: {mem}\nmetadata:\n  type: project\n---\nbody\n")
        known[str(p)] = {}
    (code / "shop-site" / ".git").mkdir()
    hm = claude / "".join(c if c.isalnum() else "-" for c in str(code / "weather-bot")) / "memory" / "handoff.md"
    hm.write_text("# Handoff\n\n**Open / next**:\n1. Add a rain alert threshold\n2. Deploy\n")
    (tmp_path / ".claude.json").write_text(json.dumps({"projects": known}))
    for mod in [m for m in sys.modules if m.startswith("cproj")]:
        del sys.modules[mod]
    import cproj.config
    importlib.reload(cproj.config)
    return tmp_path


def test_finds_projects_from_claude_json(home):
    from cproj import projects
    names = sorted(os.path.basename(n["path"]) for n in projects.all_projects())
    assert names == ["invoice-parser", "shop-site", "weather-bot"]


def test_describe_prefers_label_then_claude_md_then_memory(home):
    from cproj import config, projects
    code = home / "code"
    assert projects.describe(str(code / "invoice-parser")) == "PDF invoices to CSV"
    assert projects.describe(str(code / "shop-site")) == "Next.js storefront for a bike shop"
    config.set_label(str(code / "shop-site"), "Bike shop website")
    assert projects.describe(str(code / "shop-site")) == "Bike shop website"


@pytest.mark.parametrize("query,expected", [
    ("pdf invoices", "invoice-parser"),
    ("the slack wether thing", "weather-bot"),
    ("bike shop storefrnt", "shop-site"),
])
def test_find_by_description_with_typos(home, query, expected):
    from cproj import projects
    from cproj.find import find
    hits = find(projects.all_projects(), query)
    assert hits and os.path.basename(hits[0]["path"]) == expected


def test_next_step_from_handoff(home):
    from cproj import projects
    assert "Add a rain alert threshold" in projects.next_step(str(home / "code" / "weather-bot"))
    assert projects.next_step(str(home / "code" / "shop-site")) == ""


def test_statusline_shows_project_and_label(home):
    from cproj.statusline import line
    out = line({"workspace": {"current_dir": str(home / "code" / "invoice-parser")}, "model": {"display_name": "Sonnet"}})
    assert "invoice-parser" in out and "PDF invoices to CSV" in out and "Sonnet" in out
    assert "NO PROJECT" in line({"workspace": {"current_dir": str(home)}})


def test_statusline_walks_up_from_subfolder(home):
    from cproj.statusline import line
    sub = home / "code" / "invoice-parser" / "src" / "deep"
    sub.mkdir(parents=True)
    assert "invoice-parser" in line({"workspace": {"current_dir": str(sub)}})


def test_readme_typo_example(home):
    from cproj import projects
    from cproj.find import find
    hits = find(projects.all_projects(), "invioce parsr")
    assert hits and os.path.basename(hits[0]["path"]) == "invoice-parser"

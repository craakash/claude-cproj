# claude-cproj

Pick a Claude Code project from the terminal, start Claude in it, and keep the project name in the status line.

## Why

If you run Claude Code in the terminal across many folders, every tab looks the same. You forget which tab is which project and where you stopped last time. The desktop app and the IDE plugins show the project in the window. The terminal does not.

`cproj` fixes this in three places:

- Before you start: a menu of recent projects, each with a one-line description and the next step from its handoff note.
- While you work: a status line at the bottom of the Claude Code screen with the project name, label, git branch, model and handoff age. The terminal tab is renamed to the project as well.
- When you forget the folder name: describe the project in a few loose words, typos included, and `cproj` suggests the closest matches.

No configuration is needed. Projects come from Claude Code's own `.claude.json` and session files.

## Install

```
pipx install claude-cproj
```

or

```
pip install claude-cproj
```

The command is `cproj`. The package name on PyPI is `claude-cproj`; the name `cproj` on PyPI belongs to an unrelated C template tool from 2015.

Requirements: Python 3.9 or newer, macOS or Linux, Claude Code on your PATH. No dependencies.

## Quick start

```
cproj          # pick a project from the menu
cproj setup    # add the status line to Claude Code (asks before writing)
```

Example menu:

```
  * = Claude has memory for this project.  Add c to a number to continue its last chat (3c).

  Recent projects

   1 * invoice-parser                   today  Pulls totals and dates out of PDF invoices
       ↳ next (today): Run the parser over the March batch and check totals
   2   weather-bot                         3d  Posts a morning forecast to a chat channel
   3 * shop-site                          2mo  Storefront for a small shop
       ↳ next (2mo): Fix the checkout form on narrow screens

  [a] all projects (3)   [r] recent   [q] quit
  Type a number (1-3), a folder name, or describe the project in a few words.
  >
```

Type `1` to open invoice-parser in a fresh Claude session. Type `1c` to continue its last chat. Type `weather` to jump by folder name. Type `pdf totals` to search by description.

## Usage

```
cproj                     menu of recent projects; pick by number or type a name
cproj api                 open the folder whose name matches "api"
cproj invoice parser pdf  no folder by that name: suggest projects whose text matches the words
cproj -c api              same, continuing the last conversation there
cproj new NAME            create a folder under your first root (or the current folder) and start Claude
cproj label "TEXT"        set the one-line label for the current folder ("" removes it)
cproj setup               add the cproj status line to Claude Code's settings.json
cproj statusline          the status line itself (Claude Code calls this)
cproj --help
cproj --version
```

### The menu

The menu lists the eight most recently used projects. Recency is the newest of the project's session files and memory files in Claude's config directory, or the folder's own modification time if there are none.

Each row shows:

- `*` when the project has Claude memory files (other than the index `MEMORY.md`).
- The folder name. When two listed folders share a name, the parent folder is shown as well (`api / v2`).
- How long ago it was last used: `today`, `3d`, `2mo`.
- A one-line description. In order of preference: your label, the first `# ` heading in `CLAUDE.md`, the `description:` line of the oldest project memory file marked `type: project`, or the first `# ` heading in `README.md`. Headings that only repeat the folder name or say "README" or "CLAUDE.md" are skipped. Descriptions are cut at 50 characters.
- If a handoff note exists, its first "Open / next" step with the age of the note.

Keys:

- A number opens that project in a new Claude session.
- A number followed by `c` (for example `3c`) runs `claude -c` there, continuing the last conversation.
- `a` lists all projects, newest first, without the next-step lines.
- `r` returns to the recent list.
- `q`, or an empty line, quits.
- Any other text is treated first as a folder name, then as a description.

### Opening a project

`cproj` changes into the folder, renames the terminal tab, picks the account if you have more than one configured, prints the next step from the handoff note, and then replaces itself with the `claude` process. When Claude exits, you are back in your shell where you started.

### Where projects come from

Three sources, merged and deduplicated:

1. The `projects` keys of `.claude.json` for each Claude config directory (`~/.claude.json` for the default login, `<config_dir>/.claude.json` for a `CLAUDE_CONFIG_DIR` login).
2. The `cwd` recorded in the two most recent session files under `<config_dir>/projects/<slug>/`, for projects that `.claude.json` no longer lists.
3. If you set `roots` in the config, every folder under those roots, up to three levels deep, that has a `CLAUDE.md`, a `.git` directory or Claude memory files. `node_modules`, virtual environments, build output and dotfolders are skipped.

Folders that no longer exist, Claude worktrees and your home folder are left out.

If no projects are found, `cproj` says so and exits. Run `claude` in a project folder once, or add `roots` to the config.

## How find works

When the text you type does not match a folder name, `cproj` scores every project against it and shows the six best.

Each project gets a bag of words built from its own files:

- Folder name and parent folder name (weight 3).
- Its description, as shown in the menu (weight 3).
- Each Claude memory file: the file name and its `description:` line, or the first 800 characters of `MEMORY.md` (weight 1).
- The first 40 lines of `CLAUDE.md` and the first 20 lines of `README.md` (weight 1).

Words are lowercased, split on non-alphanumerics, stripped of common suffixes (`ing`, `ies`, `es`, `ed`, `s`) and filtered against a short stopword list. Your query is tokenised the same way.

Each query word is matched exactly if it exists in the vocabulary. If not, `cproj` takes up to three close spellings (`difflib`, cutoff 0.78) and up to three vocabulary words that start with the query word (for words of four letters or more), each at 80 percent weight. So `invioce parsr` still finds `invoice-parser`.

The score per project is tf-idf summed over matched query words, multiplied by the share of query words that matched, so projects that match more of your words rank higher.

Everything runs locally in Python's standard library. There are no network calls and no model calls.

## Status line

`cproj setup` writes this into Claude Code's `settings.json`:

```json
"statusLine": {"type": "command", "command": "/path/to/cproj statusline", "padding": 0}
```

It shows the current value if one exists, shows the new value, and asks `Write it? [y/N]`. On yes, it copies the file to `settings.json.before-cproj` first and then writes. If `settings.json` is not valid JSON, it exits without touching it. The file is `$CLAUDE_CONFIG_DIR/settings.json` if that variable is set, otherwise `~/.claude/settings.json`.

Claude Code then runs `cproj statusline` and passes session JSON on stdin. The output line is:

```
shop-site · Storefront for a small shop · main · Sonnet · handoff 2d
```

Parts, left to right:

- Account tag, only if you configured `accounts` and the current `CLAUDE_CONFIG_DIR` matches one of them.
- Project name in bold. `cproj` walks up from the current folder until it finds one with a description (label, `CLAUDE.md` heading, project memory description or `README.md` heading), stopping at your home folder, any configured root, or the parent of a root. So a session started in `shop-site/src/checkout` still shows `shop-site`.
- The description, if there is one.
- Git branch, from `git branch --show-current`, if the folder is in a repository.
- Model display name, as reported by Claude Code.
- Handoff age: `handoff today`, `handoff 5d` or `no handoff`.

In your home folder, at `/`, or directly in a configured root, the line reads `NO PROJECT · run cproj to pick one`.

### Terminal tab title

On launch, `cproj` sets the tab title to the folder name, followed by the description when there is one (`shop-site: Storefront for a small shop`). It also sets `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1` so Claude Code does not rename the tab afterwards.

## Config

Optional. Lives in `~/.config/cproj/config.json` (or `$XDG_CONFIG_HOME/cproj/`, or `$CPROJ_HOME` if set). All keys are optional.

```json
{
  "roots": ["~/code", "~/work"],
  "command": ["claude"],
  "prompt": "Read the handoff note and tell me where we stopped.",
  "accounts": {
    "w": {"name": "work", "config_dir": "~/.claude"},
    "p": {"name": "personal", "config_dir": "~/.claude-personal"}
  }
}
```

- `roots`: folders to scan for projects in addition to the ones Claude Code already knows. Also where `cproj new` creates folders (the first root). Default: none.
- `command`: what to start in the chosen folder. Default `["claude"]`. If the command is not on PATH, `cproj` exits with a message.
- `prompt`: first message for a fresh session, passed as an argument to the command. Not used with `-c`. Default: none.
- `accounts`: for more than one Claude login. Each entry has a one-letter key, a `name` and a `config_dir`. With two or more accounts, `cproj` asks which one to use on every launch (Enter picks the first) and sets `CLAUDE_CONFIG_DIR` accordingly, or unsets it for `~/.claude`. Projects and memory are read from every listed `config_dir`. The account name appears as a tag at the start of the status line.

Labels set with `cproj label` are stored in `labels.json` in the same directory, keyed by the folder path with `~` for home.

## Handoff notes

A handoff note is a short Markdown file that says where you stopped. `cproj` looks for it in two places, in this order:

1. `handoff.md` in the project's Claude memory folder (`<config_dir>/projects/<slug>/memory/`).
2. `HANDOFF.md` or `handoff.md` in the project folder itself.

The menu shows the first list item under a heading named `Open / next`, `Next steps` or `Next`. The status line shows the file's age. Example:

```markdown
# Handoff

## Done
- Parser handles multi-page invoices.

## Open / next
1. Run the parser over the March batch and check totals.
2. Add a test for invoices with no due date.
```

A simple habit: before closing a session, ask Claude to write or update the handoff note with what was done and what comes next. The next time you run `cproj`, the first open item is on the menu.

## Privacy

`cproj` reads only local files: Claude Code's `.claude.json`, session and memory files under the Claude config directory, and `CLAUDE.md`, `README.md` and handoff notes inside your project folders. It runs `git branch --show-current` for the status line.

It writes only to its own config directory (`labels.json`) and, after you answer yes to `cproj setup`, to Claude Code's `settings.json`, with a backup made first.

It makes no network requests and calls no models.

## License

MIT. See `LICENSE`.

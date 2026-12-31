# only-what-i-asked

**Stop Claude Code, Codex, Cursor and OpenClaw from changing what you didn't ask for.**

![Demo: owia check catching 4 errors and 3 warnings in an agent diff](examples/demo.gif)

You ask your coding agent to fix one bug. It also refactors a file you never mentioned, deletes a comment that explained a workaround, skips the test that was failing, and leaves the old code behind an `if USE_LEGACY:` flag. You find out in the diff, or in production.

`only-what-i-asked` is an agent skill plus a small checker. Before editing, the agent declares which files the task needs. Afterwards, a script compares the **real diff** with that scope and flags every drive-by change. The agent then has to revert or justify each one. Ideas it had along the way go into a "suggested follow-ups" list for you to decide on, instead of into your code.

[![ci](https://github.com/jayahareeswarreddy/only-what-i-asked/actions/workflows/ci.yml/badge.svg)](https://github.com/jayahareeswarreddy/only-what-i-asked/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.8%2B-blue)
![deps](https://img.shields.io/badge/dependencies-0-brightgreen)
![license](https://img.shields.io/badge/license-MIT-green)

## What it looks like

The task was *"fix: discount is applied as an amount, not a fraction"*, and only `cart.py` was in scope. The agent fixed the bug, plus the usual extras:

```text
$ owia.py check
only-what-i-asked — fix: discount is applied as an amount, not a fraction
Changed: 4 files (+10 -5)
  M cart.py (+3 -2)
  A helpers/money.py (+2 -0)
  M tests/test_cart.py (+4 -0)
  M utils.py (+1 -3)

ERROR  P7  helpers/money.py  new file not in scope (allow it with --allow-new, or remove it)
ERROR  P1  tests/test_cart.py  changed but not in scope
ERROR  P6  tests/test_cart.py:7  test skipped/focused: @pytest.mark.skip
ERROR  P1  utils.py  changed but not in scope
WARN   P4  cart.py:2  comment removed: # discount is a fraction (0.1 = 10%), not a percentage - see issue #42
WARN   P8  cart.py:3  dead-code guard added: if USE_LEGACY_DISCOUNT:
WARN   P5  utils.py:5  definition removed: legacy_round

4 errors, 3 warnings
```

That is real output. Reproduce it with `python examples/run_demo.py`. For results from a real Claude Code agent, see [examples/real-agent-runs.md](examples/real-agent-runs.md).

## What it catches

| | Pattern | Level | Seen in the wild |
|---|---|---|---|
| P1 | Files changed, deleted or renamed outside the task | error | [Cursor: ~18 files touched for a 1-file task](https://forum.cursor.com/t/linear-cursor-cloud-agent-sonnet-4-5-makes-overly-broad-edits-touches-18-files-when-only-1-2-expected/165633) |
| P2 | Scattered "improvements" and formatting-only edits inside an allowed file | warn | [Claude Code: unrequested modifications](https://claudeissues.com/issue/18695-bug-claude-code-makes-unrequested-modifications-outside-task-scope) |
| P3 | Tests that passed before the edit fail after it | error | [Unrequested change took a page down](https://claudeissues.com/issue/83531-agent-makes-unrequested-out-of-scope-changes-one-took-a-working-page-down-and-cl) |
| P4 | Comments deleted | warn | [Cursor deleted all the comments](https://dev.to/nedcodes/cursor-deleted-all-the-comments-in-my-file-30ad) |
| P5 | Functions/classes removed, large deletions | warn | [Agent deletes code during small edits](https://discuss.ai.google.dev/t/agent-deletes-existing-code-while-making-small-edits/128804) |
| P6 | Tests deleted, assertions removed, `skip`/`.only`/`xit` added; assertions swapped | error / warn | [It tried to delete all my tests](https://engineered.at/articles/that-time-it-tried-to-delete-all-my-tests) |
| P7 | New files nobody asked for; big net additions | error / warn | [Over-engineering](https://codersera.com/blog/how-to-stop-claude-code-over-engineering-2026/) |
| P8 | Old code kept behind `if False`/legacy flags, or commented out | warn | [29% of passing agent patches keep code the human fix deleted](https://arxiv.org/abs/2601.17581) |
| P9 | Single-line comparison or Boolean return flip | warn | Review boundary and fallback changes |

Details and fixes for each pattern: [references/patterns.md](skills/only-what-i-asked/references/patterns.md).

## Behavior changes in allowed files

P9 warns on isolated one-line edits such as `if count <= limit:` becoming `if count < limit:` or a Boolean return flipping. It checks Python and JS/TS files, including JSX and TSX. Multi-line logic still requires review.

## Install

The local installers also detect Cursor in ~/.cursor. Reinstalling updates the shipped files and preserves unrelated files.

You need Python 3.8+ and git. There is nothing else to install.

**Any agent** (Claude Code, Codex, Cursor, OpenCode and 75+ more, via [skills.sh](https://skills.sh)):

```bash
npx skills add jayahareeswarreddy/only-what-i-asked
```

**Claude Code** (plugin, every project):

```bash
claude plugin marketplace add jayahareeswarreddy/only-what-i-asked
claude plugin install only-what-i-asked@only-what-i-asked
```

The plugin also installs **hooks**: a session-start reminder, and a stop-time scope check that keeps the agent working while `owia.py check` reports errors. That makes the plugin the most reliable way to use this in Claude Code.

**Claude Code, Codex, OpenClaw** (installer, copies the skill to every agent it finds):

```bash
git clone https://github.com/jayahareeswarreddy/only-what-i-asked
cd only-what-i-asked
./install.sh            # macOS / Linux / Git Bash
.\install.ps1           # Windows PowerShell
```

**Manual:** copy `skills/only-what-i-asked/` into your agent's skills folder:

| Agent | Folder |
|---|---|
| Claude Code | `~/.claude/skills/` (or `.claude/skills/` in one project) |
| Codex | `~/.agents/skills/` (or `.agents/skills/` in one project) |
| OpenClaw | `~/.openclaw/skills/` or `~/.agents/skills/` |
| Anything else that reads `SKILL.md` | its skills folder |

For an agent without skill support (for example Cursor rules or Aider), paste the workflow from [SKILL.md](skills/only-what-i-asked/SKILL.md) into its rules file. The checker is a plain CLI and works anywhere.

Start a new agent session afterwards.

### Make it run on every edit (recommended)

Agents decide for themselves when to load a skill, and on a small, "obvious" fix they often skip it. We tested this with Claude Code (Opus 5.5). With the skill installed and no rule, it used the skill in only 1 of 3 runs. With this one line in the agent's instruction file, it used the skill in 3 of 3 runs, declared the scope, ran the check and reported the result ([run log](examples/real-agent-runs.md)):

```markdown
Before editing any file, use the only-what-i-asked skill: declare the scope, make the change, run its check, and resolve every finding.
```

| Agent | Put the line in |
|---|---|
| Claude Code | `~/.claude/CLAUDE.md` (all projects) or `CLAUDE.md` in a repo |
| Codex | `~/.codex/AGENTS.md` (all projects) or `AGENTS.md` in a repo |
| OpenClaw and other `AGENTS.md` readers | `AGENTS.md` in a repo |

The installers print this line for you, but they never edit your instruction files.

## How it works

1. **`start`** stores a snapshot of your whole working tree (tracked and untracked files, minus ignored ones) as a git tree object, plus the declared scope in `.owia/scope.json`. Your index, stash, branches and files are never touched. The only writes are `.owia/` and one line in `.git/info/exclude` that keeps `.owia/` out of `git status`.
2. The agent edits. If a file outside the scope genuinely has to change, it runs `allow <path> --why "..."`. When it only wants to "improve" something, it runs `note "..."` and leaves the code alone.
3. **`check`** snapshots again and diffs the two trees, so your own uncommitted work from before `start` is never blamed on the agent. It runs the 8 pattern checks and prints findings. It exits with 0 if clean, 1 for warnings and 2 for errors.
4. The agent reverts each finding (`owia.py revert <path>` restores a file to its state at `start`) or justifies it and ends with a summary for you: changed files, widened scope, kept warnings with reasons, and follow-up suggestions.

You can also use the CLI yourself:

```bash
python skills/only-what-i-asked/scripts/owia.py start --task "fix login redirect" --allow src/auth/ --test-cmd "pytest -q"
# ... let the agent work ...
python skills/only-what-i-asked/scripts/owia.py check          # or --json for CI / scripts
```

## FAQ

### Claude Code keeps changing files I didn't ask for. Will this stop it?

It catches it every time and makes the agent undo it. Rules in `CLAUDE.md` alone are [often ignored](https://claudeissues.com/issue/6059-bug-fixing-frenzies-totally-not-follow-super-clear-and-restrictive-claude-md-and), because the agent grades its own work. Here a script grades it, from the actual diff.

### Cursor / Claude deleted my comments. Does it catch that?

Yes (P4). Any comment line removed and not re-added elsewhere in the file is flagged with its line number.

### My AI agent deleted or skipped my tests to make them pass

That's P6, an error: deleted test files, removed assertions, and new `@pytest.mark.skip`, `it.skip`, `describe.only`, `xit`, `@Disabled`, `t.Skip` markers. An assertion line that is changed, or removed while another is added elsewhere in the file, is a warning that shows the old line, because the script cannot tell whether the new one is looser. Only lines that contain the assertion call are inspected, so an edit to an argument on a later line is not seen. With `--test-cmd`, it also catches tests that passed before the edit and fail after it (P3).

### Does it block edits before they happen?

No. It checks after editing, which works the same in every agent. A pre-edit blocking hook for Claude Code is on the roadmap.

### How is this different from prompt rules or other "scope creep" guards?

Prompt-based guards (rules files, [stop-that-shit](https://github.com/lennney/stop-that-shit), system prompts) tell the agent to do less. This tool checks what it actually did. Use both if you like.

### My project isn't a git repo

The checker needs git. The skill tells the agent to fall back to reviewing its diff by hand against the 9 patterns. Running `git init` once is usually easier.

### Will it be noisy?

Only four things are errors: out-of-scope files, unallowed new files, removed or skipped tests, and broken tests. Everything else is a warning with a line number that the agent can justify in one sentence. A plain in-scope edit produces no output; the test suite guards that case.

## Development

```bash
python -m unittest discover -s tests -v   # 66 tests, no dependencies
python examples/run_demo.py
```

CI runs on Linux, macOS and Windows. Issues and pull requests are welcome, especially new false-positive or false-negative cases. Please include a failing test.

## Part of a series

- [who-broke-it-first](https://github.com/jayahareeswarreddy/who-broke-it-first) traces a regression to the first failing commit.

Next in the series: [where-we-left-off](https://github.com/jayahareeswarreddy/where-we-left-off), which makes agents continue where you left off between sessions.
- [break-the-loop](https://github.com/jayahareeswarreddy/break-the-loop): stops agents retrying the same failing fix

## License

MIT

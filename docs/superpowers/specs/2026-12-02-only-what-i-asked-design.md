# only-what-i-asked — design

Date: 2026-12-02
Status: approved by user 2026-12-02 (name, trigger, approach B, all 8 patterns)

## Intent

Coding agents (Claude Code, Codex, OpenClaw, Cursor, Gemini CLI, …) routinely change
more than they were asked to: they refactor files nobody mentioned, "improve" nearby code,
strip comments, weaken tests, and leave old code wrapped in guards instead of removing it.
Users usually notice only in the diff, or not at all. Rules in CLAUDE.md / AGENTS.md alone
are widely reported to be ignored.

`only-what-i-asked` is an agent skill plus a small checker script. The agent declares the scope
of the task before editing; after editing, the script compares the actual diff against that
scope and flags drive-by changes mechanically. The agent must revert or justify each flag,
and moves anything it *wanted* to change into a "suggested follow-ups" list instead of doing it.

Why: the user hits this constantly and wants it fixed for themselves and for others. It is
also a public portfolio project, so it should be easy to install, easy to understand in
10 seconds from the README, and credible (tested, sourced).

### Positioning and discoverability

The user wants the repo to come up first when people search for a fix. The closest existing
project, `lennney/stop-that-shit` (~4.1k stars, Codex-first, Chinese-first), owns the phrase
"AI scope creep" and works through prompts/hooks that tell the agent to do less. It does not
inspect the resulting diff. `only-what-i-asked` therefore positions on **verifying the diff**:
it catches out-of-scope files, deleted comments and weakened tests whatever the agent claims.
Discoverability plan:

- Name mirrors the complaint users type ("changes I didn't ask for").
- Repo description and topics carry the agent names (claude-code, codex, cursor, openclaw,
  gemini-cli, agent-skills) plus the concrete symptoms (deleted comments, deleted tests,
  unrequested changes, diff check).
- README section headings use the exact search phrasings found in the research, e.g.
  "Claude Code keeps changing files I didn't ask for", "Cursor deleted my comments",
  "AI agent deleted my tests to make them pass".
- README links to the public reports (patterns table) and states plainly how it differs
  from prompt-only guards.

### Trigger

Automatic on every code-editing task (user decision). The SKILL.md description is written to
trigger whenever the agent is about to modify existing files in a git repository. Trivial
single-line edits the user dictated exactly (e.g. "fix the typo on line 3") skip the
start/check cycle; everything else runs it.

## Goals

- Detect all 8 drive-by patterns found in public reports:
  1. Edits to files outside the declared scope
  2. Unrequested "improvements" to nearby code in in-scope files
  3. Breaking working code
  4. Deleting comments
  5. Deleting unrelated code during a small edit
  6. Weakening or deleting tests (deleted tests, removed assertions, added skips/`.only`)
  7. Over-engineering (new files, abstractions, large net additions)
  8. Wrapping old code in guards / commenting it out instead of removing it
- One skill folder that works unchanged in every agent that reads `SKILL.md`.
- Checker has zero dependencies beyond Python 3.8+ and git.
- Redirect the agent's urge to improve into a written follow-up list, not silent edits.

## Non-goals

- Blocking edits before they happen (that is approach C: optional Claude Code hook, later).
- Judging whether the in-scope change is *correct* — that is the tests' and reviewer's job.
- Supporting non-git projects in v1 (the skill tells the agent to fall back to a manual review).
- A dashboard, MCP server, or persistent tracker (what the 4-star `scopelock` does).

## Anti-goals (failure even if it "works")

- Noisy: flags every legitimate change, so agents and users learn to ignore it.
  → Only out-of-scope files and test weakening are errors; the rest are warnings with line refs.
- Blaming the agent for the user's own uncommitted work. → Baseline is the working tree at
  `start`, not HEAD.
- Slowing simple tasks to a crawl. → `start` and `check` are one command each, under a second
  on normal repos.
- Agent-specific: works great in Claude Code, broken elsewhere.

## Constraints

- Agents run on Windows, macOS, Linux; the script must avoid shell-isms and use `git` via
  subprocess with argument lists.
- The script never modifies the user's files, index, or stashes. It only reads.
- State lives in `.owia/` at the repo root, and the script adds that folder to
  `.git/info/exclude` (local-only, never touches the user's `.gitignore`).

## Approaches considered

- **A. Instructions only.** Portable, zero install. Rejected as the main approach: the agent
  grades itself, which is exactly what fails today.
- **B. Instructions + checker script (chosen).** The script gives mechanical, unarguable
  findings; the skill gives the workflow. Portable to any agent with a shell.
- **C. B + pre-edit hooks.** Strongest, but per-tool code that breaks as tools change.
  Deferred to an optional add-on for Claude Code.

User picked B and delegated the remaining how.

## Design

### Workflow the skill enforces

1. **Declare scope** before the first edit:
   `python scripts/owia.py start --task "<one line>" --allow <paths/globs>... [--allow-new <globs>] [--allow-tests] [--test-cmd "<cmd>"]`
   The agent restates the task to the user in one line along with the allowed files.
2. **Edit.** If the agent discovers another file truly must change to complete the task,
   it widens scope explicitly (`owia.py allow <path> --why "..."`), which is recorded and shown
   in the final report. Things it merely *wants* to improve go to `owia.py note "<suggestion>"`.
3. **Check** after editing: `python scripts/owia.py check`. Exit 0 clean, 1 warnings, 2 errors.
4. **Resolve** every finding: revert the hunk, or justify it in one line in the final report.
   Errors must be reverted or the scope widened with the user's OK.
5. **Report** to the user: what changed (files, +/- lines), any widened scope with reasons,
   justified warnings, and the follow-up suggestions list.

### Checks (mapping to the 8 patterns)

Diff = baseline snapshot at `start` vs current working tree, including new untracked files.

| # | Check | Level |
|---|-------|-------|
| 1 | Changed/deleted/renamed file not matching `--allow`/`--allow-new` | error |
| 2 | In-scope file with many separate hunks, or hunks touching functions/blocks other than where the first-declared change lives; lists each hunk with its function context so the agent must justify it; whitespace/format-only hunks flagged separately | warn |
| 3 | If `--test-cmd` given: run it at `start` and `check`; anything passing before and failing after is an error | error |
| 4 | Comment lines removed and not re-added (per-language comment syntax) | warn |
| 5 | Removed definitions (function/class/method signatures) and deletions above a threshold | warn |
| 6 | Test file deleted; assertions removed; skip/only/xfail/disabled markers added (pytest, unittest, jest/vitest/mocha, go, junit, rspec) — unless `--allow-tests` | error |
| 7 | New files not allowed by `--allow-new`; net added lines summary per file | warn (new file = error) |
| 8 | Added `if False`/`if (false)`/`if 0`/legacy-flag guards around existing code; added commented-out code | warn |

Output: compact human-readable text by default (one line per finding with `file:line`),
`--json` for machines. Thresholds configurable via flags; sensible defaults.

### Packaging & distribution (for reach / stars)

- Repo layout: `skills/only-what-i-asked/` (SKILL.md, `scripts/owia.py`, `references/patterns.md`
  with the 8 patterns and public sources), `tests/`, `README.md`, `LICENSE` (MIT),
  `install.sh` + `install.ps1`, Claude Code plugin marketplace manifest
  (`.claude-plugin/`) for `claude plugin install`.
- Installer copies the skill to every agent dir it finds: `~/.claude/skills`,
  `~/.agents/skills` (Codex), OpenClaw's skills dir, and prints what it did.
- README: one-sentence pitch, a before/after terminal capture of `owia check` catching a real
  drive-by diff, the 8-patterns table with source links, 3-line install per agent, FAQ
  ("does it block edits?" "non-git?").
- Tests: stdlib `unittest`, one fixture git repo per pattern plus a clean-diff case to guard
  against noise. CI on GitHub Actions across Windows/macOS/Linux.

## Decided by the user

- Approach B; cover all 8 patterns; build for broad usefulness and GitHub stars.
- Name `only-what-i-asked`; runs automatically on every code edit.

## Calls I made (check these)

- CLI file `owia.py`, state dir `.owia/`.
- Python stdlib over Node: present on nearly every dev machine and in agent sandboxes.
- Baseline = working tree at `start` (via `git stash create` + untracked list), not HEAD.
- Only out-of-scope files, new unallowed files, test weakening and test regressions are errors.
- MIT license.
- Project folder: `jaya-github/only-what-i-asked/`, its own git repo; nothing is pushed to GitHub
  without the user's go-ahead.

## Left to the builder

- Exact heuristics and default thresholds for patterns 2, 5, 7, 8 (tune against fixtures to
  keep the clean-diff case silent).
- OpenClaw's exact skills path (verify from its docs before writing the installer).
- Wording of SKILL.md, kept short so agents actually follow it.

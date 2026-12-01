# only-what-i-asked Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A cross-agent skill plus a zero-dependency Python checker that compares a coding agent's actual diff against the scope declared before editing, and flags the 8 drive-by patterns.

**Architecture:** `owia.py start` snapshots the whole working tree (tracked + untracked, respecting .gitignore) into a git tree object using a temporary index, and stores the declared scope in `.owia/scope.json`. `owia.py check` snapshots again, diffs the two trees with `git diff`, runs pattern checks over file statuses and zero-context hunks, and prints findings. SKILL.md tells the agent when to run each command and how to resolve findings.

**Tech Stack:** Python ≥3.8 stdlib only (argparse, dataclasses, fnmatch, json, re, subprocess, tempfile, unittest), git ≥2.20, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-02-only-what-i-asked-design.md`

## Global Constraints

- Python 3.8+ stdlib only; no third-party imports anywhere in `skills/`.
- Never modify the user's working tree, real index, HEAD, stashes or `.gitignore`. Snapshots use `GIT_INDEX_FILE` pointing at a temp file.
- State lives in `<repo root>/.owia/`; `start` appends `.owia/` to `.git/info/exclude` once.
- All git calls: `subprocess.run([...], cwd=root, capture_output=True)` with argument lists, never `shell=True` (except the user-supplied `--test-cmd`, which runs with `shell=True` by design).
- Exit codes for `check`: 0 clean, 1 warnings only, 2 any error, 3 usage/setup problem (not a git repo, no `start` yet).
- Levels: errors = out-of-scope file (P1), test regression (P3), test weakening (P6), unallowed new file (P7). Everything else is a warning.
- Default thresholds: `--max-hunks 3`, `--max-removed 80`, `--max-added 150` (per file).
- Works on Windows, macOS, Linux; paths in output are repo-relative POSIX.
- Names: skill folder `skills/only-what-i-asked/`, CLI `scripts/owia.py`, package `scripts/owia_core/`.
- No co-author/"Generated with" lines in commits.

## Review Focus

1. **CRLF / autocrlf on Windows** — a file whose only change is line endings must yield one "formatting-only" warning, not a whole-file rewrite flagged as deleted code/comments. (Task 4 test `test_line_ending_only_change`.)
2. **Running from a subdirectory** — `start`/`check` invoked from `repo/src/` must resolve the repo root and match globs against root-relative paths. (Task 2 test `test_start_from_subdirectory`.)
3. **`check` before `start`, or outside git** — clear one-line message and exit 3, no traceback. (Task 5 tests `test_check_without_start`, `test_not_a_git_repo`.)
4. **Binary files and paths with spaces/unicode** — binary changes get scope checks only; odd paths survive git quoting (use `-z`). (Task 1 test `test_paths_with_spaces_and_binary`.)
5. **Renames** — renaming an allowed file to a new path is allowed only if the new path matches `--allow` or `--allow-new`. (Task 3 test `test_rename_requires_new_path_allowed`.)

---

### Task 1: Repo scaffold and git snapshot/diff layer

**Files:**
- Create: `skills/only-what-i-asked/scripts/owia_core/__init__.py` (empty)
- Create: `skills/only-what-i-asked/scripts/owia_core/gitio.py`
- Create: `tests/helpers.py`, `tests/test_gitio.py`, `.gitignore` (`__pycache__/`, `.owia/`)

**Interfaces:**
- Produces:
  - `class GitError(Exception)`
  - `find_root(cwd: Path) -> Path` — raises `GitError("not a git repository")`
  - `snapshot(root: Path) -> str` — tree SHA of working tree incl. untracked, excl. ignored and `.owia/`
  - `@dataclass FileChange(path: str, status: str, old_path: Optional[str], binary: bool)`; status ∈ `A M D R T`
  - `changed_files(root: Path, base: str, head: str) -> List[FileChange]`
  - `@dataclass Hunk(old_start: int, old_len: int, new_start: int, new_len: int, context: str, removed: List[Tuple[int,str]], added: List[Tuple[int,str]])`
  - `hunks(root: Path, base: str, head: str, path: str) -> List[Hunk]`
  - tests/helpers.py: `make_repo(files: Dict[str,str|bytes]) -> Path` (temp dir, `git init`, user config, commit), `write(root, rel, content)`, `run_cli(root, *args) -> subprocess.CompletedProcess` (runs `python owia.py` with cwd=root)

- [ ] **Step 1: Write failing tests** in `tests/test_gitio.py`:
  - `test_snapshot_includes_untracked_and_skips_ignored`: repo with `.gitignore` containing `build/`; write `new.txt` and `build/x`; diff between commit tree and `snapshot()` lists `new.txt` (status `A`) and not `build/x`.
  - `test_snapshot_does_not_touch_index`: `git status --porcelain` output identical before and after `snapshot()`.
  - `test_changed_files_statuses`: modify `a.py`, delete `b.py`, `git mv`-free rename via write+delete with identical content → statuses `M`, `D`, `R` with `old_path`.
  - `test_hunks_zero_context`: change line 2 and line 10 of a 12-line file → 2 hunks; first `removed == [(2,"old")]`, `added == [(2,"new")]`.
  - `test_paths_with_spaces_and_binary`: `dir with space/ünï.txt` modified and `img.bin` (bytes with `\x00`) modified → both reported, `img.bin.binary is True`.
- [ ] **Step 2:** Run `python -m unittest discover -s tests -v` → FAIL (module not found).
- [ ] **Step 3: Implement `gitio.py`.** `snapshot`: copy `.git/index` (path from `git rev-parse --git-path index`) to a temp file if it exists (reuses stat cache for speed), then with env `GIT_INDEX_FILE=<tmp>` run `git add -A -- . ":(exclude).owia"` and `git write-tree`; delete temp. `changed_files`: `git diff --name-status -z -M base head` plus `git diff --numstat -z -M` to set `binary` (numstat `-\t-`). `hunks`: `git diff -U0 --no-color base head -- <path>` (rename: pass both paths), parse `@@ -a,b +c,d @@ ctx` headers; omitted counts mean 1.
- [ ] **Step 4:** Run tests → PASS.
- [ ] **Step 5:** `git add -A && git commit -m "feat: git snapshot and diff layer"`

### Task 2: Scope state and the start / allow / note / status commands

**Files:**
- Create: `skills/only-what-i-asked/scripts/owia_core/scope.py`, `skills/only-what-i-asked/scripts/owia.py`
- Test: `tests/test_scope.py`

**Interfaces:**
- Consumes: `find_root`, `snapshot`, `GitError` (Task 1).
- Produces:
  - `@dataclass Scope(task: str, allow: List[str], allow_new: List[str], allow_tests: bool, test_cmd: Optional[str], baseline: str, tests_passed_at_start: Optional[bool], widened: List[Dict[str,str]], notes: List[str], created: str)`
  - `save(root: Path, scope: Scope) -> None`, `load(root: Path) -> Scope` (raises `FileNotFoundError` when absent), `ensure_excluded(root: Path) -> None`
  - `matches(path: str, patterns: List[str]) -> bool` — fnmatch on POSIX path; a pattern ending in `/` or naming an existing directory matches everything beneath; `**` handled by fnmatch's `*` crossing `/`.
  - CLI: `owia.py start --task TEXT --allow P [P...] [--allow-new P...] [--allow-tests] [--test-cmd CMD]`, `owia.py allow PATH --why TEXT`, `owia.py note TEXT`, `owia.py status`, `owia.py check [--json] [--max-hunks N] [--max-removed N] [--max-added N]` (check body lands in Task 5). `owia.py` inserts its own directory at `sys.path[0]` (works under `python -I`).

- [ ] **Step 1: Write failing tests:**
  - `test_matches`: `matches("src/a.py", ["src/"])`, `matches("src/x/a.py", ["src/*.py"])` is True (fnmatch `*` crosses `/`), `matches("lib/a.py", ["src/"])` False, `matches("README.md", ["README.md"])` True.
  - `test_start_writes_scope_and_exclude`: `run_cli(root, "start", "--task", "fix login", "--allow", "auth.py")` exit 0; `.owia/scope.json` has `task == "fix login"`, `allow == ["auth.py"]`, 40-hex `baseline`; `.git/info/exclude` contains `.owia/` exactly once after running `start` twice.
  - `test_start_from_subdirectory`: run with cwd `root/src` and `--allow src/a.py` → scope saved at `root/.owia/scope.json`, allow stored as given (root-relative).
  - `test_allow_and_note_append`: after start, `allow b.py --why "caller must change"` and `note "rename helper later"` → `widened == [{"path":"b.py","why":"caller must change"}]`, `notes == ["rename helper later"]`; `status` output contains `fix login`, `b.py`, `rename helper later`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3: Implement `scope.py` and `owia.py`** (argparse subcommands). `start` with `--test-cmd` runs it via `run_tests` from Task 5 — until then store `tests_passed_at_start=None`. Effective allow list for checks = `allow + [w["path"] for w in widened]`.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: scope state and start/allow/note/status`.

### Task 3: Error-level checks — out-of-scope files (P1), test weakening (P6), new files (P7)

**Files:**
- Create: `skills/only-what-i-asked/scripts/owia_core/checks.py`
- Test: `tests/test_checks_errors.py`

**Interfaces:**
- Consumes: `FileChange`, `Hunk` (Task 1); `Scope`, `matches` (Task 2).
- Produces:
  - `@dataclass Finding(level: str, pattern: int, path: str, line: Optional[int], message: str)`; level ∈ `"error" "warn"`
  - `check_scope(changes: List[FileChange], scope: Scope) -> List[Finding]` (P1 and the new-file half of P7)
  - `is_test_file(path: str) -> bool`
  - `check_tests(changes: List[FileChange], hunks_by_path: Dict[str,List[Hunk]], scope: Scope) -> List[Finding]` (P6)
  - Tests build `Scope`/`FileChange`/`Hunk` objects directly — no git needed.

- [ ] **Step 1: Write failing tests:**
  - `test_out_of_scope_modify_is_error`: allow `["auth.py"]`, changes `M auth.py`, `M utils.py` → exactly one finding, `level=="error"`, `pattern==1`, `path=="utils.py"`.
  - `test_new_file_needs_allow_new`: `A helpers/retry.py` with allow `["auth.py"]` → error pattern 7; with `allow_new=["helpers/"]` → none.
  - `test_rename_requires_new_path_allowed`: `R old.py→new.py`, allow `["old.py"]` → error on `new.py`; allow `["old.py","new.py"]` → none.
  - `test_deleted_out_of_scope_file_is_error`: `D legacy.py` not allowed → error pattern 1 mentioning "deleted".
  - `test_is_test_file`: True for `tests/a.py`, `test_x.py`, `x_test.go`, `a.test.ts`, `a.spec.js`, `__tests__/b.js`, `src/FooTest.java`, `spec/foo_spec.rb`; False for `src/contest.py`, `latest.py`.
  - `test_test_file_deleted_is_error`: `D tests/test_auth.py` (even if allowed) without `allow_tests` → error pattern 6; with `allow_tests=True` → none.
  - `test_assertion_removed_is_error`: hunk in `tests/test_auth.py` removing `    assert user.ok` and adding nothing → error pattern 6 with line number.
  - `test_skip_marker_added_is_error`: added lines `@pytest.mark.skip`, `it.skip(`, `describe.only(`, `xit(`, `@Disabled`, `t.Skip(`, `@unittest.skip` each → error pattern 6.
  - `test_assertion_rewritten_not_flagged`: removed `assert x == 1` and added `assert x == 2` → no P6 finding (assertion count unchanged).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3: Implement.** Test-file regex: `(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*$|_test\.[^/.]+$|\.(test|spec)\.[^/.]+$|Tests?\.(java|kt|cs)$|_spec\.rb$`. Assertion regex: `\b(assert\w*|expect\(|should\b|require\.\w+\(|t\.(Error|Fatal)\w*\()`. Skip regex: `(@pytest\.mark\.(skip|xfail)|@unittest\.skip|\b(it|test|describe)\.(skip|only|todo)\(|\bx(it|describe|test)\(|@Disabled|@Ignore|\bt\.Skip\(|\bpending\b|\bskip\()`. P6 assertion rule: per test file, count of removed assertion lines > count of added assertion lines → one error per excess removed line. A deleted file under P1 still also gets P6 if it's a test file.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: out-of-scope, test-weakening and new-file checks`.

### Task 4: Warning-level checks — drift hunks (P2), comments (P4), deletions (P5), net additions (P7), guards (P8)

**Files:**
- Modify: `skills/only-what-i-asked/scripts/owia_core/checks.py`
- Test: `tests/test_checks_warnings.py`

**Interfaces:**
- Consumes: Task 3 `Finding`.
- Produces:
  - `@dataclass Limits(max_hunks: int = 3, max_removed: int = 80, max_added: int = 150)`
  - `comment_prefixes(path: str) -> Tuple[str, ...]` — by extension: `#` (py sh rb yml yaml toml r pl), `//` + `/*` + `*` (js jsx ts tsx java c h cpp cs go rs kt swift php scss), `<!--` (html xml md vue svelte), `--` (sql lua hs); unknown → `#`,`//`
  - `check_warnings(changes: List[FileChange], hunks_by_path: Dict[str,List[Hunk]], limits: Limits) -> List[Finding]` — skips binary files and files that are entirely new or deleted (already covered by Task 3).

- [ ] **Step 1: Write failing tests:**
  - `test_clean_small_edit_is_silent`: one hunk replacing `return a+b` with `return a + b + c` in `calc.py` → `[]`. (Noise guard — must stay green whenever thresholds are tuned.)
  - `test_many_hunks_warns_with_context`: 4 hunks in one file → one warn pattern 2 whose message lists each hunk's `new_start` and `context`.
  - `test_whitespace_only_hunk_warns`: removed `x=1`, added `x = 1` → warn pattern 2 containing "formatting-only".
  - `test_line_ending_only_change`: removed `"a\r"`, added `"a"` for every line of a 30-line file → exactly one warn pattern 2 "formatting-only"; no P4/P5 findings.
  - `test_removed_comment_warns`: `app.ts` hunk removing `// keep: workaround for #123` with nothing re-added → warn pattern 4 at that line; same comment re-added elsewhere in the file → none.
  - `test_removed_definition_warns`: removed `def helper(x):` not re-added → warn pattern 5 naming `helper`.
  - `test_large_deletion_warns`: 81 removed lines in one file → warn pattern 5; 80 → none.
  - `test_large_addition_warns`: 151 net added lines → warn pattern 7.
  - `test_guard_wrapping_warns`: added `if False:` / `if (false) {` / `if 0:` / `if USE_LEGACY_PATH:` → warn pattern 8.
  - `test_commented_out_code_warns`: added `# return compute(a, b)` and `// const x = foo();` → warn pattern 8; added `# explains the retry` → none.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3: Implement.** Normalise lines with `.rstrip("\r")` before comparing; a hunk whose removed and added lines are equal after removing all whitespace is formatting-only; if every hunk in a file is formatting-only, emit one P2 warning for the file and skip other checks for it. Definition regex: `^\s*(async\s+)?(def|class|func|fn|function|sub)\s+(\w+)|^\s*(export\s+)?(default\s+)?(async\s+)?function\s*\*?\s*(\w+)|^\s*(public|private|protected|static|internal)\s[\w<>\[\],\s]*\s(\w+)\s*\(`. Guard regex: `^\s*(if|elif|else if)\s*\(?\s*(False|false|0|None|null|nil|USE_\w+|\w*[Ll]egacy\w*|\w*OLD\w*)\s*\)?\s*(:|\{|then)?\s*$`. Commented-out code = added line starting with a comment prefix whose remainder matches `[;{}]\s*$|\w+\s*\(.*\)|^\s*(return|import|const|let|var|def|if|for)\b|\s=\s`.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: drift, comment, deletion, addition and guard warnings`.

### Task 5: Test regression (P3), the check command, and reporting

**Files:**
- Create: `skills/only-what-i-asked/scripts/owia_core/tests_run.py`, `skills/only-what-i-asked/scripts/owia_core/report.py`
- Modify: `skills/only-what-i-asked/scripts/owia.py` (wire `start --test-cmd` and `check`)
- Test: `tests/test_cli_check.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `run_tests(cmd: str, root: Path, timeout: int = 900) -> bool` (exit code 0 → True; timeout → False)
  - `check_regression(passed_before: Optional[bool], passed_after: Optional[bool]) -> List[Finding]` — True→False = error P3; False→False = warn P3 "tests were already failing at start"; None → nothing
  - `render_text(findings: List[Finding], scope: Scope, changes: List[FileChange], stats: Dict[str, Tuple[int,int]]) -> str`
  - `render_json(...) -> str` same args; keys `task, files, findings, widened, notes, exit_code`
  - `exit_code(findings: List[Finding]) -> int`

- [ ] **Step 1: Write failing end-to-end tests** (real temp repos via `run_cli`):
  - `test_clean_run_exits_0`: start allow `calc.py`, edit it minimally, `check` → exit 0, stdout contains `0 errors, 0 warnings`.
  - `test_out_of_scope_exits_2_and_names_file`: edit `utils.py` too → exit 2, stdout line `ERROR  P1  utils.py  changed but not in scope`.
  - `test_warn_only_exits_1`: remove a comment in an allowed file → exit 1.
  - `test_json_output`: `check --json` parses; `findings[0]["pattern"] == 1`; `exit_code == 2`.
  - `test_preexisting_dirty_file_not_blamed`: `utils.py` modified before `start`, not touched after → exit 0.
  - `test_test_regression_is_error`: `--test-cmd "python -c \"import sys; sys.exit(0 if open('flag').read()=='ok' else 1)\""` with `flag` = `ok` at start, `bad` at check (flag allowed) → exit 2, P3 error.
  - `test_check_without_start`: exit 3, stderr `no scope declared — run: owia.py start --task ... --allow ...`.
  - `test_not_a_git_repo`: temp dir without git → exit 3, stderr contains `not a git repository`, no `Traceback`.
  - `test_report_lists_widened_and_notes`: after `allow`/`note`, text report has sections `Scope widened:` and `Suggested follow-ups (not done):`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3: Implement.** Text report format, in order: header `only-what-i-asked — <task>`; `Changed: N files (+A −R)`; one line per finding `LEVEL  P<n>  path[:line]  message` (errors first, then by path); `Scope widened:` list; `Suggested follow-ups (not done):` list; final `N errors, M warnings`. Stats from `git diff --numstat`. Catch `GitError`/`FileNotFoundError` in `main()` → stderr + exit 3.
- [ ] **Step 4:** Run the full suite `python -m unittest discover -s tests -v` → all PASS.
- [ ] **Step 5:** Commit `feat: check command, test regression and reports`.

### Task 6: SKILL.md and the patterns reference

**Files:**
- Create: `skills/only-what-i-asked/SKILL.md`, `skills/only-what-i-asked/references/patterns.md`
- Test: `tests/test_skill_md.py`

**Interfaces:**
- Consumes: CLI surface from Tasks 2 and 5 (exact command spellings).

- [ ] **Step 1: Write failing test** `test_frontmatter_and_commands`: SKILL.md starts with `---`, frontmatter has `name: only-what-i-asked` and a `description` ≤ 1024 chars containing "every" and "edit"; body ≤ 150 lines; every `owia.py <sub>` invocation in the body uses a subcommand that `owia.py --help` lists; `references/patterns.md` exists and contains `P1` … `P8`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3: Write SKILL.md.** Description: triggers automatically before modifying existing files in a git repository on any agent; says it keeps changes to what the user asked. Body sections, short and imperative:
  1. When to skip (the user dictated an exact one-line edit; not a git repo → do a manual self-review against references/patterns.md).
  2. Before the first edit: restate the task in one line, run `python <skill dir>/scripts/owia.py start --task ... --allow ...` (use `python3` if `python` is missing), tell the user the allowed files.
  3. While editing: needed file outside scope → `owia.py allow <path> --why ...`; something you merely want to improve → `owia.py note ...` and do not change it.
  4. After editing: `owia.py check`; for each ERROR revert or ask the user; for each WARN revert or justify in one line.
  5. Final message: paste the summary lines, widened scope with reasons, and the follow-ups list.
  `references/patterns.md`: the 8 patterns, what each looks like, how to fix, and the public source links from the design research.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: SKILL.md and patterns reference`.

### Task 7: Installers and Claude Code plugin manifest

**Files:**
- Create: `install.sh`, `install.ps1`, `.claude-plugin/marketplace.json`, `.claude-plugin/plugin.json` (or the layout the current Claude Code plugin docs require), `skills/only-what-i-asked/agents/openai.yaml` (Codex display metadata, same shape as unslop's)
- Test: `tests/test_install.py`

**Interfaces:**
- Produces: `install.sh [--dry-run] [--target DIR...]`, `install.ps1 [-DryRun] [-Target DIR...]` — default targets: `~/.claude/skills`, `~/.agents/skills`, OpenClaw's user skills dir (verify path from OpenClaw docs first; record the source URL in a comment), and only those whose parent agent dir exists; copy `skills/only-what-i-asked` to `<target>/only-what-i-asked`, replacing an older copy; print one line per target.

- [ ] **Step 1:** Look up current Claude Code plugin marketplace layout and OpenClaw skills path (docs); note both URLs in the commit message.
- [ ] **Step 2: Write failing test** `test_install_sh_dry_run` (skipped on Windows if `bash` missing): `HOME=<tmp>` with `<tmp>/.claude` present → `install.sh --dry-run` prints `<tmp>/.claude/skills/only-what-i-asked` and creates nothing; `test_install_copies` without `--dry-run` → `SKILL.md` exists at the target. Mirror for `install.ps1` when `powershell`/`pwsh` is available.
- [ ] **Step 3:** Implement installers and manifests.
- [ ] **Step 4:** Run → PASS. Also validate `marketplace.json` with `claude plugin validate .` if that command exists in the installed version.
- [ ] **Step 5:** Commit `feat: installers and plugin manifest`.

### Task 8: README, LICENSE, CI, and a recorded demo

**Files:**
- Create: `README.md`, `LICENSE` (MIT, author: repo owner's GitHub name), `.github/workflows/ci.yml`, `examples/demo.md` (captured `owia.py check` output on a fixture drive-by diff)
- Test: CI itself

- [ ] **Step 1: CI workflow:** matrix `ubuntu-latest, macos-latest, windows-latest` × Python `3.8, 3.12`; steps checkout, setup-python, `git config --global user.email/name`, `python -m unittest discover -s tests -v`.
- [ ] **Step 2: Demo capture:** script a fixture repo where an "agent" fixes one bug but also edits another file, strips a comment and adds `it.skip` — run `check`, paste the real output into `examples/demo.md` and the README.
- [ ] **Step 3: README** in this order: title + one-line pitch ("Stop Claude Code, Codex, Cursor and OpenClaw from changing what you didn't ask for."); badges; the demo output block; "What it catches" table P1–P8 with source links; install (one-liners for Claude Code plugin, Codex, OpenClaw, manual copy, installers); how it works (start → edit → check, 5 lines); FAQ with headings phrased as searches: "Claude Code keeps changing files I didn't ask for", "Cursor deleted my comments", "AI agent deleted my tests to make them pass", "How is this different from prompt rules / stop-that-shit?", "Does it block edits?", "Not a git repo?"; contributing; license.
- [ ] **Step 4:** Run full test suite locally → PASS; render README locally (or `gh markdown-preview` if available) and check links.
- [ ] **Step 5:** Commit `docs: README, license, CI and demo`. Do **not** push or create the GitHub repo — ask the user first, and propose the description and topics from the spec's discoverability plan.

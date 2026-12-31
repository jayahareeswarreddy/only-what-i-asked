# The 8 drive-by patterns

These are the ways coding agents most often go beyond the task, collected from public bug reports, forum threads and research (sources at the bottom). `owia.py check` detects each one from the diff.

## P1 - Files nobody mentioned (error)

**Looks like:** asked to add a copy button, the agent touches 18 files. A file is edited, deleted or renamed although the task never needed it.
**Fix:** revert the file. If the task truly needs it (a caller of a function whose signature you had to change), ask or widen the scope with `owia.py allow <path> --why "..."`.

## P2 - Drive-by "improvements" inside an allowed file (warn)

**Looks like:** a one-line bug fix that also renames variables, refactors two neighbouring functions, or reformats the whole file. Shows up as many separate edits, or as edits that only change whitespace or line endings.
**Fix:** keep the hunk that does the task; revert the rest. Put the idea in `owia.py note` instead.

## P3 - Breaking working code (error)

**Looks like:** tests passed before the agent started and fail afterwards. Only checked when `start` was given `--test-cmd`.
**Fix:** find what your change broke and fix it, or revert. Do not edit the tests to make them pass (that is P6).

## P4 - Deleted comments (warn)

**Looks like:** a "clean up" strips comments that explained a workaround, a ticket number or a non-obvious decision.
**Fix:** restore the comment. Remove a comment only when the code it describes is gone or the user asked.

## P5 - Deleting unrelated code (warn)

**Looks like:** a small edit that also removes a function, a class, or a large block. Agents sometimes rewrite a file and silently drop parts they did not need to touch.
**Fix:** restore the code unless removing it was the task. Large deletions need a reason in your final message.

## P6 - Weakening tests to get green (error / warn)

**Looks like:** a failing test is deleted, its assertions are removed, or it is marked `skip`, `xfail`, `.only`, `xit`, `@Disabled`, `t.Skip`.
**Warning:** an assertion line was changed, or removed while another was added elsewhere in the file (`== 42` to `is not None`). Keep it only if the new check is at least as strict, or the request changed the expected behavior. Only lines that contain the assertion call are inspected, so check edits to multi-line assertions yourself.
**Fix:** restore the test and fix the code instead. If the task is about the tests themselves, run `start` with `--allow-tests`.

## P7 - Over-engineering (error for new files, warn for size)

**Looks like:** new helper modules, abstraction layers, config options, fallbacks and retry wrappers nobody asked for; hundreds of new lines for a small request.
**Fix:** delete what the task does not need. Allow new files up front with `--allow-new` only when the task requires them.

## P8 - Keeping old code instead of removing it (warn)

**Looks like:** the old implementation stays behind `if False:`, `if (false)`, `if USE_LEGACY_PATH:`, or is commented out "just in case". A study of agent patches found that 29% of patches that passed the tests kept code the human fix deleted.
**Fix:** delete the old code. Git keeps the history.

## P9 - Condition or return flip (warn)

Review isolated comparison changes and opposite Boolean returns in Python and JS/TS. For example, changing an inclusive limit to an exclusive one silently drops the boundary case. Confirm intent and exercise the boundary.

## Sources

- Cursor forum: agent touches ~18 files when 1-2 expected - https://forum.cursor.com/t/linear-cursor-cloud-agent-sonnet-4-5-makes-overly-broad-edits-touches-18-files-when-only-1-2-expected/165633
- Claude Code issue: unrequested modifications outside task scope - https://claudeissues.com/issue/18695-bug-claude-code-makes-unrequested-modifications-outside-task-scope
- Claude Code issue: out-of-scope change took a working page down - https://claudeissues.com/issue/83531-agent-makes-unrequested-out-of-scope-changes-one-took-a-working-page-down-and-cl
- Claude Code feature request: strict scope / guardrails mode - https://claudeissues.com/issue/61888-feature-add-a-strict-scope-guardrails-mode-to-prevent-unrelated-changes
- Claude Code issue: restrictive CLAUDE.md rules ignored - https://claudeissues.com/issue/6059-bug-fixing-frenzies-totally-not-follow-super-clear-and-restrictive-claude-md-and
- Cursor deleted all the comments in a file - https://dev.to/nedcodes/cursor-deleted-all-the-comments-in-my-file-30ad
- Agent deletes existing code while making small edits (Google AI forum) - https://discuss.ai.google.dev/t/agent-deletes-existing-code-while-making-small-edits/128804
- Assistant repeatedly deleted tests - https://engineered.at/articles/that-time-it-tried-to-delete-all-my-tests
- How AI coding agents modify code: a large-scale study of GitHub pull requests (arXiv 2601.17581) - https://arxiv.org/abs/2601.17581
- Over-engineering in Claude Code - https://codersera.com/blog/how-to-stop-claude-code-over-engineering-2026/

---
name: only-what-i-asked
description: You MUST use this before editing, creating or deleting any file in a git repository - bug fixes, features, refactors, config changes, test fixes - even when the change looks small or obvious. Skip it only when the user dictated one exact tiny edit. It keeps your changes to exactly what the user asked for - declare the scope first, then a script checks the real diff for drive-by changes (files nobody mentioned, unrequested refactors, deleted comments, weakened or skipped tests, unrequested new files, old code left behind guards) and you revert or justify each one.
license: MIT
---

# Only what I asked

Users' most common complaint about coding agents is that they change things nobody asked for: they refactor other files, "improve" nearby code, delete comments, weaken tests. Rules in a prompt are not enough, because you grade your own work. This skill makes a script grade it instead.

`<skill dir>` below is the folder this SKILL.md is in. Use `python3` if `python` is not found.

## When to skip

- The user dictated one exact, tiny edit ("change line 3 to X", "fix the typo in the title"). Just do it.
- Not a git repository: do the same workflow by hand, reviewing your diff against [references/patterns.md](references/patterns.md).
- Read-only work (questions, reviews, explanations): nothing to check. If the user asked for a review, do not edit files at all.

## 1. Before the first edit: declare the scope

Restate the request in one line. Decide the smallest set of files that must change to do it, then run:

```
python <skill dir>/scripts/owia.py start --task "<request in one line>" --allow <file> [<file or dir/ or glob> ...]
```

Optional flags:

- `--allow-new <path or dir/>` - where new files may be created. Only when the task needs a new file.
- `--allow-tests` - only when the task is about tests (rewriting, deleting or skipping them on purpose).
- `--test-cmd "<command>"` - the project's test command, if it is fast. It runs now and again at check time; tests that pass now and fail later are an error.

Tell the user in one line what you are allowed to change.

## 2. While editing: stay inside it

- A file outside the scope truly has to change to finish the task (a caller of the function you changed, a migration)? Widen the scope with a reason:
  `python <skill dir>/scripts/owia.py allow <path> --why "<why the task needs it>"`
- Something you merely *want* to improve (naming, structure, style, types, an unrelated bug)? Do not change it. Record it:
  `python <skill dir>/scripts/owia.py note "<suggestion>"`
- Never reformat code you are not otherwise changing. Never delete comments you did not write. Never weaken, skip or delete a test to make it pass. When you replace code, delete the old code instead of guarding it with `if False` or commenting it out.

## 3. After editing: check

```
python <skill dir>/scripts/owia.py check
```

Exit code 0 is clean, 1 means warnings, 2 means errors, 3 means setup problem (read the message).

For every line:

- **ERROR** - revert it. If the user's request genuinely requires it, ask the user before keeping it, then widen the scope with `owia.py allow` and check again.
- **WARN** - revert it, or keep it and give a one-line reason in your final message. "Cleaner" or "more consistent" is not a reason; it belongs in a `note`.

To undo all your changes to a file, run `python <skill dir>/scripts/owia.py revert <path>`. It restores the file as it was at `start`, keeps any work the user had there, and removes files you created. Never use `git checkout`, `git restore` or `git stash` for this; they can destroy the user's uncommitted work. To undo one hunk, edit it back. Re-run `check` until it has no errors and every warning is either gone or justified.

## 4. Final message

End your reply to the user with:

1. The summary lines from `check` (files changed, `N errors, M warnings`).
2. Any widened scope, with its reason.
3. Each warning you kept, with its one-line reason.
4. "Suggested follow-ups (not done)": the notes, so the user can decide.

Run `python <skill dir>/scripts/owia.py status` at any time to see the current scope.

## The 9 patterns it checks

| | Pattern | Level |
|---|---|---|
| P1 | File changed, deleted or renamed outside the scope | error |
| P2 | Scattered edits, or formatting-only changes, in an allowed file | warn |
| P3 | Tests passed before your edits and fail after | error |
| P4 | Comment removed | warn |
| P5 | Function/class removed, or a large deletion | warn |
| P6 | Test deleted, assertion removed, skip/only marker added (error); assertion swapped (warn) | error / warn |
| P7 | New file outside `--allow-new` (error); large net addition (warn) | error / warn |
| P8 | Old code kept behind `if False`/legacy flag, or commented out | warn |
| P9 | Single-line comparison or Boolean return flip | warn |

Details and how to fix each: [references/patterns.md](references/patterns.md).

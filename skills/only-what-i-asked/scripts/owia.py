#!/usr/bin/env python3
"""only-what-i-asked: keep a coding agent's changes to what the user asked for.

  owia.py start --task "fix login redirect" --allow src/auth.py [--allow-new ...] [--allow-tests] [--test-cmd "..."]
  owia.py allow <path> --why "<reason this file must change>"
  owia.py note "<improvement you noticed but did not make>"
  owia.py revert <path> [<path> ...]   # undo your changes to these files only
  owia.py status
  owia.py check [--json]

Exit codes for check: 0 clean, 1 warnings, 2 errors, 3 setup problem.
"""
import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # works under python -I

from owia_core import checks, gitio, report, scope as scope_mod, tests_run  # noqa: E402

SETUP_ERROR = 3


def _root():
    return gitio.find_root(Path.cwd())


def _to_root_rel(raw, root):
    """Accept absolute, cwd-relative or root-relative paths; store root-relative."""
    p = raw.replace("\\", "/")
    trailing = "/" if p.endswith("/") else ""
    cwd = Path.cwd().resolve()
    root = Path(root).resolve()
    cand = None
    if os.path.isabs(p):
        cand = Path(p)
    elif cwd != root and (cwd / p).exists() and not (root / p).exists():
        cand = cwd / p
    if cand is not None:
        try:
            rel = os.path.relpath(str(cand.resolve()), str(root)).replace("\\", "/")
            if not rel.startswith(".."):
                return "" if rel == "." else rel.rstrip("/") + trailing
        except ValueError:  # different drive on Windows
            pass
    return scope_mod.normalise(p)


def cmd_start(args):
    root = _root()
    scope_mod.ensure_excluded(root)
    sc = scope_mod.Scope(
        task=args.task,
        allow=[_to_root_rel(p, root) for p in args.allow],
        allow_new=[_to_root_rel(p, root) for p in args.allow_new],
        allow_tests=args.allow_tests,
        test_cmd=args.test_cmd,
        baseline=gitio.snapshot(root),
        tests_passed_at_start=tests_run.run_tests(args.test_cmd, root) if args.test_cmd else None,
        created=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    scope_mod.save(root, sc)
    print("Scope set: %s" % sc.task)
    print("Allowed to change: %s" % ", ".join(sc.allow))
    if sc.allow_new:
        print("Allowed to create: %s" % ", ".join(sc.allow_new))
    if sc.test_cmd:
        print("Tests at start: %s" % ("passing" if sc.tests_passed_at_start else "FAILING"))
    return 0


def cmd_allow(args):
    root = _root()
    sc = scope_mod.load(root)
    sc.widened.append({"path": _to_root_rel(args.path, root), "why": args.why})
    scope_mod.save(root, sc)
    print("Scope widened: %s (%s)" % (args.path, args.why))
    return 0


def cmd_note(args):
    root = _root()
    sc = scope_mod.load(root)
    sc.notes.append(args.text)
    scope_mod.save(root, sc)
    print("Noted for follow-up (not changed): %s" % args.text)
    return 0


def cmd_revert(args):
    root = _root()
    sc = scope_mod.load(root)
    refused = False
    for raw in args.paths:
        rel = _to_root_rel(raw, root)
        target = Path(root) / rel
        if not _inside(target, root):
            print("refused: %s is outside the repository" % raw, file=sys.stderr)
            refused = True
        elif gitio.exists_in(root, sc.baseline, rel):
            gitio.restore(root, sc.baseline, rel)
            print("reverted to the state at start: %s" % rel)
        elif not target.exists():
            print("nothing to revert: %s" % rel)
        elif gitio.is_ignored(root, rel):
            # ignored files are never in the snapshot, so "not there at start" is unknown
            print("refused: %s is ignored by git, so the check never saw it - leave it" % rel, file=sys.stderr)
            refused = True
        elif target.is_dir():
            print("refused: %s is a folder - revert the files the check lists inside it" % rel, file=sys.stderr)
            refused = True
        else:
            target.unlink()
            print("removed (did not exist at start): %s" % rel)
    return 1 if refused else 0


def _inside(target, root):
    root = Path(root).resolve()
    t = target.resolve()
    return t != root and root in t.parents


def cmd_status(args):
    sc = scope_mod.load(_root())
    print("Task: %s" % sc.task)
    print("Allowed: %s" % ", ".join(sc.allow))
    if sc.allow_new:
        print("Allowed new: %s" % ", ".join(sc.allow_new))
    for w in sc.widened:
        print("Widened: %s (%s)" % (w["path"], w["why"]))
    for n in sc.notes:
        print("Follow-up: %s" % n)
    return 0


def _eol_changed(root, base, head):
    plain = gitio.numstat(root, base, head)
    no_cr = gitio.numstat(root, base, head, ignore_cr=True)
    return {p for p, v in plain.items() if no_cr.get(p) != v}


def _age_hours(created):
    try:
        return int((datetime.now(timezone.utc) - datetime.fromisoformat(created)).total_seconds() // 3600)
    except (TypeError, ValueError):
        return None


def cmd_check(args):
    root = _root()
    sc = scope_mod.load(root)
    head = gitio.snapshot(root)
    all_changes = gitio.changed_files(root, sc.baseline, head)
    # build/cache output the agent did not write on purpose; tracked files there are still checked
    artifacts = {c.path for c in all_changes if c.status == "A" and checks.is_artifact(c.path)}
    changes = [c for c in all_changes if c.path not in artifacts]
    hunks = {c.path: gitio.hunks(root, sc.baseline, head, c.path, c.old_path)
             for c in changes if not c.binary and c.status != "D"}
    limits = checks.Limits(args.max_hunks, args.max_removed, args.max_added)
    findings = (checks.check_scope(changes, sc)
                + checks.check_tests(changes, hunks, sc)
                + checks.check_warnings(changes, hunks, limits, _eol_changed(root, sc.baseline, head)))
    if sc.test_cmd:
        findings += tests_run.check_regression(sc.tests_passed_at_start,
                                               tests_run.run_tests(sc.test_cmd, root))
    stats = {p: v for p, v in gitio.numstat(root, sc.baseline, head, ignore_cr=True).items()
             if p not in artifacts}
    render = report.render_json if args.json else report.render_text
    hours = _age_hours(sc.created)
    if hours is not None and hours > 12 and not args.json:
        print("Note: this scope was declared %d hours ago (%s). If this is a new task, run start again." % (hours, sc.task))
    print(render(findings, sc, changes, stats))
    return report.exit_code(findings)


def build_parser():
    p = argparse.ArgumentParser(prog="owia.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("start", help="declare the scope before the first edit")
    s.add_argument("--task", required=True, help="the user's request in one line")
    s.add_argument("--allow", nargs="+", required=True, help="files, dirs (end with /) or globs that may change")
    s.add_argument("--allow-new", nargs="*", default=[], help="paths/globs where new files may be created")
    s.add_argument("--allow-tests", action="store_true", help="the task is about tests: allow deleting/skipping them")
    s.add_argument("--test-cmd", help="test command to run at start and at check")
    s.set_defaults(func=cmd_start)

    a = sub.add_parser("allow", help="widen the scope with a reason")
    a.add_argument("path")
    a.add_argument("--why", required=True)
    a.set_defaults(func=cmd_allow)

    n = sub.add_parser("note", help="record an improvement you will NOT make")
    n.add_argument("text")
    n.set_defaults(func=cmd_note)

    rv = sub.add_parser("revert", help="undo your changes to files (keeps the user's earlier work)")
    rv.add_argument("paths", nargs="+")
    rv.set_defaults(func=cmd_revert)

    st = sub.add_parser("status", help="show the current scope")
    st.set_defaults(func=cmd_status)

    c = sub.add_parser("check", help="compare the diff with the scope")
    c.add_argument("--json", action="store_true")
    c.add_argument("--max-hunks", type=int, default=3)
    c.add_argument("--max-removed", type=int, default=80)
    c.add_argument("--max-added", type=int, default=150)
    c.set_defaults(func=cmd_check)
    return p


def _fix_stdio():
    # Agents read our output through a pipe and expect UTF-8; on Windows Python
    # would write cp1252 there. On a real terminal keep its encoding, but never
    # crash on characters it cannot show.
    for stream in (sys.stdout, sys.stderr):
        if not hasattr(stream, "reconfigure"):
            continue
        if stream.isatty():
            stream.reconfigure(errors="replace")
        else:
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv=None):
    _fix_stdio()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (gitio.GitError, scope_mod.ScopeError) as e:
        print("only-what-i-asked: %s" % e, file=sys.stderr)
        return SETUP_ERROR
    except FileNotFoundError:
        print("only-what-i-asked: no scope declared — run: owia.py start --task ... --allow ...",
              file=sys.stderr)
        return SETUP_ERROR


if __name__ == "__main__":
    sys.exit(main())

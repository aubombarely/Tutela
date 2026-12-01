#!/usr/bin/env python3
"""Tutela checker: read-only audit of Claude Code use against the CSIC AI
decalogue, the EU Living Guidelines on generative AI in research,
Anthropic's documentation and the lab's confidentiality rules.

It never writes Claude Code settings and makes no network calls. Its only
write is its own state file (~/.tutela/state.json, mode 0600).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tutela import VERSION  # noqa: E402
from tutela.catalogue import CatalogueError, load_catalogue, load_sources  # noqa: E402
from tutela.checks import Ctx  # noqa: E402
from tutela.report import (evaluate, format_markdown, format_table, hook_summary,  # noqa: E402
                           nag_text)
from tutela.settings import (find_project_root, load_effective_settings,  # noqa: E402
                             load_managed_settings)
from tutela.state import (DEFAULT_PROFILE, forget, load_state, prune,  # noqa: E402
                          answer_key, record_answer, save_report, save_state,
                          set_profile, state_path)

DEFAULT_CATALOGUE = Path(__file__).resolve().parent.parent / "catalogue" / "requirements.json"
LIST_KEYS = ("account_types", "work_dirs")
INT_KEYS = ("interval_days", "cleanup_days")


# ------------------------------------------------------------ blueprint helpers

def _log(msg: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", file=sys.stderr)


_QUOTE_LINES = [
    "\"Quis custodiet ipsos custodes?\"",
    " (Who will guard the guards themselves?)",
    "          — Juvenal, Satires VI",
]


def _print_quote() -> None:
    width = max(len(l) for l in _QUOTE_LINES) + 4
    border = "─" * width
    print(f"┌{border}┐", file=sys.stderr)
    for line in _QUOTE_LINES:
        padding = width - len(line) - 1
        print(f"│ {line}{' ' * padding}│", file=sys.stderr)
    print(f"└{border}┘", file=sys.stderr)


def _default_managed_dir() -> Path:
    if sys.platform == "darwin":
        return Path("/Library/Application Support/ClaudeCode")
    return Path("/etc/claude-code")


# ------------------------------------------------------------ argument parsing

def _parse_args(argv: "list | None" = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="tutela_check",
        description="Audit Claude Code use against CSIC/EU AI guidelines and lab rules "
                    "(read-only; never edits Claude settings).")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--report", action="store_true", help="Full report (default)")
    mode.add_argument("--hook", action="store_true",
                      help="SessionStart mode: quiet unless a required item needs attention")
    mode.add_argument("--save-report", action="store_true",
                      help="Write the report as Markdown to ~/.tutela/reports/ (owner-only, "
                           "local; never upload it) and print its path")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--record", action="append", default=[], metavar="ID=yes|no|na",
                    help="Record a manual answer (repeatable)")
    ap.add_argument("--configure", action="append", default=[], metavar="KEY=VALUE",
                    help="Set a profile field (repeatable; lists comma-separated)")
    ap.add_argument("--show-state", action="store_true", help="Print everything stored")
    ap.add_argument("--forget", action="store_true", help="Delete the state file")
    ap.add_argument("--dry_run", action="store_true",
                    help="Validate inputs and print the paths that would be used, then exit")
    ap.add_argument("--catalogue", type=Path, default=DEFAULT_CATALOGUE)
    ap.add_argument("--home", type=Path, default=Path.home())
    ap.add_argument("--cwd", type=Path, default=Path.cwd())
    ap.add_argument("--managed-dir", type=Path, default=_default_managed_dir())
    ap.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    return ap.parse_args(argv)


def _parse_configure(pairs: list, home: Path) -> dict:
    updates = {}
    for pair in pairs:
        key, sep, raw = pair.partition("=")
        if not sep:
            raise ValueError(f"--configure needs KEY=VALUE, got {pair!r}")
        if key in LIST_KEYS:
            val = [v.strip() for v in raw.split(",") if v.strip()]
            if key == "work_dirs":
                val = [str(Path(v.replace("~", str(home), 1) if v.startswith("~") else v)
                           .resolve()) for v in val]
        elif key in INT_KEYS:
            try:
                val = int(raw)
            except ValueError:
                raise ValueError(f"{key} must be an integer") from None
        else:
            val = raw
        updates[key] = val
    return updates


# ------------------------------------------------------------ modes

def _config_dir(home: Path) -> Path:
    """Claude Code's user config folder: $CLAUDE_CONFIG_DIR, else ~/.claude."""
    raw = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(raw).expanduser().resolve() if raw else home / ".claude"


def _context(args: argparse.Namespace, profile: dict) -> tuple:
    project = find_project_root(args.cwd)
    config_dir = _config_dir(args.home)
    settings, problems = load_effective_settings(config_dir, args.cwd, project, args.home,
                                                 args.managed_dir)
    managed, _ = load_managed_settings(args.managed_dir)
    custom = config_dir if os.environ.get("CLAUDE_CONFIG_DIR") else None
    ctx = Ctx(home=args.home, project=project, platform=sys.platform, env=dict(os.environ),
              settings=settings, profile=profile, today=date.today(), cwd=args.cwd,
              managed_settings=managed, config_dir=custom)
    return ctx, problems


def _run_hook(args: argparse.Namespace, spath: Path) -> int:
    state = load_state(spath)
    today = date.today()
    profile = state.get("profile")
    if not profile:
        if state.get("last_nag") != today.isoformat():
            state["last_nag"] = today.isoformat()
            save_state(spath, state)
            print(json.dumps({"systemMessage": nag_text(DEFAULT_PROFILE["language"])}))
        return 0
    last = state.get("last_run")
    if last:
        try:
            elapsed = datetime.now() - datetime.fromisoformat(last)
            if elapsed.days < profile.get("interval_days", 7):
                return 0
        except ValueError:
            pass
    catalogue = load_catalogue(args.catalogue)
    ctx, problems = _context(args, profile)
    rows = evaluate(catalogue, ctx, state, problems)
    prune(state, catalogue, today)
    state["last_run"] = datetime.now().isoformat(timespec="seconds")
    save_state(spath, state)
    msg = hook_summary(rows, profile.get("language", "en"))
    if msg:
        print(json.dumps({"systemMessage": msg}))
    return 0


def _run_report(args: argparse.Namespace, spath: Path) -> int:
    if args.format == "text" and not args.save_report:
        _print_quote()
    try:
        catalogue = load_catalogue(args.catalogue)
    except CatalogueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    state = load_state(spath)
    profile = state.get("profile") or dict(DEFAULT_PROFILE)
    ctx, problems = _context(args, profile)
    rows = evaluate(catalogue, ctx, state, problems)
    if args.save_report:
        entries = {e["id"]: e for e in catalogue["entries"]}
        sources = load_sources(args.catalogue.parent / "sources.md")
        text = format_markdown(rows, entries, sources, profile, date.today(), VERSION)
        out = save_report(spath, f"tutela_report_{date.today().isoformat()}.md", text)
        _log(f"Report saved (local only, mode 0600): {out}")
        print(out)
    elif args.format == "json":
        print(json.dumps({"version": VERSION,
                          "catalogue_version": catalogue["catalogue_version"],
                          "profile_exists": bool(state.get("profile")),
                          "profile": profile, "project": str(ctx.project),
                          "state_path": str(spath), "rows": rows}, indent=2,
                         ensure_ascii=False))
    else:
        print(format_table(rows, profile.get("language", "en")))
    return 0


def _run_state_ops(args: argparse.Namespace, spath: Path) -> int:
    if args.forget:
        removed = forget(spath)
        _log(f"State {'deleted' if removed else 'not found'}: {spath}")
        return 0
    state = load_state(spath)
    if args.configure:
        try:
            set_profile(state, _parse_configure(args.configure, args.home))
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
    if args.record:
        try:
            catalogue = load_catalogue(args.catalogue)
        except CatalogueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        by_id = {e["id"]: e for e in catalogue["entries"]}
        project = str(find_project_root(args.cwd))
        for pair in args.record:
            eid, _, value = pair.partition("=")
            entry = by_id.get(eid)
            if entry is None or entry["kind"] != "manual":
                print(f"ERROR: {eid!r} is not a manual requirement", file=sys.stderr)
                return 2
            try:
                record_answer(state, answer_key(entry, project), value, entry["version"],
                              date.today())
            except ValueError as exc:
                print(f"ERROR: {exc}", file=sys.stderr)
                return 2
    if args.configure or args.record:
        save_state(spath, state)
    if args.show_state:
        print(json.dumps(state, indent=2, ensure_ascii=False))
    return 0


def main(argv: "list | None" = None) -> int:
    """Entry point; returns the process exit code."""
    args = _parse_args(argv)
    args.home = args.home.expanduser().resolve()
    args.cwd = args.cwd.expanduser().resolve()
    args.catalogue = args.catalogue.expanduser().resolve()
    spath = state_path(dict(os.environ), args.home)

    if args.hook:
        try:
            return _run_hook(args, spath)
        except Exception:  # never block or disturb a session
            return 0
    if args.dry_run:
        _log(f"Catalogue : {args.catalogue} ({'ok' if args.catalogue.exists() else 'MISSING'})")
        _log(f"State file: {spath}")
        _log(f"Project   : {find_project_root(args.cwd)}")
        _log(f"Managed   : {args.managed_dir}")
        _log("Exiting (--dry_run).")
        return 0
    if args.forget or args.configure or args.record or args.show_state:
        return _run_state_ops(args, spath)
    return _run_report(args, spath)


if __name__ == "__main__":
    sys.exit(main())

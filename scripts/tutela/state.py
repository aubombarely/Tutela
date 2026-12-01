"""Local profile and manual-answer state, kept to GDPR principles.

Stored: profile fields, manual answers (value, ISO date, entry version),
last_run and last_nag timestamps. Nothing else: no names, emails, account
IDs, prompts or file contents. The file is owner-only (0600).
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path

DEFAULT_PROFILE = {
    "language": "en",
    "account_types": ["team"],
    "role": "member",
    "machine": "laptop",
    "work_dirs": [],
    "interval_days": 7,
    "cleanup_days": 7,
}
PROFILE_KEYS = frozenset(DEFAULT_PROFILE)
ANSWER_VALUES = ("yes", "no", "na")
_CHOICES = {
    "language": ("en", "es"),
    "role": ("member", "student", "org_admin"),
    "machine": ("laptop", "shared_server"),
}
_ACCOUNT_TYPES = ("team", "personal", "api")


def _empty() -> dict:
    return {"profile": None, "answers": {}, "last_run": None, "last_nag": None}


def state_path(env: dict, home: Path) -> Path:
    """Always ~/.tutela/state.json.

    CLAUDE_PLUGIN_DATA is exported to hooks but not to Bash-tool commands, so
    using it would split state between the SessionStart hook and the skill.
    `env` is kept in the signature for callers; it is deliberately unused.
    """
    return Path(home) / ".tutela" / "state.json"


def _valid_answer(ans: object) -> bool:
    if not isinstance(ans, dict) or ans.get("value") not in ANSWER_VALUES \
            or not isinstance(ans.get("version"), int):
        return False
    try:
        date.fromisoformat(ans.get("date"))
    except (TypeError, ValueError):
        return False
    return True


def _check_shape(data: object) -> None:
    """Raise ValueError unless data has the exact shape Tutela writes."""
    if not isinstance(data, dict):
        raise ValueError("not an object")
    profile = data.get("profile")
    if profile is not None:
        if not isinstance(profile, dict):
            raise ValueError("profile is not an object")
        set_profile({"profile": None}, profile)  # validates keys and value types
    answers = data.get("answers", {})
    if not isinstance(answers, dict) or not all(_valid_answer(a) for a in answers.values()):
        raise ValueError("bad answers")
    for key in ("last_run", "last_nag"):
        val = data.get(key)
        if val is not None:
            if not isinstance(val, str):
                raise ValueError(f"bad {key}")
            datetime.fromisoformat(val)


def load_state(path: Path) -> dict:
    """Load state; a corrupt or mis-shaped file is moved to state.json.bak and replaced."""
    path = Path(path)
    if not path.exists():
        return _empty()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        _check_shape(data)
    except (OSError, ValueError, TypeError):
        os.replace(path, path.with_name(path.name + ".bak"))
        return _empty()
    state = _empty()
    state.update({k: data[k] for k in state if k in data})
    return state


def save_state(path: Path, state: dict) -> None:
    """Atomic write, directory 0700, file 0600; only the known keys."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    clean = {k: state.get(k) for k in _empty()}
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".state.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(clean, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def reports_dir(path: Path) -> Path:
    """Folder for saved Markdown reports, next to the state file."""
    return Path(path).parent / "reports"


def save_report(path: Path, name: str, text: str) -> Path:
    """Write a report into reports_dir(path): directory 0700, file 0600. Returns its path."""
    folder = reports_dir(path)
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder.parent, 0o700)
    os.chmod(folder, 0o700)
    out = folder / name
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(out, 0o600)
    return out


def forget(path: Path) -> bool:
    """Delete the state file, its backup and saved reports. True if something was removed."""
    removed = False
    folder = reports_dir(path)
    if folder.is_dir():
        for p in folder.iterdir():
            p.unlink()
        folder.rmdir()
        removed = True
    for p in (Path(path), Path(path).with_name(Path(path).name + ".bak")):
        if p.exists():
            p.unlink()
            removed = True
    return removed


def answer_key(entry: dict, project: "str | None") -> str:
    """Storage key: project-scoped answers are kept per project path."""
    if entry.get("scope") == "project" and project:
        return f"{entry['id']}@{project}"
    return entry["id"]


def record_answer(state: dict, entry_id: str, value: str, version: int,
                  today: date) -> None:
    """Store a yes/no/na answer with today's date and the entry version."""
    if value not in ANSWER_VALUES:
        raise ValueError(f"answer must be one of {ANSWER_VALUES}, got {value!r}")
    state.setdefault("answers", {})[entry_id] = {
        "value": value, "date": today.isoformat(), "version": version}


def manual_status(entry: dict, state: dict, today: date,
                  project: "str | None" = None) -> str:
    """pass / fail / na from a valid answer; due when missing, expired or outdated."""
    ans = (state.get("answers") or {}).get(answer_key(entry, project))
    if not ans or ans.get("version") != entry["version"]:
        return "due"
    rd = entry.get("recheck_days")
    try:
        answered = date.fromisoformat(ans["date"])
    except (KeyError, TypeError, ValueError):
        return "due"
    if rd is not None and (today - answered).days > rd:
        return "due"
    return {"yes": "pass", "no": "fail", "na": "na"}.get(ans.get("value"), "due")


def prune(state: dict, catalogue: dict, today: date) -> None:
    """Drop answers for unknown ids and answers older than 2 x recheck_days."""
    by_id = {e["id"]: e for e in catalogue["entries"]}
    keep = {}
    for key, ans in (state.get("answers") or {}).items():
        entry = by_id.get(key.split("@", 1)[0])
        if entry is None:
            continue
        rd = entry.get("recheck_days")
        try:
            age = (today - date.fromisoformat(ans["date"])).days
        except (KeyError, TypeError, ValueError):
            continue
        if rd is not None and age > 2 * rd:
            continue
        keep[key] = ans
    state["answers"] = keep


def set_profile(state: dict, updates: dict) -> None:
    """Validate and apply profile updates (starting from defaults)."""
    profile = dict(DEFAULT_PROFILE)
    profile.update(state.get("profile") or {})
    for key, val in updates.items():
        if key not in PROFILE_KEYS:
            raise ValueError(f"unknown profile key {key!r}")
        if key in _CHOICES and val not in _CHOICES[key]:
            raise ValueError(f"{key} must be one of {_CHOICES[key]}")
        if key == "account_types":
            if not isinstance(val, list) or not val \
                    or any(v not in _ACCOUNT_TYPES for v in val):
                raise ValueError(f"account_types must be a list from {_ACCOUNT_TYPES}")
        if key == "work_dirs":
            if not isinstance(val, list) or any(not isinstance(v, str) for v in val):
                raise ValueError("work_dirs must be a list of paths")
        if key in ("interval_days", "cleanup_days"):
            if not isinstance(val, int) or isinstance(val, bool) or val < 1:
                raise ValueError(f"{key} must be an integer >= 1")
        profile[key] = val
    state["profile"] = profile

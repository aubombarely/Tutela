"""Read-only check types evaluated against effective settings and files."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from .settings import get_path

DATA_CLASS_HEADING = "## AI use and confidentiality"
DATA_CLASSES = ("Open", "RESTRICTED", "Deployed service")
RC_FILES = (".zshrc", ".bashrc", ".bash_profile")


@dataclass
class Ctx:
    home: Path
    project: Path
    platform: str
    env: dict
    settings: dict
    profile: dict
    today: date = field(default_factory=date.today)


# ---------------------------------------------------------------- helpers

def _expand(raw: str, ctx: Ctx) -> Path:
    """Expand {home}, {project} and a leading ~ against ctx, then resolve."""
    s = str(raw).replace("{home}", str(ctx.home)).replace("{project}", str(ctx.project))
    if s == "~" or s.startswith("~/"):
        s = str(ctx.home) + s[1:]
    return Path(s).resolve()


def _covers(listed: Path, wanted: Path) -> bool:
    return listed == wanted or listed in wanted.parents


def _number(check: dict, ctx: Ctx, key: str) -> "int | float | None":
    if key in check:
        return check[key]
    pkey = check.get(f"{key}_from_profile")
    return ctx.profile.get(pkey) if pkey else None


def read_data_class(project: Path) -> "str | None":
    """Data class declared under the marker heading of CLAUDE.md, else None."""
    md = Path(project) / "CLAUDE.md"
    try:
        lines = md.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    in_section = False
    for line in lines:
        if line.strip() == DATA_CLASS_HEADING:
            in_section = True
            continue
        if in_section and line.startswith("## "):
            break
        if in_section:
            m = re.match(r"\s*Data class:\s*([^<]+?)\s*(<!--.*)?$", line)
            if m:
                value = m.group(1).strip()
                return value if value in DATA_CLASSES else None
    return None


# ---------------------------------------------------------------- checks

def _env_set(c: dict, ctx: Ctx) -> tuple:
    var = c["var"]
    val = (ctx.settings.get("env") or {}).get(var) or ctx.env.get(var)
    return bool(val), f"{var}={'set' if val else 'unset'}"


def _setting_equals(c: dict, ctx: Ctx) -> tuple:
    val = get_path(ctx.settings, c["path"])
    return val == c["value"], f"{c['path']}={val!r}"


def _not_setting(c: dict, ctx: Ctx) -> tuple:
    val = get_path(ctx.settings, c["path"])
    return val != c["value"], f"{c['path']}={val!r}"


def _setting_max(c: dict, ctx: Ctx) -> tuple:
    limit = _number(c, ctx, "max")
    val = get_path(ctx.settings, c["path"])
    shown = repr(val)
    if val is None and "default" in c:
        val, shown = c["default"], f"{c['default']} (default)"
    if not isinstance(val, (int, float)) or isinstance(val, bool) or limit is None:
        return False, f"{c['path']}={shown}, limit {limit}"
    return val <= limit, f"{c['path']}={shown}, limit {limit}"


def _list_contains(c: dict, ctx: Ctx) -> tuple:
    listed = get_path(ctx.settings, c["path"], []) or []
    items = c.get("items")
    if items is None:
        items = ctx.profile.get(c.get("items_from_profile", ""), []) or []
    if not items:
        return True, "nothing required"
    if c.get("paths"):
        have = [_expand(x, ctx) for x in listed]
        hits = [any(_covers(h, _expand(i, ctx)) for h in have) for i in items]
    else:
        hits = [i in listed for i in items]
    ok = all(hits) if c.get("match", "all") == "all" else any(hits)
    missing = [i for i, h in zip(items, hits) if not h]
    return ok, "missing: " + ", ".join(map(str, missing)) if missing else "all present"


def _file_exists(c: dict, ctx: Ctx) -> tuple:
    p = _expand(c["path"], ctx)
    return p.exists(), str(p)


def _file_age_max(c: dict, ctx: Ctx) -> tuple:
    p = _expand(c["path"], ctx)
    days = _number(c, ctx, "days")
    if not p.exists():
        return True, f"{p} absent"
    age = (ctx.today - datetime.fromtimestamp(p.stat().st_mtime).date()).days
    return days is not None and age <= days, f"{p} age {age} d, limit {days}"


def _file_contains(c: dict, ctx: Ctx) -> tuple:
    p = _expand(c["path"], ctx)
    try:
        return c["text"] in p.read_text(encoding="utf-8"), str(p)
    except OSError:
        return False, f"{p} unreadable"


def _claude_md_data_class(c: dict, ctx: Ctx) -> tuple:
    dc = read_data_class(ctx.project)
    return dc is not None, f"data class {dc!r}"


def _rc_sets_var(c: dict, ctx: Ctx) -> tuple:
    pat = re.compile(rf"(^|[\s'\"]){re.escape(c['var'])}=", re.M)
    for name in RC_FILES:
        try:
            if pat.search((Path(ctx.home) / name).read_text(encoding="utf-8")):
                return True, f"found in ~/{name}"
        except OSError:
            continue
    return False, "not found in shell rc files"


DISPATCH = {
    "env_set": _env_set,
    "setting_equals": _setting_equals,
    "not_setting": _not_setting,
    "setting_max": _setting_max,
    "list_contains": _list_contains,
    "file_exists": _file_exists,
    "file_age_max": _file_age_max,
    "file_contains": _file_contains,
    "claude_md_data_class": _claude_md_data_class,
    "rc_sets_var": _rc_sets_var,
}


def run_check(check: dict, ctx: Ctx) -> tuple:
    """Return (passed, detail) for one auto check."""
    return DISPATCH[check["type"]](check, ctx)

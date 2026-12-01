"""Read-only check types evaluated against effective settings and files.

Each check returns (result, detail): result is True (pass), False (fail) or
None (not applicable, e.g. nothing in the profile to check against).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from .settings import get_path

DATA_CLASS_HEADING = "## AI use and confidentiality"
DATA_CLASSES = ("Open", "RESTRICTED", "Deployed service")
RC_FILES = (".zshrc", ".bashrc", ".bash_profile")
FALSY = ("", "0", "false", "no", "off")
DESTRUCTIVE = re.compile(r"\brm\s+-\w*[rf]|\bDROP\b|\bDELETE\b|--force\b|\bgit\s+reset\s+--hard",
                         re.IGNORECASE)


@dataclass
class Ctx:
    home: Path
    project: Path
    platform: str
    env: dict
    settings: dict
    profile: dict
    today: date = field(default_factory=date.today)
    cwd: "Path | None" = None
    managed_settings: dict = field(default_factory=dict)
    config_dir: "Path | None" = None

    def start_dir(self) -> Path:
        """Directory the session started in (defaults to the project root)."""
        return self.cwd or self.project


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


def _source(check: dict, ctx: Ctx) -> dict:
    return ctx.managed_settings if check.get("source") == "managed" else ctx.settings


def _data_class_in(md: Path) -> "str | None":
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


def read_data_class(start: Path, stop: "Path | None" = None) -> "str | None":
    """Data class from the nearest CLAUDE.md marker section, from start up to stop."""
    start = Path(start).resolve()
    stop = Path(stop).resolve() if stop else start
    for d in (start, *start.parents):
        value = _data_class_in(d / "CLAUDE.md")
        if value is not None or d == stop:
            return value
        if stop not in d.parents:
            return None
    return None


# ---------------------------------------------------------------- checks

def _env_value(var: str, ctx: Ctx) -> "str | None":
    val = (ctx.settings.get("env") or {}).get(var)
    return val if val is not None else ctx.env.get(var)


def _env_set(c: dict, ctx: Ctx) -> tuple:
    for var in [c["var"], *c.get("aliases", [])]:
        val = _env_value(var, ctx)
        if val is None:
            continue
        on = str(val).strip().lower() not in FALSY if c.get("truthy") else bool(val)
        if on:
            return True, f"{var}={val}"
    return False, f"{c['var']} not set to an enabling value"


def _setting_equals(c: dict, ctx: Ctx) -> tuple:
    val = get_path(_source(c, ctx), c["path"])
    same = type(val) is type(c["value"]) and val == c["value"]
    where = " (managed)" if c.get("source") == "managed" else ""
    return same, f"{c['path']}{where}={val!r}"


def _not_setting(c: dict, ctx: Ctx) -> tuple:
    val = get_path(_source(c, ctx), c["path"])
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


def _reopened(item: Path, denies: list, allows: list) -> bool:
    """True when an allow entry covering item is at least as narrow as the closest deny."""
    covering = [d for d in denies if _covers(d, item)]
    closest = max(covering, key=lambda p: len(p.parts))
    return any(_covers(a, item) and _covers(closest, a) for a in allows)


def _list_contains(c: dict, ctx: Ctx) -> tuple:
    listed = get_path(ctx.settings, c["path"], []) or []
    items = c.get("items")
    if items is None:
        items = ctx.profile.get(c.get("items_from_profile", ""), []) or []
    if not items:
        return None, "nothing in the profile to check"
    if c.get("paths"):
        have = [_expand(x, ctx) for x in listed]
        wanted = [_expand(i, ctx) for i in items]
        hits = [any(_covers(h, w) for h in have) for w in wanted]
        if c.get("reopened_by"):
            allows = [_expand(x, ctx) for x in get_path(ctx.settings, c["reopened_by"], []) or []]
            hits = [h and not _reopened(w, have, allows) for h, w in zip(hits, wanted)]
    else:
        hits = [i in listed for i in items]
    ok = all(hits) if c.get("match", "all") == "all" else any(hits)
    missing = [i for i, h in zip(items, hits) if not h]
    return ok, ("missing or reopened: " + ", ".join(map(str, missing))) if missing else "all present"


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
    dc = read_data_class(ctx.start_dir(), ctx.project)
    return dc is not None, f"data class {dc!r}"


def _rc_sets_var(c: dict, ctx: Ctx) -> tuple:
    pat = re.compile(rf"(^|[\s'\"]){re.escape(c['var'])}=")
    for name in RC_FILES:
        try:
            lines = (Path(ctx.home) / name).read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        if any(pat.search(l) for l in lines if not l.lstrip().startswith("#")):
            return True, f"found in ~/{name}"
    return False, "not found in shell rc files"


def _allow_rules(c: dict, ctx: Ctx) -> tuple:
    rules = get_path(ctx.settings, "permissions.allow", []) or []
    risky = [r for r in rules if DESTRUCTIVE.search(str(r))]
    detail = f"{len(rules)} allow rules"
    if risky:
        detail += "; destructive: " + " | ".join(risky[:5])
        if len(risky) > 5:
            detail += f" (+{len(risky) - 5} more)"
    return not risky, detail


def _json_keys(path: Path, *keys: str) -> list:
    try:
        node = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    for k in keys:
        node = node.get(k) if isinstance(node, dict) else None
    return sorted(node) if isinstance(node, dict) else []


def _mcp_servers(c: dict, ctx: Ctx) -> tuple:
    """Names only; server commands and secrets are never read into the detail."""
    claude_json = (Path(ctx.config_dir) / ".claude.json" if ctx.config_dir
                   else Path(ctx.home) / ".claude.json")
    names = set(_json_keys(claude_json, "mcpServers"))
    names |= set(_json_keys(claude_json, "projects", str(ctx.project), "mcpServers"))
    names |= set(_json_keys(Path(ctx.project) / ".mcp.json", "mcpServers"))
    return True, ("MCP servers: " + ", ".join(sorted(names))) if names else "no MCP servers configured"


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
    "allow_rules": _allow_rules,
    "mcp_servers": _mcp_servers,
}


def run_check(check: dict, ctx: Ctx) -> tuple:
    """Return (True | False | None, detail) for one check; None means n.a."""
    return DISPATCH[check["type"]](check, ctx)

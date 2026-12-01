"""Load and validate the bilingual requirements catalogue."""
from __future__ import annotations

import json
from pathlib import Path

CHECK_TYPES = frozenset({
    "env_set", "setting_equals", "setting_max", "list_contains",
    "file_exists", "file_age_max", "file_contains", "not_setting",
    "claude_md_data_class", "rc_sets_var",
})
SEVERITIES = frozenset({"required", "recommended", "info"})
KINDS = frozenset({"auto", "manual", "info"})
SCOPES = frozenset({"machine", "project", "org", "practice"})
LANGS = ("en", "es")
REQUIRED_KEYS = ("id", "version", "severity", "title", "sources", "kind",
                 "scope", "explain", "risk")
TEXT_KEYS = ("title", "explain", "risk")


class CatalogueError(ValueError):
    """Raised when the catalogue file or one of its entries is invalid."""


def _validate_entry(entry: dict) -> None:
    eid = entry.get("id", "<no id>")
    missing = [k for k in REQUIRED_KEYS if k not in entry]
    if missing:
        raise CatalogueError(f"{eid}: missing keys {missing}")
    if not isinstance(entry["version"], int):
        raise CatalogueError(f"{eid}: version must be an integer")
    for key, allowed in (("severity", SEVERITIES), ("kind", KINDS),
                         ("scope", SCOPES)):
        if entry[key] not in allowed:
            raise CatalogueError(f"{eid}: bad {key} {entry[key]!r}")
    for key in TEXT_KEYS:
        text = entry[key]
        if not isinstance(text, dict) or any(not text.get(l) for l in LANGS):
            raise CatalogueError(f"{eid}: {key} needs non-empty 'en' and 'es'")
    if not isinstance(entry["sources"], list) or not entry["sources"]:
        raise CatalogueError(f"{eid}: sources must be a non-empty list")
    if entry["kind"] == "auto":
        check = entry.get("check")
        if not isinstance(check, dict) or check.get("type") not in CHECK_TYPES:
            raise CatalogueError(f"{eid}: auto entry needs a known check type")
    if entry["kind"] == "manual":
        rd = entry.get("recheck_days")
        if rd is not None and not isinstance(rd, int):
            raise CatalogueError(f"{eid}: recheck_days must be int or null")


def load_catalogue(path: Path) -> dict:
    """Return {"catalogue_version": int, "entries": [...]} or raise CatalogueError."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogueError(f"cannot read catalogue {path}: {exc}") from exc
    if not isinstance(data.get("catalogue_version"), int):
        raise CatalogueError("catalogue_version must be an integer")
    entries = data.get("entries")
    if not isinstance(entries, list):
        raise CatalogueError("entries must be a list")
    seen = set()
    for entry in entries:
        _validate_entry(entry)
        if entry["id"] in seen:
            raise CatalogueError(f"{entry['id']}: duplicate id")
        seen.add(entry["id"])
    return {"catalogue_version": data["catalogue_version"], "entries": entries}


def applies(entry: dict, profile: dict, platform: str,
            data_class: str | None) -> bool:
    """True when the entry applies to this profile, platform and data class."""
    platforms = entry.get("platforms")
    if platforms and platform not in platforms:
        return False
    cond = entry.get("applies_if") or {}
    if "account_types" in cond:
        if not set(cond["account_types"]) & set(profile.get("account_types", [])):
            return False
    for key in ("role", "machine"):
        if key in cond and profile.get(key) not in cond[key]:
            return False
    if "data_class" in cond and data_class not in cond["data_class"]:
        return False
    return True

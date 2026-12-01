"""Compute effective Claude Code settings across scopes (read-only)."""
from __future__ import annotations

import json
from pathlib import Path

# Lists that combine across scopes instead of being replaced.
UNION_PATHS = (
    ("permissions", "deny"),
    ("permissions", "ask"),
    ("sandbox", "filesystem", "denyRead"),
    ("sandbox", "filesystem", "allowRead"),
    ("sandbox", "excludedCommands"),
)


def find_project_root(cwd: Path) -> Path:
    """Nearest parent containing .git, else cwd itself."""
    cwd = Path(cwd).resolve()
    for d in (cwd, *cwd.parents):
        if (d / ".git").exists():
            return d
    return cwd


def get_path(settings: dict, dotted: str, default: object = None) -> object:
    """Value at a dotted path such as 'sandbox.filesystem.denyRead', else default."""
    node = settings
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def _deep_merge(low: dict, high: dict, path: tuple = ()) -> dict:
    out = dict(low)
    for key, val in high.items():
        here = path + (key,)
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], val, here)
        elif here in UNION_PATHS and isinstance(val, list) \
                and isinstance(out.get(key), list):
            out[key] = list(dict.fromkeys(out[key] + val))
        else:
            out[key] = val
    return out


def _read(path: Path, problems: list) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        problems.append(f"could not read {path}: {exc}")
        return {}
    if not isinstance(data, dict):
        problems.append(f"could not read {path}: top level is not an object")
        return {}
    return data


def scope_files(home: Path, project: Path, managed_dir: Path) -> list:
    """Settings files from lowest to highest precedence."""
    files = [Path(home) / ".claude" / "settings.json",
             Path(project) / ".claude" / "settings.json",
             Path(project) / ".claude" / "settings.local.json"]
    managed_dir = Path(managed_dir)
    if managed_dir.is_dir():
        files.append(managed_dir / "managed-settings.json")
        dropins = managed_dir / "managed-settings.d"
        if dropins.is_dir():
            files.extend(sorted(dropins.glob("*.json")))
    return files


def load_effective_settings(home: Path, project: Path,
                            managed_dir: Path) -> tuple:
    """Return (merged settings dict, list of read-problem strings)."""
    problems: list = []
    merged: dict = {}
    for path in scope_files(home, project, managed_dir):
        merged = _deep_merge(merged, _read(path, problems))
    return merged, problems

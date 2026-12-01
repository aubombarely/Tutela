"""Compute effective Claude Code settings across scopes (read-only).

Scopes, lowest to highest precedence, mirroring Claude Code:
  user    $CLAUDE_CONFIG_DIR/settings.json (default ~/.claude/settings.json)
  shared  <cwd>/.claude/settings.json            (session's working directory)
  local   <cwd>/.claude/settings.local.json      (legacy location)
          <repo root>/.claude/settings.local.json (cwd when the root is $HOME)
  managed managed-settings.json + managed-settings.d/*.json (alphabetical)

A file that is not valid JSON, or whose keys Tutela relies on have the wrong
type, is reported and left out of the merge: Claude Code drops such a file
entirely, so counting it would report protections that are not in effect.
"""
from __future__ import annotations

import json
from pathlib import Path

# Lists that combine across scopes instead of being replaced.
UNION_PATHS = (
    ("permissions", "allow"),
    ("permissions", "deny"),
    ("permissions", "ask"),
    ("permissions", "additionalDirectories"),
    ("sandbox", "filesystem", "denyRead"),
    ("sandbox", "filesystem", "allowRead"),
    ("sandbox", "filesystem", "allowWrite"),
    ("sandbox", "filesystem", "denyWrite"),
    ("sandbox", "network", "allowedDomains"),
    ("sandbox", "network", "deniedDomains"),
    ("sandbox", "excludedCommands"),
)
_BOOL_KEYS = ("sandbox.enabled", "sandbox.failIfUnavailable",
              "sandbox.allowUnsandboxedCommands", "sandbox.autoAllowBashIfSandboxed")
_INT_KEYS = ("cleanupPeriodDays",)
_LIST_KEYS = tuple(".".join(p) for p in UNION_PATHS)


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


def type_errors(data: dict) -> list:
    """Type problems in the keys Tutela relies on (Claude Code rejects the file)."""
    errors = []
    missing = object()
    for key in _BOOL_KEYS:
        val = get_path(data, key, missing)
        if val is not missing and not isinstance(val, bool):
            errors.append(f"{key} must be true/false, got {val!r}")
    for key in _INT_KEYS:
        val = get_path(data, key, missing)
        if val is not missing and (not isinstance(val, int) or isinstance(val, bool)):
            errors.append(f"{key} must be a number, got {val!r}")
    for key in _LIST_KEYS:
        val = get_path(data, key, missing)
        if val is not missing and not isinstance(val, list):
            errors.append(f"{key} must be a list, got {val!r}")
    env = data.get("env", missing)
    if env is not missing and (not isinstance(env, dict)
                               or any(not isinstance(v, str) for v in env.values())):
        errors.append("env must map names to strings")
    return errors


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
    try:
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        problems.append(f"could not read {path}: {exc}")
        return {}
    if not isinstance(data, dict):
        problems.append(f"could not read {path}: top level is not an object")
        return {}
    errors = type_errors(data)
    if errors:
        problems.append(f"{path} ignored (Claude Code rejects it): " + "; ".join(errors))
        return {}
    return data


def _managed_files(managed_dir: Path) -> list:
    managed_dir = Path(managed_dir)
    try:
        if not managed_dir.is_dir():
            return []
        files = [managed_dir / "managed-settings.json"]
        dropins = managed_dir / "managed-settings.d"
        if dropins.is_dir():
            files.extend(sorted(dropins.glob("*.json")))
    except OSError:
        return []
    return files


def scope_files(user_dir: Path, cwd: Path, project_root: Path, home: Path,
                managed_dir: Path) -> list:
    """Settings files from lowest to highest precedence."""
    cwd, project_root = Path(cwd), Path(project_root)
    local_dir = cwd if project_root.resolve() == Path(home).resolve() else project_root
    files = [Path(user_dir) / "settings.json",
             cwd / ".claude" / "settings.json",
             cwd / ".claude" / "settings.local.json",
             local_dir / ".claude" / "settings.local.json"]
    unique = list(dict.fromkeys(files))
    return unique + _managed_files(managed_dir)


def _merge_files(files: list) -> tuple:
    problems: list = []
    merged: dict = {}
    for path in files:
        merged = _deep_merge(merged, _read(path, problems))
    return merged, problems


def load_effective_settings(user_dir: Path, cwd: Path, project_root: Path, home: Path,
                            managed_dir: Path) -> tuple:
    """Return (merged settings dict, list of read-problem strings)."""
    return _merge_files(scope_files(user_dir, cwd, project_root, home, managed_dir))


def load_managed_settings(managed_dir: Path) -> tuple:
    """Return (merged managed settings only, problems)."""
    return _merge_files(_managed_files(managed_dir))

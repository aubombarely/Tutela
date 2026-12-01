"""Evaluate the catalogue and format results (table, JSON rows, hook text)."""
from __future__ import annotations

from .catalogue import applies
from .checks import Ctx, read_data_class, run_check
from .state import manual_status

SCOPE_ORDER = {"machine": 0, "project": 1, "org": 2, "practice": 3}
MAX_HOOK_LINES = 6

TEXT = {
    "en": {
        "header": "Tutela: {n} AI-use requirement(s) need attention:",
        "fail": "failed", "due": "check due", "error": "could not be checked",
        "more": "  … and {n} more",
        "footer": "Run /tutela audit for details.",
        "nag": "Tutela is not set up yet. Run /tutela setup to check your "
               "Claude use against the CSIC and EU AI guidelines.",
        "problem": "Settings problem",
        "cols": ("Status", "Severity", "Requirement", "Sources"),
        "status": {"pass": "pass", "fail": "FAIL", "due": "DUE", "na": "n.a.", "info": "info",
                   "error": "ERROR"},
    },
    "es": {
        "header": "Tutela: {n} requisito(s) de uso de IA requieren atención:",
        "fail": "no cumplido", "due": "pendiente de revisar", "error": "no se pudo comprobar",
        "more": "  … y {n} más",
        "footer": "Ejecuta /tutela audit para ver los detalles.",
        "nag": "Tutela aún no está configurado. Ejecuta /tutela setup para "
               "revisar tu uso de Claude según las guías de IA del CSIC y la UE.",
        "problem": "Problema de configuración",
        "cols": ("Estado", "Gravedad", "Requisito", "Fuentes"),
        "status": {"pass": "cumple", "fail": "FALLA", "due": "PENDIENTE", "na": "n.a.", "info": "info",
                   "error": "ERROR"},
    },
}


def _lang(lang: str) -> dict:
    return TEXT.get(lang, TEXT["en"])


def _row(entry: dict, status: str, detail: str, lang: str) -> dict:
    title = entry["title"].get(lang) or entry["title"]["en"]
    return {"id": entry["id"], "severity": entry["severity"], "kind": entry["kind"],
            "scope": entry["scope"], "status": status, "title": title,
            "sources": list(entry["sources"]), "detail": detail}


def _evaluate_entry(entry: dict, ctx: Ctx, state: dict, data_class: "str | None") -> tuple:
    if not applies(entry, ctx.profile, ctx.platform, data_class):
        return "na", "does not apply to this profile/platform/project"
    if entry["kind"] == "manual":
        return manual_status(entry, state, ctx.today, str(ctx.project)), "manual"
    check = entry.get("check")
    if entry["kind"] == "info":
        if not check:
            return "info", ""
        try:
            return "info", run_check(check, ctx)[1]
        except Exception as exc:  # info rows never fail
            return "info", f"check error: {exc!r}"
    try:
        passed, detail = run_check(check, ctx)
    except Exception as exc:  # a broken check must still demand attention
        return "error", f"check error: {exc!r}"
    if passed is None:
        return "na", detail
    return ("pass" if passed else "fail"), detail


def evaluate(catalogue: dict, ctx: Ctx, state: dict, problems: list) -> list:
    """One result row per catalogue entry, plus info rows for settings read problems."""
    lang = ctx.profile.get("language", "en")
    data_class = read_data_class(ctx.start_dir(), ctx.project)
    rows = []
    for entry in catalogue["entries"]:
        status, detail = _evaluate_entry(entry, ctx, state, data_class)
        rows.append(_row(entry, status, detail, lang))
    rows.sort(key=lambda r: (SCOPE_ORDER.get(r["scope"], 9), r["id"]))
    for i, prob in enumerate(problems):
        rows.insert(i, {"id": f"SETTINGS-READ-{i + 1}", "severity": "info", "kind": "info",
                        "scope": "machine", "status": "info",
                        "title": _lang(lang)["problem"], "sources": [], "detail": prob})
    return rows


def attention_rows(rows: list) -> list:
    """Required rows that failed or are due."""
    return [r for r in rows
            if r["severity"] == "required" and r["status"] in ("fail", "due", "error")]


def hook_summary(rows: list, lang: str) -> "str | None":
    """At most MAX_HOOK_LINES lines, or None when nothing required needs attention."""
    hits = attention_rows(rows)
    if not hits:
        return None
    t = _lang(lang)
    room = MAX_HOOK_LINES - 2
    shown = hits if len(hits) <= room else hits[:room - 1]
    lines = [t["header"].format(n=len(hits))]
    lines += [f"  • {r['title']} ({t[r['status']]})" for r in shown]
    if len(shown) < len(hits):
        lines.append(t["more"].format(n=len(hits) - len(shown)))
    lines.append(t["footer"])
    return "\n".join(lines)


def nag_text(lang: str) -> str:
    """First-run reminder to run /tutela setup."""
    return _lang(lang)["nag"]


def format_table(rows: list, lang: str) -> str:
    """Plain-text table of rows in the given language."""
    t = _lang(lang)
    body = [(t["status"].get(r["status"], r["status"]), r["severity"], r["title"],
             ", ".join(r["sources"])) for r in rows]
    table = [t["cols"]] + body
    widths = [max(len(str(row[i])) for row in table) for i in range(3)]
    out = []
    for row in table:
        out.append("  ".join(str(row[i]).ljust(widths[i]) for i in range(3)) + "  " + row[3])
    out.insert(1, "-" * (sum(widths) + 6 + len(t["cols"][3])))
    return "\n".join(out)

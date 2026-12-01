---
name: tutela
description: Explain, set up and audit the responsible and confidential use of Claude in research, following the CSIC AI decalogue (Decálogo IA), the EU Living Guidelines on generative AI in research, Anthropic's Claude Code documentation and the group's confidentiality rules. Use when the user asks about AI compliance, Claude confidentiality or privacy settings, "is my Claude setup compliant", "decálogo IA", "cumplimiento IA", "configurar Claude de forma segura", "uso responsable de la IA", runs /tutela, or when the Tutela startup message reports failed or due items. Modes: explain, setup, audit.
---

# Tutela

Tutela helps a researcher use Claude in line with four sources: the CSIC
*Decálogo IA*, the EU *Living guidelines on the responsible use of generative
AI in research* (v4, 15 Oct 2026), Anthropic's Claude Code documentation, and
the group's confidentiality rules. The requirement list and its sources live
in `${CLAUDE_PLUGIN_ROOT}/catalogue/` (`requirements.json`, `sources.md`).

All facts come from the checker and the catalogue, never from memory.
Tutela is not a legal opinion: for data-protection questions, point the user
to their institution's data-protection officer (DPO).

## The checker

```bash
TUTELA="python3 ${CLAUDE_PLUGIN_ROOT}/scripts/tutela_check.py"
$TUTELA --format json          # all requirements with status pass|fail|due|na|info
$TUTELA --configure KEY=VALUE  # profile: language, account_types, role, machine,
                               #   work_dirs, interval_days, cleanup_days
$TUTELA --record ID=yes|no|na  # store a manual answer with today's date
$TUTELA --show-state           # print everything Tutela stores
$TUTELA --save-report          # write a local Markdown report, print its path
$TUTELA --forget               # delete everything Tutela stores (state and reports)
```

It is read-only towards Claude Code settings; it writes only
`~/.tutela/state.json` and, with `--save-report`,
`~/.tutela/reports/tutela_report_<date>.md` (both owner-only). If the Bash sandbox blocks that write
("Operation not permitted"), explain it and propose adding `~/.tutela` to
`sandbox.filesystem.allowWrite` in the user settings (see setup step 2), or
retry the single command outside the sandbox with the user's approval.

Speak in the profile language (`profile.language`, `en` or `es`); use the
matching `title`, `explain`, `risk` and `how_to_verify` texts from the
catalogue. With no profile yet, ask which language first.

Pick the mode from the user's words: **explain**, **setup**, **audit**. If unclear, ask with AskUserQuestion.

## Mode: explain

Teach the requirements; change nothing.

1. Load `requirements.json` and `sources.md`.
2. Group entries by theme, in this order: confidentiality and data
   (sandbox, deny rules, env vars, retention, personal data, accounts);
   security (bypass, connectors, allow rules); transparency and authorship
   (disclosure, AI-use log, references); human oversight (agents, peer review);
   training and footprint.
3. For each entry give: what it asks, why (`explain`), the risk if ignored
   (`risk`), and its sources with the source's full name and URL from
   `sources.md`. Keep each item short.
4. Offer to produce the explanation as a shareable teaching handout (a Claude
   Docs document, if available) in the user's language.

## Mode: setup

Bring this machine and the user's practice into line, one approved change at a time.

1. **Profile (first run or on request).** Ask with AskUserQuestion, at most 4
   questions per call: language (en/es); account types used (team, personal,
   api; several allowed); role (member, student, org_admin); machine (laptop,
   shared_server); work folders (absolute paths); re-check interval in days
   (default 7) and transcript retention in days (default 7). Save with
   `--configure`. Say what is stored and that `--show-state` / `--forget`
   exist.
2. **State folder.** If the sandbox is on, propose adding `"~/.tutela"` to
   `sandbox.filesystem.allowWrite` in `~/.claude/settings.json` so Tutela can
   save answers from inside the sandbox.
3. **Automatic items.** Run `--format json`. For each row with status `fail`
   and kind `auto`, required items first:
   - Show the requirement, its risk, the exact change (the entry's `fix`) and
     the target file: `user` = `$CLAUDE_CONFIG_DIR/settings.json` if that
     variable is set, else `~/.claude/settings.json`; `project_local` =
     `<repo root>/.claude/settings.local.json`. Replace placeholders with
     the profile values, keeping JSON types: `<work_dirs from profile>`
     becomes a list of strings, and `<cleanup_days from profile, written as a
     JSON number>` becomes a bare number such as `7`, never `"7"`. Claude Code
     ignores a whole settings file with a wrongly typed value, sandbox
     included.
   - Mention trade-offs: strict sandbox mode means doing some tasks by hand;
     `CLAUDE_CODE_SKIP_PROMPT_HISTORY` disables session resume; turning off
     non-essential traffic also stops auto-updates.
   - Apply a `settings_merge` only after the user approves, by merging the
     patch into the existing JSON with the Edit tool, keeping every other
     key and list item. Never remove or weaken existing settings, and never
     use `force`. If editing that file is denied (some setups protect
     settings files), give the user the exact JSON to paste themselves.
   - `note_for_sysadmin`: never edit managed settings. Give the user the
     note text to send to their server administrator.
   - `add_claude_md_section`: offer to append
     `${CLAUDE_PLUGIN_ROOT}/skills/tutela/templates/claude_md_section.<lang>.md`
     to the project's `CLAUDE.md`, with the user choosing the data class
     (Open, RESTRICTED, Deployed service). Keep the heading and the
     `Data class:` line exactly as in the template.
   - `shell_rc`: show the alias line for the user to add to their shell rc file.
4. **Manual items.** For each row with kind `manual` and status `due` or
   `fail`, ask with AskUserQuestion, multi-select, at most 4 items per call.
   For each, show the title, one line of why, and `how_to_verify`, and ask the
   user to go and check before ticking. Record ticked items as
   `--record ID=yes`. Ask about unticked ones: `no`, or `na` where the item
   cannot apply to them. Never record `yes` on the user's behalf.
   If the user's screen does not match `how_to_verify` (menus differ between
   plans and change over time), do not guess another path from memory: say
   so, record `no` until it is resolved, and suggest reporting the mismatch
   so the catalogue can be corrected.
5. Run `--format json` again and summarise: what now passes, what still
   fails, what the user must do elsewhere (admin console, sysadmin, supervisor).

## Mode: audit

1. Run `--format json`.
2. Report in plain words, required items first: failures (what and the risk),
   items due for re-checking, and items that are n.a. for this profile and why.
   Mention any `SETTINGS-READ-*` info rows (unreadable settings files).
3. Offer to fix the failures through setup.
4. If the user wants a record, offer `--save-report` and give them the path
   it prints. The report stays on their machine: never publish it as an
   Artifact or doc, attach it to a connector or e-mail, or read it back into
   a shareable page.

## Rules

- Change settings only through approved edits; never silently.
- Tutela itself makes no network calls. The audit output you read (profile,
  work folders, settings details) reaches the model as tool output under the
  user's plan terms. Never copy it into Artifacts, docs, connectors or web
  requests. The same applies to saved reports. A teaching handout from
  explain mode is fine to share, because it holds only catalogue texts and
  nothing about the user's machine.
- A manual item passes only when the user ticked it.
- When citing a source, use `sources.md`; do not invent clause numbers.

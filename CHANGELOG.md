# Changelog

## [v0.2.0] — 2026-12-01

### Added
- `--save-report`: writes the audit as a local Markdown report to
  `~/.tutela/reports/tutela_report_<date>.md` (folder `0700`, file `0600`), in
  the profile language, with why / risk / how-to-check and full source names for
  every open item. It holds no file paths from the profile and is never meant to
  be uploaded; `--forget` now deletes saved reports too.
- `load_sources()` reads `catalogue/sources.md` so reports name each source.
- New sources: `ANT-roles`, `ANT-seats`, `ANT-autoconnect`,
  `ANT-rbac-enterprise`, `ANT-feedback-settings`, `ANT-dpp`.
- Skill: audit mode offers the local report; setup mode says what to do when
  the user's screen doesn't match the catalogue.

### Fixed
- ORG texts matched screens that don't exist on the claude.ai Team plan (found
  in the first real setup). `ORG-capabilities`: Team has no per-role
  capabilities and every seat includes Claude Code, so membership is the
  control. `ORG-connectors`: Team shows Type / Autoconnect / Category; per-role
  levels are Enterprise only. `ORG-no-dpp`: the opt-in is in the Claude Console
  (platform.claude.com), not claude.ai; now also applies to API accounts.
  `ORG-rate-chats`: the toggle can be locked as "Restricted"; added a practical
  check (no 👍/👎 buttons). Titles of `ORG-capabilities` and `ORG-connectors`
  no longer promise per-role controls.
- `ANT-org-admin` pointed at an article that now opens an unrelated page.

### Changed
- `catalogue_version` 2 → 3; the four ORG entries go to version 2, so admins
  are asked them again.

## [v0.1.0] — 2026-12-01

### Added
- `/tutela` skill with three modes: explain, setup and audit (English and Spanish).
- Read-only checker `scripts/tutela_check.py`: merges managed, local, project and
  user settings; 10 check types; report in text or JSON; throttled SessionStart
  `--hook` mode that never blocks a session.
- Requirements catalogue (37 entries) citing the CSIC Decálogo IA, EU Living
  Guidelines v4, Anthropic docs and the lab rules; versioned entries, so a
  changed requirement is asked again.
- Local profile and state with GDPR safeguards (`0600`, minimal fields,
  `--show-state`, `--forget`, pruning).
- CLAUDE.md "AI use and confidentiality" section templates (en, es).
- Plugin manifest, marketplace manifest and SessionStart hook.

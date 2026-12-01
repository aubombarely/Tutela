# Changelog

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

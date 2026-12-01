<img src="assets/Tutela_logo.svg" width="260"/>

<img src="https://img.shields.io/badge/version-v0.2.0-teal"/>
<img src="https://img.shields.io/badge/python-3.8%2B-blue"/>
<img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-lightgrey"/>

[Changelog](CHANGELOG.md)

**Tutela** is a Claude Code plugin that explains, sets up and audits the
responsible and confidential use of Claude in research. It follows the CSIC
*Decálogo IA*, the EU *Living guidelines on the responsible use of generative
AI in research* (v4, 15 Oct 2026), Anthropic's Claude Code documentation, and
the group's confidentiality rules. Text is available in English and Spanish.

*Tutela* was the Roman goddess of protection and guardianship. Community tools
that are not part of the lab's research carry Roman names.

## Overview

| Mode | How to run it | Output |
|---|---|---|
| Explain | `/tutela explain` | Each requirement: what, why, risk, source; optional teaching handout |
| Set up | `/tutela setup` | Profile, approved settings changes, manual checklist answers |
| Audit | `/tutela audit` | Pass / fail / due / n.a. for every requirement, in plain words |
| Startup check | automatic (SessionStart hook) | Silent unless a required item fails or a manual check is due |

## Requirements

Python 3.8 or later (standard library only) and Claude Code with plugin
support. No conda environment or extra packages are needed. `envs/tutela.yaml`
is provided for consistency with the workspace blueprint.

| Dependency | Why |
|---|---|
| Python ≥ 3.8 | Runs the checker |
| Claude Code | Hosts the skill and hook; the sandbox needs macOS, Linux or WSL2 |

## Usage

Install from the marketplace (after the GitHub repo is published):

```
/plugin marketplace add aubombarely/Tutela
/plugin install tutela@tutela
```

Then run `/tutela setup` once. The checker can also be used directly:

```bash
python3 scripts/tutela_check.py [--report | --hook | --save-report] [--format text|json]
                                [--record ID=yes|no|na ...] [--configure KEY=VALUE ...]
                                [--show-state] [--forget] [--dry_run] [--version]
```

## Options

| Option | Meaning |
|---|---|
| `--report` | Full report (default) |
| `--save-report` | Write the report as Markdown to `~/.tutela/reports/tutela_report_<date>.md` (owner-only) and print its path. Local only: never upload or share it |
| `--hook` | SessionStart mode: throttled, quiet unless a required item needs attention, always exits 0 |
| `--format text\|json` | Report format; JSON is what the skill reads |
| `--record ID=yes\|no\|na` | Store a manual answer with today's date (repeatable) |
| `--configure KEY=VALUE` | Set a profile field: `language`, `account_types`, `role`, `machine`, `work_dirs`, `interval_days`, `cleanup_days` (repeatable; lists comma-separated) |
| `--show-state` | Print everything Tutela stores |
| `--forget` | Delete everything Tutela stores (state and saved reports) |
| `--dry_run` | Print the paths that would be used, then exit |
| `--catalogue PATH` | Use another requirements file |
| `--home`, `--cwd`, `--managed-dir` | Override locations (testing) |
| `--version` | Print the version |

## Files

```
Tutela/
├── .claude-plugin/        plugin.json, marketplace.json
├── skills/tutela/         SKILL.md + CLAUDE.md section templates (en, es)
├── hooks/hooks.json       SessionStart → tutela_check.py --hook
├── scripts/               tutela_check.py + tutela/ package
├── catalogue/             requirements.json (37 entries), sources.md
└── test/                  unittest suite + fixtures
```

Tutela writes only `~/.tutela/state.json` and, on request, Markdown reports in
`~/.tutela/reports/`. It never writes Claude Code
settings: changes are proposed by the skill and applied only with the user's
approval.

## Data protection

The state file stays on the user's machine and follows GDPR principles.
When the `/tutela` skill runs the checker, its output (profile, work folders,
settings details) is shown to Claude like any other tool output, under the
user's plan terms.

- **Stored:** profile (language, account types, role, machine type, work
  folders, re-check interval, retention days), manual answers (yes/no/n.a.,
  date, requirement version), time of the last check and of the last setup
  reminder; Markdown reports only when you ask for them (`--save-report`),
  without file paths from the profile.
- **Never stored:** names, emails, account IDs, prompts, file contents.
- **No network:** the checker makes no network calls and sends no telemetry.
- **Access:** folder `0700`, file `0600`.
- **Retention:** answers older than twice their re-check period, or for
  requirements that no longer exist, are dropped.
- **Transparency and erasure:** `--show-state` prints it all; `--forget` deletes it.

Tutela is not a legal opinion. Ask your institution's data-protection officer
about workflows that process personal data.

## Run log, run summary and carbon footprint

Tutela is a sub-second hook script, so it deliberately leaves out the
blueprint's run-log directory, run-summary JSON and codecarbon tracking. They
would add files and startup noise to every Claude session. `--report` prints
the blueprint quote banner.

## Recommended workflow

1. Install the plugin and run `/tutela explain` once to learn the requirements.
2. Run `/tutela setup`: answer the profile questions, approve the settings
   changes and tick the manual items after checking them.
3. Add the `## AI use and confidentiality` section to each project's CLAUDE.md.
4. Let the startup check remind you. Run `/tutela audit` whenever it reports
   something, and after Claude Code or guideline updates.

## Quick test

```bash
python3 -m unittest discover -s test -v
HOME_TMP=$(mktemp -d)
python3 scripts/tutela_check.py --home "$HOME_TMP" --cwd "$HOME_TMP" --report
```

## Sources and citations

The requirements cite these sources; full details are in [catalogue/sources.md](catalogue/sources.md):

- CSIC, *Decálogo IA*. https://www.csic.es/es/decalogo-ia
- ERA Forum, *Living guidelines on the responsible use of generative AI in
  research*, 4th version, 15 October 2026.
  https://research-and-innovation.ec.europa.eu/document/2b6cf7e5-36ac-41cb-aab5-0d32050143dc_en
- Anthropic, Claude Code documentation. https://code.claude.com/docs

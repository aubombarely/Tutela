# Tutela — design

_Date: 2026-12-01 · Status: approved 2026-12-01_

A Claude Code plugin that helps researchers use Claude in line with the
institutional and EU rules on generative AI in research. **Tutela** was the
Roman goddess of protection and guardianship. Community tools that are not
part of the lab's research get Roman/Latin names (like Custecto); the
Lovecraft Mythos convention is kept for the lab's research tools
(Aureliano, 2026-12-01).

## 1. Intent

Aureliano teaches Claude Code to the IBMCP/CSIC research community (the
"AI, Claude & Science" course, students, visitors, colleagues). He wants every
person he trains to meet all applicable requirements when using Claude, and
to keep meeting them over time, not just on the day they set it up.

More and more of the community runs **Claude Code** (on laptops and on the
institute servers), so the plugin targets Claude Code. The claude.ai chat app
is covered only through manual checklist items.

## 2. Requirement sources

| Code | Source | Version |
|---|---|---|
| CSIC | CSIC "Decálogo IA" — https://www.csic.es/es/decalogo-ia | no version shown; read 2026-12-01 |
| EU | ERA Forum "Living guidelines on the responsible use of generative AI in research" — https://research-and-innovation.ec.europa.eu/document/2b6cf7e5-36ac-41cb-aab5-0d32050143dc_en | 4th version, 15 Oct 2026; next revision Q3 2027 |
| ANT | Anthropic Claude Code / Team docs (data usage, settings, sandbox, permissions, env vars, managed settings) — https://code.claude.com/docs/en/data-usage and siblings | checked 2026-12-01 |
| LAB | Group rules: "Setting Up Confidential Work with Claude Teams" manual and "Confidentiality Rules for Students Using Claude" (Claude Docs, 2026-12-01) | v1 |

Every requirement in the catalogue cites one or more of these by code and
item number (e.g. `CSIC-4`, `EU-R3`, `ANT-sandbox`, `LAB-memory`).

## 3. Goals, non-goals, anti-goals

**Goals**
1. **Explain** each requirement: what it says, why it exists, the source, and
   the risk of ignoring it — usable as teaching material.
2. **Set up** a user's Claude Code to meet the automatable requirements,
   explaining the risk each change addresses; the user approves every change.
3. **Re-check** automatically when Claude Code starts, at an interval the
   user chooses, and say clearly what drifted or which manual checks are due.
4. **Manual items** (things no script can see: admin console, disclosure in
   papers, consent for personal data) are presented as questions the user goes
   and verifies, then ticks. Answers are stored locally with a date and
   re-asked when they expire.

**Non-goals**
- Not a legal or data-protection opinion; it points to the DPO for those.
- Not checking claude.ai admin settings via API (not possible from a user's machine).
- Not monitoring what users type into Claude.
- No Windows sandbox support (Claude Code's sandbox is macOS/Linux/WSL2 only);
  on Windows those items report "not supported" rather than fail.

**Anti-goals (a failure even if it works)**
- Silently weakening or rewriting a user's settings.
- Sending any audit result, setting or answer off the machine.
- Startup noise: a check that prints every session even when all is fine,
  or slows startup noticeably.
- Being a hard dependency on non-stdlib Python packages for community users.
- Claiming compliance it cannot verify (manual items must never show "pass"
  unless the user ticked them).

## 4. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | Requirement catalogue as a data file + read-only checker script + one skill with three modes + SessionStart hook | Deterministic, repeatable, cheap at startup; catalogue updated without touching code | **Chosen** (Aureliano, 2026-12-01) |
| B | Skill only; Claude inspects settings each time | Fast to build, but non-deterministic and a startup check still needs a script | Rejected |
| C | Standalone CLI under `tools/` + thin skill | Usable outside Claude, but heavier, needs full blueprint release process | Rejected |

Packaged as **its own plugin** (not inside `biosuite-tools`) so non-bioinformaticians install only this.

## 5. Design

### 5.1 Plugin layout

```
Tutela/
├── .claude-plugin/plugin.json
├── skills/tutela/SKILL.md          the three modes
├── hooks/hooks.json                   SessionStart → checker --hook
├── scripts/tutela_check.py         read-only checker (stdlib only)
├── catalogue/requirements.json        the requirement catalogue
├── catalogue/sources.md               full source list with URLs + versions
├── test/                              synthetic settings fixtures + tests
├── README.md  CHANGELOG.md  LICENSE  CITATION.cff
```

Catalogue format is **JSON** (Claude's call): stdlib-only parsing on any
Python ≥ 3.8 (macOS system Python lacks `tomllib`, and PyYAML is not stdlib).

### 5.1b User profile (set once in setup, editable later)

Stored in the state file; decides which requirements apply ("n.a." vs "fail").

| Field | Values | Effect |
|---|---|---|
| `language` | `en` / `es` | language of all skill and checker text (decided: both, Aureliano 2026-12-01) |
| `account_types` | any of `team`, `personal`, `api` | mixed accounts are expected (decided: Aureliano 2026-12-01). `personal` adds consumer-terms items (model-training opt-out in claude.ai privacy settings, separate `CLAUDE_CONFIG_DIR`) |
| `role` | `member` / `student` / `org_admin` | org-admin manual items are asked only of `org_admin`; others get one item "ask your admin to confirm the org settings" |
| `machine` | `laptop` / `shared_server` | on `shared_server`, managed-settings items apply; their fix is a note for the sysadmin, never a `settings_merge` |
| `work_dirs` | list of absolute paths | used by the sandbox `denyRead`/`allowRead` check instead of a fixed path |
| `interval_days`, `cleanup_days` | integers (defaults 7, 7) | re-check frequency and retention target |

**Data protection of the profile and state (Aureliano, 2026-12-01: "keep the
data with the requirements of data protection").** Even though it stays on
the user's machine, the state file follows GDPR principles:
- *Minimisation:* no names, emails, account IDs, prompt content or file
  contents; only the fields above, manual answers (yes/no/n.a. + date +
  entry version), and the last-run time. Work-folder paths are the only
  potentially identifying data, and they are needed for the sandbox check.
- *Local only:* nothing is sent anywhere; no telemetry, no network calls.
- *Access:* the file is created with mode `600` (owner read/write only).
- *Transparency and erasure:* `--show-state` prints everything stored;
  `--forget` deletes the state file. The README and the explain mode say
  what is stored and why.
- *Retention:* manual answers older than twice their re-ask period are dropped.

Whether someone uses a personal account cannot be detected, so it is a
profile answer, not an automatic check (Claude's call).

**Project** = git root of the current directory, else the current directory.
A project's data class lives in its CLAUDE.md under a fixed marker section,
so the checker can read it (Claude's call):

```markdown
## AI use and confidentiality
Data class: RESTRICTED        <!-- Open | RESTRICTED | Deployed service -->
```

Strict sandbox mode is `required` for RESTRICTED projects and `recommended` otherwise.
Setup offers to add this section (template in both languages).

### 5.2 Requirement catalogue entry

```json
{
  "id": "LAB-env-feedback",
  "version": 1,                       // bump when meaning changes → manual answers re-asked
  "severity": "required",             // required | recommended | info
  "title":   {"en": "Feedback commands disabled", "es": "…"},
  "sources": ["ANT-data-usage", "CSIC-4", "EU-R3"],
  "kind": "auto",                     // auto | manual | info
  "scope": "machine",                 // machine | project | org | practice
  "applies_if": {"account_types": ["team", "personal", "api"]},
  "explain": {"en": "…what and why, 2–4 sentences…", "es": "…"},
  "risk":    {"en": "…what can happen if missed…", "es": "…"},
  "check": {"type": "env_set", "var": "DISABLE_FEEDBACK_COMMAND"},
  "fix":   {"type": "settings_merge", "target": "user",
            "patch": {"env": {"DISABLE_FEEDBACK_COMMAND": "1"}}},
  "recheck_days": null,               // manual items: days until re-ask
  "platforms": ["darwin", "linux", "win32"]
}
```

A small fixed set of check types, implemented in the script:
`env_set`, `setting_equals`, `setting_max` (e.g. `cleanupPeriodDays ≤ 7`),
`list_contains` (deny rules, sandbox denyRead), `file_exists`,
`file_age_max` (e.g. history.jsonl), `file_contains` (marker section in a
CLAUDE.md), `not_setting` (e.g. `defaultMode != bypassPermissions`).

### 5.3 Initial requirement list

**Automatic (machine/project)**
- Sandbox enabled; `failIfUnavailable: true`; strict mode (`allowUnsandboxedCommands: false`) recommended for RESTRICTED projects.
- Sandbox `denyRead` covers home folders outside the work folder.
- Deny rules for `~/.ssh`, cloud credentials, `.env` files.
- Env vars: `DISABLE_FEEDBACK_COMMAND`, `CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY`, `DISABLE_TELEMETRY`, `DISABLE_ERROR_REPORTING`.
- `cleanupPeriodDays` ≤ user-chosen value (default 7); `~/.claude/history.jsonl` not older than that.
- `defaultMode` is not `bypassPermissions`; bypass disabled in managed settings on shared servers.
- If the profile says `personal` is used: `CLAUDE_CONFIG_DIR` separation exists, checked as a shell rc entry or alias that sets it (best effort, `recommended`).
- Project CLAUDE.md contains a confidentiality + AI-use section (detected by a marker heading).
- Info only: list of configured MCP servers/connectors, count of allow rules, and allow rules that match destructive patterns (`rm`, `DROP`, `DELETE`, `--force`).

**Manual (checkbox questions)**
- Org admin only (`role: org_admin`): Rate chats off; connectors set per role; Claude Code / web search / memory limited by role; not in the Development Partner Program. (re-ask 180 days.) Other roles get: "your admin has confirmed the org settings".
- Personal account only: model-training opt-out set in claude.ai privacy settings, and RESTRICTED data never used with the personal account. (Exact setting name to be verified against Anthropic's consumer privacy docs at build time.)
- Project labelled Open / RESTRICTED / Deployed service. (per project)
- No third-party personal data sent without consent or another lawful basis; DPO consulted for personal-data workflows. (EU-R3, CSIC-2/4)
- No AI delegation of peer-review or proposal-evaluation judgement; no unpublished manuscripts/proposals under review put into Claude unless the journal/funder allows it. (EU-R6, CSIC-4)
- Substantial AI use declared in each manuscript/proposal (tools, stages, models), and an AI-use log kept per manuscript/grant. (EU-R2, CSIC-5/6)
- Checkpoints where a human approves methodological decisions when using agents. (EU-R1)
- Generated references and facts verified against originals. (EU-R1/R4, CSIC-3)
- Training done / kept up to date; environmental footprint considered. (EU-R5, CSIC-9/10)
- Students have read and signed the group confidentiality rules. (LAB)

### 5.4 Checker script (`tutela_check.py`)

- **Read-only.** Never writes settings. Writes only its own state file.
- Computes **effective settings** by merging scopes in Claude Code's order:
  managed > local project > project > user. Deny lists combine across scopes.
- Modes:
  - `--report` (default): full table of every requirement: pass / fail / due / n.a., with source codes. Also `--format json` for the skill.
  - `--hook`: for SessionStart. Exits silently if run less than `interval_days` ago, or if no `required` item failed and no `required` manual item is due. Otherwise it prints a short summary (≤ 6 lines) pointing to `/tutela` for details. `recommended` and `info` items appear only in `--report` (Claude's call). If no profile exists yet, it prints one line once a day suggesting `/tutela setup`.
  - **Catalogue versioning:** each stored manual answer keeps the entry's `version`. When the catalogue ships a higher version, that answer counts as due again. The catalogue file carries its own `catalogue_version` and the date of each source; `--report` shows them. Updates reach users when they update the plugin from the GitHub marketplace repo, which Aureliano creates and pushes.
  - `--record ID=yes|no|na`: stores a manual answer with today's date.
  - `--configure interval_days=N cleanup_days=N strict=true|false`.
- State file: in the plugin's persistent data directory if Claude Code provides one, else `~/.tutela/state.json`. Contains settings, manual answers + dates, last-run time. No content from prompts or files.
- Exit code 0 always in `--hook` mode (never block a session).
- Runtime target: < 300 ms.

### 5.5 Skill (`/tutela`) — three modes

Invoked as `/tutela` with an optional mode word; with none it asks which.

1. **explain** — walks the catalogue grouped by theme (confidentiality, security,
   transparency & authorship, oversight, training & footprint). For each item:
   what, why, source, risk. Can export the whole explanation as a teaching handout
   (Claude Docs) on request.
2. **setup** — runs the checker; for each failing auto item shows the exact change,
   which file it goes into, and the risk it addresses (and any trade-off, e.g.
   disabling non-essential traffic also stops auto-updates). The user applies
   it, or approves a `settings_merge` that Claude performs via the
   normal approval prompt. Then asks the manual items as multi-select
   checkboxes (AskUserQuestion), tells the user where to verify each, and
   records answers with `--record`. Ends by asking the re-check interval.
3. **audit** — runs the checker report and explains failures and due items in
   plain words; offers to go into setup for those items.

The SessionStart hook only runs the script; it never invokes the skill itself.

### 5.6 Testing

Synthetic settings fixtures (fake HOME, fake user/project/local/managed
settings) covering: all pass, each auto check failing, scope precedence,
missing files, malformed JSON (must report, not crash), Windows platform
filtering, and hook throttling. Run with `python3 -m unittest`.
No real user settings are touched by tests.

### 5.7 Blueprint compliance

The checker is a small hook script, not a pipeline: it follows the blueprint's
VERSION, argparse `--version`, `--dry_run`, input validation and stdlib-only rules,
and the security section (no secrets printed). It **skips** the Lovecraft quote
banner, run-log directory, codecarbon and run-summary JSON in `--hook` mode,
because they would add startup noise and files on every session (anti-goal).
The banner is shown in `--report` mode only. (Claude's call.)

## 6. Left to the builder

- Exact plugin manifest and hooks.json schema (verify against current Claude Code plugin docs).
- How SessionStart hook output is surfaced to the user vs. to Claude's context.
- Whether a plugin data directory env var exists; fallback path above.
- Wording of each `explain` / `risk` text in EN and ES (drafted from sources, reviewed by Aureliano).
- Detection details for the `CLAUDE_CONFIG_DIR` rc-file check.
- Repo location: `tools/Tutela/` as its own git repo (workspace rule); Aureliano creates the GitHub repo and pushes.

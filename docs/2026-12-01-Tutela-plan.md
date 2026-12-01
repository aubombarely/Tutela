# Tutela Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Claude Code plugin, Tutela, whose `/tutela` skill explains, sets up and audits compliance with the CSIC AI decalogue, the EU Living Guidelines v4, Anthropic's Claude Code docs and the lab confidentiality rules, with a quiet SessionStart re-check.

**Architecture:** A versioned bilingual requirements catalogue (JSON) is evaluated by a read-only, stdlib-only Python checker against the user's effective Claude Code settings and a local profile/state file. The skill drives the three modes by calling the checker (`--format json`, `--record`, `--configure`); a SessionStart hook runs the checker in throttled `--hook` mode.

**Tech Stack:** Python ≥ 3.8 standard library only (`unittest` for tests); Claude Code plugin (skill + hooks); JSON.

**Spec:** `/Users/aubombarely/Documents/USA_work/AI/agent_test/docs/ideas/2026-12-01-Tutela-design.md`

## Global Constraints

- Repo: `/Users/aubombarely/Documents/USA_work/AI/agent_test/tools/Tutela/`, its own git repo. Claude commits; Aureliano creates the GitHub repo and pushes.
- Python ≥ 3.8, **stdlib only**, in both the checker and the tests. No PyYAML, no tomllib.
- The checker **never writes Claude Code settings**. Its only write is its own state file, created with mode `0o600`.
- No network calls and no telemetry from any Tutela code.
- The state file stores only profile fields, manual answers (`yes|no|na` + ISO date + entry version) and `last_run`. It never stores names, emails, account IDs, prompt text or file contents.
- `--hook` always exits 0, prints at most 6 lines, and stays silent unless a `required` item fails or a `required` manual item is due.
- Runtime target for `--hook`: under 300 ms.
- All user-facing text exists in `en` and `es`, selected by `profile.language` (default `en`).
- Statuses are exactly `pass`, `fail`, `due`, `na`, `info`.
- Severity is exactly `required`, `recommended` or `info`. Kind is exactly `auto`, `manual` or `info`. Scope is exactly `machine`, `project`, `org` or `practice`.
- Profile defaults: `interval_days` 7, `cleanup_days` 7.
- Source codes are `CSIC-1`…`CSIC-10`, `EU-R1`…`EU-R6`, `ANT-*` and `LAB-*`, all defined in `catalogue/sources.md`.
- Settings precedence: managed > local project (`.claude/settings.local.json`) > project (`.claude/settings.json`) > user (`~/.claude/settings.json`). Permission `deny` lists and sandbox `denyRead` lists are unions across scopes.
- Managed settings directory: `/Library/Application Support/ClaudeCode/` on macOS and `/etc/claude-code/` on Linux. It holds `managed-settings.json` plus `managed-settings.d/*.json`, merged in alphabetical order.
- License MIT; `CITATION.cff` per CLAUDE.md; VERSION `v0.1.0`.

## Review Focus

- **Malformed or missing settings JSON** in any scope: the scope is reported as an `info` row ("could not read …"), not a crash, and `--hook` still exits 0. Test in Task 2.
- **First run with no profile:** `--hook` prints one "run /tutela setup" line, at most once per day. `--report` still works using the default profile. Test in Task 5.
- **Corrupt or hand-edited state file:** it is backed up to `state.json.bak`, a fresh state is created, and the run continues. Test in Task 4.
- **Unknown check type or language key in the catalogue:** the catalogue validator rejects it with the entry id. The integrity test enforces this for the shipped catalogue. Test in Task 1 and Task 6.
- **Paths with `~`, symlinks or trailing slashes** in `work_dirs` and `denyRead`: compared after `expanduser` and `resolve`. Test in Task 3.

---

### Task 1: Repo scaffold and catalogue loader

**Files:**
- Create: `tools/Tutela/` with `git init`, `.gitignore` (CLAUDE.md template), `LICENSE` (MIT, 2026), `CITATION.cff`, `.claude-plugin/plugin.json` (`{"name":"tutela","version":"0.1.0","description":…,"author":{"name":"Aureliano Bombarely"}}`), and `docs/` holding copies of the spec and this plan.
- Create: `scripts/tutela/__init__.py` (`VERSION = "v0.1.0"`), `scripts/tutela/catalogue.py`
- Test: `test/test_catalogue.py`, `test/fixtures/catalogue_min.json`

**Interfaces:**
- Produces:
  - `load_catalogue(path: Path) -> dict`, which returns `{"catalogue_version": int, "entries": list[dict]}` and raises `CatalogueError(msg)` naming the entry id.
  - `applies(entry: dict, profile: dict, platform: str, data_class: str | None) -> bool`. `applies_if` keys: `account_types`, `role`, `machine`, `data_class`.
  - `CHECK_TYPES: frozenset = {"env_set","setting_equals","setting_max","list_contains","file_exists","file_age_max","file_contains","not_setting","claude_md_data_class","rc_sets_var"}`.

- [ ] **Step 1: Write the failing tests.**
  - `test_loads_minimal`: the fixture has 2 valid entries and loads with `catalogue_version == 1`.
  - `test_rejects_unknown_check_type`: raises `CatalogueError`, and the message contains the id.
  - `test_rejects_missing_es_text`: an entry with `title.en` but no `title.es` raises.
  - `test_rejects_bad_severity`.
  - `test_applies_filters`:
    - An entry with `applies_if={"account_types":["personal"]}` returns False for profile `account_types=["team"]` and True for `["team","personal"]`.
    - `applies_if={"role":["org_admin"]}` and `applies_if={"machine":["shared_server"]}` work the same way.
    - `platforms=["darwin","linux"]` gives False for `"win32"`.
    - `applies_if={"data_class":["RESTRICTED"]}` gives True only when `data_class="RESTRICTED"`.
- [ ] **Step 2: Run** `cd tools/Tutela && python3 -m unittest discover -s test -v`. Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** `catalogue.py`. Validate the required keys from spec §5.2 (`id, version, severity, title, sources, kind, scope, explain, risk`; `check` when kind=`auto`; `recheck_days` int or null when kind=`manual`), the enum values from Global Constraints, and that `title`, `explain` and `risk` each have both `en` and `es`. `applies_if` keys are `account_types` (any overlap), `role` and `machine` (membership).
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: scaffold Tutela plugin and catalogue loader`.

### Task 2: Effective settings

**Files:**
- Create: `scripts/tutela/settings.py`
- Test: `test/test_settings.py`, with fixtures built in `tempfile.TemporaryDirectory` (fake HOME, project and managed dir)

**Interfaces:**
- Produces:
  - `find_project_root(cwd: Path) -> Path`: the nearest parent that contains `.git`, else `cwd`.
  - `load_effective_settings(home: Path, project: Path, managed_dir: Path) -> tuple[dict, list[str]]`: the merged settings plus a list of read problems (`"could not read <path>: <reason>"`).
  - `get_path(settings: dict, dotted: str, default=None)`, for example `get_path(s, "sandbox.filesystem.denyRead", [])`.

- [ ] **Step 1: Write the failing tests.**
  - `test_precedence`: user sets `cleanupPeriodDays=30` and managed sets `7`, so the merged value is 7. A local scope value beats project and user.
  - `test_deny_union`: user deny `["Read(~/.ssh/**)"]` plus local deny `["Read(**/.env)"]` merge to both.
  - `test_env_merge_per_var`.
  - `test_managed_dropins_alphabetical`: `managed-settings.d/10-a.json` then `20-b.json`, and b wins.
  - `test_malformed_json_reported`: invalid JSON in the local scope returns one problem string, with no exception.
  - `test_project_root_git`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.** Deep-merge dicts so higher scopes win, but union and de-duplicate (keeping order) the lists at `permissions.deny`, `permissions.ask`, `sandbox.filesystem.denyRead`, `sandbox.filesystem.allowRead` and `sandbox.excludedCommands`. Read `managed_dir` only if it exists.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: merge Claude Code settings scopes`.

### Task 3: Check types

**Files:**
- Create: `scripts/tutela/checks.py`
- Test: `test/test_checks.py`

**Interfaces:**
- Consumes: `get_path` from Task 2 and `CHECK_TYPES` from Task 1.
- Produces:
  - `@dataclass Ctx(home: Path, project: Path, platform: str, env: dict, settings: dict, profile: dict, today: date)`.
  - `run_check(check: dict, ctx: Ctx) -> tuple[bool, str]`, which returns (passed, detail).

The check shapes are:
- `env_set {var}`: true if the var is non-empty in `settings.env` OR `ctx.env`.
- `setting_equals {path, value}`.
- `setting_max {path, max | max_from_profile}`. `max_from_profile` is a profile key such as `"cleanup_days"`. A missing setting counts as the Claude Code default given in `default`.
- `not_setting {path, value}`.
- `list_contains {path, items | items_from_profile, match: "all"|"any"}`. Paths are normalised with `expanduser` + `resolve` before comparing.
- `file_exists {path}`.
- `file_age_max {path, days | days_from_profile}`: a missing file passes.
- `file_contains {path, text}`: `path` may start with `{project}` or `{home}`.
- `claude_md_data_class {}`: passes if `{project}/CLAUDE.md` has the heading `## AI use and confidentiality` followed by a `Data class: Open|RESTRICTED|Deployed service` line.
- `rc_sets_var {var}`: searches `~/.zshrc`, `~/.bashrc` and `~/.bash_profile` for `var=` or `export var=`.

- [ ] **Step 1: Write the failing tests.** Write one pass test and one fail test per check type. Also:
  - `test_paths_normalised`: `denyRead` `"~/Documents/"` matches the profile-derived item `"/<home>/Documents"` (Review Focus).
  - `test_setting_max_default`: with no `cleanupPeriodDays` and `default=30` against max 7, the check fails, and the detail says `30 (default)`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement** a dispatch dict keyed by check type. The detail string is short English and is used only in JSON output, not shown to users directly.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: implement Tutela check types`.

### Task 4: Profile and state (GDPR rules)

**Files:**
- Create: `scripts/tutela/state.py`
- Test: `test/test_state.py`

**Interfaces:**
- Produces:
  - `state_path(env: dict, home: Path) -> Path`: `$CLAUDE_PLUGIN_DATA/state.json` if that var is set, else `~/.tutela/state.json`.
  - `DEFAULT_PROFILE: dict` = `{"language":"en","account_types":["team"],"role":"member","machine":"laptop","work_dirs":[],"interval_days":7,"cleanup_days":7}`.
  - `load_state(path) -> dict`: returns `{"profile": dict | None, "answers": {id: {"value","date","version"}}, "last_run": iso | None, "last_nag": iso | None}`.
  - `save_state(path, state)`.
  - `record_answer(state, entry_id, value, version, today)`.
  - `manual_status(entry, state, today) -> str`.
  - `prune(state, catalogue, today)`.
  - `forget(path) -> bool`.
  - `PROFILE_KEYS: frozenset`.

- [ ] **Step 1: Write the failing tests.**
  - `test_file_mode_600`: after `save_state`, `stat.S_IMODE(mode) == 0o600`.
  - `test_manual_status`:
    - no answer → `due`
    - `yes`, 10 days old, `recheck_days=180` → `pass`
    - `yes`, 200 days old → `due`
    - `no` → `fail`
    - `na` → `na`
    - `yes` with stored version 1 and entry version 2 → `due`
  - `test_prune_drops_old`: an answer older than 2 × `recheck_days` is removed.
  - `test_corrupt_state_backed_up`: invalid JSON is renamed to `state.json.bak` and the result is a fresh empty state (Review Focus).
  - `test_rejects_unknown_profile_key`: `set_profile(state, {"email": "x"})` raises `ValueError`, which enforces minimisation.
  - `test_forget`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.** Write atomically: write a temp file in the same directory, `os.chmod` it to 0o600, then `os.replace`. Create the directory with mode 0o700. Add `set_profile(state, updates: dict)`, which validates keys against `PROFILE_KEYS` and value types.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: Tutela state with GDPR safeguards`.

### Task 5: Evaluation, output and CLI

**Files:**
- Create: `scripts/tutela/report.py`, `scripts/tutela_check.py`
- Test: `test/test_report.py`, `test/test_cli.py`

**Interfaces:**
- Consumes: everything above.
- Produces (the skill relies on these flags and the JSON shape):
  - `evaluate(catalogue, ctx, state, problems) -> list[Row]`, where `Row = {"id","severity","kind","scope","status","title","sources","detail"}`. Rows are sorted by `(scope order machine, project, org, practice, then id)`. Read problems become `info` rows.
  - `hook_summary(rows, lang) -> str | None`.
  - `format_table(rows, lang) -> str`.
  - CLI `python3 scripts/tutela_check.py` with:
    - `--report` (default)
    - `--format text|json`. JSON is `{"version","catalogue_version","profile_exists",…,"rows":[…]}`.
    - `--hook`
    - `--record ID=yes|no|na` (repeatable)
    - `--configure KEY=VALUE` (repeatable; lists are comma-separated)
    - `--show-state`, `--forget`, `--dry_run`, `--version`
    - `--catalogue PATH` (default: `../catalogue/requirements.json` next to the script)
    - `--home PATH`, `--cwd PATH` (both used by tests)

- [ ] **Step 1: Write the failing tests.**
  - `test_hook_silent_when_ok`: all required items pass, so there is no output and exit code 0.
  - `test_hook_throttled`: `last_run` was 2 days ago with `interval_days=7`, so no output even when an item fails.
  - `test_hook_reports_required_only`: one failing `recommended` item gives no output. One failing `required` item gives at most 6 lines naming the item and `/tutela audit`.
  - `test_hook_no_profile_nag_once_per_day` (Review Focus).
  - `test_hook_exit_zero_on_crash`: a missing catalogue path still exits 0 under `--hook`, while `--report` exits 1.
  - `test_record_and_report_json`.
  - `test_language_es`: the Spanish title appears in the table.
  - `test_dry_run_prints_paths_no_write`.
  - `test_hook_runtime`: under 300 ms on the full shipped catalogue. Skip until Task 6 lands, using `unittest.skipUnless(catalogue exists)`.
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `--hook` wraps everything in `try/except Exception` and returns 0.
  - When `--hook` has something to say, it prints `{"systemMessage": "<summary>"}` as JSON to stdout, so the user sees it. Before implementing, verify this hook output field against the current Claude Code hooks docs, and adapt if the field name differs.
  - `--report` in text mode prints a framed quote using the blueprint `_print_quote` pattern, with lines `"Quis custodiet ipsos custodes?"`, `" (Who will guard the guards themselves?)"`, `"          — Juvenal, Satires VI"`. Omit the banner in `--hook` and `--format json`.
  - Follow the blueprint `_validate_inputs` pattern for `--catalogue`.
  - Update `last_run` only after a successful `--hook` evaluation.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: Tutela checker CLI and hook mode`.

### Task 6: Catalogue content (EN + ES) and sources

**Files:**
- Create: `catalogue/requirements.json`, `catalogue/sources.md`
- Test: `test/test_catalogue_integrity.py`

**Interfaces:**
- Consumes: `load_catalogue` and `CHECK_TYPES`.

- [ ] **Step 1: Write the failing test.**
  - `test_shipped_catalogue_valid`: `load_catalogue` succeeds.
  - Every `sources` code appears in `sources.md`.
  - Ids are unique.
  - Every item listed in spec §5.3 has an entry, checked against a hard-coded id list in the test:
    - `ANT-sandbox-enabled`, `ANT-sandbox-failclosed`, `ANT-sandbox-strict`, `ANT-sandbox-denyread`, `ANT-deny-credentials`
    - `ANT-env-feedback`, `ANT-env-survey`, `ANT-env-telemetry`, `ANT-env-errors`
    - `ANT-cleanup-days`, `ANT-history-age`, `ANT-no-bypass`, `ANT-managed-bypass`
    - `LAB-personal-configdir`, `LAB-claude-md-section`, `LAB-info-mcp`, `LAB-info-allow-rules`
    - `ORG-rate-chats`, `ORG-connectors`, `ORG-capabilities`, `ORG-no-dpp`, `ORG-ask-admin`
    - `PER-training-optout`, `PER-no-restricted`, `PRJ-data-class`
    - `PRA-personal-data-lawful`, `PRA-dpo-consulted`, `PRA-no-review-delegation`, `PRA-disclosure`, `PRA-ai-use-log`, `PRA-agent-checkpoints`, `PRA-verify-references`, `PRA-training`, `PRA-footprint`, `PRA-students-signed`
- [ ] **Step 2: Run the test.** Expected: FAIL.
- [ ] **Step 3: Write the catalogue.**
  - Use the spec §5.3 severities: strict mode is two entries: `ANT-sandbox-strict` (check `setting_equals`, severity `recommended`) and `ANT-sandbox-strict-restricted` (`required`, `applies_if={"data_class":["RESTRICTED"]}`). Add the latter to the test id list. `evaluate` (Task 5) reads the project data class with the same parser as `claude_md_data_class` and passes it to `applies`.
  - `explain` and `risk` are 2–4 sentences each, written from the sources (CSIC page, EU PDF v4, Anthropic docs URLs in the spec). The Spanish text is a faithful translation, not machine-literal.
  - Fixes for `shared_server` items are `{"type":"note_for_sysadmin"}`.
  - `sources.md` lists each code with its full title, URL, version or date, and the exact item it refers to.
- [ ] **Step 4: Run all tests**, including the Task 5 runtime test. Expected: PASS.
- [ ] **Step 5: Commit** `feat: bilingual Tutela requirements catalogue`.

### Task 7: Skill, hook wiring and CLAUDE.md template

**Files:**
- Create: `skills/tutela/SKILL.md`, `skills/tutela/templates/claude_md_section.en.md`, `skills/tutela/templates/claude_md_section.es.md`, `hooks/hooks.json`, `.claude-plugin/marketplace.json`

**Interfaces:**
- Consumes: the CLI flags and JSON shape from Task 5.

- [ ] **Step 1: Write `hooks/hooks.json`.** The SessionStart command is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tutela_check.py" --hook`, with a timeout of 5 s. Verify the schema against the current plugin docs; `claude plugin validate .` must pass if that command exists.
- [ ] **Step 2: Write `SKILL.md`.**
  - Frontmatter `description` with EN and ES trigger phrases: "AI compliance", "Claude confidentiality setup", "decálogo IA", "cumplimiento IA", "tutela".
  - The body defines three modes:
    - **explain:** group by theme, show what / why / source / risk in the profile language, and offer a Claude Docs handout.
    - **setup:** a first-run profile interview via AskUserQuestion (language, account types, role, machine, work folders, interval). Then for each failing `auto` item, show the exact JSON change, the target file and the risk, and apply it only through the normal Edit approval. Never set `force` and never touch managed settings; those fixes are a sysadmin note. Then ask manual items as multi-select AskUserQuestion batches of at most 4, telling the user where to verify each, and record them with `--record`. Offer to add the CLAUDE.md section from the template.
    - **audit:** run `--format json`, explain failures and due items in plain words, and offer setup.
  - It also states what is stored, shows `--show-state` and `--forget`, and says "not a legal opinion; ask your DPO".
- [ ] **Step 3: Write the template.** Use the heading `## AI use and confidentiality` (the same heading text in both languages, because the checker matches it), a `Data class:` line, and the rules: no RESTRICTED data to external services, declare substantial AI use, verify references, no peer-review delegation.
- [ ] **Step 4: Smoke-test with a fake HOME.** Run `HOME=$(mktemp -d) python3 scripts/tutela_check.py --hook`. Expected: one "run /tutela setup" line as JSON and exit code 0. Then `python3 scripts/tutela_check.py --report --home "$HOME"` should print a table.
- [ ] **Step 5: Commit** `feat: /tutela skill, SessionStart hook and CLAUDE.md template`.

### Task 8: Docs, release checks

**Files:**
- Create: `README.md` (blueprint section order; overview table = mode → command → output; data-protection section listing exactly what is stored; install via `/plugin marketplace add <github repo>`), `CHANGELOG.md` (`## [v0.1.0] — 2026-12-01`), `test/README.md` (how to run tests, what the fixtures cover)

- [ ] **Step 1: Write the docs.**
- [ ] **Step 2: Run the blueprint secret scan** (CLAUDE.md §Secure development 2). Expected: no hits. Then run the dependency audit grep. Expected: stdlib only.
- [ ] **Step 3: Run the full suite** `python3 -m unittest discover -s test -v`. Expected: all pass.
- [ ] **Step 4: Run the `biosuite-tools:blueprint-check` skill** on the repo and fix findings, apart from the documented hook-mode exemptions (spec §5.7).
- [ ] **Step 5: Commit** `docs: README, CHANGELOG, test notes for v0.1.0`.

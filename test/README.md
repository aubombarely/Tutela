# Tutela tests

Run them from the repo root:

```bash
python3 -m unittest discover -s test -v
```

Every test builds a fake HOME, project and managed-settings folder in a
temporary directory, so no real Claude settings or Tutela state are read or
written. There are no large inputs, so a data generator isn't needed.
`fixtures/catalogue_min.json` is a two-entry catalogue: one auto entry and one
manual entry.

| File | Covers |
|---|---|
| `test_catalogue.py` | loading, validation errors, `applies` filters |
| `test_settings.py` | scope precedence, list unions, managed drop-ins, malformed JSON |
| `test_checks.py` | every check type; `~`, symlink and ancestor path handling |
| `test_state.py` | `0600`/`0700` modes, corrupt-file backup, manual status, pruning, profile validation |
| `test_report.py` | evaluation statuses, sorting, hook summary (max 6 lines), en/es |
| `test_cli.py` | hook throttling, first-run reminder once a day, exit 0 on errors, record/configure/forget, runtime |
| `test_catalogue_integrity.py` | the shipped catalogue: expected ids, sources defined, how-to-verify texts |
| `test_save_report.py` | `--save-report` (0600/0700, no profile paths, en/es), `--forget` removes reports, sources.md loader, Team-plan ORG texts |
| `test_plugin_files.py` | hook wiring, marketplace/manifest names, skill, templates, fresh-HOME smoke test |

Expected result: all tests pass.

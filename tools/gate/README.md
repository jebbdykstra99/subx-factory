# SubX Mechanical CI Gate Pack (`tools/gate/` v1.0.0)

Deterministic mechanical checks implementing rules **G1–G11** from `/workspace/research/poteto-setup-1229/EVAL.md` section 4.

## Run Modes

- **Pre-commit (staged files, fast rules):** `node tools/gate/gate.mjs --staged`
- **PR / CI (full G1–G11):** `node tools/gate/gate.mjs --pr --base origin/main`
- **Merge-result check (temp worktree merged onto `origin/main` + repo tests):** `node tools/gate/gate.mjs --merge-result --base origin/main`
- **Planted-bug selftest:** `node tools/gate/gate.mjs --selftest`

Flags: `--warn-only`, `--enforce`, `--out <path>`, `--config <path>`, `--no-tests`, `--dynamic-flaky <N>`.

## Git Hooks

Install once per clone:

```bash
bash .githooks/install.sh
```

This sets `git config core.hooksPath .githooks`, enabling `pre-commit` (fast rules on staged files) and `pre-push` (full gate + merge-result check against `origin/main`).

## Evidence (`gate-report.json`)

Every run writes `gate-report.json` (containing `gate_version`, `head`, `base_main`, `merge_base`, `merge_tree`, optional `merge_tests`, and per-rule `pass|warn|fail` findings) and prints a plain-text summary to stdout. Committing `gate-report.json` provides verifiable CI evidence even when GitHub Actions API reads return 403.

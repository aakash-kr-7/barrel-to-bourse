# Runbook: the one-time holdout decision run

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

This runbook executes the confirmatory decision tests on the holdout
(2024-01-01 to the analytical cutoff) exactly once, after the owner has signed
off the frozen protocol. Everything that decides the result is already fixed:
`docs/methodology_frozen.md` (hashed), the decision sections of
`config/study.yaml` (hashed) and `src/crn/stats/` + `src/crn/decision/` (hashed).
**Do not edit any of them in the run.** The commands are PowerShell.

## 1. Pre-checks (about 5 minutes; all must pass)

1. Working tree clean for the frozen paths:
   `git status --short -- src/crn/stats src/crn/decision config/study.yaml docs/methodology_frozen.md`
   must print nothing.
2. Seal signed: `build_control/holdout_seal.json` has `"status": "sealed_frozen"`
   (the owner sets this at sign-off; never set it yourself).
3. Tag present: `git tag --list protocol-frozen` prints `protocol-frozen`.
4. Code unchanged: `uv run crn verify code-hash --against-seal` prints
   "decision code matches the seal".
5. Data rebuilt and verified: `uv run crn data manifest`, `uv run crn align`,
   `uv run crn verify identity` all pass.
6. Tests green: `uv run pytest` (about 5 minutes).
7. The development phase still reproduces the frozen calibration:
   `uv run crn decision --phase development` ends with "shock gate MONITOR" and
   no "calibration differs" error (about 1 minute).

## 2. The run (about 2 minutes)

```powershell
$env:CRN_UNSEAL = "I_HAVE_H2_SIGNOFF"
$env:CRN_ACTIVE_PASS_LOG = "<the holdout run's pass log file name>"
uv run crn decision --phase holdout
```

The loader checks, in order: code hash vs seal, decision-config hash vs seal,
seal status, `methodology_frozen.md` hash, the `protocol-frozen` tag and the
environment variable. On success the guard appends ONE unseal event (time,
commit, user) to `holdout_seal.json` and to the active pass log.

## 3. Expected outputs

* `build/results/decision/holdout/`: `shock_study.json`, `hedge.json`,
  `downside_model.json`, `replay.json`, `calibration.json` (its `problems` list
  must be empty) and `local/` (row-level episode and replay tables, git-ignored).
* `build/facts/staging/P07.json` with `decision.holdout.*` facts, including:
  `decision.holdout.shock_rd.n500.primary` (pp, with CI),
  `decision.holdout.shock_episodes.n500.primary`,
  `decision.holdout.gate_code.n500.primary` (0 NO-ACTION, 1 MONITOR, 2 REVIEW, 3 ACT),
  `decision.holdout.hedge_cvar_c_minus_s.n500_tri.base` (with CI),
  `decision.holdout.hedge_var_reduction.n500_tri.b_vs_u`,
  `decision.holdout.downside_bss_vs_vol.n500.holdout` (with CI),
  `decision.holdout.replay_start.primary.episode`.
* Then: `uv run crn facts merge`, and once the analysis layer has registered its
  facts, `uv run python -c "from crn.decision import headline; print(headline.run())"`
  prints the headline branch, the action key and the fact IDs that fill it.
  The owner signs the headline off at H3.

## 4. What a problem is, and what to do

| Situation | Class | Action |
|---|---|---|
| A crash, a missing file, a wrong path, a dependency error before any holdout data is read | engineering bug | Fix outside the frozen paths if possible; if a frozen file must change, STOP (that is a protocol change). |
| `calibration differs from study.yaml` | data drift | STOP. The development data changed since the freeze (new vintage or rebuild difference). Report; do not edit study.yaml. |
| `decision code changed since freeze` or `decision sections of study.yaml changed` | protocol breach | STOP. Restore the frozen files from the `protocol-frozen` tag; never re-freeze to make the check pass. |
| The seal refuses (status, hash, tag or variable) | missing sign-off | STOP and ask the owner. |
| The run completes but the gate is MONITOR or NO-ACTION, the hedge test is not supported, or the model shows no incremental skill | **a result, not a bug** | Report it. Do not tune, re-run with other settings or switch triggers. The power analysis expected this (MDE about 22 pp). |
| An error AFTER holdout data was read (the unseal event exists) | engineering bug after unseal | Fix the minimum outside the decision logic, record a Change Record and an AI-error entry, re-run once, and report both runs. Any change to decision logic after unseal invalidates the confirmatory label. |

## 5. Afterwards

Record in the pass log: the unseal event, the exact commands, the console
output, the fact IDs, the gate outcome with its six conditions, the hedge and
downside verdicts, and the replay episode. Do not change
`docs/methodology_frozen.md`, the seal hash fields or the tag.

# Paper #1 — Code

Code for: **"Episodic Failure Memory Does Not Help Text-to-SQL Agents:
An Attempt-Matched, Corrected-Label Evaluation on BIRD"** (Mogana Kumaran
Sivaraman, PVLDB revision, 2026-11-23).
This repository is the public release package: the code in this directory,
and the manuscript (`paper/`), protocol (`protocol/`), traces (`traces/`),
results (`results/`), and datasets (`data/`) alongside it. (An earlier
version of this file described a code-only companion repository; that
repository is superseded by this release package.)

## Files

**Experiment harness**
- `pilot_lib.py` — model backends (OpenAI / OpenRouter / Ollama), budget
  ledger with hard cap, read-only SQL execution, embeddings, and the
  `EpisodeStore` that enforces the paper's no-gold memory-acquisition policy
  (§3.4) in code.
- `pilot.py` — the base agent and arms A0–A4 (§3.3): no memory, fingerprinted
  memory, generic memory, generate-and-select, stale memory; drift and
  undrifted-control modes; `--no-verifier` ablation mode (§5.6); and the
  Amendment A15 `--transplant` mode (arm A1-T: verifier off, episode store
  transplanted from the verifier-on Session-1 journals, §5.6).

**Substrate construction**
- `build_manifest.py` — task manifest with label status (L1–L4, §3.1).
- `build_splits.py` — the repeated-failure split (§3.2).
- `build_drift.py`, `build_drift_lib.py`, `fix_drift_silent.py` — the drift
  split: 60 execution-verified drifted database variants, 55% silent (§3.2).

**Dry runs (taxonomy + base rates)**
- `dry_run.py` (local Qwen2.5-Coder-3B), `dry_run_frontier.py` (GPT-5),
  `dry_run_mini.py` (GPT-5 mini), `dry_run_or.py` (Qwen2.5-Coder-32B via
  OpenRouter) — the four dry runs behind the frozen failure taxonomy (§3.5).

**Analysis (every number in the paper)**
- `power_analysis.py` — simulation-based power analysis (§4).
- `analysis_stage1.py` — Stage 1: A0 vs A1, repeated split (§5.1).
- `analysis_stage2.py` — Stage 2: A3 (§5.2), A2 (§5.3), drift (§5.4).
- `analysis_rep.py` — open-model replication (§5.5).
- `analysis_a14.py` — Amendment A14: paired drift control (§5.4) and verifier
  ablation (§5.6).
- `analysis_a15.py` — Amendment A15: store-transplant verifier ablation (§5.6).
- `analysis_a16_sqlonly_repeated.py` — Amendment A16: rescoring of the stored traces against Jin et al.'s SQL-only corrected labels (§5.1–§5.7); results in `results/a16_sqlonly_results.json`.
- `analysis_a16_drift.py` — Amendment A16: drift contrasts under the SQL-only basis and excluding the 9 defective drift tasks (clean-51), with V1–V3 validation gates against the published A6 cells (§5.4). The as-written 15-second prediction limit does not reproduce A6's published levels on this machine (see `results/a16_fix_memo.md`); use `analysis_a16_drift_p90.py` instead.
- `analysis_a16_drift_p90.py` — Amendment A16: the drift analysis as run for the paper, with predictions scored at a 90-second limit (the same long limit A6 allowed golds). All 19 V2/V3 gates pass; results in `results/a16_analysis_drift.json` (copy: `a16_drift_results.json`), SQL-only adjusted golds in `data/a16_drift_adjusted_sqlonly_golds.jsonl`.
- `mvr_analysis5_changed_gold.py` — PVLDB revision: changed-gold accounting
  and changed-gold-only sensitivity contrasts (§3.1, §5.1, §5.2, §5.5).
- `mvr_analysis6_rescore.py` — PVLDB revision: drift-adjusted corrected-gold
  re-scoring of the stored drift trajectories (§5.4); supersedes the
  unadjusted corrected-label drift view in `analysis_a14.py`.
- `analysis_b02_subset.py` — post-hoc re-analysis (2026-11-24) of the stored
  Stage 2 traces: original-label contrasts restricted to the 49-task
  corrected subset (§5.2); outputs in `results/b02_subset_results.json`,
  memo in `results/b02_subset_memo.md`.
- `fanout_crosscheck.py`, `fanout_split.py` — post-hoc cross-check
  (2026-11-24) of the 49-task corrected subset against Mahran's
  BIRD-FanOut lists: the §5.2 label flip is not a fan-out artefact
  (§5.2); outputs in `results/fanout_crosscheck_results.json` and
  `results/fanout_split_results.json`, memo in
  `results/fanout_crosscheck_memo.md`.
- `analysis_move2_perclass.py` — post-hoc per-failure-class analysis
  (2026-11-24) of the stored repeated-split traces: A1−A0 split by the
  paired Session-1 failure's class (human coding-pass labels where
  available); outputs in `results/move2_perclass_results.json`, memo in
  `results/move2_perclass_memo.md`. Analysis record only; not reported
  in the paper.
- `analysis_fixes.py` — offline analyses: pass^k (§5.7), fingerprint retrieval
  rates (§5.3), drift-arm acquisition counts.
- `analysis_jin_full_diff.py` — post-A16 verification: full-file diff of Jin
  et al.'s FULL vs SQL-only corrections over all 498 tasks (§3.1 counts:
  184 SQL-only-differing, 220 FULL-differing); output in
  `results/jin_full_diff_results.json`.
- `analysis_narrative_numbers.py` — post-A16 verification of three narrative
  figures from the stored traces: per-stratum intervals (§5.1), verifier-off
  retrieval counts (§5.6), and the discarded replication run's zero-attempt
  share (§5.5); output in `results/narrative_numbers_results.json`.
- `make_figure2.py` — Figure 1 (drift-split composition; needs
  `drift_spec.csv` beside the code).
- `make_figure2_forest_a16.py` — Figure 2 (paired-difference forest plot,
  drawn from the Amendment A16 result files).
- `make_figure1.py` — superseded pre-A16 forest-plot script, retained for
  provenance only: its embedded corrected-label values (A3−A0 0.0,
  A1−A0 −1.0) are withdrawn under Amendment A16. Do not use it to
  reproduce the current figures.

**Amendment A17 (2026-11-30): independent audit disclosures and Path B**
- `pathb_blocks.py` — builds the injected blocks for the oracle (A5) and
  footprint-matched placebo (A6) arms; output `data/pathb_blocks.jsonl`, whose
  sha256 is frozen in A17 before any run.
- `pilot.py --pathb` / `pilot_lib.call_openai_direct` — Path B harness mode:
  arms A0c/A5/A6, repeated split, Session 2 only, verifier on, no acquisition
  or retrieval; direct OpenAI caller sending the main study's request body,
  key read from `OPENAI_API_KEY`, own ledger capped at $8.
- `analysis_pathb.py` — the A17 pre-registered analysis (§5.8); output
  `results/pathb_results.json`.
- `analysis_a17_exec.py` — execution-only re-analyses (no model calls):
  verifier-reject episode transitions, episode precision on SQL-only golds,
  independent SQL-only rescoring of all corrected-label contrasts and the
  label difference-in-differences, the official-BIRD-evaluator rescoring, and
  q356 timing; output `results/a17_exec_results.json`.
- Known defect, annotated in `pilot_lib.py` and left unchanged so stored
  traces remain interpretable: verifier-reject episodes are labelled class F6
  with the rejection sentence as their error signature, and schema version is
  the constant "v1" (see A17(a)2).
- Not regenerable from this release: `build_drift.py` needs `manifest_v1.csv`
  (not included) and writes `drift_spec.csv` in place; the main-study A3
  traces came from the pre-A10 `run_task_a3`, which `pilot.py` no longer
  contains.

All paired contrasts use per-task run-mean pass@1 with task-level bootstrap
95% CIs (10,000 resamples, seed 20261122).

## Layout, inputs, dependencies

Paths are portable: every script resolves its project root as the directory
containing the code (`Path(__file__).parent`), and the scripts expect their
inputs and outputs in that same directory (the study layout). In this
release package the artefacts are stored at the repository root instead:
the run traces (`traces_*.jsonl`) and episode journals under `traces/`, the
splits (`splits_repeated.csv`), `manifest_v2.csv` and `drift_spec.csv` under
`data/`, and the analysis outputs under `results/` — copy or symlink them
beside the code to re-run an analysis. The builders and dry runs additionally
expect `datasets/` beside the code (BIRD Dev and the Jin et al.
corrected-label repo) and `manifest_v1.csv`; the pilot harness (`pilot_lib.py`)
also expects `datasets/` beside the code. The BIRD benchmark and the Jin
et al. correction files are third-party and are **not** redistributed in
this repository (see `data/README-data.md` for what is included and how to
obtain the rest). The manuscript, protocol and reports are in this package,
under `paper/`, `protocol/` and `results/`.

Dependencies: Python 3 standard library plus `matplotlib` (figures only).
Model access is not via an SDK: the OpenAI and OpenRouter backends shell out
to connector helper scripts — set `OPENAI_HELPER` / `OPENROUTER_HELPER` to
their paths (defaults preserve the original study machine's locations); the
local backend expects an Ollama server on localhost. API credentials are held
by those helpers, never by this code.

Note: the code was patched for path portability after the study ran
(2026-11-23, with the author's approval); the patch changed no logic.
The paper's current figures are produced by `make_figure2.py` (Figure 1)
and `make_figure2_forest_a16.py` (Figure 2); the older `make_figure1.py`
embeds pre-A16 values and no longer reproduces any figure in the paper.

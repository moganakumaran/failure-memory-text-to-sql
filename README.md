# Episodic Failure Memory Does Not Help Text-to-SQL Agents

**An Attempt-Matched, Corrected-Label Evaluation on BIRD**

Mogana Kumaran Sivaraman — Independent Researcher, San Francisco, CA, USA

Status: revised manuscript prepared for PVLDB submission (VLDB 2027, Experiment, Analysis & Benchmark track); an earlier version was prepared for arXiv (cs.DB). This repository is the public reproducibility package for the paper: frozen protocol, harness and analysis code, task splits, full run traces, and results.

## What the paper shows

Episodic memory of past failures is widely assumed to help LLM agents. We test that assumption for Text-to-SQL agents under the conditions the claim requires: a protocol frozen before any run, paired comparisons under an attempt-matched protocol with complete token accounting, and scoring against both original BIRD labels and independently audited corrected labels (Jin et al.). The memory tested is similarity-retrieved raw episodic traces of the agent's own execution-verified, self-accepted repairs, in two variants of one retrieval design (a failure-fingerprint path, which fired in only 9 of 400 Session-2 trajectories, alongside generic embedding retrieval). The similarity backend (an embedding model, with a hashed term-frequency fallback) was not logged per run (§7 of the paper).

Headline results (paired pass@1, 4 runs per task per arm; original-label contrasts on the 97 primary tasks, corrected-label contrasts on the 49-task corrected subset):

| Contrast | Original labels (97 tasks) | Corrected labels (49 tasks; SQL-only, Amendment A16) |
|---|---|---|
| Episodic memory, fingerprint variant (A1) − no memory (A0) | −1.8 pts (95% CI −5.7…+2.1) | −0.5 pts (−5.6…+4.6) |
| Episodic memory, generic variant (A2) − A0 | −4.6 pts (−9.5…0.0) | −4.1 pts (−10.2…+1.5) |
| Generate-and-select (A3) − A0 | +9.8 pts (+4.1…+16.0) | +8.2 pts (−1.0…+18.4), not significant |
| Replication on Qwen2.5-Coder-32B: A1 − A0 | exactly 0.0 pts (−4.6…+4.6) | +3.6 pts (0.0…+8.7) |
| Paired drift effect (same tasks, A0; 51 valid drift tasks, primary) | −11.3 pts (−19.6…−3.9), significant | −7.4 pts (−17.7…+2.5), drift-adjusted SQL-only golds; all 60 tasks: −8.3 / −5.8 pts |
| Stale (frozen) memory under silent drift: A4 − A0 (24 clean silent tasks) | exactly 0.0 pts (−6.3…+5.2) | +1.0 pts (−5.2…+7.3), drift-adjusted; all 33 silent tasks: 0.0 / +0.8 pts |
| Store-transplant ablation (A15): A1-T − A0, verifier off, full store | −2.3 pts (−6.4…+1.6) | +1.5 pts (−5.1…+8.2) |

Memory acquisition was healthy (100 episodes from 177 observed failures, rate 0.565), so the null is not an empty-store artifact. A verifier ablation further shows the base agent's self-verifier is a net harm (−8.5 to −9.8 points) and that the memory null persists without it — including, per Amendment A15, when the verifier-off agent is given a full transplanted store (23–28 episodes per run), so store size was not the binding constraint.

**Correction (PVLDB revision, 2026-11-23):** an earlier version of this package reported the corrected-label paired drift effect as −15.4 points. That figure was a scoring artifact: it executed Jin et al.'s corrected SQL — written against the original schemas — unadjusted on the drifted databases, where it fails to execute at all on 22 of 23 rename tasks, making corrected passes mechanically false. Re-scored with drift-adjusted corrected golds (`data/mvr_drift_adjusted_corrected_golds.jsonl`; `results/mvr_analysis6_drift_rescoring.md`), the corrected drift effect is −8.3 points, identical to the original-label effect. The −15.4 figure survives in the revised paper only as the explicitly repudiated artifact.

**Correction (Amendment A16, 2026-11-24):** the corrected labels used in this package were re-derived as SQL-only corrections. An earlier version imported Jin et al.'s full corrections file, which also revises the questions and evidence, while the agents were prompted with the original inputs — so 8 of the 49 corrected-label golds differed from the SQL-only corrections. The corrected-label headline changes accordingly: A3 − A0 on the 49 tasks is +8.2 points (not exactly 0.0), and the corrected-label A1 − A0 is −0.5 points (not −1.0). The same amendment discloses that generate-and-select (A3) bypasses the self-verifier the other arms use (verifier-matched contrast: +1.3 points on original labels, +1.5 on corrected labels) and that 9 of the 60 drift tasks are defective and are excluded from the primary drift analysis. See `results/a16_fix_memo.md` and the paper's §3.1, §3.3, §5.2, and §5.4.

**Amendment A17 (2026-11-30): independent audit and pre-registered oracle/placebo arms.** A read-only audit of this package found that the acquisition code labels every verifier-rejection episode as failure class F6, with the rejection sentence as its error signature. As a result the fingerprint fast path could match only execution-error episodes (15 of 100), and the staleness flag (schema version is a constant "v1") never fired. The arm called "fingerprinted" is therefore effectively similarity retrieval. The audit also found: the split was built by gold-SQL structural similarity rather than by observed failure class as the frozen protocol specified; Session-1 tasks retrieve within Session 1; A2 built its own store; and the stale-memory arm's store consists of the same 60 drift questions' pre-drift repairs. Re-executing the stored SQL showed that in 21 of the 85 verifier-rejection episodes, the rejected first attempt was correct and the stored "fix" was not (the reverse occurred in 4).

Two arms were then pre-registered (design, blocks hash and analysis frozen in A17 before any run) and run against a concurrent no-memory control (A0c; 1,200 trajectories, $4.25):

| Contrast (97 tasks, original labels) | Paired pass@1 difference |
|---|---|
| A5 oracle (paired task's gold SQL injected) − A0c | +2.6 pts (−0.8…+6.4) |
| A6 placebo (irrelevant episodes, count matched to A1) − A0c | +2.1 pts (−0.8…+5.2) |
| A0c − A0 (stored, 2026-11-22): drift check | +0.5 pts (−3.1…+4.1) |
| A1 (stored) − A6, non-concurrent | −4.4 pts (−7.7…−1.3; database-cluster −8.8…0.0) |

So even correct, relevant content in this channel did not detectably help on these pairs. Results: `results/pathb_results.json` and `results/a17_exec_results.json`; code: `code/pathb_blocks.py`, `code/analysis_pathb.py`, `code/analysis_a17_exec.py`, `code/make_figures_a17.py`.

## Repository layout

- `paper/` — the revised manuscript (PVLDB format: `manuscript-pvldb.pdf`, LaTeX source `manuscript-pvldb.tex` + `refs.bib`) and figures. The pre-revision arXiv manuscripts were removed in the revision sync; they remain in this repository's git history.
- `protocol/` — the frozen pilot protocol v2 with dated amendments A1–A17, the substrate specification (task selection and corrected-label policy), and the power analysis that set the split sizes and the +12-point GO margin.
- `code/` — the experiment harness (`pilot.py`, `pilot_lib.py`), split/drift builders, dry runs, analysis scripts (including the A15 transplant run and the revision re-scoring scripts), and figure scripts. `code/README-code.md` maps each file to the paper section it supports.
- `data/` — the frozen task splits (`splits_repeated.csv`, `drift_spec.csv`), the task manifest (`manifest_v2.csv`), and the drift-adjusted corrected golds used for the revision's corrected-label drift scoring (`mvr_drift_adjusted_corrected_golds.jsonl`). The BIRD benchmark itself is **not** redistributed; see `data/README-data.md` for how to obtain BIRD and the corrected labels.
- `traces/` — the complete run record: per-trajectory traces and episode journals for the main study, the open-model replication, the drift split, the verifier ablation, and the A15 store-transplant ablation.
- `results/` — machine-readable analysis outputs (paired pass@1 with bootstrap intervals, pass^k, ablation and drift contrasts), the study reports they were drawn from, and the PVLDB revision analyses (changed-gold accounting, drift-adjusted re-scoring, A15 transplant results, the B-02 subset re-analysis of §5.2, the BIRD-FanOut cross-check of §5.2, the per-failure-class memory analysis (move 2; analysis record only, not reported in the paper), revision notes).

## Reproducing the analysis

The analysis scripts run offline against the released traces and results JSONs (Python 3, standard library; `matplotlib` only for the figure scripts):

```
python3 code/analysis_stage1.py   # Stage 1: A0 vs A1, repeated split
python3 code/analysis_stage2.py   # Stage 2: A2, A3, drift
python3 code/analysis_rep.py      # Open-model replication
python3 code/analysis_a14.py      # Paired drift control + verifier ablation
python3 code/analysis_a15.py      # A15 store-transplant ablation (§5.6)
python3 code/mvr_analysis5_changed_gold.py  # Revision: changed-gold accounting (§3.1, §5.1–5.2)
python3 code/mvr_analysis6_rescore.py       # Revision: drift-adjusted corrected re-scoring (§5.4)
```

Re-running the experiments themselves requires API access to the pinned models (gpt-5-mini-2025-08-07 via OpenAI; Qwen2.5-Coder-32B-Instruct via OpenRouter) and the BIRD databases, rebuilt with `code/build_splits.py` and `code/build_drift.py`. All runs were executed under pre-set budget caps recorded in the protocol amendments.

## License

Code is released under the MIT License (see `LICENSE`). Paper text, protocol documents, and figures are © the author, released for scholarly use with attribution. Third-party data (BIRD; Jin et al.'s corrected labels, CC-BY-SA-4.0) remain under their original licenses and are not redistributed here.

## Citation

```bibtex
@article{sivaraman2026failurememory,
  title   = {Episodic Failure Memory Does Not Help Text-to-SQL Agents:
             An Attempt-Matched, Corrected-Label Evaluation on BIRD},
  author  = {Sivaraman, Mogana Kumaran},
  journal = {arXiv preprint},
  year    = {2026},
  note    = {arXiv ID to be inserted on announcement}
}
```

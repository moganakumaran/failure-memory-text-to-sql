# Amendment A16 — Fix Programme Phase 1 Memo (2026-11-24, DRAFT)

Fix programme following the verified external-feedback adjudication
(`files/External Feedback Review - Verified Adjudication - 2026-11-24.md`).
All numbers below are rescoring/re-analysis of STORED traces. No model calls.

## G4 resolution — SQL-only A3−A0 on the 49: +8.2, not +6.1 (RESOLVED)

`a16_sqlonly_results.json` records `G4_sqlonly_A3-A0_vs_adjudication: false`.
Its `contrasts_sqlonly_49` gives mini A3−A0 = **+8.2 points [−1.0, +18.4]**
(diff +0.0816, CI [−0.0102, +0.1837]); the adjudication reported
**+6.1 [−2.0, +15.3]** (diff +0.0612). The gap is exactly 4 of 196 A3
run-units (one task × 4 runs; A0 identical in both computations at 0.5867,
A1−A0 −0.51 and input-identical A3−A0 +3.12 both match the adjudication).

### Identifying the 4 run-units

The two computations agree on every task except one of the five exposed
tasks on which the rerun scores A3 pass = 1.0 under SQL-only golds
(q92, q356, q557, q1155, q1243; the other three exposed tasks score 0.0
for A3 in both computations). A targeted diagnostic (`/tmp/diag_g4b.py`,
re-executing each candidate task's SQL-only gold and all four stored A3
predictions under both `pilot_lib.exec_sql` (10 s, stock cache) and an
enlarged executor (15 s, 64 MB cache, temp_store=MEMORY)) found the
flip task: **q356 (card_games)**.

- Under load (diagnostic run while the drift rescoring job was running),
  q356's SQL-only gold AND all four A3 predictions return
  `OperationalError: interrupted` under BOTH executors. The other four
  candidate tasks execute cleanly under both executors in the same run.
- On an idle machine the same queries take ~0.08–0.10 s of CPU
  (gold `SELECT COUNT(*) FROM cards WHERE power = '*'`; A3 predictions
  `COUNT(*) ... WHERE power = '*'` / `TRIM(power) = '*'`).
- A0's q356 pass is 0.0 under SQL-only golds in every computation, so a
  q356 execution failure is invisible on A0 and flips only A3 (1.0 → 0.0
  on all four runs) — exactly the observed pattern (A0 level identical,
  A3 level 0.648 → 0.668).

### Cause

A wall-clock timeout of the scorer's executor under CPU starvation on
this shared VM, not a property of the queries or the data. `exec_sql`
interrupts via a progress handler on wall-clock time
(`time.time() > deadline`); when the process is descheduled for longer
than the limit, a ~0.1 s query is interrupted. The adjudication's
original run executed while several adjudication workers ran in
parallel (high load); the A16 run, the adjudication script's own rerun,
and an independent diagnostic all reproduce +8.2 with the harness
executor. The stored run-time flags corroborate this: at run time the
harness scored A3 q356 pass_original=True on all four runs and
pass_corrected(FULL)=False — executions completed normally then.

### The docstring's executor story is wrong

`analysis_a16_sqlonly_repeated.py`'s docstring claims an enlarged
executor (15 s, 64 MB cache) "was tried first and moved exactly 4 A3
run-units ... giving A3-A0 = +8.2 instead of +6.1", implying the harness
executor yields +6.1. That is contradicted on both halves:
(i) the script as written uses `pilot_lib.exec_sql` throughout and its
saved output IS +8.2; three independent harness-executor computations
give +8.2; (ii) the enlarged executor does NOT rescue q356 under load —
in the diagnostic it returned `interrupted` on the same queries (a 15 s
limit cannot help a query that needs 0.1 s of CPU but >10 s of
wall-clock under starvation). The docstring's attribution is therefore
retracted; the file's docstring should be corrected when the script is
next edited.

### Canonical value

**+8.2 points [−1.0, +18.4] for SQL-only A3−A0 on the 49** — the value
the harness executor reproduces whenever executions complete, which is
the paper's own scoring rule (§4: predictions and golds executed under
a 10-second limit; the queries take ~0.1 s). The +6.1 is a
measurement-environment artifact (one task's executions interrupted by
the wall-clock deadline under load) and is not used in any manuscript
text. Sensitivity note for the paper: the SQL-only A3−A0 contrast turns
on a single task (q356) whose executions are timeout-prone under load;
the contrast's interval already spans zero, and this fragility is an
additional reason not to over-read it.

## Drift — V2/V3 gate failure at the 15 s prediction limit (DIAGNOSED; rerun in progress)

`analysis_a16_drift.py` (15 s prediction limit, 20 s gold + 90 s retry —
the A6 limits) aborted at its V2/V3 validation gates on 2026-11-24 and
wrote no outputs. V1 passed (re-derived FULL adjusted-gold text matches
`mvr_drift_adjusted_corrected_golds.jsonl` 60/60). The four failing gates
were all FULL-basis "corrected_new" contrasts on the 60: paired drift
effect −12.5 [−22.08, −3.33] vs published −8.3 [−17.5, +0.4]; A1−A0
−4.17 vs −4.58; A4−A0 −0.83 vs −1.25; A4−A1 +3.33 with CI upper
0.0875 vs 0.0917. All "old" (unadjusted) gates and original-label sanity
gates passed; all silent-subset "new" gates passed.

### diag_drift2: A6-exact mirror does not reproduce A6 on this VM

`/tmp/diag_drift2.py` (gold 20 s + 90 s retry; predictions 15 s; same
`exec_sql_fast` executor, 64 MB cache) ran on a near-idle machine
2026-11-24 ~21:00–22:05 PT and reproduced the failure:

- Drifted corrected-new levels: A0 **77/240 = 0.3208** (A6: 87/240 =
  0.3625); A1 **67/240 = 0.2792** (A6: 76/240 = 0.3167); A4 **75/240 =
  0.3125** (A6: 84/240 = 0.3500). The gap is ~10 run-units per arm, in
  the same direction for all three arms.
- Identity-op tasks agree **0/216** with stored flags — the executor and
  the gold records are correct; the gap is not a code difference.
- The gap is concentrated in slow card_games rename/recode predictions
  (q346, q347, q349, q352, q366, q371) timing out at the 15 s limit in
  nearly every run for every arm (97 slow/error predictions total).
- Gold phase: all 60 adjusted golds execute (6 needed the 90 s retry:
  q116, q346, q347, q352, q366, q371).

### Direct test: the 15 s limit binds on true passes

q346, A0 run1: the stored prediction
(`SELECT DISTINCT c.id_v2, c.artist FROM cards c JOIN legalities l ...`)
takes **27.7 s** on this VM and its result **equals the adjusted gold**
(29,936 rows; the gold itself takes 5.8 s). At the 15 s limit it is
scored as a fail; it is a true pass. A6's 15 s executions passed these
same queries on 2026-11-23 — i.e. on a faster/less-loaded machine state.
The drifted corrected-new levels are therefore **timeout-sensitive**: the
published A6 levels are the levels a 15 s limit gives on a fast machine,
not a property of the queries or the data. (Same mechanism family as G4
above — wall-clock executor limits under CPU starvation — but here the
queries are genuinely slow, ~28 s, not 0.1 s.)

### Resolution in progress: 90 s prediction limit

`analysis_a16_drift_p90.py` (a copy of the drift script with
PRED_LIMIT 15 s → 90 s — the same long limit A6 allowed golds — and the
limit recorded in its output JSON) is running as of 2026-11-24 ~22:12 PT
(`a16_drift_p90_run.log`). Its V2/V3 gates test whether the 90 s-limit
pass pattern reproduces A6's published contrasts digit-for-digit. If the
gates pass, the A6 numbers stand as the 90 s-limit truth and the 15 s
levels are reported as a sensitivity; the drift text then uses the p90
numbers. If they fail, no drift numbers go into the paper until the
remaining difference is diagnosed from per-task data.

### Drift result-changing count (computed independently of the rerun)

Original vs SQL-only golds on the ORIGINAL databases, for the 21 drift
tasks with SQL-only differing golds: **16 result-DIFFER, 5
result-EQUAL** (equal: q5, q12, q17, q25, q1036; differ: q24, q94, q197,
q198, q347, q349, q352, q371, q565, q726, q847, q1028, q1032, q1149,
q1322, q1323; no execution errors). The §3.1 sentence in both papers
now reads "...so the result-changing drift subset is 16 tasks." The
drift script recomputes this count itself; its value is a cross-check
when the rerun lands. FULL vs SQL-only golds differ on 2 of the 21
(q347, q1149).

### p90 rerun: ALL 19 V2/V3 GATES PASS (2026-11-25 ~00:06 PT)

`analysis_a16_drift_p90.py` (run 2; run 1 was killed by a VM restart at
~60 min, gold phases done, no outputs written) completed and wrote
`a16_analysis_drift.json` (+ copy `a16_drift_results.json`) and
`a16_drift_adjusted_sqlonly_golds.jsonl`. All 19 V2/V3 gates PASS —
every FULL-basis 60-task contrast (a6_stream convention) reproduces
`mvr_analysis6.json` digit-for-digit, including the paired drift effect
corrected-new −8.3 [−17.5, +0.4] and A4−A0 corrected-new −1.3
[−6.3, +3.8]. V1 also passes (60/60 adjusted-gold text match). The A6
numbers therefore stand as the 90-second-limit truth. The 15-second
levels from diag_drift2 (A0 77/240 vs A6 87/240) are a sensitivity, not
a competing estimate: at 15 s the levels are lower by ~4 points per arm
(A1 67 vs 76, A4 75 vs 84).

### Drift contrasts used in the paper (90 s limit; reseeded CIs unless noted)

Clean-51 is primary; all-60 alongside. Corrected view = SQL-only unless
noted. Point estimates are RNG-free; CIs are per-task paired bootstrap,
10,000 resamples, seed 20261122 (reseeded convention).

| Contrast | ORIG clean51 | SQL-only clean51 | ORIG all60 | SQL-only all60 |
|---|---|---|---|---|
| Paired drift effect (A0) | −11.3 [−19.6, −3.9] * | −7.4 [−17.7, +2.5] | −8.3 [−18.3, +1.7] | −5.8 [−16.7, +4.6] |
| A1−A0 (drifted) | −5.4 [−11.3, +0.5] | −5.4 [−11.3, +0.5] | −4.6 [−10.0, +0.8] | −4.6 [−9.6, +0.8] |
| A4−A0 (drifted) | −2.0 [−7.4, +3.4] | −2.0 [−7.4, +3.4] | −1.7 [−6.3, +2.9] | −1.7 [−6.7, +3.3] |
| A4−A1 (drifted) | +3.4 [−2.0, +9.3] | +3.4 [−2.9, +9.8] | +2.9 [−2.1, +7.9] | +2.9 [−2.5, +8.8] |

\* significant (excludes zero). FULL-basis clean51 drift effect:
−11.8 [−20.6, −3.9] (significant); FULL all60 −8.3 [−17.5, +0.4]
(a6_stream; reseeded gives +0.8 upper — see CI-convention note below).
Levels, clean51: undrifted A0 0.372 ORIG / 0.382 SQL-only; drifted A0
0.260 / 0.309; A1 0.206 / 0.255; A4 0.240 / 0.289. Levels, all60:
undrifted A0 0.392 / 0.408; drifted A0 0.308 / 0.350.

Silent subsets (A4 = frozen memory; A1 = live memory):
- Silent clean24 (n=24): drift effect −17.7 on all bases (ORIG
  [−32.3, −6.3]; FULL/SQL-only [−32.3, −5.2]; significant). A4−A0:
  +0.0 [−6.3, +5.2] ORIG, +1.0 [−5.2, +7.3] corrected — neutral.
  A1−A0: −5.2 [−10.4, −1.0] ORIG, −7.3 [−13.5, −2.1] corrected —
  nominally significant (reported as suggestive only).
- Silent all33 (n=33): A4−A0 +0.0 [−4.6, +4.6] ORIG (the paper's
  earlier −5.3 lower bound was A14's bootstrap stream; two independent
  computations now give −4.6), +1.5 [−3.8, +6.1] FULL (gate-validated),
  +0.8 [−4.6, +5.3] SQL-only. A1−A0 −5.3 [−10.6, −0.8] corrected
  (gate-validated).

Arm contrasts on the clean51 coincide exactly across label views (diffs
and CIs identical to 6 decimals for A1−A0 and A4−A0): the three label
views disagree only on tasks where the arms score identically.

pass^k (tau-bench C(c,k)/C(4,k)), drift A4−A0, original labels,
recomputed from stored traces with the `analysis_fixes.py` estimator
(all60 reproduces the published row: pass^1 −1.7, pass^2 −0.6, pass^4
−1.7): clean51 pass^1 −2.0 [−7.4, +3.4], pass^2 +0.0 [−6.2, +6.5],
pass^4 +0.0 [−7.8, +7.8]. The §5.7 drift row now reads clean51.

### CI-convention note (bootstrap Monte Carlo noise, ±0.4 on two bounds)

The paper's all-60 FULL-basis values are the a6_stream values validated
by the gates. The reseeded convention (used for all new numbers) differs
on two CI bounds by 0.4 points: paired drift effect corrected
[−17.5, +0.4] (a6_stream) vs [−17.5, +0.8] (reseeded); silent A4−A0
corrected [−3.8, +6.1] vs [−3.8, +6.8]. No point estimate differs, and
no significance conclusion changes. The paper prints the a6_stream
values for the published all-60 FULL cells and the reseeded values for
everything new. The unadjusted-corrected drift effect CI is likewise
[−26.7, −4.2] (gate-validated) rather than the paper's earlier
[−27.1, −4.2] (A14's stream); the −15.4 point estimate is unchanged.

### Drift result-changing count — CORRECTED to 15 (was 16 in an interim edit)

The §3.1 sentence initially filled from an exact-equality count (16
differ / 5 equal) is corrected to the paper's own comparison rule
(`pilot_lib.results_equal`, order-insensitive): **15 result-DIFFER, 6
result-EQUAL**. The difference is q1323 (same 8 rows, different order —
EQUAL under `results_equal`). The script's JSON records 12 DIFFER / 6
EQUAL / 3 execution_error; the 3 errors are q347, q352, q371, slow
card_games golds that exceed the script's 20-second gold limit but are
DIFFER when executed without a limit (verified directly: 23 vs 76 rows,
1 vs 1 rows differing, 1 vs 1 rows differing). Final §3.1 sentence in
both papers: 6 equal, result-changing drift subset 15 tasks.

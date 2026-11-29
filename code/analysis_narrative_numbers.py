#!/usr/bin/env python3
"""Recompute three narrative numbers in Paper #1 from stored traces.

Post-A16 re-audit register items (report-only audit, 2026-11-25) flagged
three narrative numbers as unsupported by any result JSON:

  ITEM 1 (S5.1)  "all intervals spanning zero" for the distance-tertile
                 strata of the Stage-1 paired A1-A0 pass@1 difference.
                 pilot_stage1_results.json records the per-stratum point
                 estimates (near -0.0379, mid +0.0078, far -0.0234) but
                 NO confidence intervals.
  ITEM 2 (S5.6)  the A14 verifier-off A1 (traces_abl_A1_*) had retrieval
                 "in only 18 of 100 Session-2 trajectories".
  ITEM 3 (S5.5)  the replication's first (discarded) A3 run
                 (traces_rep_A3_starved_*) was discarded because "36% of
                 trajectories had made zero attempts".

Estimator conventions (mirrored exactly):
  * analysis_stage1.py: paired per-task run-mean pass@1 differences
    (pass_original, phase S2), task-level bootstrap, 10,000 resamples,
    random.seed(20261122), percentile CI at sorted indices
    int(0.025*n) / int(0.975*n) (= 250 / 9750).
  * analysis_a16_sqlonly_repeated.py: same estimator, but the seed is
    RESET to 20261122 before EACH contrast's bootstrap. The headline
    stratum CIs below use this per-contrast reseeding; a sensitivity
    block also reports the CIs obtained by continuing
    analysis_stage1.py's single shared stream in its original call
    order (primary contrast, corrected subset, then near/mid/far).
  * Retrieval counting mirrors analysis_fixes.py retrieval_stats():
    a trajectory counts when its trace field `retrieved` is a non-empty
    list.
  * "Zero attempts" is the trace field n_attempts == 0; the script
    verifies it coincides with len(attempts) == 0 on every starved row.

Validation gates: Item 1 point estimates (and the published primary
diff/CI) must reproduce exactly before any new CI is trusted; the
script aborts otherwise.

Outputs: narrative_numbers_results.json. No model calls.
"""
import csv, glob, json, pathlib, random, statistics

HF = pathlib.Path(__file__).parent
SEED = 20261122
NBOOT = 10000


def boot_ci(diffs, reseed=True):
    """Project bootstrap: task-level, 10k resamples, percentile 95% CI."""
    if reseed:
        random.seed(SEED)
    m = len(diffs)
    means = []
    for _ in range(NBOOT):
        means.append(sum(diffs[random.randrange(m)] for _ in range(m)) / m)
    means.sort()
    return [round(means[int(0.025 * NBOOT)], 4), round(means[int(0.975 * NBOOT)], 4)]


def load_jsonl(pattern):
    rows = []
    for f in sorted(glob.glob(str(HF / pattern))):
        for line in open(f):
            if line.strip():
                rows.append(json.loads(line))
    return rows


R = {"estimator": ("paired per-task run-mean pass@1 differences; task-level "
                   "bootstrap 95% CI, 10,000 resamples, seed 20261122 "
                   "(reset before each contrast, per "
                   "analysis_a16_sqlonly_repeated.py)")}

# ======================================================================
# ITEM 1 — distance strata CIs (Stage 1, 97 primary tasks)
# ======================================================================
pairs = list(csv.DictReader(open(HF / "splits_repeated.csv")))
recall_qids = {int(p["session2_qid"]) for p in pairs if float(p["pair_distance"]) < 0.10}
dist_of = {int(p["session2_qid"]): float(p["pair_distance"]) for p in pairs}
assert recall_qids == {850, 1326, 1479}, recall_qids

traces1 = load_jsonl("traces_stage1_*.jsonl")


def pass1(rows, arm, phase, key="pass_original"):
    per = {}
    for t in rows:
        if t["arm"] == arm and t["phase"] == phase and t[key] is not None:
            per.setdefault(t["qid"], []).append(1.0 if t[key] else 0.0)
    return {q: sum(v) / len(v) for q, v in per.items()}


a0 = pass1(traces1, "A0", "S2")
a1 = pass1(traces1, "A1", "S2")
qs_all = sorted(set(a0) & set(a1))
primary_qs = [q for q in qs_all if q not in recall_qids]
pdiffs = [a1[q] - a0[q] for q in primary_qs]
assert len(primary_qs) == 97, len(primary_qs)

# Validation 1: primary point estimate + CI under analysis_stage1.py's
# exact stream usage (seed once at start; primary is the first boot call).
random.seed(SEED)
primary_ci_shared = boot_ci(pdiffs, reseed=False)
primary_diff = round(statistics.mean(pdiffs), 4)
published = json.load(open(HF / "pilot_stage1_results.json"))
gate_primary = (primary_diff == published["paired_diff_primary"]
                and primary_ci_shared == published["paired_diff_ci95"])
print(f"ITEM1 gate primary: diff={primary_diff} ci={primary_ci_shared} "
      f"published={published['paired_diff_primary']} {published['paired_diff_ci95']} "
      f"-> {'PASS' if gate_primary else 'FAIL'}")
assert gate_primary, "primary contrast does not reproduce; aborting"

# Corrected-subset boot (second call in analysis_stage1.py's stream) —
# consumed here only to reproduce the shared-stream position for the
# sensitivity CIs below.
l1_qs = [q for q in primary_qs
         if any(t["qid"] == q and t["pass_corrected"] is not None for t in traces1)]
a0c = pass1(traces1, "A0", "S2", "pass_corrected")
a1c = pass1(traces1, "A1", "S2", "pass_corrected")
qs_c = sorted(set(a0c) & set(a1c) & set(l1_qs))
cdiffs = [a1c[q] - a0c[q] for q in qs_c]
corr_ci_shared = boot_ci(cdiffs, reseed=False)
gate_corr = (round(statistics.mean(cdiffs), 4) == published["corrected_subset"]["paired_diff"]
             and corr_ci_shared == published["corrected_subset"]["ci95"])
print(f"ITEM1 gate corrected subset: -> {'PASS' if gate_corr else 'FAIL'}")
assert gate_corr

# Strata exactly as analysis_stage1.py defines them.
ds = sorted(dist_of[q] for q in primary_qs)
t1, t2 = ds[len(ds) // 3], ds[2 * len(ds) // 3]
strata_sel = [("near", lambda d: d <= t1), ("mid", lambda d: t1 < d <= t2),
              ("far", lambda d: d > t2)]
item1 = {"tertile_cutpoints": [t1, t2], "primary_tasks": len(primary_qs),
         "validation": {"primary_diff": primary_diff, "primary_ci95": primary_ci_shared,
                        "matches_published": gate_primary,
                        "corrected_subset_matches_published": gate_corr},
         "strata": {}}
all_reproduce = True
for name, sel in strata_sel:
    sub_qs = [q for q in primary_qs if sel(dist_of[q])]
    sub = [a1[q] - a0[q] for q in sub_qs]
    diff = round(statistics.mean(sub), 4)
    pub = published["distance_strata"][name]
    repro = (diff == pub["diff"] and len(sub) == pub["n"])
    all_reproduce &= repro
    ci_reseed = boot_ci(sub, reseed=True)          # headline (A16 convention)
    ci_shared = boot_ci(sub, reseed=False)         # sensitivity: shared stream
    item1["strata"][name] = {
        "n": len(sub), "qids": sub_qs, "diff": diff,
        "published_diff": pub["diff"], "point_estimate_reproduces": repro,
        "ci95_per_contrast_reseed": ci_reseed,
        "ci95_shared_stream_sensitivity": ci_shared,
        "spans_zero_reseed": bool(ci_reseed[0] <= 0 <= ci_reseed[1]),
        "spans_zero_shared_stream": bool(ci_shared[0] <= 0 <= ci_shared[1])}
    print(f"ITEM1 {name}: n={len(sub)} diff={diff} (published {pub['diff']}, "
          f"reproduces={repro}) CI_reseed={ci_reseed} CI_shared={ci_shared}")
assert all_reproduce, "stratum point estimates do not reproduce; CIs not trusted"
item1["all_point_estimates_reproduce"] = all_reproduce
item1["all_intervals_span_zero"] = all(
    s["spans_zero_reseed"] and s["spans_zero_shared_stream"]
    for s in item1["strata"].values())
R["item1_distance_strata"] = item1

# ======================================================================
# ITEM 2 — verifier-off A1 retrieval (traces_abl_A1_*, phase S2)
# ======================================================================
item2 = {"per_run": {}, "definition": ("trajectory counts when trace field "
                                        "'retrieved' is a non-empty list "
                                        "(analysis_fixes.py retrieval_stats)")}
tot_traj = tot_retr = 0
for f in sorted(glob.glob(str(HF / "traces_abl_A1_run*.jsonl"))):
    rows = [json.loads(l) for l in open(f) if l.strip()]
    s2 = [t for t in rows if t["phase"] == "S2"]
    assert all(t["arm"] == "A1" for t in s2)
    with_any = sum(1 for t in s2 if t["retrieved"])
    fp = sum(1 for t in s2 if any("stale" in e for e in t["retrieved"]))
    rid = s2[0]["run_id"] if s2 else pathlib.Path(f).stem
    item2["per_run"][rid] = {"file": pathlib.Path(f).name,
                             "s2_trajectories": len(s2),
                             "with_any_retrieval": with_any,
                             "with_fingerprint_hit": fp,
                             "episodes_retrieved_total": sum(len(t["retrieved"]) for t in s2)}
    tot_traj += len(s2)
    tot_retr += with_any
    print(f"ITEM2 {rid}: {with_any}/{len(s2)} S2 trajectories with retrieval")
item2["pooled"] = {"s2_trajectories": tot_traj, "with_any_retrieval": tot_retr,
                   "fraction": round(tot_retr / tot_traj, 4) if tot_traj else None}
item2["mean_per_run"] = (round(tot_retr / len(item2["per_run"]), 4)
                         if item2["per_run"] else None)
item2["paper_claim_check"] = {
    "claim": "18 of 100 Session-2 trajectories",
    "matches_single_run": any(v["with_any_retrieval"] == 18 and v["s2_trajectories"] == 100
                              for v in item2["per_run"].values()),
    "matches_every_run": all(v["with_any_retrieval"] == 18 and v["s2_trajectories"] == 100
                             for v in item2["per_run"].values()),
    "matches_mean_per_run": item2["mean_per_run"] == 18}
R["item2_abl_A1_retrieval"] = item2
print(f"ITEM2 pooled: {tot_retr}/{tot_traj}; mean per run {item2['mean_per_run']}")

# ======================================================================
# ITEM 3 — discarded replication A3 run (traces_rep_A3_starved_*)
# ======================================================================
item3 = {"per_run": {},
         "definition": ("zero attempts := trace field n_attempts == 0; "
                        "verified identical to len(attempts) == 0 on every row")}
tot_traj = tot_zero = 0
equiv_ok = True
for f in sorted(glob.glob(str(HF / "traces_rep_A3_starved_run*.jsonl"))):
    rows = [json.loads(l) for l in open(f) if l.strip()]
    assert all(t["phase"] == "S2" and t["arm"] == "A3" for t in rows)
    equiv_ok &= all((t["n_attempts"] == 0) == (len(t["attempts"]) == 0) for t in rows)
    zero = sum(1 for t in rows if t["n_attempts"] == 0)
    rid = rows[0]["run_id"] if rows else pathlib.Path(f).stem
    item3["per_run"][rid] = {"file": pathlib.Path(f).name, "trajectories": len(rows),
                             "zero_attempts": zero,
                             "fraction_zero": round(zero / len(rows), 4) if rows else None,
                             "complete_100": len(rows) == 100}
    tot_traj += len(rows)
    tot_zero += zero
    print(f"ITEM3 {rid}: {zero}/{len(rows)} zero attempts "
          f"({zero / len(rows):.4f})")
item3["n_attempts_field_matches_attempts_list_everywhere"] = equiv_ok
comp = [v for v in item3["per_run"].values() if v["complete_100"]]
item3["pooled_all_files"] = {"trajectories": tot_traj, "zero_attempts": tot_zero,
                             "fraction_zero": round(tot_zero / tot_traj, 4)}
item3["pooled_complete_runs_only"] = {
    "runs": len(comp), "trajectories": sum(v["trajectories"] for v in comp),
    "zero_attempts": sum(v["zero_attempts"] for v in comp),
    "fraction_zero": round(sum(v["zero_attempts"] for v in comp)
                           / sum(v["trajectories"] for v in comp), 4)}
item3["each_complete_run_fraction"] = sorted({v["fraction_zero"] for v in comp})
R["item3_starved_A3_zero_attempts"] = item3
print(f"ITEM3 pooled all: {tot_zero}/{tot_traj} = {tot_zero / tot_traj:.4f}; "
      f"complete runs only: {item3['pooled_complete_runs_only']}")

(HF / "narrative_numbers_results.json").write_text(json.dumps(R, indent=1))
print("wrote narrative_numbers_results.json")

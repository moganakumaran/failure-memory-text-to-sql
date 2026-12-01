#!/usr/bin/env python3
"""rev4 re-analyses of stored traces (no model calls). Run from run/ (flat layout):
    python3 analysis_rev4.py
1. Task-plus-runs bootstrap (resample tasks, then each arm's runs within task).
2. Exact paired sign-flip tests on per-task run-mean differences (exact by dynamic
   programming: differences are multiples of 1/4 with four runs per arm).
3. Holm adjustment over the declared secondary family (everything except A1-A0).
4. Cost per correct answer = mean tokens per trajectory / pass@1 (97 primary tasks).
5. Partner-retrieval rank table for A1 Session 2 (fingerprint-level bounds).
Corrected-label per-task outcomes are re-derived by executing stored predictions
against Jin et al.'s SQL-only golds (pilot_lib executor). Writes rev4_stats.json."""
import csv, glob, json, pathlib, random, statistics, collections, sys
HF = pathlib.Path(__file__).parent
sys.path.insert(0, str(HF))
import pilot_lib as L

SEED, NB = 20261122, 10000
DEV = {x["question_id"]: x for x in json.load(open(HF / "datasets/bird/dev_20240627/dev.json"))}
SQLONLY = {int(a["question_id"]): a["SQL"] for a in json.load(open(
    HF / "datasets/jin_corrected/text_to_sql_benchmarks/data/arcwise_plat_sql_only_with_diff.json"))}
pairs = list(csv.DictReader(open(HF / "splits_repeated.csv")))
PARTNER = {int(p["session2_qid"]): int(p["session1_qid"]) for p in pairs}
PRIMARY = sorted(set(PARTNER) - {850, 1326, 1479})
Q49 = [q for q in PRIMARY if q in SQLONLY]
spec = list(csv.DictReader(open(HF / "drift_spec.csv")))
SILENT = {int(r["qid"]) for r in spec if r["drift_type"] == "silent"}
DEFECT = {1025, 1030, 1032, 846, 847, 1157, 862, 1471, 98}
CLEAN = sorted({int(r["qid"]) for r in spec} - DEFECT)

def load(pat, arm, phase):
    out = []
    for f in sorted(glob.glob(str(HF / pat))):
        if "starved" in f or "smoke" in f: continue
        for l in open(f):
            if l.strip():
                t = json.loads(l)
                if t["arm"] == arm and t["phase"] == phase: out.append(t)
    return out
A = {"A0": load("traces_stage1_A0_run*.jsonl", "A0", "S2"), "A1": load("traces_stage1_A1_run*.jsonl", "A1", "S2"),
     "A2": load("traces_stage2_A2_run*.jsonl", "A2", "S2"), "A3": load("traces_stage2_A3_run*.jsonl", "A3", "S2"),
     "A0NV": load("traces_abl_A0_run*.jsonl", "A0", "S2"), "A1NV": load("traces_abl_A1_run*.jsonl", "A1", "S2"),
     "A1T": load("traces_mvr_A1T_run*.jsonl", "A1-T", "S2"), "rA0": load("traces_rep_A0_run*.jsonl", "A0", "S2"),
     "rA1": load("traces_rep_A1_run*.jsonl", "A1", "S2"), "A0c": load("traces_pathb_run*.jsonl", "A0c", "S2"),
     "A5": load("traces_pathb_run*.jsonl", "A5", "S2"), "A6": load("traces_pathb_run*.jsonl", "A6", "S2"),
     "uA0": load("traces_fix_ctrl_run*.jsonl", "A0", "undrifted"), "dA0": load("traces_stage2_drift_run*.jsonl", "A0", "drift"),
     "dA1": load("traces_stage2_drift_run*.jsonl", "A1", "drift")}

_c = {}
def ex(q, sql):
    if (q, sql) not in _c:
        _c[(q, sql)] = L.exec_sql(L.DBROOT / DEV[q]["db_id"] / f"{DEV[q]['db_id']}.sqlite", sql)[0]
    return _c[(q, sql)]
def runs(arm, label="original"):
    d = collections.defaultdict(list)
    for t in A[arm]:
        q = t["qid"]
        if label == "original":
            d[q].append(int(bool(t["pass_original"])))
        elif q in SQLONLY:
            pr = ex(q, t["answer_sql"]) if t["answer_sql"] else None
            d[q].append(int(L.results_equal(pr, ex(q, SQLONLY[q]), SQLONLY[q])))
    return d

def pct(s, p): return s[int(p * len(s))]
def boot_task(d):
    random.seed(SEED); m = len(d)
    s = sorted(sum(d[random.randrange(m)] for _ in range(m)) / m for _ in range(NB)); return [pct(s, .025), pct(s, .975)]
def boot_task_runs(ra, rb, qs):
    rnd = random.Random(SEED); ms = []
    for _ in range(NB):
        tot = 0.0
        for _i in qs:
            q = qs[rnd.randrange(len(qs))]; a, b = ra[q], rb[q]
            tot += sum(b[rnd.randrange(len(b))] for _ in b) / len(b) - sum(a[rnd.randrange(len(a))] for _ in a) / len(a)
        ms.append(tot / len(qs))
    ms.sort(); return [pct(ms, .025), pct(ms, .975)]
def signflip_exact(diffs):
    """Two-sided exact sign-flip p over per-task differences (multiples of 1/4)."""
    k = [round(4 * x) for x in diffs if round(4 * x) != 0]
    obs = abs(sum(k)); dist = {0: 1}
    for v in k:
        nd = collections.defaultdict(int)
        for s, c in dist.items(): nd[s + v] += c; nd[s - v] += c
        dist = nd
    tot = 2 ** len(k)
    return sum(c for s, c in dist.items() if abs(s) >= obs) / tot, len(k)

def contrast(a, b, qs, label="original"):
    ra, rb = runs(a, label), runs(b, label)
    qs = [q for q in qs if q in ra and q in rb]
    d = [sum(rb[q]) / len(rb[q]) - sum(ra[q]) / len(ra[q]) for q in qs]
    p, nz = signflip_exact(d)
    return {"tasks": len(qs), "diff": statistics.mean(d), "ci_task": boot_task(d),
            "ci_task_runs": boot_task_runs(ra, rb, qs), "p_signflip": p, "nonzero_tasks": nz}

R = {}
FAM = {  # name: (a, b, task set, label)
  "A1-A0 (primary)": ("A0", "A1", PRIMARY, "original"),
  "A2-A0": ("A0", "A2", PRIMARY, "original"),
  "A3-A0": ("A0", "A3", PRIMARY, "original"),
  "A3-A0NV": ("A0NV", "A3", PRIMARY, "original"),
  "A0-A0NV (verifier on-off)": ("A0NV", "A0", PRIMARY, "original"),
  "A1T-A0NV": ("A0NV", "A1T", PRIMARY, "original"),
  "A5-A0c": ("A0c", "A5", PRIMARY, "original"),
  "A6-A0c": ("A0c", "A6", PRIMARY, "original"),
  "A1-A6 (non-concurrent)": ("A6", "A1", PRIMARY, "original"),
  "rep A1-A0": ("rA0", "rA1", PRIMARY, "original"),
  "rep A1-A0 corrected": ("rA0", "rA1", Q49, "sqlonly"),
  "A1-A0 corrected": ("A0", "A1", Q49, "sqlonly"),
  "A3-A0 corrected": ("A0", "A3", Q49, "sqlonly"),
  "drift effect clean-51": ("uA0", "dA0", CLEAN, "original"),
  "drift effect all-60": ("uA0", "dA0", sorted({int(r['qid']) for r in spec}), "original"),
  "drift A1-A0 clean silent": ("dA0", "dA1", sorted(SILENT & set(CLEAN)), "original"),
}
for name, (a, b, qs, lab) in FAM.items():
    R[name] = contrast(a, b, qs, lab)
sec = sorted((v["p_signflip"], k) for k, v in R.items() if k != "A1-A0 (primary)")
m = len(sec); run_max = 0
for i, (p, k) in enumerate(sec):
    adj = min(1.0, max(run_max, (m - i) * p)); run_max = adj
    R[k]["p_holm_secondary"] = adj
R["_holm_family_size"] = m

# cost per correct answer
cost = {}
for arm in ("A0", "A1", "A2", "A3", "A0NV", "A1T", "A0c", "A5", "A6"):
    tok = statistics.mean(t["tokens_in"] + t["tokens_out"] for t in A[arm])
    r = runs(arm); p1 = statistics.mean(sum(r[q]) / len(r[q]) for q in PRIMARY if q in r)
    cost[arm] = {"mean_tokens": tok, "pass1": p1, "tokens_per_correct": tok / p1}
R["_cost_per_correct"] = cost

# partner-retrieval rank table (A1, Session 2, primary), fingerprint-level bounds
acq = collections.defaultdict(list); eps = collections.defaultdict(list)
for t in load("traces_stage1_A1_run*.jsonl", "A1", "S1"):
    if t["acquired_episode"]: acq[t["run_id"]].append(t["qid"])
for f in sorted(glob.glob(str(HF / "episodes_stage1_A1_run*.jsonl"))):
    for l in open(f):
        e = json.loads(l)
        if e["phase"] == "S1" and e["arm"] == "A1": eps[e["run_id"]].append(e["episode"])
rank_up = collections.Counter(); rank_lo = collections.Counter(); elig = 0
for t in A["A1"]:
    if t["qid"] not in PRIMARY: continue
    st = list(zip(acq[t["run_id"]], eps[t["run_id"]])); tgt = PARTNER[t["qid"]]
    if tgt not in {q for q, _ in st}: continue
    elig += 1
    owners = collections.defaultdict(set)
    for q, e in st: owners[e["fingerprint"]].add(q)
    fps = [r["fp"] for r in t["retrieved"] if "stale" not in r]
    up = next((i + 1 for i, fp in enumerate(fps) if tgt in owners[fp]), None)
    lo = next((i + 1 for i, fp in enumerate(fps) if owners[fp] == {tgt}), None)
    rank_up[up or "absent"] += 1; rank_lo[lo or "absent"] += 1
R["_partner_rank"] = {"eligible": elig, "upper_bound_first_match_rank": dict(rank_up),
                      "lower_bound_unique_match_rank": dict(rank_lo)}
(HF / "rev4_stats.json").write_text(json.dumps(R, indent=1, default=str))
for k, v in R.items():
    if k.startswith("_"): print(k, json.dumps(v, default=str)[:400]); continue
    print(f"{k:28} n={v['tasks']:3} d={100*v['diff']:+6.2f} task[{100*v['ci_task'][0]:+.1f},{100*v['ci_task'][1]:+.1f}] "
          f"t+r[{100*v['ci_task_runs'][0]:+.1f},{100*v['ci_task_runs'][1]:+.1f}] p={v['p_signflip']:.4f} nz={v['nonzero_tasks']} "
          f"holm={v.get('p_holm_secondary','-') if isinstance(v.get('p_holm_secondary'),str) else round(v.get('p_holm_secondary',float('nan')),4)}")

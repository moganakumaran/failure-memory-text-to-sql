#!/usr/bin/env python3
"""Amendment A18 analysis (no model calls). Run from run/ (flat layout):
    python3 analysis_a18.py
Implements the plan frozen in Amendment A18(b): primary family A7-A0c2, A1-NH-A0-NH,
A1-SV-A0-SV (Holm over three); secondary contrasts; A1-SV store precision; A7 pool
precision; tokens per correct answer. Estimators match analysis_rev4.py (task bootstrap,
task-plus-runs bootstrap, exact paired sign-flip). Writes a18_results.json."""
import collections, csv, glob, json, pathlib, random, statistics, sys
HF = pathlib.Path(__file__).parent
sys.path.insert(0, str(HF))
import pilot_lib as L

SEED, NB = 20261122, 10000
DEV = {x["question_id"]: x for x in json.load(open(HF / "datasets/bird/dev_20240627/dev.json"))}
SQLONLY = {int(a["question_id"]): a["SQL"] for a in json.load(open(
    HF / "datasets/jin_corrected/text_to_sql_benchmarks/data/arcwise_plat_sql_only_with_diff.json"))}
pairs = list(csv.DictReader(open(HF / "splits_repeated.csv")))
PRIMARY = sorted({int(p["session2_qid"]) for p in pairs} - {850, 1326, 1479})
Q49 = [q for q in PRIMARY if q in SQLONLY]
RUNS = ("run1", "run2")

def load(pattern, arm, phase, runs=RUNS):
    out = []
    for f in sorted(glob.glob(str(HF / pattern))):
        if "smoke" in f or "starved" in f:
            continue
        for line in open(f):
            if line.strip():
                t = json.loads(line)
                if t["arm"] == arm and t["phase"] == phase and t["run_id"] in runs:
                    out.append(t)
    return out

A = {a: load("traces_a18_s2_*.jsonl", a, "S2") for a in ("A0c2", "A7", "A0-NH", "A1-NH", "A0-SV", "A1-SV")}
A["A0"] = load("traces_stage1_A0_run*.jsonl", "A0", "S2")     # stored, runs 1-2 (drift check)

_c = {}
def ex(q, sql):
    if (q, sql) not in _c:
        _c[(q, sql)] = L.exec_sql(L.DBROOT / DEV[q]["db_id"] / f"{DEV[q]['db_id']}.sqlite", sql)[0]
    return _c[(q, sql)]
def runs_of(arm, label="original"):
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
    s = sorted(sum(d[random.randrange(m)] for _ in range(m)) / m for _ in range(NB))
    return [pct(s, .025), pct(s, .975)]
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
    k = [round(2 * x) for x in diffs if round(2 * x) != 0]   # two runs: multiples of 1/2
    obs = abs(sum(k)); dist = {0: 1}
    for v in k:
        nd = collections.defaultdict(int)
        for s, c in dist.items(): nd[s + v] += c; nd[s - v] += c
        dist = nd
    return sum(c for s, c in dist.items() if abs(s) >= obs) / 2 ** len(k), len(k)
def contrast(a, b, qs, label="original"):
    ra, rb = runs_of(a, label), runs_of(b, label)
    qs = [q for q in qs if q in ra and q in rb]
    d = [sum(rb[q]) / len(rb[q]) - sum(ra[q]) / len(ra[q]) for q in qs]
    p, nz = signflip_exact(d)
    return {"a": a, "b": b, "label": label, "tasks": len(qs), "runs_per_task": sorted({len(ra[q]) for q in qs} | {len(rb[q]) for q in qs}),
            "pass_a": statistics.mean(sum(ra[q]) / len(ra[q]) for q in qs),
            "pass_b": statistics.mean(sum(rb[q]) / len(rb[q]) for q in qs),
            "diff": statistics.mean(d), "ci_task": boot_task(d), "ci_task_runs": boot_task_runs(ra, rb, qs),
            "p_signflip": p, "nonzero_tasks": nz}

R = {"primary": {}, "secondary": {}}
PRIM = {"A7-A0c2": ("A0c2", "A7"), "A1NH-A0NH": ("A0-NH", "A1-NH"), "A1SV-A0SV": ("A0-SV", "A1-SV")}
for k, (a, b) in PRIM.items():
    R["primary"][k] = contrast(a, b, PRIMARY)
ps = sorted((v["p_signflip"], k) for k, v in R["primary"].items()); run_max = 0
for i, (p, k) in enumerate(ps):
    adj = min(1.0, max(run_max, (len(ps) - i) * p)); run_max = adj; R["primary"][k]["p_holm"] = adj
for k, (a, b) in PRIM.items():
    R["secondary"][k + " corrected"] = contrast(a, b, Q49, "sqlonly")
R["secondary"]["A0SV-A0c2"] = contrast("A0c2", "A0-SV", PRIMARY)
R["secondary"]["A0NH-A0c2"] = contrast("A0c2", "A0-NH", PRIMARY)
R["secondary"]["A0c2-A0stored (runs 1-2)"] = contrast("A0", "A0c2", PRIMARY)

# store / pool precision by offline re-execution (gold used here only, after all runs)
def precision(items):
    ok = n = 0
    for q, sql in items:
        n += 1; g = DEV[q]["SQL"]
        ok += int(L.results_equal(ex(q, sql) if sql else None, ex(q, g), g))
    return {"correct": ok, "n": n, "precision": ok / n if n else None}
sv_eps = []
for f in sorted(glob.glob(str(HF / "episodes_a18_s1_run*.jsonl"))):
    for line in open(f):
        e = json.loads(line)
        if e["arm"] == "A1-SV" and e["phase"] == "S1":
            sv_eps.append(e["episode"])
q_of = {DEV[q]["question"]: q for q in DEV}
R["store_precision_A1SV"] = precision([(q_of[e["intent"]], e["remediation_sql"]) for e in sv_eps])
R["store_precision_A1SV"]["verifier_reject_share"] = (
    sum(e["error_signature"] == L.error_signature("verifier rejected the result as not answering the question") for e in sv_eps) / len(sv_eps)
    if sv_eps else None)
pool = [json.loads(l) for l in open(HF / "a18_examples.jsonl")]
R["pool_precision_A7"] = precision([(e["qid"], e["remediation_sql"]) for e in pool])
s1 = load("traces_a18_s1_*.jsonl", "A1-SV", "S1")
R["acquisition_A1SV"] = {"trajectories": len(s1), "with_failure": sum(bool(t["attempts"]) and (t["n_attempts"] > 1 or not t["accepted"]) for t in s1),
                         "acquired": sum(t["acquired_episode"] for t in s1)}
cost = {}
for arm in ("A0c2", "A7", "A0-NH", "A1-NH", "A0-SV", "A1-SV"):
    tok = statistics.mean(t["tokens_in"] + t["tokens_out"] for t in A[arm])
    r = runs_of(arm); p1 = statistics.mean(sum(r[q]) / len(r[q]) for q in PRIMARY if q in r)
    cost[arm] = {"trajectories": len(A[arm]), "mean_tokens": tok, "pass1": p1, "tokens_per_correct": tok / p1,
                 "embed_modes": sorted({t.get("embed_mode") for t in A[arm]})}
R["per_arm"] = cost
(HF / "a18_results.json").write_text(json.dumps(R, indent=1, default=str))
for grp in ("primary", "secondary"):
    for k, v in R[grp].items():
        print(f"{grp:9} {k:28} n={v['tasks']:3} {100*v['pass_a']:5.1f}->{100*v['pass_b']:5.1f} d={100*v['diff']:+6.2f} "
              f"task[{100*v['ci_task'][0]:+.1f},{100*v['ci_task'][1]:+.1f}] t+r[{100*v['ci_task_runs'][0]:+.1f},{100*v['ci_task_runs'][1]:+.1f}] "
              f"p={v['p_signflip']:.4f} nz={v['nonzero_tasks']}" + (f" holm={v['p_holm']:.4f}" if "p_holm" in v else ""))
for k in ("store_precision_A1SV", "pool_precision_A7", "acquisition_A1SV", "per_arm"):
    print(k, json.dumps(R[k], default=str)[:700])

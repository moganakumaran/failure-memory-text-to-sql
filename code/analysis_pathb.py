#!/usr/bin/env python3
"""Amendment A17 Path B analysis (pre-registered in A17(c)). Run from run/:
    python3 analysis_pathb.py
Reads traces_pathb_run*.jsonl (arms A0c, A5, A6) and the stored main-study traces.
Original labels = recorded run-time flags. SQL-only corrected labels = re-execution
of stored predictions against Jin et al.'s SQL-only golds (pilot_lib executor), as in
analysis_a17_exec.py. Estimator: paired run-mean pass@1, task-level percentile
bootstrap (10,000, seed 20261122 reseeded per contrast) + database-cluster and
two-stage intervals. Writes pathb_results.json."""
import csv, glob, json, pathlib, random, statistics, collections, sys
HF = pathlib.Path(__file__).parent
sys.path.insert(0, str(HF))
import pilot_lib as L

SEED, NB = 20261122, 10000
DEV = {x["question_id"]: x for x in json.load(open(HF / "datasets/bird/dev_20240627/dev.json"))}
SQLONLY = {int(a["question_id"]): a["SQL"] for a in json.load(open(
    HF / "datasets/jin_corrected/text_to_sql_benchmarks/data/arcwise_plat_sql_only_with_diff.json"))}
pairs = list(csv.DictReader(open(HF / "splits_repeated.csv")))
DB = {int(p["session2_qid"]): p["database"] for p in pairs}
PRIMARY = sorted(set(DB) - {850, 1326, 1479})
Q49 = [q for q in PRIMARY if q in SQLONLY]

def load(pattern, arm, phase="S2"):
    out = []
    for f in sorted(glob.glob(str(HF / pattern))):
        if "starved" in f or "smoke" in f:
            continue
        for l in open(f):
            if l.strip():
                t = json.loads(l)
                if t["arm"] == arm and t["phase"] == phase:
                    out.append(t)
    return out
T = {"A0c": load("traces_pathb_run*.jsonl", "A0c"), "A5": load("traces_pathb_run*.jsonl", "A5"),
     "A6": load("traces_pathb_run*.jsonl", "A6"),
     "A0": load("traces_stage1_A0_run*.jsonl", "A0"), "A1": load("traces_stage1_A1_run*.jsonl", "A1")}

_c = {}
def ex(q, sql):
    if (q, sql) not in _c:
        _c[(q, sql)] = L.exec_sql(L.DBROOT / DEV[q]["db_id"] / f"{DEV[q]['db_id']}.sqlite", sql)[0]
    return _c[(q, sql)]

def per_task(arm, label):
    d = collections.defaultdict(list)
    for t in T[arm]:
        q = t["qid"]
        if label == "original":
            d[q].append(int(bool(t["pass_original"])))
        elif q in SQLONLY:
            pr = ex(q, t["answer_sql"]) if t["answer_sql"] else None
            d[q].append(int(L.results_equal(pr, ex(q, SQLONLY[q]), SQLONLY[q])))
    return {q: sum(v) / len(v) for q, v in d.items()}, {q: len(v) for q, v in d.items()}

def pct(s, p): return s[int(p * len(s))]
def boot_task(d):
    random.seed(SEED); m = len(d)
    s = sorted(sum(d[random.randrange(m)] for _ in range(m)) / m for _ in range(NB))
    return [pct(s, .025), pct(s, .975)]
def boot_db(dq, two_stage):
    rnd = random.Random(SEED); g = collections.defaultdict(list)
    for q, v in dq.items(): g[DB[q]].append(v)
    keys = sorted(g); ms = []
    for _ in range(NB):
        pool = []
        for _k in keys:
            grp = g[keys[rnd.randrange(len(keys))]]
            pool.extend(grp[rnd.randrange(len(grp))] for _ in grp) if two_stage else pool.extend(grp)
        ms.append(sum(pool) / len(pool))
    ms.sort(); return [pct(ms, .025), pct(ms, .975)]

def contrast(a, b, label, qs):
    xa, na = per_task(a, label); xb, nb = per_task(b, label)
    qs = [q for q in qs if q in xa and q in xb]
    d = {q: xb[q] - xa[q] for q in qs}
    return {"tasks": len(qs), "a": statistics.mean(xa[q] for q in qs), "b": statistics.mean(xb[q] for q in qs),
            "diff": statistics.mean(d.values()), "ci_task": boot_task(list(d.values())),
            "ci_db_cluster": boot_db(d, False), "ci_two_stage": boot_db(d, True),
            "pos_neg_zero": [sum(v > 0 for v in d.values()), sum(v < 0 for v in d.values()),
                             sum(v == 0 for v in d.values())],
            "runs_per_task_min": min(min(na[q], nb[q]) for q in qs)}

R = {"trajectories": {k: len(v) for k, v in T.items()},
     "primary": {}, "secondary": {}, "cost": {}}
R["primary"]["A5-A0c_original"] = contrast("A0c", "A5", "original", PRIMARY)
R["primary"]["A6-A0c_original"] = contrast("A0c", "A6", "original", PRIMARY)
R["secondary"]["A5-A0c_sqlonly"] = contrast("A0c", "A5", "sqlonly", Q49)
R["secondary"]["A6-A0c_sqlonly"] = contrast("A0c", "A6", "sqlonly", Q49)
R["secondary"]["A0c-A0_original (time drift)"] = contrast("A0", "A0c", "original", PRIMARY)
R["secondary"]["A1-A6_original (non-concurrent)"] = contrast("A6", "A1", "original", PRIMARY)
R["secondary"]["A5-A6_original"] = contrast("A6", "A5", "original", PRIMARY)
for k in ("A0c", "A5", "A6", "A0", "A1"):
    rows = T[k]
    R["cost"][k] = {"n": len(rows),
                    "mean_tokens": statistics.mean(t["tokens_in"] + t["tokens_out"] for t in rows),
                    "mean_tokens_in": statistics.mean(t["tokens_in"] for t in rows),
                    "mean_attempts": statistics.mean(t["n_attempts"] for t in rows)}
led = HF / "pilot_spend_pathb.json"
R["ledger"] = json.loads(led.read_text()) if led.exists() else None
(HF / "pathb_results.json").write_text(json.dumps(R, indent=1))
print(json.dumps(R, indent=1))

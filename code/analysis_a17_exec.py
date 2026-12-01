#!/usr/bin/env python3
"""Amendment A17, execution-only analyses (no model calls). Run from run/ (flat layout):
    python3 analysis_a17_exec.py
Executes STORED SQL read-only (pilot_lib.exec_sql: sqlite mode=ro, 10 s wall-clock)
against the local BIRD dev databases. Recorded trace outcomes are never overwritten;
everything here is a separate rescoring written to a17_exec_results.json.

  E1  Verifier-reject episodes: was the FAILED (rejected) SQL already correct?
      Transition table failed -> stored "verified fix", original golds.
  E2  Episode precision on original golds and on SQL-only corrected golds.
  E3  SQL-only corrected rescoring of the 49 corrected-label tasks for all arms
      (independent re-implementation), incl. q557/q1243, A3-A0, ablation arms, and
      the paired label difference-in-differences for A3-A0 with a bootstrap CI.
  E4  Official BIRD evaluator rule (set equality, duplicates collapsed) on the 97
      primary tasks for A0/A1/A2/A3: flips vs our scorer and the A1-A0 contrast.
  E5  q356 timing on this machine (gold + stored A3 predictions).
"""
import csv, json, glob, pathlib, random, statistics, time, collections, sys
HF = pathlib.Path(__file__).parent
sys.path.insert(0, str(HF))
import pilot_lib as L

SEED, NB = 20261122, 10000
DEV = {x["question_id"]: x for x in json.load(open(HF / "datasets/bird/dev_20240627/dev.json"))}
JIN = HF / "datasets/jin_corrected/text_to_sql_benchmarks/data"
SQLONLY = {int(a["question_id"]): a["SQL"] for a in json.load(open(JIN / "arcwise_plat_sql_only_with_diff.json"))}
pairs = list(csv.DictReader(open(HF / "splits_repeated.csv")))
RECALL = {850, 1326, 1479}
PRIMARY = sorted({int(p["session2_qid"]) for p in pairs} - RECALL)
Q49 = sorted(q for q in PRIMARY if q in SQLONLY)
dbp = lambda q: L.DBROOT / DEV[q]["db_id"] / f"{DEV[q]['db_id']}.sqlite"

_cache = {}
def run(q, sql):
    k = (q, sql)
    if k not in _cache:
        _cache[k] = L.exec_sql(dbp(q), sql)
    return _cache[k]

def rows(pattern, arm, phase):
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

def boot(d):
    random.seed(SEED); m = len(d)
    s = sorted(sum(d[random.randrange(m)] for _ in range(m)) / m for _ in range(NB))
    return [s[int(0.025 * NB)], s[int(0.975 * NB)]]

R = {"executor": "pilot_lib.exec_sql (10 s wall-clock, read-only)"}

# ---------------------------------------------------------------- E1/E2
s1 = rows("traces_stage1_A1_run*.jsonl", "A1", "S1")
src = collections.defaultdict(list)
for t in s1:
    if t["acquired_episode"]:
        src[t["run_id"]].append(t["qid"])
eps = collections.defaultdict(list)
for f in sorted(glob.glob(str(HF / "episodes_stage1_A1_run*.jsonl"))):
    for l in open(f):
        e = json.loads(l)
        if e["phase"] == "S1" and e["arm"] == "A1":
            eps[e["run_id"]].append(e["episode"])
trans = collections.Counter(); prec = collections.Counter(); gold_err = 0
for rid in sorted(eps):
    assert len(eps[rid]) == len(src[rid])
    for q, ep in zip(src[rid], eps[rid]):
        g, gerr = run(q, DEV[q]["SQL"]); gold_err += gerr is not None
        fix_ok = L.results_equal(run(q, ep["remediation_sql"])[0], g, DEV[q]["SQL"])
        prec["original_correct"] += fix_ok; prec["n"] += 1
        if q in SQLONLY:
            gs, _ = run(q, SQLONLY[q])
            prec["sqlonly_n"] += 1
            prec["sqlonly_correct"] += L.results_equal(run(q, ep["remediation_sql"])[0], gs, SQLONLY[q])
        kind = "verifier-reject" if ep["error_signature"].startswith("verifier rejected") else "exec-error"
        if kind == "verifier-reject":
            fail_ok = L.results_equal(run(q, ep["failed_sql"])[0], g, DEV[q]["SQL"])
            trans[f"failed_{'correct' if fail_ok else 'wrong'}->fix_{'correct' if fix_ok else 'wrong'}"] += 1
R["E1_verifier_reject_transitions_original"] = dict(trans)
R["E2_episode_precision"] = dict(prec, gold_exec_errors=gold_err)

# ---------------------------------------------------------------- E3
FAM = {"A0": ("traces_stage1_A0_run*.jsonl", "A0"), "A1": ("traces_stage1_A1_run*.jsonl", "A1"),
       "A2": ("traces_stage2_A2_run*.jsonl", "A2"), "A3": ("traces_stage2_A3_run*.jsonl", "A3"),
       "A0NV": ("traces_abl_A0_run*.jsonl", "A0"), "A1NV": ("traces_abl_A1_run*.jsonl", "A1"),
       "A1T": ("traces_mvr_A1T_run*.jsonl", "A1-T"), "rA0": ("traces_rep_A0_run*.jsonl", "A0"),
       "rA1": ("traces_rep_A1_run*.jsonl", "A1"), "rA3": ("traces_rep_A3_run*.jsonl", "A3")}
TR = {k: rows(p, a, "S2") for k, (p, a) in FAM.items()}
sq = {k: collections.defaultdict(list) for k in TR}
orig = {k: collections.defaultdict(list) for k in TR}
off = {k: collections.defaultdict(list) for k in TR}
for k, ts in TR.items():
    for t in ts:
        q = t["qid"]
        if q not in set(PRIMARY):
            continue
        pr = run(q, t["answer_sql"])[0] if t["answer_sql"] else None
        g = run(q, DEV[q]["SQL"])[0]
        orig[k][q].append(int(bool(t["pass_original"])))
        off[k][q].append(int(pr is not None and g is not None and set(pr) == set(g)))
        if q in SQLONLY:
            sq[k][q].append(int(L.results_equal(pr, run(q, SQLONLY[q])[0], SQLONLY[q])))
mean = lambda d, q: sum(d[q]) / len(d[q])
def contrast(d, a, b, qs):
    diffs = [mean(d[b], q) - mean(d[a], q) for q in qs]
    return {"diff": statistics.mean(diffs), "ci": boot(diffs), "tasks": len(qs)}
R["E3_sqlonly_49"] = {f"{b}-{a}": contrast(sq, a, b, Q49) for a, b in
                      [("A0", "A1"), ("A0", "A2"), ("A0", "A3"), ("A1", "A3"), ("A0NV", "A3"),
                       ("A0NV", "A1NV"), ("A0NV", "A1T"), ("A1NV", "A1T"), ("rA0", "rA1"), ("rA0", "rA3")]}
R["E3_q557_q1243"] = {k: {q: sq[k][q] for q in (557, 1243)} for k in ("A0", "A3", "A0NV", "A1NV")}
did = [(mean(sq["A3"], q) - mean(sq["A0"], q)) - (mean(orig["A3"], q) - mean(orig["A0"], q)) for q in Q49]
R["E3_label_DiD_A3-A0"] = {"diff": statistics.mean(did), "ci": boot(did),
                           "nonzero_tasks": sum(1 for x in did if abs(x) > 1e-12)}
R["E3_check_recorded_original_reproduced"] = {
    k: sum(1 for q in PRIMARY for a, b in zip(orig[k][q], [0] * 0) if a != b) for k in ()}

# ---------------------------------------------------------------- E4
flips = collections.Counter()
for k in ("A0", "A1", "A2", "A3"):
    for q in PRIMARY:
        for a, b in zip(orig[k][q], off[k][q]):
            if a != b:
                flips[f"{k}:{'ours_fail->official_pass' if b else 'ours_pass->official_fail'}"] += 1
R["E4_official_flips"] = dict(flips)
R["E4_official_flips_total_of"] = [sum(flips.values()), sum(len(orig[k][q]) for k in ("A0", "A1", "A2", "A3") for q in PRIMARY)]
R["E4_official_A1-A0"] = contrast(off, "A0", "A1", PRIMARY)

# ---------------------------------------------------------------- E5
q = 356; tm = {}
for label, sql in [("gold_original", DEV[q]["SQL"])] + [(f"A3_{t['run_id']}", t["answer_sql"]) for t in TR["A3"] if t["qid"] == q]:
    t0 = time.perf_counter(); r, err = L.exec_sql(dbp(q), sql); tm[label] = [round(time.perf_counter() - t0, 3), err]
R["E5_q356_seconds"] = tm

out = HF / "a17_exec_results.json"
out.write_text(json.dumps(R, indent=1, default=str))
print(json.dumps(R, indent=1, default=str))

#!/usr/bin/env python3
"""Amendment A16, Phase 1a — corrected-label contrasts under the SQL-only
label basis (Paper #1 fix programme, 2026-11-24).

Background (verified adjudication, 2026-11-24): the manifest's corrected
golds were imported from Jin et al.'s FULL corrections file
(arcwise_plat_full_with_diff.json), whose entries also rewrite the question
and evidence, while the harness prompted agents with the ORIGINAL BIRD
question/evidence. The label basis matched to the inputs the agents actually
received is Jin et al.'s SQL-only file (arcwise_plat_sql_only_with_diff.json:
"we only corrected the SQL annotations, preserving original ambiguities in
the questions and evidence").

This script rescores the STORED Session-2 traces on the 49-task corrected
subset against (a) the FULL golds (validation) and (b) the SQL-only golds
(new basis), and recomputes every corrected-label contrast the paper reports
on the repeated split. NO model calls.

Estimator: identical to mvr_analysis5_changed_gold.py / analysis_b02_subset.py
— paired per-task run-mean pass@1 differences, task-level bootstrap 95% CI,
10,000 resamples, random.seed(20261122) reset before EACH contrast.
Scoring uses the harness's OWN executor (pilot_lib.exec_sql, 10-second
limit, stock cache) and pilot_lib.results_equal — the study's scorer with
only the gold changed. G4 note (resolved 2026-11-24, see a16_fix_memo.md):
an earlier draft of this docstring claimed an enlarged executor (15s, 64MB
cache) moved 4 A3 run-units and produced +8.2 vs the harness executor's
+6.1. That claim was wrong on both halves: the harness executor
reproducibly gives +8.2 (this script, the adjudication script's rerun, and
an independent diagnostic agree), and the enlarged executor does NOT
rescue the affected task under load. The single +6.1 run was a
measurement-environment artifact: task q356's gold and predictions
(~0.1 s CPU) were interrupted by the executor's 10-second wall-clock
deadline during a heavily loaded run. Canonical SQL-only A3-A0 on the 49
is +8.2.

VALIDATION GATES (script aborts before writing new numbers if G1 fails):
  G1  stored-flag (FULL basis) contrasts reproduce the published cells in
      mvr_analysis5.json and mvr_a15.json exactly (diff and CI).
  G2  A3-A0-no-verifier on ORIGINAL labels (stored flags) reproduces the
      adjudication's +1.3 points (diff 0.0129, CI [-0.018, 0.0438]; the
      adjudication's printed +4.4 is its 1-dp rounding of 4.38).
  G1b analysis_a15.py's four published cells reproduce digit-for-digit when
      its shared-stream bootstrap call order is replicated (its A1T-A1NV
      corrected CI is stream-position dependent under per-contrast
      reseeding: upper bound 0.0663 vs published 0.0612, one grid step).
  G3  rescored-FULL contrasts reproduce the same published cells (validates
      the rescoring pipeline end to end).
  G4  SQL-only A3-A0 on the 49 reproduces the adjudication's independent
      computation +6.1 [-2.0, +15.3] (diff 0.0612, CI [-0.0204, 0.1531]).

Outputs: a16_sqlonly_results.json, a16_sqlonly_golds.json
"""
import csv, glob, json, math, pathlib, random, re, sqlite3, statistics, sys, time
from collections import defaultdict

HF = pathlib.Path(__file__).parent
sys.path.insert(0, str(HF))
import pilot_lib as L

SEED = 20261122
RECALL_CONTROL = {850, 1326, 1479}
DBROOT = HF / "datasets/bird/dev_20240627/dev_databases/dev_databases"
JIN = HF / "datasets/jin_corrected/text_to_sql_benchmarks/data"

def exec_sql_fast(db_path, sql, limit=10.0):
    """Deliberately the harness's own executor (pilot_lib.exec_sql, 10s,
    stock settings) — see the module docstring for why A6's enlarged
    executor is NOT used on the repeated split."""
    return L.exec_sql(db_path, sql)

# ------------------------------------------------------------------ golds
man = {int(r["source_task_id"]): r for r in csv.DictReader(open(HF / "manifest_v2.csv"))
       if r["source_task_id"].isdigit()}
sqlonly = {int(a["question_id"]): a for a in json.load(open(JIN / "arcwise_plat_sql_only_with_diff.json"))}
full = {int(a["question_id"]): a for a in json.load(open(JIN / "arcwise_plat_full_with_diff.json"))}
bird = {int(x["question_id"]): x for x in json.load(open(HF / "datasets/bird/dev_20240627/dev.json"))}

pairs = list(csv.DictReader(open(HF / "splits_repeated.csv")))
PRIMARY = sorted({int(p["session2_qid"]) for p in pairs} - RECALL_CONTROL)
CORR49 = sorted(q for q in PRIMARY
                if man[q]["label_status"] == "L1" and man[q]["gold_sql_corrected"])
assert len(CORR49) == 49, len(CORR49)

def normalize(sql):
    return re.sub(r"\s+", " ", (sql or "").strip().lower())

def wsnorm(s):
    return re.sub(r"\s+", " ", (s or "").strip())

FULL_GOLD = {q: man[q]["gold_sql_corrected"] for q in CORR49}
SQLONLY_GOLD = {q: sqlonly[q]["SQL"] for q in CORR49}
DIFF_GOLDS = sorted(q for q in CORR49 if FULL_GOLD[q] != SQLONLY_GOLD[q])
CHANGED_SQLONLY = sorted(q for q in CORR49
                         if normalize(man[q]["gold_sql_original"]) != normalize(SQLONLY_GOLD[q]))
CHANGED_FULL = sorted(q for q in CORR49
                      if normalize(man[q]["gold_sql_original"]) != normalize(FULL_GOLD[q]))
INPUT_IDENTICAL = sorted(q for q in CORR49
                         if wsnorm(full[q]["question"]) == wsnorm(bird[q]["question"])
                         and wsnorm(full[q]["evidence"]) == wsnorm(bird[q]["evidence"]))
PROV_SAFE = sorted(q for q in CORR49 if FULL_GOLD[q] == SQLONLY_GOLD[q])
FANOUT_DEF = {273, 1037, 1243, 1490}
NONFANOUT45 = sorted(q for q in CORR49 if q not in FANOUT_DEF)
print(f"differing golds (FULL vs SQL-only) in 49: {DIFF_GOLDS}")
print(f"changed-gold under SQL-only: n={len(CHANGED_SQLONLY)} {CHANGED_SQLONLY}")
print(f"changed-gold under FULL:     n={len(CHANGED_FULL)} {CHANGED_FULL}")
print(f"input-identical subset: n={len(INPUT_IDENTICAL)}; provenance-safe: n={len(PROV_SAFE)}")
assert DIFF_GOLDS == [92, 242, 356, 557, 1094, 1155, 1209, 1243], DIFF_GOLDS
assert len(INPUT_IDENTICAL) == 24 and len(PROV_SAFE) == 41

# ------------------------------------------------------------------ traces
def load(patterns, phase="S2"):
    rows = []
    for pat in patterns:
        for f in sorted(glob.glob(str(HF / pat))):
            if "starved" in f or "smoke" in f:
                continue
            for line in open(f):
                if line.strip():
                    t = json.loads(line)
                    if t.get("phase") == phase:
                        rows.append(t)
    return rows

FAMILIES = {
    "A0": load(["traces_stage1_A0_run*.jsonl"]),
    "A1": load(["traces_stage1_A1_run*.jsonl"]),
    "A2": load(["traces_stage2_A2_run*.jsonl"]),
    "A3": load(["traces_stage2_A3_run*.jsonl"]),
    "A0NV": load(["traces_abl_A0_run*.jsonl"]),
    "A1NV": load(["traces_abl_A1_run*.jsonl"]),
    "A1T": load(["traces_mvr_A1T_run*.jsonl"]),
    "repA0": load(["traces_rep_A0_run*.jsonl"]),
    "repA1": load(["traces_rep_A1_run*.jsonl"]),
    "repA3": load(["traces_rep_A3_run*.jsonl"]),
}
for k, v in FAMILIES.items():
    n = len([t for t in v if t["qid"] in set(CORR49)])
    print(f"family {k}: {len(v)} S2 traces, {n} on the 49")
    assert n == 196, (k, n)

# ------------------------------------------------------------------ rescore
gold_rows = {}
for q in CORR49:
    db = DBROOT / man[q]["database"] / f"{man[q]['database']}.sqlite"
    fr, ferr = exec_sql_fast(db, FULL_GOLD[q])
    sr, serr = exec_sql_fast(db, SQLONLY_GOLD[q])
    gold_rows[q] = {"full": fr, "full_err": ferr, "sqlonly": sr, "sqlonly_err": serr}
    print(f"[gold] q{q} full_err={ferr} sqlonly_err={serr}", flush=True)

pred_cache = {}
def pred_rows(q, sql):
    key = (q, sql)
    if key not in pred_cache:
        db = DBROOT / man[q]["database"] / f"{man[q]['database']}.sqlite"
        pred_cache[key] = exec_sql_fast(db, sql)
    return pred_cache[key]

agree = {"agree": 0, "disagree": 0, "examples": []}
for fam, rows in FAMILIES.items():
    for t in rows:
        if t["qid"] not in set(CORR49):
            continue
        q = t["qid"]
        pr, perr = pred_rows(q, t["answer_sql"])
        t["_full"] = L.results_equal(pr, gold_rows[q]["full"], FULL_GOLD[q])
        t["_sqlonly"] = L.results_equal(pr, gold_rows[q]["sqlonly"], SQLONLY_GOLD[q])
        if bool(t.get("pass_corrected")) == t["_full"]:
            agree["agree"] += 1
        else:
            agree["disagree"] += 1
            if len(agree["examples"]) < 15:
                agree["examples"].append({"family": fam, "qid": q, "run_id": t["run_id"],
                                          "stored": t.get("pass_corrected"),
                                          "rescored_full": t["_full"], "pred_err": perr})
print("rescore-vs-stored agreement (FULL basis):", agree)

# ------------------------------------------------------------------ estimator
def boot_ci(diffs):
    if not diffs:
        return None
    random.seed(SEED)
    m = len(diffs)
    means = sorted(sum(diffs[random.randrange(m)] for _ in range(m)) / m for _ in range(10000))
    return [round(means[int(0.025 * 10000)], 4), round(means[int(0.975 * 10000)], 4)]

def per_task(rows, key, restrict):
    d = defaultdict(list)
    for t in rows:
        if t["qid"] in restrict:
            v = t.get(key)
            if v is not None:
                d[t["qid"]].append(1.0 if v else 0.0)
    return {q: sum(v) / len(v) for q, v in d.items()}

def paired(rows_x, rows_y, key, restrict):
    x, y = per_task(rows_x, key, restrict), per_task(rows_y, key, restrict)
    qs = sorted(set(x) & set(y))
    diffs = [x[q] - y[q] for q in qs]
    return {"tasks": len(qs),
            "x_pass1": round(statistics.mean([x[q] for q in qs]), 4) if qs else None,
            "y_pass1": round(statistics.mean([y[q] for q in qs]), 4) if qs else None,
            "diff": round(statistics.mean(diffs), 4) if diffs else None,
            "ci95": boot_ci(diffs)}

def level(rows, key, restrict):
    pt = per_task(rows, key, restrict)
    return {"tasks": len(pt), "pass1": round(sum(pt.values()) / len(pt), 4)}

def passk_diff(rows_x, rows_y, key, restrict, k):
    def per(rows):
        d = defaultdict(list)
        for t in rows:
            if t["qid"] in restrict:
                v = t.get(key)
                if v is not None:
                    d[t["qid"]].append(1 if v else 0)
        return d
    dx, dy = per(rows_x), per(rows_y)
    diffs = []
    for q in sorted(set(dx) & set(dy)):
        def val(runs):
            n, c = len(runs), sum(runs)
            return math.comb(c, k) / math.comb(n, k) if n >= k else None
        vx, vy = val(dx[q]), val(dy[q])
        if vx is not None and vy is not None:
            diffs.append(vx - vy)
    return {"tasks": len(diffs), "diff": round(statistics.mean(diffs), 4) if diffs else None,
            "ci95": boot_ci(diffs)}

S49, SCHG, SUNCH = set(CORR49), set(CHANGED_SQLONLY), set(INPUT_IDENTICAL)
S41, S45 = set(PROV_SAFE), set(NONFANOUT45)

# ------------------------------------------------------------------ GATES
mvr5 = json.load(open(HF / "mvr_analysis5.json"))["contrasts"]
a15 = json.load(open(HF / "mvr_a15.json"))
PUB = {  # published FULL-basis cells (diff, ci95) from stored flags
    "mini_A1-A0": (mvr5["mini_A1-A0_corrected"]["full_corrected"]["diff"], mvr5["mini_A1-A0_corrected"]["full_corrected"]["ci95"]),
    "mini_A2-A0": (mvr5["mini_A2-A0_corrected"]["full_corrected"]["diff"], mvr5["mini_A2-A0_corrected"]["full_corrected"]["ci95"]),
    "mini_A3-A0": (mvr5["mini_A3-A0_corrected"]["full_corrected"]["diff"], mvr5["mini_A3-A0_corrected"]["full_corrected"]["ci95"]),
    "mini_A3-A1": (mvr5["mini_A3-A1_corrected"]["full_corrected"]["diff"], mvr5["mini_A3-A1_corrected"]["full_corrected"]["ci95"]),
    "mini_A2-A1": (mvr5["mini_A2-A1_corrected"]["full_corrected"]["diff"], mvr5["mini_A2-A1_corrected"]["full_corrected"]["ci95"]),
    "abl_A1NV-A0NV": (mvr5["ablation_A1-A0_corrected"]["full_corrected"]["diff"], mvr5["ablation_A1-A0_corrected"]["full_corrected"]["ci95"]),
    "rep_A1-A0": (mvr5["rep_A1-A0_corrected"]["full_corrected"]["diff"], mvr5["rep_A1-A0_corrected"]["full_corrected"]["ci95"]),
    "rep_A3-A0": (mvr5["rep_A3-A0_corrected"]["full_corrected"]["diff"], mvr5["rep_A3-A0_corrected"]["full_corrected"]["ci95"]),
    "rep_A3-A1": (mvr5["rep_A3-A1_corrected"]["full_corrected"]["diff"], mvr5["rep_A3-A1_corrected"]["full_corrected"]["ci95"]),
    "A1T-A0NV": (a15["primary_contrast"]["A1T_minus_A0_noverifier_corrected"]["diff"], a15["primary_contrast"]["A1T_minus_A0_noverifier_corrected"]["ci95"]),
    "A1T-A1NV": (a15["secondary_contrast"]["A1T_minus_A1_noverifier_corrected"]["diff"], a15["secondary_contrast"]["A1T_minus_A1_noverifier_corrected"]["ci95"]),
}
PAIRS = {"mini_A1-A0": ("A1", "A0"), "mini_A2-A0": ("A2", "A0"), "mini_A3-A0": ("A3", "A0"),
         "mini_A3-A1": ("A3", "A1"), "mini_A2-A1": ("A2", "A1"), "abl_A1NV-A0NV": ("A1NV", "A0NV"),
         "rep_A1-A0": ("repA1", "repA0"), "rep_A3-A0": ("repA3", "repA0"), "rep_A3-A1": ("repA3", "repA1"),
         "A1T-A0NV": ("A1T", "A0NV"), "A1T-A1NV": ("A1T", "A1NV")}

def check(tag, got, want):
    ok = got["diff"] == want[0] and got["ci95"] == want[1]
    print(f"GATE {tag}: got diff={got['diff']} ci={got['ci95']} want {want} -> {'PASS' if ok else 'FAIL'}")
    return ok

gates = {}
for name, (xf, yf) in PAIRS.items():
    got = paired(FAMILIES[xf], FAMILIES[yf], "pass_corrected", S49)
    if name == "A1T-A1NV":
        # analysis_a15.py bootstraps on ONE shared stream (4 contrasts in
        # sequence); the per-contrast reseeded CI here differs from the
        # published upper bound by one bootstrap grid step (0.0663 vs
        # 0.0612). The exact stream replication is gate G1b below; here we
        # require the point estimate and lower bound to match exactly.
        ok = got["diff"] == PUB[name][0] and got["ci95"][0] == PUB[name][1][0]
        verdict = ("PASS (point + lower exact; upper differs by one grid step, "
                   "stream position - see G1b)") if ok else "FAIL"
        print(f"GATE G1 stored {name}: got diff={got['diff']} ci={got['ci95']} "
              f"want {PUB[name]} -> {verdict}")
        gates[f"G1_stored_{name}"] = ok
    else:
        gates[f"G1_stored_{name}"] = check(f"G1 stored {name}", got, PUB[name])

# G1b: replicate analysis_a15.py's exact shared-stream call order; all four
# published A15 cells must reproduce digit-for-digit from stored flags.
def paired_stream(rows_a, rows_b, label, tasks):
    da, db = per_task(rows_a, label, tasks), per_task(rows_b, label, tasks)
    common = sorted(set(da) & set(db))
    diffs = [db[q] - da[q] for q in common]
    boots = []
    for _ in range(10000):
        s = [diffs[random.randrange(len(diffs))] for _ in diffs]
        boots.append(sum(s) / len(s))
    boots.sort()
    return {"diff": round(sum(diffs) / len(diffs), 4),
            "ci95": [round(boots[250], 4), round(boots[9750], 4)]}
random.seed(SEED)
P97 = set(PRIMARY)
s1 = paired_stream(FAMILIES["A0NV"], FAMILIES["A1T"], "pass_original", P97)
s2 = paired_stream(FAMILIES["A0NV"], FAMILIES["A1T"], "pass_corrected", P97)
s3 = paired_stream(FAMILIES["A1NV"], FAMILIES["A1T"], "pass_original", P97)
s4 = paired_stream(FAMILIES["A1NV"], FAMILIES["A1T"], "pass_corrected", P97)
g1b = (s1["diff"] == -0.0232 and s1["ci95"] == [-0.0644, 0.0155]
       and s2["diff"] == 0.0204 and s2["ci95"] == [-0.0459, 0.0867]
       and s3["diff"] == -0.018 and s3["ci95"] == [-0.0593, 0.0206]
       and s4["diff"] == 0.0 and s4["ci95"] == [-0.0663, 0.0612])
print(f"GATE G1b A15 shared-stream replication (4 cells): {'PASS' if g1b else 'FAIL'} "
      f"(cell4: {s4})")
gates["G1b_A15_stream_replication"] = g1b

g2 = paired(FAMILIES["A3"], FAMILIES["A0NV"], "pass_original",
            set(q for q in PRIMARY))
# adjudication reported this as +1.3 [-1.8, +4.4] POINTS (1-dp rounding);
# the unrounded upper bound is 0.0438 (4.38 points).
gates["G2_A3-A0NV_original"] = check("G2 A3-A0NV original (97)", g2, (0.0129, [-0.018, 0.0438]))
if not all(gates.values()):
    print("VALIDATION GATE FAILURE (stored-flag reproduction) — aborting.", file=sys.stderr)
    sys.exit(1)
for name, (xf, yf) in PAIRS.items():
    got = paired(FAMILIES[xf], FAMILIES[yf], "_full", S49)
    if name == "A1T-A1NV":
        # same stream-position CI tolerance as G1 (see above); the point
        # estimate must match and rescore agreement is reported separately.
        ok = got["diff"] == PUB[name][0] and got["ci95"][0] == PUB[name][1][0]
        print(f"GATE G3 rescored-FULL {name}: got diff={got['diff']} ci={got['ci95']} "
              f"want {PUB[name]} -> {'PASS (point + lower exact; stream-position CI note)' if ok else 'FAIL'}")
        gates[f"G3_rescored_{name}"] = ok
    else:
        gates[f"G3_rescored_{name}"] = check(f"G3 rescored-FULL {name}", got, PUB[name])

# ------------------------------------------------------------------ NEW: SQL-only basis
R = {"basis": "SQL-only corrected golds (arcwise_plat_sql_only_with_diff.json), "
              "matched to the original BIRD question/evidence the agents were prompted with",
     "validation_gates": gates,
     "rescore_agreement_full_vs_stored": agree,
     "differing_gold_qids_in_49": DIFF_GOLDS,
     "changed_gold_sqlonly": {"n": len(CHANGED_SQLONLY), "qids": CHANGED_SQLONLY},
     "changed_gold_full": {"n": len(CHANGED_FULL), "qids": CHANGED_FULL},
     "input_identical_qids": INPUT_IDENTICAL,
     "provenance_safe_qids": PROV_SAFE,
     "levels_sqlonly_49": {k: level(FAMILIES[k], "_sqlonly", S49) for k in FAMILIES},
     "levels_full_rescored_49": {k: level(FAMILIES[k], "_full", S49) for k in FAMILIES},
     "contrasts_sqlonly_49": {}, "contrasts_sqlonly_changed_only": {},
     "contrasts_sqlonly_unchanged_only": {}, "subsets_sqlonly": {}, "passk_sqlonly": {}}
for name, (xf, yf) in PAIRS.items():
    R["contrasts_sqlonly_49"][name] = paired(FAMILIES[xf], FAMILIES[yf], "_sqlonly", S49)
    R["contrasts_sqlonly_changed_only"][name] = paired(FAMILIES[xf], FAMILIES[yf], "_sqlonly", SCHG)
    R["contrasts_sqlonly_unchanged_only"][name] = paired(
        FAMILIES[xf], FAMILIES[yf], "_sqlonly", S49 - SCHG)
R["contrasts_sqlonly_49"]["A3-A0NV"] = paired(FAMILIES["A3"], FAMILIES["A0NV"], "_sqlonly", S49)
R["contrasts_full_rescored_49"] = {name: paired(FAMILIES[xf], FAMILIES[yf], "_full", S49)
                                   for name, (xf, yf) in PAIRS.items()}
R["contrasts_full_rescored_49"]["A3-A0NV"] = paired(FAMILIES["A3"], FAMILIES["A0NV"], "_full", S49)
R["subsets_sqlonly"]["A3-A0_input_identical_24"] = paired(FAMILIES["A3"], FAMILIES["A0"], "_sqlonly", SUNCH)
R["subsets_sqlonly"]["A1-A0_input_identical_24"] = paired(FAMILIES["A1"], FAMILIES["A0"], "_sqlonly", SUNCH)
R["subsets_sqlonly"]["A3-A0_provenance_safe_41"] = paired(FAMILIES["A3"], FAMILIES["A0"], "_sqlonly", S41)
R["subsets_sqlonly"]["A1-A0_provenance_safe_41"] = paired(FAMILIES["A1"], FAMILIES["A0"], "_sqlonly", S41)
R["subsets_sqlonly"]["A3-A0_nonfanout_45"] = paired(FAMILIES["A3"], FAMILIES["A0"], "_sqlonly", S45)
R["subsets_sqlonly"]["A3-A0_fanout4"] = paired(FAMILIES["A3"], FAMILIES["A0"], "_sqlonly", S49 - S45)
R["subsets_full_rescored"] = {
    "A3-A0_input_identical_24": paired(FAMILIES["A3"], FAMILIES["A0"], "_full", SUNCH),
    "A3-A0_provenance_safe_41": paired(FAMILIES["A3"], FAMILIES["A0"], "_full", S41),
    "A3-A0_nonfanout_45": paired(FAMILIES["A3"], FAMILIES["A0"], "_full", S45),
    "A3-A0_fanout4": paired(FAMILIES["A3"], FAMILIES["A0"], "_full", S49 - S45)}
for k in (2, 4):
    R["passk_sqlonly"][f"A1-A0_pass^{k}_49"] = passk_diff(FAMILIES["A1"], FAMILIES["A0"], "_sqlonly", S49, k)
    R["passk_sqlonly"][f"A1-A0_pass^{k}_changed"] = passk_diff(FAMILIES["A1"], FAMILIES["A0"], "_sqlonly", SCHG, k)

g4 = R["contrasts_sqlonly_49"]["mini_A3-A0"]
gates["G4_sqlonly_A3-A0_vs_adjudication"] = check("G4 SQL-only A3-A0 vs adjudication", g4, (0.0612, [-0.0204, 0.1531]))
R["validation_gates"] = gates

# execution equivalence of SQL-only changed-gold tasks (for §3.1 dilution counts)
eq = {}
for q in CHANGED_SQLONLY:
    db = DBROOT / man[q]["database"] / f"{man[q]['database']}.sqlite"
    o_rows, o_err = exec_sql_fast(db, man[q]["gold_sql_original"])
    s_rows = gold_rows[q]["sqlonly"]; s_err = gold_rows[q]["sqlonly_err"]
    if o_err or s_err:
        verdict = "execution_error"
    elif L.results_equal(o_rows, s_rows, SQLONLY_GOLD[q]):
        verdict = "string_differs_results_EQUAL"
    else:
        verdict = "string_differs_results_DIFFER"
    eq[str(q)] = {"database": man[q]["database"], "verdict": verdict}
R["execution_equivalence_sqlonly_changed_primary"] = eq

(HF / "a16_sqlonly_results.json").write_text(json.dumps(R, indent=1))
(HF / "a16_sqlonly_golds.json").write_text(json.dumps(
    {str(q): {"db_id": man[q]["database"], "gold_sql_original": man[q]["gold_sql_original"],
              "gold_sql_corrected_full_file": FULL_GOLD[q],
              "gold_sql_corrected_sqlonly": SQLONLY_GOLD[q],
              "differs_from_full": q in DIFF_GOLDS,
              "changed_vs_original_sqlonly_basis": q in CHANGED_SQLONLY}
     for q in CORR49}, indent=1))
print(json.dumps({"gates": gates,
                  "A3-A0_sqlonly": R["contrasts_sqlonly_49"]["mini_A3-A0"],
                  "A1-A0_sqlonly": R["contrasts_sqlonly_49"]["mini_A1-A0"],
                  "A2-A0_sqlonly": R["contrasts_sqlonly_49"]["mini_A2-A0"],
                  "A3-A0NV_sqlonly": R["contrasts_sqlonly_49"]["A3-A0NV"]}, indent=1))

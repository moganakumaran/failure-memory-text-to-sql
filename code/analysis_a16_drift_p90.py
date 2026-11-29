#!/usr/bin/env python3
"""Amendment A16, Phases 1b+1c — drift contrasts under (i) the SQL-only
corrected-label basis and (ii) exclusion of the 9 semantically defective
drift tasks (Paper #1 fix programme, 2026-11-24).

1b: the A6 drift-adjusted corrected golds were derived from Jin et al.'s FULL
corrections file. Here the A6 transform procedure (mvr_analysis6_rescore.py,
mirrored exactly: same transforms, same fallbacks, same executor) is applied
to the SQL-only corrected golds (arcwise_plat_sql_only_with_diff.json), the
basis matched to the original inputs the agents were prompted with, and all
drift contrasts are recomputed.

1c: the verified adjudication (2026-11-24) established by direct execution
that 9 of the 60 drift tasks are semantically defective as posed — the
unit-change operator scaled an ID/join-key column on one side of a join only,
severing it (q1025, q1030, q1032, q846, q847, q1157: drifted gold result
EMPTY; q862: intended count 12 collapses to 0), and two category merges
removed the category the question explicitly targets (q1471: EUR merged into
CZK while the question asks the EUR:CZK ratio; q98: the weekly issuance
category merged away). All drift contrasts are therefore also computed on
the remaining 51 tasks ("clean-51"), on original labels and on both
corrected bases.

Estimators mirror analysis_a14.py / mvr_analysis6_rescore.py (per-task
run-mean pass@1, paired task-level bootstrap, 10,000 resamples). Point
estimates are RNG-free. Two CI conventions appear, labelled in the output:
  - "a6_stream": the FULL-basis, 60-task contrasts are computed FIRST, in
    mvr_analysis6_rescore.py's exact call order on its single seeded stream,
    so the validation gate can compare CIs digit-for-digit with
    mvr_analysis6.json.
  - "reseeded": every other contrast reseeds random.seed(20261122) before
    its own bootstrap (the mvr_analysis5 / analysis_b02_subset convention).

VALIDATION GATES (abort before writing outputs if any fails):
  V1  FULL-basis adjusted gold SQL == mvr_drift_adjusted_corrected_golds.jsonl
      for all 60 tasks (transform procedure reproduced exactly).
  V2  FULL-basis 60-task "new" contrasts (a6_stream CIs) == mvr_analysis6.json:
      paired drift effect, A1-A0, A4-A0, A4-A1, and the silent-subset cells.
  V3  original-label sanity contrasts == mvr_analysis6.json sanity cells.

Outputs: a16_analysis_drift.json, a16_drift_adjusted_sqlonly_golds.jsonl
"""
import csv, json, glob, random, re, sys, pathlib
from collections import defaultdict

HF = pathlib.Path(__file__).parent
sys.path.insert(0, str(HF))
import pilot_lib as L

random.seed(20261122)
GOLD_LIMIT, PRED_LIMIT = 20.0, 90.0  # A16-p90: see note below

import sqlite3, time
"""
PRED_LIMIT NOTE (2026-11-24, added for the p90 rerun): the as-written 15 s
prediction limit does NOT reproduce A6's published FULL-basis drift levels on
this VM. An A6-exact diagnostic (diag_drift2.py, same executor/limits, idle
machine) gives drifted A0 corrected-new 77/240 vs A6's 87/240 (A1 67 vs 76,
A4 75 vs 84); identity-op tasks agree 0/216 with stored flags, so the
executor is correct and the gap is concentrated in slow card_games
rename/recode predictions timing out at 15 s. Direct test: q346 A0 run1's
prediction takes 27.7 s on this VM and its result EQUALS the adjusted gold
(a true pass the 15 s limit scores as fail). A6's 15 s executions passed
these on 2026-11-23, i.e. on a faster/less-loaded machine state. This copy
therefore scores predictions with a 90 s limit — the same long limit A6
allowed golds — and the V2/V3 gates below test whether the 90 s-limit
pass pattern reproduces A6's published contrasts digit-for-digit. If the
gates pass, the A6 numbers stand as the 90 s-limit truth and the 15 s
levels are reported as a sensitivity. If they fail, the drift numbers stay
unpublished pending further diagnosis.
"""


def exec_sql_fast(db_path, sql, limit=10.0):
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.execute("PRAGMA cache_size=-65536")
    con.execute("PRAGMA temp_store=MEMORY")
    deadline = time.time() + limit
    con.set_progress_handler(lambda: 1 if time.time() > deadline else 0, 1000)
    try:
        rows = con.execute(sql).fetchmany(100000)
        return rows, None
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"
    finally:
        con.close()

DBROOT = HF / "datasets/bird/dev_20240627/dev_databases/dev_databases"
JIN = HF / "datasets/jin_corrected/text_to_sql_benchmarks/data"
sqlonly = {int(a["question_id"]): a["SQL"]
           for a in json.load(open(JIN / "arcwise_plat_sql_only_with_diff.json"))}

man = {int(r["source_task_id"]): r for r in csv.DictReader(open(HF / "manifest_v2.csv"))}
spec_rows = list(csv.DictReader(open(HF / "drift_spec.csv")))
spec = {int(r["qid"]): r for r in spec_rows}
SILENT = {q for q, r in spec.items() if r["drift_type"] == "silent"}
DEFECTIVE9 = {1025, 1030, 1032, 846, 847, 1157, 862, 1471, 98}
CLEAN51 = sorted(set(spec) - DEFECTIVE9)
SILENT_CLEAN = sorted(SILENT - DEFECTIVE9)
IDENTITY_OPS = {"data_unit_change", "schema_type_change",
                "temporal_grain_change", "null_semantics_change"}
BASES = {"full": lambda q: man[q]["gold_sql_corrected"],
         "sqlonly": lambda q: sqlonly[q]}

# ---------------------------------------------------------------- transforms
# (mirrored verbatim from mvr_analysis6_rescore.py, parameterised by gold text)
def parse_detail(op, detail):
    if op == "schema_column_rename":
        m = re.match(r"column (.+)\.(.+) renamed to (.+)$", detail)
        return {"table": m.group(1), "old": m.group(2), "new": m.group(3)}
    if op == "data_value_recode":
        left, right = detail.split("' recoded to '")
        v = left.split(": '", 1)[1]
        newv = right[:-1] if right.endswith("'") else right
        return {"old_literal": v, "new_literal": newv}
    if op == "category_merge":
        left, right = detail.split("' merged into '")
        gone = left.split(": '", 1)[1]
        keep = right[:-1] if right.endswith("'") else right
        return {"old_literal": gone, "new_literal": keep}
    return {}

LIT_RE = re.compile(r"'(?:[^']|'')*'")

def replace_outside_literals(sql, old, new):
    out, n, pos = [], 0, 0
    pat = re.compile(rf"\b{re.escape(old)}\b")
    for m in LIT_RE.finditer(sql):
        seg = sql[pos:m.start()]
        seg2, k = pat.subn(new, seg)
        n += k
        out.append(seg2); out.append(m.group(0)); pos = m.end()
    seg = sql[pos:]
    seg2, k = pat.subn(new, seg)
    n += k
    out.append(seg2)
    return "".join(out), n

def rename_alias_fallback(sql, table, old, new):
    quals = {table}
    for m in re.finditer(rf"(?:FROM|JOIN)\s+`?{re.escape(table)}`?\s+(?:AS\s+)?([A-Za-z_][A-Za-z0-9_]*)",
                         sql, re.I):
        quals.add(m.group(1))
    out, n = sql, 0
    for q in quals:
        for pat, rep in [(rf"(\b{re.escape(q)}\s*\.\s*`){re.escape(old)}(`)", rf"\g<1>{new}\g<2>"),
                         (rf'(\b{re.escape(q)}\s*\.\s*"){re.escape(old)}(")', rf"\g<1>{new}\g<2>"),
                         (rf"(\b{re.escape(q)}\s*\.\s*){re.escape(old)}\b", rf"\g<1>{new}")]:
            out, k = re.subn(pat, rep, out)
            n += k
    out2, k = replace_outside_literals(out, f"`{old}`", f"`{new}`")
    n += k
    return out2, n

def apply_transform(qid, corr):
    s = spec[qid]; op = s["operator"]
    p = parse_detail(op, s["detail"])
    if op in IDENTITY_OPS:
        return {"adjusted_sql": corr, "status": "identity",
                "note": f"build_drift.py leaves gold SQL unchanged for {op}", "params": p}
    if op == "schema_column_rename":
        adj, n = replace_outside_literals(corr, p["old"], p["new"])
        return {"adjusted_sql": adj, "status": "applied" if n else "failed-no-occurrence",
                "note": f"column {p['table']}.{p['old']} -> {p['new']}: {n} occurrence(s) replaced",
                "params": p, "n_replacements": n}
    if op in ("data_value_recode", "category_merge"):
        old_tok = f"'{p['old_literal']}'"
        new_tok = f"'{p['new_literal']}'"
        n = corr.count(old_tok)
        if n:
            return {"adjusted_sql": corr.replace(old_tok, new_tok), "status": "applied",
                    "note": f"literal {old_tok} -> {new_tok}: {n} occurrence(s) replaced",
                    "params": p, "n_replacements": n}
        esc_old = "'" + p["old_literal"].replace("'", "''") + "'"
        esc_new = "'" + p["new_literal"].replace("'", "''") + "'"
        n2 = corr.count(esc_old)
        if n2:
            return {"adjusted_sql": corr.replace(esc_old, esc_new), "status": "applied-escaped",
                    "note": f"literal (''-escaped form) replaced: {n2} occurrence(s)",
                    "params": p, "n_replacements": n2}
        return {"adjusted_sql": corr, "status": "noop-literal-absent",
                "note": f"corrected SQL does not contain literal {old_tok}; adjusted = corrected",
                "params": p, "n_replacements": 0}
    return {"adjusted_sql": corr, "status": "failed-unknown-operator", "note": op, "params": p}

def build_gold_records(basis):
    """Mirror of A6's gold phase for one basis. Returns records keyed by qid
    with adjusted SQL, its rows on the drifted DB, the unadjusted basis gold's
    rows on the drifted DB, and the basis gold's rows on the original DB."""
    gold_of = BASES[basis]
    recs = {}
    for qid in sorted(spec):
        s = spec[qid]; op = s["operator"]; db = s["database"]
        drift_db = pathlib.Path(s["drifted_db_path"])
        orig_db = DBROOT / db / f"{db}.sqlite"
        corr = gold_of(qid)
        tr = apply_transform(qid, corr)
        adj = tr["adjusted_sql"]
        print(f"[gold:{basis}] q{qid} {op}", flush=True)
        adj_rows, adj_err = exec_sql_fast(drift_db, adj, limit=GOLD_LIMIT)
        if adj_err and "interrupted" in adj_err:
            adj_rows, adj_err = exec_sql_fast(drift_db, adj, limit=90.0)
        if adj == corr:
            old_rows, old_err = adj_rows, adj_err
        else:
            old_rows, old_err = exec_sql_fast(drift_db, corr, limit=GOLD_LIMIT)
        orig_rows, orig_err = exec_sql_fast(orig_db, corr, limit=GOLD_LIMIT)
        validation = None
        if op == "schema_column_rename":
            if adj_err:
                validation = f"FAIL: adjusted gold does not execute on drifted DB: {adj_err}"
            elif orig_err:
                validation = f"UNCHECKABLE: corrected gold does not execute on original DB: {orig_err}"
            elif L.results_equal(adj_rows, orig_rows, adj):
                validation = "PASS: adjusted result on drifted DB == corrected result on original DB"
            else:
                validation = "FAIL: adjusted result on drifted DB != corrected result on original DB"
            if validation.startswith("FAIL"):
                fb, nf = rename_alias_fallback(corr, tr["params"]["table"],
                                               tr["params"]["old"], tr["params"]["new"])
                candidates = [("alias-restricted fallback", fb, nf),
                              ("identity (corrected SQL does not use the renamed column)", corr, 0)]
                for cand_name, cand_sql, cand_n in candidates:
                    if cand_sql == adj:
                        continue
                    fb_rows, fb_err = exec_sql_fast(drift_db, cand_sql, limit=GOLD_LIMIT)
                    if fb_err and "interrupted" in fb_err:
                        fb_rows, fb_err = exec_sql_fast(drift_db, cand_sql, limit=90.0)
                    if not fb_err and not orig_err and L.results_equal(fb_rows, orig_rows, cand_sql):
                        tr = dict(tr); tr["adjusted_sql"] = cand_sql
                        tr["note"] += (f" | global replace failed validation ({validation}); "
                                       f"{cand_name} used ({cand_n} replacements)")
                        tr["status"] = "applied-fallback"
                        adj, adj_rows, adj_err = cand_sql, fb_rows, fb_err
                        validation = (f"PASS ({cand_name}): adjusted result on drifted DB "
                                      f"== corrected result on original DB")
                        break
        recs[qid] = {"qid": qid, "database": db, "operator": op, "drift_type": s["drift_type"],
                     "detail": s["detail"], "basis_corrected_sql": corr,
                     "adjusted_sql": adj, "transform_status": tr["status"],
                     "transform_note": tr["note"], "rename_validation": validation,
                     "exec_error_adjusted": adj_err,
                     "exec_error_oldgold_on_drifted": old_err,
                     "exec_error_corrected_on_original": orig_err,
                     "_adj_rows": adj_rows, "_old_rows": old_rows, "_orig_rows": orig_rows}
    return recs

gold = {b: build_gold_records(b) for b in BASES}

# ---------------------------------------------------------------- V1 gate
a6_golds = {}
for line in open(HF / "mvr_drift_adjusted_corrected_golds.jsonl"):
    r = json.loads(line)
    a6_golds[r["qid"]] = r
v1_bad = [q for q in sorted(spec) if gold["full"][q]["adjusted_sql"] != a6_golds[q]["adjusted_sql"]]
print("V1 FULL adjusted-gold text match vs A6:", "PASS (60/60)" if not v1_bad else f"FAIL {v1_bad}")
if v1_bad:
    print("V1 FAILED — transform procedure not reproduced; aborting.", file=sys.stderr)
    sys.exit(1)

# ---------------------------------------------------------------- traces
def load(pattern, phase=None, arm=None):
    rows = []
    for f in sorted(glob.glob(str(HF / pattern))):
        if "starved" in f or "smoke" in f:
            continue
        for l in open(f):
            t = json.loads(l)
            if phase and t.get("phase") != phase: continue
            if arm and t.get("arm") != arm: continue
            rows.append(t)
    return rows

drift_traces = load("traces_stage2_drift_run*.jsonl", phase="drift")
undrift_traces = load("traces_fix_ctrl_run*.jsonl", phase="undrifted", arm="A0")
assert len(drift_traces) == 720 and len(undrift_traces) == 240

# rescore: drift traces against each basis's ADJUSTED gold on the drifted DB;
# undrifted traces against each basis's UNADJUSTED gold on the original DB.
# FULL basis mirrors A6 exactly: identity-op drift traces and all undrifted
# traces carry their stored pass_corrected (definitional identity in A6);
# SQL-only basis is fully rescored for every task.
for t in drift_traces:
    qid = t["qid"]; op = spec[qid]["operator"]
    drift_db = pathlib.Path(spec[qid]["drifted_db_path"])
    pred_rows, _ = exec_sql_fast(drift_db, t["answer_sql"], limit=PRED_LIMIT)
    for b in BASES:
        gr = gold[b][qid]
        if b == "full" and op in IDENTITY_OPS:
            t["pass_full"] = t.get("pass_corrected")
        elif gr["_adj_rows"] is None:
            t["pass_" + b] = None
        else:
            t["pass_" + b] = L.results_equal(pred_rows, gr["_adj_rows"], gr["adjusted_sql"])
for t in undrift_traces:
    qid = t["qid"]
    orig_db = DBROOT / spec[qid]["database"] / f"{spec[qid]['database']}.sqlite"
    pred_rows, _ = exec_sql_fast(orig_db, t["answer_sql"], limit=PRED_LIMIT)
    t["pass_full"] = t.get("pass_corrected")  # A6 convention
    gr = gold["sqlonly"][qid]
    t["pass_sqlonly"] = (False if gr["_orig_rows"] is None else
                         L.results_equal(pred_rows, gr["_orig_rows"], gr["basis_corrected_sql"]))

# ---------------------------------------------------------------- estimators
def per_task(rows, label, tasks=None):
    d = defaultdict(list)
    for t in rows:
        if tasks is not None and t["qid"] not in tasks: continue
        v = t.get(label)
        if v is None: continue
        d[t["qid"]].append(1 if v else 0)
    return {q: sum(v) / len(v) for q, v in d.items()}

def paired_diff_stream(rows_a, rows_b, label, tasks=None):
    """A6 convention: consume the module-level RNG stream (no reseed)."""
    da, db = per_task(rows_a, label, tasks), per_task(rows_b, label, tasks)
    common = sorted(set(da) & set(db))
    diffs = [db[q] - da[q] for q in common]
    point = sum(diffs) / len(diffs)
    boots = []
    for _ in range(10000):
        s = [diffs[random.randrange(len(diffs))] for _ in diffs]
        boots.append(sum(s) / len(s))
    boots.sort()
    return {"tasks": len(common), "diff": round(point, 4),
            "ci95": [round(boots[250], 4), round(boots[9750], 4)]}

def paired_diff(rows_a, rows_b, label, tasks=None):
    random.seed(20261122)
    return paired_diff_stream(rows_a, rows_b, label, tasks)

def level(rows, label, tasks=None):
    pt = per_task(rows, label, tasks)
    return {"tasks": len(pt), "pass1": round(sum(pt.values()) / len(pt), 4)}

A0d = [t for t in drift_traces if t["arm"] == "A0"]
A1d = [t for t in drift_traces if t["arm"] == "A1"]
A4d = [t for t in drift_traces if t["arm"] == "A4"]

# ---- A6 call-order reproduction on the shared stream (gate V2/V3) ----
# mvr_analysis6_rescore.py built its contrasts dict in exactly this order;
# only paired_diff calls consume the stream.
random.seed(20261122)
G = {}
G["paired_drift_effect_A0_corrected_old"] = paired_diff_stream(undrift_traces, A0d, "pass_corrected")
G["paired_drift_effect_A0_corrected_new"] = paired_diff_stream(undrift_traces, A0d, "pass_full")
G["paired_drift_effect_A0_original_sanity"] = paired_diff_stream(undrift_traces, A0d, "pass_original")
G["A1_minus_A0_drift_corrected_old"] = paired_diff_stream(A0d, A1d, "pass_corrected")
G["A1_minus_A0_drift_corrected_new"] = paired_diff_stream(A0d, A1d, "pass_full")
G["A4_minus_A0_drift_corrected_old"] = paired_diff_stream(A0d, A4d, "pass_corrected")
G["A4_minus_A0_drift_corrected_new"] = paired_diff_stream(A0d, A4d, "pass_full")
G["A4_minus_A1_drift_corrected_old"] = paired_diff_stream(A1d, A4d, "pass_corrected")
G["A4_minus_A1_drift_corrected_new"] = paired_diff_stream(A1d, A4d, "pass_full")
G["A1_minus_A0_drift_original_sanity"] = paired_diff_stream(A0d, A1d, "pass_original")
G["A4_minus_A0_drift_original_sanity"] = paired_diff_stream(A0d, A4d, "pass_original")
G["A4_minus_A1_drift_original_sanity"] = paired_diff_stream(A1d, A4d, "pass_original")
G["paired_drift_effect_A0_corrected_old_silent"] = paired_diff_stream(undrift_traces, A0d, "pass_corrected", SILENT)
G["paired_drift_effect_A0_corrected_new_silent"] = paired_diff_stream(undrift_traces, A0d, "pass_full", SILENT)
G["A4_minus_A0_drift_corrected_old_silent"] = paired_diff_stream(A0d, A4d, "pass_corrected", SILENT)
G["A4_minus_A0_drift_corrected_new_silent"] = paired_diff_stream(A0d, A4d, "pass_full", SILENT)
G["A1_minus_A0_drift_corrected_old_silent"] = paired_diff_stream(A0d, A1d, "pass_corrected", SILENT)
G["A1_minus_A0_drift_corrected_new_silent"] = paired_diff_stream(A0d, A1d, "pass_full", SILENT)
G["A4_minus_A0_drift_original_silent_sanity"] = paired_diff_stream(A0d, A4d, "pass_original", SILENT)

a6 = json.load(open(HF / "mvr_analysis6.json"))["contrasts"]
gate = {}
for k, v in G.items():
    want = a6[k]
    ok = v["diff"] == want["diff"] and v["ci95"] == want["ci95"] and v["tasks"] == want["tasks"]
    gate[k] = {"got": v, "published": want, "match": ok}
    print(f"GATE {k}: {'PASS' if ok else 'FAIL'} got={v} published={want}")
if not all(g["match"] for g in gate.values()):
    print("V2/V3 GATE FAILURE — aborting before writing new numbers.", file=sys.stderr)
    sys.exit(1)

# ---- new contrasts (reseeded convention) ----
def block(label, tasks):
    return {
        "paired_drift_effect_A0": paired_diff(undrift_traces, A0d, label, tasks),
        "A1_minus_A0": paired_diff(A0d, A1d, label, tasks),
        "A4_minus_A0": paired_diff(A0d, A4d, label, tasks),
        "A4_minus_A1": paired_diff(A1d, A4d, label, tasks),
        "levels": {"undrifted_A0": level(undrift_traces, label, tasks),
                   "drifted_A0": level(A0d, label, tasks),
                   "drifted_A1": level(A1d, label, tasks),
                   "drifted_A4": level(A4d, label, tasks)},
    }

ALL60, C51 = set(spec), set(CLEAN51)
R = {"pred_limit_s": PRED_LIMIT, "gold_limit_s": GOLD_LIMIT,
     "validation": {"V1_adjusted_gold_text_60_of_60": True, "a6_contrast_reproduction": gate},
     "defective9": sorted(DEFECTIVE9), "clean51": CLEAN51,
     "silent_all": sorted(SILENT), "silent_clean": SILENT_CLEAN,
     "sqlonly_adjusted_gold_summary": {
         "executes_on_drifted": sum(1 for q in spec if gold["sqlonly"][q]["exec_error_adjusted"] is None),
         "exec_failures": [q for q in sorted(spec) if gold["sqlonly"][q]["exec_error_adjusted"] is not None],
         "rename_validation": {str(q): gold["sqlonly"][q]["rename_validation"] for q in sorted(spec)
                               if gold["sqlonly"][q]["rename_validation"]},
         "transform_status": {str(q): gold["sqlonly"][q]["transform_status"] for q in sorted(spec)}},
     "full_adjusted_gold_summary": {
         "executes_on_drifted": sum(1 for q in spec if gold["full"][q]["exec_error_adjusted"] is None)},
     "bases": {}}
for b, label in (("original", "pass_original"), ("full_adjusted", "pass_full"),
                 ("sqlonly_adjusted", "pass_sqlonly")):
    R["bases"][b] = {
        "all60": block(label, ALL60),
        "clean51": block(label, C51),
        "silent_all33": {
            "paired_drift_effect_A0": paired_diff(undrift_traces, A0d, label, SILENT),
            "A1_minus_A0": paired_diff(A0d, A1d, label, SILENT),
            "A4_minus_A0": paired_diff(A0d, A4d, label, SILENT)},
        "silent_clean24": {
            "paired_drift_effect_A0": paired_diff(undrift_traces, A0d, label, set(SILENT_CLEAN)),
            "A1_minus_A0": paired_diff(A0d, A1d, label, set(SILENT_CLEAN)),
            "A4_minus_A0": paired_diff(A0d, A4d, label, set(SILENT_CLEAN))},
    }

# changed-gold accounting under the SQL-only basis (for §3.1)
def normalize(sql):
    return re.sub(r"\s+", " ", (sql or "").strip().lower())
chg_so = sorted(q for q in spec if normalize(man[q]["gold_sql_original"]) != normalize(sqlonly[q]))
eq = {}
# execution equivalence: original gold rows vs SQL-only gold rows, original DB
for q in chg_so:
    orig_db = DBROOT / spec[q]["database"] / f"{spec[q]['database']}.sqlite"
    o_rows, o_err = exec_sql_fast(orig_db, man[q]["gold_sql_original"], limit=GOLD_LIMIT)
    s_rows, s_err = gold["sqlonly"][q]["_orig_rows"], gold["sqlonly"][q]["exec_error_corrected_on_original"]
    if o_err or s_err:
        verdict = "execution_error"
    elif L.results_equal(o_rows, s_rows, sqlonly[q]):
        verdict = "string_differs_results_EQUAL"
    else:
        verdict = "string_differs_results_DIFFER"
    eq[str(q)] = {"database": spec[q]["database"], "verdict": verdict}
R["changed_gold_sqlonly_drift"] = {"n": len(chg_so), "qids": chg_so,
                                   "execution_equivalence": eq}

with open(HF / "a16_drift_adjusted_sqlonly_golds.jsonl", "w") as f:
    for qid in sorted(spec):
        g = gold["sqlonly"][qid]
        f.write(json.dumps({k: v for k, v in g.items() if not k.startswith("_")}) + "\n")
json.dump(R, open(HF / "a16_analysis_drift.json", "w"), indent=1)
print(json.dumps({"sqlonly_all60_drift_effect": R["bases"]["sqlonly_adjusted"]["all60"]["paired_drift_effect_A0"],
                  "sqlonly_clean51_drift_effect": R["bases"]["sqlonly_adjusted"]["clean51"]["paired_drift_effect_A0"],
                  "orig_clean51_drift_effect": R["bases"]["original"]["clean51"]["paired_drift_effect_A0"],
                  "sqlonly_clean51_A4-A0": R["bases"]["sqlonly_adjusted"]["clean51"]["A4_minus_A0"],
                  "orig_clean51_A4-A0": R["bases"]["original"]["clean51"]["A4_minus_A0"]}, indent=1))

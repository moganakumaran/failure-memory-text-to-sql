#!/usr/bin/env python3
"""Full-file Jin corrections diff for Paper #1 (manuscript §3.1 check).

Question: of the 498 tasks that have a Jin corrected label, the manuscript
prints "184 with SQL differing from the original gold under the SQL-only
corrections" and "220 differ under the full-corrections file". This script
verifies or refutes both counts over the FULL files (not just the 49-task
corrected subset used elsewhere).

Comparison method (the project's own, copied verbatim):
  analysis_a16_sqlonly_repeated.py and mvr_analysis5_changed_gold.py both
  define, for "changed vs original" comparisons,

      def normalize(sql):
          return re.sub(r"\\s+", " ", (sql or "").strip().lower())

  i.e. lowercase, strip leading/trailing whitespace, and collapse every
  whitespace run to a single space; two SQL strings "differ" iff their
  normalized forms are unequal. build_manifest.py itself performs no
  SQL-equality comparison (it only imports a["SQL"] from the FULL file as
  gold_sql_corrected), so the changed-gold definition comes from the two
  analysis scripts above.

  Note on FULL-vs-SQL-only: analysis_a16_sqlonly_repeated.py computed that
  particular comparison with RAW exact-string inequality
  (FULL_GOLD[q] != SQLONLY_GOLD[q]). This script therefore reports BOTH
  the normalized and the raw exact-string counts for every comparison, so
  the sensitivity is documented; the headline verdict on 184/220 uses the
  normalized (project changed-gold) method.

Cross-check (gate): restricted to the 49-task corrected subset, the
normalized method must reproduce a16_sqlonly_results.json:
  changed_gold_sqlonly n=15, changed_gold_full n=20, and the raw
  FULL-vs-SQL-only differing set must equal
  differing_gold_qids_in_49 = [92, 242, 356, 557, 1094, 1155, 1209, 1243].
The 49 are reconstructed exactly as in analysis_a16_sqlonly_repeated.py:
session2_qid values in splits_repeated.csv minus the recall controls
{850, 1326, 1479}, filtered to manifest_v2.csv rows with
label_status == "L1" and a non-empty gold_sql_corrected. The script also
verifies that manifest_v2's gold_sql_original equals the BIRD dev SQL and
its gold_sql_corrected equals the FULL file's SQL for every joined task,
so using dev.json as the original-gold source (as this script does for
the full-file counts) is identical to the A16 basis on the 49.

Inputs (relative to this file's directory):
  datasets/jin_corrected/text_to_sql_benchmarks/data/arcwise_plat_full_with_diff.json
  datasets/jin_corrected/text_to_sql_benchmarks/data/arcwise_plat_sql_only_with_diff.json
  datasets/bird/dev_20240627/dev.json
  a16_sqlonly_results.json, manifest_v2.csv, splits_repeated.csv

Output: jin_full_diff_results.json (this directory). No model calls.
"""
import csv, json, pathlib, re, sys

HF = pathlib.Path(__file__).parent
JIN_DIR = HF / "datasets/jin_corrected/text_to_sql_benchmarks/data"
FULL_PATH = JIN_DIR / "arcwise_plat_full_with_diff.json"
SQLONLY_PATH = JIN_DIR / "arcwise_plat_sql_only_with_diff.json"
BIRD_PATH = HF / "datasets/bird/dev_20240627/dev.json"
A16_PATH = HF / "a16_sqlonly_results.json"
OUT_PATH = HF / "jin_full_diff_results.json"

CLAIMED_SQLONLY_DIFFERING = 184
CLAIMED_FULL_DIFFERING = 220
RECALL_CONTROL = {850, 1326, 1479}


def normalize(sql):
    """Project comparison (analysis_a16_sqlonly_repeated.py /
    mvr_analysis5_changed_gold.py): lowercase + strip + collapse
    whitespace runs to a single space."""
    return re.sub(r"\s+", " ", (sql or "").strip().lower())


def differing(qids, sql_a, sql_b, method):
    """qids whose SQL differs under `method` ('normalized' or 'raw')."""
    if method == "normalized":
        return sorted(q for q in qids if normalize(sql_a(q)) != normalize(sql_b(q)))
    if method == "raw":
        return sorted(q for q in qids if sql_a(q) != sql_b(q))
    raise ValueError(method)


def block(qids, sql_a, sql_b):
    norm = differing(qids, sql_a, sql_b, "normalized")
    raw = differing(qids, sql_a, sql_b, "raw")
    return {
        "normalized": {"n": len(norm), "qids": norm},
        "raw_exact_string": {"n": len(raw), "qids": raw},
        "raw_only_qids (differ raw, same normalized)": sorted(set(raw) - set(norm)),
        "normalized_only_qids (differ normalized, same raw)": sorted(set(norm) - set(raw)),
    }


def main():
    bird = {int(x["question_id"]): x for x in json.load(open(BIRD_PATH))}
    full = {int(a["question_id"]): a for a in json.load(open(FULL_PATH))}
    sqlonly = {int(a["question_id"]): a for a in json.load(open(SQLONLY_PATH))}
    a16 = json.load(open(A16_PATH))

    # ---- 498 id-set check -------------------------------------------------
    full_ids, sqlonly_ids, bird_ids = set(full), set(sqlonly), set(bird)
    joined = sorted(full_ids & sqlonly_ids & bird_ids)
    id_set_check = {
        "full_file_n_ids": len(full_ids),
        "sqlonly_file_n_ids": len(sqlonly_ids),
        "bird_dev_n_ids": len(bird_ids),
        "full_ids_equal_sqlonly_ids": full_ids == sqlonly_ids,
        "full_minus_sqlonly_ids": sorted(full_ids - sqlonly_ids),
        "sqlonly_minus_full_ids": sorted(sqlonly_ids - full_ids),
        "jin_ids_not_in_bird": sorted((full_ids | sqlonly_ids) - bird_ids),
        "joined_498_n": len(joined),
        "joined_498_qids": joined,
    }

    # ---- manifest equivalence (so dev.json == A16's original basis) -----
    man = {int(r["source_task_id"]): r for r in csv.DictReader(open(HF / "manifest_v2.csv"))
           if r["source_task_id"].isdigit()}
    manifest_check = {
        "gold_sql_original_vs_bird_dev_mismatch_qids":
            sorted(q for q in joined if man[q]["gold_sql_original"] != bird[q]["SQL"]),
        "gold_sql_corrected_vs_full_file_mismatch_qids":
            sorted(q for q in joined if man[q]["gold_sql_corrected"] != full[q]["SQL"]),
    }

    # ---- full-file (498) counts ------------------------------------------
    orig = lambda q: bird[q]["SQL"]          # noqa: E731
    full_sql = lambda q: full[q]["SQL"]      # noqa: E731
    sqlonly_sql = lambda q: sqlonly[q]["SQL"]  # noqa: E731
    full_file = {
        "sqlonly_vs_original": block(joined, orig, sqlonly_sql),
        "full_vs_original": block(joined, orig, full_sql),
        "full_vs_sqlonly": block(joined, sqlonly_sql, full_sql),
    }

    # ---- 49-task subset cross-check --------------------------------------
    pairs = list(csv.DictReader(open(HF / "splits_repeated.csv")))
    primary = sorted({int(p["session2_qid"]) for p in pairs} - RECALL_CONTROL)
    corr49 = sorted(q for q in primary
                    if man[q]["label_status"] == "L1" and man[q]["gold_sql_corrected"])
    sub_sqlonly = block(corr49, orig, sqlonly_sql)
    sub_full = block(corr49, orig, full_sql)
    sub_full_vs_sqlonly = block(corr49, sqlonly_sql, full_sql)
    expected_sqlonly_qids = a16["changed_gold_sqlonly"]["qids"]
    expected_full_qids = a16["changed_gold_full"]["qids"]
    expected_differing = a16["differing_gold_qids_in_49"]
    cross_check = {
        "corr49_n": len(corr49),
        "corr49_qids": corr49,
        "corr49_equals_provenance_safe_union_differing_in_a16":
            corr49 == sorted(set(a16["provenance_safe_qids"]) | set(expected_differing)),
        "sqlonly_vs_original": sub_sqlonly,
        "full_vs_original": sub_full,
        "full_vs_sqlonly": sub_full_vs_sqlonly,
        "expected_from_a16_sqlonly_results": {
            "changed_gold_sqlonly_n": a16["changed_gold_sqlonly"]["n"],
            "changed_gold_sqlonly_qids": expected_sqlonly_qids,
            "changed_gold_full_n": a16["changed_gold_full"]["n"],
            "changed_gold_full_qids": expected_full_qids,
            "differing_gold_qids_in_49": expected_differing,
        },
        "reproduces_changed_sqlonly_15":
            sub_sqlonly["normalized"]["n"] == a16["changed_gold_sqlonly"]["n"] == 15
            and sub_sqlonly["normalized"]["qids"] == expected_sqlonly_qids,
        "reproduces_changed_full_20":
            sub_full["normalized"]["n"] == a16["changed_gold_full"]["n"] == 20
            and sub_full["normalized"]["qids"] == expected_full_qids,
        "reproduces_differing_8_raw":
            sub_full_vs_sqlonly["raw_exact_string"]["qids"] == expected_differing,
        "reproduces_differing_8_normalized":
            sub_full_vs_sqlonly["normalized"]["qids"] == expected_differing,
    }
    cross_check["PASS"] = bool(
        cross_check["corr49_n"] == 49
        and cross_check["reproduces_changed_sqlonly_15"]
        and cross_check["reproduces_changed_full_20"]
        and cross_check["reproduces_differing_8_raw"]
        and cross_check["reproduces_differing_8_normalized"])

    # ---- FULL-vs-SQL-only (498) relation to the 49-subset differing set --
    fvso_norm = full_file["full_vs_sqlonly"]["normalized"]["qids"]
    fvso_raw = full_file["full_vs_sqlonly"]["raw_exact_string"]["qids"]
    full_vs_sqlonly_relation = {
        "n_normalized": len(fvso_norm),
        "n_raw_exact_string": len(fvso_raw),
        "qids_normalized": fvso_norm,
        "qids_raw_exact_string": fvso_raw,
        "normalized_set_equals_raw_set": fvso_norm == fvso_raw,
        "differing_set_in_49": expected_differing,
        "differing_set_in_49_is_subset_of_498_set":
            set(expected_differing) <= set(fvso_norm) and set(expected_differing) <= set(fvso_raw),
        "in_498_set_but_not_in_49_subset_n": len(set(fvso_norm) - set(expected_differing)),
        "in_498_set_but_not_in_49_subset_qids": sorted(set(fvso_norm) - set(expected_differing)),
    }

    # ---- verdict on the manuscript's 184 / 220 ----------------------------
    n_sqlonly = full_file["sqlonly_vs_original"]["normalized"]["n"]
    n_full = full_file["full_vs_original"]["normalized"]["n"]
    verdict = {
        "comparison_method_for_verdict":
            "normalized: re.sub(r'\\s+', ' ', sql.strip().lower()) applied to both "
            "sides; differing iff normalized forms unequal (project method from "
            "analysis_a16_sqlonly_repeated.py / mvr_analysis5_changed_gold.py, "
            "changed-gold comparisons). FULL-vs-SQL-only in A16 used raw exact "
            "inequality; both methods are reported for every comparison.",
        "claimed_sqlonly_differing": CLAIMED_SQLONLY_DIFFERING,
        "computed_sqlonly_differing_normalized": n_sqlonly,
        "computed_sqlonly_differing_raw_exact_string":
            full_file["sqlonly_vs_original"]["raw_exact_string"]["n"],
        "sqlonly_claim_correct_under_project_method": n_sqlonly == CLAIMED_SQLONLY_DIFFERING,
        "claimed_full_differing": CLAIMED_FULL_DIFFERING,
        "computed_full_differing_normalized": n_full,
        "computed_full_differing_raw_exact_string":
            full_file["full_vs_original"]["raw_exact_string"]["n"],
        "full_claim_correct_under_project_method": n_full == CLAIMED_FULL_DIFFERING,
    }
    verdict["both_claims_correct_under_project_method"] = bool(
        verdict["sqlonly_claim_correct_under_project_method"]
        and verdict["full_claim_correct_under_project_method"])

    results = {
        "task": "Full-file Jin corrections diff: verify manuscript §3.1 counts "
                "184 (SQL-only differing) and 220 (FULL differing) of 498.",
        "sources": {
            "full_corrections": str(FULL_PATH.relative_to(HF)),
            "sqlonly_corrections": str(SQLONLY_PATH.relative_to(HF)),
            "bird_dev_original_golds": str(BIRD_PATH.relative_to(HF)),
            "cross_check_reference": "a16_sqlonly_results.json",
            "comparison_method_source_files": [
                "analysis_a16_sqlonly_repeated.py (normalize(); CHANGED_SQLONLY / "
                "CHANGED_FULL use normalize, DIFF_GOLDS uses raw !=)",
                "mvr_analysis5_changed_gold.py (same normalize())",
                "build_manifest.py (no SQL-equality comparison; imports FULL "
                "file SQL as gold_sql_corrected only)",
            ],
        },
        "id_set_check_498": id_set_check,
        "manifest_v2_equivalence_check": manifest_check,
        "full_file_498": full_file,
        "cross_check_49_subset": cross_check,
        "full_vs_sqlonly_498_relation_to_49": full_vs_sqlonly_relation,
        "verdict_on_manuscript_counts": verdict,
    }

    if not cross_check["PASS"]:
        print("CROSS-CHECK FAILURE on the 49-task subset — comparison method "
              "does not reproduce a16_sqlonly_results.json; NOT reporting "
              "full-file counts as valid.", file=sys.stderr)
        print(json.dumps(cross_check, indent=1), file=sys.stderr)
        OUT_PATH.write_text(json.dumps(results, indent=1))
        sys.exit(1)

    OUT_PATH.write_text(json.dumps(results, indent=1))
    print(json.dumps({
        "id_set_check": {k: v for k, v in id_set_check.items() if k != "joined_498_qids"},
        "manifest_check": manifest_check,
        "full_file_498_counts": {
            comp: {m: full_file[comp][m]["n"] for m in ("normalized", "raw_exact_string")}
            for comp in full_file},
        "cross_check_49_PASS": cross_check["PASS"],
        "cross_check_49_counts": {
            "sqlonly_normalized": sub_sqlonly["normalized"]["n"],
            "full_normalized": sub_full["normalized"]["n"],
            "full_vs_sqlonly_raw": sub_full_vs_sqlonly["raw_exact_string"]["n"],
            "full_vs_sqlonly_normalized": sub_full_vs_sqlonly["normalized"]["n"],
        },
        "full_vs_sqlonly_498_n": len(fvso_norm),
        "verdict": verdict,
    }, indent=1))


if __name__ == "__main__":
    main()

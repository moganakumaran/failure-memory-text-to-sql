#!/usr/bin/env python3
"""Amendment A18, arm A7: build the example pool from STORED A0 Session-1 traces.
Keeps (question, SQL) for trajectories the agent itself accepted (verifier ACCEPT or,
equivalently, accepted=True) with a non-empty answer_sql. Reads no gold field:
only qid, db_id, run_id, accepted, answer_sql are read from each trace; the question
text comes from BIRD dev.json (question only). Deterministic. Run from run/:
    python3 a18_pool.py   -> ../data/a18_examples.jsonl (+ prints sha256)"""
import json, glob, hashlib, pathlib, sys
HF = pathlib.Path(__file__).parent
sys.path.insert(0, str(HF))
import pilot_lib as L
DEV = {x["question_id"]: x for x in json.load(open(HF / "datasets/bird/dev_20240627/dev.json"))}
rows = []
for run in (1, 2):
    for f in sorted(glob.glob(str(HF / f"traces_stage1_A0_run{run}.jsonl"))):
        for line in open(f):
            if not line.strip():
                continue
            t = json.loads(line)
            if t["arm"] != "A0" or t["phase"] != "S1" or not t["accepted"] or not t["answer_sql"]:
                continue
            rows.append({"run_id": t["run_id"], "qid": t["qid"], "db_id": t["db_id"],
                         "intent": DEV[t["qid"]]["question"],
                         "schema_elements": sorted(L.tables_of(t["answer_sql"])),
                         "remediation_sql": t["answer_sql"]})
rows.sort(key=lambda r: (r["run_id"], r["qid"]))
out = HF / "a18_examples.jsonl"
out.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
print(f"wrote {out.name}: {len(rows)} examples; sha256 {hashlib.sha256(out.read_bytes()).hexdigest()}")

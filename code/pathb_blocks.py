#!/usr/bin/env python3
"""Amendment A17 (Path B): build the injected memory blocks for arms A5 and A6.

Deterministic, offline, no model calls. Run from the repository root:
    python3 code/pathb_blocks.py
Writes data/pathb_blocks.jsonl and prints its sha256 (recorded in A17 before any run).

A5 (oracle-paired; NOT a deployable memory -- gold enters the prompt by design):
    for each Session-2 task, ONE episode: its paired Session-1 task's question and the
    ORIGINAL BIRD gold SQL as the "Verified fix". Same header text as A1/A2's block, so
    only the CONTENT differs from the memory arms. Identical across runs.
A6 (placebo):
    for each (run, Session-2 task), k episodes (k = the number A1's similarity retrieval
    injected for the same run and task, 0-3) drawn without replacement from that
    run's verifier-on A1 Session-1 journal (traces/episodes_stage1_A1_run{n}.jsonl,
    phase S1), restricted to episodes from OTHER databases than the task's, rendered
    with A1's exact formatter (pilot_lib.episode_prompt_block, with_meta=True), so the
    injected-token footprint and format match A1 while the content is irrelevant.
    Seed per (run, qid): first 8 bytes of sha256("A17|<run_id>|<qid>").
"""
import csv, hashlib, json, pathlib, random, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "code"))
import pilot_lib as L

HEADER = ("\nRelevant past episodes from earlier tasks in this session "
          "(a failure the agent made, and the fix it found and verified by execution):")

man = {int(r["source_task_id"]): r for r in csv.DictReader(open(ROOT / "data/manifest_v2.csv"))
       if r["source_task_id"].isdigit()}
pairs = list(csv.DictReader(open(ROOT / "data/splits_repeated.csv")))
journal = {}
for n in range(1, 5):
    rid = f"run{n}"
    eps = []
    for line in open(ROOT / f"traces/episodes_stage1_A1_run{n}.jsonl"):
        e = json.loads(line)
        if e["phase"] == "S1" and e["arm"] == "A1" and e["run_id"] == rid:
            eps.append(e["episode"])
    journal[rid] = eps

# A6 episode count per (run, qid) = number of episodes A1's pre-generation similarity
# retrieval actually injected in the stored verifier-on A1 Session-2 trajectory
# (retrieved entries WITHOUT a 'stale' key; fingerprint-path entries are appended only
# after an execution error and are excluded), so the per-trajectory footprint matches.
a1_k = {}
for n in range(1, 5):
    for line in open(ROOT / f"traces/traces_stage1_A1_run{n}.jsonl"):
        t = json.loads(line)
        if t["phase"] == "S2":
            a1_k[(t["run_id"], t["qid"])] = sum(1 for r in t["retrieved"] if "stale" not in r)

out = []
for n in range(1, 5):
    rid = f"run{n}"
    for p in pairs:
        s2, s1, db = int(p["session2_qid"]), int(p["session1_qid"]), p["database"]
        m1 = man[s1]
        a5 = HEADER + f"\n- Task: {m1['question']}\n  Verified fix: {m1['gold_sql_original']}" + "\n"
        out.append({"arm": "A5", "run_id": rid, "qid": s2, "source_qid": s1, "block": a5})
        pool = [e for e in journal[rid] if e["db_id"] != db]
        seed = int.from_bytes(hashlib.sha256(f"A17|{rid}|{s2}".encode()).digest()[:8], "big")
        k = a1_k[(rid, s2)]
        picks = random.Random(seed).sample(pool, k)
        out.append({"arm": "A6", "run_id": rid, "qid": s2, "k_matched_to_A1": k,
                    "source_fingerprints": [e["fingerprint"] for e in picks],
                    "source_dbs": [e["db_id"] for e in picks],
                    "block": L.episode_prompt_block(picks, with_meta=True)})

path = ROOT / "data/pathb_blocks.jsonl"
with open(path, "w") as f:
    for r in out:
        f.write(json.dumps(r, sort_keys=True) + "\n")
digest = hashlib.sha256(path.read_bytes()).hexdigest()
a5_chars = sum(len(r["block"]) for r in out if r["arm"] == "A5") / sum(r["arm"] == "A5" for r in out)
a6_chars = sum(len(r["block"]) for r in out if r["arm"] == "A6") / sum(r["arm"] == "A6" for r in out)
print(f"wrote {path} ({len(out)} blocks) sha256={digest}")
print(f"mean block chars: A5={a5_chars:.0f}  A6={a6_chars:.0f}")

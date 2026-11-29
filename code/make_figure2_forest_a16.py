#!/usr/bin/env python3
"""Figure 2 (forest plot) for Paper #1 — Amendment A16 regeneration.

Same layout/style as the original generator (paper1-failure-memory-code/
make_figure1.py). Values updated under Amendment A16 (2026-11-24):
- Corrected-labels panels use the SQL-only basis
  (hidden_files/a16_sqlonly_results.json): repeated A1-A0 -0.5 [-5.6, +4.6],
  A2-A0 -4.1 [-10.2, +1.5], A3-A0 +8.2 [-1.0, +18.4], A3-A1 +8.7 [-1.0, +18.9];
  replication A1-A0 +3.6 [0.0, +8.7], A3-A0 +2.6 [-6.1, +11.2],
  A3-A1 -1.0 [-11.2, +9.2].
- Drift panel uses the clean-51 (9 defective tasks excluded), original labels
  (hidden_files/a16_analysis_drift.json): A1-A0 -5.4 [-11.3, +0.5],
  A4-A0 -2.0 [-7.4, +3.4], A4-A0 silent clean24 0.0 [-6.3, +5.2],
  A4-A1 +3.4 [-2.0, +9.3].
- Original-label repeated and replication panels are unchanged.
The anonymous manuscript PDF's builder regenerated the same figure from the
same JSONs (its .src/make_figure2_a16.py); values cross-checked identical.
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

repeated_orig = [
    ("A1 − A0  (fingerprinted memory)", -1.8, -5.7, 2.1),
    ("A2 − A0  (generic memory)", -4.6, -9.5, 0.0),
    ("A2 − A1", -2.8, -7.7, 1.6),
    ("A3 − A0  (generate-and-select)", 9.8, 4.1, 16.0),
    ("A3 − A1", 11.6, 5.7, 18.0),
]
repeated_corr = [
    ("A1 − A0", -0.5, -5.6, 4.6),
    ("A2 − A0", -4.1, -10.2, 1.5),
    ("A3 − A0", 8.2, -1.0, 18.4),
    ("A3 − A1", 8.7, -1.0, 18.9),
]
drift = [
    ("A1 − A0  (live memory)", -5.4, -11.3, 0.5),
    ("A4 − A0  (stale memory)", -2.0, -7.4, 3.4),
    ("A4 − A0  (silent drift only)", 0.0, -6.3, 5.2),
    ("A4 − A1  (stale vs live)", 3.4, -2.0, 9.3),
]
rep_orig = [
    ("A1 − A0  (failure memory)", 0.0, -4.6, 4.6),
    ("A3 − A0  (generate-and-select)", 0.8, -6.4, 8.3),
    ("A3 − A1", 0.8, -8.0, 9.5),
]
rep_corr = [
    ("A1 − A0", 3.6, 0.0, 8.7),
    ("A3 − A0", 2.6, -6.1, 11.2),
    ("A3 − A1", -1.0, -11.2, 9.2),
]

groups = [
    ("Repeated-failure split — original labels (n = 97)", repeated_orig),
    ("Repeated-failure split — corrected labels, SQL-only (n = 49)", repeated_corr),
    ("Drift split — original labels (clean-51, n = 51; silent subset n = 24)", drift),
    ("Replication (Qwen2.5-Coder-32B) — original labels (n = 97)", rep_orig),
    ("Replication (Qwen2.5-Coder-32B) — corrected labels, SQL-only (n = 49)", rep_corr),
]

rows = []
y = 0
for title, items in groups:
    rows.append((y, title, None, None, None, True)); y += 1
    for lab, d, lo, hi in items:
        rows.append((y, "   " + lab, d, lo, hi, False)); y += 1
    y += 0.6

fig, ax = plt.subplots(figsize=(8.6, 0.42 * y + 0.8))
for yy, lab, d, lo, hi, hdr in rows:
    if hdr:
        ax.text(-23.8, yy, lab, fontsize=9.5, fontweight="bold", va="center")
    else:
        ax.errorbar(d, yy, xerr=[[d - lo], [hi - d]], fmt="o", ms=4.5,
                    color="#1a5276", ecolor="#5d8aa8", elinewidth=1.4, capsize=3)
        ax.text(-23.8, yy, lab, fontsize=9, va="center")
        ax.text(19.8, yy, f"{d:+.1f}  [{lo:+.1f}, {hi:+.1f}]", fontsize=8.5, va="center")

ax.axvline(0, color="#888", lw=1)
ax.axvline(12, color="#c0392b", lw=1, ls="--")
ax.text(12, y - 0.4, " GO margin (+12)", color="#c0392b", fontsize=8, rotation=0)
ax.set_xlim(-24, 27)
ax.set_ylim(y - 0.2, -1.2)
ax.set_yticks([])
ax.set_xlabel("Paired difference in pass@1 (percentage points), bootstrap 95% CI")
ax.set_title("Paper #1 pilot: paired pass@1 differences by arm contrast and label view",
             fontsize=10.5)
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
fig.tight_layout()
out = "/home/hatch/workspace/goals/research-papers-on-agentic-ai-for-data-ai/hidden_files/fig2-forest-a16.png"
fig.savefig(out, dpi=200)
print("wrote", out)

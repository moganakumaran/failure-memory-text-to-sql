#!/usr/bin/env python3
"""Figures 1 and 2 for the A17 revision (matplotlib). Run from run/ (flat layout):
    python3 make_figures_a17.py
Figure 1: drift-split composition from drift_spec.csv.
Figure 2: paired pass@1 differences (points) with 95% CIs. Values are read from the
result files, never typed in: a16_sqlonly_results.json (corrected-label repeated
split and replication), a17_exec_results.json (cross-check), pathb_results.json
(A17 arms), a16_drift_results.json (drift), and the traces via the estimators below.
Palette: categorical slots 1-2 of the validated reference palette (blue #257de0,
orange #f47230); text in neutral inks; values directly labelled."""
import csv, json, pathlib, collections
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HF = pathlib.Path(__file__).parent
BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK})

# ---------------------------------------------------------------- Figure 1
spec = list(csv.DictReader(open(HF / "drift_spec.csv")))
names = {"schema_column_rename": "Column rename", "data_value_recode": "Value recode",
         "data_unit_change": "Unit change", "category_merge": "Category merge",
         "temporal_grain_change": "Temporal grain", "schema_type_change": "Type change",
         "null_semantics_change": "Null semantics"}
cnt = collections.Counter((s["operator"], s["drift_type"]) for s in spec)
ops = sorted({o for o, _ in cnt}, key=lambda o: -sum(v for (oo, _), v in cnt.items() if oo == o))
fig, ax = plt.subplots(figsize=(6.4, 3.0), dpi=220)
for i, o in enumerate(ops):
    kind = "silent" if cnt[(o, "silent")] else "overt"
    n = cnt[(o, kind)]
    ax.barh(i, n, height=0.62, color=BLUE if kind == "silent" else ORANGE, edgecolor="white", linewidth=1)
    ax.text(n + 0.3, i, str(n), va="center", ha="left", color=INK, fontsize=8.5)
ax.set_yticks(range(len(ops)), [names.get(o, o) for o in ops])
ax.invert_yaxis()
ax.set_xlabel("Drift tasks (n = 60, all with corrected labels)")
ax.xaxis.grid(True, color=GRID, linewidth=0.8); ax.set_axisbelow(True)
for s in ("top", "right"): ax.spines[s].set_visible(False)
n_sil = sum(v for (o, k), v in cnt.items() if k == "silent"); n_ov = sum(v for (o, k), v in cnt.items() if k == "overt")
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=BLUE, label=f"Silent: meaning changes, names unchanged ({n_sil})"),
                   Patch(color=ORANGE, label=f"Overt: rename or type change ({n_ov})")],
          loc="lower right", frameon=False, fontsize=8)
ax.set_xlim(0, max(cnt.values()) + 3)
fig.tight_layout(); fig.savefig(HF / "fig1-drift.png"); plt.close(fig)

# ---------------------------------------------------------------- Figure 2 data
a16 = json.load(open(HF / "a16_sqlonly_results.json"))["contrasts_sqlonly_49"]
drift = json.load(open(HF / "a16_drift_results.json"))["bases"]
pb = json.load(open(HF / "pathb_results.json"))
stored = {**json.load(open(HF / "pilot_stage1_results.json"))}
st2 = json.load(open(HF / "pilot_stage2_results.json"))
rep = json.load(open(HF / "pilot_rep_results.json"))
pt = lambda d, k="diff", c="ci95": (100 * d[k], 100 * d[c][0], 100 * d[c][1])
panels = [
    ("Repeated split · original labels (97 tasks)", [
        ("A1 − A0  memory (fast-path variant)", (100 * stored["paired_diff_primary"], 100 * stored["paired_diff_ci95"][0], 100 * stored["paired_diff_ci95"][1])),
        ("A2 − A0  memory (generic)", pt(st2["A2_vs_A0"])),
        ("A3 − A0  generate-and-select", pt(st2["A3_vs_A0"]))]),
    ("Repeated split · corrected labels, SQL-only (49 tasks)", [
        ("A1 − A0", pt(a16["mini_A1-A0"])), ("A2 − A0", pt(a16["mini_A2-A0"])), ("A3 − A0", pt(a16["mini_A3-A0"]))]),
    ("A17 arms vs concurrent A0c · original labels (97 tasks)", [
        ("A5 − A0c  oracle: paired task's gold SQL", pt(pb["primary"]["A5-A0c_original"], c="ci_task")),
        ("A6 − A0c  placebo: irrelevant episodes", pt(pb["primary"]["A6-A0c_original"], c="ci_task"))]),
    ("Drift split · original labels (clean-51)", [
        ("Drift effect (A0 drifted − undrifted)", pt(drift["original"]["clean51"]["paired_drift_effect_A0"])),
        ("A1 − A0  live memory", pt(drift["original"]["clean51"]["A1_minus_A0"])),
        ("A4 − A0  stale memory", pt(drift["original"]["clean51"]["A4_minus_A0"]))]),
    ("Replication, Qwen2.5-Coder-32B · original labels (97 tasks)", [
        ("A1 − A0", pt(rep["A1_minus_A0"])), ("A3 − A0", pt(rep["A3_minus_A0"]))]),
]
rows, y = [], 0
for title, items in panels:
    rows.append(("title", title, y)); y += 1
    for lab, v in items:
        rows.append(("row", lab, y, v)); y += 1
    y += 0.4
from decimal import Decimal, ROUND_HALF_UP
def f1(x, sign=True):
    v = Decimal(str(round(x, 4))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    t = f"{v:+.1f}" if sign else f"{v:.1f}"
    return t.replace("-", "\u2212")
H = 0.27 * y + 0.9
fig = plt.figure(figsize=(7.4, H), dpi=220)
ax = fig.add_axes([0.42, 0.55 / H, 0.38, 1 - 0.75 / H])
ticks, labels, bold = [], [], []
for r in rows:
    if r[0] == "title":
        ax.annotate(r[1], xy=(0.012, r[2]), xycoords=(fig.transFigure, "data"), ha="left", va="center",
                    fontweight="bold", fontsize=8.3, color=INK, annotation_clip=False)
        continue
    _, lab, yy, (d, lo, hi) = r
    ticks.append(yy); labels.append(lab); bold.append(False)
    ax.plot([lo, hi], [yy, yy], color=BLUE, linewidth=2, solid_capstyle="round")
    ax.plot([d], [yy], "o", color=BLUE, markersize=5.5, markeredgecolor="white", markeredgewidth=1)
    ax.annotate(f"{f1(d)} [{f1(lo)}, {f1(hi)}]", xy=(1.01, yy), xycoords=("axes fraction", "data"),
                va="center", ha="left", fontsize=7.8, color=INK2, annotation_clip=False)
ax.set_yticks(ticks, labels)
for tl, b in zip(ax.get_yticklabels(), bold):
    tl.set_fontweight("bold" if b else "normal"); tl.set_fontsize(8.3 if b else 8)
ax.tick_params(axis="y", length=0)
ax.axvline(0, color=INK2, linewidth=1)
ax.axvline(12, color=INK2, linewidth=1, linestyle=(0, (4, 3)))
ax.text(12, -0.9, "GO margin +12", ha="center", va="bottom", fontsize=7.5, color=INK2)
ax.set_xlim(-22, 22); ax.set_xticks([-20, -10, 0, 10, 20], ["\u221220", "\u221210", "0", "+10", "+20"])
ax.set_ylim(y - 0.2, -1.2)
ax.set_xlabel("Paired difference in pass@1 (percentage points), bootstrap 95% CI")
for sp in ("top", "right", "left"): ax.spines[sp].set_visible(False)
fig.savefig(HF / "fig2-forest.png"); plt.close(fig)
print("wrote fig1-drift.png, fig2-forest.png")

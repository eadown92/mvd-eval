"""Figure 5 from the locked D1 summary and the M1 SUMMARY in data/aggregates/ -- package copy of the study's plotting
script plot_figure5_m1_candidate.py (see PORTING.md).

Usage (repository root): python -B scripts/plots/fig5.py data/aggregates/figure5_all12_LOCKED_SUMMARY.csv \
    data/aggregates/m1/SEACLIPS_CI_SUMMARY_RUN_20261128_110351176_20261128T110439.csv plots_out/fig5
Writes PNG/SVG/EPS, a JSON record (.txt) and figure5_m1_plot_values.csv; refuses an existing values file.
"""
import argparse
import csv
import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import platform

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter

MODELS = {"yolo11n": "YOLO11n", "rtdetr-l": "RT-DETR-L", "fasterrcnn_r50_fpn_v1": "Faster R-CNN"}
SERIES = {
    ("H2", "selection"): ("Selection", "#0072B2", "o"),
    ("H2", "heldout"): ("Held-out / H2", "#D55E00", "s"),
    ("H2buf15", "heldout"): ("H2buf15", "#00845F", "^"),
    ("I4", "heldout"): ("I4", "#805CB5", "D"),
}
PANELS = ([("H2", "selection"), ("H2", "heldout")],
          [("H2", "heldout"), ("H2buf15", "heldout"), ("I4", "heldout")])

def read_index(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    index = {(r["scheme"], r["detector"]): r for r in rows}
    if len(index) != len(rows):
        raise ValueError(f"Duplicate scheme/detector in {path}")
    return index

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("locked", type=Path)
    parser.add_argument("summary", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if sha(args.locked) != "cc8d55194bc36f72d811900ca77955edb366bd0c59e42ebbcb21720472c7d30a":
        raise ValueError("Unexpected D1_SUMMARY hash")
    locked, candidate = read_index(args.locked), read_index(args.summary)
    expected = {(split, model) for split in ("H2", "H2buf15", "I4", "I4_on_H2E") for model in MODELS}
    if set(locked) != expected or set(candidate) != expected:
        raise ValueError("Unexpected scheme/detector groups")

    records, signs = {}, {}
    for model, label in MODELS.items():
        for split, statistic in SERIES:
            original, m1 = locked[split, model], candidate[split, model]
            prefix, ci_field = ("delta", "med_dv") if statistic == "selection" else ("Delta", "med_Dv")
            record = dict(detector=label, split=split, statistic=statistic, n_complete=int(original["n_C"]),
                          median=original[f"{prefix}_q50"], q25=original[f"{prefix}_q25"],
                          q75=original[f"{prefix}_q75"], ci_low=m1[f"{ci_field}_lo"],
                          ci_high=m1[f"{ci_field}_hi"])
            n = record["n_complete"]
            median, q25, q75, lo, hi = [Decimal(record[k]) for k in ("median", "q25", "q75", "ci_low", "ci_high")]
            if n != int(m1["n"]) or abs(median - Decimal(m1[ci_field])) > Decimal("0.000001"):
                raise ValueError(f"Original sample mismatch for {label}/{split}/{statistic}")
            if not (-1 <= q25 <= median <= q75 <= 1 and -1 <= lo <= hi <= 1):
                raise ValueError(f"Invalid interval for {label}/{split}/{statistic}")
            records[model, split, statistic] = record
        original, m1 = locked["H2", model], candidate["H2", model]
        counts = tuple(int(original[f"n_Delta_{suffix}0"]) for suffix in ("gt", "eq", "lt"))
        n = int(original["n_C"])
        if sum(counts) != n or min(counts) < 0:
            raise ValueError(f"Invalid sign counts for {label}")
        if any(abs(Decimal(count)/n - Decimal(m1[field])) > Decimal("0.0000005")
               for count, field in zip((counts[0], counts[2]), ("p_pos", "p_neg"))):
            raise ValueError(f"M1 sign proportions differ for {label}")
        signs[model] = counts

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "svg.fonttype": "none",
                         "ps.fonttype": 42, "axes.spines.top": False, "axes.spines.right": False})
    fig = plt.figure(figsize=(7.3, 6.65))
    grid = fig.add_gridspec(2, 2, height_ratios=[1.46, 1], left=.18, right=.965,
                            top=.85, bottom=.16, hspace=.82, wspace=.24)
    ax_a = fig.add_subplot(grid[0, 0])
    ax_b = fig.add_subplot(grid[0, 1], sharey=ax_a)
    ax_c = fig.add_subplot(grid[1, :])
    fig.legend(handles=[
        Line2D([0], [0], color="#333333", marker="o", markersize=3, lw=3, label="Observed median and IQR (Q25–Q75)"),
        Line2D([0], [0], color="#333333", marker="|", markersize=8, lw=1, label="Nominal 95% bootstrap CI for median"),
    ], loc="upper center", bbox_to_anchor=(.55, .955), ncol=2, frameon=False)

    plotted = []
    for panel, ax, series, title in zip("ab", (ax_a, ax_b), PANELS,
                                         ("Selection vs. held-out gains", "Temporal partition sensitivity")):
        ax.set_title(f"({panel}) {title}", loc="left", fontsize=9, fontweight="bold", pad=7)
        ax.axhline(0, color="#777777", lw=.8, ls="--")
        ax.grid(axis="y", color="#e6e6e6", lw=.6)
        ax.set_axisbelow(True)
        tick_labels = []
        for x, (model, label) in enumerate(MODELS.items()):
            ns = []
            for j, (split, statistic) in enumerate(series):
                row = records[model, split, statistic]
                name, color, marker = SERIES[split, statistic]
                mid = x + (j - (len(series) - 1)/2)*.23
                median, q25, q75, lo, hi = [float(row[k]) for k in ("median", "q25", "q75", "ci_low", "ci_high")]
                ax.vlines(mid-.037, q25, q75, color=color, lw=3)
                ax.scatter(mid-.037, median, color=color, marker=marker, s=17, zorder=4)
                ax.vlines(mid+.037, lo, hi, color=color, lw=.85)
                ax.hlines([lo, hi], mid+.01, mid+.064, color=color, lw=.85)
                ns.append(str(row["n_complete"]))
                plotted.append({"panel": panel, **row})
            tick_labels.append(f"{label}\nn={ns[0] if panel == 'a' else '/'.join(ns)}")
        ax.set_xticks(range(3), tick_labels, fontsize=7)
        ax.set_xlim(-.47, 2.47)
        handles = []
        for key in series:
            name, color, marker = SERIES[key]
            if key == ("H2", "heldout"):
                name = "Held-out" if panel == "a" else "H2"
            handles.append(Line2D([0], [0], color=color, marker=marker, markersize=4, label=name))
        ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, -.22),
                  ncol=len(series), frameon=False, fontsize=7, columnspacing=.9, handlelength=1.1)
    ax_a.set_ylabel("F1 difference")
    ax_b.tick_params(labelleft=False)

    sign_colors = ("#12776E", "#5D6671", "#A44739")
    for row, (model, label) in enumerate(MODELS.items()):
        counts = signs[model]
        n = sum(counts)
        left = 0.0
        for count, color in zip(counts, sign_colors):
            width = count/n
            ax_c.barh(row, width, left=left, color=color, height=.52)
            if width >= .11:
                ax_c.text(left+width/2, row, f"{count} ({width:.1%})", va="center", ha="center", color="white", fontsize=7)
            left += width
    ax_c.set_yticks(range(3), [f"{label}\nn={sum(signs[m])} | zero={signs[m][1]} ({signs[m][1]/sum(signs[m]):.1%})" for m,label in MODELS.items()], fontsize=7)
    ax_c.invert_yaxis()
    ax_c.set_xlim(0, 1)
    ax_c.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax_c.set_xlabel("Share of complete-case videos")
    ax_c.set_title("(c) Sign of held-out gains (H2)", loc="left", fontsize=9, fontweight="bold")
    ax_c.legend(handles=[Line2D([0],[0], color=c, lw=6, label=s)
                         for c,s in zip(sign_colors, ("Positive","Zero","Negative"))],
                loc="upper center", bbox_to_anchor=(.5,-.32), ncol=3, frameon=False)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for artist in fig.findobj(plt.Text):
        if artist.get_visible() and artist.get_text().strip():
            box = artist.get_window_extent(renderer)
            if min(box.x0,box.y0) < -1 or box.x1 > fig.bbox.width+1 or box.y1 > fig.bbox.height+1:
                raise ValueError(f"Text clipped: {artist.get_text()}")
    if len(plotted) != 15 or len(ax_c.patches) != 9:
        raise ValueError("Unexpected number of plotted intervals or bars")
    for bar, count in zip(ax_c.patches, [c/sum(signs[m]) for m in MODELS for c in signs[m]]):
        if abs(bar.get_width() - count) > 1e-12:
            raise ValueError("Unexpected bar width")
    args.output.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%dT%H%M%S%f%z")
    base = args.output / f"Fig5_abc_M1_{timestamp}"
    files = {}
    for ext in ("png","svg","eps"):
        file = Path(f"{base}.{ext}")
        fig.savefig(file, dpi=450, facecolor="white")
        files[file.name] = sha(file)
    plt.close(fig)
    inputs = args.output / "figure5_m1_plot_values.csv"
    with inputs.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=plotted[0])
        writer.writeheader()
        writer.writerows(plotted)
    files[inputs.name] = sha(inputs)
    meta = {"status":"package figure regeneration (M1 RUN_20261128_110351176 LOCKED)", "timestamp":timestamp,
            "software":{"python":platform.python_version(),"matplotlib":matplotlib.__version__},
            "script_sha256":sha(Path(__file__)),
            "inputs":{str(p):sha(p) for p in (args.locked,args.summary)},
            "outputs":files,"H2_sign_counts_positive_zero_negative":signs,
            "verification":"12 unique interval rows, 15 plotted intervals including repeated H2 held-out, 9 sign components, complete-case n and M1 p_pos/p_neg agree, text within canvas.",
            "caption":"SeaClips at IoU 0.50. (a) Selection-segment advantage and held-out F1 differences under contiguous halves (H2). (b) Held-out differences under H2, H2buf15 (15-frame midpoint buffer), and I4 (four interleaved blocks), with complete-case sample sizes in that order. Dots and thick lines show medians and the observed interquartile ranges (Q25–Q75). Thin capped lines show nominal 95% video-level percentile bootstrap confidence intervals for the medians (10,000 resamples, thresholds held fixed). (c) Observed positive, zero, and negative held-out differences in H2 complete cases."}
    Path(f"{base}.txt").write_text(json.dumps(meta,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(base)

if __name__ == "__main__":
    main()



"""
ChartBench - Stage 4: turn saved answers into a short report.

Usage:
    python score.py --tasks tasks
Writes tasks/report.txt (plain text) and tasks/report.csv (all numbers).
"""
import argparse
import glob
import json
import os
import random

import pandas as pd

TYPE_NAMES = {
    "last_color": "Last candle green/red",
    "hh_ll": "HH / LL / inside / outside",
    "ab_higher_high": "A vs B: higher high",
    "green_count_last10": "Count green in last 10",
    "bb_close": "Close vs Bollinger bands",
}
LEVEL_ORDER = ["easy", "medium", "hard"]


def core_ids(tasks_dir, n):
    """The same fixed question set run_all.py uses with --limit n (seeded shuffle)."""
    with open(os.path.join(tasks_dir, "tasks.jsonl")) as f:
        rows = [json.loads(l) for l in f if l.strip()]
    random.Random(42).shuffle(rows)
    return {r["id"] for r in rows[:n]}


def load_results(tasks_dir, core=0):
    with open(os.path.join(tasks_dir, "tasks.jsonl")) as f:
        tasks = pd.DataFrame([json.loads(l) for l in f if l.strip()])
    rows = []
    for path in glob.glob(os.path.join(tasks_dir, "results", "*.jsonl")):
        with open(path, encoding="utf-8") as f:
            rows += [json.loads(l) for l in f if l.strip()]
    if not rows:
        raise SystemExit("No results yet. Run run_all.py first.")
    res = pd.DataFrame(rows)
    res = res.drop_duplicates(subset=["model", "id"], keep="last")
    if core:
        res = res[res["id"].isin(core_ids(tasks_dir, core))]
    res = res.merge(tasks[["id", "type", "level", "margin_atr"]], on="id", how="left")
    res["unreadable"] = res["parsed"].isna()
    return res


def pct(x):
    return f"{100 * x:.0f}%"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tasks", default="tasks")
    p.add_argument("--min", type=int, default=5, help="hide cells with fewer answers than this")
    p.add_argument("--core", type=int, default=0,
                   help="score only the fixed core set of N questions (same as run_all.py --limit N)")
    args = p.parse_args()

    res = load_results(args.tasks, args.core)
    title = "CHARTBENCH REPORT - can AI models read NIFTY candlestick charts?"
    if args.core:
        title += f"  [core set: same {args.core} questions for every model]"
    lines = [title, ""]

    lines.append("1. OVERALL (share of questions answered correctly)")
    overall = res.groupby("model").agg(answered=("correct", "size"), accuracy=("correct", "mean"),
                                       unreadable=("unreadable", "mean")).sort_values("accuracy", ascending=False)
    for m, r in overall.iterrows():
        lines.append(f"   {m:28s} {pct(r.accuracy):>5s}   ({int(r.answered)} answered, {pct(r.unreadable)} unreadable replies)")
    lines.append("")

    lines.append("2. BY CHART DIFFICULTY (easy = 20 bars, medium = 60 bars + BB, hard = 150 bars + BB + 2 MAs)")
    by_level = res.groupby(["model", "level"])["correct"].agg(["mean", "size"]).reset_index()
    for m in overall.index:
        cells = []
        for lv in LEVEL_ORDER:
            r = by_level[(by_level.model == m) & (by_level.level == lv)]
            cells.append(f"{lv} {pct(r['mean'].iloc[0])}" if len(r) and r['size'].iloc[0] >= args.min else f"{lv} -")
        lines.append(f"   {m:28s} " + "   ".join(cells))
    lines.append("")

    lines.append("3. BY QUESTION TYPE")
    by_type = res.groupby(["model", "type"])["correct"].agg(["mean", "size"]).reset_index()
    for t, name in TYPE_NAMES.items():
        cells = []
        for m in overall.index:
            r = by_type[(by_type.model == m) & (by_type.type == t)]
            cells.append(f"{m}: {pct(r['mean'].iloc[0])}" if len(r) and r['size'].iloc[0] >= args.min else f"{m}: -")
        lines.append(f"   {name:28s} " + " | ".join(cells))
    lines.append("")

    lines.append("4. CLOSE CALLS (A vs B, HH/LL, BB): accuracy when the price difference is small vs large")
    close = res[res["margin_atr"].notna()].copy()
    close["gap"] = pd.cut(close["margin_atr"], [-1, 0.1, 0.3, 1e9], labels=["tiny (<0.1 ATR)", "small (0.1-0.3)", "clear (>0.3)"])
    by_gap = close.groupby(["model", "gap"], observed=True)["correct"].agg(["mean", "size"]).reset_index()
    for m in overall.index:
        cells = []
        for g in ["tiny (<0.1 ATR)", "small (0.1-0.3)", "clear (>0.3)"]:
            r = by_gap[(by_gap.model == m) & (by_gap.gap == g)]
            cells.append(f"{g} {pct(r['mean'].iloc[0])}" if len(r) and r['size'].iloc[0] >= args.min else f"{g} -")
        lines.append(f"   {m:28s} " + "   ".join(cells))
    lines.append("")
    lines.append(f"Cells marked '-' have fewer than {args.min} answers so far.")

    text = "\n".join(lines)
    with open(os.path.join(args.tasks, "report.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    full = res.groupby(["model", "level", "type"])["correct"].agg(accuracy="mean", answered="size").reset_index()
    full.to_csv(os.path.join(args.tasks, "report.csv"), index=False)
    print(text)
    print(f"\nSaved {os.path.join(args.tasks, 'report.txt')} and report.csv")


if __name__ == "__main__":
    main()

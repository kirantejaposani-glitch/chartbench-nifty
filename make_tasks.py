"""
ChartBench - Stage 1+2: make candlestick chart images and questions with known answers.

Every answer is computed from the OHLC data, never by hand.

Usage:
    python make_tasks.py --data NIFTY_15min.csv --out tasks --n 40 --seed 7
"""
import argparse
import json
import os
import random

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

LEVELS = {
    "easy":   {"bars": 20,  "bb": False, "mas": False, "width": 0.7},
    "medium": {"bars": 60,  "bb": True,  "mas": False, "width": 0.6},
    "hard":   {"bars": 150, "bb": True,  "mas": True,  "width": 0.5},
}

GREEN = "#26a69a"
RED = "#ef5350"


def load_data(path):
    df = pd.read_csv(path)
    df.columns = [c.lower() for c in df.columns]
    df = df[["time", "open", "high", "low", "close"]].dropna().reset_index(drop=True)
    df["mid"] = df["close"].rolling(20).mean()
    sd = df["close"].rolling(20).std(ddof=0)
    df["upper"] = df["mid"] + 2 * sd
    df["lower"] = df["mid"] - 2 * sd
    df["ma9"] = df["close"].rolling(9).mean()
    df["ma50"] = df["close"].rolling(50).mean()
    tr = np.maximum(df["high"] - df["low"], abs(df["high"] - df["close"].shift()))
    tr = np.maximum(tr, abs(df["low"] - df["close"].shift()))
    df["atr"] = tr.rolling(14).mean()
    return df.dropna().reset_index(drop=True)


def draw_chart(win, cfg, marks, path):
    fig, ax = plt.subplots(figsize=(10, 5.5), dpi=100)
    x = np.arange(len(win))
    w = cfg["width"]
    up = win["close"].values >= win["open"].values
    colors = np.where(up, GREEN, RED)
    ax.vlines(x, win["low"], win["high"], colors=colors, linewidth=1)
    body_low = np.minimum(win["open"], win["close"])
    body_h = np.maximum(abs(win["close"] - win["open"]), 0.5)
    ax.bar(x, body_h, w, bottom=body_low, color=colors, edgecolor=colors)
    if cfg["bb"]:
        ax.plot(x, win["upper"], color="#2962ff", linewidth=1)
        ax.plot(x, win["mid"], color="#ff6d00", linewidth=1)
        ax.plot(x, win["lower"], color="#2962ff", linewidth=1)
    if cfg["mas"]:
        ax.plot(x, win["ma9"], color="#9c27b0", linewidth=1)
        ax.plot(x, win["ma50"], color="#795548", linewidth=1)
    top = win["high"].max()
    bottom = win["low"].min()
    if cfg["bb"]:
        top = max(top, win["upper"].max())
        bottom = min(bottom, win["lower"].min())
    span = top - bottom
    for label, i in marks.items():
        ax.annotate(label, (i, win["high"].iloc[i] + span * 0.03), ha="center",
                    fontsize=11, fontweight="bold")
    ax.set_ylim(bottom - span * 0.05, top + span * 0.10)
    ax.yaxis.tick_right()
    ax.grid(alpha=0.3)
    ax.set_xticks([])
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def q_last_color(win):
    last = win.iloc[-1]
    if last["close"] == last["open"]:
        return None
    ans = "green" if last["close"] > last["open"] else "red"
    return {"type": "last_color",
            "question": "Is the last (rightmost) candle green or red? Answer with one word: green or red.",
            "choices": ["green", "red"], "answer": ans, "margin_atr": None}


def q_hhll(win):
    a, b = win.iloc[-2], win.iloc[-1]
    if a["high"] == b["high"] or a["low"] == b["low"]:
        return None
    hh = b["high"] > a["high"]
    ll = b["low"] < a["low"]
    ans = "inside"
    if hh and ll:
        ans = "outside"
    if hh and not ll:
        ans = "higher high only"
    if ll and not hh:
        ans = "lower low only"
    margin = min(abs(b["high"] - a["high"]), abs(b["low"] - a["low"])) / b["atr"]
    return {"type": "hh_ll",
            "question": ("Compare the last (rightmost) candle with the candle just before it, including wicks. "
                         "Answer with exactly one of: higher high only, lower low only, outside, inside."),
            "choices": ["higher high only", "lower low only", "outside", "inside"],
            "answer": ans, "margin_atr": round(float(margin), 3)}


def q_ab_high(win, ia, ib):
    ha, hb = win["high"].iloc[ia], win["high"].iloc[ib]
    if ha == hb:
        return None
    ans = "A" if ha > hb else "B"
    margin = abs(ha - hb) / win["atr"].iloc[-1]
    return {"type": "ab_higher_high",
            "question": "Two candles are labelled A and B above them. Which one has the higher high (top of the wick)? Answer A or B.",
            "choices": ["A", "B"], "answer": ans, "margin_atr": round(float(margin), 3)}


def q_bb_close(win):
    last = win.iloc[-1]
    ans = "inside the bands"
    if last["close"] > last["upper"]:
        ans = "above the upper band"
    if last["close"] < last["lower"]:
        ans = "below the lower band"
    margin = min(abs(last["close"] - last["upper"]), abs(last["close"] - last["lower"])) / last["atr"]
    return {"type": "bb_close",
            "question": ("The two blue lines are Bollinger bands. Where did the last (rightmost) candle CLOSE? "
                         "Answer with exactly one of: above the upper band, below the lower band, inside the bands."),
            "choices": ["above the upper band", "below the lower band", "inside the bands"],
            "answer": ans, "margin_atr": round(float(margin), 3)}


def q_green_count(win):
    last10 = win.iloc[-10:]
    ans = int((last10["close"] > last10["open"]).sum())
    return {"type": "green_count_last10",
            "question": "How many of the last 10 candles (the 10 rightmost) are green? Answer with a number only.",
            "choices": [str(i) for i in range(11)], "answer": str(ans), "margin_atr": None}


def pick_ab(n, rng):
    ia = rng.randint(1, n - 6)
    ib = rng.randint(ia + 3, n - 2)
    return ia, ib


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--out", default="tasks")
    p.add_argument("--n", type=int, default=40, help="charts per difficulty level")
    p.add_argument("--seed", type=int, default=7)
    args = p.parse_args()

    rng = random.Random(args.seed)
    df = load_data(args.data)
    img_dir = os.path.join(args.out, "images")
    os.makedirs(img_dir, exist_ok=True)
    rows = []

    for level, cfg in LEVELS.items():
        for k in range(args.n):
            end = rng.randint(cfg["bars"], len(df) - 1)
            win = df.iloc[end - cfg["bars"]:end].reset_index(drop=True)
            ia, ib = pick_ab(len(win), rng)
            chart_id = f"{level}_{k:03d}"
            img = os.path.join(img_dir, chart_id + ".png")
            draw_chart(win, cfg, {"A": ia, "B": ib}, img)

            qs = [q_last_color(win), q_hhll(win), q_ab_high(win, ia, ib), q_green_count(win)]
            if cfg["bb"]:
                qs.append(q_bb_close(win))

            for q in qs:
                if q is None:
                    continue
                q["id"] = f"{chart_id}_{q['type']}"
                q["chart_id"] = chart_id
                q["level"] = level
                q["image"] = os.path.relpath(img, args.out)
                q["source_end_time"] = int(df["time"].iloc[end - 1])
                q["bars"] = cfg["bars"]
                q["marks"] = {"A": ia, "B": ib}
                rows.append(q)

    with open(os.path.join(args.out, "tasks.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(f"charts: {len(LEVELS) * args.n}  questions: {len(rows)}  -> {args.out}")


if __name__ == "__main__":
    main()

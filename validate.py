"""
ChartBench - validation.

Checks the benchmark itself, independently of make_tasks.py:
  1. Recomputes every answer straight from the raw CSV with separate code
     (plain Python lists, no pandas rolling functions, no shared helpers).
  2. Checks every image exists and every answer is one of its allowed choices.
  3. Runs fixed test cases through the answer parser.

Usage:
    python validate.py --data data/NIFTY_15min.csv --tasks tasks
Writes tasks/validation.txt
"""
import argparse
import csv
import json
import math
import os

from eval_models import parse_answer


def read_bars(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    bars = []
    for r in rows:
        r = {k.lower(): v for k, v in r.items()}
        bars.append((int(float(r["time"])), float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
    return bars


def true_range_atr(bars, i, n=14):
    trs = []
    for j in range(i - n + 1, i + 1):
        _, _, h, l, _ = bars[j]
        pc = bars[j - 1][4]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs) / n


def bollinger(bars, i, n=20, k=2.0):
    closes = [bars[j][4] for j in range(i - n + 1, i + 1)]
    mean = sum(closes) / n
    sd = math.sqrt(sum((c - mean) ** 2 for c in closes) / n)
    return mean + k * sd, mean - k * sd


def recompute(task, bars, index_of):
    end = index_of[task["source_end_time"]]
    start = end - task["bars"] + 1
    t = task["type"]
    o, h, l, c = bars[end][1:]
    if t == "last_color":
        return "green" if c > o else "red"
    if t == "hh_ll":
        ph, pl = bars[end - 1][2], bars[end - 1][3]
        hh = h > ph
        ll = l < pl
        if hh and ll:
            return "outside"
        if hh:
            return "higher high only"
        if ll:
            return "lower low only"
        return "inside"
    if t == "ab_higher_high":
        ha = bars[start + task["marks"]["A"]][2]
        hb = bars[start + task["marks"]["B"]][2]
        return "A" if ha > hb else "B"
    if t == "green_count_last10":
        return str(sum(1 for j in range(end - 9, end + 1) if bars[j][4] > bars[j][1]))
    if t == "bb_close":
        up, lo = bollinger(bars, end)
        if c > up:
            return "above the upper band"
        if c < lo:
            return "below the lower band"
        return "inside the bands"
    return None


PARSER_CASES = [
    ("hh_ll", "Inside", "inside"),
    ("hh_ll", "**Outside**", "outside"),
    ("hh_ll", "It made a higher high.", "higher high only"),
    ("hh_ll", "Comparing wicks, outside or inside?\ninside", "inside"),
    ("hh_ll", "inside bar, not outside", None),
    ("ab_higher_high", "B", "B"),
    ("ab_higher_high", "Candle A", "A"),
    ("ab_higher_high", "A and B", None),
    ("green_count_last10", "7", "7"),
    ("green_count_last10", "There are 10 green candles.", "10"),
    ("last_color", "Answer with one word: green or red. No explanation. red", "red"),
    ("bb_close", "Inside the bands.", "inside the bands"),
]
CHOICES = {
    "hh_ll": ["higher high only", "lower low only", "outside", "inside"],
    "ab_higher_high": ["A", "B"],
    "green_count_last10": [str(i) for i in range(11)],
    "last_color": ["green", "red"],
    "bb_close": ["above the upper band", "below the lower band", "inside the bands"],
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--tasks", default="tasks")
    args = p.parse_args()

    bars = read_bars(args.data)
    index_of = {b[0]: i for i, b in enumerate(bars)}
    with open(os.path.join(args.tasks, "tasks.jsonl")) as f:
        tasks = [json.loads(l) for l in f if l.strip()]

    out = []
    mismatches = []
    missing_images = []
    bad_choice = []
    for task in tasks:
        if recompute(task, bars, index_of) != task["answer"]:
            mismatches.append(task["id"])
        if not os.path.exists(os.path.join(args.tasks, task["image"])):
            missing_images.append(task["id"])
        if task["answer"] not in task["choices"]:
            bad_choice.append(task["id"])

    out.append(f"1. ANSWER KEY: {len(tasks) - len(mismatches)}/{len(tasks)} answers confirmed by independent recomputation")
    out += [f"   MISMATCH {i}" for i in mismatches]
    out.append(f"2. IMAGES: {len(tasks) - len(missing_images)}/{len(tasks)} present")
    out += [f"   MISSING {i}" for i in missing_images]
    out.append(f"3. FORMAT: {len(tasks) - len(bad_choice)}/{len(tasks)} answers are one of their allowed choices")

    parser_fail = []
    for kind, text, want in PARSER_CASES:
        got = parse_answer(text, {"type": kind, "choices": CHOICES[kind]})
        if got != want:
            parser_fail.append(f"   PARSER {kind} {text!r}: got {got!r}, want {want!r}")
    out.append(f"4. ANSWER PARSER: {len(PARSER_CASES) - len(parser_fail)}/{len(PARSER_CASES)} test cases pass")
    out += parser_fail

    ok = not (mismatches or missing_images or bad_choice or parser_fail)
    out.append("")
    out.append("RESULT: ALL CHECKS PASSED" if ok else "RESULT: PROBLEMS FOUND (see above)")
    text = "\n".join(out)
    with open(os.path.join(args.tasks, "validation.txt"), "w") as f:
        f.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()

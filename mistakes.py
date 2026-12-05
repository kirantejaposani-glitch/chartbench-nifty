"""
ChartBench - mistake analysis: HOW do models get it wrong?

1. HH/LL questions: accuracy split by the true answer, and the most common wrong answers.
2. Counting questions: do models count too high or too low, and by how much?

Usage:
    python mistakes.py --tasks tasks --core 150
Writes tasks/mistakes.txt
"""
import argparse
import collections
import glob
import json
import os
import random


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tasks", default="tasks")
    p.add_argument("--core", type=int, default=0, help="only the fixed core set (same as run_all.py --limit)")
    args = p.parse_args()

    with open(os.path.join(args.tasks, "tasks.jsonl")) as f:
        tasks = [json.loads(l) for l in f if l.strip()]
    by_id = {t["id"]: t for t in tasks}
    keep = set(by_id)
    if args.core:
        order = tasks[:]
        random.Random(42).shuffle(order)
        keep = {t["id"] for t in order[:args.core]}

    out = ["CHARTBENCH - HOW MODELS GET IT WRONG", ""]
    for path in sorted(glob.glob(os.path.join(args.tasks, "results", "*.jsonl"))):
        latest = {}
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    latest[r["id"]] = r
        rows = [r for r in latest.values() if r["id"] in keep]
        if not rows:
            continue
        model = rows[0]["model"]
        out.append(f"== {model}")

        hh = [r for r in rows if by_id[r["id"]]["type"] == "hh_ll"]
        split = collections.defaultdict(list)
        for r in hh:
            split[r["answer"]].append(r["correct"])
        cells = [f"{k}: {sum(v)}/{len(v)}" for k, v in sorted(split.items())]
        out.append("   HH/LL right, by true answer: " + ", ".join(cells))
        wrong = collections.Counter((r["answer"], r["parsed"]) for r in hh if not r["correct"])
        common = [f"'{a}' read as '{b}' x{n}" for (a, b), n in wrong.most_common(3)]
        if common:
            out.append("   most common HH/LL mistakes: " + "; ".join(common))

        cnt = [r for r in rows if by_id[r["id"]]["type"] == "green_count_last10" and r["parsed"] is not None]
        diffs = [int(r["parsed"]) - int(r["answer"]) for r in cnt]
        if diffs:
            out.append(f"   counting ({len(diffs)} answers): exact {sum(d == 0 for d in diffs)}, "
                       f"too high {sum(d > 0 for d in diffs)}, too low {sum(d < 0 for d in diffs)}, "
                       f"off by exactly 1: {sum(abs(d) == 1 for d in diffs)}, "
                       f"average error {sum(diffs) / len(diffs):+.2f}")
        out.append("")

    text = "\n".join(out)
    with open(os.path.join(args.tasks, "mistakes.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()

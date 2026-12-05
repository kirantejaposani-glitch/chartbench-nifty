"""
ChartBench - repeatability check.

Compares a freshly generated task set with the submitted one: same questions,
same charts, same correct answers.

Usage:
    python repeat_check.py fresh_tasks tasks
"""
import json
import os
import sys


def load(folder):
    with open(os.path.join(folder, "tasks.jsonl")) as f:
        return {r["id"]: (r["question"], r["answer"], r["source_end_time"]) for r in map(json.loads, f) if r}


new = load(sys.argv[1])
old = load(sys.argv[2])
diff = [i for i in old if new.get(i) != old[i]]
extra = [i for i in new if i not in old]
print(f"REPEATABILITY: {len(old) - len(diff)}/{len(old)} submitted questions regenerated identically, "
      f"{len(extra)} unexpected new ones")
for i in diff[:10]:
    print("   differs:", i)
sys.exit(1 if diff or extra else 0)

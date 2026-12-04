"""
ChartBench - unattended runner.

Asks every chart question to several models, taking turns between them.
- Busy model (503) or rate limit (429)  -> rest it for a while, use the others meanwhile
- Retired / not allowed (400, 403, 404)  -> drop it for this run and log why
- Stops when all models are finished or the time limit is reached
- Every answer is saved immediately, so it is safe to stop (Ctrl+C) and restart

Usage:
    python run_all.py --tasks tasks --hours 2
    python run_all.py --tasks tasks --hours 2 --models gemini-3.5-flash gemma-4-31b-it
"""
import argparse
import base64
import json
import os
import random
import re
import threading
import time
import urllib.error
from datetime import datetime

from eval_models import ask_gemini, load_done, parse_answer

DEFAULT_MODELS = [
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-pro-preview",
    "gemma-4-31b-it",
]

BUSY_REST = 60          # seconds to rest a model after "busy"
RATE_REST = 90          # seconds to rest after a per-minute rate limit
DAILY_REST = 3600       # seconds to rest after a daily quota limit
TIMEOUT_REST = 30


HARD_LIMIT = 180        # seconds; give up on a reply that never finishes


def ask_with_deadline(model, question, img_b64):
    """Run one request in a side thread so a server that goes silent can't freeze the runner."""
    box = {}

    def worker():
        try:
            box["raw"] = ask_gemini(model, question, img_b64)
        except BaseException as e:
            box["error"] = e

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    t.join(HARD_LIMIT)
    if t.is_alive():
        raise TimeoutError(f"no complete reply within {HARD_LIMIT}s")
    if "error" in box:
        raise box["error"]
    return box["raw"]


def log(msg, log_path):
    line = f"{datetime.now():%H:%M:%S} {msg}"
    print(line, flush=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def result_path(tasks_dir, model):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", model)
    return os.path.join(tasks_dir, "results", f"gemini__{safe}.jsonl")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tasks", default="tasks")
    p.add_argument("--hours", type=float, default=2.0)
    p.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    p.add_argument("--gap", type=float, default=6.0, help="minimum seconds between two calls to the same model")
    p.add_argument("--limit", type=int, default=0, help="only the first N questions (0 = all)")
    args = p.parse_args()

    if not os.environ.get("GEMINI_API_KEY"):
        raise SystemExit("GEMINI_API_KEY not found. Open a NEW command window after running setx.")

    with open(os.path.join(args.tasks, "tasks.jsonl")) as f:
        tasks = [json.loads(l) for l in f if l.strip()]
    # Mixed order (fixed seed) so easy, medium and hard charts all get answers early,
    # and every model sees the questions in the same order.
    random.Random(42).shuffle(tasks)
    if args.limit:
        tasks = tasks[:args.limit]

    os.makedirs(os.path.join(args.tasks, "results"), exist_ok=True)
    log_path = os.path.join(args.tasks, "results", "run_log.txt")
    deadline = time.time() + args.hours * 3600

    queue = {}
    next_ok = {}
    for m in args.models:
        done = load_done(result_path(args.tasks, m))
        queue[m] = [t for t in tasks if t["id"] not in done]
        next_ok[m] = 0.0
        log(f"{m}: {len(queue[m])} questions left", log_path)

    dropped = {}
    answered = {m: 0 for m in args.models}
    last_status = time.time()

    while time.time() < deadline:
        active = [m for m in args.models if m not in dropped and queue[m]]
        if not active:
            break
        ready = [m for m in active if next_ok[m] <= time.time()]
        if not ready:
            time.sleep(3)
            continue

        for model in ready:
            task = queue[model][0]
            with open(os.path.join(args.tasks, task["image"]), "rb") as f:
                img_b64 = base64.b64encode(f.read()).decode()

            next_ok[model] = time.time() + args.gap
            try:
                raw = ask_with_deadline(model, task["question"], img_b64)
            except urllib.error.HTTPError as e:
                body = e.read().decode(errors="replace")[:300].replace("\n", " ")
                if e.code == 503:
                    next_ok[model] = time.time() + BUSY_REST
                    log(f"{model}: busy, resting {BUSY_REST}s", log_path)
                    continue
                if e.code == 429 and ("PerDay" in body or "per day" in body.lower()):
                    next_ok[model] = time.time() + DAILY_REST
                    log(f"{model}: daily free quota used up, resting {DAILY_REST // 60} min", log_path)
                    continue
                if e.code == 429:
                    next_ok[model] = time.time() + RATE_REST
                    log(f"{model}: rate limit, resting {RATE_REST}s", log_path)
                    continue
                if e.code in (400, 403, 404):
                    dropped[model] = f"HTTP {e.code}: {body}"
                    log(f"{model}: DROPPED -> HTTP {e.code}: {body}", log_path)
                    continue
                next_ok[model] = time.time() + BUSY_REST
                log(f"{model}: HTTP {e.code}, resting {BUSY_REST}s: {body}", log_path)
                continue
            except Exception as e:
                next_ok[model] = time.time() + TIMEOUT_REST
                log(f"{model}: no reply ({str(e)[:80]}), resting {TIMEOUT_REST}s", log_path)
                continue

            parsed = parse_answer(raw, task)
            row = {"id": task["id"], "provider": "gemini", "model": model,
                   "raw": raw, "parsed": parsed, "answer": task["answer"],
                   "correct": parsed == task["answer"]}
            with open(result_path(args.tasks, model), "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            queue[model].pop(0)
            answered[model] += 1
            mark = "OK" if row["correct"] else ("UNREADABLE" if parsed is None else "WRONG")
            print(f"  {model} | {task['id']}: model={parsed!r} truth={task['answer']!r} {mark}", flush=True)

        if time.time() - last_status > 300:
            last_status = time.time()
            summary = ", ".join(f"{m}: {answered[m]} done / {len(queue[m])} left" for m in args.models if m not in dropped)
            log(f"STATUS {summary}", log_path)

    log("FINISHED" if time.time() < deadline else "TIME LIMIT REACHED", log_path)
    for m in args.models:
        state = f"dropped ({dropped[m][:80]})" if m in dropped else f"{len(queue[m])} left"
        log(f"  {m}: answered {answered[m]} this run, {state}", log_path)
    log("Run the same command again any time to continue where it stopped.", log_path)


if __name__ == "__main__":
    main()

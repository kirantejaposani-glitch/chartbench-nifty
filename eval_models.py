"""
ChartBench - Stage 3: ask AI models the chart questions and save their answers.

Keys are read from environment variables, never from this file:
    GEMINI_API_KEY      (free from Google AI Studio)  -> provider "gemini"
    ANTHROPIC_API_KEY   (optional, paid)              -> provider "anthropic"
    OPENAI_API_KEY      (optional, paid)              -> provider "openai"
    no key needed                                     -> provider "ollama" (local), "random" (chance level)

Usage:
    python eval_models.py --tasks tasks --provider gemini --model gemini-2.5-flash --limit 30
    python eval_models.py --tasks tasks --provider gemini --model gemma-3-27b-it --sleep 4

Re-running skips questions already answered, so it is safe to stop and restart.
"""
import argparse
import base64
import json
import os
import random
import re
import time
import urllib.error
import urllib.request

SYSTEM = "You are reading a candlestick price chart. Answer only with the requested answer, no explanation."


def post_json(url, body, headers, timeout=120):
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def ask_gemini(model, prompt, img_b64):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"parts": [
        {"text": SYSTEM + "\n\n" + prompt},
        {"inline_data": {"mime_type": "image/png", "data": img_b64}},
    ]}]}
    out = post_json(url, body, {"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    parts = out["candidates"][0]["content"]["parts"]
    answer_parts = [p.get("text", "") for p in parts if not p.get("thought")]
    if not any(t.strip() for t in answer_parts):
        answer_parts = [p.get("text", "") for p in parts]
    return answer_parts[-1]


def ask_anthropic(model, prompt, img_b64):
    body = {"model": model, "max_tokens": 50, "system": SYSTEM, "messages": [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": img_b64}},
        {"type": "text", "text": prompt},
    ]}]}
    headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}
    out = post_json("https://api.anthropic.com/v1/messages", body, headers)
    return " ".join(c.get("text", "") for c in out["content"])


def ask_openai(model, prompt, img_b64):
    body = {"model": model, "messages": [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + img_b64}},
        ]},
    ]}
    headers = {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]}
    out = post_json("https://api.openai.com/v1/chat/completions", body, headers)
    return out["choices"][0]["message"]["content"]


def ask_ollama(model, prompt, img_b64):
    body = {"model": model, "stream": False, "messages": [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": prompt, "images": [img_b64]},
    ]}
    out = post_json("http://localhost:11434/api/chat", body, {}, timeout=600)
    return out["message"]["content"]


def ask_random(model, prompt, img_b64, choices=None):
    return random.choice(choices)


PROVIDERS = {"gemini": ask_gemini, "anthropic": ask_anthropic, "openai": ask_openai, "ollama": ask_ollama}


def parse_answer(text, task):
    """Turn a free-text reply into one of the allowed choices (or None).
    Models that 'think out loud' put the final answer at the end, so try the
    last line first, then the last sentence, then the whole reply."""
    lines = [l for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return None
    last_line = lines[-1]
    last_sentence = re.split(r"[.:\n]", text.strip().rstrip("."))[-1]
    for piece in (last_line, last_sentence, text):
        got = parse_piece(piece, task)
        if got is not None:
            return got
    return None


def parse_piece(text, task):
    t = text.strip().lower()
    t = re.sub(r"[*_`\"'.]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    kind = task["type"]
    if kind == "green_count_last10":
        m = re.search(r"\b(10|[0-9])\b", t)
        return m.group(1) if m else None
    if kind == "ab_higher_high":
        m = re.findall(r"\b([ab])\b", t)
        return m[0].upper() if len(set(m)) == 1 else None
    hits = [c for c in task["choices"] if c in t]
    if len(hits) == 1:
        return hits[0]
    if kind == "hh_ll" and "higher high" in t and "lower low" not in t:
        return "higher high only"
    if kind == "hh_ll" and "lower low" in t and "higher high" not in t:
        return "lower low only"
    return None


def load_done(path):
    if not os.path.exists(path):
        return set()
    # Rows whose answer could not be read are asked again; the scorer keeps the newest row per question.
    with open(path) as f:
        rows = [json.loads(l) for l in f if l.strip()]
    return {r["id"] for r in rows if r.get("parsed") is not None}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tasks", default="tasks")
    p.add_argument("--provider", required=True, choices=list(PROVIDERS) + ["random"])
    p.add_argument("--model", default="baseline")
    p.add_argument("--limit", type=int, default=0, help="only the first N questions (0 = all)")
    p.add_argument("--sleep", type=float, default=1.0, help="seconds between calls (free tiers need this)")
    args = p.parse_args()

    with open(os.path.join(args.tasks, "tasks.jsonl")) as f:
        tasks = [json.loads(l) for l in f if l.strip()]
    if args.limit:
        tasks = tasks[:args.limit]

    os.makedirs(os.path.join(args.tasks, "results"), exist_ok=True)
    safe_model = re.sub(r"[^A-Za-z0-9._-]", "_", args.model)
    out_path = os.path.join(args.tasks, "results", f"{args.provider}__{safe_model}.jsonl")
    done = load_done(out_path)
    todo = [t for t in tasks if t["id"] not in done]
    print(f"{len(todo)} questions to ask ({len(done)} already done) -> {out_path}")

    for i, task in enumerate(todo, 1):
        print(f"  asking {task['id']} ...", flush=True)
        with open(os.path.join(args.tasks, task["image"]), "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode()
        raw = None
        error = None
        for attempt in range(4):
            try:
                if args.provider == "random":
                    raw = ask_random(args.model, task["question"], img_b64, task["choices"])
                else:
                    raw = PROVIDERS[args.provider](args.model, task["question"], img_b64)
                error = None
                break
            except urllib.error.HTTPError as e:
                error = f"HTTP {e.code}: {e.read().decode()[:300]}"
                print(f"  {task['id']} attempt {attempt + 1}: {error}")
                if e.code not in (429, 500, 503):
                    break
                wait = 20 * (attempt + 1)
                print(f"  waiting {wait}s before retrying...")
                time.sleep(wait)
            except Exception as e:
                error = str(e)[:300]
                print(f"  {task['id']} attempt {attempt + 1}: {error}")
                time.sleep(5)
        if error:
            print(f"  stopped at {task['id']}: {error}")
            print("  Fix the problem and run the same command again; finished answers are kept.")
            return
        parsed = parse_answer(raw, task)
        row = {"id": task["id"], "provider": args.provider, "model": args.model,
               "raw": raw, "parsed": parsed, "answer": task["answer"],
               "correct": parsed == task["answer"]}
        with open(out_path, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(f"  [{i}/{len(todo)}] {task['id']}: model={parsed!r} truth={task['answer']!r} {'OK' if row['correct'] else 'WRONG'}")
        if args.provider != "random":
            time.sleep(args.sleep)


if __name__ == "__main__":
    main()

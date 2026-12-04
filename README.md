# ChartBench: can AI models read a trading chart?

**Innodata AI Hackathon, Track 2 (Visual Problem & Model Evaluation)**
Author: Kiran Teja Posani (solo)

Traders now routinely paste chart screenshots into AI assistants and ask "did this candle make a higher high?" or "did price close above the band?". A wrong read can mean a wrong trade. ChartBench measures how reliably vision-language models read candlestick charts.

The pipeline is fully automatic:

1. **Make charts.** It renders candlestick charts from real NIFTY 15-minute price data at three difficulty levels.
2. **Make questions.** It writes questions about each chart. **Every correct answer is computed from the price data, never labelled by hand.**
3. **Test models.** It sends each chart and question to AI models and records their replies.
4. **Score.** It turns the replies into a report by model, difficulty, question type and how close the call was.

See `TECHNICAL.md` for design decisions and findings.

---

## Requirements

- Python 3.10 or newer
- Python packages: `pip install -r requirements.txt`
- A Gemini API key (free from Google AI Studio) to run the model tests
- No GPU and no Docker needed

## Setup

```
pip install -r requirements.txt
```

Put your API key in an environment variable. **Never write it into a file in this folder.**

Windows:
```
setx GEMINI_API_KEY "your-key-here"
```
(then open a new command window)

macOS / Linux:
```
export GEMINI_API_KEY="your-key-here"
```

Optional, for extra providers: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, or a local Ollama server.

## Run the pipeline

**Step 1–2: make charts and questions** (takes about 1 minute, no API key needed)
```
python make_tasks.py --data data/NIFTY_15min.csv --out tasks --n 40 --seed 7
```
This makes 120 charts (40 per level) and 555 questions in `tasks/`. The same seed always gives the same charts and questions.

**Step 3: see which models your key can use**
```
python list_models.py
```

**Step 4: test the models** (runs unattended; safe to stop and restart)
```
python run_all.py --tasks tasks --hours 4 --models gemini-3.5-flash gemini-3.5-flash-lite gemma-4-31b-it
```
- Busy (503) or rate-limited (429) models are rested and retried while the others continue.
- Retired or forbidden models (400/403/404) are dropped and the reason is logged.
- A reply that never finishes is abandoned after 3 minutes.
- Every answer is saved at once to `tasks/results/<model>.jsonl`; re-running continues where it stopped.
- Log: `tasks/results/run_log.txt`

To test a single model step by step instead:
```
python eval_models.py --tasks tasks --provider gemini --model gemini-3.5-flash-lite --limit 10
```

**Step 5: score**
```
python score.py --tasks tasks
```
This writes `tasks/report.txt` (short summary) and `tasks/report.csv` (all numbers).

**Chance level (optional):** a model that guesses at random, for comparison:
```
python eval_models.py --tasks tasks --provider random --model guesser
```

## Folder layout

```
make_tasks.py     charts + questions with computed answers
list_models.py    lists Gemini/Gemma models available to your key
eval_models.py    asks one model; also holds the provider code and answer parser
run_all.py        unattended multi-model runner
score.py          report
data/             NIFTY 15-minute OHLC data (input)
tasks/
  images/         chart PNGs
  tasks.jsonl     one question per line, with its correct answer
  results/        model replies + run log
  report.txt      summary
```

## Task format (`tasks/tasks.jsonl`)

```json
{"id": "medium_012_hh_ll", "chart_id": "medium_012", "level": "medium",
 "type": "hh_ll", "image": "images/medium_012.png",
 "question": "Compare the last (rightmost) candle with the candle just before it ...",
 "choices": ["higher high only", "lower low only", "outside", "inside"],
 "answer": "inside", "margin_atr": 0.214, "source_end_time": 1724652900}
```

`margin_atr` is how close the call is: the price difference that decides the answer, divided by the 14-bar ATR. A small value means the two candles look almost the same.

## Tools and models declared

- **Models tested:** Gemini 3.5 Flash, Gemini 3.5 Flash Lite, Gemma 4 31B (via the Gemini API free tier). Gemini 3.1 Pro was attempted but is not available on the free tier.
- **Libraries:** Python, pandas, numpy, matplotlib. API calls use the Python standard library only.
- **Coding assistant:** the pipeline was written with help from Claude (Anthropic).
- **Data:** NIFTY 15-minute OHLC bars, Dec 2022 to Mar 2026, from the author's own market-data collection.

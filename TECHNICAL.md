# ChartBench: technical explanation

## 1. The problem and why it matters

Retail and professional traders increasingly ask AI assistants to read chart screenshots: "Is this an inside bar?", "Did it close above the upper band?", "Which swing high is higher?". These are not hard questions for a trader, but a wrong answer leads to a wrong entry, a wrong stop or a missed trade.

**Image family:** candlestick price charts of the NIFTY 50 index (15-minute bars), with and without common indicators (Bollinger bands, moving averages).

**Question:** how reliably do vision-language models read the basic facts on a candlestick chart, and *where* exactly do they fail?

## 2. Design

### 2.1 Answers come from data, not from people

Every chart is drawn from a window of real OHLC bars, and every correct answer is computed from those same numbers. There is no hand labelling, so:
- the answer key has no human mistakes,
- the benchmark can be regenerated or enlarged at any time (`--n`, `--seed`),
- each answer comes with a measured "closeness" (margin), which a human labeller could not give.

### 2.2 Three difficulty levels

| Level | Candles | Overlays | What it tests |
|---|---|---|---|
| easy | 20 | none | basic reading on a clean chart |
| medium | 60 | Bollinger bands (20, 2) | reading with one indicator |
| hard | 150 | Bollinger bands + 9 and 50 MAs | crowded chart, thin candles, overlapping lines |

Chart style matches common trading platforms: green/red candles, price axis on the right, light grid.

### 2.3 Question types

| Type | Question (short) | Answer computed as |
|---|---|---|
| `last_color` | Is the last candle green or red? | close vs open |
| `hh_ll` | Last candle vs previous: higher high only, lower low only, outside, inside? | compare highs and lows, wicks included |
| `ab_higher_high` | Candles A and B are labelled; which has the higher high? | compare the two highs |
| `green_count_last10` | How many of the last 10 candles are green? | count close > open |
| `bb_close` | Did the last candle close above, below or inside the Bollinger bands? (medium/hard only) | close vs bands |

These cover four reading skills: colour, wick comparison, counting, and position relative to an indicator line.

### 2.4 Close-call margin

For comparison questions each task records `margin_atr`: the deciding price difference divided by the 14-bar ATR. Results are split into tiny (< 0.1 ATR), small (0.1–0.3) and clear (> 0.3). This separates "the model can't read charts" from "the model can't see small differences".

### 2.5 Labels A and B instead of counting

Asking "is candle 37 higher than candle 52?" would mix two skills (counting and comparing). Labelling the two candles A and B tests comparison alone. Counting is tested separately and on purpose (`green_count_last10`).

### 2.6 Strict answer format

Each question lists the allowed answers. Replies are mapped to a choice by a parser that reads the last line first, because some models (Gemma) reason out loud before answering. Replies that match no choice, or more than one, are counted as **unreadable**, which counts as wrong and is also reported separately.

### 2.7 Running on free-tier APIs

Free tiers are often busy (503) or rate-limited (429). `run_all.py` takes turns between models, rests a busy model while using the others, drops retired models, abandons replies that never finish after 3 minutes, and saves every answer immediately. Question order is shuffled with a fixed seed, so partial runs cover all levels and every model sees the same order.

## 3. Assumptions and limits

- Charts are rendered by our own code (matplotlib), not screenshots from a trading platform. Real screenshots have more clutter, so our results are probably an *upper bound* on real-world accuracy.
- One instrument (NIFTY) and one timeframe (15 min). Chart reading should not depend on the instrument, but this is not tested.
- Questions are about *reading* the chart, not predicting price. We test perception, not trading skill.
- Models are run with default settings through the Gemini API free tier. Results may differ with paid tiers or other prompting.
- Doji candles (open = close) and exact ties are skipped, so every question has one clear correct answer.

## 4. Validation evidence

- `validate.py` recomputes every answer with a separate, independent implementation straight from the CSV, and checks that the images exist and the answer formats are valid. **Result: 555/555 answers confirmed, all images present, all formats valid** (`tasks/validation.txt`).
- **Mutation test of the checker:** 10 answers were deliberately changed to a wrong choice (spread across all 5 question types and all 3 levels). `validate.py` flagged exactly those 10 and no others, so the checker does detect a broken answer key.
- The answer parser has fixed test cases (plain answers, bold text, reasoning followed by an answer, ambiguous replies).
- A random-guess model gives the chance level for each question type, so model scores can be read against it.
- All raw model replies are kept in `tasks/results/*.jsonl` and can be inspected.

## 5. Findings

*(Filled in from `tasks/report.txt` when the runs finish.)*

**Early result (Gemini 3.5 Flash Lite, 83 answers, easy charts only):**
- Candle colour: 100% correct
- A vs B higher high: 86%
- HH / LL / inside / outside: 38%
- Counting green candles in the last 10: 25%
- Close calls (< 0.1 ATR): 50%; clear differences (> 0.3 ATR): 72%

So the model sees colours and large differences well, but is unreliable at comparing wicks between neighbouring candles and at counting, which are the two things traders most often ask about.

## 6. Reused components

- No existing benchmark or dataset is reused. Charts, questions and answers are all generated by this pipeline.
- Standard open-source libraries only: pandas, numpy, matplotlib.

## 7. Tools and models declared

- Models evaluated: Gemini 3.5 Flash, Gemini 3.5 Flash Lite, Gemma 4 31B IT (Gemini API). Gemini 3.1 Pro preview was attempted; it is not available on the free tier.
- The pipeline code was written with help from Claude (Anthropic), used as a coding assistant.

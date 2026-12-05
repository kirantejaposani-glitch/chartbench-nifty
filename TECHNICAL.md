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

**Task variation strategy.** Variation comes from four independent sources, so no two tasks are rewordings of each other:
- *What is asked:* 5 question types testing different skills.
- *How hard the image is:* 3 difficulty levels (bar count, candle width, number of overlays).
- *Which market moment:* each chart is a random window from Dec 2022 to Mar 2026, so trends, ranges, gaps and volatile days all appear.
- *Where the target is:* the A/B candles are placed at random positions, and the close-call margin varies continuously from near-equal to obvious.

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
- **Repeatability:** `repeat_check.py` regenerates the full task set from the data and seed and compares it with the submitted one. Result: 555/555 questions identical. The Docker image runs this check by default.
- **Execution log:** `tasks/results/run_log.txt` records every busy, rate-limit, timeout and dropped-model event during the runs.

### 4.1 Problems found during the runs, and how they were fixed

No model answer was ever edited by hand. All fixes were to the pipeline code, and affected answers were re-asked automatically.

| Problem seen | Cause | Fix |
|---|---|---|
| Runner appeared frozen with no output for minutes | Busy / rate-limit retries waited silently | Every retry is now logged with its reason and wait time |
| Gemma answers all marked unreadable | Gemma writes its reasoning first, then the answer; the parser read the whole reply | Skip parts the API marks as "thought", and read the answer from the last line / last sentence first. Unreadable rows are re-asked on the next run |
| Newest models never answered (Gemini 3.8 / 3.5 Flash) | Free-tier servers constantly overloaded (503) | Multi-model runner: rest a busy model and use the others meanwhile |
| Gemini 2.5 Flash refused | Retired for new API users (404) | Models returning 400/403/404 are dropped automatically with the reason logged |
| Runner stuck for 77 minutes | Server stopped mid-reply; the network read never ended | Each request runs with a hard 3-minute limit; a silent server is rested and the run continues |
| Only easy charts answered after hours | Questions were asked in file order (easy first) | Questions are shuffled with a fixed seed, so partial runs cover all levels |
| Models could not finish all 555 on free daily quotas | Free-tier requests-per-day limits | Fixed core set of 150 questions shared by all models; scoring compares models only on it |

## 5. Findings

All models are compared on the **same fixed core set of 150 questions** (seeded shuffle; every level and question type has at least 5 questions). Reproduce with `python score.py --tasks tasks --core 150` and `python mistakes.py --tasks tasks --core 150`.

Data frozen on 5 Dec 2026. Free-tier limits meant two models could not answer all 150 before the deadline; they are marked *(partial)* and their numbers are less certain.

### 5.1 Overall

| Model | Answered (of 150) | Correct |
|---|---|---|
| Gemini 3 Flash Preview *(partial)* | 45 | 84% |
| Gemma 4 31B | 150 | 82% |
| Gemma 4 26B A4B *(partial)* | 144 | 78% |
| Gemini 3.5 Flash Lite | 150 | 69% |
| Gemini 3.1 Flash Lite | 150 | 66% |

Unreadable replies: 0% for every model.

### 5.2 By question type (correct %, chance level in brackets)

| Question | Flash Preview* | Gemma 31B | Gemma 26B* | 3.5 Flash Lite | 3.1 Flash Lite |
|---|---|---|---|---|---|
| Last candle green/red (50%) | 90 | 97 | 94 | 89 | 92 |
| A vs B higher high (50%) | 100 | 97 | 94 | 89 | 92 |
| Close vs Bollinger bands (33%) | 89 | 100 | 100 | 100 | 95 |
| HH / LL / inside / outside (25%) | 70 | 72 | 53 | **28** | **19** |
| Count green in last 10 (9%) | 67 | 36 | 48 | 36 | 28 |

\* partial

### 5.3 What this means

**1. Simple looks are reliable.** Every model reads candle colour, compares two labelled highs and places the close against Bollinger bands at roughly 90–100%.

**2. "Did this bar break the previous one?" is where models split.** On HH/LL questions the two Flash Lite models score **19% and 28%, at or below the 25% you would get by guessing**. The mistake analysis shows *how*: when only one side of the previous bar was broken (higher high only / lower low only, 26 of the 32 HH/LL questions) the Lite models are right only 1/11 and 2–4/15 times. They answer "inside" or "outside" instead, as if they judge both ends of the candle together. The larger models get most of these right (Gemma 31B: 10/11 and 9/15).

**3. Counting is weak for every model.** Even the best scores 67%, most 28–48%. Misses are usually **off by one**, and in a consistent direction per model: the Lite models count **too low** (16/25 and 14/25 too low), the Gemmas count **too high** (12/25 and 9/25 too high). The models lose track of where "the last 10" starts.

**4. Small differences fool models.** When the deciding price difference is 0.1–0.3 ATR, accuracy drops to 31–62%; when it is above 0.3 ATR, it is 79–97%.

**5. Crowding hurts some models more than others.** Gemma 31B falls from 92% (easy) to 73% (hard) and Gemma 26B from 94% to 66%; 3.1 Flash Lite drops to 56% on hard charts.

**Practical takeaway for traders:** an AI assistant can be trusted to tell you a candle's colour or where it closed against a band. It should **not** be trusted, without checking, to say whether a bar broke the previous high or low, or to count bars. Those are exactly the reads many entry rules depend on.

### 5.4 Beyond trading: charts as a general stress test

Each question type isolates a general visual skill, and charts make that skill measurable because every answer is exact and every difficulty knob (size, crowding, closeness) can be turned on purpose.

| Chart question | General visual skill | Where the same skill matters |
|---|---|---|
| Did the bar break the previous high / low? | Comparing the edges of two small neighbouring objects | Engineering drawings, X-rays, dashboards |
| Count green bars in the last 10 | Counting small repeated objects | Cells in microscopy, items on a shelf, table rows |
| Highs 0.1–0.3 ATR apart | Seeing fine differences | Quality inspection, gauges and meters |
| 150 bars + 3 overlapping lines | Reading detail in clutter | Busy screens, maps, satellite images |

We tested charts only, so transfer to these domains is a **hypothesis our results suggest, not a result we measured**. The pipeline design (render images from structured data, compute answers from that data, control difficulty) carries over directly to such domains wherever the ground truth can be generated.

### 5.5 Limits of these numbers

- Some cells are small (for example only 3 true "inside" and 3 true "outside" HH/LL questions in the core set), so single percentages can move by 10+ points with a few answers.
- Two models are partial (see table).
- Only Google-served models were tested, because no paid API credits were available during the build phase. The pipeline already supports Anthropic, OpenAI and local Ollama models (`eval_models.py`).

## 6. Reused components

- No existing benchmark or dataset is reused. Charts, questions and answers are all generated by this pipeline.
- Standard open-source libraries only: pandas, numpy, matplotlib.

## 7. Tools and models declared

- Models evaluated (all through the Gemini API free tier): Gemini 3 Flash Preview, Gemini 3.5 Flash Lite, Gemini 3.1 Flash Lite, Gemma 4 31B IT, Gemma 4 26B A4B IT.
- Attempted but not usable on the free tier: Gemini 3.1 Pro Preview (always rate-limited), Gemini 3.5 Flash and 3.8 Flash (always overloaded), Gemini 2.5 Flash (retired for new users).
- The pipeline code was written with help from Claude (Anthropic), used as a coding assistant.

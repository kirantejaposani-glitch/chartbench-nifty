# ChartBench - runs the full pipeline in a clean container.
#
# Build:
#   docker build -t chartbench .
#
# Offline steps (no API key needed): make tasks, validate, score the saved results
#   docker run --rm chartbench
#
# Ask models (needs a free Gemini key):
#   docker run --rm -e GEMINI_API_KEY=your-key chartbench \
#       python run_all.py --tasks tasks --hours 1 --limit 20 --models gemini-3.5-flash-lite

FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["sh", "-c", "\
python make_tasks.py --data data/NIFTY_15min.csv --out fresh_tasks --n 40 --seed 7 && \
python validate.py --data data/NIFTY_15min.csv --tasks fresh_tasks && \
python repeat_check.py fresh_tasks tasks && \
python score.py --tasks tasks --core 150 && \
python mistakes.py --tasks tasks --core 150"]

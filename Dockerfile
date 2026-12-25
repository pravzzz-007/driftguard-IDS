FROM python:3.13-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DRIFTGUARD_ENV=production \
    DRIFTGUARD_DB_PATH=/tmp/driftguard.db \
    PORT=7860

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config.yaml main.py ./
COPY src/ ./src/
COPY app/ ./app/
COPY models/static/ ./models/static/
COPY models/adaptive/ ./models/adaptive/
COPY models/versions/adaptive_v1.pkl ./models/versions/adaptive_v1.pkl
COPY models/versions/version_history.json ./models/versions/version_history.json
COPY data/processed/demo_replay.csv.gz ./data/processed/demo_replay.csv.gz
COPY data/reports/ ./data/reports/
COPY experiments/phase4_results.json ./experiments/phase4_results.json
COPY experiments/figures/ ./experiments/figures/

EXPOSE 7860
CMD ["sh", "-c", "gunicorn app.app:app --bind 0.0.0.0:${PORT:-7860} --workers 1 --threads 4 --timeout 120"]

FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg curl && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-stt.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-stt.txt

COPY . .

RUN mkdir -p /app/data /app/uploads

ENV HOST=0.0.0.0
ENV PORT=8000
ENV MAT_DB_PATH=/app/data/data.db
ENV WHISPER_MODEL=base
ENV SEED_SAMPLES=true

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/health || exit 1

CMD ["python", "app.py"]

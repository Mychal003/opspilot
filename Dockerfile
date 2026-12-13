# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# ping is used by the diagnostics module
RUN apt-get update && apt-get install -y --no-install-recommends iputils-ping \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
# locked versions with sha256 hashes, wheels only (no setup scripts run at install time)
RUN pip install --require-hashes --only-binary :all: -r requirements.txt

COPY app ./app
COPY runbooks ./runbooks

RUN useradd --create-home --uid 10001 opspilot
USER opspilot

ENV LLM_BACKEND=anthropic RETRIEVER=bm25
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]

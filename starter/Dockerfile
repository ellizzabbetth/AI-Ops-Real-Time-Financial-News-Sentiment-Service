# Task 4: Docker image for the FastAPI financial sentiment service

# ---------- Stage 1: Install dependencies ----------
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install native build tools required by fasttext.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install dependencies from requirements.txt
COPY requirements.txt .

RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.txt

# ---------- Stage 2: Runtime image ----------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:${PATH}" \
    HF_HOME=/home/app/.cache/huggingface \
    PORT=8000

WORKDIR /app

# Create a non-root application user.
RUN useradd --create-home --uid 1000 app

# Copy the installed dependencies.
COPY --from=builder /opt/venv /opt/venv

# Copy the FastAPI application.
COPY --chown=app:app app/ ./app/

# Run as a non-root user.
USER app

# Expose the API port.
EXPOSE 8000

# Health check using Python's standard library.
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://localhost:' + os.environ.get('PORT', '8000') + '/health', timeout=4)" || exit 1

# Start FastAPI using the package-qualified import.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]

# EBA Analyst: API and worker (one image, two commands). Data and secrets are NOT in the image:
#   - settings and secrets come from the environment (see .env.example; DATABASE_URL must be the least-privilege role eba_app),
#   - the built UI is mounted at /app/ui (EBA_UI_DIR),
#   - the BNM view reads its run folder from /app/data/bnm (volume), the ML registry/thesis runs use /app/data/ml (volume),
#   - uploads go to EBA_STORAGE (/data/storage, volume).
# deploy/docker-compose.yml runs the whole platform (deploy/README.md); docs/ops/docker.md has the single-container commands.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLCONFIGDIR=/tmp/matplotlib \
    EBA_ENV=production \
    EBA_UI_DIR=/app/ui \
    EBA_STORAGE=/data/storage

# OpenMP runtime needed by xgboost and scikit-learn
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# runtime requirements only (pytest, httpx, ruff are in requirements-dev.txt)
COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

# the application, its configuration (config/auth.yaml, panel.yaml, editions.yaml, dimensions, bnm, profiles) and the scripts
# an operator runs in the container: init_db / import_data / reset_data ..., the BNM scripts, the SQL role scripts (roles, grants,
# apply_grants) and the one-shot migration task of the compose stack (scripts/docker/migrate.sh)
COPY app/ ./app/
COPY config/ ./config/
COPY scripts/__init__.py scripts/common.py ./scripts/
COPY scripts/data/ ./scripts/data/
COPY scripts/db/ ./scripts/db/
COPY scripts/bnm/ ./scripts/bnm/
COPY scripts/docker/migrate.sh ./scripts/docker/migrate.sh

RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/logs /app/data /app/ui /data/storage \
    && chown -R appuser:appuser /app /data

USER appuser

EXPOSE 8000

# the API answers 200 on /api/health (status ok|degraded); the worker container disables this check (it has no HTTP port)
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"]

# the worker runs the same image with:  python -m app worker
CMD ["python", "-m", "app", "serve", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/srv/backend
WORKDIR /srv

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt backend/requirements-intelligence.txt ./backend/
RUN python -m pip install --no-cache-dir -r backend/requirements-intelligence.txt
COPY --chown=10001:10001 backend/app ./backend/app
COPY --chown=10001:10001 backend/intelligence ./backend/intelligence
COPY --chown=10001:10001 artifacts/models ./artifacts/models
RUN mkdir -p artifacts/figures artifacts/metrics datasets/processed \
    && chown -R 10001:10001 artifacts datasets
USER 10001:10001
# Check the pinned dependencies, native libraries and model on the target OS.
RUN python -c "from app.main import app; from intelligence.predictor import load_model; from intelligence.campaign_optimizer import optimize_campaign; load_model()"
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

# InternPilot AI worker — P1 skeleton. No Playwright/Chromium in this image until P6 (ADR-002).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN useradd --create-home --uid 10001 worker
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir . && rm -rf /root/.cache
USER worker
# Secrets come from the platform's environment only. Defaults keep the policy: SUBMISSION_MODE=disabled.
ENV SUBMISSION_MODE=disabled WORKER_MODE=dry_run MODEL_CALLS_ENABLED=false
CMD ["python", "-m", "internpilot.worker", "--loop"]

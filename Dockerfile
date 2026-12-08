FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AI_LOG_ANALYZER_DATA_DIR=/app/data

COPY requirements/runtime.lock requirements/runtime.lock
RUN python -m pip install --no-cache-dir -r requirements/runtime.lock
COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
COPY config/settings.json config/settings.json
RUN python -m pip install --no-cache-dir '.[web,postgres]' -c requirements/runtime.lock \
    && mkdir -p /app/data \
    && chown 10001:10001 /app/data

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/health', timeout=2).close()"]
CMD ["python", "-m", "uvicorn", "ai_log_analyzer.web.server:create_app", "--factory", "--host", "0.0.0.0"]

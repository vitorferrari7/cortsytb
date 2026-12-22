FROM node:22-bookworm-slim AS javascript
FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    WHISPER_CACHE_DIR=/app/.cache/whisper
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg libass-dev fonts-dejavu-core libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=javascript /usr/local/bin/node /usr/local/bin/node
COPY requirements.lock ./
RUN pip install -r requirements.lock
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p input output credentials .cache/whisper \
    && chown -R appuser:appuser /app
COPY --chown=appuser:appuser src ./src
COPY --chown=appuser:appuser auth_youtube.py ./
COPY --chown=appuser:appuser .streamlit ./.streamlit
USER appuser
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=3)"
CMD ["streamlit", "run", "src/app.py", "--server.address=0.0.0.0", "--server.port=8501"]

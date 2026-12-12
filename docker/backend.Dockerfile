FROM python:3.12-slim AS builder

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY backend/pyproject.toml /build/pyproject.toml
COPY backend/app /build/app

RUN pip wheel --no-cache-dir --wheel-dir /wheels /build

FROM python:3.12-slim AS runtime

WORKDIR /app/backend

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_HOST=0.0.0.0 \
    APP_PORT=8000 \
    UVICORN_WORKERS=2

RUN groupadd --gid 10001 legacyx \
    && useradd --uid 10001 --gid 10001 --create-home legacyx

COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels legacyx-backend \
    && rm -rf /wheels

COPY backend/alembic.ini /app/backend/alembic.ini
COPY backend/app /app/backend/app
COPY docker/backend-entrypoint.sh /app/docker-entrypoint.sh

RUN sed -i 's/\r$//' /app/docker-entrypoint.sh \
    && chmod 755 /app/docker-entrypoint.sh \
    && mkdir -p /app/uploads /app/generated \
    && chown -R legacyx:legacyx /app

USER legacyx
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=4 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live', timeout=3)"]

ENTRYPOINT ["/app/docker-entrypoint.sh"]

# Reproducible local image for the locked FastAPI backend.
FROM python:3.12-slim AS backend-build
COPY --from=ghcr.io/astral-sh/uv:0.12.11 /uv /uvx /bin/
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/app ./app

FROM backend-build AS runtime
WORKDIR /app/backend

COPY docker-start.sh /app/docker-start.sh
RUN chmod +x /app/docker-start.sh

ENV PATH="/app/backend/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE="1" \
    PYTHONUNBUFFERED="1"

EXPOSE 8000
ENTRYPOINT ["/app/docker-start.sh"]

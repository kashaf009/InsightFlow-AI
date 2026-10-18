# Reproducible local image for the Phase 0 FastAPI smoke path.
FROM python:3.12-slim AS backend-build
WORKDIR /app/backend
RUN pip install --no-cache-dir \
    "fastapi==0.143.3" \
    "uvicorn[standard]==0.54.0"

FROM backend-build AS runtime
WORKDIR /app

COPY backend/app /app/backend/app
COPY docker-start.sh /app/docker-start.sh
RUN chmod +x /app/docker-start.sh

ENV PYTHONDONTWRITEBYTECODE="1" \
    PYTHONUNBUFFERED="1"

EXPOSE 8000
ENTRYPOINT ["/app/docker-start.sh"]

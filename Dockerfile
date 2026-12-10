# One container: build the React app, then serve it + the API with FastAPI.
# Railway builds this automatically; mount a volume at /app/data for SQLite + uploads.

FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data \
    SAMPLES_DIR=/app/sample-assets
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/app backend/app
# Only the pinned public interface demos; never the gated full dataset or annotations.
# Outside /app/data so a Railway Volume cannot hide the packaged videos.
RUN PYTHONPATH=backend python -m app.sample_assets --dest /app/sample-assets
COPY rules/laws rules/laws
COPY --from=web /web/dist frontend/dist
RUN mkdir -p /app/data
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]

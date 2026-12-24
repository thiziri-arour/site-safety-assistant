# Public demo on Render (free plan): one container serves the website and the API.
# Build context is the repository root.
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    DEMO_MODE=1 DATA_DIR=/app/data WEB_DIST=/app/web/dist FORWARDED_ALLOW_IPS=*
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY deploy/render/requirements.txt .
RUN pip install -r requirements.txt
COPY app app
COPY config config
COPY data/rules data/rules
COPY demo demo
COPY --from=web /web/dist web/dist
RUN useradd --create-home app && chown -R app /app/data
USER app
EXPOSE 10000
CMD ["sh", "-c", "uvicorn app.api:app --host 0.0.0.0 --port ${PORT:-10000} --proxy-headers"]

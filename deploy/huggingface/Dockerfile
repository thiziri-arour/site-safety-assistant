# Online demo on Hugging Face Spaces: one container serves the website and the API on port 7860.
# The Space only holds this file and its README; the code comes from the GitHub repository.
FROM node:22-slim AS web
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
ARG REPO=https://github.com/thiziri-arour/site-safety-assistant.git
ARG REF=main
RUN git clone --depth 1 --branch $REF $REPO /src
WORKDIR /src/web
RUN npm ci && npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu

RUN useradd -m -u 1000 user
WORKDIR /app
COPY --from=web /src/requirements.txt .
RUN pip install -r requirements.txt
COPY --from=web --chown=user /src /app
RUN rm -rf /app/web/node_modules

USER user
ENV HOME=/home/user \
    HF_HOME=/home/user/.cache/huggingface \
    DEMO_MODE=1 \
    DATA_DIR=/home/user/data \
    RULES_DIR=/app/data/rules \
    WEB_DIST=/app/web/dist \
    PUBLIC_URL=""
EXPOSE 7860
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "7860", "--proxy-headers", "--forwarded-allow-ips", "*"]

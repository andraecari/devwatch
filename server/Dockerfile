# Build context is the repo root (see compose.yml).

FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web ./
RUN npm run build

FROM python:3.12-slim AS base
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM base AS test
RUN pip install --no-cache-dir pytest==8.3.4 httpx==0.28.1
COPY server/app app
COPY server/tests tests
CMD ["python", "-m", "pytest", "-q", "tests"]

FROM base AS runtime
COPY server/app app
COPY --from=web /web/dist static
RUN useradd --uid 1000 --create-home devwatch && mkdir /data && chown devwatch /data
USER devwatch
ENV DEVWATCH_DB=/data/devwatch.db DEVWATCH_STATIC=/srv/static FORWARDED_ALLOW_IPS=*
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]

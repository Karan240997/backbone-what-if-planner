FROM node:24-bookworm-slim AS web-build
WORKDIR /src
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --extra analytics
COPY planner ./planner
COPY api ./api
COPY gen ./gen
COPY scenarios ./scenarios
COPY bench/results.json bench/dense-250.json bench/tcp-replay.json ./bench/
# FastAPI serves these compiled assets at the same origin as the JSON API.
COPY --from=web-build /src/dist ./web/dist
RUN mkdir -p /state && chown 10001:10001 /state
USER 10001:10001
ENV PATH="/app/.venv/bin:$PATH" \
    BACKBONE_DB_PATH="/state/planner.sqlite3" \
    BACKBONE_WEB_DIST="/app/web/dist" \
    PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]

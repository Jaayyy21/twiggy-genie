# Build from the repo root, because the seed needs data/:
#   docker build -f backend/Dockerfile -t twiggy-backend .
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv

WORKDIR /srv/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-cache

COPY backend/ ./
COPY data/ /srv/data/

ENV PATH="/srv/backend/.venv/bin:$PATH" PYTHONUNBUFFERED=1
# Files keep the permissions they had on the build machine, so make them readable for "app".
RUN useradd --no-create-home app && chmod -R a+rX /srv/backend /srv/data
USER app

# Free hosts have no separate release step, so migrate and seed on start. Both are idempotent.
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]

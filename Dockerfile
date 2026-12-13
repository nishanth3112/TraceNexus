# The API image. Build from the repo root: docker build --platform linux/amd64 -t trace-nexus-api .
FROM python:3.12-slim

# LightGBM needs OpenMP at runtime.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1
WORKDIR /app

# Dependencies first, so a code change doesn't reinstall them.
COPY pyproject.toml uv.lock .python-version ./
COPY apps/api/pyproject.toml apps/api/
RUN uv sync --frozen --no-dev --package trace-nexus --no-install-workspace

COPY apps/api apps/api
COPY data/knowledge data/knowledge
COPY evals/results/latest.json evals/results/latest.json
RUN uv sync --frozen --no-dev --package trace-nexus

# Run as a user that can write only the Etherscan cache and its own home (CrewAI's store).
RUN useradd --create-home app && mkdir -p data/raw && chown app data/raw
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["sh", "apps/api/scripts/start.sh"]

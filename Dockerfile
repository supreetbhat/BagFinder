# The public demo, packed for Google Cloud Run.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_CACHE=1 HF_HOME=/app/model PATH=/app/.venv/bin:$PATH

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

# Put the model into the package, so the server never has to download it.
RUN python -c "from bagfinder.embed import load_model; load_model()"
COPY demo ./demo

ENV HF_HUB_OFFLINE=1 BAGFINDER_DEMO=1 BAGFINDER_DATA=/tmp/data PORT=8080
RUN useradd --no-create-home clerk
USER clerk
# One process only: the list of demo visitors lives in its memory.
# Google sits in front and says if the visitor used https, so we trust its headers.
CMD exec uvicorn bagfinder.web:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips "*"

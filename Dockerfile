# One image for both the MCP server and the app. compose.yaml picks which one to run.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_HEADLESS=true

WORKDIR /app

# Installed before the code is copied, so code changes do not reinstall the packages.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-cache

COPY .streamlit ./.streamlit
COPY src ./src

# Run as a normal user, who may only write to the database folder.
RUN useradd --create-home --uid 1000 shop && mkdir resources && chown shop:shop resources
USER shop

EXPOSE 8501
CMD ["streamlit", "run", "src/app.py"]

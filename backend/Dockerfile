FROM python:3.12-slim
# git is required at runtime — the white-box analyzer shells out to `git clone`.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates ripgrep \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN pip install --no-cache-dir uv
# Copy the source before installing — setuptools needs the `app` package
# present to build the project.
COPY . .
RUN uv pip install --system .
EXPOSE 8000
# Default = API. The worker service overrides this with `python worker.py`.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

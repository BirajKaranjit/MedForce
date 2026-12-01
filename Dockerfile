# One-command run:  docker build -t m3v . && docker run --rm m3v
# Runs the four scripted scenarios offline. No API key, model or network is needed at run time.
# NOTE: build and run validated with Docker Desktop on 2026-12-01.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.lock pyproject.toml README.md ./
RUN pip install --no-cache-dir -r requirements.lock
COPY src ./src
COPY configs ./configs
COPY ledger ./ledger
COPY docs ./docs
COPY results ./results
COPY independent_view ./independent_view
COPY scripts ./scripts
COPY tests ./tests
COPY Makefile ./
RUN pip install --no-cache-dir -e .
ENTRYPOINT ["m3v"]
CMD ["demo", "--scenario", "all"]

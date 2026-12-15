# Build with: docker build -t m3v .
# Interactive run: docker run --rm -it --mount "type=bind,source=$($PWD.Path),target=/app" m3v
# The numbered menu can run the scripted demo offline; no API key or network is needed.
# NOTE: build and run validated with Docker Desktop on 2026-12-01.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.lock pyproject.toml README.md ./
RUN pip install --no-cache-dir -r requirements.lock
COPY main.py ./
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
ENTRYPOINT ["python", "main.py"]

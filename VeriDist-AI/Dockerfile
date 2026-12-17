# Reproducible environment: Python + Java + pinned TLA+ tools.
FROM python:3.12-slim

ARG TLA_VERSION=1.8.0
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jre-headless curl make git \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -r requirements.txt && pip install --no-cache-dir -e . --no-deps

RUN mkdir -p tools && curl -fsSL -o tools/tla2tools.jar \
      https://github.com/tlaplus/tlaplus/releases/download/v${TLA_VERSION}/tla2tools.jar

COPY . .
ENV VERIDIST_ROOT=/app
CMD ["veridist", "validate"]

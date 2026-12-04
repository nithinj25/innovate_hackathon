FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update \
    && apt-get install -y --no-install-recommends git less \
    && rm -rf /var/lib/apt/lists/*

# Depth 1: the image holds the base commit only, no later history.
RUN git init -q /app \
    && cd /app \
    && git remote add origin https://github.com/pallets/click.git \
    && git fetch -q --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
    && git checkout -q cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

WORKDIR /app

RUN pip install --no-cache-dir pytest==9.2.0 pytest-json-report==1.5.0 \
    && pip install --no-cache-dir -e .

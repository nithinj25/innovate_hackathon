FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update \
    && apt-get install -y --no-install-recommends git less \
    && rm -rf /var/lib/apt/lists/*

# Depth 1: the image holds the base commit only, no later history.
RUN git init -q /app \
    && cd /app \
    && git remote add origin https://github.com/pallets/click.git \
    && git fetch -q --depth 1 origin 874ca2bc1c30d93a4ac6e36a15ed685eafe89097 \
    && git checkout -q 874ca2bc1c30d93a4ac6e36a15ed685eafe89097

WORKDIR /app

RUN pip install --no-cache-dir pytest==9.2.0 pytest-json-report==1.5.0 \
    && pip install --no-cache-dir -e .

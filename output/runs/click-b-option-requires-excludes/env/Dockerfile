# Task environment: pallets/click at 8.5.1 (cf19179e8e2fd54c601378cec9e0d21bb12b6fb1).
# Base image pinned by digest; test dependencies pinned; no network is needed at test time.
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates less \
    && rm -rf /var/lib/apt/lists/*
ARG BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
WORKDIR /app
# Fetch exactly the base commit and assert HEAD equals it.
RUN git init -q . \
    && git remote add origin https://github.com/pallets/click.git \
    && git fetch -q --depth 1 origin "$BASE_COMMIT" \
    && git checkout -q FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = "$BASE_COMMIT" \
    && git remote remove origin \
    && git config --global user.email crucible@example.invalid \
    && git config --global user.name crucible
RUN pip install --no-cache-dir flit_core==3.12.0 pytest==9.0.2 pluggy==1.6.0 iniconfig==2.3.0 packaging==26.0 pygments==2.20.0 \
    && pip install --no-cache-dir --no-build-isolation --no-deps -e . \
    && test -z "$(git status --porcelain)"

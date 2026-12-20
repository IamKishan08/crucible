# Crucible task environment: pallets/click at a pinned release commit.
# Self-contained: build with `docker build environment/`.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates patch less \
 && rm -rf /var/lib/apt/lists/*

ARG CLICK_REPO=https://github.com/pallets/click.git
# base_tag = 8.5.1
ARG BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

WORKDIR /app
# Fetch exactly one commit (no branch drift), keep .git so `git diff` works for agents.
RUN git init -q . \
 && git remote add origin "$CLICK_REPO" \
 && git fetch -q --depth 1 origin "$BASE_COMMIT" \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "$BASE_COMMIT" \
 && git config --global user.email "crucible@localhost" \
 && git config --global user.name "crucible"

# Test dependencies pinned to the versions in Click's own uv.lock at this commit.
RUN pip install -e . \
 && pip install "pytest==9.0.2" "pluggy==1.6.0" "iniconfig==2.3.0" "packaging==26.0" "pygments==2.20.0"

# Sanity: fail the build if the baseline suite is not green.
RUN python -m pytest -q -p no:cacheprovider tests -x > /tmp/baseline.log 2>&1 || (tail -50 /tmp/baseline.log; exit 1)

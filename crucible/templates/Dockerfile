# Task environment: ${repo} at ${base_tag} (${base_commit}).
# Base image pinned by digest; test dependencies pinned; no network is needed at test time.
FROM ${base_image}
RUN apt-get update && apt-get install -y --no-install-recommends ${apt_packages} \
    && rm -rf /var/lib/apt/lists/*
ARG BASE_COMMIT=${base_commit}
WORKDIR /app
# Fetch exactly the base commit and assert HEAD equals it.
RUN git init -q . \
    && git remote add origin ${repo_url} \
    && git fetch -q --depth 1 origin "$$BASE_COMMIT" \
    && git checkout -q FETCH_HEAD \
    && test "$$(git rev-parse HEAD)" = "$$BASE_COMMIT" \
    && git remote remove origin \
    && git config --global user.email crucible@example.invalid \
    && git config --global user.name crucible
RUN pip install --no-cache-dir ${build_deps} ${test_deps} \
    && pip install --no-cache-dir --no-build-isolation --no-deps -e . \
    && test -z "$$(git status --porcelain)"

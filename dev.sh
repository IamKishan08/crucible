#!/usr/bin/env bash
# Run a command inside the crucible-dev container, with the workspace mounted at the
# Docker Desktop host-path prefix so nested bind mounts resolve on the daemon.
# An untracked crucible/.env (ANTHROPIC_API_KEY=...) is loaded as environment variables if present.
HERE="$(cd "$(dirname "$0")" && pwd)"
W=/run/desktop/mnt/host/c/DATAS/Hackathon
ENVFILE=()
[ -f "$HERE/.env" ] && ENVFILE=(--env-file "$(cygpath -m "$HERE/.env" 2>/dev/null || echo "$HERE/.env")")
# pass host values only when set, so they never blank out the .env file
PASS=(-e PYTHONPATH=.)
for v in ANTHROPIC_API_KEY REPLAY; do [ -n "${!v+x}" ] && PASS+=(-e "$v"); done
# DEV_PORT=8765 publishes that port on the host's loopback only (used by `make serve`)
[ -n "${DEV_PORT:-}" ] && PASS+=(-p "127.0.0.1:$DEV_PORT:$DEV_PORT" -e "CRUCIBLE_PORT=$DEV_PORT")
MSYS_NO_PATHCONV=1 exec docker run --rm -i \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "C:/DATAS/Hackathon:$W" -w "$W/${DEV_CWD:-crucible}" \
  "${ENVFILE[@]}" "${PASS[@]}" \
  crucible-dev:latest bash -lc "$*"

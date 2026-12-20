#!/bin/bash
# Install/refresh Crucible Live on an Ubuntu 24.04 host that already has docker, caddy and the repo
# cloned at /home/crucible/crucible with its venv (see deploy/README.md). Run as root.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -q docker-compose-v2 docker-buildx >/dev/null   # harbor needs 'docker compose'
cd /home/crucible/crucible
sudo -u crucible git pull --ff-only
sudo -u crucible .venv/bin/pip install -q -r deploy/requirements.txt -r requirements.in
[ -d vendor/click ] || sudo -u crucible env PATH=/home/crucible/crucible/.venv/bin:$PATH .venv/bin/python -m crucible setup
install -m 644 deploy/crucible-live.service /etc/systemd/system/crucible-live.service
install -m 644 deploy/Caddyfile /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl enable --now crucible-live
systemctl restart crucible-live
systemctl reload caddy || systemctl restart caddy
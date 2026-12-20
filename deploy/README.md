# Crucible Live (deployed prototype)

**Live:** https://13-207-138-23.sslip.io

A web front-end for the shipped task packages plus a **live runner** that executes the official validation
matrix on demand:

| Button | What actually runs on the server |
|---|---|
| `harbor run -a nop` | `harbor run -p output/tasks/<task> -a nop -k 1 -o <dir> --no-delete -y` → expect **0.0** |
| `harbor run -a oracle` | same with `-a oracle` → expect **1.0** |
| Try a decoy | oracle run of a temp copy of the task whose `solution.patch` is an LLM-written decoy → expect **< 1.0** |
| Try a mutant | oracle run of a temp copy whose `solve.sh` applies the reference patch **plus one AST mutant** → killed mutants give **< 1.0**; known survivors give 1.0 (shown honestly) |
| Crucible unit tests | `python -m pytest unit_tests -q` |

Pages: `/` is the factory website (`site/`), `/v2` the Story view, `/engineer` the Engineer view. The buttons above
run on the 6-Dec submission's tasks, frozen in `deploy/legacy/`.

**Homepage Live mode (current tasks in `output/tasks`):** `GET /api/ping` and
`GET /api/run?action=pipeline&task=A..E|all` stream `REPLAY=1 CRUCIBLE_SANDBOX=output/live/<time>-<axis> python -m crucible all <axis>`:
the whole factory rebuilds the task from the replay cache (0 model calls; the server holds no API key) and
writes only into the sandbox (the last 3 are kept). One heavy run at a time: while it runs, the Harbor buttons
answer "busy". Closing the page stops it; time limit 30 min per task, 100 min for all. Needs `vendor/click`
(`python -m crucible setup`, once).

Output streams from the real process. Only these fixed actions exist (no user text reaches a shell); jobs run one at
a time from a bounded queue; containers kept by `--no-delete` are removed after each run.

## Hosting
- AWS EC2 `t3.large`, Ubuntu 24.04, ap-south-1, Elastic IP `13.207.138.23`; Docker + Compose, Harbor 0.25.0.
- `uvicorn deploy.app:app` behind Caddy (automatic Let's Encrypt TLS for the `sslip.io` name).
- Security group: 80/443 public, 22 restricted to the admin IP.

## Reproduce on any Ubuntu host with Docker
```bash
sudo apt-get install -y docker.io docker-compose-v2 docker-buildx caddy git python3-venv
sudo useradd -m crucible && sudo usermod -aG docker crucible
sudo -u crucible git clone https://github.com/IamKishan08/crucible /home/crucible/crucible
cd /home/crucible/crucible && sudo -u crucible python3 -m venv .venv
sudo bash deploy/install.sh      # installs deps, systemd unit and Caddyfile (edit the hostname in deploy/Caddyfile)
```
Local run without TLS: `pip install fastapi "uvicorn[standard]" && uvicorn deploy.app:app --port 8000`.
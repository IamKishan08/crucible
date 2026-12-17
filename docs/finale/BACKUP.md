# Finale backup plan: nothing on stage depends on a single thing working

## Fallback ladder (move down one rung the moment something stalls for more than 10 s)

| # | What you show | Needs | How |
|---|---|---|---|
| 1 | **Live site** in presenter mode | venue Wi-Fi or phone hotspot | `https://13-207-138-23.sslip.io/?present=1` |
| 2 | Live site; "Mark it live" auto-falls back to a **recorded real run** (labelled) | internet | nothing to do: automatic on error, busy server or timeout |
| 3 | **Laptop-local server** with the same pages and data | nothing (offline) | `.venv\Scripts\uvicorn deploy.app:app --port 8000` → `http://127.0.0.1:8000/?present=1`. "Mark it live" uses the recordings unless Docker Desktop is running |
| 4 | **Page straight from disk** | a browser | open `deploy/static/index.html` (bundled snapshot + recordings) |
| 5 | **Deck PDF** | any PDF viewer, USB stick | `submission/Crucible_Finale_Deck.pdf` |
| 6 | **Demo video**, offline copy | video player | download the Drive video to the laptop the day before |

## Pre-flight: 30 min before
- [ ] Laptop charged, charger, **HDMI and USB-C adapters**, clicker (→ / ← work in presenter mode)
- [ ] Phone hotspot on, with the laptop paired as a second network
- [ ] `curl https://13-207-138-23.sslip.io/healthz` → `{"ok":"true"}`
- [ ] Warm the server: on the site press **Mark it live** once for Exam A Answer 1 (it pulls Docker layers into cache, so the on-stage run takes ~35 s)
- [ ] Browser: zoom 100%, bookmarks bar hidden, notifications off (Windows Focus assist on), only these tabs:
  1. `/?present=1` (pitch)
  2. `/engineer` (for technical questions)
  3. `/report` (validation report)
  4. GitHub repo
  5. local fallback `http://127.0.0.1:8000/?present=1` (start uvicorn first)
- [ ] In the Story tab, scroll to the top and press **P** if presenter mode isn't on
- [ ] Deck PDF and the offline video open in the background
- [ ] Glass of water. Breathe. The live run takes ~35 s: rehearse the line you say while it runs

## If a judge asks for something unplanned
- "Run the blank sheet": game section, dropdown → **A blank answer sheet** → Mark it live → 0%
- "Show me the actual test code": Exam section → **See the test code**
- "Show the logs or the task files": `/engineer` → pick the task → tabs (instruction / patch / tests / gauntlet / environment); the Live Lab there can run nop, oracle, decoys **and mutants**
- "Prove reproducibility": README quick start; `docs/VALIDATION.md` clean-room section

## Server facts (for the team, not the stage)
EC2 `t3.large` ap-south-1, Elastic IP `13.207.138.23`, Caddy TLS, `crucible-live` systemd unit. Redeploy: push to `main`, then on the server `sudo bash /home/crucible/crucible/deploy/install.sh`. Logs: `journalctl -u crucible-live -n 100`.

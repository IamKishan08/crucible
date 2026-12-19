"""`make serve`: live mode for the website.

Serves site/ and streams real pipeline actions into the page (Server-Sent Events). Only a fixed list of
actions can run, one at a time, against shipped task ids; nothing calls a model. Live outputs go to
output/runs/live/ so the shipped evidence is never touched. Bound to the host's loopback (see dev.sh).

  GET /api/ping                     -> {"live": true, "tasks": [...], "actions": [...]}
  GET /api/run?action=A&task=T      -> text/event-stream of {"line": ...}, then {"done": true, "code": n}

action=pipeline&task=<A..E|all> reruns the factory itself with REPLAY=1 (every model answer from the cache, so
0 live calls and no API key needed) into a fresh sandbox, output/live/<time>-<axis>/ (CRUCIBLE_SANDBOX). Closing
the page stops the run.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import shutil
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .config import load_config

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
ACTIONS = {
    "unit": {"label": "Crucible's unit tests", "task": False},
    "demo": {"label": "Feature demo, before and after", "task": True},
    "matrix": {"label": "Harbor nop and oracle", "task": True},
    "pipeline": {"label": "Rerun the factory from the cache (REPLAY=1, 0 model calls) into output/live/", "task": "axis"},
}
_lock = threading.Lock()


def _tasks(cfg) -> list[str]:
    return sorted(p.name for p in (cfg.output_dir / "tasks").iterdir() if p.is_dir())


def _axes(cfg) -> list[str]:
    return [a["axis"] for a in cfg.taxonomy["axes"]]


def _valid(cfg, action: str, task: str | None) -> bool:
    kind = ACTIONS.get(action, {}).get("task")
    if kind is None:
        return False
    if kind == "axis":
        return task == "all" or task in _axes(cfg)
    return not kind or task in _tasks(cfg)


def _sandbox(cfg, task: str) -> Path:
    """A fresh output/live/<time>-<axis>/ with a copy of the plan; everything the rerun writes lands here."""
    box = cfg.root / "output" / "live" / f"{time.strftime('%Y%m%d-%H%M%S')}-{task}"
    (box / "reports").mkdir(parents=True, exist_ok=True)
    shutil.copy2(cfg.reports_dir / "plan.json", box / "reports" / "plan.json")
    return box


def _command(cfg, action: str, task: str | None) -> tuple[list[str], dict]:
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    if action == "unit":
        return [sys.executable, "-m", "pytest", "-q", "unit_tests"], env
    if action == "pipeline":
        box = _sandbox(cfg, task)
        env |= {"REPLAY": "1", "CRUCIBLE_SANDBOX": str(box)}
        return [sys.executable, "-u", "-m", "crucible", "all"] + ([] if task == "all" else [task]), env
    return [sys.executable, "-u", "-m", "crucible.serve", f"_{action}", task], env


class Handler(SimpleHTTPRequestHandler):
    cfg = None

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/ping":
            return self._json({"live": True, "tasks": _tasks(self.cfg), "axes": _axes(self.cfg),
                               "actions": {k: v["label"] for k, v in ACTIONS.items()}})
        if url.path == "/api/run":
            return self._run(parse_qs(url.query))
        return super().do_GET()

    def _run(self, q):
        action, task = q.get("action", [""])[0], q.get("task", [None])[0]
        if not _valid(self.cfg, action, task):
            return self._json({"error": "unknown action or task"}, 400)
        if not _lock.acquire(blocking=False):
            return self._json({"error": "another live run is in progress"}, 409)
        proc = None
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            send = lambda obj: (self.wfile.write(f"data: {json.dumps(obj)}\n\n".encode()), self.wfile.flush())  # noqa: E731
            cmd, env = _command(self.cfg, action, task if ACTIONS[action]["task"] else None)
            prefix = "".join(f"{k}={env[k]} " for k in ("REPLAY", "CRUCIBLE_SANDBOX") if k in env)
            shown = [c if c != sys.executable else "python" for c in cmd]
            send({"line": "$ " + prefix.replace(str(self.cfg.root) + "/", "") + " ".join(shown)})
            proc = subprocess.Popen(cmd, cwd=self.cfg.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
            buf = b""
            while chunk := proc.stdout.read1(4096):
                buf += chunk
                *parts, buf = re.split(rb"[\r\n]", buf)
                for p in parts:
                    text = ANSI.sub("", p.decode("utf-8", "replace")).rstrip()
                    if text:
                        send({"line": text})
            if buf.strip():
                send({"line": ANSI.sub("", buf.decode("utf-8", "replace"))})
            send({"done": True, "code": proc.wait()})
        except (BrokenPipeError, ConnectionResetError):
            pass  # the page was closed or Stop was pressed
        finally:
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
            _lock.release()


def _demo(task: str) -> int:
    from . import demo
    cfg = load_config()
    print(f"Running the demo commands for {task} in its Docker image: plain click, then with the solution.")
    d = demo.capture(cfg, task, dest=cfg.runs_dir / "live" / task)
    for phase, title in (("before", "PLAIN CLICK 8.5.1"), ("after", "WITH THE FEATURE")):
        print(f"\n== {title} ==")
        for c in d[phase]:
            print(f"$ {' '.join(c['argv'])}")
            out = (c["stdout"] + c["stderr"]).rstrip().splitlines()
            for line in (out[-4:] if phase == "before" and c["exit"] else out):
                print("  " + line)
            print(f"  -> exit {c['exit']}")
    return 0


def _matrix(task: str) -> int:
    from . import harbor_runner
    cfg = load_config()
    out = cfg.runs_dir / "live" / task / "harbor"
    ok = True
    for agent, want in (("nop", 0.0), ("oracle", 1.0)):
        print(f"harbor run -p output/tasks/{task} -a {agent} -k 1   (building the task image and grading, about a minute)")
        res = harbor_runner.run(cfg.output_dir / "tasks" / task, agent, out, agent)
        reward = (res["rewards"] or [None])[0]
        good = reward == want
        ok &= good
        print(f"  {agent}: reward {reward}   expected {want}   {'PASS' if good else 'FAIL'}")
    print("\nMatrix " + ("PASS: nop 0.0, oracle 1.0" if ok else "FAIL"))
    return 0 if ok else 1


def main() -> None:
    if len(sys.argv) >= 3 and sys.argv[1] in ("_demo", "_matrix"):
        sys.exit({"_demo": _demo, "_matrix": _matrix}[sys.argv[1]](sys.argv[2]))
    cfg = load_config()
    site = cfg.root / "site"
    if not (site / "index.html").exists():
        sys.exit("site/ is missing: run `make site` first")
    port = int(os.environ.get("CRUCIBLE_PORT", "8765"))
    Handler.cfg = cfg
    handler = lambda *a, **k: Handler(*a, directory=str(site), **k)  # noqa: E731
    print(f"Crucible live mode: open http://localhost:{port}/  (Ctrl+C to stop)", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), handler).serve_forever()


if __name__ == "__main__":
    main()

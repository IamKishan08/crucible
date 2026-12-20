"""Crucible Live: a web front-end that explores the shipped tasks and runs the
official Harbor validation matrix on demand.

Only a fixed set of actions can run (no user text ever reaches a shell):
  nop / oracle      the official `harbor run -a nop|oracle -k 1 ... --no-delete -y`
  decoy <i>         oracle run of a temp task copy whose solution is an LLM-written decoy
  mutant <id>       oracle run of a temp task copy: reference patch + one AST mutant
  unit              the pipeline's own unit tests (pytest unit_tests -q)
Jobs run one at a time from a small bounded queue.

The homepage (site/) has its own Live mode on the current tasks in output/tasks: GET /api/ping and
GET /api/run?action=pipeline&task=A..E|all stream a rerun of the factory with REPLAY=1 (every model answer
from the cache, 0 model calls) into output/live/<time>-<axis>/, exactly as `make serve` does. Only one
heavy run at a time: a factory run and the Harbor job queue never overlap.
"""
from __future__ import annotations

import asyncio
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import tomllib
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

REPO = Path(__file__).resolve().parents[1]
# The live runner, Story (/v2) and Engineer views use the frozen, validated 6-Dec submission data
# (5 tasks + gauntlet evidence), kept under deploy/legacy/ so the newer factory tree can own output/.
LEGACY = Path(__file__).resolve().parent / "legacy"
TASKS = LEGACY / "tasks"
RUNS = LEGACY / "runs"
REPORTS = LEGACY / "reports"
SITE = REPO / "site"
WORK = Path(os.environ.get("CRUCIBLE_LIVE_WORK", "/tmp/crucible-live"))
STATIC = Path(__file__).resolve().parent / "static"
VIDEO_ID = "1rr6EQeg1r9e5jbSTa4pjBWrEnPzg0hcf"
MAX_QUEUE = 6
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\r")


def _harbor() -> str:
    exe = Path(sys.executable).parent / ("harbor.exe" if os.name == "nt" else "harbor")
    return str(exe) if exe.exists() else (shutil.which("harbor") or "harbor")


def _rj(p: Path, default: Any = None) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def _rt(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return ""


# --------------------------------------------------------------------------- data
def load_data() -> dict[str, Any]:
    numbers = _rj(REPORTS / "numbers.json", {})
    rows = {r["task"]: r for r in numbers.get("rows", [])}
    tasks = []
    for d in sorted(p for p in TASKS.iterdir() if p.is_dir()):
        tid = d.name
        g = RUNS / tid / "gauntlet"
        toml = tomllib.loads(_rt(d / "task.toml") or "")
        feat = sorted((d / "tests" / "feature").glob("*.py"))
        dec = _rj(g / "decoys.json", {})
        mut = _rj(g / "mutation.json", {})
        tasks.append({
            "id": tid,
            "row": rows.get(tid, {}),
            "metadata": toml.get("metadata", {}),
            "verifier": toml.get("verifier", {}),
            "instruction": _rt(d / "instruction.md"),
            "patch": _rt(d / "solution" / "solution.patch"),
            "tests_file": feat[0].name if feat else "",
            "tests": _rt(feat[0]) if feat else "",
            "f2p": _rj(d / "tests" / "fail_to_pass.json", []),
            "p2p_count": len(_rj(d / "tests" / "pass_to_pass.json", [])),
            "dockerfile": _rt(d / "environment" / "Dockerfile"),
            "decoys": [{"i": i, "variant": x.get("variant"), "reward": x.get("reward"),
                        "valid": x.get("valid"), "rejected": x.get("rejected"),
                        "patch": (x.get("patch") or "")[:12000]}
                       for i, x in enumerate(dec.get("decoys", []))],
            "mutation": {k: mut.get(k) for k in ("total", "killed", "kill_rate", "threshold", "seed")},
            "mutants": [{k: m.get(k) for k in ("id", "op", "path", "line", "old", "new", "status", "how")}
                        for m in mut.get("mutants", [])],
            "traceability": _rj(g / "traceability.json", {}),
            "spec": _rj(g / "spec_sufficiency.json", {}),
            "novelty": _rj(g / "novelty.json", {}),
            "repairs": _rj(g / "repair_history.json", []),
            "static": _rj(g / "static.json", {}),
            "matrix": _rj(g / "matrix.json", {}),
        })
    numbers.pop("rows", None)
    return {"numbers": numbers, "tasks": tasks, "video_id": VIDEO_ID,
            "plain": _rj(REPORTS / "plain.json", {}), "timeline": _rj(REPORTS / "timeline.json", {}),
            "repo": "https://github.com/IamKishan08/crucible", "harbor": _harbor_version()}


def _harbor_version() -> str:
    try:
        out = subprocess.run([_harbor(), "--version"], capture_output=True, text=True, timeout=30)
        return (out.stdout or out.stderr).strip().splitlines()[-1]
    except Exception:
        return "harbor 0.25"


DATA: dict[str, Any] = {}
TASK_IDS: list[str] = []


def raw_decoy_patch(tid: str, i: int) -> str:
    dec = _rj(RUNS / tid / "gauntlet" / "decoys.json", {}).get("decoys", [])
    if not (0 <= i < len(dec)) or not dec[i].get("valid"):
        raise HTTPException(400, "unknown or invalid decoy")
    return dec[i]["patch"]


def raw_mutant(tid: str, mid: str) -> dict[str, Any]:
    for m in _rj(RUNS / tid / "gauntlet" / "mutation.json", {}).get("mutants", []):
        if m.get("id") == mid:
            return m
    raise HTTPException(400, "unknown mutant")


# --------------------------------------------------------------------------- jobs
class Job:
    def __init__(self, kind: str, task: str | None, ref: str | None, label: str):
        self.id = uuid.uuid4().hex[:10]
        self.kind, self.task, self.ref, self.label = kind, task, ref, label
        self.status = "queued"
        self.lines: list[str] = []
        self.result: dict[str, Any] | None = None
        self.command = ""
        self.created = time.time()
        self.started: float | None = None
        self.ended: float | None = None

    def log(self, s: str) -> None:
        for ln in ANSI.sub("", s).splitlines() or [""]:
            self.lines.append(ln.rstrip())

    def view(self, since: int = 0) -> dict[str, Any]:
        return {"id": self.id, "kind": self.kind, "task": self.task, "ref": self.ref, "label": self.label,
                "status": self.status, "command": self.command, "lines": self.lines[since:],
                "next": len(self.lines), "result": self.result, "position": queue_position(self.id),
                "elapsed": round((self.ended or time.time()) - (self.started or time.time()), 1)}


JOBS: "collections.OrderedDict[str, Job]" = collections.OrderedDict()
PENDING: "collections.deque[Job]" = collections.deque()
LOCK = threading.Lock()
WAKE = threading.Event()
CURRENT: dict[str, Job | None] = {"job": None}
HISTORY: list[dict[str, Any]] = []


def queue_position(jid: str) -> int:
    for i, j in enumerate(PENDING):
        if j.id == jid:
            return i + 1
    return 0


def _docker_ids() -> set[str]:
    try:
        out = subprocess.run(["docker", "ps", "-aq"], capture_output=True, text=True, timeout=60).stdout
        return set(out.split())
    except Exception:
        return set()


def _stream(job: Job, cmd: list[str], cwd: Path, timeout: int = 1500) -> int:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", TERM="dumb", COLUMNS="110",
               NO_COLOR="1")
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", env=env, bufsize=1)
    t0 = time.time()
    assert p.stdout
    for line in p.stdout:
        job.log(line)
        if time.time() - t0 > timeout:
            p.kill()
            job.log("!! timed out")
            break
    return p.wait()


def _prepare_task(job: Job, root: Path) -> Path:
    src = TASKS / job.task
    if job.kind in ("nop", "oracle"):
        return src
    dst = root / job.task
    shutil.copytree(src, dst)
    if job.kind == "decoy":
        (dst / "solution" / "solution.patch").write_text(raw_decoy_patch(job.task, int(job.ref)),
                                                        encoding="utf-8", newline="\n")
    elif job.kind == "mutant":
        m = raw_mutant(job.task, job.ref)
        (dst / "solution" / "mutant.patch").write_text(m["diff"], encoding="utf-8", newline="\n")
        solve = dst / "solution" / "solve.sh"
        solve.write_text(solve.read_text(encoding="utf-8").rstrip("\n")
                         + "\n# Crucible Live: inject one AST mutant on top of the reference patch\n"
                         + "git apply --whitespace=nowarn /solution/mutant.patch\n",
                         encoding="utf-8", newline="\n")
    return dst


def _run_job(job: Job) -> None:
    root = WORK / job.id
    root.mkdir(parents=True, exist_ok=True)
    if job.kind == "unit":
        cmd = [sys.executable, "-m", "pytest", "unit_tests", "-q", "-p", "no:cacheprovider"]
        job.command = "python -m pytest unit_tests -q"
        job.log(f"$ {job.command}")
        rc = _stream(job, cmd, REPO, timeout=300)
        job.result = {"exit_code": rc, "passed": rc == 0}
        return
    task_dir = _prepare_task(job, root / "task")
    out = root / "jobs"
    agent = "nop" if job.kind == "nop" else "oracle"
    shown = f"harbor run -p output/tasks/{job.task} -a {agent} -k 1 -o jobs/{job.kind} --no-delete -y"
    if job.kind == "decoy":
        shown = f"# solution/solution.patch replaced by decoy #{job.ref}\n" + shown
    if job.kind == "mutant":
        shown = f"# solve.sh = reference patch + mutant {job.ref}\n" + shown
    job.command = shown
    for ln in shown.splitlines():
        job.log(ln if ln.startswith("#") else f"$ {ln}")
    before = _docker_ids()
    cmd = [_harbor(), "run", "-p", str(task_dir), "-a", agent, "-k", "1", "-o", str(out), "--no-delete", "-y"]
    rc = _stream(job, cmd, REPO)
    reward, details, exc = None, {}, None
    for res in sorted(out.glob("*/*/result.json")):
        r = _rj(res, {})
        reward = ((r.get("verifier_result") or {}).get("rewards") or {}).get("reward")
        exc = (r.get("exception_info") or {}).get("exception_type") if r.get("exception_info") else None
        details = _rj(res.parent / "verifier" / "details.json", {})
    job.result = {"exit_code": rc, "reward": reward, "exception": exc, "agent": agent,
                  "f2p": details.get("fail_to_pass"), "p2p_passed": details.get("pass_to_pass_passed"),
                  "p2p_failed": details.get("pass_to_pass_failed"),
                  "p2p_total": details.get("pass_to_pass_total")}
    # --no-delete keeps the trial container (official command); clean it up afterwards.
    new = sorted(_docker_ids() - before)
    if new:
        subprocess.run(["docker", "rm", "-f", *new], capture_output=True, timeout=180)


def worker() -> None:
    while True:
        WAKE.wait()
        with LOCK:
            job = PENDING.popleft() if PENDING else None
            if not PENDING:
                WAKE.clear()
        if job is None:
            continue
        CURRENT["job"] = job
        job.status, job.started = "running", time.time()
        try:
            _run_job(job)
            job.status = "done"
        except Exception as e:  # never kill the worker
            job.log(f"!! internal error: {e}")
            job.status = "error"
        job.ended = time.time()
        CURRENT["job"] = None
        HISTORY.insert(0, {"label": job.label, "kind": job.kind, "task": job.task,
                           "reward": (job.result or {}).get("reward"),
                           "passed": (job.result or {}).get("passed"),
                           "seconds": round(job.ended - job.started, 1), "at": job.ended})
        del HISTORY[30:]
        shutil.rmtree(WORK / job.id, ignore_errors=True)
        while len(JOBS) > 60:
            JOBS.popitem(last=False)


# --------------------------------------------------------------------------- api
app = FastAPI(title="Crucible Live", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.on_event("startup")
def _startup() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    DATA.update(load_data())
    TASK_IDS[:] = [t["id"] for t in DATA["tasks"]]
    threading.Thread(target=worker, daemon=True).start()


class RunReq(BaseModel):
    kind: str
    task: str | None = None
    ref: str | None = None


# ------------------------------------------------- homepage live mode (factory replay)
FACTORY: dict[str, Any] = {"busy": False}
FACTORY_MAX_SECONDS = {"one": 30 * 60, "all": 100 * 60}
KEEP_SANDBOXES = 3


def _factory_cfg():
    from crucible.config import load_config
    return load_config()


def _prune_sandboxes() -> None:
    live = REPO / "output" / "live"
    boxes = sorted((p for p in live.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime) if live.is_dir() else []
    for old in boxes[:-KEEP_SANDBOXES]:
        shutil.rmtree(old, ignore_errors=True)


def _stop(proc, sig: int = 15) -> None:
    """Signal the whole process group: the factory starts docker and harbor children."""
    try:
        os.killpg(proc.pid, sig)
    except (ProcessLookupError, AttributeError, PermissionError):
        pass


@app.get("/api/ping")
def api_ping() -> dict[str, Any]:
    from crucible import serve
    cfg = _factory_cfg()
    return {"live": True, "tasks": serve._tasks(cfg), "axes": serve._axes(cfg),
            "actions": {"pipeline": serve.ACTIONS["pipeline"]["label"]}, "busy": FACTORY["busy"]}


@app.get("/api/run")
async def api_factory_run(request: Request, action: str = "", task: str | None = None):
    from crucible import serve
    cfg = _factory_cfg()
    if action != "pipeline" or not serve._valid(cfg, action, task):
        raise HTTPException(400, "unknown action or task")
    with LOCK:
        if FACTORY["busy"] or CURRENT["job"] or PENDING:
            raise HTTPException(409, "another live run is in progress")
        FACTORY["busy"] = True
    try:
        _prune_sandboxes()
        cmd, env = serve._command(cfg, action, task)
        env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
        env.pop("ANTHROPIC_API_KEY", None)  # replay only: a cache miss must fail, never spend
        proc = await asyncio.create_subprocess_exec(*cmd, cwd=REPO, env=env, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.STDOUT, start_new_session=True)
    except Exception:
        FACTORY["busy"] = False
        raise
    box = env.get("CRUCIBLE_SANDBOX", "").replace(str(REPO) + "/", "")
    shown = f"$ REPLAY=1 CRUCIBLE_SANDBOX={box} python -m crucible all" + ("" if task == "all" else f" {task}")
    limit = FACTORY_MAX_SECONDS["all" if task == "all" else "one"]

    def event(obj: dict) -> str:
        return f"data: {json.dumps(obj)}\n\n"

    async def stream():
        started = time.time()
        try:
            yield event({"line": shown})
            while True:
                if time.time() - started > limit:
                    yield event({"line": f"!! stopped: over the {limit // 60}-minute limit for the public server"})
                    _stop(proc)
                try:
                    raw = await asyncio.wait_for(proc.stdout.readline(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                if not raw:
                    break
                text = ANSI.sub("", raw.decode("utf-8", "replace")).rstrip()
                if text:
                    yield event({"line": text})
            yield event({"done": True, "code": await proc.wait()})
        finally:  # page closed, Stop pressed, time limit or normal end
            if proc.returncode is None:
                _stop(proc)
                try:
                    await asyncio.wait_for(proc.wait(), timeout=15)
                except Exception:
                    _stop(proc, 9)
            FACTORY["busy"] = False

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/data")
def api_data() -> JSONResponse:
    return JSONResponse(DATA, headers={"Cache-Control": "public, max-age=300"})


@app.post("/api/run")
def api_run(req: RunReq) -> dict[str, Any]:
    if req.kind not in ("nop", "oracle", "decoy", "mutant", "unit"):
        raise HTTPException(400, "unknown action")
    if FACTORY["busy"]:
        raise HTTPException(429, "The live runner is busy rebuilding a task; please try again in a few minutes.")
    if req.kind != "unit" and req.task not in TASK_IDS:
        raise HTTPException(400, "unknown task")
    if req.kind == "decoy":
        if not (req.ref or "").isdigit():
            raise HTTPException(400, "bad decoy")
        raw_decoy_patch(req.task, int(req.ref))
    if req.kind == "mutant":
        if not re.fullmatch(r"m\d{2,3}", req.ref or ""):
            raise HTTPException(400, "bad mutant")
        raw_mutant(req.task, req.ref)
    label = {"nop": "nop agent", "oracle": "oracle agent", "unit": "pipeline unit tests",
             "decoy": f"decoy #{req.ref}", "mutant": f"mutant {req.ref}"}[req.kind]
    with LOCK:
        # identical request already waiting/running? attach to it instead of queueing a duplicate
        for j in [CURRENT["job"], *PENDING]:
            if j and (j.kind, j.task, j.ref) == (req.kind, req.task, req.ref):
                return {"id": j.id, "attached": True}
        if len(PENDING) >= MAX_QUEUE:
            raise HTTPException(429, "The live runner is busy; please try again in a minute.")
        job = Job(req.kind, req.task, req.ref, label)
        JOBS[job.id] = job
        PENDING.append(job)
        WAKE.set()
    return {"id": job.id, "attached": False}


@app.get("/api/jobs/{jid}")
def api_job(jid: str, since: int = 0) -> dict[str, Any]:
    job = JOBS.get(jid)
    if not job:
        raise HTTPException(404, "unknown job")
    return job.view(max(0, since))


@app.get("/api/status")
def api_status() -> dict[str, Any]:
    cur = CURRENT["job"]
    return {"running": cur.label + (f" · {cur.task}" if cur and cur.task else "") if cur else None,
            "queued": len(PENDING), "history": HISTORY[:12]}


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"ok": "true"}


@app.get("/report")
def report() -> FileResponse:
    return FileResponse(REPORTS / "summary.html")


@app.get("/v2")
@app.get("/v2/")
def story() -> HTMLResponse:
    """Story view: plain-language walkthrough for every audience."""
    return HTMLResponse((STATIC / "index.html").read_text(encoding="utf-8"))


@app.get("/engineer")
def engineer() -> HTMLResponse:
    """Engineer view: task packages, live Harbor lab, raw evidence."""
    return HTMLResponse((STATIC / "engineer.html").read_text(encoding="utf-8"))


# Homepage: the factory website in site/ (static, replay mode: it finds no api/ping here).
# Mounted last so every route above takes priority over the catch-all.
app.mount("/", StaticFiles(directory=SITE, html=True), name="site")

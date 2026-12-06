"""LLM layer: Claude Code CLI (headless) or Anthropic SDK, behind a content-hash replay cache.

* ``call(role, prompt, schema=...)``   -> text or validated pydantic object
* ``agent_edit(role, prompt, ...)``    -> unified diff produced by an agent editing a checkout

Every result is stored in ``cache/llm``; with ``REPLAY=1`` nothing is ever sent to a model
and a cache miss is a hard error. This is how judges reproduce the pipeline without keys.

Cache key = sha256(model, role, prompt, schema, [base sha + input files]). The backend that
produced an entry is recorded in its metadata but is not part of the key, so an entry made by
the CLI backend replays identically under ``CRUCIBLE_LLM_BACKEND=none``.

Each call also carries a stable ``tag`` (task id / role / attempt). If a prompt drifts
(e.g. it embeds tool output that changed), replay falls back to the entry recorded for that tag
and logs the drift, so replay never depends on byte-identical tool output.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from . import config as C

T = TypeVar("T", bound=BaseModel)
_LOCK = threading.Lock()
_SEM = threading.Semaphore(int(C.cfg()["llm"].get("max_parallel", 2)))
CALL_LOG = C.REPORTS / "llm_calls.jsonl"


class ReplayMiss(RuntimeError):
    pass


def backend() -> str:
    if C.replay():
        return "none"
    return os.environ.get("CRUCIBLE_LLM_BACKEND", "cli")


def model_for(role: str) -> str:
    override = os.environ.get("CRUCIBLE_MODEL")
    if override:
        return override
    models = C.cfg()["models"]
    key = role.split(":")[0]
    return models.get(key, models.get("spec"))


def _claude_exe() -> str:
    if os.environ.get("CRUCIBLE_CLAUDE_BIN"):
        return os.environ["CRUCIBLE_CLAUDE_BIN"]
    if os.name == "nt":  # npm installs a .cmd shim; call the real binary behind it
        for base in filter(None, [os.environ.get("APPDATA")]):
            native = Path(base, "npm", "node_modules", "@anthropic-ai", "claude-code", "bin", "claude.exe")
            if native.exists():
                return str(native)
        exe = shutil.which("claude.exe")
        if exe:
            return exe
    exe = shutil.which("claude")
    if not exe:
        appdata = os.environ.get("APPDATA")
        if appdata and Path(appdata, "npm", "claude.cmd").exists():
            exe = str(Path(appdata, "npm", "claude.cmd"))
    if not exe:
        raise RuntimeError("claude CLI not found on PATH (needed for CRUCIBLE_LLM_BACKEND=cli)")
    return exe


def _key(*parts: Any) -> str:
    blob = json.dumps(parts, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:32]


def _tag_file(tag: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", tag)
    return C.CACHE / "tags" / f"{safe}.txt"


def _log(entry: dict[str, Any]) -> None:
    entry["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with _LOCK:
        CALL_LOG.parent.mkdir(parents=True, exist_ok=True)
        with CALL_LOG.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(entry) + "\n")


def _lookup(key: str, tag: str, kind: str) -> tuple[Path | None, bool]:
    """Return (entry path, drifted?)."""
    path = C.CACHE / (f"{key}.json" if kind == "text" else key)
    if path.exists():
        return path, False
    tf = _tag_file(tag)
    if tf.exists():
        alt_key = tf.read_text().strip()
        alt = C.CACHE / (f"{alt_key}.json" if kind == "text" else alt_key)
        if alt.exists() and C.replay():
            return alt, True
    return None, False


def _record_tag(tag: str, key: str) -> None:
    C.write(_tag_file(tag), key + "\n")


# --------------------------------------------------------------------------- backends
def _run_cli(prompt: str, model: str, cwd: Path, tools: str, allowed: str | None,
             timeout: int, env: dict[str, str] | None = None) -> dict[str, Any]:
    cmd = [_claude_exe(), "-p", "--output-format", "json", "--model", model,
           "--tools", tools, "--strict-mcp-config", "--disable-slash-commands",
           "--no-session-persistence"]
    if allowed:
        cmd += ["--allowedTools", allowed]
    delays = [30, 60, 120, 240]
    last = ""
    for attempt in range(len(delays) + 1):
        try:
            proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", cwd=str(cwd),
                                  timeout=timeout, env=env)
        except subprocess.TimeoutExpired:
            last = "timeout"
            if attempt < len(delays):
                continue
            raise
        out = proc.stdout.strip()
        try:
            data = json.loads(out) if out else {}
        except json.JSONDecodeError:
            data = {}
        if proc.returncode == 0 and data and not data.get("is_error"):
            return data
        last = (proc.stderr or out)[-800:]
        if attempt < len(delays):
            time.sleep(delays[attempt])
    raise RuntimeError(f"claude CLI failed after retries: {last}")


def _run_sdk(prompt: str, model: str) -> str:
    import anthropic  # optional dependency

    client = anthropic.Anthropic()
    msg = client.messages.create(model=model, max_tokens=16000,
                                 messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def _neutral_cwd() -> Path:
    d = Path(tempfile.gettempdir()) / "crucible-llm"
    d.mkdir(exist_ok=True)
    return d


# --------------------------------------------------------------------------- text calls
def _extract_json(text: str) -> Any:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    return json.loads(text[start:])


def call(role: str, prompt: str, schema: type[T] | None = None, *, tag: str,
         model: str | None = None) -> Any:
    model = model or model_for(role)
    schema_json = schema.model_json_schema() if schema else None
    full_prompt = prompt
    if schema_json:
        full_prompt += ("\n\nRespond with ONLY valid JSON (no prose, no markdown fences) matching this "
                        f"JSON schema:\n{json.dumps(schema_json)}")
    key = _key("text", model, role, full_prompt)
    path, drift = _lookup(key, tag, "text")
    t0 = time.time()
    if path:
        entry = json.loads(path.read_text(encoding="utf-8"))
        _log({"role": role, "tag": tag, "kind": "text", "cache": "hit", "drift": drift,
              "backend": entry.get("backend"), "model": model, "key": path.stem})
        text = entry["result"]
        return schema.model_validate(_extract_json(text)) if schema else text
    if C.replay():
        raise ReplayMiss(f"REPLAY=1 but no cache entry for role={role} tag={tag} key={key}")

    be = backend()
    attempt_prompt = full_prompt
    for attempt in range(3):
        with _SEM:
            if be == "sdk":
                text = _run_sdk(attempt_prompt, model)
                cost = None
            elif be == "cli":
                data = _run_cli(attempt_prompt, model, _neutral_cwd(), "", None,
                                int(C.cfg()["llm"]["timeout_sec"]))
                text, cost = data.get("result", ""), data.get("total_cost_usd")
            else:
                raise RuntimeError(f"LLM backend '{be}' cannot make live calls")
        if not schema:
            break
        try:
            parsed = schema.model_validate(_extract_json(text))
            break
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            attempt_prompt = full_prompt + f"\n\nYour previous reply was invalid: {str(exc)[:1500]}\nReturn ONLY the JSON."
    else:
        raise RuntimeError(f"model never produced valid JSON for {role}/{tag}")

    C.write_json(C.CACHE / f"{key}.json", {"key": key, "role": role, "tag": tag, "backend": be,
                                          "model": model, "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                          "prompt_sha": hashlib.sha256(full_prompt.encode()).hexdigest(),
                                          "result": text})
    _record_tag(tag, key)
    _log({"role": role, "tag": tag, "kind": "text", "cache": "miss", "backend": be, "model": model,
          "key": key, "duration_s": round(time.time() - t0, 1), "cost_usd": cost})
    return schema.model_validate(_extract_json(text)) if schema else text


# --------------------------------------------------------------------------- agent edits
AGENT_VENV = C.WORK / "agentvenv"


def ensure_agent_venv() -> Path:
    py = AGENT_VENV / ("Scripts" if os.name == "nt" else "bin")
    if not (py / ("python.exe" if os.name == "nt" else "python")).exists():
        subprocess.run([shutil.which("python") or "python", "-m", "venv", str(AGENT_VENV)], check=True)
        subprocess.run([str(py / "python"), "-m", "pip", "install", "-q", "pytest==9.0.2"], check=True)
    return py


def make_worktree(name: str) -> Path:
    """Fresh checkout of Click at the base commit, outside our repo (so no CLAUDE.md is inherited)."""
    # one worktree root per Crucible checkout, so parallel checkouts (e.g. a clean room) never collide
    root = Path(tempfile.gettempdir()) / "crucible-wt" / hashlib.sha1(str(C.ROOT).encode()).hexdigest()[:8]
    root.mkdir(parents=True, exist_ok=True)
    wt = root / re.sub(r"[^A-Za-z0-9_.-]+", "_", name)
    if wt.exists():
        subprocess.run(["git", "-C", str(C.CLICK), "worktree", "remove", "--force", str(wt)],
                       capture_output=True)
        shutil.rmtree(wt, ignore_errors=True)
    subprocess.run(["git", "-C", str(C.CLICK), "worktree", "prune"], capture_output=True)
    subprocess.run(["git", "-C", str(C.CLICK), "worktree", "add", "-q", "--detach", str(wt),
                    C.base_commit()], check=True, capture_output=True)
    return wt


def remove_worktree(wt: Path) -> None:
    subprocess.run(["git", "-C", str(C.CLICK), "worktree", "remove", "--force", str(wt)],
                   capture_output=True)
    shutil.rmtree(wt, ignore_errors=True)


def git_diff(wt: Path, paths: list[str] | None = None) -> str:
    subprocess.run(["git", "-C", str(wt), "add", "-A", "-N"], capture_output=True)
    cmd = ["git", "-C", str(wt), "-c", "core.autocrlf=false", "diff", "--no-color", "--no-ext-diff"]
    if paths:
        cmd += ["--", *paths]
    out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8").stdout
    return out.replace("\r\n", "\n")


def agent_edit(role: str, prompt: str, *, tag: str, name: str, diff_paths: list[str] | None = None,
               setup: dict[str, str] | None = None, model: str | None = None,
               allowed_tools: str = "Read,Edit,Write,Glob,Grep,Bash(python -m pytest:*),Bash(python:*)",
               ) -> str:
    """Let a coding agent edit a fresh base-commit checkout; return ``git diff`` (cached).

    ``setup`` maps relative paths to file contents written into the checkout before the agent
    starts (e.g. a patch already applied); those files are part of the cache key.
    """
    model = model or model_for(role)
    key = _key("agent", model, role, prompt, C.base_commit(), setup or {}, diff_paths, allowed_tools)
    path, drift = _lookup(key, tag, "agent")
    if path:
        meta = json.loads((path / "meta.json").read_text())
        _log({"role": role, "tag": tag, "kind": "agent", "cache": "hit", "drift": drift,
              "backend": meta.get("backend"), "model": model, "key": path.name})
        return (path / "patch.diff").read_text(encoding="utf-8")
    if C.replay():
        raise ReplayMiss(f"REPLAY=1 but no cache entry for agent role={role} tag={tag} key={key}")
    be = backend()
    if be != "cli":
        raise RuntimeError("agent_edit live calls require CRUCIBLE_LLM_BACKEND=cli (Claude Code CLI); "
                           "the sdk backend supports text calls only in this build")
    t0 = time.time()
    wt = make_worktree(f"{name}")
    try:
        for rel, content in (setup or {}).items():
            if rel.endswith(".patch"):
                pf = wt / ".crucible_setup.patch"
                C.write(pf, content)
                subprocess.run(["git", "-C", str(wt), "apply", "--whitespace=nowarn", str(pf)], check=True)
                pf.unlink()
            else:
                C.write(wt / rel, content)
        base_state = git_diff(wt)  # what setup changed; subtracted below
        if base_state:
            subprocess.run(["git", "-C", str(wt), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(wt), "-c", "user.email=c@c", "-c", "user.name=c", "commit",
                            "-q", "-m", "setup"], check=True)
        py = ensure_agent_venv()
        env = dict(os.environ)
        env["PATH"] = str(py) + os.pathsep + env.get("PATH", "")
        env["PYTHONPATH"] = str(wt / "src")
        env["VIRTUAL_ENV"] = str(AGENT_VENV)
        with _SEM:
            data = _run_cli(prompt, model, wt, "Read,Edit,Write,Glob,Grep,Bash", allowed_tools,
                            int(C.cfg()["llm"]["timeout_sec"]) * 2, env=env)
        for junk in list(wt.rglob("__pycache__")) + list(wt.rglob(".pytest_cache")):
            shutil.rmtree(junk, ignore_errors=True)
        patch = git_diff(wt, diff_paths)
    finally:
        remove_worktree(wt)
    out = C.CACHE / key
    C.write(out / "patch.diff", patch)
    C.write_json(out / "meta.json", {"key": key, "role": role, "tag": tag, "backend": be, "model": model,
                                     "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                     "agent_summary": str(data.get("result", ""))[:4000],
                                     "cost_usd": data.get("total_cost_usd"),
                                     "num_turns": data.get("num_turns")})
    _record_tag(tag, key)
    _log({"role": role, "tag": tag, "kind": "agent", "cache": "miss", "backend": be, "model": model,
          "key": key, "duration_s": round(time.time() - t0, 1), "cost_usd": data.get("total_cost_usd")})
    return patch

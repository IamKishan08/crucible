"""LLM access with a content-addressed replay cache.

* Backends: the Anthropic SDK when ANTHROPIC_API_KEY is set, otherwise Claude Code headless
  (`claude -p --output-format json`). Keys are only ever read from the environment (G13).
* Every call is cached under sha256(role, model, system, prompt, input file contents, params).
  The cache lives in cache/llm/ and is committed, so a clean checkout can replay the whole pipeline.
* REPLAY=1 serves only from the cache; a miss raises CacheMiss with the key (fails loudly).
* Every call (cached or live) is appended to output/runs/llm_calls.jsonl with role, model, tokens, cost.
* A per-process budget (llm.max_live_calls) caps live calls.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import Config, is_replay


class CacheMiss(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResult:
    text: str
    key: str
    role: str
    model: str
    cached: bool
    usage: dict = field(default_factory=dict)
    cost_usd: float | None = None


def _sha(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def cache_key(role: str, model: str, system: str, prompt: str, files: dict[str, str], params: dict) -> str:
    payload = {
        "role": role,
        "model": model,
        "system": system,
        "prompt": prompt,
        "files": sorted((path, _sha(content)) for path, content in files.items()),
        "params": params,
    }
    return _sha(json.dumps(payload, sort_keys=True, ensure_ascii=False))


def render_files(files: dict[str, str]) -> str:
    """Inline input files into the prompt in a stable order."""
    parts = []
    for path in sorted(files):
        parts.append(f'<file path="{path}">\n{files[path]}\n</file>')
    return "\n\n".join(parts)


Backend = Callable[[str, str, str, int, int], dict]
"""(model, system, full_prompt, max_tokens, timeout) -> {"text", "usage", "cost_usd"}"""


def sdk_backend(model: str, system: str, prompt: str, max_tokens: int, timeout: int) -> dict:
    import anthropic  # imported lazily: not needed in REPLAY mode

    client = anthropic.Anthropic(timeout=timeout)  # reads ANTHROPIC_API_KEY from the environment
    text_parts: list[str] = []
    with client.messages.stream(
        model=model,
        max_tokens=max_tokens,
        system=system or anthropic.NOT_GIVEN,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        for chunk in stream.text_stream:
            text_parts.append(chunk)
        final = stream.get_final_message()
    usage = {
        "input_tokens": final.usage.input_tokens,
        "output_tokens": final.usage.output_tokens,
    }
    return {"text": "".join(text_parts), "usage": usage, "cost_usd": None, "stop_reason": final.stop_reason}


def claude_cli_backend(model: str, system: str, prompt: str, max_tokens: int, timeout: int) -> dict:
    exe = shutil.which("claude")
    if not exe:
        raise LLMError("Claude Code CLI ('claude') not found on PATH and ANTHROPIC_API_KEY is not set")
    cmd = [exe, "-p", "--output-format", "json", "--model", model, "--max-turns", "1",
           "--tools", ""]
    if system:
        cmd += ["--system-prompt", system]
    proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                          timeout=timeout)
    if proc.returncode != 0:
        raise LLMError(f"claude -p failed ({proc.returncode}): {proc.stderr.strip()[:2000]}")
    data = json.loads(proc.stdout)
    if data.get("is_error"):
        raise LLMError(f"claude -p returned an error: {str(data.get('result'))[:2000]}")
    usage = data.get("usage") or {}
    return {
        "text": data.get("result", ""),
        "usage": {k: usage.get(k) for k in ("input_tokens", "output_tokens",
                                             "cache_read_input_tokens", "cache_creation_input_tokens")},
        "cost_usd": data.get("total_cost_usd"),
    }


class LLM:
    def __init__(self, cfg: Config, backend: Backend | None = None, replay: bool | None = None):
        self.cfg = cfg
        self.cache_dir = cfg.cache_dir / "llm"
        self.log_path = cfg.runs_dir / "llm_calls.jsonl"
        self.replay = is_replay() if replay is None else replay
        self.max_live = int(cfg.llm.get("max_live_calls", 100))
        self.live_calls = 0
        self.cached_calls = 0
        self._backend = backend

    # -- backend selection --------------------------------------------------
    def backend(self) -> tuple[str, Backend]:
        if self._backend is not None:
            return "injected", self._backend
        choice = self.cfg.llm.get("backend", "auto")
        if choice == "sdk" or (choice == "auto" and os.environ.get("ANTHROPIC_API_KEY")):
            return "sdk", sdk_backend
        return "claude-cli", claude_cli_backend

    def _path(self, key: str) -> Path:
        return self.cache_dir / key[:2] / f"{key}.json"

    def _log(self, entry: dict) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")

    # -- main entry point ----------------------------------------------------
    def call(self, role: str, prompt: str, *, files: dict[str, str] | None = None, system: str = "",
             model: str | None = None, max_tokens: int | None = None) -> LLMResult:
        files = files or {}
        model = model or self.cfg.model(role)
        max_tokens = int(max_tokens or self.cfg.llm.get("max_tokens", 16000))
        params = {"max_tokens": max_tokens}
        key = cache_key(role, model, system, prompt, files, params)
        path = self._path(key)

        if path.exists():
            entry = json.loads(path.read_text(encoding="utf-8"))
            self.cached_calls += 1
            self._log({"ts": time.time(), "role": role, "model": model, "key": key, "cached": True,
                       "live": False, "usage": entry.get("usage"), "cost_usd": entry.get("cost_usd")})
            return LLMResult(entry["response"], key, role, model, True, entry.get("usage") or {},
                             entry.get("cost_usd"))

        if self.replay:
            raise CacheMiss(f"REPLAY=1 cache miss: role={role} model={model} key={key} "
                            f"(expected {path.relative_to(self.cfg.root)})")
        if self.live_calls >= self.max_live:
            raise BudgetExceeded(f"live LLM call budget exhausted ({self.max_live}); see crucible.yaml llm.max_live_calls")

        backend_name, backend = self.backend()
        full_prompt = prompt if not files else f"{prompt}\n\n{render_files(files)}"
        t0 = time.time()
        out = backend(model, system, full_prompt, max_tokens, int(self.cfg.llm.get("timeout_sec", 900)))
        elapsed = round(time.time() - t0, 2)
        self.live_calls += 1

        entry = {
            "key": key,
            "role": role,
            "model": model,
            "backend": backend_name,
            "params": params,
            "request": {"system": system, "prompt": prompt,
                        "files": {p: _sha(c) for p, c in sorted(files.items())}},
            "response": out["text"],
            "usage": out.get("usage") or {},
            "cost_usd": out.get("cost_usd"),
            "elapsed_sec": elapsed,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(entry, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        self._log({"ts": time.time(), "role": role, "model": model, "key": key, "cached": False,
                   "live": True, "backend": backend_name, "usage": entry["usage"],
                   "cost_usd": entry["cost_usd"], "elapsed_sec": elapsed})
        return LLMResult(out["text"], key, role, model, False, entry["usage"], entry["cost_usd"])

    def stats(self) -> dict:
        return {"live_calls": self.live_calls, "cached_calls": self.cached_calls, "replay": self.replay}

"""Docker helpers: build the pinned Click image and grade patches with the task's own verifier."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from . import config as C


def render_dockerfile() -> str:
    tpl = (C.TEMPLATES / "environment" / "Dockerfile").read_text()
    return tpl.replace("{{BASE_TAG}}", C.base_tag()).replace("{{BASE_SHA}}", C.base_commit())


def image_exists(tag: str) -> bool:
    return subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode == 0


def ensure_image(force: bool = False) -> str:
    tag = C.image_tag()
    if force or not image_exists(tag):
        ctx = C.BASELINE / "image"
        C.write(ctx / "Dockerfile", render_dockerfile())
        subprocess.run(["docker", "build", "-q", "-t", tag, str(ctx)], check=True)
    return tag


def feature_file_name(slug: str) -> str:
    return f"test_crucible_{slug.replace('-', '_')}.py"


def stage_tests_dir(dest: Path, feature_files: dict[str, str], f2p: list[str], p2p: list[str]) -> Path:
    """Create a Harbor-style tests/ directory (identical to what ships in a task)."""
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("run_tests.py", "crucible_outcomes.py", "test.sh"):
        shutil.copy(C.TEMPLATES / "tests" / name, dest / name)
    C.write(dest / "base_commit.txt", C.base_commit() + "\n")
    C.write_json(dest / "fail_to_pass.json", f2p)
    C.write_json(dest / "pass_to_pass.json", p2p)
    (dest / "feature").mkdir(exist_ok=True)
    for name, content in feature_files.items():
        C.write(dest / "feature" / name, content)
    return dest


def baseline_p2p() -> list[str]:
    return C.read_json(C.BASELINE / "pass_to_pass.json", [])


EVAL_TIMEOUT = 240  # the full suite takes ~15 s; anything near this is a hanging test


def run_in_image(script: str, mounts: dict[Path, str], timeout: int = 1800) -> subprocess.CompletedProcess:
    name = f"crucible-{uuid.uuid4().hex[:10]}"
    cmd = ["docker", "run", "--rm", "--name", name, "--network", "none"]
    for host, ctr in mounts.items():
        cmd += ["-v", f"{C.docker_path(host)}:{ctr}"]
    cmd += [C.image_tag(), "bash", "-c", script]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        return subprocess.CompletedProcess(cmd, 124, "CRUCIBLE_TIMEOUT", f"timed out after {timeout}s")


def evaluate(patch: str, feature_files: dict[str, str], f2p: list[str] | None = None,
             p2p: list[str] | None = None, keep: Path | None = None) -> dict[str, Any]:
    """Apply ``patch`` to a fresh container and run the task verifier.

    Returns the verifier's details.json plus ``outcomes`` (every node id) and ``applied``.
    Network is disabled, exactly like a judge's offline test run.
    """
    ensure_image()
    tmp = Path(tempfile.mkdtemp(prefix="crucible-eval-"))
    try:
        p2p = baseline_p2p() if p2p is None else p2p
        stage_tests_dir(tmp / "tests", feature_files, f2p or [], p2p)
        C.write(tmp / "solution" / "solution.patch", patch or "")
        (tmp / "logs").mkdir()
        script = ("cd /app && if [ -s /solution/solution.patch ]; then "
                  "git apply --whitespace=nowarn /solution/solution.patch || echo CRUCIBLE_APPLY_FAILED; fi; "
                  "python /tests/run_tests.py")
        proc = run_in_image(script, {tmp / "tests": "/tests", tmp / "solution": "/solution",
                                     tmp / "logs": "/logs/verifier"}, timeout=EVAL_TIMEOUT)
        if proc.returncode == 124 and proc.stdout == "CRUCIBLE_TIMEOUT":
            return {"reward": 0.0, "timeout": True, "applied": True, "outcomes": {},
                    "pass_to_pass_failed": {"__timeout__": "timeout"}, "fail_to_pass": {t: "timeout" for t in (f2p or [])},
                    "pytest_tail": f"TIMEOUT: the test run did not finish within {EVAL_TIMEOUT}s. A test probably "
                                   "loops forever (for example click.prompt/confirm re-asking on invalid or "
                                   "endless input, or waiting for input that never comes)."}
        details = C.read_json(tmp / "logs" / "details.json", {}) or {}
        details["outcomes"] = C.read_json(tmp / "logs" / "outcomes.json", {}) or {}
        details["applied"] = "CRUCIBLE_APPLY_FAILED" not in proc.stdout
        out = (tmp / "logs" / "pytest_output.txt")
        details["pytest_tail"] = out.read_text(encoding="utf-8")[-6000:] if out.exists() else proc.stderr[-3000:]
        reward_file = tmp / "logs" / "reward.txt"
        details["reward"] = float(reward_file.read_text().strip()) if reward_file.exists() else None
        if keep:
            keep.mkdir(parents=True, exist_ok=True)
            for f in (tmp / "logs").iterdir():
                if f.name != "junit.xml":
                    shutil.copy(f, keep / f.name)
        return details
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def feature_outcomes(details: dict[str, Any], feature_name: str) -> dict[str, str]:
    prefix = f"tests/{feature_name}::"
    return {k: v for k, v in details.get("outcomes", {}).items() if k.startswith(prefix)}


def short_failures(details: dict[str, Any], limit: int = 5000) -> str:
    """A deterministic-ish failure digest for repair prompts (timings stripped)."""
    import re

    tail = details.get("pytest_tail", "")
    tail = re.sub(r" in \d+\.\d+s", "", tail)
    tail = re.sub(r"0x[0-9a-f]{6,}", "0x…", tail)
    return tail[-limit:]


def new_id() -> str:
    return uuid.uuid4().hex[:8]


if __name__ == "__main__":
    print(json.dumps(evaluate("", {}), indent=1)[:500])

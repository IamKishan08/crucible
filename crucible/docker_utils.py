"""Docker helpers. Files move in and out of containers with `docker cp` (no bind mounts), so this
works the same whether the pipeline runs on a host or inside a container on the docker socket."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path


class DockerError(RuntimeError):
    pass


def _run(args: list[str], timeout: int = 1800, check: bool = True, input: str | None = None):
    proc = subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, input=input)
    if check and proc.returncode != 0:
        raise DockerError(f"docker {' '.join(args[:3])} ... failed ({proc.returncode}): "
                          f"{(proc.stderr or proc.stdout)[-3000:]}")
    return proc


def build_env_image(context_dir: Path, prefix: str = "crucible-env") -> str:
    """Build the task environment image; tag by content hash of the Dockerfile so identical
    environments are built once."""
    digest = hashlib.sha256((context_dir / "Dockerfile").read_bytes()).hexdigest()[:16]
    tag = f"{prefix}:{digest}"
    if _run(["image", "inspect", tag], check=False).returncode != 0:
        _run(["build", "-q", "-t", tag, str(context_dir)], timeout=1800)
    return tag


def run_with_files(image: str, script: str, inputs: Path, outputs: Path, *, network: str = "none",
                   timeout: int = 1800) -> tuple[int, str]:
    """Run `bash -c script` in a fresh container of `image` with the directory `inputs` copied to
    /work (it does not exist in the image, so docker cp creates it with the directory's contents);
    afterwards /work/out is copied to `outputs`. Returns (exit code, combined log)."""
    cid = _run(["create", "--network", network, "-w", "/app", image, "bash", "-c", script]).stdout.strip()
    try:
        _run(["cp", str(inputs), f"{cid}:/work"])
        proc = _run(["start", "-a", cid], check=False, timeout=timeout)
        outputs.mkdir(parents=True, exist_ok=True)
        _run(["cp", f"{cid}:/work/out/.", str(outputs)], check=False)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    finally:
        _run(["rm", "-f", cid], check=False)

"""Demo capture: run each shipped task's demo commands before and after the reference patch, in the task's
own Docker image, and store the real terminal output as output/runs/<task>/demo.json (used by the website)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import docker_utils
from .config import Config

TEMPLATES = Path(__file__).parent / "templates"


def capture(cfg: Config, task_id: str, dest: Path | None = None) -> dict:
    """dest: folder for the outputs (default output/runs/<task>/); live mode passes a scratch folder."""
    src = cfg.runs_dir / task_id
    work = dest or src
    spec = json.loads((src / "spec.json").read_text(encoding="utf-8"))
    stage = work / "demo" / "stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    (stage / "demo_spec.json").write_text(json.dumps(spec["demo"]), encoding="utf-8")
    shutil.copy(src / "solution.patch", stage / "solution.patch")
    shutil.copy(TEMPLATES / "demo_runner.py", stage / "demo_runner.py")
    image = docker_utils.build_env_image(src / "env")
    out = work / "demo" / "out"
    code, log = docker_utils.run_with_files(image, "python /work/demo_runner.py", stage, out, timeout=900)
    (work / "demo" / "docker.log").write_text(log, encoding="utf-8")
    if code != 0 or not (out / "demo.json").exists():
        raise RuntimeError(f"demo capture failed for {task_id} (exit {code}):\n{log[-1500:]}")
    demo = json.loads((out / "demo.json").read_text(encoding="utf-8"))
    demo = {"task_id": task_id, "files": spec["demo"]["files"], **demo}
    (work / "demo.json").write_text(json.dumps(demo, indent=1) + "\n", encoding="utf-8")
    return demo


def capture_all(cfg: Config) -> list[str]:
    done = []
    for task_dir in sorted((cfg.output_dir / "tasks").iterdir()):
        if task_dir.is_dir() and (cfg.runs_dir / task_dir.name / "spec.json").exists():
            capture(cfg, task_dir.name)
            done.append(task_dir.name)
    return done

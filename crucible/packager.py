"""Write one Harbor task package (G14): instruction.md, task.toml, environment/, solution/, tests/.
Output is a pure function of its inputs (no timestamps), so REPLAY reproduces it byte for byte."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from string import Template

from . import __version__
from .config import Config

TEMPLATES = Path(__file__).parent / "templates"


def _tpl(name: str, **kw) -> str:
    return Template((TEMPLATES / name).read_text(encoding="utf-8")).substitute(**kw)


def _w(path: Path, text: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    if executable:
        path.chmod(0o755)


def dockerfile(cfg: Config) -> str:
    d, r = cfg.docker, cfg.repo
    return _tpl("Dockerfile", repo=r["name"], repo_url=r["url"], base_tag=cfg.base_tag,
                base_commit=cfg.base_commit, base_image=d["base_image"],
                apt_packages=" ".join(d["apt_packages"]), build_deps=" ".join(d["build_deps"]),
                test_deps=" ".join(d["test_deps"]))


def _toml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)  # JSON string escaping is valid TOML basic-string escaping


def task_toml(cfg: Config, axis: dict, spec: dict) -> str:
    r = cfg.repo
    models = {k: cfg.model(k) for k in ("spec_writer", "engineer", "examiner")}
    return f"""schema_version = "1.4"
artifacts = ["/tmp/crucible/agent.patch"]

[task]
name = {_toml_str("crucible/" + axis["task_id"])}
version = "1.0.0"
description = {_toml_str(axis["title"] + ": " + axis["seed"])}
authors = []
keywords = ["click", "python", "feature", {_toml_str(axis["kind"].lower())}]

[metadata]
repo = {_toml_str(r["name"])}
repo_url = {_toml_str(r["url"])}
base_tag = {_toml_str(cfg.base_tag)}
base_commit = {_toml_str(cfg.base_commit)}
license = {_toml_str(r["license"])}
axis = {_toml_str(axis["axis"])}
kind = {_toml_str(axis["kind"])}
task_type = "feature"
requirements = {len(spec["reqs"])}
generator = {_toml_str("crucible " + __version__)}
models = {{ spec_writer = {_toml_str(models["spec_writer"])}, engineer = {_toml_str(models["engineer"])}, examiner = {_toml_str(models["examiner"])} }}

[verifier]
timeout_sec = 900.0
environment_mode = "separate"
network_mode = "no-network"

# After the agent phase, snapshot every change the agent made to /app as one binary-safe patch
# against the base commit; Harbor carries it into the fresh verifier container.
[[verifier.collect]]
command = "mkdir -p /tmp/crucible && cd /app && git add -A && git diff --cached --binary {cfg.base_commit} > /tmp/crucible/agent.patch"

[agent]
timeout_sec = 1800.0

[environment]
network_mode = "public"
build_timeout_sec = 1200.0
os = "linux"
"""


def write(cfg: Config, dest: Path, axis: dict, instruction: str, spec: dict, patch: str,
          feature_files: dict[str, str], f2p: list[str], p2p: list[str]) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    _w(dest / "instruction.md", instruction)
    _w(dest / "task.toml", task_toml(cfg, axis, spec))
    _w(dest / "environment" / "Dockerfile", dockerfile(cfg))
    _w(dest / "solution" / "solve.sh", (TEMPLATES / "solve.sh").read_text(encoding="utf-8"), True)
    _w(dest / "solution" / "solution.patch", patch)
    _w(dest / "tests" / "test.sh", _tpl("test.sh", base_commit=cfg.base_commit), True)
    for name in ("grade.py", "crucible_report.py"):
        _w(dest / "tests" / name, (TEMPLATES / name).read_text(encoding="utf-8"))
    for name, src in sorted(feature_files.items()):
        _w(dest / "tests" / "feature" / name, src)
    _w(dest / "tests" / "fail_to_pass.json", json.dumps(f2p, indent=1) + "\n")
    _w(dest / "tests" / "pass_to_pass.json", json.dumps(p2p, indent=1) + "\n")
    return dest

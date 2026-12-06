"""Write a verified Draft as a self-contained Harbor 0.25 task directory."""
from __future__ import annotations

import shutil
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from . import config as C
from . import docker_utils as D
from .generator import Draft


def package(d: Draft, dest_root: Path | None = None, difficulty: str = "unknown") -> Path:
    dest = (dest_root or C.TASKS) / d.task_id
    if dest.exists():
        shutil.rmtree(dest)
    env = Environment(loader=FileSystemLoader(str(C.TEMPLATES)), keep_trailing_newline=True)
    reqs = [r["id"] for r in d.spec["requirements"]]
    toml = env.get_template("task.toml.j2").render(
        task_id=d.task_id, title=d.spec["title"], axis=d.axis, axis_name=d.axis_name,
        base_tag=C.base_tag(), base_commit=C.base_commit(), requirements=reqs, n_tests=len(d.f2p),
        generator_model=C.cfg()["models"]["solution"], difficulty=difficulty)
    C.write(dest / "task.toml", toml)
    C.write(dest / "instruction.md", fix_fences(d.instruction))
    C.write(dest / "environment" / "Dockerfile", D.render_dockerfile())
    (dest / "solution").mkdir(parents=True, exist_ok=True)
    shutil.copy(C.TEMPLATES / "solution" / "solve.sh", dest / "solution" / "solve.sh")
    C.write(dest / "solution" / "solution.patch", d.solution_patch)
    D.stage_tests_dir(dest / "tests", {d.feature_name: d.feature_test}, d.f2p, D.baseline_p2p())
    return dest


def fix_fences(md: str) -> str:
    """Label example blocks correctly: Python snippets fenced as bash become python."""
    import re

    def repl(m: "re.Match[str]") -> str:
        body = m.group(1)
        is_shell = all(ln.startswith("$ ") or not ln.strip() for ln in body.splitlines())
        return "```" + ("bash" if is_shell else "python") + "\n" + body + "```"

    return re.sub(r"```bash\n(.*?)```", repl, md, flags=re.S)


def set_difficulty(task_dir: Path, difficulty: str) -> None:
    p = task_dir / "task.toml"
    lines = p.read_text().splitlines()
    out = [f'difficulty = "{difficulty}"' if ln.startswith("difficulty = ") else ln for ln in lines]
    C.write(p, "\n".join(out) + "\n")

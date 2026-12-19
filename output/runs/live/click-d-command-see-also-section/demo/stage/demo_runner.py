"""Runs inside a task container: the spec's demo commands on plain click (before) and with the reference
patch applied (after). Writes /work/out/demo.json. No network, no LLM: pure replay of real output."""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

APP, WORK, DEMO = Path("/app"), Path("/work"), Path("/tmp/crucible-demo")
HEX = re.compile(r"0x[0-9a-f]{6,}")


def sh(*args):
    subprocess.run(args, cwd=APP, check=True, capture_output=True)


def run_phase(spec: dict) -> list[dict]:
    if DEMO.exists():
        shutil.rmtree(DEMO)
    DEMO.mkdir(parents=True)
    for name, text in spec["files"].items():
        (DEMO / name).write_text(text, encoding="utf-8")
    out = []
    for cmd in spec["commands"]:
        try:
            p = subprocess.run(cmd["argv"], cwd=DEMO, capture_output=True, text=True, timeout=60,
                               env={**os.environ, "COLUMNS": "80", "TERM": "dumb"})
            code, stdout, stderr = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired:
            code, stdout, stderr = None, "", "timed out after 60 s"
        out.append({"title": cmd.get("title", ""), "argv": cmd["argv"], "exit": code,
                    "stdout": HEX.sub("0x…", stdout)[-4000:], "stderr": HEX.sub("0x…", stderr)[-4000:]})
    return out


def main():
    spec = json.loads((WORK / "demo_spec.json").read_text(encoding="utf-8"))
    result = {}
    sh("git", "checkout", "-q", "--", ".")
    sh("git", "clean", "-fdq")
    result["before"] = run_phase(spec)
    sh("git", "apply", "--whitespace=nowarn", str(WORK / "solution.patch"))
    result["after"] = run_phase(spec)
    (WORK / "out").mkdir(exist_ok=True)
    (WORK / "out" / "demo.json").write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

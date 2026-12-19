"""Generator roles. Information isolation is enforced here, by what each prompt is built from:

* spec writer : repo map + relevant source files + the seed
* engineer    : instruction.md + repo map + relevant source files      (never tests, never spec.json)
* examiner    : instruction.md + public API signatures + repo map signatures (never the solution)
* decoy writer: instruction.md only (Phase 3)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import gitutil, repo_map, techniques
from .config import Config
from .llm import LLM

PROMPTS = Path(__file__).parent / "prompts"
TECHNIQUES = ("equivalence partitioning", "boundary values", "decision table", "order / permutation",
              "property", "negative / error cases", "state / sequence")
BUGFIX_WORDS = re.compile(r"\b(bug|bugs|fix|fixes|fixed|regression|broken)\b", re.I)


class GenerationError(RuntimeError):
    pass


def _prompt(name: str, **kw) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8").format(**kw)


def _block(text: str, tag: str) -> str:
    m = re.search(rf"<{tag}>\n?(.*?)</{tag}>", text, re.S)
    if not m:
        raise GenerationError(f"response has no <{tag}> block")
    return m.group(1).strip("\n") + "\n"


def _modules_for(index: dict, target_files: list[str]) -> list[str]:
    by_path = {m["path"]: name for name, m in index["modules"].items()}
    return [by_path[p] for p in target_files if p in by_path]


def source_files(cfg: Config, target_files: list[str]) -> dict[str, str]:
    return {p: gitutil.show(cfg.repo_path, cfg.base_commit, p) for p in target_files}


# --------------------------------------------------------------------------- spec writer
@dataclass
class Spec:
    instruction: str
    spec: dict


def validate_spec(instruction: str, spec: dict) -> list[str]:
    problems = []
    reqs = spec.get("reqs") or []
    ids = [r.get("id") for r in reqs]
    if not reqs:
        problems.append("spec.json has no reqs")
    if ids != [f"REQ-{i}" for i in range(1, len(ids) + 1)]:
        problems.append(f"REQ ids must be REQ-1..REQ-n in order, got {ids}")
    for r in reqs:
        if r.get("id") and r["id"] not in instruction:
            problems.append(f"{r['id']} is not in instruction.md")
        bad = [t for t in r.get("techniques", []) if t not in TECHNIQUES]
        if bad or not r.get("techniques"):
            problems.append(f"{r.get('id')}: invalid or missing techniques {bad or r.get('techniques')}")
    hits = sorted({m.group(0).lower() for m in BUGFIX_WORDS.finditer(instruction)})
    if hits:
        problems.append(f"instruction.md uses bug-fix wording: {hits}")
    for m in spec.get("technique_models", []):
        try:
            techniques.validate(m, set(ids))
        except techniques.ModelError as e:
            problems.append(f"technique model: {e}")
    demo = spec.get("demo") or {}
    if not demo.get("files") or not 2 <= len(demo.get("commands", [])) <= 3:
        problems.append("demo must have files and 2 to 3 commands")
    if not spec.get("public_api"):
        problems.append("public_api is empty")
    return problems


def write_spec(cfg: Config, llm: LLM, axis: dict, index: dict, feedback: str = "") -> Spec:
    modules = _modules_for(index, axis["target_files"])
    prompt = _prompt(
        "spec_writer",
        base_commit=cfg.base_commit, base_tag=cfg.base_tag, axis=axis["axis"], kind=axis["kind"],
        seed=axis["seed"], repo_summary=repo_map.summary(index),
    )
    if feedback:
        prompt += f"\n\n## Problems with your previous answer (fix all of them)\n{feedback}\n"
    files = source_files(cfg, axis["target_files"])
    res = llm.call("spec_writer", prompt, files=files)
    instruction = _block(res.text, "instruction_md")
    try:
        spec = json.loads(_block(res.text, "spec_json"))
    except json.JSONDecodeError as e:
        raise GenerationError(f"spec_json is not valid JSON: {e}") from e
    spec["_llm_key"] = res.key
    spec["_context_modules"] = modules
    return Spec(instruction, spec)


# --------------------------------------------------------------------------- engineer
def engineer(cfg: Config, llm: LLM, instruction: str, index: dict, target_files: list[str],
             feedback: str = "") -> str:
    fb = f"\n## Feedback on your previous attempt (address all of it)\n{feedback}\n" if feedback else ""
    prompt = _prompt("engineer", base_commit=cfg.base_commit, base_tag=cfg.base_tag,
                     instruction=instruction, repo_summary=repo_map.summary(index), feedback=fb)
    return llm.call("engineer", prompt, files=source_files(cfg, target_files)).text


# --------------------------------------------------------------------------- examiner
def examiner(cfg: Config, llm: LLM, instruction: str, spec: dict, index: dict,
             feedback: str = "") -> str:
    covered = techniques.covered_pairs(spec.get("technique_models", []))
    req_lines = "\n".join(f"- {r['id']} ({r['title']}): {', '.join(r['techniques'])}" for r in spec["reqs"])
    covered_txt = ", ".join(f"{r} / {t}" for r, t in sorted(covered)) or "none"
    prompt = _prompt("examiner", req_techniques=req_lines, covered=covered_txt, instruction=instruction,
                     public_api="\n".join(f"- {s}" for s in spec["public_api"]),
                     repo_summary=repo_map.summary(index, spec.get("_context_modules")))
    if feedback:
        prompt += f"\n\n## Problems with your previous answer (fix all of them)\n{feedback}\n"
    return _block(llm.call("examiner", prompt).text, "tests_py")

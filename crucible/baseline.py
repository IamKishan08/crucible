"""Baseline: build the pinned image, prove the suite is green, record pass_to_pass node ids."""
from __future__ import annotations

import collections
import subprocess

from rich.console import Console

from . import config as C
from . import docker_utils as D

console = Console()


def ensure_clones() -> None:
    lf = ["-c", "core.autocrlf=false", "-c", "core.eol=lf"]  # LF checkouts even on Windows
    if not (C.CLICK / ".git").exists():
        subprocess.run(["git", "clone", "-q", *lf, C.cfg()["repo"]["url"], str(C.CLICK)], check=True)
    subprocess.run(["git", "-C", str(C.CLICK), "config", "core.autocrlf", "false"], check=True)
    subprocess.run(["git", "-C", str(C.CLICK), "config", "core.eol", "lf"], check=True)
    subprocess.run(["git", "-C", str(C.CLICK), "checkout", "-q", "-f", C.base_commit()], check=True)
    if not (C.CLICK_MAIN / ".git").exists():
        subprocess.run(["git", "clone", "-q", "--depth", "1", *lf, C.cfg()["repo"]["url"], str(C.CLICK_MAIN)],
                       check=True)
    main_sha = C.cfg()["repo"].get("upstream_main_sha")
    if main_sha:  # novelty is checked against a pinned upstream snapshot, recorded in every novelty.json
        head = subprocess.run(["git", "-C", str(C.CLICK_MAIN), "rev-parse", "HEAD"], capture_output=True,
                              text=True).stdout.strip()
        if head != main_sha:
            subprocess.run(["git", "-C", str(C.CLICK_MAIN), "fetch", "-q", "--depth", "1", "origin", main_sha], check=True)
            subprocess.run(["git", "-C", str(C.CLICK_MAIN), "checkout", "-q", main_sha], check=True)
    sha = subprocess.run(["git", "-C", str(C.CLICK), "rev-parse", f"{C.base_tag()}^{{commit}}"],
                         capture_output=True, text=True).stdout.strip()
    assert sha == C.base_commit(), f"tag {C.base_tag()} -> {sha} != configured {C.base_commit()}"


def run() -> None:
    ensure_clones()
    D.ensure_image()
    det = D.evaluate("", {}, keep=C.BASELINE / "logs")
    counts = collections.Counter(det["outcomes"].values())
    p2p = sorted(k for k, v in det["outcomes"].items() if v == "passed")
    existing = C.read_json(C.BASELINE / "pass_to_pass.json")
    if existing and existing != p2p:
        console.print(f"[red]WARNING: baseline pass_to_pass changed ({len(existing)} -> {len(p2p)})[/]")
    C.write_json(C.BASELINE / "pass_to_pass.json", p2p)
    C.write_json(C.BASELINE / "baseline_summary.json", {
        "base_tag": C.base_tag(), "base_commit": C.base_commit(), "image": C.image_tag(),
        "outcome_counts": dict(counts), "pass_to_pass": len(p2p)})
    C.write(C.BASELINE / "pytest_baseline.log", det.get("pytest_tail", ""))
    console.print(f"baseline {C.base_tag()} ({C.base_commit()[:10]}): {dict(counts)}")

"""Crucible CLI: python -m crucible.cli <command>."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

import typer
from rich.console import Console

from . import config as C

app = typer.Typer(add_completion=False, help="Crucible: a self-auditing Harbor task factory for pallets/click")
console = Console()
C.load_env_file()


@app.command()
def baseline() -> None:
    """Build the pinned Click image and record the baseline pass_to_pass list."""
    from . import baseline as B

    B.run()


@app.command("map")
def map_() -> None:
    """Build output/repo_map.json (AST index of Click's public API)."""
    from . import repo_map

    m = repo_map.ensure()
    console.print(f"modules={len(m['modules'])} commit={m['commit']}")


@app.command()
def plan() -> None:
    """Pick one novel seed per axis (novelty pre-check against upstream main)."""
    from . import planner

    console.print_json(json.dumps(planner.plan()))


@app.command()
def generate(axis: Optional[str] = typer.Option(None, help="Only this axis letter"),
             parallel: int = typer.Option(2)) -> None:
    """Generate + verify + package tasks (one per axis), with automatic seed fallback."""
    from . import factory

    axes = [axis.upper()] if axis else [a.id for a in C.axes()]
    with ThreadPoolExecutor(max_workers=parallel) as ex:
        results = list(ex.map(factory.produce_axis, axes))
    for r in results:
        console.print(r)


@app.command()
def gauntlet(task: Optional[str] = typer.Option(None), skip_harbor: bool = False,
             parallel: int = typer.Option(2),
             aggregate_only: bool = typer.Option(False, help="Rebuild reports/gauntlet.json from saved evidence")) -> None:
    """Run the full gauntlet on output/tasks/* (or one task)."""
    from .gauntlet import runner

    if aggregate_only:
        runner.aggregate()
        return
    runner.run_all(task, skip_harbor=skip_harbor, parallel=parallel)


@app.command()
def validate(task: Optional[str] = typer.Option(None)) -> None:
    """Run ONLY the official nop/oracle matrix via real `harbor run` on output/tasks/*."""
    from .gauntlet import matrix

    ok = matrix.validate_all(task)
    raise typer.Exit(0 if ok else 1)


@app.command()
def calibrate(parallel: int = typer.Option(2)) -> None:
    """Blind-solver calibration: Claude Code (headless) solves each task from instruction.md only."""
    from . import calibrate as cal

    cal.run(parallel=parallel)


@app.command()
def report() -> None:
    """Write reports/summary.md, reports/summary.html and refresh README numbers."""
    from . import report as rep

    rep.build()


@app.command()
def timeline() -> None:
    """Write reports/timeline.json (real build history per task) and reports/plain.json (plain-language layer)."""
    from . import plain as pl
    from . import timeline as tl

    tl.build()
    pl.build()


@app.command("all")
def all_(parallel: int = typer.Option(2), skip_harbor: bool = False) -> None:
    """baseline -> map -> generate -> gauntlet -> calibrate -> report."""
    baseline()
    map_()
    generate(axis=None, parallel=parallel)
    gauntlet(task=None, skip_harbor=skip_harbor, parallel=parallel)
    calibrate(parallel=parallel)
    report()


if __name__ == "__main__":
    app()

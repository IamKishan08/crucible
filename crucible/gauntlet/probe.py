"""Differential harness used to classify surviving mutants (and nothing else).

It builds one standalone script from the task's hidden spec.json:
  * every technique model: all subsets of its inputs in every order (seeded sample above 120 orders),
    invoked through CliRunner;
  * every demo command, run as a real subprocess.
The script prints {input_label: observed behaviour} as JSON. The same script runs against the solution
tree and each mutant tree; any difference proves the mutant changes behaviour."""

from __future__ import annotations

import itertools
import json
import random
import textwrap

MAX_ORDERS = 120


def _cases(model: dict) -> list[list[str]]:
    names = list(model["inputs"])
    rng = random.Random(1234)
    argvs = []
    for k in range(len(names) + 1):
        for combo in itertools.combinations(names, k):
            orders = list(itertools.permutations(combo))
            if len(orders) > MAX_ORDERS:
                orders = rng.sample(orders, MAX_ORDERS)
            for order in orders:
                argvs.append([tok for n in order for tok in model["inputs"][n]])
    return argvs


def build_probe(spec: dict) -> dict:
    parts = [
        "import json, os, subprocess, sys, tempfile",
        "import click",
        "from click.testing import CliRunner",
        "R = {}",
        "def _rec(label, res):",
        "    exc = res.exception",
        "    R[label] = [res.exit_code, res.output,",
        "                None if exc is None or isinstance(exc, SystemExit) else type(exc).__name__ + ': ' + str(exc)]",
    ]
    count = 0
    for model in spec.get("technique_models", []):
        name = model["name"]
        body = textwrap.indent(model["command_source"].strip("\n"), "    ")
        cases = _cases(model)
        count += len(cases)
        parts += [
            f"def _make_{name}():",
            body,
            "    return cli",
            f"for argv in {cases!r}:",
            "    try:",
            f"        _rec({name!r} + ': ' + ' '.join(argv), CliRunner().invoke(_make_{name}(), argv))",
            "    except Exception as e:",
            f"        R[{name!r} + ': ' + ' '.join(argv)] = ['raised', type(e).__name__, str(e)]",
        ]
    demo = spec.get("demo") or {}
    if demo.get("commands"):
        count += len(demo["commands"])
        parts += [
            "import shutil",
            "d = '/tmp/crucible-demo'  # fixed path: tracebacks must not differ between runs",
            "shutil.rmtree(d, ignore_errors=True); os.makedirs(d)",
            f"for fn, src in {demo.get('files', {})!r}.items():",
            "    p = os.path.join(d, fn); os.makedirs(os.path.dirname(p), exist_ok=True)",
            "    open(p, 'w').write(src)",
            f"for cmd in {[c['argv'] for c in demo['commands']]!r}:",
            "    argv = [sys.executable if a == 'python' else a for a in cmd]",
            "    try:",
            "        p = subprocess.run(argv, cwd=d, capture_output=True, text=True, timeout=60,",
            "                           env=dict(os.environ, NO_COLOR='1'))",
            "        R['demo: ' + ' '.join(cmd)] = [p.returncode, p.stdout, p.stderr[-800:]]",
            "    except subprocess.TimeoutExpired:",
            "        R['demo: ' + ' '.join(cmd)] = ['timeout']",
        ]
    parts.append("import re  # object addresses differ between runs")
    parts.append("print(re.sub(r'0x[0-9a-fA-F]{6,}', '0x?', json.dumps(R, sort_keys=True)))")
    return {"source": "\n".join(parts) + "\n", "count": count}

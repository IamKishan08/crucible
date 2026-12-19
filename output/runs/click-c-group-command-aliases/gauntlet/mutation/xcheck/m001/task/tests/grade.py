"""Reward rule (G17): any regression failure -> 0.0; all feature tests pass -> 1.0;
otherwise the share of passing feature tests. A test counts as passing only if its
outcome is exactly "passed" (missing, failed, errored or skipped all count as not passing)."""
import json
import sys
from pathlib import Path


def compute(outcomes: dict, f2p: list, p2p: list) -> dict:
    passed = lambda t: outcomes.get(t) == "passed"  # noqa: E731
    reg_failed = [t for t in p2p if not passed(t)]
    feat_passed = [t for t in f2p if passed(t)]
    if reg_failed:
        reward = 0.0
    elif len(feat_passed) == len(f2p):
        reward = 1.0
    else:
        reward = len(feat_passed) / len(f2p)
    return {
        "reward": reward,
        "feature_total": len(f2p),
        "feature_passed": len(feat_passed),
        "feature_failed": sorted(set(f2p) - set(feat_passed)),
        "regression_total": len(p2p),
        "regression_failed": reg_failed,
    }


def main(outcomes_path, f2p_path, p2p_path, out_dir):
    p = Path(outcomes_path)
    outcomes = json.loads(p.read_text()) if p.exists() else {}
    f2p = json.loads(Path(f2p_path).read_text())
    p2p = json.loads(Path(p2p_path).read_text())
    result = compute(outcomes, f2p, p2p)
    out = Path(out_dir)
    (out / "grading.json").write_text(json.dumps(result, indent=1))
    (out / "reward.json").write_text(json.dumps({"reward": result["reward"]}))
    print(f"reward={result['reward']:.4f} features {result['feature_passed']}/{result['feature_total']} "
          f"regressions failed {len(result['regression_failed'])}/{result['regression_total']}")


if __name__ == "__main__":
    main(*sys.argv[1:5])

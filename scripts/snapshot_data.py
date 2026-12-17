"""Offline fallbacks for the Story view (venue Wi-Fi insurance).

  python scripts/snapshot_data.py                 # deploy/static/data.snapshot.js  (= /api/data, bundled)
  python scripts/snapshot_data.py --record URL    # + deploy/static/recorded.js: REAL runs captured from a live
                                                  #   Crucible server (nop, oracle and every valid decoy, per task)

Both files are plain <script> payloads (window.CRUCIBLE_SNAPSHOT / window.CRUCIBLE_RECORDED), so they also
work when the page is opened straight from disk (file://). Recorded runs are always labelled "recorded" in the UI.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "deploy" / "static"
sys.path.insert(0, str(ROOT))


def _js(var: str, obj: object) -> str:
    return f"window.{var}=" + json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + ";\n"


def snapshot() -> dict:
    from deploy import app as live  # load_data() is pure file reading

    data = live.load_data()
    data["harbor"] = data.get("harbor") or "harbor 0.25"
    (STATIC / "data.snapshot.js").write_text(_js("CRUCIBLE_SNAPSHOT", data), encoding="utf-8", newline="\n")
    print(f"wrote {STATIC / 'data.snapshot.js'} ({(STATIC / 'data.snapshot.js').stat().st_size // 1024} KB)")
    return data


def _req(url: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "User-Agent": "crucible-snapshot"})
    with urllib.request.urlopen(r, timeout=60) as f:
        return json.loads(f.read())


def record(base: str, data: dict, only: str | None) -> None:
    out_path = STATIC / "recorded.js"
    rec: dict = {}
    if out_path.exists():  # resume: keep earlier recordings
        txt = out_path.read_text(encoding="utf-8")
        rec = json.loads(txt[txt.index("=") + 1:].rstrip().rstrip(";"))
    jobs = []
    for t in data["tasks"]:
        if only and only not in t["id"]:
            continue
        jobs += [("nop", t["id"], None), ("oracle", t["id"], None)]
        jobs += [("decoy", t["id"], d["i"]) for d in t["decoys"] if d.get("valid")]
    for kind, tid, ref in jobs:
        key = f"{kind}|{tid}|{'' if ref is None else ref}"
        if key in rec:
            print("skip (already recorded)", key)
            continue
        j = _req(f"{base}/api/run", {"kind": kind, "task": tid, "ref": None if ref is None else str(ref)})
        lines, nxt = [], 0
        while True:
            v = _req(f"{base}/api/jobs/{j['id']}?since={nxt}")
            lines += v["lines"]; nxt = v["next"]
            if v["status"] in ("done", "error"):
                break
            time.sleep(2)
        rec[key] = {"lines": lines, "result": v.get("result") or {}, "elapsed": v.get("elapsed"),
                    "recorded_at": datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC"), "server": base}
        print(f"{key}: {v['status']} reward={(v.get('result') or {}).get('reward')} in {v.get('elapsed')}s")
        out_path.write_text(_js("CRUCIBLE_RECORDED", rec), encoding="utf-8", newline="\n")  # save after each run


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", metavar="URL", help="live Crucible server to capture real runs from")
    ap.add_argument("--only", help="substring of task id to record")
    a = ap.parse_args()
    d = snapshot()
    if a.record:
        record(a.record.rstrip("/"), d, a.only)

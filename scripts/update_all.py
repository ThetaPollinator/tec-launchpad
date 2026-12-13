#!/usr/bin/env python3
"""Refresh the launchpad catalog for the current user.

Pull live supply, refresh HF boards, rebuild the catalog. Writes into
$TEC_LAUNCHPAD_DATA (the plugin data dir) so the plugin and the build agree.

    python scripts/update_all.py [--fast]
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def run(script, *args):
    env = dict(os.environ)
    env.setdefault("TEC_LAUNCHPAD_DATA", str(ROOT / "data"))
    p = subprocess.run([PY, str(ROOT / "scripts" / script), *args], cwd=ROOT, env=env,
                       text=True, capture_output=True, timeout=1800)
    print(p.stdout.strip().splitlines()[-6:] if p.stdout else "", flush=True)
    if p.returncode != 0:
        raise SystemExit(f"{script} failed: {p.stderr[-800:]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="rebuild from cached HF boards")
    a = ap.parse_args()
    run("pull_live_supply.py")
    if not a.fast:
        run("fetch_hf.py")
    run("build_catalog.py")
    out = Path(os.environ.get("TEC_LAUNCHPAD_DATA") or ROOT / "data") / "models.json"
    doc = json.loads(out.read_text(encoding="utf-8"))
    print(json.dumps({"ok": True, "models": doc["counts"]["models"],
                      "nodes": doc["counts"]["live_nodes"],
                      "built_at": doc["generated_at"]}))


if __name__ == "__main__":
    main()

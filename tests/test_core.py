#!/usr/bin/env python3
"""Smoke tests that need no network and no TEC key.

    python tests/test_core.py
"""
import os
import sys
import tempfile

os.environ.setdefault("TEC_LAUNCHPAD_DATA", tempfile.mkdtemp(prefix="tec-lp-test-"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# supply is a gitignored live snapshot in data/; seed the test dir from it when present
_seed_supply = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "gpu_resources.json")
if os.path.exists(_seed_supply):
    import shutil
    shutil.copy(_seed_supply, os.path.join(os.environ["TEC_LAUNCHPAD_DATA"], "gpu_resources.json"))

from tec_launchpad import catalog, config, deploy, pipelines, runs, tools  # noqa: E402


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (" · " + str(detail) if detail else ""))
    if not cond:
        raise SystemExit(1)


s = catalog.summarise()
check("catalog loads seed", s["models"] >= 100, f"{s['models']} models, {s['nodes']} nodes")
check("live supply present", s["nodes"] > 0, s["nodes"])

rows = catalog.search(category="llm", limit=5)
check("llm search", len(rows) == 5, rows[0]["id"] if rows else "none")
check("search rows carry tier", all(r["tier"] for r in rows))
check("search rows carry a brief description", all(r.get("description") for r in rows),
      (rows[0].get("description") or "")[:80])
check("search rows carry HF stats", all((r.get("stats") or {}).get("downloads_30d") is not None
      and (r.get("stats") or {}).get("likes") is not None for r in rows))

resolved = pipelines.all_resolved()
check("pipelines resolve", len(resolved) == 10, len(resolved))
check("every pipeline has models", all(all(n["model"] for n in p["nodes"]) for p in resolved),
      [p["id"] for p in resolved if any(not n["model"] for n in p["nodes"])])
check("every multi-stage pipeline has an edge",
      all(p["edges"] or len(p["nodes"]) == 1 for p in resolved),
      [p["id"] for p in resolved if not p["edges"] and len(p["nodes"]) > 1])
for p in resolved:
    check(f"{p['id']} carries description/what/inputs/asks/cost", bool(p.get("description"))
          and bool(p.get("creates")) and bool(p.get("asks"))
          and bool(p.get("inputs")) and p["cost"]["node_hourly_usd"] is not None
          and len(p.get("groups") or []) >= 1, p["cost"].get("node_hourly_usd"))
    check(f"{p['id']} has an action plan", any(n.get("drive") for n in p["nodes"]) or p["id"] in
          ("cinematic-world", "podcast-short", "listing-walkthrough", "game-asset", "voiceover",
           "document-intel"), "")

pv = runs.preview("image-studio", {"subject": "a chrome bee"}, ttl_hours=1)
check("pipeline preview rents nothing but prices groups", pv["groups"] and pv["estimated_total_usd"] > 0,
      (pv["groups"][0]["group"], pv["estimated_total_usd"]))
check("preview names the node group", pv["groups"][0]["group"] in ("comfyui", "vllm", "audio", "embedding"),
      pv["groups"][0]["group"])
check("preview reports missing inputs", pv["missing_inputs"] == [], pv["missing_inputs"])
try:
    runs.launch("image-studio", {"subject": "x"}, confirm=False)
    check("pipeline launch refuses without confirm", False)
except ValueError as e:
    check("pipeline launch refuses without confirm", "confirm" in str(e))
check("pipeline brief asks the questions", "Open questions" in runs.brief_for(
    {"id": "run_test", "name": "s", "pipeline_id": "image-studio", "status": "running",
     "resolved": pv["pipeline"], "inputs": {"subject": "x"}, "answers": {}, "groups": []}))

# a model that fits a single card
cand = next(m for m in catalog.models() if m["fit"].get("min_vram") and m["fit"]["min_vram"] <= 24)
plan = deploy.plan(cand["id"], ttl_hours=2)
check("plan picks a node", bool(plan["resource"]["resource_id"]), plan["resource"]["gpu_model"])
check("plan ceiling covers price", plan["max_price_per_hour_usd"] >= plan["resource"]["price_per_hour_usd"])
try:
    deploy.deploy(cand["id"], confirm=False)
    check("deploy refuses without confirm", False)
except ValueError as e:
    check("deploy refuses without confirm", "confirm" in str(e))

try:
    deploy.plan("not/a-model")
    check("unknown model refused", False)
except ValueError:
    check("unknown model refused", True)

check("tool schemas", len(tools.TOOL_SCHEMAS) == 16, len(tools.TOOL_SCHEMAS))
st = tools.make_handler("tec_launchpad_status")(**{})
check("status handler", isinstance(st, dict) and "models" in st or "error" in st, list(st)[:4])
masked = config.mask("sk-123456789")
check("mask hides the key", masked.endswith("6789") and "12345" not in masked, masked)

print("\nall core checks passed")

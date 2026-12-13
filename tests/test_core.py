#!/usr/bin/env python3
"""Smoke tests that need no network and no TEC key.

    python tests/test_core.py
"""
import os
import sys
import tempfile

os.environ.setdefault("TEC_LAUNCHPAD_DATA", tempfile.mkdtemp(prefix="tec-lp-test-"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tec_launchpad import catalog, config, deploy, pipelines, tools  # noqa: E402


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

resolved = pipelines.all_resolved()
check("pipelines resolve", len(resolved) == 8, len(resolved))
check("every pipeline has models", all(all(n["model"] for n in p["nodes"]) for p in resolved),
      [p["id"] for p in resolved if any(not n["model"] for n in p["nodes"])])
check("every pipeline has an edge", all(p["edges"] for p in resolved))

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

check("tool schemas", len(tools.TOOL_SCHEMAS) == 11, len(tools.TOOL_SCHEMAS))
st = tools.make_handler("tec_launchpad_status")(**{})
check("status handler", isinstance(st, dict) and "models" in st or "error" in st, list(st)[:4])
masked = config.mask("sk-123456789")
check("mask hides the key", masked.endswith("6789") and "12345" not in masked, masked)

print("\nall core checks passed")

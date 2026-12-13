"""Resolve role-based pipeline specs against the current catalog.

A spec names roles and constraints, never model ids. Each build resolves the
best current model for each role, so a refreshed catalog upgrades the pipeline
without editing the spec. The resolved ids are recorded for reproducibility.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import catalog

ROOT = Path(__file__).resolve().parent.parent
SPECS = ROOT / "data" / "pipelines.json"
TYPE_LABEL = {"text": "text", "image": "image", "video": "video", "3d": "3D",
              "audio": "audio", "embedding": "vector", "json": "JSON"}


def specs() -> list:
    try:
        return json.loads(SPECS.read_text(encoding="utf-8")).get("pipelines", [])
    except Exception:
        return []


def _candidates(slot: dict, rows: list) -> list:
    cat = slot.get("category")
    out = [m for m in rows if m.get("category") == cat]
    if slot.get("tag"):
        tagged = [m for m in out if m.get("pipeline_tag") == slot["tag"]]
        if tagged:
            out = tagged
    if slot.get("prefer"):
        prefs = [p.lower() for p in slot["prefer"]]
        preferred = [m for m in out if any(p in m.get("id", "").lower() for p in prefs)]
        if preferred:
            out = preferred
    # prefer models that fit a 24 GB card; fall back to anything that fits 32
    fit24 = [m for m in out if (m.get("fit", {}).get("min_vram") or 99) <= 24]
    return fit24 or [m for m in out if (m.get("fit", {}).get("min_vram") or 99) <= 32]


def _pick(slot: dict, rows: list):
    cands = _candidates(slot, rows)
    if not cands:
        return None
    return sorted(cands, key=lambda m: -(m.get("scores", {}).get("launch") or 0))[0]


def resolve(spec: dict) -> dict:
    rows = catalog.models()
    supply = catalog.load().get("supply", {})
    nodes, warnings = [], []
    for slot in spec.get("nodes", []):
        model = _pick(slot, rows)
        if not model:
            warnings.append(f"no model currently fills role {slot.get('role')} ({slot.get('category')})")
            nodes.append({"role": slot.get("role"), "label": slot.get("label"),
                          "model": None, "minutes": slot.get("minutes", 1)})
            continue
        live = catalog.live_nodes(model, supply)
        prices = sorted(n.get("price_per_hour_usd") for n in live if n.get("price_per_hour_usd"))
        nodes.append({
            "role": slot.get("role"), "label": slot.get("label"),
            "minutes": slot.get("minutes", 1),
            "model": {
                "id": model.get("id"), "name": model.get("name"),
                "tier": model.get("fit", {}).get("tier"),
                "min_vram": model.get("fit", {}).get("min_vram"),
                "runtime": (model.get("runtime") or {}).get("name"),
                "inputs": model.get("input_types"), "outputs": model.get("output_types"),
                "capability": model.get("capability", {}).get("score"),
                "capability_kind": model.get("capability", {}).get("kind"),
                "nodes": len(live), "price_min": prices[0] if prices else None,
                "price_median": prices[len(prices)//2] if prices else None,
            },
        })
    edges = []
    for a, b in spec.get("edges", []):
        if a >= len(nodes) or b >= len(nodes) or not nodes[a]["model"] or not nodes[b]["model"]:
            continue
        outs = nodes[a]["model"].get("outputs") or []
        ins = nodes[b]["model"].get("inputs") or []
        if set(outs) & set(ins):
            edges.append({"from": a, "to": b})
        else:
            warnings.append(f"{nodes[a]['role']} ({'/'.join(outs)}) does not feed {nodes[b]['role']} ({'/'.join(ins)})")
    vram = max([n["model"]["min_vram"] or 32 for n in nodes if n["model"]] or [0])
    minutes = sum(float(n.get("minutes") or 0) for n in nodes)
    cost = 0.0
    for n in nodes:
        if n["model"] and n["model"].get("price_median"):
            cost += n["model"]["price_median"] * float(n.get("minutes") or 0) / 60.0
    return {
        "id": spec.get("id"), "name": spec.get("name"), "goal": spec.get("goal"),
        "nodes": nodes, "edges": edges,
        "outputs": sorted({t for n in nodes if n["model"] for t in (n["model"].get("outputs") or [])}),
        "estimate": {"minutes": round(minutes, 1), "cost_usd": round(cost, 3), "peak_vram_gb": vram},
        "warnings": warnings,
        "resolved_models": [n["model"]["id"] for n in nodes if n["model"]],
    }


def all_resolved() -> list:
    return [resolve(s) for s in specs()]

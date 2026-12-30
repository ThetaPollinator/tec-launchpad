"""Resolve role-based pipeline specs against the current catalog.

A spec names roles and constraints, never model ids. Each build resolves the
best current model for each role, so a refreshed catalog upgrades the pipeline
without editing the spec. The resolved ids are recorded for reproducibility.

Resolve also groups the stages into the nodes a launch has to rent (one node per
runtime family: comfyui, vllm, audio, embedding) and prices both the work
(per unit, one output) and the time of use (node hourly, for a TTL).
"""
from __future__ import annotations

import json
from pathlib import Path

from . import catalog

ROOT = Path(__file__).resolve().parent.parent
SPECS = ROOT / "data" / "pipelines.json"
TYPE_LABEL = {"text": "text", "image": "image", "video": "video", "3d": "3D",
              "audio": "audio", "embedding": "vector", "json": "JSON", "svg": "SVG"}

# runtime family -> which catalog category belongs there, and how that node is driven
GROUP_OF_CATEGORY = {
    "image": "comfyui", "video": "comfyui", "3d": "comfyui",
    "llm": "vllm", "vlm": "vllm", "ocr": "vllm", "classifier": "vllm",
    "audio": "audio", "embedding": "embedding", "vision": "comfyui",
}
GROUP_META = {
    "comfyui": {"label": "ComfyUI node", "port": 8188, "health": "/system_stats"},
    "vllm": {"label": "OpenAI-compatible LLM node", "port": 8000, "health": "/v1/models"},
    "audio": {"label": "Audio node", "port": 8000, "health": "/health"},
    "embedding": {"label": "Embedding node", "port": 8080, "health": "/health"},
}
COLD_START_MINUTES = 6.0   # bootstrap: clone/install + weight download, per node
DEFAULT_TTL_HOURS = 1.0


def specs() -> list:
    try:
        return json.loads(SPECS.read_text(encoding="utf-8")).get("pipelines", [])
    except Exception:
        return []


def spec(pipeline_id: str):
    for s in specs():
        if s.get("id") == pipeline_id:
            return s
    return None


def _candidates(slot: dict, rows: list) -> list:
    cat = slot.get("category")
    out = [m for m in rows if m.get("category") == cat]
    if slot.get("tag"):
        tagged = [m for m in out if m.get("pipeline_tag") == slot["tag"]]
        if tagged:
            out = tagged
    if slot.get("prefer"):
        # honour the preference order: prefer[0] wins whenever anything matches it
        for pref in slot["prefer"]:
            hits = [m for m in out if pref.lower() in m.get("id", "").lower()]
            if hits:
                out = hits
                break
    # prefer models that fit a 24 GB card; fall back to anything that fits 32
    fit24 = [m for m in out if (m.get("fit", {}).get("min_vram") or 99) <= 24]
    return fit24 or [m for m in out if (m.get("fit", {}).get("min_vram") or 99) <= 32]


def _pick(slot: dict, rows: list):
    cands = _candidates(slot, rows)
    if not cands:
        return None
    return sorted(cands, key=lambda m: -(m.get("scores", {}).get("launch") or 0))[0]


def _median(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    mid = len(values) // 2
    return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2


def _node_group(slot: dict, category: str) -> str:
    return slot.get("runtime_group") or GROUP_OF_CATEGORY.get(category, "vllm")


def _stage_model(slot: dict, model: dict, live: list) -> dict:
    prices = sorted(n.get("price_per_hour_usd") for n in live if n.get("price_per_hour_usd"))
    minutes = float(slot.get("minutes") or 1)
    units = max(1, int(slot.get("units") or 1))
    price = prices[len(prices) // 2] if prices else None
    stage_cost = round(price * minutes / 60.0, 4) if price else None
    return {
        "id": model.get("id"), "name": model.get("name"),
        "tier": model.get("fit", {}).get("tier"),
        "min_vram": model.get("fit", {}).get("min_vram"),
        "runtime": slot.get("runtime") or (model.get("runtime") or {}).get("name"),
        "runtime_port": (model.get("runtime") or {}).get("port"),
        "inputs": model.get("input_types"), "outputs": model.get("output_types"),
        "capability": model.get("capability", {}).get("score"),
        "capability_kind": model.get("capability", {}).get("kind"),
        "nodes": len(live), "price_min": prices[0] if prices else None,
        "price_median": price,
        "group": _node_group(slot, model.get("category") or slot.get("category") or ""),
        "minutes": minutes, "units": units,
        "min_vram_gb": max(int(model.get("fit", {}).get("min_vram") or 0), int(slot.get("min_vram") or 0)),
        "cost_per_stage_usd": stage_cost,
        "cost_per_unit_usd": round(stage_cost / units, 4) if stage_cost is not None else None,
    }


def resolve(spec: dict) -> dict:
    rows = catalog.models()
    supply = catalog.load().get("supply", {})
    nodes, warnings = [], []
    for slot in spec.get("nodes", []):
        model = _pick(slot, rows)
        if not model:
            warnings.append(f"no model currently fills role {slot.get('role')} ({slot.get('category')})")
            nodes.append({"role": slot.get("role"), "label": slot.get("label"),
                          "produces": slot.get("produces"),
                          "model": None, "minutes": slot.get("minutes", 1)})
            continue
        live = catalog.live_nodes(model, supply)
        entry = _stage_model(slot, model, live)
        nodes.append({
            "role": slot.get("role"), "label": slot.get("label"),
            "produces": slot.get("produces"),
            "minutes": float(slot.get("minutes") or 1), "units": max(1, int(slot.get("units") or 1)),
            "drive": slot.get("drive"),
            "model": entry,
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

    # ---- node groups: what a launch has to rent ----
    groups = {}
    for i, (slot, node) in enumerate(zip(spec.get("nodes", []), nodes)):
        if not node["model"]:
            continue
        gid = node["model"]["group"]
        g = groups.setdefault(gid, {
            "id": gid, "label": GROUP_META.get(gid, {}).get("label", gid),
            "port": GROUP_META.get(gid, {}).get("port"),
            "health": GROUP_META.get(gid, {}).get("health"),
            "roles": [], "model_ids": [], "minutes": 0.0, "units": 0,
            "weights": [], "custom_nodes": [], "drives": [], "peak_vram_gb": 0,
            "price_median": None, "price_min": None, "nodes": 0, "representative": None,
        })
        m = node["model"]
        g["roles"].append(node["role"])
        if m["id"] not in g["model_ids"]:
            g["model_ids"].append(m["id"])
        g["minutes"] += float(node["minutes"] or 0)
        g["units"] += int(node.get("units") or 1)
        g["peak_vram_gb"] = max(g["peak_vram_gb"], m.get("min_vram_gb") or m.get("min_vram") or 0)
        g["min_vram_gb"] = max(g.get("min_vram_gb") or 0, m.get("min_vram_gb") or m.get("min_vram") or 0)
        if node.get("drive"):
            g["drives"].append({"role": node["role"], "drive": node["drive"]})
        for w in slot.get("weights") or []:
            if w not in g["weights"]:
                g["weights"].append(w)
        for c in slot.get("custom_nodes") or []:
            if c not in g["custom_nodes"]:
                g["custom_nodes"].append(c)
        # representative = heaviest model in the group; that is what the node is rented for
        rep = g["representative"]
        if rep is None or (m.get("min_vram") or 0) > (rep.get("min_vram") or 0):
            g["representative"] = {"id": m["id"], "name": m["name"], "min_vram": m["min_vram"],
                                   "price_median": m["price_median"], "price_min": m["price_min"],
                                   "nodes": m["nodes"]}
            g["price_median"] = m["price_median"]
            g["price_min"] = m["price_min"]
            g["nodes"] = m["nodes"]
    group_list = []
    for g in groups.values():
        hourly = g["price_median"] or g["price_min"]
        g["hourly_usd"] = round(hourly, 3) if hourly else None
        g["cold_start_minutes"] = COLD_START_MINUTES
        g["cold_start_usd"] = round(hourly * COLD_START_MINUTES / 60.0, 4) if hourly else None
        g["cold_start_minutes"] = COLD_START_MINUTES
        group_list.append(g)

    # ---- cost: per unit (one output) and time of use (nodes standing) ----
    minutes = round(sum(float(n.get("minutes") or 0) for n in nodes), 1)
    compute = sum((n["model"] or {}).get("cost_per_stage_usd") or 0 for n in nodes)
    per_unit = sum((n["model"] or {}).get("cost_per_unit_usd") or 0 for n in nodes)
    hourly = sum(g["hourly_usd"] or 0 for g in group_list)
    cold = sum(g["cold_start_usd"] or 0 for g in group_list)
    ttl = DEFAULT_TTL_HOURS
    vram = max([n["model"]["min_vram"] or 32 for n in nodes if n["model"]] or [0])
    cost = {
        "unit": spec.get("unit") or "1 output",
        "compute_usd": round(compute, 4),          # GPU time for one run
        "per_unit_usd": round(per_unit, 4),        # one output, all stages
        "node_hourly_usd": round(hourly, 3),       # every rented node standing
        "nodes_to_rent": len(group_list),
        "cold_start_minutes": COLD_START_MINUTES if group_list else 0,
        "cold_start_usd": round(cold, 4),
        "time_to_first_output_minutes": round(COLD_START_MINUTES + minutes, 1) if group_list else 0,
        "ttl_hours": ttl,
        "total_for_ttl_usd": round(hourly * ttl, 3),
        "note": ("per_unit_usd is the GPU time for one output with the nodes standing; node_hourly_usd is what "
                 "you pay per hour for each node that is up, cold start included. TEC bills the node, not the "
                 "minute, so total_for_ttl_usd is the realistic bill for a run."),
    }
    return {
        "id": spec.get("id"), "name": spec.get("name"), "goal": spec.get("goal"),
        "description": spec.get("description") or spec.get("goal"),
        "creates": spec.get("creates"), "deliverables": spec.get("deliverables") or [],
        "tags": spec.get("tags") or [], "unit": spec.get("unit"),
        "example": spec.get("example"),
        "inputs": spec.get("inputs") or [], "asks": spec.get("asks") or [],
        "nodes": nodes, "edges": edges,
        "groups": group_list,
        "cost": cost,
        "estimate": {"minutes": minutes, "cost_usd": round(compute, 3), "peak_vram_gb": vram,
                     "per_unit_usd": round(per_unit, 4), "node_hourly_usd": round(hourly, 3)},
        "outputs": sorted({t for n in nodes if n["model"] for t in (n["model"].get("outputs") or [])}),
        "warnings": warnings,
        "resolved_models": [n["model"]["id"] for n in nodes if n["model"]],
    }


def all_resolved() -> list:
    return [resolve(s) for s in specs()]

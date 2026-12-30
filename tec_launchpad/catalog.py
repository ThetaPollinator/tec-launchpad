"""Read and query the model catalog and live supply snapshots."""
from __future__ import annotations

import json
from pathlib import Path

from . import config

ROOT = Path(__file__).resolve().parent.parent


def load() -> dict:
    doc = config.read_json(config.catalog_path(), None)
    if not doc:
        doc = config.read_json(ROOT / "data" / "catalog_seed.json", {}) or {}
    supply = config.read_json(config.supply_path(), None)
    if supply:
        doc["supply"] = supply
    elif "supply" not in doc:
        doc["supply"] = {"resources": []}
    return doc


def models() -> list:
    return load().get("models", [])


def get(model_id: str):
    for m in models():
        if m.get("id") == model_id:
            return m
    return None


def vram(node: dict) -> float:
    return (node.get("gpu_memory_mb") or 0) / 1024


def live_nodes(model: dict, supply: dict | None = None) -> list:
    supply = supply if supply is not None else load().get("supply", {})
    floor = (model.get("fit", {}).get("min_vram") or 999) - 0.6
    rows = [r for r in supply.get("resources", []) if vram(r) >= floor]
    return sorted(rows, key=lambda r: r.get("price_per_hour_usd") or 9e9)


def _median(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    mid = len(values) // 2
    return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2


def summarise() -> dict:
    doc = load()
    rows = doc.get("models", [])
    supply = doc.get("supply", {}).get("resources", [])
    prices = [r.get("price_per_hour_usd") for r in supply if r.get("price_per_hour_usd")]
    return {
        "connected": config.connected(),
        "built_at": doc.get("generated_at"),
        "supply_at": doc.get("supply", {}).get("generated_at"),
        "models": len(rows),
        "nodes": len(supply),
        "gpus": sum(int(r.get("gpu_count_total") or 1) for r in supply),
        "median_price": _median(prices),
        "measured": sum(1 for m in rows if m.get("capability", {}).get("kind") == "measured"),
        "categories": _counts(rows, "category"),
        "needs_build": not bool(rows),
    }


def _counts(rows, key):
    out = {}
    for r in rows:
        out[r.get(key)] = out.get(r.get(key), 0) + 1
    return out


SORTS = {
    "launch": lambda m: -(m.get("scores", {}).get("launch") or 0),
    "trending": lambda m: m.get("trending_rank") or 10**9,
    "popularity": lambda m: -(m.get("downloads") or 0),
    "capability": lambda m: -(m.get("scores", {}).get("capability_pct") or 0),
    "new": lambda m: -(int((m.get("created_at") or "0").replace("-", "") or 0)),
}


def search(q: str = "", category: str = "", tier: int | None = None,
           sort: str = "launch", limit: int = 50, live_only: bool = True) -> list:
    doc = load()
    supply = doc.get("supply", {})
    rows = doc.get("models", [])
    if category:
        rows = [m for m in rows if m.get("category") == category]
    if tier:
        rows = [m for m in rows if (m.get("fit", {}).get("min_vram") or 99) <= tier]
    if q:
        needle = q.lower()
        rows = [m for m in rows if needle in (
            f"{m.get('id')} {m.get('name')} {m.get('author')} "
            f"{' '.join(m.get('use_cases') or [])} {m.get('pipeline_tag')} "
            f"{m.get('description') or ''} {m.get('category_label') or ''}").lower()]
    out = []
    for m in sorted(rows, key=SORTS.get(sort, SORTS["launch"])):
        nodes = live_nodes(m, supply)
        if live_only and not nodes:
            continue
        prices = [n.get("price_per_hour_usd") for n in nodes if n.get("price_per_hour_usd")]
        out.append({
            "id": m.get("id"), "name": m.get("name"), "author": m.get("author"),
            "category": m.get("category"), "category_label": m.get("category_label"),
            "use_cases": m.get("use_cases"), "params_b": m.get("params_b"),
            "license": m.get("license"), "gated": m.get("gated"),
            "tier": m.get("fit", {}).get("tier"), "min_vram": m.get("fit", {}).get("min_vram"),
            "recommended": m.get("fit", {}).get("recommended"),
            "runtime": (m.get("runtime") or {}).get("name"),
            "capability": m.get("capability", {}).get("score"),
            "capability_kind": m.get("capability", {}).get("kind"),
            "capability_source": m.get("capability", {}).get("source"),
            "launch": m.get("scores", {}).get("launch"),
            "nodes": len(nodes), "price_min": min(prices) if prices else None,
            "price_median": _median(prices),
            "hf": (m.get("links") or {}).get("hf"),
            "description": m.get("description"),
            "description_source": m.get("description_source"),
            "stats": m.get("stats") or {},
        })
        if len(out) >= limit:
            break
    return out

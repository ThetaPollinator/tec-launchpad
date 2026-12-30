#!/usr/bin/env python3
"""Merge the curated model list into models.json.

Curated entries cover open media models the HF board snapshot never surfaces
(split across a Comfy-Org pack, brand new, or below the board download cut).
Each row is built from live Hugging Face metadata with the same fit, price and
capability code the full build uses, so a curated row is indistinguishable from
a board row except for `curated: true` and a trending score of 0 (no board rank).

    python scripts/merge_curated.py            # merge into the live data dir
    TEC_LAUNCHPAD_DATA=... python scripts/merge_curated.py
"""
import json
import os
import statistics
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_catalog as bc  # noqa: E402

SPEC = os.path.join(HERE, "curated_models.json")
DATA_DIR = bc.DATA_DIR
OUT = os.path.join(DATA_DIR, "models.json")


def _pct(sorted_vals, v):
    if not sorted_vals:
        return 0.0
    lo, hi = 0, len(sorted_vals) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if sorted_vals[mid] < v:
            lo = mid + 1
        else:
            hi = mid
    return lo / max(1, len(sorted_vals) - 1)


def _bootstrap(cat, weights, custom_nodes):
    rt_name, port, health, boot = bc.RUNTIME[cat]
    lines = ["pip install -q \"huggingface_hub[cli]\""]
    if cat in ("image", "video", "3d"):
        lines.append("git clone -q https://github.com/comfyanonymous/ComfyUI /root/ComfyUI && "
                     "pip install -q -r /root/ComfyUI/requirements.txt")
        lines.append("mkdir -p /root/ComfyUI/models/diffusion_models /root/ComfyUI/models/text_encoders "
                     "/root/ComfyUI/models/vae /root/ComfyUI/models/loras /root/ComfyUI/models/clip_vision")
        for w in weights or []:
            lines.append(f"hf download {w['repo']} {w['path']} --local-dir /root/ComfyUI/models")
        for url in custom_nodes or []:
            name = url.rstrip("/").split("/")[-1]
            lines.append(f"git clone -q --depth 1 {url} /root/ComfyUI/custom_nodes/{name}")
        lines.append("nohup python /root/ComfyUI/main.py --listen 0.0.0.0 --port 8188 --highvram "
                     "--disable-fast-disk > /root/comfy.log 2>&1 &")
    else:
        lines.append(boot.format(repo="{repo}", ctx=16384, extra="", lowvram=""))
    return "\n".join(lines)


def build_row(spec, existing, resources, now):
    rid = spec["repo"]
    cat = spec["category"]
    detail = bc.hf_detail(rid)
    meta = dict(detail)
    meta.setdefault("downloads", 0)
    dl = int(meta.get("downloads") or 0)
    lk = int(meta.get("likes") or 0)
    if spec.get("params_b"):
        params_b, pnote = float(spec["params_b"]), "curated spec (model size, excludes companion encoders)"
    else:
        params_b, pnote = bc.params_from_repo(rid, meta)
        if params_b and pnote == "safetensors header":
            pnote = "safetensors header (may include companion text encoder)"
    if not params_b:
        return None, "no parameter count"
    wgb, wfiles = bc.repo_weight_gb(detail)
    fit = bc.cohort_fit(params_b, cat)
    if not fit or fit.get("recommended") is None:
        return None, "does not fit 32 GB"
    if spec.get("min_vram"):
        # the formula prices weights only; a real ComfyUI load also stages the text encoder and VAE
        n = int(spec["min_vram"])
        fit["min_vram"] = n
        fit["tier"] = f"{n}GB"
        fit["recommended"] = spec.get("precision") or "fp8"
        fit["cohorts"] = [c for c in (4, 6, 8, 12, 16, 24, 32) if c >= n]
        fit["note"] = "tier set from curated spec (weights + text encoder + VAE at load)"
    dls = sorted(x.get("downloads") or 0 for x in existing)
    lks = sorted(x.get("likes") or 0 for x in existing)
    adopted = 0.5 * _pct(dls, dl) + 0.5 * _pct(lks, lk)
    try:
        created = datetime.fromisoformat((meta.get("createdAt") or "").replace("Z", "+00:00"))
        age_days = max(0, (now - created).days)
    except Exception:
        age_days = 900
    recency = max(0.0, min(1.0, 1.0 - age_days / 540.0))
    sizef = max(0.0, min(1.0, params_b / 30.0))
    cap_score = round(20 + 55 * (0.5 * adopted + 0.3 * recency + 0.2 * sizef), 1)
    pop = 100 * (0.65 * _pct(dls, dl) + 0.35 * _pct(lks, lk))
    minv = fit["min_vram"]
    avail = [r for r in resources if (r.get("gpu_memory_mb") or 0) / 1024 >= (minv or 999) - 0.6]
    prices = sorted(float(r["price_per_hour_usd"]) for r in avail if r.get("price_per_hour_usd"))
    deployability = min(100.0, (len(avail) / 12.0) * 100) if minv else 0.0
    io_in, io_out = bc.io_types(cat, meta.get("pipeline_tag") or "")
    rt_name, port, health, _ = bc.RUNTIME[cat]
    return {
        "id": rid, "name": rid.split("/")[-1], "author": rid.split("/")[0],
        "category": cat, "category_label": bc.CAT_LABEL[cat],
        "pipeline_tag": meta.get("pipeline_tag") or "",
        "use_cases": spec.get("use_cases") or bc.use_cases(rid, cat, meta.get("tags") or [], meta.get("pipeline_tag") or ""),
        "input_types": io_in, "output_types": io_out,
        "license": spec.get("license") or bc.resolve_license(meta),
        "gated": bool(meta.get("gated")),
        "downloads": dl, "likes": lk, "trending_rank": None,
        "created_at": (meta.get("createdAt") or "")[:10],
        "params_b": round(params_b, 2), "params_note": pnote,
        "weights_gb": round(wgb, 1) if wgb else None, "weight_files": wfiles,
        "context": None, "fit": fit,
        "availability": {"nodes": len(avail),
                         "price_min": round(min(prices), 3) if prices else None,
                         "price_median": round(statistics.median(prices), 3) if prices else None,
                         "tier": fit["tier"]},
        "capability": {"score": cap_score, "kind": "modelled",
                       "source": "modelled proxy (adoption 50% / recency 30% / size 20%); curated launchpad entry",
                       "note": spec.get("notes"), "aa_slug": None, "coding": None, "math": None},
        "scores": {"trending": 0.0, "popularity": round(pop, 1), "capability": cap_score,
                   "deployability": round(deployability, 1), "composite": None},
        "runtime": {"name": spec.get("runtime_name") or rt_name, "port": port, "health": health,
                    "bootstrap": _bootstrap(cat, spec.get("weights"), spec.get("custom_nodes")).replace("{repo}", rid),
                    "image": "thetalabsorg/pytorch_cuda_with_ssh:v0.0.2",
                    "image_blackwell": "thetalabsofficial/pytorch_cuda_with_ssh:blackwell-1.0"},
        "links": {"hf": f"https://huggingface.co/{rid}", "papers": []},
        "curated": True,
        "weights": spec.get("weights") or [],
        "notes": spec.get("notes"),
    }, None


def merge(models_doc, resources, now=None):
    now = now or datetime.now(timezone.utc)
    specs = json.load(open(SPEC, encoding="utf-8")).get("models", [])
    existing = [m for m in models_doc.get("models", []) if not m.get("curated")]
    out = []
    for s in specs:
        row, err = build_row(s, existing, resources, now)
        if err:
            print(f"  skip {s['repo']}: {err}", flush=True)
            continue
        out.append(row)
    # capability percentile inside each category across board + curated rows
    by_cat = {}
    for m in existing + out:
        by_cat.setdefault(m["category"], []).append(m["capability"]["score"])
    for m in out:
        peers = sorted(by_cat[m["category"]])
        p = _pct(peers, m["capability"]["score"])
        m["scores"]["capability_pct"] = round(100 * p, 1)
        launch = round(0.18 * m["scores"]["capability_pct"] + 0.30 * 0.0 + 0.30 * m["scores"]["popularity"]
                       + 0.12 * m["scores"]["deployability"], 1)
        m["scores"]["launch"] = launch
        m["scores"]["composite"] = launch
    merged = [m for m in models_doc.get("models", []) if not m.get("curated")]
    ids = {m["id"] for m in merged}
    for m in out:
        if m["id"] in ids:
            continue
        merged.append(m)
    merged.sort(key=lambda r: r["scores"].get("launch") or 0, reverse=True)
    for i, m in enumerate(merged):
        m["rank"] = i + 1
    catrank = {}
    for m in merged:
        catrank[m["category"]] = catrank.get(m["category"], 0) + 1
        m["category_rank"] = catrank[m["category"]]
    models_doc["models"] = merged
    counts = models_doc.setdefault("counts", {})
    counts["models"] = len(merged)
    counts["curated"] = len(out)
    counts["live_nodes"] = len(resources)
    models_doc["curated_at"] = now.isoformat()
    return models_doc, out


def main():
    doc = json.load(open(OUT, encoding="utf-8"))
    resources = doc.get("resources") or json.load(
        open(os.path.join(DATA_DIR, "gpu_resources.json"), encoding="utf-8"))["resources"]
    doc, added = merge(doc, resources)
    try:
        import hf_card
        hf_card.enrich_doc(doc)
    except Exception as e:
        print(f"hf cards skipped: {e}")
    json.dump(doc, open(OUT, "w", encoding="utf-8"), indent=1)
    for m in added:
        print(f"curated {m['id']:44s} {m['category']:6s} {m['fit']['tier']:5s} "
              f"params={m['params_b']} launch={m['scores']['launch']} nodes={m['availability']['nodes']} "
              f"${m['availability']['price_median']}/hr", flush=True)
    print(f"merged {len(added)} curated models into {OUT} (total {len(doc['models'])})")


if __name__ == "__main__":
    main()

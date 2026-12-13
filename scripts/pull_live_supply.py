#!/usr/bin/env python3
"""Pull live TEC community GPU supply into data/gpu_resources.json.

Reads project keys positionally from %LOCALAPPDATA%/hermes/.env (TEC_KEY_* blocks)
and never prints key material. One 200 on /gpu-resources is enough; the community
board is global, so we merge across projects and dedupe by resource id.
"""
import json, os, re, sys, urllib.request, datetime

ENV = os.path.join(os.environ["LOCALAPPDATA"], "hermes", ".env")
BASE = "https://controller.thetaedgecloud.com"
OUT = os.environ.get("TEC_LAUNCHPAD_DATA") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) tec-model-launchpad/1.0"


def read_env_blocks():
    blocks, cur = [], {}
    with open(ENV, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^([A-Z0-9_]+)=(.*)$", line)
            if not m:
                continue
            k, v = m.group(1), m.group(2).strip().strip('"').strip("'")
            if k.startswith("TEC_KEY_"):
                if cur:
                    blocks.append(cur)
                cur = {"key": v, "slug": k}
            elif k.startswith("THETA_EDGECLOUD_PROJECT_ID") and cur:
                cur["prj"] = v
            elif k.startswith("THETA_PROJECT_ID_") and cur:
                cur.setdefault("prj", v)
    if cur:
        blocks.append(cur)
    # single-key setup written by the launchpad plugin onboarding
    single = os.environ.get("TEC_LAUNCHPAD_KEY") or ""
    single_prj = os.environ.get("TEC_LAUNCHPAD_PROJECT") or ""
    if not single:
        try:
            with open(ENV, "r", encoding="utf-8", errors="replace") as f:
                env_txt = f.read()
            km = re.search(r"^TEC_LAUNCHPAD_KEY=(.*)$", env_txt, re.M)
            pm = re.search(r"^TEC_LAUNCHPAD_PROJECT=(.*)$", env_txt, re.M)
            single = km.group(1).strip().strip('"') if km else ""
            single_prj = pm.group(1).strip().strip('"') if pm else ""
        except Exception:
            pass
    if single and single_prj:
        blocks.append({"key": single, "slug": "LAUNCHPAD", "prj": single_prj})
    return [b for b in blocks if b.get("key") and b.get("prj")]


def get(path, key):
    req = urllib.request.Request(BASE + path, headers={"x-api-key": key, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode())


def main():
    os.makedirs(OUT, exist_ok=True)
    blocks = read_env_blocks()
    print(f"key blocks: {len(blocks)}")
    resources, per_project = {}, []
    for b in blocks:
        prj = b.get("prj")
        if not prj:
            print(f"  {b['slug']}: no project id, skipped")
            continue
        try:
            body = get(f"/v1/projects/{prj}/gpu-resources", b["key"])
            rows = (body.get("body") or {}).get("resources") or []
            print(f"  {b['slug']} {prj}: {len(rows)} listings")
            per_project.append({"slug": b["slug"], "prj": prj, "listings": len(rows)})
            for r in rows:
                rid = r.get("id") or r.get("resource_id") or r.get("machine_id")
                if not rid or rid in resources:
                    continue
                r["_project_slug"] = b["slug"]
                r["_project_id"] = prj
                resources[rid] = r
        except Exception as e:
            print(f"  {b['slug']}: FAIL {type(e).__name__} {e}")
    doc = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "source": BASE + "/v1/projects/{prj}/gpu-resources",
        "projects": per_project,
        "count": len(resources),
        "resources": list(resources.values()),
    }
    with open(os.path.join(OUT, "gpu_resources.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    # summary by model for a quick sanity read
    agg = {}
    for r in resources.values():
        m = r.get("gpu_model") or "?"
        a = agg.setdefault(m, {"nodes": 0, "gpus": 0, "vram_max": 0, "min": 9e9, "max": 0})
        a["nodes"] += 1
        a["gpus"] += int(r.get("gpu_count_total") or r.get("gpu_count") or 1)
        a["vram_max"] = max(a["vram_max"], int(r.get("gpu_memory_mb") or 0))
        p = float(r.get("price_per_hour_usd") or 0)
        if p:
            a["min"] = min(a["min"], p); a["max"] = max(a["max"], p)
    for m, a in sorted(agg.items(), key=lambda x: -x[1]["nodes"]):
        print(f"{m:28s} nodes={a['nodes']:3d} gpus={a['gpus']:3d} vram={a['vram_max']/1024:.0f}GB "
              f"${a['min']:.3f}-{a['max']:.3f}/hr")
    print(f"total unique resources: {len(resources)}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build the TEC Model Launchpad catalog.

Joins three evidence sources into data/models.json:
  1. Hugging Face board snapshots (data/hf_raw/*.json) - downloads, likes, trending
     rank, creation date, license, task. Repo file sizes come from /api/models?blobs=true
     and are cached under data/hf_detail/.
  2. Artificial Analysis SQLite (aa_deep.db) - real Intelligence Index scores for
     open-weight LLMs/VLMs. Unmatched (mostly media) rows fall back to a modelled
     capability proxy, labelled as such in every row.
  3. data/gpu_resources.json - live TEC community supply, for fit and availability.

Run: python scripts/build_catalog.py
"""
import json, os, re, sqlite3, statistics, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("TEC_LAUNCHPAD_DATA") or os.path.join(ROOT, "data")
RAW = os.path.join(DATA_DIR, "hf_raw")
DETAIL = os.path.join(DATA_DIR, "hf_detail")
OUT = os.path.join(DATA_DIR, "models.json")
AA_DB = os.environ.get("TEC_AA_DB") or (
    "C:/Users/leepm/OneDrive/Documents/Desktop/DESKTOP/1 USD - Graduate School/MSRE/"
    "Agent Design Course/AI_Model_Intelligence_DB/aa_deep.db")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) tec-model-launchpad/1.0"
NOW = datetime.now(timezone.utc)

TASK_CATEGORY = {
    "text-generation": "llm", "text2text-generation": "llm",
    "image-text-to-text": "vlm", "any-to-any": "vlm",
    "text-to-image": "image", "image-to-image": "image",
    "unconditional-image-generation": "image",
    "text-to-video": "video", "image-to-video": "video", "video-to-video": "video",
    "text-to-3d": "3d", "image-to-3d": "3d",
    "automatic-speech-recognition": "audio", "text-to-speech": "audio",
    "text-to-audio": "audio", "audio-to-audio": "audio",
    "object-detection": "vision", "image-segmentation": "vision",
    "depth-estimation": "vision", "image-classification": "vision",
    "mask-generation": "vision", "keypoint-detection": "vision",
    "zero-shot-object-detection": "vision", "video-classification": "vision",
    "image-feature-extraction": "vision",
    "feature-extraction": "embedding", "sentence-similarity": "embedding",
    "text-ranking": "embedding",
    "image-to-text": "ocr", "visual-question-answering": "ocr",
    "document-question-answering": "ocr", "table-question-answering": "ocr",
    "text-classification": "classifier",
}

CAT_LABEL = {
    "llm": "LLM", "vlm": "Vision-Language", "image": "Image Generation",
    "video": "Video Generation", "3d": "3D / Asset", "audio": "Audio & Speech",
    "vision": "Computer Vision", "embedding": "Embedding & Rerank",
    "ocr": "OCR & Documents", "classifier": "Classifier",
}

# runtime per category: name, port, health path, bootstrap template
RUNTIME = {
    "llm": ("vLLM (OpenAI-compatible)", 8000, "/v1/models",
            "pip install -q vllm && nohup vllm serve {repo} --port 8000 "
            "--max-model-len {ctx} --gpu-memory-utilization 0.90 {extra} > serve.log 2>&1 &"),
    "vlm": ("vLLM (OpenAI-compatible)", 8000, "/v1/models",
            "pip install -q vllm && nohup vllm serve {repo} --port 8000 "
            "--max-model-len {ctx} --gpu-memory-utilization 0.90 {extra} > serve.log 2>&1 &"),
    "embedding": ("TEI / sentence-transformers", 8080, "/health",
                  "pip install -q sentence-transformers fastapi uvicorn"),
    "image": ("ComfyUI", 8188, "/system_stats",
              "git clone -q https://github.com/comfyanonymous/ComfyUI /root/ComfyUI && "
              "pip install -q -r /root/ComfyUI/requirements.txt && "
              "nohup python /root/ComfyUI/main.py --listen 0.0.0.0 --port 8188 {lowvram} > comfy.log 2>&1 &"),
    "video": ("ComfyUI", 8188, "/system_stats",
              "git clone -q https://github.com/comfyanonymous/ComfyUI /root/ComfyUI && "
              "pip install -q -r /root/ComfyUI/requirements.txt && "
              "nohup python /root/ComfyUI/main.py --listen 0.0.0.0 --port 8188 {lowvram} > comfy.log 2>&1 &"),
    "3d": ("ComfyUI / python", 8188, "/system_stats",
           "git clone -q https://github.com/comfyanonymous/ComfyUI /root/ComfyUI && "
           "pip install -q -r /root/ComfyUI/requirements.txt && "
           "nohup python /root/ComfyUI/main.py --listen 0.0.0.0 --port 8188 {lowvram} > comfy.log 2>&1 &"),
    "audio": ("faster-whisper / python", 8000, "/health",
              "pip install -q faster-whisper fastapi uvicorn"),
    "vision": ("Ultralytics / transformers", 8000, "/health",
               "pip install -q ultralytics transformers timm fastapi uvicorn"),
    "ocr": ("transformers / docling", 8000, "/health",
            "pip install -q transformers docling fastapi uvicorn"),
    "classifier": ("transformers", 8000, "/health", "pip install -q transformers fastapi uvicorn"),
}

FAMILY_HINTS = {
    # (regex on repo id) -> (params_b, notes)
    r"stable-diffusion-xl|sdxl": (3.5, "UNet 2.6B + dual text encoders"),
    r"stable-diffusion-v1-5|stable-diffusion-1": (1.0, "UNet 860M"),
    r"stable-diffusion-3": (8.0, "MMDiT + T5-XXL"),
    r"flux\.1": (12.0, "12B rectified-flow transformer"),
    r"flux-1": (12.0, "12B rectified-flow transformer"),
    r"flux\.2|flux-2": (12.0, "FLUX.2 family"),
    r"qwen-image": (20.0, "Qwen-Image MMDiT ~20B"),
    r"ltx-2\.5|ltx-2-5": (22.0, "LTX-2.5 22B transformer"),
    r"ltx-2\b|ltx-2-": (19.0, "LTX-2 ~19B"),
    r"ltx-video": (2.0, "LTX-Video 2B"),
    r"wan2\.1-14b|wan2\.2-a14b|wan2\.2-i2v-a14b": (28.0, "dual 14B experts"),
    r"wan2\.2-ti2v-5b|wan2\.1-1\.3b": (5.0, "Wan 5B / 1.3B"),
    r"hunyuanvideo": (13.0, "13B video DiT"),
    r"cogvideox": (5.0, "5B video DiT"),
    r"mochi": (10.0, "10B video DiT"),
    r"trellis\.2": (4.0, "TRELLIS.2 4B"),
    r"trellis": (1.2, "SLAT 1.2B"),
    r"hunyuan3d": (3.0, "DiT 3B shape + paint"),
    r"triposr": (0.9, "0.9B image-to-3D"),
    r"instantmesh": (1.4, "1.4B"),
    r"stable-fast-3d": (1.0, "1B"),
    r"kokoro": (0.082, "82M TTS"),
    r"xtts": (0.47, "470M TTS"),
    r"whisper-large-v3": (1.55, "1.55B ASR"),
    r"whisper-medium": (0.769, "769M ASR"),
    r"whisper-small": (0.244, "244M ASR"),
    r"whisper-base": (0.074, "74M ASR"),
    r"sam2|sam-2": (0.9, "SAM 2"),
    r"sam-vit|segment-anything": (0.6, "ViT-H 636M"),
    r"depth-anything": (0.34, "ViT-S/B/L depth"),
    r"yolo": (0.05, "Ultralytics YOLO"),
    r"bge-m3": (0.57, "568M embedding"),
    r"qwen3-embedding-0\.6b": (0.6, "0.6B embedding"),
    r"qwen3-embedding-4b": (4.0, "4B embedding"),
    r"qwen3-embedding-8b": (8.0, "8B embedding"),
}

EXCLUDE_TOKENS = (
    "gguf", "awq", "gptq", "exl2", "mlx", "onnx", "openvino", "tensorrt", "coreml",
    "int4", "int8", "4bit", "8bit", "bnb", "quantized", "abliterated", "uncensored",
    "nsfw", "pruned", "fp8", "w4a16", "gptqmodel", "nvfp4", "mxfp4", "strata",
    "turboquant", "w4a8",
)
# first-party FP8 repos worth keeping (created by the model owner, reduces VRAM)
FP8_OK = ("Qwen/Qwen3.8-27B-FP8",)

CATEGORY_QUOTA = {
    "llm": 30, "vlm": 14, "image": 22, "video": 16, "3d": 10, "audio": 16,
    "vision": 12, "embedding": 8, "ocr": 6, "classifier": 3,
}


def log(*a):
    print(*a, flush=True)


def load_pool():
    pool = {}
    trender = {}
    for fn in os.listdir(RAW):
        if not fn.endswith(".json") or fn == "_meta.json":
            continue
        board = fn[:-5]
        try:
            rows = json.load(open(os.path.join(RAW, fn), encoding="utf-8"))
        except Exception:
            continue
        for rank, m in enumerate(rows):
            if not isinstance(m, dict) or "id" not in m:
                continue
            e = pool.setdefault(m["id"], {"m": m, "boards": [], "best_rank": 10**9})
            e["boards"].append(board)
            e["best_rank"] = min(e["best_rank"], rank)
            if board == "_global_trending":
                trender[m["id"]] = {"rank": rank + 1, "score": m.get("trendingScore")}
            # keep the richest record (safetensors present, most likes)
            if (m.get("safetensors") or {}).get("total") and not (e["m"].get("safetensors") or {}).get("total"):
                e["m"] = m
    return pool, trender


def is_derivative(repo):
    low = repo.lower()
    return any(t in low for t in EXCLUDE_TOKENS) and repo not in FP8_OK


def family_key(repo):
    """Coarse family key for dedupe: model name minus quant/variant suffixes (author-free)."""
    author, _, name = repo.partition("/")
    n = name.lower()
    n = re.sub(r"-(gguf|awq|gptq|exl2|mlx|onnx|openvino|tensorrt|coreml|fp8|int4|int8|"
               r"4bit|8bit|bnb|quantized|pruned|uncensored|abliterated|diffusers|"
               r"nvfp4|mxfp4|strata|text-encoder|vae|encoder|turbo|distilled)$", "", n)
    n = re.sub(r"(instruct|chat|it|base|preview|dev)$", "", n).strip("-_. ")
    return n


def params_from_repo(repo, meta):
    st = meta.get("safetensors") or {}
    if st.get("total"):
        return st["total"] / 1e9, "safetensors header"
    low = repo.lower()
    for pat, (p, note) in FAMILY_HINTS.items():
        if re.search(pat, low):
            return p, note
    # name tokens: 35b, 7b, a3b (active), 1.7b
    m = re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)\s*b(?![a-z0-9])", low)
    if m:
        vals = sorted({float(x) for x in m}, reverse=True)
        return vals[0], "name token"
    return None, None


def hf_detail(repo):
    os.makedirs(DETAIL, exist_ok=True)
    safe = repo.replace("/", "__") + ".json"
    path = os.path.join(DETAIL, safe)
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            pass
    url = f"https://huggingface.co/api/models/{repo}?blobs=true"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                d = json.loads(r.read().decode())
            json.dump(d, open(path, "w", encoding="utf-8"))
            return d
        except Exception as e:
            if attempt == 2:
                return {}
            time.sleep(2 * (attempt + 1))


WEIGHT_EXT = (".safetensors", ".gguf", ".ckpt", ".bin", ".pth", ".onnx")


def repo_weight_gb(detail):
    """Largest weight file + a 25% allowance for encoders/VAE where multi-component."""
    files = []
    for s in (detail.get("siblings") or []):
        fn = s.get("rfilename", "")
        sz = s.get("size") or 0
        if any(fn.endswith(e) for e in WEIGHT_EXT) and sz > 10 * 1024 * 1024:
            files.append((sz, fn))
    if not files:
        return None, []
    files.sort(reverse=True)
    top = files[0][0] / 1e9
    # count distinct weight components (dirs) to add support weights
    dirs = {f[1].split("/")[0] for f in files if "/" in f[1]}
    support = 0.0
    if len(dirs) > 1:
        support = min(12.0, sum(f[0] for f in files[1:] if f[1].split("/")[0] != files[0][1].split("/")[0] and not f[1].endswith(".bin")) / 1e9 * 0.35)
    return top + support, [f[1] for f in files[:4]]


def aa_index():
    if not os.path.exists(AA_DB):
        log("WARN: AA db missing")
        return []
    con = sqlite3.connect(AA_DB)
    con.row_factory = sqlite3.Row
    rows = con.execute("""
        select slug,name,creator,intelligence_index,coding_index,math_index,agentic_index,
               parameters_billions,context_window,license_name,release_date
        from variants
        where is_open_weights=1 and intelligence_index is not null and instr(slug,'__')=0
    """).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        nm = re.sub(r"\((max|high|low|medium|xhigh|non-reasoning|reasoning)\)", "", d["name"], flags=re.I)
        d["norm"] = re.sub(r"[^a-z0-9]+", "", nm.lower())
        out.append(d)
    return out


def slug_forms(repo):
    """Plausible Artificial Analysis slugs for an HF repo id."""
    name = repo.split("/")[-1].lower()
    name = re.sub(r"-(gguf|awq|gptq|exl2|mlx|fp8|int4|int8|bnb|quantized)$", "", name)
    name = re.sub(r"-(instruct|chat|it|base|preview|think|reasoning)$", "", name)
    dotted = re.sub(r"[_.]+", "-", name)
    return {dotted, dotted.replace(".", "-"), re.sub(r"[^a-z0-9]+", "", name)}


def aa_match(repo, params_b, aa):
    if not aa:
        return None
    forms = slug_forms(repo)
    norm_forms = {re.sub(r"[^a-z0-9]+", "", f) for f in forms}
    best = None
    for r in aa:
        slug = r["slug"]
        n = r["norm"]
        hit = 0.0
        for f in forms:
            if slug == f:
                hit = 3.0
            elif slug.startswith(f + "-") or f.startswith(slug + "-"):
                hit = max(hit, 2.0)
        for nf in norm_forms:
            if len(nf) >= 5 and (nf == n or (nf in n and len(n) - len(nf) <= 8)):
                hit = max(hit, 1.6)
        if not hit:
            continue
        p = r["parameters_billions"]
        if params_b and p:
            ratio = abs(p - params_b) / max(p, params_b)
            if ratio > 0.25:
                continue
            hit += 0.8 * (1 - ratio)
        if best is None or hit > best[0]:
            best = (hit, r)
    if best and best[0] >= 1.6:
        return best[1]
    return None


def cohort_fit(params_b, category, ctx=16384):
    """Return fit dict: vram needed per precision, recommended tier, cohorts list."""
    if not params_b:
        return None
    overhead = {"llm": 3.0 + min(6.0, ctx / 8192 * 1.2), "vlm": 4.0, "image": 5.0,
                "video": 7.0, "3d": 6.0, "audio": 1.5, "vision": 2.0, "embedding": 1.5,
                "ocr": 3.0, "classifier": 1.0}.get(category, 3.0)
    plans = {
        "bf16": round(params_b * 2.0 + overhead, 1),
        "fp8": round(params_b * 1.1 + overhead, 1),
        "q4": round(params_b * 0.62 + overhead, 1),
    }
    cohorts = [4, 6, 8, 12, 16, 24, 32]
    fits = {}
    tight = {}
    for q, gb in plans.items():
        fits[q] = next((c for c in cohorts if gb <= c * 0.90), None)
        tight[q] = next((c for c in cohorts if gb <= c * 1.02), None)
    rec = None
    for q in ("bf16", "q4"):
        if fits[q]:
            rec = q
    if not rec:
        return {"plans": plans, "fits": fits, "tight": tight, "recommended": None,
                "tier": "multi-node", "min_vram": None, "cohorts": []}
    min_vram = fits[rec]
    return {
        "plans": plans, "fits": fits, "tight": tight, "recommended": rec,
        "tier": f"{min_vram}GB",
        "min_vram": min_vram,
        "cohorts": [c for c in cohorts if c >= min_vram],
    }


def use_cases(repo, cat, tags, pipeline):
    low = (repo + " " + " ".join(tags)).lower()
    out = set()
    rules = [
        (("coder", "code", "starcoder", "devstral"), "code generation"),
        (("reason", "think", r"r1\b", "qwq"), "reasoning"),
        (("math",), "math"),
        (("sql",), "text-to-SQL"),
        (("embedding", "bge", "e5-", "gist"), "retrieval / RAG"),
        (("rerank", "ranker"), "reranking"),
        (("whisper", "asr", "parakeet", "wav2vec", "transcrib"), "speech-to-text"),
        (("tts", "voice", "kokoro", "xtts", "chatterbox", "voxcpm"), "text-to-speech"),
        (("music", "ace-step", "musicgen", "audio-gen"), "music generation"),
        (("yolo", "detect", "grounding"), "object detection"),
        (("sam", "segment"), "segmentation"),
        (("depth",), "depth / 3D prep"),
        (("ocr", "docling", "paddle", "olmocr", "dots"), "document OCR"),
        (("flux", "qwen-image", "sdxl", "stable-diffusion", "krea", "minimax-h3-image"), "text-to-image"),
        (("inpaint", "edit", "kontext", "controlnet", "img2img"), "image editing"),
        (("upscal", "esrgan", "super-resolution"), "upscaling"),
        (("video", "wan", "ltx", "mochi", "cogvideo", "hunyuanvideo"), "video generation"),
        (("3d", "trellis", "shape", "mesh", "tripo", "hunyuan3d"), "3D asset generation"),
        (("vision", "vl", "llava", "internvl", "qwen2.5-vl", "qwen3-vl", "gemma-4"), "vision understanding"),
        (("avatar", "vrm", "metaverse"), "avatars / VR"),
    ]
    for keys, label in rules:
        if any(re.search(k, low) for k in keys):
            out.add(label)
    if cat == "llm" and not out:
        out.add("chat / assistant")
    if cat == "vlm":
        out.add("vision understanding")
    if cat == "embedding":
        out.add("retrieval / RAG")
    if cat == "ocr":
        out.add("document OCR")
    if cat == "classifier":
        out.add("classification")
    return sorted(out)[:4]


def io_types(cat, pipeline):
    m = {
        "llm": (["text"], ["text"]), "vlm": (["text", "image"], ["text"]),
        "image": (["text", "image"], ["image"]), "video": (["text", "image"], ["video"]),
        "3d": (["image", "text"], ["3d"]), "audio": (["audio", "text"], ["text", "audio"]),
        "vision": (["image", "video"], ["image", "json"]),
        "embedding": (["text"], ["embedding"]), "ocr": (["image"], ["text"]),
        "classifier": (["text", "image"], ["json"]),
    }
    return m.get(cat, (["text"], ["text"]))


def resolve_license(meta):
    tags = meta.get("tags") or []
    for t in tags:
        if t.startswith("license:"):
            return t.split(":", 1)[1]
    cd = meta.get("cardData") or {}
    lic = cd.get("license")
    return lic[0] if isinstance(lic, list) else (lic or "other")


def main():
    pool, trender = load_pool()
    log(f"pool repos: {len(pool)}")
    live = json.load(open(os.path.join(DATA_DIR, "gpu_resources.json"), encoding="utf-8"))
    resources = live["resources"]

    # candidate filter
    # A repo whose normalized name extends a better-liked repo's name is a derivative
    # (quant, merge, finetune, "unbound", size-suffixed repack). HF's own 400k-repo
    # long tail is mostly these; they are not launch targets.
    base_names = []
    derivative = set()
    for rid in sorted(pool, key=lambda r: ((pool[r]["m"].get("likes") or 0),
                                           (pool[r]["m"].get("downloads") or 0)), reverse=True):
        nm = family_key(rid)
        if any(nm == b or nm.startswith(b + "-") or nm.startswith(b + ".") for b in base_names):
            derivative.add(rid)
        else:
            base_names.append(nm)
    log(f"derivatives filtered: {len(derivative)}")

    cands = []
    for rid, e in pool.items():
        m = e["m"]
        task = m.get("pipeline_tag")
        if task not in TASK_CATEGORY:
            continue
        if is_derivative(rid) or rid in derivative:
            continue
        dl = m.get("downloads") or 0
        lk = m.get("likes") or 0
        trend = trender.get(rid)
        if dl < 150_000 and lk < 120 and not (trend and trend["rank"] <= 250):
            continue
        cands.append((rid, e, task, dl, lk, trend))
    log(f"after filter: {len(cands)}")

    # dedupe by family, prefer canonical creator repo / most likes
    groups = {}
    for rid, e, task, dl, lk, trend in cands:
        p, _ = params_from_repo(rid, e["m"])
        key = (family_key(rid), round(p, 1) if p else None)
        prev = groups.get(key)
        score = lk + (dl / 1e6) + (trend["rank"] <= 100 if trend else 0) * 50
        if prev is None or score > prev[0]:
            groups[key] = (score, (rid, e, task, dl, lk, trend))
    log(f"after family dedupe: {len(groups)}")

    rows = [v[1] for v in groups.values()]
    # rank candidates within category by adoption, then cut to quota
    by_cat = {}
    for row in rows:
        cat = TASK_CATEGORY[row[2]]
        by_cat.setdefault(cat, []).append(row)

    chosen = []
    for cat, items in by_cat.items():
        def cand_score(r):
            tr = trender.get(r[0]) or {}
            rank = tr.get("rank")
            import math
            return (20 * math.log10(r[3] + 1) + 35 * math.log10(r[4] + 1)
                    + (max(0, 150 - rank) * 2 if rank else 0))
        items.sort(key=cand_score, reverse=True)
        quota = CATEGORY_QUOTA.get(cat, 10)
        chosen.extend(items[:quota])
    log("by category (candidates -> chosen): " +
        ", ".join(f"{c}:{len(by_cat.get(c, []))}->{min(len(by_cat.get(c, [])), CATEGORY_QUOTA.get(c, 10))}" for c in CATEGORY_QUOTA))
    log(f"chosen: {len(chosen)}")

    aa = aa_index()
    log(f"AA open-weight rows: {len(aa)}")

    # download counts percentile for popularity scoring (within chosen pool)
    dls = sorted([c[3] for c in chosen])
    lks = sorted([c[4] for c in chosen])

    def pct(arr, v):
        if not arr:
            return 0
        lo, hi = 0, len(arr) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if arr[mid] < v:
                lo = mid + 1
            else:
                hi = mid
        return lo / max(1, len(arr) - 1)

    models = []
    for rid, e, task, dl, lk, trend in chosen:
        m = e["m"]
        cat = TASK_CATEGORY[task]
        detail = hf_detail(rid)
        wgb, wfiles = repo_weight_gb(detail)
        params_b, pnote = params_from_repo(rid, m)
        if not params_b and wgb:
            params_b, pnote = round(wgb / 2.0, 2), "estimated from weight file size (bf16)"
        if not params_b:
            params_b, pnote = 0.3, "assumed small (<1GB)"
        lic = resolve_license({**m, **(detail or {})})
        ctx = 16384
        fit = cohort_fit(params_b, cat, ctx)
        if not fit or fit["recommended"] is None:
            log(f"  skip (does not fit 32GB): {rid} params={params_b}")
            continue
        io_in, io_out = io_types(cat, task)
        aa_row = aa_match(rid, params_b, aa) if cat in ("llm", "vlm") else None
        is_llmish = cat in ("llm", "vlm")
        if aa_row and aa_row["intelligence_index"] is not None:
            cap_score = max(0.0, min(100.0, aa_row["intelligence_index"] / 46.6 * 100))
            cap_src = f"AA Intelligence Index {aa_row['intelligence_index']:.1f} (top open weight = 46.6)"
            cap_kind = "measured"
            cap_note = None
            aa_slug = aa_row["slug"]
        elif is_llmish:
            # not benchmarked in AA: size-class estimate, deliberately capped below measured scores
            cap_score = round(min(42.0, 8.0 + 9.0 * (params_b ** 0.5)), 1)
            cap_src = "size-class estimate (model absent from AA index)"
            cap_kind = "estimated"
            cap_note = "No AA row; score derived from parameter count only."
            aa_slug = None
        else:
            # modelled capability proxy: adoption 50%, recency 30%, size class 20%
            adopted = 0.5 * pct(dls, dl) + 0.5 * pct(lks, lk)
            try:
                created = datetime.fromisoformat((m.get("createdAt") or "").replace("Z", "+00:00"))
                age_days = max(0, (NOW - created).days)
            except Exception:
                age_days = 900
            recency = max(0.0, min(1.0, 1.0 - age_days / 540.0))
            sizef = max(0.0, min(1.0, (params_b or 1) / 30.0))
            cap_score = round(20 + 55 * (0.5 * adopted + 0.3 * recency + 0.2 * sizef), 1)
            cap_src = "modelled proxy (adoption 50% / recency 30% / size 20%)"
            cap_kind = "modelled"
            cap_note = "No public head-to-head benchmark for this task; score is a stated proxy."
            aa_slug = None

        tscore = 0.0
        if trend:
            tscore = max(15.0, 100.0 - (trend["rank"] - 1) * 0.22)
        # per-task trending placement as a second signal
        task_trend_boards = [b for b in e["boards"] if b.endswith("__trending")]
        if task_trend_boards:
            tscore = max(tscore, 70.0)
        pop = 100 * (0.65 * pct(dls, dl) + 0.35 * pct(lks, lk))
        # live availability for the model's tier
        minv = fit["min_vram"]
        avail = [r for r in resources if (r.get("gpu_memory_mb") or 0) / 1024 >= (minv or 999) - 0.6]
        nodes = len(avail)
        prices = sorted(float(r["price_per_hour_usd"]) for r in avail if r.get("price_per_hour_usd"))
        price_med = statistics.median(prices) if prices else None
        deployability = min(100.0, (nodes / 12.0) * 100) if fit["min_vram"] else 0.0
        w_cap = {"measured": 0.38, "estimated": 0.30, "modelled": 0.28}[cap_kind]
        composite = round(w_cap * cap_score + 0.27 * tscore + (0.20 + (0.38 - w_cap)) * pop
                          + 0.15 * deployability, 1)

        rt_name, port, health, boot = RUNTIME[cat]
        extra = ""
        if fit["recommended"] == "q4" and cat in ("llm", "vlm"):
            extra = "--quantization bitsandbytes"
        elif fit["recommended"] == "q4" and cat in ("image", "video", "3d"):
            extra = ""
        lowvram = "--lowvram" if (fit["min_vram"] or 99) <= 12 else ""
        bootstrap = boot.format(repo=rid, ctx=ctx, extra=extra, lowvram=lowvram)
        if cat in ("image", "video", "3d"):
            bootstrap += (f"\n# weights: hf download {rid} --local-dir /root/models/{rid.split('/')[-1]}"
                          "  (add that path to ComfyUI extra_model_paths.yaml)")

        rec = {
            "id": rid,
            "name": rid.split("/")[-1],
            "author": rid.split("/")[0],
            "category": cat,
            "category_label": CAT_LABEL[cat],
            "pipeline_tag": task,
            "use_cases": use_cases(rid, cat, m.get("tags") or [], task),
            "input_types": io_in,
            "output_types": io_out,
            "license": lic,
            "gated": bool(m.get("gated")),
            "downloads": dl,
            "likes": lk,
            "trending_rank": trend["rank"] if trend else None,
            "created_at": (m.get("createdAt") or "")[:10],
            "params_b": round(params_b, 2) if params_b else None,
            "params_note": pnote,
            "weights_gb": round(wgb, 1) if wgb else None,
            "weight_files": wfiles,
            "context": ctx if cat in ("llm", "vlm") else None,
            "fit": fit,
            "availability": {
                "nodes": nodes,
                "price_min": round(min(prices), 3) if prices else None,
                "price_median": round(price_med, 3) if price_med else None,
                "tier": fit["tier"],
            },
            "capability": {"score": round(cap_score, 1), "source": cap_src, "kind": cap_kind,
                           "note": cap_note, "aa_slug": aa_slug,
                           "coding": round(aa_row["coding_index"], 1) if aa_row and aa_row["coding_index"] else None,
                           "math": round(aa_row["math_index"], 1) if aa_row and aa_row["math_index"] else None},
            "scores": {"trending": round(tscore, 1), "popularity": round(pop, 1),
                       "capability": round(cap_score, 1), "deployability": round(deployability, 1),
                       "composite": composite},
            "runtime": {"name": rt_name, "port": port, "health": health,
                        "bootstrap": bootstrap,
                        "image": "thetalabsorg/pytorch_cuda_with_ssh:v0.0.2",
                        "image_blackwell": "thetalabsofficial/pytorch_cuda_with_ssh:blackwell-1.0"},
            "links": {"hf": f"https://huggingface.co/{rid}",
                      "papers": [t.split(":", 1)[1] for t in (m.get("tags") or []) if t.startswith("arxiv:")][:2]},
        }
        models.append(rec)

    # category-relative capability percentile, then launch score.
    # Rationale: measured AA indices and media proxies are not the same yardstick, so
    # capability only ever competes inside its own category. Cross-category ranking then
    # compares "is this the best of its kind" rather than "is this a benchmarked LLM".
    cat_caps = {}
    for r in models:
        cat_caps.setdefault(r["category"], []).append(r["capability"]["score"])
    for r in models:
        peers = sorted(cat_caps[r["category"]])
        s = r["capability"]["score"]
        below = sum(1 for x in peers if x < s)
        p = below / max(1, len(peers) - 1)
        r["scores"]["capability_pct"] = round(100 * p, 1)
        w_cap = {"measured": 0.40, "estimated": 0.22, "modelled": 0.18}[r["capability"]["kind"]]
        r["scores"]["launch"] = round(
            w_cap * r["scores"]["capability_pct"]
            + 0.30 * r["scores"]["trending"]
            + (0.18 + (0.30 - w_cap)) * r["scores"]["popularity"]
            + 0.12 * r["scores"]["deployability"], 1)

    models.sort(key=lambda r: r["scores"]["launch"], reverse=True)
    for r in models:
        r["rank"] = models.index(r) + 1
    # category ranks
    catrank = {}
    for r in models:
        catrank[r["category"]] = catrank.get(r["category"], 0) + 1
        r["category_rank"] = catrank[r["category"]]

    # live cohort summary
    cohorts = {}
    for r in resources:
        v = round((r.get("gpu_memory_mb") or 0) / 1024)
        c = cohorts.setdefault(v, {"vram": v, "nodes": 0, "min": 9e9, "max": 0, "models": 0})
        c["nodes"] += 1
        p = float(r.get("price_per_hour_usd") or 0)
        if p:
            c["min"] = min(c["min"], p); c["max"] = max(c["max"], p)
    for c in cohorts.values():
        c["models"] = sum(1 for m in models if m["fit"]["min_vram"] and m["fit"]["min_vram"] <= c["vram"])

    doc = {
        "generated_at": NOW.isoformat(),
        "sources": {
            "huggingface": "huggingface.co/api/models (boards + blobs), fetched " +
                            json.load(open(os.path.join(RAW, "_meta.json"), encoding="utf-8"))["fetched_at"],
            "tec_supply": live["generated_at"],
            "capability": "Artificial Analysis Intelligence Index (aa_deep.db, open-weight rows)",
        },
        "counts": {
            "models": len(models),
            "with_measured_capability": sum(1 for m in models if m["capability"]["kind"] == "measured"),
            "live_nodes": len(resources),
            "live_gpus": sum(int(r.get("gpu_count_total") or 1) for r in resources),
        },
        "cohorts": cohorts,
        "models": models,
    }
    # curated models the HF boards never surface (see scripts/curated_models.json)
    try:
        import merge_curated
        doc, added = merge_curated.merge(doc, resources, NOW)
        log(f"curated merged: {len(added)}")
    except Exception as e:
        log(f"curated merge skipped: {e}")
    # brief description + full HF statistics per model (scripts/hf_card.py, cached)
    try:
        import hf_card
        res = hf_card.enrich_doc(doc, log=log)
        log(f"hf cards: {res}")
    except Exception as e:
        log(f"hf cards skipped: {e}")
    json.dump(doc, open(OUT, "w", encoding="utf-8"), indent=1)
    log(f"wrote {OUT} models={len(doc['models'])} measured_cap={doc['counts']['with_measured_capability']}")
    for m in models[:15]:
        log(f"  #{m['rank']:3d} {m['name'][:36]:36s} {m['category']:9s} cap={m['capability']['score']:5.1f}"
            f"({m['capability']['kind'][:8]}) trend={m['scores']['trending']:5.1f} "
            f"nodes={m['availability']['nodes']:3d} tier={m['fit']['tier']}")


if __name__ == "__main__":
    main()

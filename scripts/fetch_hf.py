#!/usr/bin/env python3
"""Harvest a Hugging Face candidate pool for the TEC Model Launchpad.

Pulls, per task category, the most-downloaded and most-trending open-weight repos,
plus the global trending board. Raw JSON is cached under data/hf_raw/ so every
later rebuild is reproducible without re-hitting the HF API.

Run:  python scripts/fetch_hf.py
"""
import json, os, sys, time, urllib.parse, urllib.request, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(os.environ.get("TEC_LAUNCHPAD_DATA") or os.path.join(ROOT, "data"), "hf_raw")
API = "https://huggingface.co/api/models"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) tec-model-launchpad/1.0"

TASKS = [
    "text-generation", "image-text-to-text", "text2text-generation", "any-to-any",
    "text-to-image", "image-to-image", "unconditional-image-generation",
    "text-to-video", "image-to-video", "video-to-video",
    "text-to-3d", "image-to-3d",
    "automatic-speech-recognition", "text-to-speech", "text-to-audio", "audio-to-audio",
    "object-detection", "image-segmentation", "depth-estimation", "image-classification",
    "mask-generation", "keypoint-detection", "zero-shot-object-detection",
    "image-feature-extraction", "feature-extraction", "sentence-similarity", "text-ranking",
    "image-to-text", "visual-question-answering", "document-question-answering",
    "table-question-answering", "video-classification", "text-classification",
]


def fetch(params, tag):
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode())
            with open(os.path.join(RAW, f"{tag}.json"), "w", encoding="utf-8") as f:
                json.dump(data, f)
            print(f"{tag:52s} {len(data):4d}")
            return data
        except Exception as e:
            print(f"{tag} attempt {attempt+1} failed: {type(e).__name__} {e}")
            time.sleep(3 * (attempt + 1))
    return []


def main():
    os.makedirs(RAW, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    boards = {}
    boards["_global_trending"] = fetch(
        {"sort": "trendingScore", "direction": -1, "limit": 400, "full": "true"}, "_global_trending")
    boards["_global_downloads"] = fetch(
        {"sort": "downloads", "direction": -1, "limit": 400, "full": "true"}, "_global_downloads")
    for t in TASKS:
        key = t.replace("/", "_")
        boards[f"{t}|downloads"] = fetch(
            {"filter": t, "sort": "downloads", "direction": -1, "limit": 120, "full": "true"},
            f"{key}__downloads")
        boards[f"{t}|trending"] = fetch(
            {"filter": t, "sort": "trendingScore", "direction": -1, "limit": 60, "full": "true"},
            f"{key}__trending")
    meta = {"fetched_at": stamp, "boards": {k: len(v) for k, v in boards.items()}}
    with open(os.path.join(RAW, "_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    print("fetched_at", stamp, "boards", len(boards))


if __name__ == "__main__":
    main()

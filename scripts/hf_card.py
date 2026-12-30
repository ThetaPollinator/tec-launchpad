#!/usr/bin/env python3
"""Hugging Face card extras for the launchpad catalog: one brief description and the
full public statistics per model.

    description   first prose paragraph of the model card README, <= 280 chars, markup stripped
    stats         downloads (last 30 days), likes, HF trending score and board rank,
                  created, last modified, pipeline tag, library, license, gated,
                  tags, safetensors parameter total, repo storage, file count, Spaces using it

Both are cached per repo under <data>/hf_card/, so a catalog rebuild does not re-hit
huggingface.co: statistics refresh when older than STATS_TTL_HOURS (or refresh=True),
the README is fetched once (model cards rarely change their opening paragraph).

    python scripts/hf_card.py                # enrich models.json in the data dir
    python scripts/hf_card.py --refresh      # re-fetch every model's statistics
"""
from __future__ import annotations

import datetime
import html
import json
import os
import re
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("TEC_LAUNCHPAD_DATA") or os.path.join(ROOT, "data")
CARD_DIR = os.path.join(DATA_DIR, "hf_card")
RAW_DIR = os.path.join(DATA_DIR, "hf_raw")
UA = "Mozilla/5.0 (Windows NT 11.0; Win64; x64) tec-model-launchpad/1.0"
API = "https://huggingface.co/api/models/"
RAW = "https://huggingface.co/"
STATS_TTL_HOURS = 6
DESC_LIMIT = 280
MAX_TAGS = 14
_SKIP_TAG_PREFIX = ("region:", "base_model:", "license:", "arxiv:", "dataset:", "doi:", "autotrain")


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)
    os.replace(tmp, path)


def _http(url, timeout=30):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if attempt == 2:
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def _cache_path(repo):
    return os.path.join(CARD_DIR, repo.replace("/", "__") + ".json")


# ----------------------------------------------------------------- description
_FRONT = re.compile(r"^\s*---\s*\n.*?\n---\s*\n", re.S)
_FENCE = re.compile(r"```.*?```", re.S)
_IMG = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_HTML = re.compile(r"<[^>]+>")
_BADGE = re.compile(r"(badge|shields\.io|img\.shields|visitor)", re.I)


_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")
_LABEL = re.compile(r"^\s*[A-Z][A-Za-z0-9 .&/-]{1,24}:\s")
_FM = re.compile(r"^\s*---\s*\n(.*?)\n---\s*\n", re.S)


def _frontmatter(text: str) -> dict:
    """Minimal YAML frontmatter reader: `key: value` and `key:` followed by `- item` lines."""
    m = _FM.match(text.replace("\r\n", "\n"))
    if not m:
        return {}
    fm, key = {}, None
    for line in m.group(1).split("\n"):
        mm = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if mm:
            key, val = mm.group(1), mm.group(2).strip()
            fm[key] = val if val else []
            continue
        mm2 = re.match(r"^\s*-\s*(.+?)\s*$", line)
        if mm2 and key and isinstance(fm.get(key), list):
            fm[key].append(mm2.group(1).strip("'\""))
    return fm


def _clean_line(raw: str) -> str:
    s = html.unescape(raw).replace("\xa0", " ")
    s = _EMOJI.sub("", s)
    s = _LINK.sub(r"\1", s)
    s = s.replace("**", "").replace("__", "").replace("`", "").replace("~~", "")
    # drop leading "License: x | Authors: y |" style metadata before anything else
    s = re.sub(r"^(?:Authors?|License|Model|Paper|Code|Blog|Report|Links?|Dataset):\s*[^|]{0,60}\|\s*", "", s, flags=re.I)
    s = re.sub(r"^Authors?:\s*(?:[A-Z][\w&./-]*\s+){1,3}", "", s)
    if s.count("|") >= 2:
        # navigation / link bars and metadata rows ("License: x | Authors: y"): keep only prose segments
        segs = []
        for seg in s.split("|"):
            seg = seg.strip()
            if not seg or (len(seg) < 60 and _LABEL.match(seg)):
                continue
            segs.append(seg)
        s = " ".join(segs) if segs else ""
        s = re.sub(r"^Authors?:\s*(?:[A-Z][\w&./-]*\s+){1,3}", "", s)
    return re.sub(r"\s+", " ", s).strip()


def describe(readme: str, limit: int = DESC_LIMIT) -> str:
    """First prose paragraph of a model card, stripped of frontmatter, badges, HTML, markdown."""
    if not readme:
        return ""
    text = readme.replace("\r\n", "\n")
    text = _FRONT.sub("", text, count=1)
    text = _FENCE.sub("", text)
    text = _IMG.sub("", text)
    text = _HTML.sub("", text)
    para = []
    for line in text.split("\n"):
        raw_s = line.strip()
        if not raw_s:
            if para and len(" ".join(para)) > 60:
                break
            continue
        if _BADGE.search(raw_s) and len(raw_s) < 160:
            continue
        if raw_s.startswith(("#", "|", ">", "---", "===", ":", "</")) or re.match(r"^[-*+]\s", raw_s) \
                or re.match(r"^\d+\.\s", raw_s):
            if para and len(" ".join(para)) > 60:
                break
            continue
        if raw_s.count("|") >= 2 and ". " not in raw_s:
            continue                     # link bar / metadata row
        s = _clean_line(raw_s)
        # a line of only link labels ("Hugging Face ModelScope GitHub") is navigation, not prose
        if len(s.split()) < 4 or ("." not in s and "," not in s and len(s.split()) < 8):
            continue
        para.append(s)
        if sum(len(x) for x in para) > limit * 1.4:
            break
    out = " ".join(para).strip()
    if not out:
        return ""
    bases = _frontmatter(readme).get("base_model") or []
    if isinstance(bases, str):
        bases = [bases]
    if len(out) < 90 and bases:
        # Comfy-Org style repack cards say only "Repackaged model files for ComfyUI."; name the source
        out = out.rstrip(".") + ". Repack of " + ", ".join(bases[:2]) + "."
    if len(out) > limit:
        cut = out[:limit]
        dot = cut.rfind(". ")
        if dot > limit * 0.5:
            cut = cut[:dot + 1]
        else:
            cut = cut.rsplit(" ", 1)[0].rstrip(",;:") + "…"
        out = cut
    return out


def readme_for(repo: str, refresh: bool = False) -> str:
    card = _read(_cache_path(repo)) or {}
    if card.get("readme") is not None and not refresh:
        return card.get("readme") or ""
    text = _http(f"{RAW}{repo}/raw/main/README.md")
    if text is None:
        text = _http(f"{RAW}{repo}/raw/main/readme.md") or ""
    card["readme"] = text
    card["readme_fetched_at"] = _now().isoformat()
    _write(_cache_path(repo), card)
    return text


# ----------------------------------------------------------------- stats
def _date(val) -> str | None:
    if not val:
        return None
    return str(val)[:10]


def _license_of(meta: dict) -> str | None:
    cd = meta.get("cardData") or {}
    for k in ("license", "license_name"):
        v = cd.get(k)
        if isinstance(v, list):
            v = v[0] if v else None
        if v:
            return str(v).lower() if k == "license" else str(v)
    for t in meta.get("tags") or []:
        if isinstance(t, str) and t.startswith("license:"):
            return t.split(":", 1)[1]
    return None


def _tags_of(meta: dict) -> list[str]:
    langs = set()
    lang = (meta.get("cardData") or {}).get("language")
    if isinstance(lang, str):
        langs.add(lang)
    elif isinstance(lang, list):
        langs |= {x for x in lang if isinstance(x, str)}
    out = []
    for t in meta.get("tags") or []:
        if not isinstance(t, str) or t.startswith(_SKIP_TAG_PREFIX) or t == "region:us":
            continue
        if t in langs or (len(t) == 2 and t.isalpha() and t.islower()):
            continue          # language codes
        if t not in out:
            out.append(t)
    return out[:MAX_TAGS]


def stats_for(repo: str, refresh: bool = False) -> dict:
    """Public HF statistics from /api/models/{repo}, cached with a TTL."""
    path = _cache_path(repo)
    card = _read(path) or {}
    st = card.get("stats")
    if st and not refresh:
        try:
            age = (_now() - datetime.datetime.fromisoformat(st["fetched_at"])).total_seconds() / 3600
            if age < STATS_TTL_HOURS:
                return st
        except Exception:
            pass
    raw = _http(API + repo)
    meta = None
    if raw:
        try:
            meta = json.loads(raw)
        except Exception:
            meta = None
    if not meta:
        return st or {}
    saf = meta.get("safetensors") or {}
    spaces = meta.get("spaces")
    st = {
        "downloads_30d": meta.get("downloads"),
        "downloads_all_time": meta.get("downloadsAllTime"),   # null today: HF API no longer exposes it
        "likes": meta.get("likes"),
        "created_at": _date(meta.get("createdAt")),
        "last_modified": _date(meta.get("lastModified")),
        "pipeline_tag": meta.get("pipeline_tag"),
        "library": meta.get("library_name"),
        "license": _license_of(meta),
        "gated": bool(meta.get("gated")),
        "tags": _tags_of(meta),
        "params_total": saf.get("total"),
        "used_storage_gb": round(meta["usedStorage"] / 1e9, 2) if meta.get("usedStorage") else None,
        "files": len(meta.get("siblings") or []),
        "spaces": len(spaces) if isinstance(spaces, list) else (spaces if isinstance(spaces, int) else None),
        "fetched_at": _now().isoformat(),
    }
    card["stats"] = st
    _write(path, card)
    return st


# ----------------------------------------------------------------- trending board
def board_trending() -> dict:
    """{repo: {"score": max trendingScore, "rank": rank on the global trending board}}"""
    out: dict = {}
    if not os.path.isdir(RAW_DIR):
        return out
    for fn in sorted(os.listdir(RAW_DIR)):
        if not fn.endswith(".json") or fn == "_meta.json":
            continue
        is_trend = fn.endswith("__trending.json") or fn == "_global_trending.json"
        if not is_trend:
            continue
        rows = _read(os.path.join(RAW_DIR, fn)) or []
        if not isinstance(rows, list):
            continue
        for i, r in enumerate(rows):
            rid = r.get("id")
            if not rid:
                continue
            score = r.get("trendingScore")
            cur = out.setdefault(rid, {"score": None, "rank": None})
            if isinstance(score, (int, float)) and (cur["score"] is None or score > cur["score"]):
                cur["score"] = score
            if fn == "_global_trending.json" and cur["rank"] is None:
                cur["rank"] = i + 1
    return out


# ----------------------------------------------------------------- enrich a catalog doc
def card_for(repo: str, trending: dict | None = None, refresh: bool = False) -> dict:
    st = stats_for(repo, refresh=refresh)
    tr = (trending or {}).get(repo) or {}
    if tr.get("score") is not None:
        st["trending_score"] = tr["score"]
    if tr.get("rank") is not None:
        st["trending_board_rank"] = tr["rank"]
    readme = readme_for(repo)
    desc = describe(readme)
    src = "huggingface model card" if desc else None
    return {"description": desc or None, "description_source": src, "stats": st}


def enrich_doc(doc: dict, refresh: bool = False, log=print) -> dict:
    """Add description + stats to every model row in place. Idempotent."""
    board = board_trending()
    rows = doc.get("models") or []
    n_desc = n_stats = n_none = 0
    for i, m in enumerate(rows):
        rid = m.get("id")
        if not rid:
            continue
        card = card_for(rid, board, refresh=refresh)
        st = card["stats"] or {}
        if m.get("notes") and (not card["description"] or len(card["description"]) < 90):
            # curated rows carry a launchpad note; use it when the card has no usable prose
            if len(m["notes"]) > len(card["description"] or ""):
                card["description"] = m["notes"]
                card["description_source"] = "launchpad curated note"
        if not card["description"]:
            # gated or card-less repos: a factual one-liner from the HF metadata only
            label = (m.get("category_label") or m.get("category") or "open").lower()
            author = m.get("author") or rid.split("/")[0]
            size = f" ({m['params_b']:g}B parameters)" if m.get("params_b") else ""
            line = f"{label[0].upper() + label[1:]} model by {author}{size}."
            if m.get("gated"):
                line = (f"Gated {label} model by {author}{size}: accept the licence on Hugging Face "
                        "to download the weights.")
            card["description"] = line
            card["description_source"] = "generated from HF metadata (no readable model card)"
        if card["description"]:
            m["description"] = card["description"]
            m["description_source"] = card["description_source"]
            n_desc += 1
        else:
            n_none += 1
        if st:
            m["stats"] = st
            # keep the top-level sortable fields in step with the freshest numbers
            if st.get("downloads_30d") is not None:
                m["downloads"] = st["downloads_30d"]
            if st.get("likes") is not None:
                m["likes"] = st["likes"]
            if st.get("gated") is not None:
                m["gated"] = st["gated"]
            if st.get("created_at"):
                m["created_at"] = st["created_at"]
            n_stats += 1
        if log and (i + 1) % 25 == 0:
            log(f"  cards {i + 1}/{len(rows)} desc={n_desc} stats={n_stats}")
    doc.setdefault("sources", {})["huggingface_stats"] = (
        "huggingface.co/api/models/{id} + model card README, fetched " + _now().isoformat())
    if log:
        log(f"cards: {n_desc}/{len(rows)} with a description, {n_stats} with stats, {n_none} without prose")
    return {"with_description": n_desc, "with_stats": n_stats, "without_description": n_none}


def redescribe_doc(doc: dict, log=print) -> dict:
    """Recompute descriptions from cached READMEs only (no network)."""
    rows = doc.get("models") or []
    changed = n_desc = 0
    for m in rows:
        rid = m.get("id")
        card = _read(_cache_path(rid)) or {}
        readme = card.get("readme")
        if readme is not None:
            desc = describe(readme)
            if desc and m.get("notes") and len(desc) < 90 and len(m["notes"]) > len(desc):
                desc, src = m["notes"], "launchpad curated note"
            else:
                src = "huggingface model card"
            if desc:
                if desc != m.get("description"):
                    changed += 1
                m["description"] = desc
                m["description_source"] = src
                n_desc += 1
    if log:
        log(f"redescribed: {n_desc}/{len(rows)} from cached model cards, {changed} changed")
    return {"with_description": n_desc, "changed": changed}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Enrich models.json with HF descriptions and stats")
    ap.add_argument("--refresh", action="store_true", help="re-fetch stats for every model")
    ap.add_argument("--redescribe", action="store_true",
                    help="recompute descriptions from cached READMEs only (no network)")
    ap.add_argument("--out", default=os.path.join(DATA_DIR, "models.json"))
    args = ap.parse_args(argv)
    if args.redescribe:
        doc = _read(args.out)
        if not doc:
            raise SystemExit(f"no models.json at {args.out}")
        res = redescribe_doc(doc)
        enrich_doc(doc, refresh=False, log=None)   # re-apply fallbacks for card-less repos
        _write(args.out, doc)
        print(f"wrote {args.out}: {res}")
        return
    doc = _read(args.out)
    if not doc:
        raise SystemExit(f"no models.json at {args.out}")
    # refresh every model when --refresh is given
    if args.refresh:
        board = board_trending()
        rows = doc.get("models") or []
        for m in rows:
            rid = m.get("id")
            if rid:
                card = card_for(rid, board, refresh=True)
                st = card["stats"] or {}
                if st:
                    m["stats"] = st
        res = enrich_doc(doc, refresh=False, log=None)
    else:
        res = enrich_doc(doc, refresh=False, log=print)
    _write(args.out, doc)
    print(f"wrote {args.out}: {res}")


if __name__ == "__main__":
    main()

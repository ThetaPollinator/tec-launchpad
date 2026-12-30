"""Provision a community GPU node and bootstrap a model server on it.

Every call that spends money requires confirm=True plus a hard hourly ceiling.
Nothing here runs on import. A TTL sweep stops nodes that outlive their window.
"""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone

from . import catalog, config, tec_api

LOG_DIR = config.data_dir() / "logs"
DEFAULT_TTL_HOURS = 2
MAX_TTL_HOURS = 24


def _name(raw: str | None, model_id: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9]", "", raw or "") or re.sub(r"[^a-zA-Z0-9]", "", model_id.split("/")[-1])
    return (base[:18] or "teclaunch")


def _blackwell(resource: dict) -> bool:
    return "50" in (resource.get("gpu_model") or "")


def _choose_resource(model: dict, resource_id: str | None) -> dict:
    supply = None
    try:
        if config.connected():
            supply = {"resources": tec_api.resources()}
    except Exception:
        supply = None
    nodes = catalog.live_nodes(model, supply) if supply else catalog.live_nodes(model)
    if not nodes:
        raise ValueError(f"no live node meets the {model['fit']['min_vram']} GB floor for this model")
    if resource_id:
        for n in nodes:
            if n.get("resource_id") == resource_id:
                return n
        raise ValueError("that resource is not listed now or cannot hold this model")
    return nodes[0]


def plan(model_id: str, resource_id: str | None = None,
         max_price: float | None = None, ttl_hours: float = DEFAULT_TTL_HOURS) -> dict:
    model = catalog.get(model_id)
    if not model:
        raise ValueError("unknown model")
    node = _choose_resource(model, resource_id)
    price = float(node.get("price_per_hour_usd") or 0)
    ceiling = float(max_price) if max_price else round(price * 1.15, 3)
    ttl = max(0.25, min(MAX_TTL_HOURS, float(ttl_hours or DEFAULT_TTL_HOURS)))
    return {
        "model": {"id": model["id"], "name": model["name"], "tier": model["fit"]["tier"],
                  "runtime": (model.get("runtime") or {}).get("name")},
        "resource": {k: node.get(k) for k in ("resource_id", "gpu_model", "gpu_memory_mb",
                                               "price_per_hour_usd", "country", "region")},
        "max_price_per_hour_usd": ceiling,
        "ttl_hours": ttl,
        "estimated_total_usd": round(price * ttl, 3),
        "image": (model["runtime"].get("image_blackwell") if _blackwell(node)
                  else model["runtime"].get("image")),
        "bootstrap": (model.get("runtime") or {}).get("bootstrap"),
    }


def deploy(model_id: str, resource_id: str | None = None, max_price: float | None = None,
           ttl_hours: float = DEFAULT_TTL_HOURS, name: str | None = None,
           confirm: bool = False, extra_bootstrap: str | None = None) -> dict:
    if confirm is not True:
        raise ValueError("confirm:true is required; this rents a real node")
    proposed = plan(model_id, resource_id, max_price, ttl_hours)
    node = proposed["resource"]
    price = float(node.get("price_per_hour_usd") or 0)
    if proposed["max_price_per_hour_usd"] < price:
        raise ValueError("max_price is below the current listing price")
    model = catalog.get(model_id)
    key, pub = config.ensure_ssh_key()
    if not key:
        raise ValueError("cannot create an SSH key: ssh-keygen is not on PATH")
    payload = {
        "name": _name(name, model_id),
        "resource_id": node["resource_id"],
        "deployment_template_id": tec_api.TEMPLATE_ID,
        "container_image": proposed["image"],
        "ssh_public_key": pub,
        "ssh_port": 22,
        "max_price_per_hour_usd": proposed["max_price_per_hour_usd"],
    }
    dep = tec_api.create_deployment(payload)
    dep_id = dep.get("id") or dep.get("deployment_id")
    if not dep_id:
        raise RuntimeError("TEC accepted the request but returned no deployment id")
    record = {
        "id": dep_id, "model_id": model_id, "model_name": model["name"],
        "name": payload["name"], "resource_id": node["resource_id"],
        "gpu": node.get("gpu_model"), "price_per_hour_usd": price,
        "max_price_per_hour_usd": proposed["max_price_per_hour_usd"],
        "ttl_hours": proposed["ttl_hours"], "created": config.now(),
        "expires": (datetime.now(timezone.utc) + timedelta(hours=proposed["ttl_hours"])).isoformat(),
        "status": dep.get("status") or "created", "bootstrap": "pending",
        "project": config.read_env().get(config.PROJECT_ENV, ""),
    }
    config.record_deployment(record)
    threading.Thread(target=_bootstrap, args=(dep_id, model_id, extra_bootstrap or ""), daemon=True).start()
    return record


def _log_path(dep_id: str):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    return LOG_DIR / f"{dep_id}.log"


def _ssh(key, host, port, script, log):
    cmd = ["ssh", "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=15",
           "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=12",
           "-i", str(key), "-p", str(port), f"root@{host}", "bash -s"]
    with open(log, "w", encoding="utf-8") as fh:
        fh.write(f"# {config.now()} bootstrap\n")
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=fh, stderr=subprocess.STDOUT, text=True)
        proc.communicate("set -e\n" + script + "\n", timeout=2400)


def _bootstrap(dep_id: str, model_id: str, extra: str = ""):
    key, _ = config.ensure_ssh_key()
    model = catalog.get(model_id) or {}
    script = (model.get("runtime") or {}).get("bootstrap") or ""
    if extra:
        script = script + "\n# --- pipeline setup (TEC Launchpad run) ---\n" + extra
    log = _log_path(dep_id)
    config.update_deployment(dep_id, bootstrap="waiting-for-node")
    deadline = time.time() + 900
    conn = {}
    while time.time() < deadline:
        time.sleep(20)
        try:
            conn = tec_api.connection(dep_id)
        except Exception:
            conn = {}
        if conn.get("host") and conn.get("port"):
            break
    if not conn.get("host"):
        config.update_deployment(dep_id, bootstrap="no-ssh-endpoint")
        return
    config.update_deployment(dep_id, bootstrap="running", ssh_host=conn["host"], ssh_port=conn["port"])
    try:
        _ssh(key, conn["host"], conn["port"], script, log)
        config.update_deployment(dep_id, bootstrap="done")
    except Exception as e:
        config.update_deployment(dep_id, bootstrap="failed", bootstrap_error=str(e)[:300])


def status(dep_id: str) -> dict:
    rec = config.read_ledger().get(dep_id, {"id": dep_id})
    out = dict(rec)
    try:
        live = tec_api.get_deployment(dep_id)
        out["live_status"] = live.get("status") or live.get("PodPhase")
    except Exception as e:
        out["live_status"] = f"unavailable: {e}"
    log = _log_path(dep_id)
    if log.exists():
        try:
            out["log_tail"] = log.read_text(encoding="utf-8", errors="replace")[-2500:]
        except Exception:
            pass
    return out


def list_all() -> list:
    recs = config.read_ledger()
    try:
        live = {d.get("id"): d for d in tec_api.list_deployments()}
    except Exception:
        live = {}
    for dep_id, rec in recs.items():
        if dep_id in live:
            rec["live_status"] = live[dep_id].get("status")
    return sorted(recs.values(), key=lambda r: r.get("created") or "", reverse=True)


def stop(dep_id: str) -> dict:
    try:
        tec_api.stop_deployment(dep_id)
        status_txt = "stopped"
    except Exception as e:
        status_txt = f"stop failed: {e}"
    config.update_deployment(dep_id, status=status_txt, stopped=config.now())
    return status(dep_id)


def sweep(now: datetime | None = None) -> list:
    """Stop every running deployment whose TTL has expired. Idempotent."""
    now = now or datetime.now(timezone.utc)
    stopped = []
    for dep_id, rec in config.read_ledger().items():
        if rec.get("status") in ("stopped", "deleted"):
            continue
        expires = rec.get("expires")
        if not expires:
            continue
        try:
            if datetime.fromisoformat(expires) <= now:
                stop(dep_id)
                stopped.append(dep_id)
        except Exception:
            continue
    return stopped


def bootstrap_log(dep_id: str) -> str:
    path = _log_path(dep_id)
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""

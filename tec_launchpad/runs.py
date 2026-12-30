"""Pipeline runs: price a pipeline, rent the nodes it needs, track spend, hand the brief to the agent.

A run is the bridge between the Launchpad page and the Hermes chat: the page
launches the pipeline (billable, confirm-gated), stores the run, and the brief
recorded on it is what the agent answers when the user opens the chat. The agent
then drives the stages through the plugin tools and keeps the run ledger honest.

Nothing here rents a node without confirm=True; every node gets a ceiling and a
TTL, and stopping a run stops every node it created.
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

from . import catalog, config, deploy, pipelines

DEFAULT_TTL_HOURS = 1.0
MAX_TTL_HOURS = 24.0
MAX_RUNS_KEPT = 40


def _runs_path() -> Path:
    return config.data_dir() / "runs.json"


def read_runs() -> dict:
    try:
        return json.loads(_runs_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_runs(doc: dict) -> None:
    # keep the ledger bounded: newest MAX_RUNS_KEPT runs
    if len(doc) > MAX_RUNS_KEPT:
        keep = sorted(doc.items(), key=lambda kv: kv[1].get("created") or "", reverse=True)[:MAX_RUNS_KEPT]
        doc = dict(keep)
    _runs_path().write_text(json.dumps(doc, indent=1), encoding="utf-8")


def _save(run: dict) -> None:
    doc = read_runs()
    doc[run["id"]] = run
    _save_runs(doc)


def _ttl(value) -> float:
    try:
        ttl = float(value)
    except (TypeError, ValueError):
        ttl = DEFAULT_TTL_HOURS
    return max(0.25, min(MAX_TTL_HOURS, ttl))


def _group_bootstrap(group: dict) -> str:
    """Shell appended to the rented node's bootstrap: the pipeline's weights and node packs."""
    weights = group.get("weights") or []
    custom = group.get("custom_nodes") or []
    if not weights and not custom:
        return ""
    lines = ['pip install -q "huggingface_hub[cli]"']
    if group.get("id") == "comfyui":
        lines.append("mkdir -p /root/ComfyUI/models/diffusion_models /root/ComfyUI/models/text_encoders "
                     "/root/ComfyUI/models/vae /root/ComfyUI/models/loras /root/ComfyUI/models/clip_vision")
        for w in weights:
            lines.append(f"hf download {w['repo']} {w['path']} --local-dir /root/ComfyUI/models")
        for url in custom:
            name = url.rstrip("/").split("/")[-1]
            lines.append(f"test -d /root/ComfyUI/custom_nodes/{name} || "
                         f"git clone -q --depth 1 {url} /root/ComfyUI/custom_nodes/{name}")
        lines.append("pkill -f 'ComfyUI/main.py' || true")
        lines.append("sleep 2")
        lines.append("nohup python /root/ComfyUI/main.py --listen 0.0.0.0 --port 8188 --highvram "
                     "--disable-fast-disk > /root/comfy.log 2>&1 &")
        lines.append("sleep 6; curl -s -o /dev/null -w 'comfy %{http_code}\\n' http://127.0.0.1:8188/system_stats")
    else:
        for w in weights:
            lines.append(f"cd /root && hf download {w['repo']} {w['path']} --local-dir /root/models")
    return "\n".join(lines)


def preview(pipeline_id: str, inputs: dict | None = None, ttl_hours=DEFAULT_TTL_HOURS,
            max_price: float | None = None) -> dict:
    """Price a pipeline run without renting anything."""
    spec = pipelines.spec(pipeline_id)
    if not spec:
        raise ValueError(f"unknown pipeline: {pipeline_id}")
    resolved = pipelines.resolve(spec)
    ttl = _ttl(ttl_hours)
    groups = []
    total = 0.0
    for g in resolved.get("groups", []):
        rep = g["representative"]
        # a stage can demand a larger card than the model floor (e.g. bf16 checkpoint that is tight on 8 GB)
        want = float(g.get("min_vram_gb") or 0)
        chosen = None
        if want:
            try:
                for n in catalog.live_nodes({"fit": {"min_vram": want}}):
                    if (n.get("gpu_memory_mb") or 0) / 1024 >= want - 0.6:
                        chosen = n.get("resource_id")
                        break
            except Exception:
                chosen = None
        p = deploy.plan(rep["id"], chosen, max_price, ttl)
        total += float(p.get("estimated_total_usd") or 0)
        groups.append({
            "group": g["id"], "label": g.get("label"), "roles": g.get("roles"),
            "model": p["model"], "resource": p["resource"],
            "max_price_per_hour_usd": p["max_price_per_hour_usd"],
            "ttl_hours": p["ttl_hours"], "estimated_total_usd": p["estimated_total_usd"],
            "weights": g.get("weights") or [], "custom_nodes": g.get("custom_nodes") or [],
        })
    missing = [i["key"] for i in resolved.get("inputs", [])
               if i.get("required") and not str((inputs or {}).get(i["key"], "")).strip()]
    return {
        "pipeline_id": pipeline_id, "pipeline": resolved, "groups": groups,
        "ttl_hours": ttl, "hourly_usd": resolved["cost"]["node_hourly_usd"],
        "per_unit_usd": resolved["cost"]["per_unit_usd"],
        "estimated_total_usd": round(total, 3),
        "inputs": inputs or {}, "missing_inputs": missing,
        "needs_confirm": True,
    }


def launch(pipeline_id: str, inputs: dict | None = None, ttl_hours=DEFAULT_TTL_HOURS,
           max_price: float | None = None, confirm: bool = False) -> dict:
    """Rent the nodes the pipeline needs. Billable; requires confirm=True."""
    if confirm is not True:
        raise ValueError("confirm:true is required; launching a pipeline rents nodes on your TEC account")
    priced = preview(pipeline_id, inputs, ttl_hours, max_price)
    resolved = priced["pipeline"]
    ttl = priced["ttl_hours"]
    run = {
        "id": "run_" + secrets.token_hex(4),
        "pipeline_id": pipeline_id, "name": resolved["name"],
        "created": config.now(), "status": "launching",
        "inputs": inputs or {}, "answers": {},
        "ttl_hours": ttl, "resolved": {
            "creates": resolved.get("creates"), "deliverables": resolved.get("deliverables"),
            "unit": resolved.get("unit"), "asks": resolved.get("asks"),
            "inputs": resolved.get("inputs"), "nodes": [
                {"role": n["role"], "label": n["label"], "produces": n.get("produces"), "drive": n.get("drive"),
                 "minutes": n.get("minutes"), "units": n.get("units"),
                 "model": (n["model"] or {}).get("id")} for n in resolved["nodes"]],
            "edges": resolved.get("edges"),
            "cost": resolved.get("cost"),
        },
        "resolved_models": resolved.get("resolved_models", []),
        "groups": [], "error": None,
    }
    for g in priced["groups"]:
        try:
            rec = deploy.deploy(g["model"]["id"], resource_id=g["resource"]["resource_id"],
                                max_price=g["max_price_per_hour_usd"], ttl_hours=ttl,
                                name=pipeline_id, confirm=True,
                                extra_bootstrap=_group_bootstrap(g) or None)
        except Exception as e:
            for done in run["groups"]:
                try:
                    deploy.stop(done["deployment_id"])
                except Exception:
                    pass
            run["status"] = "failed"
            run["error"] = f"{g['group']} node: {e}"[:300]
            _save(run)
            raise ValueError(run["error"]) from e
        drive = [d for gg in resolved.get("groups", []) if gg["id"] == g["group"] for d in gg.get("drives", [])]
        run["groups"].append({
            "group": g["group"], "label": g.get("label"), "roles": g.get("roles"),
            "model_id": rec.get("model_id"), "model_name": rec.get("model_name"),
            "deployment_id": rec.get("id"), "gpu": rec.get("gpu"),
            "price_per_hour_usd": rec.get("price_per_hour_usd"),
            "max_price_per_hour_usd": rec.get("max_price_per_hour_usd"),
            "ttl_hours": rec.get("ttl_hours"), "drive": drive,
        })
    run["status"] = "running"
    run["brief"] = brief_for(run)
    _save(run)
    return run


def status(run_id: str) -> dict:
    """Live roll-up for a run: node bootstrap states, elapsed time, spend so far."""
    run = read_runs().get(run_id)
    if not run:
        raise ValueError("unknown run")
    out = json.loads(json.dumps(run))
    try:
        created = datetime.fromisoformat(run["created"])
        elapsed = max(0.0, (datetime.now(timezone.utc) - created).total_seconds() / 60.0)
    except Exception:
        elapsed = 0.0
    spend = 0.0
    boots, lives = [], []
    for g in out.get("groups", []):
        try:
            dep = deploy.status(g["deployment_id"])
        except Exception as e:
            dep = {"bootstrap": "unknown", "log_tail": str(e)[:200]}
        g["bootstrap"] = dep.get("bootstrap")
        g["deployment_status"] = dep.get("status")
        g["ssh_host"] = dep.get("ssh_host")
        g["ssh_port"] = dep.get("ssh_port")
        g["endpoint"] = dep.get("endpoint")
        if dep.get("log_tail"):
            g["log_tail"] = dep["log_tail"][-1500:]
        price = float(g.get("price_per_hour_usd") or 0)
        window = min(elapsed, (float(g.get("ttl_hours") or 1) * 60))
        spend += price * window / 60.0
        boots.append(g.get("bootstrap"))
        lives.append(g.get("deployment_status"))
    if out.get("groups"):
        if all(b == "done" for b in boots):
            if out["status"] in ("running", "launching"):
                out["status"] = "ready"
        elif any(b == "failed" for b in boots):
            out["status"] = "bootstrap-failed"
        if all(s in ("stopped", "deleted") for s in lives):
            out["status"] = "stopped"
    cost = dict(out.get("resolved", {}).get("cost") or {})
    cost.update({"elapsed_minutes": round(elapsed, 1), "spend_usd": round(spend, 3),
                 "total_for_ttl_usd": round(sum(float(g.get("price_per_hour_usd") or 0) for g in out.get("groups", []))
                                            * float(out.get("ttl_hours") or 1), 3)})
    out["cost"] = cost
    out["brief"] = brief_for(out)
    return out


def stop(run_id: str) -> dict:
    run = read_runs().get(run_id)
    if not run:
        raise ValueError("unknown run")
    for g in run.get("groups", []):
        try:
            deploy.stop(g["deployment_id"])
        except Exception as e:
            g["stop_error"] = str(e)[:200]
    run["status"] = "stopped"
    run["stopped"] = config.now()
    _save(run)
    return run


def answer(run_id: str, answers: dict) -> dict:
    """Record the user's answers to the pipeline's questions and refresh the brief."""
    run = read_runs().get(run_id)
    if not run:
        raise ValueError("unknown run")
    if not isinstance(answers, dict):
        raise ValueError("answers must be a dict of question -> answer")
    run.setdefault("answers", {}).update({str(k): str(v) for k, v in answers.items() if str(v).strip()})
    run["brief"] = brief_for(run)
    _save(run)
    return run


def list_runs(limit: int = 10) -> list:
    rows = sorted(read_runs().values(), key=lambda r: r.get("created") or "", reverse=True)[:limit]
    return [{k: r.get(k) for k in ("id", "pipeline_id", "name", "created", "status", "ttl_hours")}
            | {"groups": [{"group": g.get("group"), "model_name": g.get("model_name"),
                           "deployment_id": g.get("deployment_id"), "price_per_hour_usd": g.get("price_per_hour_usd")}
                          for g in r.get("groups", [])]}
            for r in rows]


def brief_for(run: dict) -> str:
    """The prompt the agent answers: what to create, what is missing, what is rented."""
    res = run.get("resolved") or {}
    inputs = run.get("inputs") or {}
    answers = run.get("answers") or {}
    cost = run.get("cost") or res.get("cost") or {}
    lines = [f"TEC Launchpad run {run['id']} - pipeline \"{run.get('name')}\" ({run.get('pipeline_id')}), status: {run.get('status')}"]
    if run.get("error"):
        lines.append(f"Launch error: {run['error']}")
    if res.get("creates"):
        lines += ["", f"What I can create: {res['creates']}"]
    if res.get("deliverables"):
        lines.append("Deliverables: " + "; ".join(res["deliverables"]))
    if res.get("unit"):
        lines.append(f"Unit: {res['unit']}")
    lines += ["", "Inputs supplied:"]
    for f in res.get("inputs") or []:
        key = f["key"]
        val = inputs.get(key)
        lines.append(f"  - {f.get('label')}: {val if str(val or '').strip() else '(not supplied)'}")
    open_qs = [q for q in (res.get("asks") or []) if q not in answers]
    lines += ["", "Open questions - ask the user these ONE at a time, in order, only the ones still unanswered:"]
    for i, q in enumerate(open_qs, 1):
        lines.append(f"  {i}. {q}")
    if answers:
        lines.append("Already answered:")
        for q, a in answers.items():
            lines.append(f"  - {q} -> {a}")
    lines += ["", "Infrastructure rented by this run (TTL-capped, stops itself):"]
    if not run.get("groups"):
        lines.append("  (none - the launch did not create a node)")
    for g in run.get("groups", []):
        bits = [f"  - {g.get('label') or g.get('group')} [{g.get('group')}]: {g.get('model_name')}",
                f"on {g.get('gpu')} at ${g.get('price_per_hour_usd')}/hr",
                f"deployment {g.get('deployment_id')}"]
        if g.get("bootstrap"):
            bits.append(f"bootstrap {g.get('bootstrap')}")
        if g.get("ssh_host"):
            bits.append(f"ssh -p {g.get('ssh_port')} root@{g.get('ssh_host')}")
        lines.append(" ".join(bits))
        for d in g.get("drive") or []:
            lines.append(f"      drive {d.get('role')}: {d.get('drive')}")
    lines += ["", "Plan:"]
    for i, n in enumerate(res.get("nodes") or [], 1):
        lines.append(f"  {i}. {n.get('label')} ({n.get('role')}) -> {n.get('model')} -> {n.get('produces')} "
                     f"~{n.get('minutes')} min")
    if cost:
        hourly = sum(float(g.get("price_per_hour_usd") or 0) for g in run.get("groups") or [])
        hourly = hourly or float(cost.get("node_hourly_usd") or 0)
        total = hourly * float(run.get("ttl_hours") or 1) if hourly else float(cost.get("total_for_ttl_usd") or 0)
        lines.append(f"Cost: ${round(hourly, 3)}/hr while the nodes are up; ~${cost.get('per_unit_usd') or 0} "
                     f"of GPU time per output; TTL {run.get('ttl_hours')}h, total ${round(total, 3)}; "
                     f"cold start ~{cost.get('cold_start_minutes') or 0} min before the first output.")
    lines += ["", "How to proceed: call tec_pipeline_status with run_id " + run["id"] + " to read the live node state, "
              "ask the open questions above in the chat, then drive each stage in order using the drive notes and "
              "the resolved models. Call tec_pipeline_stop when the user is done to stop billing."]
    return "\n".join(lines)

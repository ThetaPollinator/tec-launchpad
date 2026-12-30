"""Launchpad backend mounted at /api/plugins/tec-launchpad.

Secrets stay on this side: the page sends a key once, it is validated and written
to Hermes .env, and only a masked form is ever returned. Deploy requires an
explicit confirmation, a price ceiling and a TTL.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tec_launchpad import catalog, config, deploy, pipelines, runs, tec_api  # noqa: E402

router = APIRouter()
REFRESH = {"running": False, "started": None, "last": None}


def _loopback(request: Request) -> bool:
    host = (request.client.host if request.client else "") or ""
    return host in ("127.0.0.1", "::1", "localhost")


def _err(code: int, message: str):
    return JSONResponse({"ok": False, "error": message}, status_code=code)


@router.get("/summary")
def summary():
    return {"ok": True, **catalog.summarise(), "deployments": deploy.list_all(),
            "integrations": integrations_state()}


def integrations_state():
    od = config.ondemand_key()
    return {"project": config.connected(), "ondemand": bool(od),
            "ondemand_key": config.mask(od or ""), "mcp_url": config.mcp_url(),
            "project_key": config.mask(config.credentials()[0] or "")}


@router.get("/catalog")
def catalog_search(q: str = "", category: str = "", tier: int | None = None,
                   sort: str = "launch", limit: int = 60, live_only: bool = True):
    rows = catalog.search(q, category, tier, sort, limit, live_only)
    return {"ok": True, "count": len(rows), "models": rows}


@router.get("/model/{model_id:path}")
def model_detail(model_id: str):
    model = catalog.get(model_id)
    if not model:
        return _err(404, "unknown model")
    try:
        nodes = catalog.live_nodes(model, {"resources": tec_api.resources()})
    except Exception:
        nodes = catalog.live_nodes(model)
    return {"ok": True, "model": model,
            "nodes": [{k: n.get(k) for k in ("resource_id", "gpu_model", "gpu_memory_mb",
                                             "price_per_hour_usd", "country", "region")}
                      for n in nodes[:12]]}


@router.get("/pipelines")
def pipeline_list():
    return {"ok": True, "pipelines": pipelines.all_resolved()}


@router.post("/pipeline/plan")
async def pipeline_plan(request: Request):
    """Dry run: what a launch would rent, and what it costs. Rents nothing."""
    body = await request.json()
    try:
        return {"ok": True, "plan": runs.preview(body.get("pipeline_id", ""), body.get("inputs") or {},
                                                 body.get("ttl_hours") or 1.0, body.get("max_price"))}
    except Exception as e:
        return _err(400, str(e))


@router.post("/pipeline/launch")
async def pipeline_launch(request: Request):
    """Rent the nodes the pipeline needs. Requires confirm=true from the caller."""
    body = await request.json()
    try:
        run = runs.launch(body.get("pipeline_id", ""), body.get("inputs") or {},
                          body.get("ttl_hours") or 1.0, body.get("max_price"),
                          bool(body.get("confirm")))
        return {"ok": True, "run": run}
    except Exception as e:
        return _err(400, str(e))


@router.get("/pipeline/runs")
def pipeline_runs(limit: int = 10):
    return {"ok": True, "runs": runs.list_runs(limit)}


@router.get("/pipeline/run/{run_id}")
def pipeline_run(run_id: str):
    try:
        return {"ok": True, "run": runs.status(run_id)}
    except Exception as e:
        return _err(404, str(e))


@router.post("/pipeline/run/{run_id}/stop")
async def pipeline_run_stop(run_id: str):
    try:
        return {"ok": True, "run": runs.stop(run_id)}
    except Exception as e:
        return _err(400, str(e))


@router.post("/pipeline/run/{run_id}/answer")
async def pipeline_run_answer(run_id: str, request: Request):
    body = await request.json()
    try:
        run = runs.answer(run_id, body.get("answers") or {})
        return {"ok": True, "run": run, "brief": runs.brief_for(run)}
    except Exception as e:
        return _err(400, str(e))


@router.get("/pipeline/{pipeline_id}")
def pipeline_detail(pipeline_id: str):
    spec = pipelines.spec(pipeline_id)
    if not spec:
        return _err(404, "unknown pipeline")
    return {"ok": True, "pipeline": pipelines.resolve(spec)}


@router.get("/onboarding")
def onboarding():
    key, project = config.credentials()
    return {"ok": True, "connected": bool(key and project),
            "masked_key": config.mask(key or ""), "project": project or "",
            "steps": [
                {"id": "account", "title": "Create a Theta EdgeCloud account",
                 "detail": "You complete signup and accept the terms. The agent can open the page but cannot create the account for you.",
                 "url": "https://www.thetaedgecloud.com/"},
                {"id": "project", "title": "Create an organization and project",
                 "detail": "In the console, create the project that will own the GPU nodes.",
                 "url": "https://www.thetaedgecloud.com/dashboard"},
                {"id": "key", "title": "Create a project API key",
                 "detail": "Settings -> Projects -> Create API Key. Copy it once; it is shown only at creation.",
                 "url": "https://www.thetaedgecloud.com/dashboard"},
                {"id": "connect", "title": "Paste the key here",
                 "detail": "The key is validated against the controller and stored in Hermes .env. It is never displayed again."},
            ]}


@router.post("/connect")
async def connect(request: Request):
    if not _loopback(request):
        return _err(403, "connect is loopback-only; run Hermes on this machine to enter the key")
    body = await request.json()
    key = (body.get("api_key") or "").strip()
    project = (body.get("project_id") or "").strip()
    if not key or not project.startswith("prj_"):
        return _err(400, "need an API key and a prj_... project id")
    try:
        info = tec_api.validate(key, project)
    except Exception as e:
        return _err(400, str(e))
    config.set_credentials(key, project)
    return {"ok": True, "resources": info["resources"], "masked_key": config.mask(key)}


@router.post("/disconnect")
def disconnect(request: Request):
    if not _loopback(request):
        return _err(403, "loopback only")
    config.clear_credentials()
    return {"ok": True}


@router.post("/plan")
async def plan(request: Request):
    body = await request.json()
    try:
        return {"ok": True, "plan": deploy.plan(body.get("model_id", ""), body.get("resource_id") or None,
                                                body.get("max_price"), float(body.get("ttl_hours") or 2))}
    except Exception as e:
        return _err(400, str(e))


@router.post("/deploy")
async def deploy_model(request: Request):
    body = await request.json()
    try:
        rec = deploy.deploy(body.get("model_id", ""), body.get("resource_id") or None,
                            body.get("max_price"), float(body.get("ttl_hours") or 2),
                            body.get("name"), bool(body.get("confirm")))
        return {"ok": True, "deployment": rec}
    except Exception as e:
        return _err(400, str(e))


@router.get("/deployments")
def deployments():
    return {"ok": True, "deployments": deploy.list_all()}


@router.get("/deployment/{dep_id}")
def deployment(dep_id: str, log: int = 0):
    rec = deploy.status(dep_id)
    if not log:
        rec.pop("log_tail", None)
    return {"ok": True, "deployment": rec}


@router.post("/stop")
async def stop(request: Request):
    body = await request.json()
    try:
        return {"ok": True, "deployment": deploy.stop(body.get("id", ""))}
    except Exception as e:
        return _err(400, str(e))


@router.post("/connect/ondemand")
async def connect_ondemand(request: Request):
    if not _loopback(request):
        return _err(403, "loopback only")
    body = await request.json()
    key = (body.get("api_key") or "").strip()
    if not key:
        return _err(400, "need an on-demand API key")
    try:
        info = tec_api.validate_ondemand(key)
    except Exception as e:
        return _err(400, str(e))
    config.set_ondemand_key(key)
    return {"ok": True, "services": info["services"], "masked_key": config.mask(key)}


@router.get("/integrations")
def integrations():
    return {"ok": True, **integrations_state()}


@router.get("/ondemand/services")
def ondemand_services():
    try:
        rows = tec_api.services()
        return {"ok": True, "count": len(rows), "services": rows}
    except Exception as e:
        return _err(400, str(e))


@router.post("/ondemand/infer")
async def ondemand_infer(request: Request):
    body = await request.json()
    alias = (body.get("alias") or "").strip()
    if not alias:
        return _err(400, "need a service alias")
    try:
        return {"ok": True, "response": tec_api.infer(alias, body.get("payload") or {})}
    except Exception as e:
        return _err(400, str(e))


@router.get("/mcp/probe")
def mcp_probe():
    try:
        return {"ok": True, **tec_api.mcp_probe()}
    except Exception as e:
        return _err(400, str(e))


@router.post("/endpoint/chat")
async def endpoint_chat(request: Request):
    body = await request.json()
    from tec_launchpad import tools
    return tools.endpoint_chat(body.get("dep_id", ""), body.get("messages") or [],
                               body.get("model") or "", int(body.get("max_tokens") or 1024))


@router.post("/refresh")
def refresh():
    if REFRESH["running"]:
        return {"ok": True, "running": True, "started": REFRESH["started"]}
    env = dict(os.environ)
    env["TEC_LAUNCHPAD_DATA"] = str(config.data_dir())
    log = config.data_dir() / "refresh.log"

    def run():
        REFRESH["running"] = True
        REFRESH["started"] = config.now()
        try:
            with open(log, "w", encoding="utf-8") as fh:
                p = subprocess.run([sys.executable, str(ROOT / "scripts" / "update_all.py")],
                                   cwd=str(ROOT), env=env, stdout=fh, stderr=subprocess.STDOUT,
                                   text=True, timeout=2400)
            REFRESH["last"] = {"ok": p.returncode == 0, "at": config.now()}
        except Exception as e:
            REFRESH["last"] = {"ok": False, "at": config.now(), "error": str(e)[:300]}
        finally:
            REFRESH["running"] = False

    threading.Thread(target=run, daemon=True, name="tec-launchpad-refresh").start()
    return {"ok": True, "running": True, "started": REFRESH["started"]}


@router.get("/refresh/status")
def refresh_status():
    log = config.data_dir() / "refresh.log"
    tail = ""
    if log.exists():
        try:
            tail = log.read_text(encoding="utf-8", errors="replace")[-1200:]
        except Exception:
            pass
    return {"ok": True, "running": REFRESH["running"], "last": REFRESH["last"], "log_tail": tail}

"""Agent-facing tools for the launchpad. No tool accepts or returns a key."""
from __future__ import annotations

from . import catalog, config, deploy, pipelines, runs, tec_api


def status() -> dict:
    summary = catalog.summarise()
    summary["deployments"] = [
        {k: r.get(k) for k in ("id", "model_name", "name", "gpu", "status", "bootstrap",
                               "price_per_hour_usd", "expires", "ssh_host", "endpoint")}
        for r in deploy.list_all() if r.get("status") != "stopped"
    ]
    summary["key"] = config.mask(config.credentials()[0] or "")
    od = config.ondemand_key()
    summary["integrations"] = {
        "project": config.connected(),
        "ondemand": bool(od),
        "ondemand_key": config.mask(od or ""),
        "mcp_url": config.mcp_url(),
    }
    return summary


def ondemand_services() -> dict:
    rows = tec_api.services()
    return {"count": len(rows), "services": rows}


def ondemand_infer(alias: str, payload: dict) -> dict:
    return {"ok": True, "alias": alias, "response": tec_api.infer(alias, payload)}


def mcp_status() -> dict:
    return tec_api.mcp_probe()


def endpoint_chat(dep_id: str, messages: list, model: str = "", max_tokens: int = 1024) -> dict:
    """Chat with a deployed model through its OpenAI-compatible endpoint."""
    import json as _json
    import urllib.error
    import urllib.request
    rec = deploy.status(dep_id)
    endpoint = rec.get("endpoint") or (tec_api.get_deployment(dep_id) or {}).get("endpoint")
    if not endpoint:
        return {"ok": False, "error": "deployment has no endpoint yet (bootstrap may still be running)"}
    url = endpoint.rstrip("/") + "/v1/chat/completions"
    body = _json.dumps({"model": model or "default", "messages": messages, "max_tokens": max_tokens}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"content-type": "application/json", "User-Agent": "tec-launchpad/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return {"ok": True, "endpoint": endpoint, "response": _json.loads(r.read().decode())}
    except urllib.error.HTTPError as e:
        return {"ok": False, "endpoint": endpoint, "error": f"HTTP {e.code}: {e.read().decode(errors='replace')[:400]}"}
    except Exception as e:
        return {"ok": False, "endpoint": endpoint, "error": str(e)}


def search(query: str = "", category: str = "", tier: int | None = None,
           sort: str = "launch", limit: int = 20, live_only: bool = True) -> dict:
    rows = catalog.search(query, category, tier, sort, limit, live_only)
    return {"count": len(rows), "models": rows}


def suggest_pipelines(pipeline_id: str = "") -> dict:
    rows = pipelines.all_resolved()
    if pipeline_id:
        rows = [r for r in rows if r.get("id") == pipeline_id]
    return {"count": len(rows), "pipelines": rows,
            "note": ("Each pipeline lists what it can create, the inputs to collect from the user, the questions to "
                     "ask, the cost per unit and per node-hour, and the node groups a launch rents.")}


def pipeline_plan(pipeline_id: str, inputs: dict | None = None, ttl_hours: float = 1.0,
                  max_price: float | None = None) -> dict:
    """Dry-run a pipeline launch: groups, chosen nodes, ceilings, costs. Rents nothing."""
    return runs.preview(pipeline_id, inputs, ttl_hours, max_price)


def pipeline_launch(pipeline_id: str, inputs: dict | None = None, ttl_hours: float = 1.0,
                    max_price: float | None = None, confirm: bool = False) -> dict:
    """Rent the nodes a pipeline needs and start them. Billable; confirm=true is required."""
    return runs.launch(pipeline_id, inputs, ttl_hours, max_price, confirm)


def pipeline_status(run_id: str = "") -> dict:
    """Live state of a pipeline run (or the recent runs when no id is given), with the agent brief."""
    if not run_id:
        return {"runs": runs.list_runs()}
    return runs.status(run_id)


def pipeline_stop(run_id: str) -> dict:
    return runs.stop(run_id)


def pipeline_answer(run_id: str, answers: dict) -> dict:
    """Record the user's answers to the pipeline's questions and refresh the brief."""
    run = runs.answer(run_id, answers)
    return {"run_id": run["id"], "answers": run.get("answers"), "brief": runs.brief_for(run)}


def deploy_model(model_id: str, resource_id: str = "", max_price: float | None = None,
                 ttl_hours: float = 2, name: str = "", confirm: bool = False) -> dict:
    return deploy.deploy(model_id, resource_id or None, max_price, ttl_hours, name or None, confirm)


def deployment_status(dep_id: str, include_log: bool = True) -> dict:
    rec = deploy.status(dep_id)
    if not include_log:
        rec.pop("log_tail", None)
    return rec


def stop_deployment(dep_id: str) -> dict:
    return deploy.stop(dep_id)


def plan_deploy(model_id: str, resource_id: str = "", max_price: float | None = None,
                ttl_hours: float = 2) -> dict:
    return deploy.plan(model_id, resource_id or None, max_price, ttl_hours)


TOOL_SCHEMAS = [
    {
        "name": "tec_launchpad_status",
        "description": "Theta EdgeCloud launchpad state: connection, catalog size, live supply, and active deployments. Read-only.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "tec_catalog_search",
        "description": "Search the open-model catalog sized for Theta community GPUs. Returns models with VRAM tier, live node count, price and capability label.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "free text: model, author, use case"},
            "category": {"type": "string", "enum": ["llm", "vlm", "image", "video", "3d", "audio", "vision", "embedding", "ocr", "classifier"]},
            "tier": {"type": "integer", "description": "max VRAM in GB (8, 12, 16, 24, 32)"},
            "sort": {"type": "string", "enum": ["launch", "trending", "popularity", "capability", "new"]},
            "limit": {"type": "integer"},
            "live_only": {"type": "boolean", "description": "only models with a fitting node listed now"},
        }},
    },
    {
        "name": "tec_pipeline_suggest",
        "description": "Pre-built creation pipelines resolved to current models: what each can create, the inputs to collect, the questions to ask the user, cost per unit and per node-hour, and the node groups a launch rents.",
        "parameters": {"type": "object", "properties": {"pipeline_id": {"type": "string"}}},
    },
    {
        "name": "tec_pipeline_plan",
        "description": "Dry-run a pipeline launch: node groups, chosen live nodes, hourly ceilings and totals. Rents nothing. Read-only.",
        "parameters": {"type": "object", "properties": {
            "pipeline_id": {"type": "string"},
            "inputs": {"type": "object", "description": "pipeline inputs collected from the user so far"},
            "ttl_hours": {"type": "number", "description": "how long the nodes may stay up (default 1, max 24)"},
            "max_price": {"type": "number", "description": "hard hourly ceiling per node in USD"},
        }, "required": ["pipeline_id"]},
    },
    {
        "name": "tec_pipeline_launch",
        "description": "Rent the TEC nodes a pipeline needs (one per runtime family), bootstrap the weights over SSH and record a run. Billable: requires confirm=true, a TTL and a ceiling. Returns the run id and the agent brief.",
        "parameters": {"type": "object", "properties": {
            "pipeline_id": {"type": "string"},
            "inputs": {"type": "object", "description": "pipeline inputs collected from the user"},
            "ttl_hours": {"type": "number", "description": "auto-stop after this many hours (default 1, max 24)"},
            "max_price": {"type": "number", "description": "hard hourly ceiling per node in USD"},
            "confirm": {"type": "boolean", "description": "must be true; this spends money"},
        }, "required": ["pipeline_id", "confirm"]},
    },
    {
        "name": "tec_pipeline_status",
        "description": "Live state of a pipeline run: node bootstrap states, ssh endpoints, elapsed time, spend so far and the refreshed brief. With no run_id it lists recent runs.",
        "parameters": {"type": "object", "properties": {"run_id": {"type": "string"}}},
    },
    {
        "name": "tec_pipeline_answer",
        "description": "Record the user's answers to a pipeline run's open questions (the Q&A the brief asks for) and refresh the brief.",
        "parameters": {"type": "object", "properties": {
            "run_id": {"type": "string"},
            "answers": {"type": "object", "description": "question -> answer"},
        }, "required": ["run_id", "answers"]},
    },
    {
        "name": "tec_pipeline_stop",
        "description": "Stop every node a pipeline run created so billing stops.",
        "parameters": {"type": "object", "properties": {"run_id": {"type": "string"}}, "required": ["run_id"]},
    },
    {
        "name": "tec_plan_deploy",
        "description": "Dry-run a deployment: chosen live node, hourly price, ceiling, TTL and estimated total. Does not rent anything.",
        "parameters": {"type": "object", "properties": {
            "model_id": {"type": "string"},
            "resource_id": {"type": "string"},
            "max_price": {"type": "number"},
            "ttl_hours": {"type": "number"},
        }, "required": ["model_id"]},
    },
    {
        "name": "tec_deploy_model",
        "description": "Rent one Theta community GPU node for a model and bootstrap its server over SSH. Billable. Requires confirm=true and an hourly ceiling; stops automatically at the TTL.",
        "parameters": {"type": "object", "properties": {
            "model_id": {"type": "string"},
            "resource_id": {"type": "string", "description": "optional specific listing; defaults to the cheapest fitting node"},
            "max_price": {"type": "number", "description": "hard hourly ceiling in USD"},
            "ttl_hours": {"type": "number", "description": "auto-stop after this many hours (default 2, max 24)"},
            "name": {"type": "string", "description": "<=20 alphanumeric"},
            "confirm": {"type": "boolean", "description": "must be true; this spends money"},
        }, "required": ["model_id", "confirm"]},
    },
    {
        "name": "tec_deployment_status",
        "description": "Live status, SSH endpoint and bootstrap log tail for a deployment id.",
        "parameters": {"type": "object", "properties": {
            "dep_id": {"type": "string"}, "include_log": {"type": "boolean"},
        }, "required": ["dep_id"]},
    },
    {
        "name": "tec_stop_deployment",
        "description": "Stop a rented node so it stops billing. Stop keeps the configuration; delete is permanent and is not exposed here.",
        "parameters": {"type": "object", "properties": {"dep_id": {"type": "string"}}, "required": ["dep_id"]},
    },
    {
        "name": "tec_ondemand_services",
        "description": "List Theta on-demand model API services available to the stored on-demand key: name, alias, task type and per-task cost. No node is rented.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "tec_ondemand_infer",
        "description": "Call a Theta on-demand model API by alias (for example an image, ASR, TTS or LLM service). Pay per request; no GPU node is rented.",
        "parameters": {"type": "object", "properties": {
            "alias": {"type": "string", "description": "service alias from tec_ondemand_services"},
            "payload": {"type": "object", "description": "request body for that service (messages, prompt, image_url, ...)"},
        }, "required": ["alias", "payload"]},
    },
    {
        "name": "tec_mcp_status",
        "description": "Probe the hosted Theta EdgeCloud MCP server with the stored project and on-demand keys; returns the server name and tool list.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "tec_endpoint_chat",
        "description": "Chat with a model already deployed by this plugin through its OpenAI-compatible endpoint. Use after a deployment finishes so the model can feed follow-on workflows.",
        "parameters": {"type": "object", "properties": {
            "dep_id": {"type": "string"},
            "messages": {"type": "array", "items": {"type": "object"}},
            "model": {"type": "string"},
            "max_tokens": {"type": "integer"},
        }, "required": ["dep_id", "messages"]},
    },
]

HANDLERS = {
    "tec_launchpad_status": status,
    "tec_catalog_search": search,
    "tec_pipeline_suggest": suggest_pipelines,
    "tec_pipeline_plan": pipeline_plan,
    "tec_pipeline_launch": pipeline_launch,
    "tec_pipeline_status": pipeline_status,
    "tec_pipeline_answer": pipeline_answer,
    "tec_pipeline_stop": pipeline_stop,
    "tec_plan_deploy": plan_deploy,
    "tec_deploy_model": deploy_model,
    "tec_deployment_status": deployment_status,
    "tec_stop_deployment": stop_deployment,
    "tec_ondemand_services": ondemand_services,
    "tec_ondemand_infer": ondemand_infer,
    "tec_mcp_status": mcp_status,
    "tec_endpoint_chat": endpoint_chat,
}


def make_handler(name: str):
    fn = HANDLERS[name]

    def handler(**kwargs):
        try:
            return fn(**{k: v for k, v in kwargs.items() if v is not None})
        except Exception as e:
            return {"ok": False, "error": str(e)}

    return handler

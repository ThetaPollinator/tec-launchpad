"""Minimal Theta EdgeCloud controller client for the launchpad.

Only the routes the launchpad needs. The key and project come from config; they
are never accepted as tool arguments or returned in responses.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import config

BASE = "https://controller.thetaedgecloud.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) tec-launchpad/0.1"
TEMPLATE_ID = "img_n67q5y3xu9pcyqqcajz5cd72263n"


class TecError(RuntimeError):
    pass


def _call(path: str, method: str = "GET", body: dict | None = None,
          key: str | None = None, project: str | None = None, timeout: int = 60):
    k, p = config.credentials()
    key = key or k
    project = project or p
    if not key or not project:
        raise TecError("not connected: create a Theta EdgeCloud project API key and connect it first")
    url = BASE + path.replace("{project}", project)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "x-api-key": key, "User-Agent": UA, "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:600]
        raise TecError(f"TEC HTTP {e.code}: {detail}") from None
    except urllib.error.URLError as e:
        raise TecError(f"TEC unreachable: {e.reason}") from None


def validate(key: str, project: str) -> dict:
    """Prove a key/project pair with a cheap read. Returns supply count."""
    body = _call("/v1/projects/{project}/gpu-resources", key=key, project=project)
    rows = (body.get("body") or {}).get("resources") or []
    return {"ok": True, "resources": len(rows)}


def resources() -> list:
    body = _call("/v1/projects/{project}/gpu-resources")
    return (body.get("body") or {}).get("resources") or []


def templates() -> list:
    body = _call("/v1/projects/{project}/gpu-deployment-templates")
    return (body.get("body") or {}).get("templates") or []


def create_deployment(payload: dict) -> dict:
    body = _call("/v1/projects/{project}/gpu-deployments", "POST", payload)
    inner = body.get("body") or {}
    dep = inner.get("deployment") or inner
    return dep


def list_deployments() -> list:
    body = _call("/v1/projects/{project}/gpu-deployments")
    inner = body.get("body") or {}
    rows = inner.get("deployments") or inner.get("gpu_deployments") or []
    return rows if isinstance(rows, list) else []


def get_deployment(dep_id: str) -> dict:
    body = _call(f"/v1/projects/{{project}}/gpu-deployments/{dep_id}")
    return body.get("body") or {}


def start_deployment(dep_id: str) -> dict:
    body = _call(f"/v1/projects/{{project}}/gpu-deployments/{dep_id}/start", "POST", {})
    return body.get("body") or {}


def stop_deployment(dep_id: str) -> dict:
    body = _call(f"/v1/projects/{{project}}/gpu-deployments/{dep_id}/stop", "POST", {})
    return body.get("body") or {}


def connection(dep_id: str) -> dict:
    """SSH endpoint lives on the legacy route, not v1."""
    body = _call("/deployment/list")
    inner = body.get("body") or {}
    rows = inner.get("deployments") if isinstance(inner, dict) else inner
    if isinstance(rows, dict):
        rows = rows.get("deployments") or []
    for row in rows or []:
        if row.get("BaseID") == dep_id or row.get("id") == dep_id:
            ports = row.get("PortMappings") or {}
            return {"host": row.get("NodePublicIP"),
                    "port": ports.get("22") or ports.get(22),
                    "status": row.get("PodPhase") or row.get("state")}
    return {}


# ---------------------------------------------------------------- on-demand API

ONDEMAND_BASE = "https://ondemand.thetaedgecloud.com"


def _ondemand(path: str, method: str = "GET", body: dict | None = None,
              key: str | None = None, timeout: int = 120):
    key = key or config.ondemand_key()
    if not key:
        raise TecError("no on-demand key: add one in Launchpad options")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(ONDEMAND_BASE + path, data=data, method=method, headers={
        "Authorization": f"Bearer {key}",
        "x-api-key": key,
        "User-Agent": UA,
        "content-type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:600]
        raise TecError(f"on-demand HTTP {e.code}: {detail}") from None
    except urllib.error.URLError as e:
        raise TecError(f"on-demand unreachable: {e.reason}") from None


def validate_ondemand(key: str) -> dict:
    body = _ondemand("/service/list", key=key, timeout=30)
    services = (body.get("body") or {}).get("services") or []
    return {"ok": True, "services": len(services)}


def services() -> list:
    body = _ondemand("/service/list", timeout=30)
    rows = (body.get("body") or {}).get("services") or []
    out = []
    for s in rows:
        preds = s.get("predictions") or {}
        out.append({
            "id": s.get("id"), "name": s.get("name"), "alias": s.get("alias"),
            "state": s.get("state"), "workload": s.get("workload_type"),
            "tasks": sorted(preds.keys()),
            "cost": {k: (v.get("cost") or {}) for k, v in preds.items()},
        })
    return out


def infer(alias: str, payload: dict) -> dict:
    return _ondemand(f"/infer_request/{alias}", "POST", payload)


# ------------------------------------------------------------------- MCP probe

def mcp_probe() -> dict:
    """Prove the hosted TEC MCP server with the stored keys. Returns tool names."""
    key, project = config.credentials()
    od = config.ondemand_key()
    if not key:
        raise TecError("connect a project key first")
    url = config.mcp_url()
    headers = {
        "content-type": "application/json",
        "accept": "application/json, text/event-stream",
        "x-api-key": key,
        "User-Agent": UA,
    }
    if od:
        headers["Authorization"] = f"Bearer {od}"

    def post(body, extra=None):
        h = dict(headers)
        if extra:
            h.update(extra)
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers=h)
        with urllib.request.urlopen(req, timeout=45) as r:
            raw = r.read().decode(errors="replace")
            sid = r.headers.get("mcp-session-id")
        payload = None
        for line in raw.splitlines():
            if line.startswith("data:"):
                try:
                    payload = json.loads(line[5:].strip())
                except Exception:
                    continue
        if payload is None:
            try:
                payload = json.loads(raw)
            except Exception:
                payload = {}
        return payload, sid

    init, sid = post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "tec-launchpad", "version": "0.1.0"}}})
    extra = {"mcp-session-id": sid} if sid else None
    post({"jsonrpc": "2.0", "method": "notifications/initialized"}, extra)
    listed, _ = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, extra)
    tools = ((listed.get("result") or {}).get("tools") or [])
    return {"ok": True, "url": url, "server": (init.get("result") or {}).get("serverInfo"),
            "tools": [t.get("name") for t in tools], "tool_count": len(tools)}

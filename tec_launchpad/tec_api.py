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

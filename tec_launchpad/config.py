"""Local state for the TEC Launchpad plugin.

Secrets live in Hermes `.env` only. Everything else lives under the plugin data
directory so it survives plugin updates. Nothing here ever prints a key.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

PLUGIN_ID = "tec-launchpad"
KEY_ENV = "TEC_LAUNCHPAD_KEY"
PROJECT_ENV = "TEC_LAUNCHPAD_PROJECT"
ONDEMAND_ENV = "TEC_ONDEMAND_KEY"
MCP_URL_ENV = "TEC_MCP_URL"
DEFAULT_MCP_URL = "https://controller.thetaedgecloud.com/mcp"


def hermes_home() -> Path:
    home = os.environ.get("HERMES_HOME")
    if home:
        return Path(home)
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "hermes"
    return Path.home() / ".hermes"


def env_path() -> Path:
    return hermes_home() / ".env"


def data_dir() -> Path:
    override = os.environ.get("TEC_LAUNCHPAD_DATA")
    path = Path(override) if override else hermes_home() / "plugin-data" / PLUGIN_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_env() -> dict:
    out = {}
    path = env_path()
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^([A-Z0-9_]+)=(.*)$", line.strip())
        if m:
            out[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return out


def write_env(values: dict) -> None:
    """Update or append KEY=value lines without disturbing anything else."""
    path = env_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []
    seen = set()
    for i, line in enumerate(lines):
        m = re.match(r"^([A-Z0-9_]+)=", line.strip())
        if m and m.group(1) in values:
            lines[i] = f"{m.group(1)}={values[m.group(1)]}"
            seen.add(m.group(1))
    for k, v in values.items():
        if k not in seen:
            lines.append(f"{k}={v}")
    tmp = path.with_suffix(".env.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def credentials():
    env = read_env()
    key = env.get(KEY_ENV) or ""
    project = env.get(PROJECT_ENV) or ""
    return (key, project) if key and project else (None, None)


def connected() -> bool:
    key, project = credentials()
    return bool(key and project)


def mask(value: str, keep: int = 4) -> str:
    if not value:
        return ""
    return "•" * max(0, len(value) - keep) + value[-keep:]


def set_credentials(key: str, project: str) -> None:
    write_env({KEY_ENV: key.strip(), PROJECT_ENV: project.strip()})


def ondemand_key() -> str | None:
    return read_env().get(ONDEMAND_ENV) or None


def set_ondemand_key(key: str) -> None:
    """Store the on-demand inference key. Also mirrored as THETA_API_KEY for the
    official @thetalabs MCP server, which reads that name."""
    value = key.strip()
    write_env({ONDEMAND_ENV: value, "THETA_API_KEY": value})


def mcp_url() -> str:
    return read_env().get(MCP_URL_ENV) or DEFAULT_MCP_URL


def clear_credentials() -> None:
    path = env_path()
    if not path.exists():
        return
    lines = [ln for ln in path.read_text(encoding="utf-8", errors="replace").splitlines()
             if not ln.strip().startswith((KEY_ENV + "=", PROJECT_ENV + "=", ONDEMAND_ENV + "="))]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ledger_path() -> Path:
    return data_dir() / "deployments.json"


def read_ledger() -> dict:
    path = ledger_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_ledger(doc: dict) -> None:
    ledger_path().write_text(json.dumps(doc, indent=1), encoding="utf-8")


def record_deployment(dep: dict) -> None:
    doc = read_ledger()
    doc[dep["id"]] = dep
    write_ledger(doc)


def update_deployment(dep_id: str, **fields) -> dict:
    doc = read_ledger()
    doc.setdefault(dep_id, {"id": dep_id}).update(fields)
    write_ledger(doc)
    return doc[dep_id]


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ssh_dir() -> Path:
    path = data_dir() / "ssh"
    path.mkdir(parents=True, exist_ok=True)
    return path


def ensure_ssh_key() -> tuple[Path, str] | tuple[None, None]:
    """Create an ed25519 keypair for rented nodes. Private key stays local."""
    key = ssh_dir() / "id_ed25519"
    pub = Path(str(key) + ".pub")
    if not key.exists():
        exe = shutil.which("ssh-keygen")
        if not exe:
            return None, None
        subprocess.run([exe, "-t", "ed25519", "-N", "", "-C", "tec-launchpad",
                        "-f", str(key)], check=True, capture_output=True, text=True)
    if not pub.exists():
        return None, None
    return key, pub.read_text(encoding="utf-8").strip()


def catalog_path() -> Path:
    return data_dir() / "models.json"


def supply_path() -> Path:
    return data_dir() / "gpu_resources.json"


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default

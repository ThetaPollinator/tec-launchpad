"""Hermes plugin registration. No I/O at import time."""
from __future__ import annotations

import threading
import time
from pathlib import Path


def register(ctx):
    from .tec_launchpad import deploy, tools

    for schema in tools.TOOL_SCHEMAS:
        ctx.register_tool(name=schema["name"], toolset="tec-launchpad", schema=schema,
                          handler=tools.make_handler(schema["name"]))

    if callable(getattr(ctx, "register_command", None)):
        def command(args: str = ""):
            s = tools.status()
            lines = [
                f"TEC Launchpad: {'connected' if s['connected'] else 'not connected'}",
                f"catalog {s['models']} models · {s['nodes']} live nodes · median ${s['median_price'] or 0:.3f}/hr",
            ]
            for d in s.get("deployments", []):
                lines.append(f"  {d['id']} {d.get('model_name')} [{d.get('bootstrap')}] ${d.get('price_per_hour_usd')}/hr")
            if not s["connected"]:
                lines.append("Connect: open the Launchpad page, or run: hermes tec-connect")
            return "\n".join(lines)
        ctx.register_command("tec", command, description="Theta EdgeCloud launchpad status",
                             args_hint="(no args)")

    if callable(getattr(ctx, "register_cli_command", None)):
        def setup_parser(parser):
            parser.add_argument("--key", help="project API key (prompted if omitted)")
            parser.add_argument("--project", help="prj_... id (prompted if omitted)")

        def cli_handler(args):
            import getpass
            from .tec_launchpad import config, tec_api
            key = args.key or getpass.getpass("TEC project API key (not echoed): ").strip()
            project = args.project or input("TEC project id (prj_...): ").strip()
            if not key.startswith("") or not project.startswith("prj_"):
                print("expected an API key and a prj_... project id")
                return 2
            try:
                info = tec_api.validate(key, project)
            except Exception as e:
                print(f"validation failed: {e}")
                return 1
            config.set_credentials(key, project)
            print(f"connected: {info['resources']} listings visible; key {config.mask(key)}")
            return 0

        ctx.register_cli_command("tec-connect", "Connect a Theta EdgeCloud project API key",
                                 setup_parser, cli_handler)

    skill = Path(__file__).resolve().parent / "skills" / "tec-launchpad" / "SKILL.md"
    if skill.exists() and callable(getattr(ctx, "register_skill", None)):
        ctx.register_skill("tec-launchpad", skill)

    def sweeper():
        while True:
            try:
                deploy.sweep()
            except Exception:
                pass
            time.sleep(120)

    threading.Thread(target=sweeper, daemon=True, name="tec-launchpad-ttl").start()

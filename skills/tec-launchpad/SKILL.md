---
name: tec-launchpad
description: "Deploy and size open models on Theta EdgeCloud community GPUs."
version: 0.1.0
author: ThetaPollinator Research
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [theta, edgecloud, gpu, deployment, models, pipelines]
---

# TEC Launchpad

Use the Theta EdgeCloud Launchpad plugin to pick an open model that fits live community GPUs,
rent a node, and bootstrap the server. The plugin ships a dashboard (sidebar: **TEC Launchpad**)
and seven tools. This skill is the procedure and the safety rails.

The agent does not create Theta accounts, accept terms, or type credentials into a browser.
It prepares the pages, validates the key the user provides, and never echoes it.

## When to Use

- "Which model should I run on Theta EdgeCloud?"
- "Deploy Qwen / FLUX / Wan / Whisper on a community GPU"
- "What fits a 24 GB card right now and what does it cost?"
- "Build me a pipeline: text to image to video to 3D"
- "Stop my TEC node" / "what is still running?"

## Prerequisites

1. Hermes 1.0+ with the plugin installed and enabled:
   `hermes plugins install ThetaPollinator/tec-launchpad --yes` then enable it in Settings → Plugins.
2. A Theta EdgeCloud account and a project. The user creates both at
   https://www.thetaedgecloud.com/dashboard (account, organization, project).
3. A project API key: Settings → Projects → Create API Key. It is shown once.
4. `ssh-keygen` on PATH (OpenSSH). The plugin creates its own ed25519 key under its data dir.

## Connect (first run)

Ask the user to open the **TEC Launchpad** page and paste the project id (`prj_…`) and API key
into the connect form. The backend validates both against
`GET /v1/projects/{prj}/gpu-resources`, writes `TEC_LAUNCHPAD_KEY` and
`TEC_LAUNCHPAD_PROJECT` to Hermes `.env`, and returns only a masked key.

CLI alternative, for a terminal the user controls:
`hermes tec-connect` (prompts with `getpass`; nothing enters chat).

Never ask for the key in chat. Never print it, log it, or put it in a tool result.

After connecting, build the catalog: press **Refresh catalog**, or
`POST /api/plugins/tec-launchpad/refresh`. The first build fetches Hugging Face boards and
takes a few minutes; later builds reuse the cache.

## Integrations (Options tab)

Two key families, both stored in `$HERMES_HOME/.env`:

- **Project key** (`TEC_LAUNCHPAD_KEY` + `TEC_LAUNCHPAD_PROJECT`): GPU nodes, billing, supply.
- **On-demand key** (`TEC_ONDEMAND_KEY`, mirrored as `THETA_API_KEY`): hosted model APIs and the
  Bearer token for the Theta MCP server.

The Options tab saves and validates each one. Validation is a cheap read:
`GET /v1/projects/{prj}/gpu-resources` for the project key, `GET https://ondemand.thetaedgecloud.com/service/list`
for the on-demand key.

### Hosted MCP

The plugin probes `https://controller.thetaedgecloud.com/mcp` with both keys and reports the
server name and tool list. It does not rewrite `config.yaml`; mount it explicitly:

```bash
hermes mcp add tec --url https://controller.thetaedgecloud.com/mcp --auth header
# x-api-key: <project key>; Authorization: Bearer <on-demand key>
```

New MCP tools appear after `/reload-mcp` and a new session. With only the project key the server
lists 15 tools (GPU nodes, billing); with the on-demand Bearer it lists 19.

## On-demand models (no node)

`tec_ondemand_services` lists what the on-demand key can call: LLM, image, ASR, TTS and other
services with their task types and per-task cost. `tec_ondemand_infer` calls one by alias with a
payload. This is pay-per-request and needs no rented GPU, so it is the right path for a one-off
image, transcript or chat turn inside a larger workflow.

## Follow-on workflows

A deployment that finishes bootstrapping exposes an OpenAI-compatible endpoint.
`tec_endpoint_chat` sends messages to it, so the deployed model becomes a step in a larger
Hermes workflow without editing provider config. Resolve the endpoint from
`tec_deployment_status` (`endpoint` field); a 502 there means the container is still starting.

## Choose a model

Call `tec_catalog_search` with a category and optional VRAM tier, then read three fields:

- `tier` / `min_vram`: the smallest live card cohort that holds the weights plus overhead.
- `nodes` and `price_min`: live supply and the cheapest listing that fits.
- `capability_kind`: `measured` (Artificial Analysis index), `estimated` (LLM absent from AA,
  size-class estimate capped at 42), `modelled` (media/audio/3D proxy). Quote the kind; never
  present a modelled score as a benchmark.

Prefer a model with more than one live node. A 32 GB tier means two RTX 5090-class cards;
a 24 GB tier is the RTX 3090/4090 band and usually the best value.

## Deploy (billable)

1. `tec_plan_deploy` with the model id. It returns the chosen node, hourly price, ceiling,
   TTL and estimated total. Nothing is rented.
2. State the hourly price, the ceiling and the TTL to the user. Get an explicit yes.
3. `tec_deploy_model` with `confirm: true`, `max_price` at or above the listing, and
   `ttl_hours` (default 2, max 24). The plugin refuses:
   - a card below the model's VRAM floor,
   - a ceiling below the current listing,
   - an unknown model or a resource that is no longer listed.
4. `tec_deployment_status` poll: `bootstrap` moves `waiting-for-node → running → done|failed`.
   The SSH endpoint comes from the legacy `/deployment/list` route. The log tail is the
   platform's own words; quote it when something fails.
5. Hand the user the SSH command and the log path. Stop with `tec_stop_deployment` when the
   run ends. A TTL sweeper in the plugin stops expired nodes every two minutes.

Do not deploy more than one node for the same job. List deployments first.

## Pipelines

`tec_pipeline_suggest` returns role-based specs resolved to current models, with stage
runtimes, minutes, cost and peak VRAM. Specs live in `data/pipelines.json` and name roles,
not model ids, so a catalog refresh upgrades them. Edges are validated against each model's
input/output types; a warning means a role cannot feed the next and the spec needs an adapter.

Run a pipeline by deploying its stages in order, reusing one node when peak VRAM fits, or
renting a second node and handing off artifacts through `/root/out/`.

## Refresh

The catalog should be rebuilt daily:
`hermes cron create "15 6 * * *" "Refresh the TEC launchpad catalog" --no-agent --script tec_launchpad_refresh.py`
(or press Refresh in the page). A refresh rewrites `models.json` and `gpu_resources.json` in the
plugin data dir; resolved pipeline ids change when a better model appears, so record the
`resolved_models` list with any artifact you ship.

## Security

- Project keys stay in `$HERMES_HOME/.env`. The page never receives one back.
- The `/connect` route is loopback-only; a remote gateway cannot submit a key.
- Nothing secret goes on a rented node. The host operator has root.
- The plugin's private SSH key stays in `plugin-data/tec-launchpad/ssh/`.
- Spend is never autonomous: `confirm:true`, a ceiling and a TTL are all required.

## Troubleshooting

- `TEC HTTP 403` on gpu-deployments: the key lacks node-management scope. Create a project key
  from the GPU Node page.
- `region is required`: some resources need a region at create. Pick a node whose listing
  shows one.
- `409 max_price_per_hour_usd is below...`: raise the ceiling to the live price; the platform
  enforces it.
- `no live node meets the floor`: re-run the catalog refresh; the listing moved.
- Bootstrap `failed`: read the log tail. A NAT reset on the first SSH handshake is common;
  retry once before declaring the host bad.
- Empty catalog after install: press Refresh (the shipped seed is intentionally small).

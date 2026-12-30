---
name: tec-launchpad
description: "Deploy and size open models on Theta EdgeCloud community GPUs."
version: 0.4.0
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
and sixteen tools. This skill is the procedure and the safety rails.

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

### Model cards: brief description and HF statistics

Every catalog row carries a `description` (first prose paragraph of the Hugging Face model card,
markup stripped, <= 280 chars; `description_source` says whether it came from the model card, a
launchpad curated note, or was generated from HF metadata because the repo is gated and its card
is not readable) and `stats`:

- `downloads_30d` (HF publishes 30-day downloads; `downloads_all_time` is null), `likes`
- `trending_score` (HF trendingScore, max over the trending boards) and `trending_board_rank`
  (position on the global trending board, `#11` etc.)
- `spaces` (Spaces using the model), `created_at`, `last_modified`
- `pipeline_tag`, `library`, `license`, `gated`, `tags`, `params_total`, `used_storage_gb`,
  `files`, `fetched_at`

Quote these with the date of `stats.fetched_at`; they are a snapshot. `tec_catalog_search`
matches the description text too, so a word from the card finds the model. The page shows the
brief on each list row plus a stats line, and the complete stat block in the model detail panel.
`scripts/hf_card.py` fills and caches them (`<data>/hf_card/`, 6 h TTL on stats, README fetched
once); it runs at the end of `build_catalog.py` and `merge_curated.py`.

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

`tec_pipeline_suggest` (and the page's **Pipelines** tab) returns role-based specs resolved to current
models. Specs live in `data/pipelines.json` and name roles, not model ids, so a catalog refresh
upgrades them. Preference lists are honoured in order: `prefer[0]` wins whenever anything matches.

Each resolved pipeline carries:

- `description` (the one-line brief shown on the pipeline card), `creates`, `deliverables`,
  `unit` (what one output is), `goal`, `example`.
- `inputs` (the form fields to collect: key, label, type, required, options) and `asks` (the follow-up
  questions the agent puts to the user one at a time).
- `nodes`: role, label, `produces`, minutes, units, `drive` (how the agent runs that stage on the
  node), and the resolved model with its price and `cost_per_unit_usd`.
- `groups`: the nodes a launch actually rents, one per runtime family (`comfyui`, `vllm`, `audio`,
  `embedding`), each with a representative model, live price, peak VRAM and any `weights` /
  `custom_nodes` the bootstrap must fetch.
- `cost`: `per_unit_usd` (GPU time for one output), `node_hourly_usd` (every rented node standing),
  `compute_usd`, `cold_start_minutes`, `total_for_ttl_usd`. TEC bills the node per hour, so quote
  the hourly and the TTL total, and the per-unit figure as GPU time only.

Pipelines here (10): `image-studio` (Qwen-Image-2.1-Turbo, still / RGBA / edit), `svg-vectorize`
(Unlimited-SVG raster to editable SVG in ComfyUI), `cinematic-world`, `product-turntable`,
`podcast-short`, `listing-walkthrough`, `game-asset`, `voiceover`, `document-intel`, `asset-to-vr`.

### Launch a pipeline (billable)

1. `tec_pipeline_plan` (or the page's **Plan**) with `pipeline_id`, `inputs` and `ttl_hours` prices the
   node groups and the ceilings. It rents nothing. Check `missing_inputs`.
2. `tec_pipeline_launch` with the same inputs, `ttl_hours`, `confirm: true` (and a `max_price` if the
   user set one). The plugin rents one node per group through `deploy`, appends the group's weight
   downloads and custom-node clones to the SSH bootstrap, and records a run in
   `plugin-data/tec-launchpad/runs.json`. A failure part-way stops the nodes it already rented.
3. `tec_pipeline_status` with `run_id` returns the live node states, ssh endpoints, elapsed time,
   spend so far, and the run **brief**.
4. `tec_pipeline_answer` records the user's answers to the open questions (the brief re-renders with
   them). Then drive the stages in order using each stage's `drive` note.
5. `tec_pipeline_stop` stops every node in the run.

The brief is the handoff to the chat: the page's **Open in chat** button sends it to the Hermes
composer (or copies it when the composer is unreachable); it is also what the agent reads when asked
to run a pipeline. The agent asks the remaining `asks` one at a time before producing anything.

Plan for multi-node pipelines: each extra group (e.g. a vLLM node next to the ComfyUI node) is a
second hourly bill. An LLM stage can instead be done through `tec_ondemand_infer` to keep it to one
node; say so when quoting cost.

## Refresh

The catalog should be rebuilt daily:
`hermes cron create "15 6 * * *" "Refresh the TEC launchpad catalog" --no-agent --script tec_launchpad_refresh.py`
(or press Refresh in the page). A refresh rewrites `models.json` and `gpu_resources.json` in the
plugin data dir; resolved pipeline ids change when a better model appears, so record the
`resolved_models` list with any artifact you ship. `scripts/build_catalog.py` ends by merging
`scripts/curated_models.json` (models the HF boards never surface, e.g. `Qwen/Qwen-Image-2.1-Turbo`,
`baidu/Unlimited-SVG`, `Comfy-Org/Krea-2`); to re-merge without a full rebuild run
`python scripts/merge_curated.py` with `TEC_LAUNCHPAD_DATA` pointing at the plugin data dir. Card descriptions and HF stats refresh with the build (`scripts/hf_card.py`); force them with `python scripts/hf_card.py --refresh`, or recompute descriptions from the cached READMEs only with `--redescribe`.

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

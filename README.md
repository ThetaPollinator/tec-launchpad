# TEC Launchpad

![TEC Launchpad](assets/cover.png)

A Hermes plugin and skill for launching open-weight models on Theta EdgeCloud community GPUs.
It ships a catalog sized to the live board, role-based creation pipelines, and guarded
one-click deployment that rents a node on the user's own TEC project and bootstraps the server.

Not affiliated with or endorsed by Theta Labs. "Theta EdgeCloud" is used descriptively.

## What it does

- **Catalog cards** — every model row shows a one-line brief from its Hugging Face model card
  (markup stripped, <= 280 chars) and its full public HF stats: downloads (last 30 days), likes,
  HF trending score and global trending board rank, Spaces using it, created and last-modified
  dates, pipeline tag, library, licence, gated flag, safetensors parameter total, repo storage,
  file count and tags. The detail panel is the full card; the list row carries the brief plus a
  stats line. Gated repos whose card cannot be read get a one-line summary generated from HF
  metadata and labelled as such. Stats come from `scripts/hf_card.py` (cached, 6 h TTL) and
  refresh with the catalog.
- **Catalog** — Hugging Face models filtered to what fits single community cards (4–32 GB),
  ranked by trending, adoption and capability, with live node counts and prices. Rebuilt on
  demand and daily.
- **Pipelines** — ten role-based specs, each with a one-line `description` on its card. Each says what it can create, what it delivers, the
  inputs to collect, the questions the agent will ask, and two costs: per unit (GPU time for one
  output) and per node-hour (what stands rented). Each role resolves to the best current model,
  so a refresh upgrades the pipeline without edits; preference lists are honoured in order.
  `image-studio` resolves to Qwen-Image-2.1-Turbo (still, RGBA, edit) and `svg-vectorize` to
  baidu/Unlimited-SVG (raster to editable SVG in ComfyUI); the rest cover cinematic world,
  product turntable, podcast short, listing walkthrough, game asset, voiceover, document
  intelligence and asset to WebXR.
- **Pipeline runs** — the Pipelines tab takes your input, prices the nodes a launch would rent
  (Plan, rents nothing), then Launch rents one node per runtime family, appends the group's
  weight downloads and custom-node clones to the SSH bootstrap, and records a run ledger.
  **Open in chat** drops the run brief into the Hermes composer: the agent tells you what the
  pipeline can make and the state of your nodes, asks the pipeline's follow-up questions one at
  a time, and drives the stages.
- **Deploy** — rents one node, installs the runtime over SSH, reports status and log, and
  stops at a TTL. Requires a typed confirmation and a hard hourly ceiling.
- **Onboarding** — walks the user through account → project → API key. The human creates the
  account and key; the plugin validates and stores them in Hermes `.env`, never returning them.

## Install

```bash
hermes plugins install ThetaPollinator/tec-launchpad --yes
hermes plugins enable tec-launchpad
```

Restart the desktop app, then Settings → Plugins → enable the desktop half (it ships opt-in),
and open **TEC Launchpad** in the sidebar. The bundled skill is `tec-launchpad`.

CLI connect (no key in chat):

```bash
hermes tec-connect
```


## Integrations

The Options tab manages three surfaces, all writing to `$HERMES_HOME/.env`:

- Project key (`TEC_LAUNCHPAD_KEY`, `TEC_LAUNCHPAD_PROJECT`) for GPU nodes and billing.
- On-demand key (`TEC_ONDEMAND_KEY`, mirrored as `THETA_API_KEY`) for hosted model APIs.
- Theta MCP server status; the plugin probes `https://controller.thetaedgecloud.com/mcp`
  and reports the tool list (15 with a project key, 19 with the on-demand Bearer).

Tools added for follow-on workflows: `tec_ondemand_services`, `tec_ondemand_infer`,
`tec_mcp_status`, `tec_endpoint_chat` (chat with a deployed model through its
OpenAI-compatible endpoint).

Pipeline tools: `tec_pipeline_suggest` (what each pipeline can create, inputs, asks, costs,
groups), `tec_pipeline_plan` (dry run), `tec_pipeline_launch` (confirm-gated, rents the
groups), `tec_pipeline_status` (live roll-up plus the brief), `tec_pipeline_answer` (record the
user's answers, re-render the brief), `tec_pipeline_stop` (stop every node in the run).

## Architecture

```
plugin.yaml                  Hermes plugin manifest (tools)
__init__.py                  register(): tools, /tec command, hermes tec-connect, skill, TTL sweeper
tec_launchpad/config.py      .env secrets, plugin data dir, SSH key, ledger
tec_launchpad/tec_api.py     controller client (supply, deploy, stop, legacy SSH endpoint)
tec_launchpad/catalog.py     catalog + live supply queries
tec_launchpad/pipelines.py   role-based spec resolver: stages, node groups, per-unit and hourly cost
tec_launchpad/runs.py        pipeline runs: preview, launch (rent the groups), status/spend, brief, Q&A
tec_launchpad/deploy.py      provision, bootstrap over SSH (optional extra_bootstrap), TTL sweep
tec_launchpad/tools.py       agent tool schemas and handlers
dashboard/plugin_api.py      REST backend at /api/plugins/tec-launchpad
desktop/plugin.js            Desktop page: catalog, pipelines, deployments, onboarding
skills/tec-launchpad/        Bundled procedure
scripts/                     HF harvest, supply pull, catalog build, update_all
data/pipelines.json          Pipeline specs (inputs, asks, stage drive notes, weights, units)
scripts/curated_models.json  Curated models the HF boards never surface (merged by merge_curated.py)
```

The page never holds a key. `POST /connect` is loopback-only, validates against the controller
and writes `TEC_LAUNCHPAD_KEY` / `TEC_LAUNCHPAD_PROJECT` to `$HERMES_HOME/.env`.

## Build the catalog

```bash
TEC_LAUNCHPAD_DATA=<plugin-data-dir> python scripts/update_all.py
```

Without the env var it writes to `./data`. The plugin's Refresh button runs the same script into
its own data dir.

## Spend safety

- `confirm:true` is mandatory; the backend refuses otherwise.
- The hourly ceiling is enforced by the platform and pre-checked locally.
- TTL defaults to 2 hours, max 24. A sweeper stops expired nodes every two minutes; nodes also
  carry an `expires` field in the ledger.
- A card below the model's VRAM floor is refused before any API call.

## Status

0.4.0. Tested offline (`tests/test_core.py`, `tests/plugin_registration.mjs`) and through the
FastAPI test client: catalog with curated entries (142 models), ten pipelines resolved with
groups and costs, plan (rents nothing), launch confirm gate, run ledger, brief and answers,
stop. Pipeline launch was exercised against a stubbed deploy, not a billed node; the deploy
path itself is the one validated in the TEC Model Launchpad build. Launching a real run needs
the user's confirm in the page or `confirm: true` from the agent after quoting the hourly.

## Roadmap

- Per-stage artifact handoff between nodes in a multi-node run (currently each stage is driven
  by the agent on its own node).
- ComfyUI workflow JSON binder so the image/video/3D stage drive notes become one-click graphs.
- Measured capability for media models from arena data.
- Publish to the Hermes plugin catalog.

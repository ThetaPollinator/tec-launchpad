# Security

## Secret handling

- Project API keys are written to `$HERMES_HOME/.env` as `TEC_LAUNCHPAD_KEY` and
  `TEC_LAUNCHPAD_PROJECT`; the on-demand key as `TEC_ONDEMAND_KEY` (also `THETA_API_KEY` for the
  official MCP package). They are never returned by an endpoint or a tool.
- `POST /api/plugins/tec-launchpad/connect` accepts a key only from loopback
  (`127.0.0.1`, `::1`) and returns a masked value.
- The desktop page uses `type=password` for the key and clears the field after submit.
- The plugin's SSH private key lives in `plugin-data/tec-launchpad/ssh/` and is never exported.
- No secret is placed in deployment env vars; the legacy `/deployment/list` route exposes them.

## Spend controls

- `confirm:true` required on every deploy.
- Hard `max_price_per_hour_usd` passed to the platform and pre-checked against the live listing.
- VRAM floor enforced before provisioning.
- TTL default 2h, max 24h. `sweep()` runs every two minutes in the plugin and stops expired
  deployments. The ledger records `expires` so a restart does not forget.

## Trust boundary

The plugin talks to `controller.thetaedgecloud.com` only. It does not proxy model traffic.
Rented community nodes are third-party hardware: assume root on the host, no SLA, and an
ephemeral disk. Do not place credentials or customer data on them.

## Reporting

Open an issue at https://github.com/ThetaPollinator/tec-launchpad/issues for security-relevant
bugs. Do not include keys, project ids, or node IPs in a public issue.

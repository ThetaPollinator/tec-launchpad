// TEC Launchpad — Hermes desktop page.
// Plain ESM, no build step. UI uses jsx() because the file loads uncompiled.
import React, { useEffect, useState } from "react";
import { jsx } from "react/jsx-runtime";
import { ROUTES_AREA, SIDEBAR_NAV_AREA, PALETTE_AREA } from "@hermes/plugin-sdk";

const S = {
  page: { padding: "18px 22px", display: "flex", flexDirection: "column", gap: 14, height: "100%", overflow: "auto" },
  row: { display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" },
  card: { background: "var(--ui-bg-card)", border: "1px solid var(--ui-stroke-secondary)", borderRadius: 10, padding: 14 },
  muted: { color: "var(--ui-text-secondary)", fontSize: 12 },
  dim: { color: "var(--ui-text-quaternary)", fontSize: 11 },
  h1: { fontSize: 18, fontWeight: 650, margin: 0 },
  h2: { fontSize: 13, fontWeight: 650, margin: 0 },
  mono: { fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" },
  chip: { border: "1px solid var(--ui-stroke-secondary)", borderRadius: 999, padding: "3px 9px", fontSize: 11, color: "var(--ui-text-secondary)" },
  input: { padding: "7px 9px", borderRadius: 8, border: "1px solid var(--ui-stroke-secondary)", background: "var(--ui-surface-background)", color: "var(--ui-text-primary)", fontSize: 12, outline: "none" },
};
const CAT_LABEL = { llm: "LLM", vlm: "Vision-language", image: "Image", video: "Video", "3d": "3D", audio: "Audio", vision: "Vision", embedding: "Embedding", ocr: "OCR", classifier: "Classifier" };
const CATS = ["", "llm", "vlm", "image", "video", "3d", "audio", "vision", "embedding", "ocr", "classifier"];
const usd = (n) => (n == null ? "—" : "$" + Number(n).toFixed(3).replace(/0+$/, "").replace(/\.$/, ""));
const tabStyle = (on) => ({ padding: "6px 12px", borderRadius: 8, fontSize: 12, cursor: "pointer", border: "1px solid " + (on ? "var(--ui-accent)" : "transparent"), background: on ? "var(--ui-bg-elevated)" : "transparent", color: on ? "var(--ui-text-primary)" : "var(--ui-text-secondary)" });
const btnStyle = (primary) => ({ padding: "7px 12px", borderRadius: 8, fontSize: 12, cursor: "pointer", border: "1px solid " + (primary ? "var(--ui-accent)" : "var(--ui-stroke-secondary)"), background: primary ? "var(--ui-accent)" : "transparent", color: primary ? "var(--ui-bg-card)" : "var(--ui-text-primary)", fontWeight: primary ? 600 : 400 });

function Chip({ children, tone }) {
  return jsx("span", { style: { ...S.chip, color: tone || "var(--ui-text-secondary)" }, children });
}
function Field({ label, children }) {
  return jsx("label", { style: { display: "flex", flexDirection: "column", gap: 4, fontSize: 11, color: "var(--ui-text-secondary)" }, children: [label, children] });
}
function StepRow({ s, i }) {
  return jsx("div", { style: { ...S.muted, display: "flex", gap: 8 }, children: [
    jsx("span", { style: { ...S.mono, color: "var(--ui-text-quaternary)" }, children: String(i + 1).padStart(2, "0") }),
    jsx("div", { children: [
      jsx("div", { style: { color: "var(--ui-text-primary)" }, children: s.title }),
      jsx("div", { children: s.detail }),
      s.url ? jsx("a", { href: s.url, target: "_blank", rel: "noreferrer", style: { color: "var(--ui-accent)", fontSize: 11 }, children: s.url }) : null,
    ] }),
  ] });
}
function ModelRow({ m, active, onOpen }) {
  const style = { ...S.card, padding: "10px 12px", cursor: "pointer", borderColor: active ? "var(--ui-accent)" : "var(--ui-stroke-secondary)" };
  return jsx("div", { onClick: () => onOpen(m), style, children: [
    jsx("div", { style: S.row, children: [
      jsx("span", { style: { fontSize: 10, letterSpacing: ".06em", textTransform: "uppercase", color: "var(--ui-text-quaternary)" }, children: CAT_LABEL[m.category] || m.category }),
      jsx("div", { style: { fontWeight: 600, fontSize: 13, marginRight: "auto", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }, children: m.name }),
      jsx(Chip, { children: m.tier }),
      jsx(Chip, { children: m.nodes + " nodes" }),
      jsx(Chip, { children: usd(m.price_min) + "/hr" }),
    ] }),
    jsx("div", { style: { ...S.dim, marginTop: 4 }, children: (m.use_cases || []).join(" · ") }),
  ] });
}
function StageRow({ n, i, onOpen }) {
  return jsx("div", { style: { ...S.row, fontSize: 12 }, children: [
    jsx("span", { style: { ...S.mono, color: "var(--ui-text-quaternary)", width: 22 }, children: String(i + 1).padStart(2, "0") }),
    jsx("span", { style: { color: "var(--ui-text-secondary)", width: 100 }, children: n.label }),
    jsx("span", { style: { fontWeight: 550, marginRight: "auto" }, children: n.model ? n.model.name : "no model" }),
    n.model ? jsx(Chip, { children: n.model.tier + " · " + n.model.runtime }) : null,
    n.model ? jsx("button", { style: btnStyle(false), onClick: () => onOpen(n.model), children: "Open" }) : null,
  ] });
}
function PipeCard({ p, onOpen }) {
  const stages = p.nodes.map((n, i) => jsx(StageRow, { key: String(i), n, i, onOpen }));
  return jsx("div", { style: S.card, children: [
    jsx("div", { style: S.row, children: [
      jsx("div", { style: { fontWeight: 650, fontSize: 14, marginRight: "auto" }, children: p.name }),
      jsx(Chip, { children: p.estimate.peak_vram_gb + "GB peak" }),
      jsx(Chip, { children: p.estimate.minutes + " min" }),
      jsx(Chip, { children: usd(p.estimate.cost_usd) }),
      jsx(Chip, { children: (p.outputs || []).join(" + ") }),
    ] }),
    jsx("div", { style: { ...S.muted, fontSize: 12, margin: "4px 0 8px" }, children: p.goal }),
    jsx("div", { style: { display: "grid", gap: 4 }, children: stages }),
    p.warnings && p.warnings.length ? jsx("div", { style: { ...S.dim, marginTop: 6 }, children: p.warnings.join(" · ") }) : null,
  ] });
}
function DepRow({ d, onStop }) {
  return jsx("div", { style: { borderTop: "1px solid var(--ui-stroke-secondary)", paddingTop: 8 }, children: [
    jsx("div", { style: S.row, children: [
      jsx("span", { style: { ...S.mono, fontSize: 11 }, children: d.id }),
      jsx("span", { style: { fontWeight: 600 }, children: d.model_name || d.model_id }),
      jsx(Chip, { children: d.bootstrap || d.status || "created" }),
      jsx(Chip, { children: d.gpu || "" }),
      jsx(Chip, { children: usd(d.price_per_hour_usd) + "/hr" }),
      jsx("span", { style: { ...S.dim, marginLeft: "auto" }, children: d.expires ? "expires " + new Date(d.expires).toLocaleTimeString() : "" }),
      jsx("button", { style: btnStyle(false), onClick: () => onStop(d.id), children: "Stop" }),
    ] }),
    d.ssh_host ? jsx("div", { style: { ...S.dim, marginTop: 3 }, children: "ssh -p " + d.ssh_port + " root@" + d.ssh_host + " · log: plugin-data/tec-launchpad/logs/" + d.id + ".log" }) : null,
  ] });
}

function Page({ ctx }) {
  const [summary, setSummary] = useState(null);
  const [tab, setTab] = useState("catalog");
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [sort, setSort] = useState("launch");
  const [rows, setRows] = useState([]);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [pipes, setPipes] = useState([]);
  const [deps, setDeps] = useState([]);
  const [plan, setPlan] = useState(null);
  const [resource, setResource] = useState("");
  const [ceiling, setCeiling] = useState("");
  const [ttl, setTtl] = useState("2");
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [onboard, setOnboard] = useState(null);
  const [keyInput, setKeyInput] = useState("");
  const [projectInput, setProjectInput] = useState("");
  const [odKey, setOdKey] = useState("");
  const [odBusy, setOdBusy] = useState("");
  const [services, setServices] = useState([]);
  const [mcp, setMcp] = useState(null);
  const [mcpBusy, setMcpBusy] = useState("");

  const call = (path, opts) => ctx.rest(path, opts || {});

  async function loadSummary() {
    try {
      const s = await call("/summary");
      setSummary(s);
      setDeps(s.deployments || []);
      setOnboard(s.connected ? null : await call("/onboarding"));
    } catch (e) { setNotice(String(e.message || e)); }
  }
  async function loadCatalog() {
    try {
      const url = "/catalog?q=" + encodeURIComponent(q) + "&category=" + encodeURIComponent(cat) + "&sort=" + sort + "&limit=60&live_only=true";
      const r = await call(url);
      setRows(r.models || []);
    } catch (e) { setNotice(String(e.message || e)); }
  }
  async function loadDeps() {
    try { const r = await call("/deployments"); setDeps(r.deployments || []); } catch (e) { /* silent */ }
  }

  useEffect(() => {
    loadSummary();
    call("/pipelines").then(r => setPipes(r.pipelines || [])).catch(() => {});
  }, []);
  useEffect(() => { if (summary && summary.connected) loadCatalog(); }, [q, cat, sort, summary && summary.connected]);
  useEffect(() => {
    const t = setInterval(() => { if (tab === "nodes") loadDeps(); }, 15000);
    return () => clearInterval(t);
  }, [tab]);

  async function openModel(m) {
    setSelected(m); setDetail(null); setPlan(null); setConfirm(false); setNotice("");
    try {
      const d = await call("/model/" + encodeURIComponent(m.id));
      setDetail(d);
      const best = (d.nodes || [])[0];
      setResource(best ? best.resource_id : "");
      setCeiling(best ? (Number(best.price_per_hour_usd) * 1.15).toFixed(3) : "");
    } catch (e) { setNotice(String(e.message || e)); }
  }
  async function preview() {
    if (!selected) return;
    setBusy("plan");
    try {
      const r = await call("/plan", { method: "POST", body: { model_id: selected.id, resource_id: resource || undefined, max_price: ceiling ? Number(ceiling) : undefined, ttl_hours: Number(ttl) || 2 } });
      if (r.ok === false) throw new Error(r.error);
      setPlan(r.plan);
    } catch (e) { setNotice(String(e.message || e)); }
    setBusy("");
  }
  async function launch() {
    if (!selected || !confirm) return;
    setBusy("deploy");
    try {
      const r = await call("/deploy", { method: "POST", body: { model_id: selected.id, resource_id: resource || undefined, max_price: ceiling ? Number(ceiling) : undefined, ttl_hours: Number(ttl) || 2, confirm: true } });
      if (r.ok === false) throw new Error(r.error);
      setNotice("Rented " + r.deployment.id + " · bootstrapping over SSH");
      setConfirm(false);
      await loadDeps();
      setTab("nodes");
    } catch (e) { setNotice(String(e.message || e)); }
    setBusy("");
  }
  async function stopDep(id) {
    try { await call("/stop", { method: "POST", body: { id } }); await loadDeps(); }
    catch (e) { setNotice(String(e.message || e)); }
  }
  async function connect() {
    setBusy("connect");
    try {
      const r = await call("/connect", { method: "POST", body: { api_key: keyInput, project_id: projectInput } });
      if (r.ok === false) throw new Error(r.error);
      setKeyInput(""); setProjectInput("");
      await loadSummary(); await loadCatalog();
      setNotice("Connected · " + r.resources + " listings visible");
    } catch (e) { setNotice(String(e.message || e)); }
    setBusy("");
  }
  async function refresh() {
    setBusy("refresh");
    try { await call("/refresh", { method: "POST" }); setNotice("Catalog refresh started in the background"); }
    catch (e) { setNotice(String(e.message || e)); }
    setBusy("");
  }
  async function saveOndemand() {
    setOdBusy("save");
    try {
      const r = await call("/connect/ondemand", { method: "POST", body: { api_key: odKey } });
      if (r.ok === false) throw new Error(r.error);
      setOdKey(""); setServices([]);
      await loadSummary();
      const s = await call("/ondemand/services");
      setServices(s.services || []);
      setNotice("On-demand key saved · " + (s.count || 0) + " services visible");
    } catch (e) { setNotice(String(e.message || e)); }
    setOdBusy("");
  }
  async function loadServices() {
    setOdBusy("list");
    try { const s = await call("/ondemand/services"); setServices(s.services || []); }
    catch (e) { setNotice(String(e.message || e)); }
    setOdBusy("");
  }
  async function probeMcp() {
    setMcpBusy("probe");
    try { const r = await call("/mcp/probe"); if (r.ok === false) throw new Error(r.error); setMcp(r); }
    catch (e) { setMcp({ error: String(e.message || e) }); }
    setMcpBusy("");
  }

  const header = jsx("div", { style: S.row, children: [
    jsx("div", { style: { marginRight: "auto" }, children: [
      jsx("div", { style: S.h1, children: "Theta EdgeCloud Launchpad" }),
      jsx("div", { style: S.dim, children: "Open models sized to live community GPUs. Deploy is billable and TTL-capped." }),
    ] }),
    summary ? jsx(Chip, { tone: summary.connected ? "var(--ui-green)" : undefined, children: summary.connected ? "connected" : "not connected" }) : null,
    summary ? jsx(Chip, { children: summary.models + " models" }) : null,
    summary ? jsx(Chip, { children: summary.nodes + " live nodes" }) : null,
    summary && summary.median_price ? jsx(Chip, { children: usd(summary.median_price) + "/hr median" }) : null,
    jsx("button", { style: btnStyle(false), onClick: refresh, disabled: busy === "refresh", children: busy === "refresh" ? "Refreshing…" : "Refresh catalog" }),
  ] });

  const steps = onboard ? (onboard.steps || []).map((s, i) => jsx(StepRow, { key: s.id, s, i })) : [];
  const onboarding = onboard ? jsx("div", { style: S.card, children: [
    jsx("div", { style: S.h2, children: "Connect a Theta EdgeCloud project" }),
    jsx("div", { style: { ...S.muted, margin: "6px 0 10px" }, children: "You create the account, project and API key. The agent can open the pages and guide you, but cannot accept terms or create credentials for you." }),
    jsx("div", { style: { display: "grid", gap: 6, marginBottom: 12 }, children: steps }),
    jsx("div", { style: { ...S.row, alignItems: "flex-end" }, children: [
      jsx(Field, { label: "Project id (prj_…)", children: jsx("input", { style: { ...S.input, width: 260 }, value: projectInput, onChange: (e) => setProjectInput(e.target.value), placeholder: "prj_…" }) }),
      jsx(Field, { label: "Project API key", children: jsx("input", { style: { ...S.input, width: 300 }, type: "password", value: keyInput, onChange: (e) => setKeyInput(e.target.value), placeholder: "paste once; stored in Hermes .env" }) }),
      jsx("button", { style: btnStyle(true), onClick: connect, disabled: busy === "connect" || !keyInput || !projectInput, children: busy === "connect" ? "Validating…" : "Connect" }),
    ] }),
  ] }) : null;

  const tabButtons = ["catalog", "pipelines", "nodes", "options"].map(t =>
    jsx("button", { key: t, style: tabStyle(tab === t), onClick: () => { setTab(t); if (t === "nodes") loadDeps(); if (t === "options") loadServices(); }, children: t[0].toUpperCase() + t.slice(1) }));
  const tabBar = jsx("div", { style: { ...S.row, gap: 6 }, children: tabButtons });
  const noticeBar = notice ? jsx("div", { style: { ...S.card, padding: "8px 12px", fontSize: 12 }, children: notice }) : null;

  const modelRows = rows.map(m => jsx(ModelRow, { key: m.id, m, active: selected && selected.id === m.id, onOpen: openModel }));
  const empty = !rows.length ? jsx("div", { style: { ...S.card, ...S.muted }, children: summary && !summary.connected ? "Connect a project to load the catalog." : "No model matches those filters." }) : null;
  const catOptions = CATS.map(c => jsx("option", { key: c, value: c, children: c ? CAT_LABEL[c] : "All categories" }));
  const sortOptions = [["launch", "Launch score"], ["trending", "Trending"], ["popularity", "Downloads"], ["capability", "Capability"], ["new", "Newest"]]
    .map(([v, l]) => jsx("option", { key: v, value: v, children: l }));

  const list = jsx("div", { children: [
    jsx("div", { style: { ...S.row, marginBottom: 10 }, children: [
      jsx("input", { style: { ...S.input, flex: 1, minWidth: 180 }, placeholder: "Search model, author, use case…", value: q, onChange: (e) => setQ(e.target.value) }),
      jsx("select", { style: S.input, value: cat, onChange: (e) => setCat(e.target.value), children: catOptions }),
      jsx("select", { style: S.input, value: sort, onChange: (e) => setSort(e.target.value), children: sortOptions }),
    ] }),
    jsx("div", { style: { display: "grid", gap: 6 }, children: modelRows }),
    empty,
  ] });

  const nodeOptions = detail ? detail.nodes.map(n => jsx("option", { key: n.resource_id, value: n.resource_id, children: [n.gpu_model.replace("NVIDIA-GeForce-", ""), (n.gpu_memory_mb / 1024).toFixed(0) + "GB", (n.region || "").replace(/_/g, " "), usd(n.price_per_hour_usd) + "/hr"].join(" · ") })) : [];
  const onNode = (e) => {
    setResource(e.target.value);
    const n = detail.nodes.find(x => x.resource_id === e.target.value);
    if (n) setCeiling((Number(n.price_per_hour_usd) * 1.15).toFixed(3));
  };
  const detailBox = detail ? jsx("div", { style: S.card, children: [
    jsx("div", { style: { fontSize: 15, fontWeight: 650 }, children: detail.model.name }),
    jsx("div", { style: S.dim, children: detail.model.id + " · " + (detail.model.license || "") }),
    jsx("div", { style: { ...S.row, margin: "8px 0" }, children: [
      jsx(Chip, { children: detail.model.fit.tier }),
      jsx(Chip, { children: detail.model.params_b + "B" }),
      jsx(Chip, { children: detail.model.capability.kind + " " + Math.round(detail.model.capability.score) }),
    ] }),
    jsx("div", { style: { ...S.muted, fontSize: 12, marginBottom: 8 }, children: detail.model.capability.source }),
    jsx(Field, { label: "Node", children: jsx("select", { style: S.input, value: resource, onChange: onNode, children: nodeOptions }) }),
    jsx("div", { style: { ...S.row, marginTop: 8 }, children: [
      jsx(Field, { label: "Max $/hr", children: jsx("input", { style: { ...S.input, width: 110 }, value: ceiling, onChange: (e) => setCeiling(e.target.value) }) }),
      jsx(Field, { label: "Auto-stop (h)", children: jsx("input", { style: { ...S.input, width: 90 }, value: ttl, onChange: (e) => setTtl(e.target.value) }) }),
      jsx("button", { style: btnStyle(false), onClick: preview, disabled: busy === "plan", children: busy === "plan" ? "Checking…" : "Preview" }),
    ] }),
    plan ? jsx("div", { style: { ...S.muted, fontSize: 12, marginTop: 8 }, children: [
      jsx("div", { children: "Est. total " + usd(plan.estimated_total_usd) + " for " + plan.ttl_hours + "h on " + plan.resource.gpu_model }),
      jsx("div", { children: "Runtime " + plan.model.runtime + " · image " + plan.image }),
    ] }) : null,
    jsx("label", { style: { ...S.dim, display: "flex", gap: 6, alignItems: "center", margin: "10px 0 6px" }, children: [
      jsx("input", { type: "checkbox", checked: confirm, onChange: (e) => setConfirm(e.target.checked) }),
      "I understand this rents a real node and bills hourly",
    ] }),
    jsx("button", { style: { ...btnStyle(true), width: "100%", opacity: confirm ? 1 : 0.5 }, onClick: launch, disabled: !confirm || busy === "deploy", children: busy === "deploy" ? "Renting…" : "Deploy on my TEC account" }),
    jsx("div", { style: { ...S.dim, marginTop: 8 }, children: "Provisioning is real. Bootstrap runs over SSH and can take several minutes." }),
  ] }) : jsx("div", { style: { ...S.card, ...S.muted }, children: "Select a model to see live nodes and deploy options." });

  const catalogTab = jsx("div", { style: { display: "grid", gridTemplateColumns: "minmax(0,1.15fr) minmax(320px,0.85fr)", gap: 12, alignItems: "start" }, children: [
    list,
    jsx("div", { style: { position: "sticky", top: 0 }, children: detailBox }),
  ] });

  const pipeCards = pipes.map(p => jsx(PipeCard, { key: p.id, p, onOpen: (m) => { setTab("catalog"); openModel(m); } }));
  const pipelineTab = jsx("div", { style: { display: "grid", gap: 10 }, children: pipeCards });

  const depRows = deps.map(d => jsx(DepRow, { key: d.id, d, onStop: stopDep }));
  const nodesTab = jsx("div", { style: S.card, children: [
    jsx("div", { style: { ...S.row, marginBottom: 8 }, children: [
      jsx("div", { style: { ...S.h2, marginRight: "auto" }, children: "My deployments" }),
      jsx("button", { style: btnStyle(false), onClick: loadDeps, children: "Refresh" }),
    ] }),
    !deps.length ? jsx("div", { style: S.muted, children: "No deployments yet." }) : null,
    jsx("div", { style: { display: "grid", gap: 6 }, children: depRows }),
  ] });

  const integ = (summary && summary.integrations) || {};
  const serviceRows = services.slice(0, 12).map(s => jsx("div", { key: s.alias || s.id, style: { ...S.row, fontSize: 12, borderTop: "1px solid var(--ui-stroke-secondary)", paddingTop: 5 }, children: [
    jsx("span", { style: { fontWeight: 600, width: 190 }, children: s.name }),
    jsx("span", { style: { ...S.mono, ...S.dim, width: 200 }, children: s.alias }),
    jsx(Chip, { children: (s.tasks || []).join(", ") }),
    jsx("span", { style: { ...S.dim, marginLeft: "auto" }, children: s.workload || "" }),
  ] }));
  const projectCard = jsx("div", { style: S.card, children: [
    jsx("div", { style: { ...S.row, marginBottom: 6 }, children: [
      jsx("div", { style: { ...S.h2, marginRight: "auto" }, children: "Project key (GPU nodes and billing)" }),
      jsx(Chip, { tone: integ.project ? "var(--ui-green)" : undefined, children: integ.project ? "connected" : "not connected" }),
    ] }),
    jsx("div", { style: S.muted, children: "Used to list supply, rent nodes and bootstrap models. Stored in Hermes .env as TEC_LAUNCHPAD_KEY." }),
    integ.project_key ? jsx("div", { style: { ...S.dim, marginTop: 4 }, children: "key " + integ.project_key }) : null,
  ] });
  const odCard = jsx("div", { style: S.card, children: [
    jsx("div", { style: { ...S.row, marginBottom: 6 }, children: [
      jsx("div", { style: { ...S.h2, marginRight: "auto" }, children: "On-demand API key (hosted model APIs)" }),
      jsx(Chip, { tone: integ.ondemand ? "var(--ui-green)" : undefined, children: integ.ondemand ? "saved " + integ.ondemand_key : "not set" }),
    ] }),
    jsx("div", { style: S.muted, children: "For Theta on-demand services (LLM, image, ASR, TTS) and as the Bearer token for the hosted MCP server. Stored as TEC_ONDEMAND_KEY and THETA_API_KEY in Hermes .env." }),
    jsx("div", { style: { ...S.row, marginTop: 8 }, children: [
      jsx("input", { style: { ...S.input, flex: 1, minWidth: 240 }, type: "password", placeholder: "paste on-demand key; stored in .env", value: odKey, onChange: (e) => setOdKey(e.target.value) }),
      jsx("button", { style: btnStyle(true), onClick: saveOndemand, disabled: odBusy === "save" || !odKey, children: odBusy === "save" ? "Checking…" : "Save & test" }),
      jsx("button", { style: btnStyle(false), onClick: loadServices, disabled: odBusy === "list" || !integ.ondemand, children: odBusy === "list" ? "Loading…" : "List services" }),
    ] }),
    serviceRows.length ? jsx("div", { style: { display: "grid", gap: 4, marginTop: 10 }, children: serviceRows }) : null,
  ] });
  const mcpCard = jsx("div", { style: S.card, children: [
    jsx("div", { style: { ...S.row, marginBottom: 6 }, children: [
      jsx("div", { style: { ...S.h2, marginRight: "auto" }, children: "Theta EdgeCloud MCP server" }),
      jsx(Chip, { children: integ.mcp_url || "https://controller.thetaedgecloud.com/mcp" }),
      jsx("button", { style: btnStyle(false), onClick: probeMcp, disabled: mcpBusy === "probe", children: mcpBusy === "probe" ? "Probing…" : "Probe" }),
    ] }),
    jsx("div", { style: S.muted, children: "The hosted MCP exposes GPU node and billing tools; with the on-demand Bearer it also exposes inference tools. Probe proves the connection without changing config." }),
    mcp ? jsx("div", { style: { ...S.muted, marginTop: 8 }, children: mcp.error ? jsx("span", { style: { color: "var(--ui-red)" }, children: mcp.error }) : [
      jsx("div", { children: "server " + ((mcp.server && mcp.server.name) || "?") + " · " + mcp.tool_count + " tools" }),
      jsx("div", { style: { ...S.dim, marginTop: 4 }, children: (mcp.tools || []).slice(0, 24).join(", ") }),
    ] }) : null,
    jsx("div", { style: { ...S.dim, marginTop: 8 }, children: "To mount it in Hermes: hermes mcp add tec --url " + (integ.mcp_url || "https://controller.thetaedgecloud.com/mcp") + " --auth header  (send x-api-key: project key and Authorization: Bearer on-demand key). New MCP tools appear after /reload-mcp and a new session." }),
  ] });
  const optionsTab = jsx("div", { style: { display: "grid", gap: 12 }, children: [projectCard, odCard, mcpCard] });

  const body = onboarding ? null : (tab === "catalog" ? catalogTab : tab === "pipelines" ? pipelineTab : tab === "options" ? optionsTab : nodesTab);
  return jsx("div", { style: S.page, children: [header, noticeBar, onboarding, onboarding ? null : tabBar, body] });
}

export default {
  id: "tec-launchpad",
  name: "Theta EdgeCloud Launchpad",
  register(ctx) {
    ctx.register({ id: "tec-page", area: ROUTES_AREA, data: { path: "/tec-launchpad" }, render: () => jsx(Page, { ctx }) });
    ctx.register({ id: "tec-nav", area: SIDEBAR_NAV_AREA, data: { path: "/tec-launchpad", label: "TEC Launchpad", codicon: "rocket" } });
    ctx.register({ id: "tec-palette", area: PALETTE_AREA, data: { id: "tec-launchpad.open", title: "Open TEC Launchpad", run: () => ctx.navigate("/tec-launchpad") } });
  },
};

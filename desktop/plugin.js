// TEC Launchpad — Hermes desktop page.
// Plain ESM, no build step. UI uses jsx() because the file loads uncompiled.
import React, { useEffect, useState } from "react";
import { jsx } from "react/jsx-runtime";
import { ROUTES_AREA, SIDEBAR_NAV_AREA, PALETTE_AREA, host } from "@hermes/plugin-sdk";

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
const fmtCount = (n) => {
  if (n == null) return "—";
  const a = Math.abs(Number(n));
  const t = (x) => String(Number(x.toFixed(1)));
  if (a >= 1e9) return t(n / 1e9) + "B";
  if (a >= 1e6) return t(n / 1e6) + "M";
  if (a >= 1e3) return t(n / 1e3) + "k";
  return String(n);
};
const fmtDate = (s) => (s ? String(s).slice(0, 10) : "—");
const statsLine = (m) => {
  const st = (m && m.stats) || {};
  const parts = [];
  if (st.downloads_30d != null) parts.push(fmtCount(st.downloads_30d) + " downloads/mo");
  if (st.likes != null) parts.push(fmtCount(st.likes) + " likes");
  const tr = st.trending_board_rank != null ? st.trending_board_rank : m.trending_rank;
  if (tr != null) parts.push("trending #" + tr);
  else if (st.trending_score != null) parts.push("HF trending " + fmtCount(st.trending_score));
  if (st.spaces != null) parts.push(st.spaces + " Spaces");
  if (m.params_b) parts.push(m.params_b + "B");
  if (st.last_modified) parts.push("updated " + fmtDate(st.last_modified));
  if (st.gated || m.gated) parts.push("gated");
  return parts.join(" · ");
};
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
    m.description ? jsx("div", { style: { ...S.muted, marginTop: 4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }, title: m.description, children: m.description }) : null,
    jsx("div", { style: { ...S.dim, marginTop: 3 }, children: statsLine(m) }),
  ] });
}
function Stat({ label, value }) {
  return jsx("div", { style: { display: "flex", flexDirection: "column", gap: 1 }, children: [
    jsx("span", { style: { fontSize: 10, letterSpacing: ".05em", textTransform: "uppercase", color: "var(--ui-text-quaternary)" }, children: label }),
    jsx("span", { style: { fontSize: 12, color: "var(--ui-text-primary)" }, children: value == null || value === "" ? "—" : value }),
  ] });
}
function HuggingFaceStats({ m }) {
  const st = (m && m.stats) || {};
  const rank = st.trending_board_rank != null ? st.trending_board_rank : m.trending_rank;
  const items = [
    ["Downloads 30d", st.downloads_30d != null ? fmtCount(st.downloads_30d) : null],
    ["Likes", st.likes != null ? fmtCount(st.likes) : null],
    ["HF trending score", st.trending_score != null ? fmtCount(st.trending_score) : null],
    ["Trending rank", rank != null ? "#" + rank : null],
    ["Spaces using", st.spaces],
    ["Created", st.created_at || m.created_at],
    ["Last modified", st.last_modified],
    ["Pipeline tag", st.pipeline_tag || m.pipeline_tag],
    ["Library", st.library],
    ["License", st.license || m.license],
    ["Gated", st.gated == null ? null : (st.gated ? "yes" : "no")],
    ["Parameters", st.params_total ? fmtCount(st.params_total) : (m.params_b ? m.params_b + "B" : null)],
    ["Repo storage", st.used_storage_gb != null ? st.used_storage_gb + " GB" : null],
    ["Repo files", st.files],
  ];
  return jsx("div", { style: { ...S.card, padding: "10px 12px", background: "var(--ui-bg-elevated)", marginTop: 8 }, children: [
    jsx("div", { style: { fontSize: 11, fontWeight: 650, marginBottom: 6 }, children: "Hugging Face statistics" }),
    jsx("div", { style: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(104px, 1fr))", gap: "6px 10px" }, children: items.map(([l, v]) => jsx(Stat, { key: l, label: l, value: v })) }),
    (st.tags || []).length ? jsx("div", { style: { ...S.dim, marginTop: 8 }, children: "Tags: " + (st.tags || []).join(", ") }) : null,
    st.fetched_at ? jsx("div", { style: { ...S.dim, marginTop: 4 }, children: "HF stats fetched " + fmtDate(st.fetched_at) }): null,
  ] });
}
function StageRow({ n, i, onOpen }) {
  return jsx("div", { style: { ...S.row, fontSize: 12 }, children: [
    jsx("span", { style: { ...S.mono, color: "var(--ui-text-quaternary)", width: 22 }, children: String(i + 1).padStart(2, "0") }),
    jsx("span", { style: { color: "var(--ui-text-secondary)", width: 110 }, children: n.label }),
    jsx("span", { style: { fontWeight: 550, marginRight: "auto" }, children: n.model ? n.model.name : "no model" }),
    n.produces ? jsx(Chip, { children: "-> " + n.produces }) : null,
    n.model ? jsx(Chip, { children: n.model.tier + " · " + (n.model.runtime || "") + " · ~" + n.minutes + " min" }) : null,
    n.model ? jsx("button", { style: btnStyle(false), onClick: () => onOpen(n.model), children: "Open" }) : null,
  ] });
}
function InputField({ f, value, onChange }) {
  const v = value == null ? (f.default != null ? String(f.default) : "") : value;
  const label = f.label + (f.required ? " *" : "");
  if (f.type === "select") {
    return jsx(Field, { label, children: jsx("select", { style: { ...S.input, width: "100%" }, value: v, onChange: (e) => onChange(e.target.value), children: (f.options || []).map((o) => jsx("option", { key: o, value: o, children: o })) }) });
  }
  return jsx(Field, { label, children: jsx("input", { style: { ...S.input, width: "100%" }, type: f.type === "number" ? "number" : "text", value: v, placeholder: f.placeholder || "", onChange: (e) => onChange(e.target.value) }) });
}
function PlanBox({ plan }) {
  if (!plan) return null;
  return jsx("div", { style: { ...S.card, padding: "10px 12px", background: "var(--ui-bg-elevated)" }, children: [
    jsx("div", { style: { fontSize: 12, fontWeight: 600, marginBottom: 4 }, children: "What a launch rents" }),
    (plan.groups || []).map((g) => jsx("div", { key: g.group + g.model.id, style: { ...S.row, fontSize: 12, borderTop: "1px solid var(--ui-stroke-secondary)", paddingTop: 4 }, children: [
      jsx(Chip, { children: g.group }),
      jsx("span", { style: { fontWeight: 550 }, children: g.model.name }),
      jsx("span", { style: S.muted, children: (g.resource.gpu_model || "").replace("NVIDIA-GeForce-", "") + " " + Math.round((g.resource.gpu_memory_mb || 0) / 1024) + "GB" }),
      jsx("span", { style: { ...S.dim, marginLeft: "auto" }, children: usd(g.resource.price_per_hour_usd) + "/hr · ceiling " + usd(g.max_price_per_hour_usd) + " · " + g.ttl_hours + "h = " + usd(g.estimated_total_usd) }),
    ] })),
    jsx("div", { style: { ...S.dim, marginTop: 6 }, children: "Total " + usd(plan.estimated_total_usd) + " for " + plan.ttl_hours + "h · " + usd(plan.hourly_usd) + "/hr while up · " + usd(plan.per_unit_usd) + " GPU time per unit · cold start ~" + ((plan.pipeline.cost || {}).cold_start_minutes || 0) + " min" }),
    (plan.missing_inputs || []).length ? jsx("div", { style: { ...S.dim, marginTop: 4 }, children: "Missing required input: " + plan.missing_inputs.join(", ") }) : null,
  ] });
}
function RunPanel({ run, live, ans, act }) {
  if (!run) return null;
  const r = live || run;
  const cost = r.cost || {};
  const asks = (r.resolved && r.resolved.asks) || [];
  const answers = ans || {};
  return jsx("div", { style: { ...S.card, padding: "10px 12px", borderColor: "var(--ui-accent)" }, children: [
    jsx("div", { style: S.row, children: [
      jsx("span", { style: { ...S.mono, fontSize: 11 }, children: r.id }),
      jsx("span", { style: { fontWeight: 650 }, children: r.name }),
      jsx(Chip, { children: r.status }),
      jsx("span", { style: { ...S.dim, marginLeft: "auto" }, children: "spend " + usd(cost.spend_usd || 0) + " · elapsed " + Math.round(cost.elapsed_minutes || 0) + " min · ceiling " + usd(cost.total_for_ttl_usd || 0) }),
    ] }),
    (r.groups || []).map((g) => jsx("div", { key: g.deployment_id || g.group, style: { ...S.dim, marginTop: 4 }, children: [
      jsx(Chip, { children: g.group + " · " + (g.bootstrap || "pending") }),
      " " + (g.model_name || "") + " · " + (g.gpu || "") + " · " + usd(g.price_per_hour_usd) + "/hr",
      g.deployment_id ? " · dep " + g.deployment_id : "",
      g.ssh_host ? " · ssh -p " + g.ssh_port + " root@" + g.ssh_host : "",
    ] })),
    cost.node_hourly_usd != null ? jsx("div", { style: { ...S.dim, marginTop: 4 }, children: usd(cost.node_hourly_usd) + "/hr while up · " + usd(cost.per_unit_usd || 0) + " GPU time per unit" }) : null,
    jsx("div", { style: { ...S.row, marginTop: 8 }, children: [
      jsx("button", { style: btnStyle(true), onClick: () => act.openChat(r), children: "Open in chat (agent Q&A)" }),
      jsx("button", { style: btnStyle(false), onClick: () => act.copyBrief(r), children: "Copy brief" }),
      jsx("button", { style: btnStyle(false), onClick: () => act.stop(r), children: "Stop run" }),
    ] }),
    asks.length ? jsx("div", { style: { marginTop: 8, display: "grid", gap: 4 }, children: asks.map((q) => jsx(Field, { key: q, label: q, children: jsx("input", { style: { ...S.input, width: "100%" }, value: answers[q] || "", onChange: (e) => act.setAnswer(r.id, q, e.target.value) }) })) }) : null,
    asks.length ? jsx("button", { style: { ...btnStyle(false), marginTop: 6 }, onClick: () => act.saveAnswers(r), children: "Save my answers to the run" }) : null,
  ] });
}
function PipelineCard({ p, cfg, act, onOpenModel }) {
  const c = p.cost || {};
  const stages = (p.nodes || []).map((n, i) => jsx(StageRow, { key: String(i), n, i, onOpen: onOpenModel }));
  const cfgBox = cfg.open ? jsx("div", { style: { display: "grid", gap: 8, marginTop: 10, borderTop: "1px solid var(--ui-stroke-secondary)", paddingTop: 10 }, children: [
    jsx("div", { style: { fontSize: 12, fontWeight: 600 }, children: "Add your input" }),
    jsx("div", { style: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 8 }, children: (p.inputs || []).map((f) => jsx(InputField, { key: f.key, f, value: cfg.values[f.key], onChange: (v) => act.setValue(p.id, f.key, v) })) }),
    jsx("div", { style: { ...S.row, alignItems: "flex-end" }, children: [
      jsx(Field, { label: "Keep nodes up (h)", children: jsx("input", { style: { ...S.input, width: 90 }, value: cfg.ttl, onChange: (e) => act.setTtl(p.id, e.target.value) }) }),
      jsx("button", { style: btnStyle(false), onClick: () => act.plan(p), disabled: cfg.busy === "plan", children: cfg.busy === "plan" ? "Pricing…" : "Plan (rents nothing)" }),
    ] }),
    jsx(PlanBox, { plan: cfg.plan }),
    jsx("label", { style: { ...S.dim, display: "flex", gap: 6, alignItems: "center" }, children: [
      jsx("input", { type: "checkbox", checked: !!cfg.confirm, onChange: (e) => act.setConfirm(p.id, e.target.checked) }),
      "I understand this rents " + (p.groups || []).length + " TEC node(s) and bills hourly until the TTL or Stop",
    ] }),
    jsx("button", { style: { ...btnStyle(true), opacity: cfg.confirm ? 1 : 0.5 }, onClick: () => act.launch(p), disabled: !cfg.confirm || cfg.busy === "launch", children: cfg.busy === "launch" ? "Standing up infra…" : "Launch pipeline on my TEC account" }),
  ] }) : null;
  return jsx("div", { style: S.card, children: [
    jsx("div", { style: S.row, children: [
      jsx("div", { style: { fontWeight: 650, fontSize: 14, marginRight: "auto" }, children: p.name }),
      jsx(Chip, { children: usd(c.node_hourly_usd) + "/hr while up" }),
      jsx(Chip, { children: usd(c.per_unit_usd) + " per unit" }),
      jsx(Chip, { children: p.estimate.peak_vram_gb + "GB peak" }),
      jsx(Chip, { children: p.estimate.minutes + " min" }),
      jsx(Chip, { children: (p.outputs || []).join(" + ") }),
    ] }),
    jsx("div", { style: { ...S.muted, fontSize: 12, margin: "4px 0 6px" }, children: p.description || p.goal }),
    p.creates ? jsx("div", { style: { fontSize: 12, margin: "4px 0" }, children: [jsx("span", { style: { color: "var(--ui-text-quaternary)" }, children: "You can create: " }), p.creates] }) : null,
    (p.deliverables || []).length ? jsx("div", { style: { ...S.row, margin: "4px 0 8px" }, children: p.deliverables.map((d) => jsx(Chip, { key: d, children: d })) }) : null,
    jsx("div", { style: { display: "grid", gap: 4 }, children: stages }),
    p.warnings && p.warnings.length ? jsx("div", { style: { ...S.dim, marginTop: 6 }, children: p.warnings.join(" · ") }) : null,
    jsx("div", { style: { ...S.row, marginTop: 10 }, children: [
      jsx("button", { style: btnStyle(!cfg.open), onClick: () => act.toggle(p.id), children: cfg.open ? "Close setup" : "Add input & launch" }),
      p.unit ? jsx("span", { style: S.dim, children: "One unit = " + p.unit }) : null,
    ] }),
    cfgBox,
    cfg.run ? jsx(RunPanel, { run: cfg.run, live: cfg.live, ans: cfg.ans, act }) : null,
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
  const [pcfg, setPcfg] = useState({});
  const [ans, setAns] = useState({});

  const patch = (pid, obj) => setPcfg((m) => ({ ...m, [pid]: { ttl: "1", values: {}, open: false, confirm: false, ...(m[pid] || {}), ...obj } }));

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
  useEffect(() => {
    const t = setInterval(() => {
      Object.keys(pcfg).forEach((pid) => {
        const c = pcfg[pid];
        const r = c && c.run;
        const live = c && c.live;
        if (r && live && ["running", "launching", "ready"].indexOf(live.status) >= 0) refreshRun(pid, r.id);
      });
    }, 6000);
    return () => clearInterval(t);
  }, [pcfg]);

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
  async function planPipeline(p) {
    const c = pcfg[p.id] || {};
    patch(p.id, { open: true, busy: "plan" });
    try {
      const r = await call("/pipeline/plan", { method: "POST", body: { pipeline_id: p.id, inputs: c.values || {}, ttl_hours: Number(c.ttl || 1) } });
      if (r.ok === false) throw new Error(r.error);
      patch(p.id, { plan: r.plan });
    } catch (e) { setNotice(String(e.message || e)); }
    patch(p.id, { busy: "" });
  }
  async function launchPipeline(p) {
    const c = pcfg[p.id] || {};
    patch(p.id, { busy: "launch" });
    try {
      const r = await call("/pipeline/launch", { method: "POST", body: { pipeline_id: p.id, inputs: c.values || {}, ttl_hours: Number(c.ttl || 1), confirm: true } });
      if (r.ok === false) throw new Error(r.error);
      patch(p.id, { run: r.run, live: r.run, busy: "" });
      setNotice("Run " + r.run.id + " launched: " + (r.run.groups || []).length + " node(s) bootstrapping. Press Open in chat to drive the pipeline.");
      await loadDeps();
    } catch (e) { setNotice(String(e.message || e)); patch(p.id, { busy: "" }); }
  }
  async function refreshRun(pid, runId) {
    try {
      const r = await call("/pipeline/run/" + encodeURIComponent(runId));
      if (r.ok !== false) patch(pid, { live: r.run });
    } catch (e) { /* silent */ }
  }
  async function stopPipeline(pid, runId) {
    try {
      const r = await call("/pipeline/run/" + encodeURIComponent(runId) + "/stop", { method: "POST" });
      if (r.ok !== false) patch(pid, { run: r.run, live: r.run });
      await loadDeps();
    } catch (e) { setNotice(String(e.message || e)); }
  }
  async function saveAnswers(pid, r) {
    const a = ans[r.id] || {};
    if (!Object.keys(a).length) { setNotice("Type at least one answer first."); return; }
    try {
      const res = await call("/pipeline/run/" + encodeURIComponent(r.id) + "/answer", { method: "POST", body: { answers: a } });
      if (res.ok === false) throw new Error(res.error);
      patch(pid, { run: res.run, live: res.run });
      setNotice("Answers saved to " + r.id);
    } catch (e) { setNotice(String(e.message || e)); }
  }
  async function copyBrief(r) {
    try { await ctx.os.writeClipboard(r.brief || ""); setNotice("Brief copied (" + (r.brief || "").length + " chars)"); }
    catch (e) { setNotice("Could not copy: " + String(e.message || e)); }
  }
  async function openChat(r) {
    const brief = r.brief || "";
    if (!brief) { setNotice("No brief on this run yet - refresh the run."); return; }
    let sent = false;
    try { if (host && host.newChat) await host.newChat(); } catch (e) { /* older host */ }
    await new Promise((res) => window.setTimeout(res, 500));
    try { sent = !!(host && host.composer && host.composer.submit("new", brief)); } catch (e) { sent = false; }
    if (!sent) { try { sent = !!(host && host.composer && await host.composer.setDraft("new", brief)); } catch (e) { sent = false; } }
    if (sent) { if (host.notify) host.notify({ kind: "success", message: "Brief sent to the Hermes chat - answer the agent's questions there" }); }
    else { await copyBrief(r); if (host.notify) host.notify({ kind: "warning", message: "Could not reach the chat box; the brief is on the clipboard, paste it in" }); }
  }
  const pidOfRun = (r) => Object.keys(pcfg).find((k) => (pcfg[k].run || {}).id === r.id) || r.pipeline_id;
  const pipeActs = {
    toggle: (pid) => patch(pid, { open: !((pcfg[pid] || {}).open) }),
    setValue: (pid, key, v) => patch(pid, { values: { ...((pcfg[pid] || {}).values || {}), [key]: v } }),
    setTtl: (pid, v) => patch(pid, { ttl: v }),
    setConfirm: (pid, v) => patch(pid, { confirm: v }),
    plan: planPipeline, launch: launchPipeline, openChat, copyBrief,
    stop: (r) => stopPipeline(pidOfRun(r), r.id),
    setAnswer: (runId, q, v) => setAns((m) => ({ ...m, [runId]: { ...(m[runId] || {}), [q]: v } })),
    saveAnswers: (r) => saveAnswers(pidOfRun(r), r),
  };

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
    detail.model.description ? jsx("div", { style: { ...S.muted, fontSize: 12, lineHeight: 1.45, margin: "8px 0 3px" }, children: detail.model.description }) : null,
    jsx("div", { style: { ...S.dim, marginBottom: 6 }, children: [
      detail.model.description_source || "no model card summary",
      " · ",
      jsx("a", { href: (detail.model.links || {}).hf, target: "_blank", rel: "noreferrer", style: { color: "var(--ui-accent)" }, children: "model card on Hugging Face" }),
    ] }),
    jsx("div", { style: { ...S.row, margin: "8px 0" }, children: [
      jsx(Chip, { children: detail.model.fit.tier }),
      jsx(Chip, { children: detail.model.params_b + "B" }),
      jsx(Chip, { children: detail.model.capability.kind + " " + Math.round(detail.model.capability.score) }),
    ] }),
    jsx("div", { style: { ...S.muted, fontSize: 12, marginBottom: 4 }, children: detail.model.capability.source }),
    jsx(HuggingFaceStats, { m: detail.model }),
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

  const pipeCards = pipes.map((p) => {
    const c = pcfg[p.id] || {};
    const cfg = { open: false, values: {}, ttl: "1", confirm: false, ...c, ans: ans[(c.run || {}).id] || {} };
    return jsx(PipelineCard, { key: p.id, p, cfg, act: pipeActs, onOpenModel: (m) => { setTab("catalog"); openModel(m); } });
  });
  const pipelineIntro = jsx("div", { style: { ...S.card, padding: "10px 12px" }, children: [
    jsx("div", { style: { fontSize: 12, fontWeight: 600, marginBottom: 3 }, children: "How a pipeline run works" }),
    jsx("div", { style: S.dim, children: "1. Pick a pipeline and read what it can create, its unit cost and the hourly rate of the nodes it needs. 2. Add your input and press Plan: it prices the exact nodes a launch would rent and rents nothing. 3. Tick the confirm box and press Launch: the plugin rents the TEC nodes, bootstraps weights over SSH and records the run. 4. Press Open in chat: the agent answers the run brief, asks the pipeline's follow-up questions one at a time in the chat box and drives each stage. 5. Press Stop run, or let the TTL expire, to stop billing." }),
  ] });
  const pipelineTab = jsx("div", { style: { display: "grid", gap: 10 }, children: [pipelineIntro].concat(pipeCards) });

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

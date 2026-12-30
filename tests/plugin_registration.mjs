// Registration smoke test with stubbed SDK specifiers.
// Run: node tests/plugin_registration.mjs
import { pathToFileURL } from "node:url";
import { writeFileSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "tec-lp-"));
const sdk = join(dir, "sdk.mjs");
writeFileSync(sdk, `export const ROUTES_AREA="routes";export const SIDEBAR_NAV_AREA="nav";export const PALETTE_AREA="palette";export const host={notify:()=>{},newChat:async()=>{},composer:{submit:()=>false,setDraft:async()=>false,insertText:async()=>false,focus:()=>{}}};`);
const react = join(dir, "react.mjs");
writeFileSync(react, `export default {}; export const useEffect=()=>{}; export const useState=()=>[null,()=>{}];`);
const jsxr = join(dir, "jsx.mjs");
writeFileSync(jsxr, `export const jsx=(t,p)=>({t,p});`);
const target = process.argv[2] || new URL("../desktop/plugin.js", import.meta.url).pathname;
let code = (await import("node:fs")).readFileSync(target, "utf8");
code = code.replace('from "@hermes/plugin-sdk"', `from "${pathToFileURL(sdk).href}"`)
  .replace('from "react"', `from "${pathToFileURL(react).href}"`)
  .replace('from "react/jsx-runtime"', `from "${pathToFileURL(jsxr).href}"`);
const modPath = join(dir, "plugin.mjs");
writeFileSync(modPath, code);
const mod = await import(pathToFileURL(modPath).href);
const regs = [];
mod.default.register({ register: (r) => regs.push(r), navigate: () => {}, rest: async () => ({}) });
if (regs.length !== 3) throw new Error("expected 3 contributions, got " + regs.length);
console.log("ok registration:", regs.map(r => r.id).join(", "));

export const $ = (id) => document.getElementById(id);
export function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "class") n.className = v;
    else if (k in n && k !== "list" && k !== "form") n[k] = v;
    else n.setAttribute(k, v);
  }
  n.append(...kids.flat(Infinity).filter((x) => x != null && x !== false));
  return n;
}
export async function api(op, body = {}) {
  let r;
  try { r = await fetch("/api/" + op, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); }
  catch { throw new Error("Stitch Bench isn't running. Start it again in your terminal."); }
  if (r.headers.get("X-Stitch-Bench") !== VERSION) throw new Error(`This page is version ${VERSION}, but a different version is still running behind it. Close every Stitch Bench window (or end its python.exe), start it again, then reload this page.`);
  const d = await r.json();
  if (!r.ok) throw new Error(d.error);
  return d;
}
export const facts = (rows) => el("dl", { class: "facts" }, rows.map(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
export const more = (rows, open = false) => rows?.length ? el("details", { open }, el("summary", {}, "More"), facts(rows)) : null;
export const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem("bench." + k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("bench." + k, JSON.stringify(v)); } catch { /* private window */ } },
};
/** 12.300000001 -> 12.3 */
export const tidy = (x) => String(+(+x).toFixed(4));

// Rebuild the part across a range of each dimension, show every size on the model, and say where it goes wrong.
import { $, el, api, tidy } from "./ui.js";

const N = 9, wait = (ms) => new Promise((r) => setTimeout(r, ms));
const list = (xs) => (xs.length > 4 ? `${xs.slice(0, 3).join(", ")} and ${xs.length - 3} more` : xs.join(", "));

export function openSweep(app) {
  const P = $("toolpanel"), { S, viewer } = app, rows = [], live = $("live");
  let biggest = 0, stop = false, busy = false, base = null, before = null, away = false;
  const label = (n) => n.replaceAll("_", " ");
  const close = () => { stop = true; P.hidden = true; live.hidden = true; S.tool = null; viewer.tool = null; if (away && !busy) app.show(null); };
  S.tool = { close };

  /** Put one tested size on the screen. The outline is the part at its current size. */
  const preview = (x, text) => {
    live.hidden = false;
    live.textContent = x.scene ? text : `${text}: doesn't build`;
    if (!x.scene) return;
    away = true;
    viewer.tool = { move() {}, click() {} }; // nothing to pick on a preview
    viewer.stepping = false;
    viewer.setScene(x.scene, true);
    viewer.setGhost(before, "--pick");
    if (viewer.size() > biggest * 1.05) { if (biggest) viewer.refit(false); biggest = viewer.size(); }
  };
  const back = () => { if (busy || !away) return; away = false; live.hidden = true; viewer.tool = null; app.show(null); };

  for (const d of S.dims) {
    const v = d.value, field = (x, w) => el("input", { class: "num", type: "number", step: "any", value: x, "aria-label": `${d.name} ${w}` });
    let a = v > 0 ? v * 0.5 : v < 0 ? v * 1.5 : -1, b = v > 0 ? v * 1.5 : v < 0 ? v * 0.5 : 1;
    if (d.int) { a = v > 0 ? Math.max(1, Math.floor(a)) : Math.floor(a); b = Math.ceil(b); }
    const lo = field(tidy(a), "from"), hi = field(tidy(b), "to"), strip = el("div", { class: "strip", onmouseleave: back }), msg = el("div", { class: "note quiet" });
    rows.push({ d, lo, hi, strip, msg, node: el("div", { class: "sweep" }, el("div", { class: "name" }, label(d.name)), lo, hi, strip, msg) });
  }
  const all = { strip: el("div", { class: "strip", onmouseleave: back }), msg: el("div", { class: "note quiet" }, "Tries twelve mixes from the ranges above.") };
  all.node = el("div", { class: "sweep" }, el("div", { class: "name" }, "All together"), all.strip, all.msg);

  const apply = (values) => {
    for (const [n, v] of Object.entries(values)) { const t = S.dims.find((q) => q.name === n); if (t) app.editor.replace(t, t.int && Number.isInteger(v) ? String(v) : tidy(v) + (Number.isInteger(v) ? ".0" : "")); }
    close(); app.run();
  };
  /** What changed besides the size: selectors that moved to another feature, and failed checks. */
  const judge = (x) => {
    x.moved = []; x.failed = []; x.lost = false;
    if (!x.ok) return x;
    if (base?.picks && x.picks.length === base.picks.length) x.picks.forEach(([line, p], i) => { if (JSON.stringify(p) !== JSON.stringify(base.picks[i][1])) x.moved.push(line); });
    x.lost = !!base && x.holes < base.holes;
    x.failed = (x.checks?.rows || []).filter((r) => !r.ok && !base?.checks?.rows.some((q) => q.name === r.name && !q.ok)).map((r) => r.name);
    return x;
  };
  async function test(row, cases, name) {
    row.strip.replaceChildren(...cases.map(() => el("span", { class: "cell" }))); row.msg.textContent = ""; row.msg.className = "note quiet";
    const res = [];
    for (const [i, values] of cases.entries()) {
      if (stop) return null;
      const text = name(values), t0 = performance.now();
      let x;
      try { x = await api("sweep", { code: app.code, values }); } catch (e) { x = { ok: false, message: e.message }; }
      judge(x); x.text = text; res.push(x);
      const why = !x.ok ? x.message : x.moved.length ? `the selector on line ${x.moved[0]} picks something else` : x.lost ? "holes merge or run off the part" : x.failed.length ? `fails your check: ${x.failed[0]}` : "fine";
      const c = el("button", { class: "cell " + (!x.ok ? "fail" : x.moved.length || x.lost || x.failed.length ? "warn" : "good"), title: `${text}: ${why}. Click to use.`, "aria-label": `Use ${text}: ${why}`, onmouseenter: () => busy || preview(x, text), onfocus: () => busy || preview(x, text), onclick: () => busy || apply(values) });
      row.strip.children[i].replaceWith(c);
      if (stop) return null;
      preview(x, text);
      c.classList.add("live");
      await wait(Math.max(0, 230 - (performance.now() - t0)));
      c.classList.remove("live");
    }
    return res;
  }
  const sum = (row, res, short) => {
    const bad = res.filter((x) => !x.ok), ok = res.filter((x) => x.ok), moved = ok.filter((x) => x.moved.length), failed = ok.filter((x) => x.failed.length), out = [];
    if (bad.length) out.push(bad.length === res.length ? `Never builds. ${bad[0].message}` : `Doesn't build at ${list(bad.map(short))}. ${bad[0].message}`);
    if (moved.length) out.push(`Builds, but the selector on line ${moved[0].moved[0]} picks something else at ${list(moved.map(short))}.`);
    const lost = ok.filter((x) => x.lost);
    if (lost.length) out.push(`Holes merge or run off the part at ${list(lost.map(short))}.`);
    if (failed.length) out.push(`Fails your check “${failed[0].failed[0]}” at ${list(failed.map(short))}.`);
    if (ok.length > 1 && new Set(ok.map((x) => x.solids)).size > 1) out.push("Splits into separate pieces at some sizes.");
    if (ok.length > 1 && !bad.length && new Set(ok.map((x) => x.volume)).size === 1) out.push("Changing this doesn't change the volume.");
    row.msg.textContent = out.join(" ") || "Fine throughout.";
    row.msg.className = out.length ? "note" : "note quiet";
  };

  const go = el("button", { class: "main", onclick: async () => {
    if (busy) { stop = true; return; }
    busy = true; stop = false; go.textContent = "Stop";
    if (S.stale || S.step != null) { S.step = null; await app.run(); }
    before = S.final || viewer.data?.bodies;
    biggest = viewer.size();
    app.code = app.editor.text;
    base = await api("sweep", { code: app.code, values: {} }).catch(() => null);
    const range = {};
    for (const r of rows) {
      const a = +r.lo.value, b = +r.hi.value, fit = (x) => (r.d.int ? Math.round(x) : +x.toPrecision(4));
      range[r.d.name] = [a, b, fit];
      const vals = [...new Set(Array.from({ length: N }, (_, i) => fit(a + ((b - a) * i) / (N - 1))))];
      r.node.scrollIntoView({ block: "nearest" });
      const res = await test(r, vals.map((v) => ({ [r.d.name]: v })), (v) => `${label(r.d.name)} ${tidy(Object.values(v)[0])}`);
      if (!res) break;
      sum(r, res, (x) => x.text.split(" ").at(-1));
    }
    if (!stop && rows.length > 1) {
      let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
      const mixes = Array.from({ length: 12 }, (_, i) => Object.fromEntries(Object.entries(range).map(([n, [a, b, fit]]) => [n, fit(i === 0 ? a : i === 1 ? b : a + (b - a) * rnd())])));
      all.node.scrollIntoView({ block: "nearest" });
      const res = await test(all, mixes, (v) => `Mix ${mixes.indexOf(v) + 1}`);
      if (res) sum(all, res, (x) => x.text.toLowerCase());
    }
    busy = false; away = false; live.hidden = true; viewer.tool = null; go.textContent = "Test again";
    // A crash mid-test restarts CadQuery, which forgets the part on screen.
    await app.run();
    viewer.refit(true);
  } }, "Test");
  P.hidden = false;
  P.replaceChildren(el("h2", {}, "Test dimension ranges"),
    el("p", { class: "quiet" }, "Rebuilds the part at nine sizes across each range and shows each one. Your code doesn't change. Afterwards, point at a bar to see that size, or click it to use it."),
    el("div", { class: "row" }, go, el("button", { class: "line", onclick: close }, "Close")),
    el("div", { class: "key" }, el("span", {}, el("i", { class: "cell good" }), "Fine"), el("span", {}, el("i", { class: "cell warn" }), "Check it"), el("span", {}, el("i", { class: "cell fail" }), "Doesn't build")),
    ...rows.map((r) => r.node), rows.length > 1 ? all.node : "");
}

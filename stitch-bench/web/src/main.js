import { Viewer, VIEWS } from "./viewer.js";
import { Editor } from "./editor.js";
import { Draw } from "./draw.js";
import { openSweep } from "./sweep.js";
import { $, el, api, facts, more, store, tidy } from "./ui.js";

const S = { groups: [], lanes: [], file: null, stamp: null, dirty: false, stale: false, steps: [], bodies: [], dims: [], step: null, sel: [], shownSketch: null, ranges: {}, seq: 0 };
window.bench = S; // handy in the console

const viewer = new Viewer($("stage"), {
  pick: (h, add) => onPick(h, add),
  hover: (h) => onHover(h),
  camera: (c) => triad(c),
});
S.viewer = viewer;
const editor = new Editor($("editor"), { onEdit, onRun: () => run(), onSave: () => save() });
S.editor = editor;

// -- files -------------------------------------------------------------------
async function loadFiles(open) {
  const { files, folder } = await api("files");
  $("file").replaceChildren(...files.map((f) => el("option", { value: f }, f)));
  $("file").title = folder;
  const name = open || (files.includes(store.get("file")) ? store.get("file") : files.includes("gusseted_bracket.py") ? "gusseted_bracket.py" : files[0]);
  if (name) await openFile(name);
}
async function openFile(name) {
  const f = await api("open", { name });
  S.file = f.name; S.stamp = f.stamp; S.dirty = false; S.step = null; S.sel = []; S.ranges = {}; S.pin = null;
  viewer.setGhost(null);
  $("file").value = f.name;
  store.set("file", f.name);
  editor.load(f.code);
  banner(null);
  viewer.first = false;
  await run(false);
}
let saveTimer;
function onEdit() {
  S.dirty = true; S.stale = true;
  note("Edited");
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, 700);
}
async function save(force) {
  clearTimeout(saveTimer);
  if (!S.file) return;
  const code = editor.text, file = S.file;
  try {
    const r = await api("save", { name: file, code, stamp: S.stamp, force: force === true });
    if (file !== S.file) return;
    if (r.conflict) return conflict();
    S.stamp = r.stamp;
    if (editor.text === code) S.dirty = false;
    note(S.stale ? "Saved, not run yet" : "Saved");
  } catch (e) { note(e.message); }
}
function conflict() {
  banner(`${S.file} was changed by another program.`, ["Load that version", () => openFile(S.file)], ["Keep this version", () => { banner(null); save(true); }]);
}
function banner(text, ...actions) {
  const b = $("banner");
  b.hidden = !text;
  b.replaceChildren(...(text ? [el("span", {}, text), ...actions.map(([t, f]) => el("button", { class: "line", onclick: f }, t))] : []));
}
setInterval(async () => { // pick up edits made in VS Code, or by an agent
  if (!S.file || document.hidden) return;
  try {
    const { stamp } = await api("stamp", { name: S.file });
    if (stamp && stamp !== S.stamp && $("banner").hidden) { if (S.dirty) conflict(); else await openFile(S.file); }
  } catch { /* shown on the next action */ }
}, 2000);
const note = (t) => { $("saved").textContent = t; };
const status = (t, bad) => { $("status").textContent = $("status").title = t; $("status").className = bad ? "bad" : "quiet"; };

$("file").onchange = async (e) => { const next = e.target.value; if (S.dirty) await save(); openFile(next).catch((x) => status(x.message, true)); };
$("new").onclick = async () => {
  let name = prompt("Name for the new part", "new_part");
  if (!name) return;
  name = name.trim().replace(/\.py$/, "").replace(/\s+/g, "_") + ".py";
  try {
    await api("save", { name, new: true, code: "import cadquery as cq\n\nlength = 40.0     # mm\nwidth = 30.0      # mm\nthickness = 6.0   # mm\n\nresult = cq.Workplane(\"XY\").box(length, width, thickness)\n\nshow_object(result, name=\"part\")\n" });
    await loadFiles(name);
  } catch (e) { status(e.message, true); }
};

// -- running --------------------------------------------------------------------
let running = false, again = null;
async function run(keep = true) {
  if (running) { again = keep; return; }
  running = true;
  $("run").textContent = "Stop";
  status("Running…");
  const oldStep = S.step != null ? S.steps[S.step] : null;
  try {
    if (S.dirty) await save();
    S.stale = false;
    const r = await api("run", { code: editor.text });
    if (r.error && !r.steps.length && !r.bodies.length) {
      // Nothing to draw: keep the last good picture on screen and point at the problem.
      if (r.dims) setDims(r);
      fail(r.error);
    } else {
      S.steps = r.steps; S.bodies = r.bodies; S.groups = r.groups;
      S.lanes = [...new Set(r.groups.map((g) => g.var))];
      viewer.lanes = Object.fromEntries(S.lanes.map((n, i) => [n, i])); S.error = r.error;
      setDims(r);
      const same = oldStep && S.steps[oldStep.id]?.name === oldStep.name ? oldStep.id : null;
      S.sel = [];
      if (r.error) { fail(r.error); const last = S.steps.at(-1); await show(last ? last.id : null, keep); }
      else {
        editor.error(null);
        status(r.bodies.length ? `Built in ${r.seconds} s` : "Ran, but nothing was made. Add show_object(result).", !r.bodies.length);
        await show(same, keep);
      }
    }
    $("outBox").hidden = !r.output;
    $("output").textContent = r.output || "";
    if (!S.dirty) note("Saved");
  } catch (e) { status(e.message, true); }
  running = false;
  $("run").textContent = "Run";
  if (again !== null) { const k = again; again = null; run(k); }
}
function fail(e) { S.error = e; status(`Line ${e.line}: ${e.message}`, true); editor.error(e); }
$("run").onclick = () => { if (running) { again = null; api("stop"); } else run(); };

async function show(step, keep = true) {
  if (S.tool instanceof Draw) S.tool.close();
  const seq = ++S.seq;
  let data;
  try { data = await api("scene", { step }); } catch (e) { status(e.message, true); return; }
  if (seq !== S.seq) return;
  $("hint").textContent = "";
  S.step = step; S.sel = []; S.scene = data; S.shownSketch = null;
  viewer.clearTags("");
  viewer.forcePlanes = step != null && ["plane", "sketch"].includes(S.steps[step].kind);
  viewer.stepping = step != null;
  viewer.setScene(data, keep && viewer.first);
  if (step == null) S.final = data.bodies;
  viewer.setGhost(step == null ? S.pin?.bodies : viewer.opts.context !== false ? S.final : null, step == null ? "--pick" : "--muted");
  const p = data.picked;
  if (p) viewer.highlight("stack", [{ body: 0, kind: p.kind, ids: p.ids, points: p.points }], "--blue");
  if (data.sketches.length && data.sketches.length <= 3) data.sketches.forEach((s, i) => s.centre && viewer.tag("sk" + i, { at: s.centre, text: s.title }));
  objectTags();
  editor.showLine(step == null ? null : S.steps[step].line);
  timeline(); inspector(); tree(); clearTry();
}

// -- timeline ----------------------------------------------------------------------
function timeline() {
  const nav = $("timeline"), brief = (s) => {
    const lit = (a) => a.value != null || /^["']/.test(a.code), show = s.args.filter((a) => a.name == null || (lit(a) && a.name !== "centerOption")).slice(0, 3);
    return s.name + (show.some(lit) ? " " + show.map((a) => (lit(a) ? a.code.replace(/^["']|["']$/g, "") : "…")).join(", ") : "");
  };
  const joins = {};
  for (const g of S.groups) for (const [i, names] of Object.entries(g.joins)) joins[i] = names;
  const chip = (s) => el("button", { class: `st ${s.kind}${s.error ? " err" : ""}`, "data-s": s.id, "aria-current": String(S.step === s.id), title: `Line ${s.line}`, onclick: () => show(s.id) }, joins[s.id] ? `${s.name} ${joins[s.id].join(", ")}` : brief(s));
  const at = S.step == null ? null : S.groups.find((g) => g.steps.includes(S.step))?.var;
  const rows = S.lanes.map((name) => {
    const mine = S.groups.filter((g) => g.var === name), last = mine.at(-1).steps.at(-1);
    const into = [...new Set(S.groups.filter((g) => g.var !== name && g.uses.includes(name)).map((g) => g.var))];
    const from = mine[0].uses.length === 1 ? mine[0].uses[0] : null;
    return el("div", { class: "lane" + (at === name ? " now" : "") },
      el("button", { class: "who", title: `See ${name} finished`, onclick: () => show(last) }, el("span", { class: "dot", style: `background:${viewer.lane(name)}` }), name),
      from && !joins[mine[0].steps[0]] && el("span", { class: "into" }, `from ${from}`),
      mine.flatMap((g) => g.steps.map((i) => chip(S.steps[i]))),
      into.length ? el("span", { class: "into" }, `goes into ${into.join(", ")}`) : null);
  });
  const done = S.bodies.length ? el("div", { class: "lane" }, el("span", { class: "who" }), el("button", { class: "st feature done", "aria-current": String(S.step == null), onclick: () => show(null) }, S.error ? "Part before the error" : "Finished part")) : "";
  nav.replaceChildren(...rows, done);
  nav.querySelector("[aria-current=true]")?.scrollIntoView({ block: "nearest", inline: "nearest" });
}
/** Name the objects in view while stepping, so it's clear what is what. */
function objectTags() {
  const put = (o, i, text) => { viewer.tag("obj" + i, { at: o.centre, text, cls: "obj3d" }); viewer.tags.find((t) => t.key === "obj" + i).el.style.borderColor = viewer.lane(o.name); };
  if (S.step == null) return;
  const joining = S.scene.joining || [];
  joining.forEach((o, i) => put(o, "j" + i, `+ ${o.name}`));
  if (viewer.opts.others !== false && (S.scene.others || []).length <= 6) S.scene.others.forEach((o, i) => put(o, i, o.name));
}
$("timeline").addEventListener("keydown", (e) => {
  if (!["ArrowLeft", "ArrowRight"].includes(e.key) || !S.steps.length) return;
  e.preventDefault();
  const n = S.steps.length, at = S.step ?? n, to = Math.max(0, Math.min(n, at + (e.key === "ArrowRight" ? 1 : -1)));
  show(to === n && S.bodies.length ? null : Math.min(to, n - 1)).then(() => $("timeline").querySelector("[aria-current=true]")?.focus());
});

// -- dimensions -----------------------------------------------------------------------
let dimTimer;
function setDims(r) {
  if (!r.dims) return;
  const calc = r.calc || [], tracked = [...r.dims, ...calc, ...calc.flatMap((c) => c.parts)];
  setTimeout(() => calcRows(calc));
  for (const s of r.steps) tracked.push(...s.args.filter((a) => a.editable));
  editor.track(tracked);
  S.dims = r.dims;
  $("sweepBtn").hidden = !r.dims.length;
  $("dimNames").replaceChildren(...r.dims.map((d) => el("option", { value: d.name })));
  if ($("dimList").contains(document.activeElement) && $("dimList").children.length === r.dims.length) {
    // Mid-drag: rebind rather than rebuild, so the slider keeps focus.
    [...$("dimList").children].forEach((row, i) => { row.dim = r.dims[i]; });
    return;
  }
  $("dimList").replaceChildren(...(r.dims.length ? r.dims.map(dimRow) : [el("p", { class: "quiet" }, "Lines like  width = 40.0  or  l, w = (80, 60)  at the top of your code show up here as sliders.")]));
}
const openCalc = new Set();
/** Values worked out from the dimensions. The numbers inside each sum can be changed in place. */
function calcRows(list) {
  const box = $("calcList"), focus = document.activeElement?.dataset?.k, show3 = (v) => tidy(+(+v).toFixed(3));
  const code = editor.text;
  box.replaceChildren(...(list.length ? [el("h3", {}, "Calculated from these")] : []), ...list.map((c) => {
    const many = Array.isArray(c.value), rows = many ? (Array.isArray(c.value[0]) ? c.value : [c.value]) : [], bits = [];
    let at = c.from;
    c.parts.forEach((p, i) => {
      bits.push(code.slice(at, p.from));
      const inp = el("input", { value: tidy(p.value), "data-k": `${c.name}/${i}`, "aria-label": `Number ${i + 1} in ${c.name}`, inputMode: "decimal", onchange: () => { if (inp.value.trim() === "" || !isFinite(inp.value)) { inp.value = tidy(p.value); return; } editor.replace(p, tidy(inp.value)); run(); } });
      bits.push(inp); at = p.to;
    });
    bits.push(code.slice(at, c.to));
    const word = new RegExp(`\\b${c.name}\\b`), step = S.steps.find((s) => s.args.some((a) => word.test(a.code)));
    const d = el("details", { class: "calc", open: openCalc.has(c.name), ontoggle: () => (d.open ? openCalc.add(c.name) : openCalc.delete(c.name)) },
      el("summary", {}, el("span", {}, c.name.replaceAll("_", " ")), el("b", {}, many ? (Array.isArray(c.value[0]) ? `${rows.length} points` : `${c.value.length} values`) : show3(c.value))),
      el("div", { class: "formula" }, bits),
      many ? el("div", { class: "quiet" }, rows.slice(0, 12).map((r) => el("div", { class: "num" }, [].concat(r).map(show3).join(", ")))) : null,
      el("div", { class: "row" }, step && el("button", { class: "line", onclick: () => show(step.id) }, "Show where it's used"),
        !many && el("button", { class: "line", title: "Replaces the sum with its current value, as a slider", onclick: () => { editor.replace(c, show3(c.value) + (Number.isInteger(+show3(c.value)) ? ".0" : "")); run(); } }, "Make it a slider")));
    return d;
  }));
  if (focus) box.querySelector(`[data-k="${focus}"]`)?.focus();
}
function dimRange(d) {
  const r = (S.ranges[d.name] ??= d.value > 0 ? [0, d.value * 2] : d.value < 0 ? [d.value * 2, 0] : [-10, 10]);
  if (d.value < r[0]) r[0] = d.value * (d.value < 0 ? 1.5 : 0.5);
  if (d.value > r[1]) r[1] = d.value * 1.5;
  if (d.int) { r[0] = Math.floor(r[0]); r[1] = Math.ceil(r[1]); }
  return r;
}
function dimRow(d) {
  const [lo, hi] = dimRange(d), step = d.int ? 1 : hi - lo > 20 ? 0.5 : hi - lo > 4 ? 0.1 : 0.01, id = "d_" + d.name;
  const slider = el("input", { type: "range", min: lo, max: hi, step, "aria-label": d.name + " slider" }), num = el("input", { type: "number", id, step: d.int ? 1 : "any" });
  slider.value = num.value = d.value;
  const row = el("div", { class: "dim" }, el("label", { for: id, title: d.note ? `${d.name}: ${d.note}` : d.name }, d.name.replaceAll("_", " ")), slider, num);
  row.dim = d;
  const set = (v, now) => {
    if (v === "" || !isFinite(v)) return;
    const x = row.dim.int && Number.isInteger(+v) ? String(+v) : tidy(v) + (Number.isInteger(+v) ? ".0" : "");
    editor.replace(row.dim, x);
    row.dim.value = +v;
    clearTimeout(dimTimer);
    dimTimer = setTimeout(() => run(), now ? 0 : 160);
  };
  slider.oninput = () => { num.value = tidy(slider.value); set(slider.value); };
  num.onchange = () => { dimRange({ ...d, value: +num.value }); slider.min = Math.min(slider.min, num.value); slider.max = Math.max(slider.max, num.value); slider.value = num.value; set(num.value, true); };
  return row;
}

// -- picking ----------------------------------------------------------------------------
const ref = (h) => ({ step: S.step, body: h.body, kind: h.kind, id: h.id });
const sameRef = (a, b) => a.body === b.body && a.kind === b.kind && a.id === b.id;
function onHover(h) {
  viewer.markSketch(h?.type === "sketch" ? h.id : S.shownSketch);
  $("hint").textContent = h?.type === "sketch" ? viewer.sketches[h.id].title : S.sel.length === 1 && h ? "Shift-click to measure to this" : "";
}
function onPick(h, add) {
  clearTry();
  if (h?.type === "sketch") { S.shownSketch = h.id; S.sel = []; viewer.markSketch(h.id); paintSel(); inspector(); return; }
  S.shownSketch = null; viewer.markSketch(null);
  if (!h) { if (!add) S.sel = []; }
  else {
    const r = ref(h), i = S.sel.findIndex((x) => sameRef(x, r));
    if (add) i >= 0 ? S.sel.splice(i, 1) : S.sel.push(r);
    else S.sel = i >= 0 && S.sel.length === 1 ? [] : [r];
  }
  paintSel(); inspector();
}
function paintSel() {
  const g = {};
  for (const s of S.sel) {
    const kind = s.kind === "body" ? "face" : s.kind, k = s.body + kind;
    g[k] ??= { body: s.body, kind, ids: [] };
    g[k].ids.push(...(s.kind === "body" ? viewer.bodies[s.body].faces.map((_, i) => i) : [s.id]));
  }
  viewer.highlight("selected", Object.values(g));
  viewer.measureLine(null);
}
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (S.tool) return S.tool.close();
  document.querySelectorAll(".pop").forEach((p) => (p.hidden = true));
  if (S.sel.length || S.shownSketch != null) { S.sel = []; S.shownSketch = null; viewer.markSketch(null); paintSel(); inspector(); }
  else if (S.step != null && S.bodies.length && !e.target.closest?.("#editor")) show(null);
});

// -- inspector -----------------------------------------------------------------------------
let insSeq = 0;
async function inspector() {
  const seq = ++insSeq, box = $("inspector"), put = (...k) => { if (seq === insSeq) box.replaceChildren(...k.flat(Infinity).filter(Boolean)); };
  try {
    if (S.sel.length) return await pieces(put, seq);
    if (S.shownSketch != null) { const s = S.scene.sketches[S.shownSketch]; return put(el("h2", {}, s.title), facts(s.main), more(s.more), S.step != null && stepArgs(S.steps[S.step])); }
    if (S.step != null) return put(stepView(S.steps[S.step]));
    if (!S.bodies.length) return put(el("p", { class: "quiet" }, "Run a part to see it here."));
    const d = await api("inspect", { ref: { step: null, body: 0, kind: "body", id: 0 } });
    const chk = await api("checks").catch((e) => ({ found: true, rows: [], error: e.message }));
    put(el("h2", {}, S.bodies.length > 1 ? S.bodies[0].name : "Finished part"),
      facts([...d.main, ["Check", d.valid ? el("span", { class: "ok" }, "Valid solid") : el("span", { class: "bad" }, "Geometry has errors")]]), more(d.more),
      chk.found && checksView(chk),
      S.bodies.length === 1 && compareRow(d),
      el("p", { class: "quiet" }, "Click a face, edge or corner for its details and selectors. Shift-click a second one to measure between them."));
  } catch (e) { put(el("p", { class: "bad" }, e.message)); }
}
function checksView(c) {
  const bad = c.rows.filter((r) => !r.ok), row = (r) => el("div", { class: "check" }, el("span", { class: r.ok ? "ok" : "bad" }, r.ok ? "Pass" : "Fail"), el("span", {}, r.name), r.note && el("span", { class: "note" }, r.note));
  const pass = c.rows.filter((r) => r.ok);
  return el("div", {}, el("h3", {}, c.rows.length ? `Your checks: ${pass.length} of ${c.rows.length} pass` : "Your checks"), bad.map(row), pass.length ? el("details", {}, el("summary", {}, `${pass.length} passed`), pass.map(row)) : null, c.error && el("p", { class: "bad" }, c.error));
}
function compareRow(d) {
  const vol = +d.main.find(([k]) => k === "Volume")?.[1].split(" ")[0];
  const c = el("input", { type: "checkbox", checked: !!S.pin, onchange: () => { S.pin = c.checked ? { bodies: viewer.data.bodies, vol } : null; viewer.setGhost(S.pin?.bodies); inspector(); } });
  const dv = S.pin && vol && S.pin.vol ? ((vol - S.pin.vol) / S.pin.vol) * 100 : 0;
  return [el("label", { class: "opt" }, c, "Keep an outline of this version"), S.pin && Math.abs(dv) > 0.005 && el("div", { class: "quiet" }, `Volume is ${Math.abs(dv).toFixed(1)}% ${dv > 0 ? "more" : "less"} than the outlined version.`)];
}
const KIND = { feature: "Changes the part", sketch: "Draws a profile", select: "Selects", plane: "Sets where to draw", occ: "Direct shape call, close to OCC" };
function stepArgs(s) {
  if (!s.args.length) return null;
  return el("div", {}, el("h3", {}, "Values in the code"), s.args.map((a) => {
    const label = a.name || (s.args.length > 1 ? `Value ${a.index + 1}` : "Value");
    if (!a.editable) return el("dl", { class: "facts" }, el("dt", {}, label), el("dd", {}, el("code", {}, a.code.length > 60 ? a.code.slice(0, 57) + "…" : a.code)));
    const num = a.value != null, i = el("input", { type: num ? "number" : "text", step: "any", value: num ? a.value : a.code, class: num ? "num" : "", onchange: () => { if (num && !isFinite(parseFloat(i.value))) return; editor.replace(a, num ? tidy(i.value) : i.value); run(); } });
    const field = el("label", { class: "form" }, el("span", { class: "quiet" }, label), i);
    if (!num) return field;
    const name = el("input", { "aria-label": "Name for the new dimension", placeholder: "wall_thickness", spellcheck: false }), err = el("div", { class: "err" });
    const f = el("form", { class: "form", onsubmit: async (e) => {
      e.preventDefault();
      try {
        const doc = editor.view.state.doc, line = doc.lineAt(a.from);
        const r = await api("promote", { code: editor.text, span: [line.number, a.from - line.from, doc.lineAt(a.to).number, a.to - doc.lineAt(a.to).from], name: name.value.trim().replace(/\s+/g, "_") });
        editor.swap(r.code); await run();
      } catch (x) { err.textContent = x.message; }
    } }, name, el("button", { class: "line" }, "Create"), err);
    return el("div", {}, field, el("details", { ontoggle: (e) => e.target.open && name.focus() }, el("summary", {}, "Turn into a dimension"), f));
  }));
}
function stepView(s) {
  const p = S.scene.picked, plane = S.scene.planes[0], out = [el("h2", {}, s.name), el("div", { class: "quiet" }, `${KIND[s.kind]}, line ${s.line}`)];
  if (s.error) out.push(el("p", { class: "bad" }, s.error));
  const n = p.ids.length || p.points.length;
  if (s.kind === "select" && !s.error) out.push(el("p", {}, n ? `Picked ${n} ${p.ids.length ? { face: "face", edge: "edge", vertex: "corner" }[p.kind] : "point"}${n > 1 ? "s" : ""}, shown in blue.` : s.count ? `${s.count} item${s.count > 1 ? "s" : ""} on the stack.` : el("span", { class: "bad" }, "This selector found nothing.")));
  if (S.scene.sketches.length) {
    out.push(el("h3", {}, "Profiles"), ...S.scene.sketches.slice(0, 12).map((k, i) => el("button", { class: "sk", onclick: () => onPick({ type: "sketch", id: i }), onmouseenter: () => viewer.markSketch(i), onmouseleave: () => viewer.markSketch(S.shownSketch) }, k.title, k.closed ? "" : el("span", { class: "quiet" }, "  open"))));
    if (S.scene.sketches.length > 12) out.push(el("p", { class: "quiet" }, `and ${S.scene.sketches.length - 12} more`));
  }
  out.push(stepArgs(s));
  if (plane && s.kind !== "feature") out.push(el("h3", {}, `Work plane: ${plane.label}`), el("div", { class: "row" }, el("button", { class: "line", onclick: () => viewer.lookAlong(plane.n) }, "Look straight at it")), more(plane.main));
  else if (plane) out.push(more([["Work plane", plane.label], ...plane.main]));
  return out;
}

async function pieces(put, seq) {
  const sel = [...S.sel], one = sel[0], same = sel.every((s) => s.kind === one.kind && s.body === one.body);
  const [info, meas, sug] = await Promise.all([
    api("inspect", { ref: sel.at(-1) }),
    sel.length === 2 ? api("measure", { a: sel[0], b: sel[1] }) : null,
    same && one.kind !== "body" ? api("suggest", { refs: sel }) : { exact: [], wider: [] },
  ]);
  if (seq !== insSeq) return;
  const out = [];
  if (meas) { viewer.measureLine(meas); out.push(el("div", { class: "big" }, meas.headline), facts(meas.main), more(meas.more)); }
  else if (sel.length > 2) out.push(el("h2", {}, `${sel.length} selected`));
  else out.push(el("h2", {}, info.title), facts(info.main), more(info.more));
  if (info.flat && sel.length === 1) out.push(el("div", { class: "row" }, el("button", { class: "line", onclick: async () => { const d = await api("inspect", { ref: one }); viewer.lookAlong(d.normal); } }, "Look straight at it")));
  if (one.kind !== "body" && same) {
    out.push(el("h3", {}, sel.length > 1 ? "Selectors for exactly these" : "Selectors for exactly this"));
    const fold = (rows, n, label) => rows.length > n ? [...rows.slice(0, n), el("details", {}, el("summary", {}, label(rows.length - n)), rows.slice(n))] : rows;
    out.push(...(sug.exact.length ? fold(sug.exact.map((s) => selRow(s, one)), 1, (n) => `${n} other way${n > 1 ? "s" : ""}`) : [el("p", { class: "quiet" }, "No single selector picks this combination. Select fewer items, or use one of the groups below.")]));
    if (sug.wider.length) out.push(el("h3", {}, "Groups that include it"), ...fold(sug.wider.map((s) => selRow(s, one, true)), 2, (n) => `${n} more group${n > 1 ? "s" : ""}`));
    out.push(features(sug, one, info, sel));
  }
  put(...out);
}
function selRow(s, one, group) {
  const copy = el("button", { class: "line", onclick: async () => { try { await navigator.clipboard.writeText(s.expr); copy.textContent = "Copied"; } catch { editor.insertHere(s.expr); copy.textContent = "Added"; } setTimeout(() => (copy.textContent = "Copy"), 1200); } }, "Copy");
  const act = group ? el("button", { class: "line", onclick: () => { S.sel = s.ids.map((id) => ({ ...one, id })); paintSel(); inspector(); } }, "Select") : copy;
  return el("div", { class: "sel", onmouseenter: () => group && viewer.highlight("group", { body: one.body, kind: one.kind, ids: s.ids }, "--pick", false), onmouseleave: () => viewer.highlight("group", null) },
    el("code", {}, s.expr), act, group ? el("div", { class: "note" }, `${s.count} ${one.kind === "vertex" ? "corners" : one.kind + "s"}`) : s.fragile ? el("div", { class: "note" }, "Uses fixed coordinates, so it can miss after a resize.") : null);
}

// -- adding features ----------------------------------------------------------------------------
const FORMS = {
  fillet: ["Fillet", [["size", "Radius", 2]]], chamfer: ["Chamfer", [["size", "Size", 1]]],
  hole: ["Hole", [["size", "Diameter", 6], ["depth", "Depth, blank for through", ""], ["x", "Offset across", 0], ["y", "Offset up", 0]]],
  boss: ["Boss", [["shape"], ["size", "Diameter or width", 12], ["height", "Height", 8], ["depth", "Extrude", 5], ["x", "Offset across", 0], ["y", "Offset up", 0]]],
  pocket: ["Pocket", [["shape"], ["size", "Diameter or width", 12], ["height", "Height", 8], ["depth", "Depth, blank for through", ""], ["x", "Offset across", 0], ["y", "Offset up", 0]]],
  shell: ["Shell", [["size", "Wall thickness", 2]]],
};
function features(sug, one, info, sel) {
  if (one.kind === "vertex") return null;
  const box = el("div", {}, el("h3", {}, "Add to the part"));
  if (S.step != null) { box.append(el("div", { class: "row" }, el("button", { class: "line", onclick: () => show(null) }, "Go to the finished part to add features"))); return box; }
  if (!S.bodies[one.body]?.canEdit) { box.append(el("p", { class: "quiet" }, "This needs a named part, like  show_object(result).")); return box; }
  if (!sug.exact.length) return null;
  const ops = info.flat && sel.length === 1 ? ["hole", "boss", "pocket", "fillet", "chamfer", "shell"] : ["fillet", "chamfer"], slot = el("div");
  const btns = ops.map((op) => el("button", { class: "line", "aria-pressed": "false", onclick: (e) => { btns.forEach((b) => b.setAttribute("aria-pressed", String(b === e.target))); form(op); } }, FORMS[op][0]));
  const form = (op) => {
    const v = {}, err = el("div", { class: "err", role: "alert" }), f = el("form", { class: "form" });
    const shape = el("select", {}, el("option", { value: "circle" }, "Round"), el("option", { value: "rect" }, "Rectangle"));
    for (const [k, label, def] of FORMS[op][1]) {
      if (k === "shape") { f.append(el("span", {}, "Shape"), shape); v.shape = shape; continue; }
      const i = el("input", { class: "num", value: def, "aria-label": label, autocomplete: "off", list: "dimNames" }), l = el("span", {}, label);
      v[k] = i; f.append(l, i);
      if (k === "height") { const sync = () => { i.hidden = l.hidden = shape.value === "circle"; }; shape.addEventListener("change", sync); sync(); }
    }
    const go = el("button", { class: "main" }, `Add ${FORMS[op][0].toLowerCase()}`);
    f.append(go, err);
    f.onsubmit = async (e) => {
      e.preventDefault();
      go.disabled = true; err.textContent = "";
      try {
        if (S.stale) throw new Error("Your code has changed since the last run. Run it first.");
        const r = await api("feature", { body: one.body, selector: sug.exact[0].expr, op, values: Object.fromEntries(Object.entries(v).map(([k, i]) => [k, i.value])) });
        editor.insertLine(r.line, r.code);
        await run();
      } catch (x) { err.textContent = x.message; }
      go.disabled = false;
    };
    slot.replaceChildren(f);
    f.querySelector("input")?.focus();
  };
  if (info.flat && sel.length === 1) btns.unshift(el("button", { class: "line", onclick: async () => {
    try {
      if (S.stale) throw new Error("Your code has changed since the last run. Run it first.");
      const selector = sug.exact[0].expr, face = await api("face_plane", { body: one.body, selector });
      S.sel = []; clearTry(); viewer.setExplode(0);
      S.tool?.close();
      S.tool = new Draw({ S, viewer, editor, run, inspector }, one.body, selector, face);
    } catch (e) { status(e.message, true); }
  } }, "Draw…"));
  box.append(el("div", { class: "row" }, btns), slot);
  return box;
}

// -- trying selectors ------------------------------------------------------------------------------
let tryTimer, trySeq = 0;
function clearTry() { trySeq++; viewer.highlight("try", null); $("selOut").textContent = ""; $("selOut").className = ""; }
$("sel").oninput = () => { clearTimeout(tryTimer); tryTimer = setTimeout(trySel, 220); };
$("sel").onfocus = () => $("sel").value && trySel();
$("try").onsubmit = async (e) => { e.preventDefault(); const r = await trySel(); if (r?.ids.length && r.kind) { S.sel = r.ids.map((id) => ({ step: S.step, body: r.body, kind: r.kind, id })); paintSel(); inspector(); } };
async function trySel() {
  const seq = ++trySeq, out = $("selOut"), t = $("sel").value, body = S.sel[0]?.body ?? 0;
  viewer.highlight("try", null); out.className = ""; out.textContent = ""; out.title = "";
  if (!t.trim()) return;
  // A bare string follows the edge/face filter, so |Z finds edges when edges are being picked.
  const bare = /^[^.(]*$|^[<>|#+\-%(]/.test(t.trim()) && !/^\.?\w+\(/.test(t.trim()), k = viewer.opts.filter === "edge" ? "edges" : viewer.opts.filter === "vertex" ? "vertices" : "faces";
  try {
    const r = await api("select", { step: S.step, body, expr: bare ? `.${k}("${t.trim().replaceAll('"', "'")}")` : t });
    if (seq !== trySeq) return;
    viewer.highlight("try", { body, kind: r.kind, ids: r.ids }, "--blue");
    out.textContent = r.ids.length ? `${r.ids.length} ${{ face: "face", edge: "edge", vertex: "corner" }[r.kind]}${r.ids.length > 1 ? "s" : ""}` : "Nothing matches";
    out.className = r.ids.length ? "on" : "";
    return { ...r, body };
  } catch (e) { if (seq === trySeq) { out.textContent = "Not a selector yet"; out.title = e.message; out.className = "bad"; } }
}

// -- objects ---------------------------------------------------------------------------------------------
function tree() {
  const t = $("tree"), bodies = viewer.bodies;
  t.hidden = !bodies.length;
  const tog = (label, on, f, title) => { const b = el("button", { class: "tog", "aria-pressed": String(on), title, onclick: () => { const v = b.getAttribute("aria-pressed") !== "true"; b.setAttribute("aria-pressed", String(v)); f(v); viewer.applyLook(); } }, label); return b; };
  const rows = (list) => list.map((b) => el("div", { class: "obj" },
    el("input", { type: "color", value: hex(viewer.color(b)), "aria-label": `Colour of ${b.name}`, oninput: (e) => { viewer.colors[b.name] = e.target.value; viewer.applyLook(); saveColors(); timeline(); } }),
    el("button", { class: "name", onclick: () => onPick({ type: "piece", body: b.id, kind: "body", id: 0 }) }, b.name),
    tog("Solid", b.show, (v) => { b.show = v; }, `Show or hide ${b.name}`), tog("Edges", b.showEdges, (v) => { b.showEdges = v; }, `Show or hide the edges of ${b.name}`)));
  const groups = new Map();
  for (const b of bodies) groups.set(b.assembly, [...(groups.get(b.assembly) || []), b]);
  const groupRows = [...groups].flatMap(([g, list]) => g ? [el("details", { open: true }, el("summary", {}, g), rows(list))] : rows(list));
  const others = (viewer.others || []).map((o) => el("div", { class: "obj" },
    el("input", { type: "color", value: hex(viewer.lane(o.name)), "aria-label": `Colour of ${o.name}`, oninput: (e) => { viewer.colors[o.name] = e.target.value; saveColors(); viewer._context(viewer.data.others); viewer.draw(); timeline(); } }),
    el("span", { class: "name quiet" }, o.name), tog("Shown", o.group.visible, (v) => { o.group.visible = v; viewer.draw(); }, `Show or hide ${o.name}`)));
  const org = viewer.bodies.find((b) => b.origin)?.origin, key = org && (S.step != null || viewer.opts.origin);
  const byObj = S.step == null && org ? (() => { const c = el("input", { type: "checkbox", checked: !!viewer.opts.origin, onchange: () => { viewer.opts.origin = c.checked; savePrefs(); viewer.applyLook(); tree(); } }); return el("label", { class: "opt" }, c, "Colour by original object"); })() : null;
  t.replaceChildren(...[el("h2", {}, "Objects"), ...groupRows, byObj,
    ...(key ? org.names.map((n) => el("div", { class: "obj" }, el("span", { class: "dot", style: `background:${viewer.lane(n)}` }), el("span", { class: "name" }, n))) : []),
    others.length ? el("h3", {}, "Not joined yet") : null, ...others].filter(Boolean));
}
function hex(c) { const x = document.createElement("canvas").getContext("2d"); x.fillStyle = c; return x.fillStyle; }
const saveColors = () => store.set("colors", viewer.colors);
viewer.colors = store.get("colors", {});

// -- view controls ------------------------------------------------------------------------------------------
$("filter").append(...[["auto", "Any"], ["face", "Faces"], ["edge", "Edges"], ["vertex", "Corners"], ["body", "Solids"]].map(([k, t]) => el("button", { "aria-pressed": String(k === "auto"), "data-k": k, onclick: (e) => { viewer.opts.filter = k; [...$("filter").children].forEach((b) => b.setAttribute("aria-pressed", String(b === e.target))); if ($("sel").value) trySel(); } }, t)));
$("views").append(...Object.keys(VIEWS).map((k) => el("button", { onclick: () => viewer.view(k), title: k === "iso" ? "Fit the whole part" : `Look from the ${k}` }, k[0].toUpperCase() + k.slice(1))));
function check(label, key, get = () => viewer.opts[key], set = (v) => viewer.set(key, v)) {
  const c = el("input", { type: "checkbox", checked: get(), onchange: () => { set(c.checked); savePrefs(); } });
  return el("label", { class: "opt" }, c, label);
}
function slide(label, key, min, max, set) {
  const r = el("input", { type: "range", min, max, step: 0.01, value: viewer.opts[key], oninput: () => { (set || ((v) => viewer.set(key, v)))(+r.value); savePrefs(); } });
  return el("label", { class: "opt" }, el("span", {}, label), r);
}
const PREFS = ["context", "others", "origin", "edges", "grid", "axes", "planes", "transparent", "light", "gloss", "perspective"];
const savePrefs = () => store.set("view", Object.fromEntries(PREFS.map((k) => [k, viewer.opts[k]])));
Object.assign(viewer.opts, store.get("view", {}));
if (viewer.opts.perspective) viewer.setPerspective(true);
$("displayPop").append(check("Edges", "edges"), check("Work planes", "planes"), check("Other objects while stepping", "others", () => viewer.opts.others !== false, (v) => { viewer.opts.others = v; show(S.step); }), check("Finished outline while stepping", "context", () => viewer.opts.context !== false, (v) => { viewer.opts.context = v; if (S.step != null) viewer.setGhost(v ? S.final : null, "--muted"); }), check("Grid", "grid"), check("Axes", "axes"), check("See-through", "transparent"), check("Zebra stripes, to check smoothness", "zebra"),
  check("Perspective", "perspective", undefined, (v) => viewer.setPerspective(v)), slide("Light", "light", 0.3, 2), slide("Shine", "gloss", 0, 0.9), slide("Explode", "explode", 0, 1, (v) => viewer.setExplode(v)),
  el("button", { class: "line", onclick: () => { viewer.colors = {}; saveColors(); viewer.applyLook(); tree(); } }, "Reset colours"));
$("clipPop").append(...["x", "y", "z"].map((a) => {
  const r = el("input", { type: "range", min: 0, max: 1, step: 0.002, value: 0.5, disabled: true, "aria-label": `${a.toUpperCase()} section position`, oninput: () => viewer.setClip(a, +r.value) });
  const c = el("input", { type: "checkbox", onchange: () => { r.disabled = !c.checked; viewer.setClip(a, c.checked ? +r.value : null); } });
  return el("div", { class: "opt" }, el("label", { class: "opt" }, c, `Cut ${a.toUpperCase()}`), r);
}));
for (const [btn, pop] of [["displayBtn", "displayPop"], ["clipBtn", "clipPop"], ["exportBtn", "exportPop"]])
  $(btn).onclick = () => { const open = $(pop).hidden; document.querySelectorAll(".pop").forEach((p) => (p.hidden = true)); $(pop).hidden = !open; $(btn).setAttribute("aria-expanded", String(open)); };
document.addEventListener("pointerdown", (e) => { if (!e.target.closest(".menu")) document.querySelectorAll(".pop").forEach((p) => (p.hidden = true)); });
$("exportPop").onclick = async (e) => {
  const f = e.target.dataset.export; if (!f) return;
  $("exportPop").hidden = true;
  if (f === "png") {
    viewer.render();
    const url = viewer.renderer.domElement.toDataURL("image/png");
    el("a", { href: url, download: S.file.replace(/\.py$/, "") + ".png" }).click();
    return status("Saved a picture of this view");
  }
  if (S.stale) await run();
  const name = S.file.replace(/\.py$/, ""), r = await fetch(`/export?format=${f}&name=${encodeURIComponent(name)}`);
  if (!r.ok) return status(await r.text(), true);
  const a = el("a", { href: URL.createObjectURL(await r.blob()), download: `${name}.${f}` });
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  status(`Exported ${name}.${f}`);
};
function setTheme(t) { document.documentElement.dataset.theme = t; $("theme").textContent = t === "dark" ? "Light" : "Dark"; store.set("theme", t); viewer.retheme(); }
$("theme").onclick = () => { setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"); paintSel(); inspector(); tree(); };
setTheme(store.get("theme", matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));

function triad(cam) {
  const c = $("triad"), g = c.getContext("2d"), css = (n) => viewer.css(n);
  g.clearRect(0, 0, 144, 144);
  const q = cam.quaternion.clone().invert();
  [["X", [1, 0, 0], "--ax"], ["Y", [0, 1, 0], "--ay"], ["Z", [0, 0, 1], "--az"]].map(([n, d, col]) => { const v = cam.position.clone().set(...d).applyQuaternion(q); return { n, v, col }; }).sort((a, b) => a.v.z - b.v.z).forEach(({ n, v, col }) => {
    const x = 72 + v.x * 46, y = 72 - v.y * 46;
    g.strokeStyle = g.fillStyle = css(col); g.lineWidth = 5; g.lineCap = "round";
    g.beginPath(); g.moveTo(72, 72); g.lineTo(x, y); g.stroke();
    g.font = '600 24px "Barlow Semi Condensed", sans-serif'; g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText(n, 72 + v.x * 62, 72 - v.y * 62);
  });
}

// -- resizing the code panel ----------------------------------------------------------------------------------
{
  const s = $("splitL"), set = (w) => { w = Math.max(260, Math.min(innerWidth * 0.6, w)); $("left").style.width = w + "px"; store.set("left", w); };
  if (store.get("left")) set(store.get("left"));
  s.onpointerdown = (e) => { s.setPointerCapture(e.pointerId); s.onpointermove = (m) => set(m.clientX); };
  s.onpointerup = () => { s.onpointermove = null; };
  s.onkeydown = (e) => { const d = { ArrowLeft: -20, ArrowRight: 20 }[e.key]; if (d) set($("left").offsetWidth + d); };
}
window.addEventListener("beforeunload", (e) => { if (S.dirty) { save(); e.preventDefault(); } });
export { S, viewer, editor, run, show, status, inspector };
$("sweepBtn").onclick = () => { S.tool?.close(); openSweep({ S, viewer, editor, run, show }); };
api("vocab").then((v) => editor.vocab(v)).catch(() => {});
loadFiles().catch((e) => { status(e.message, true); if (/different version/.test(e.message)) banner(e.message); });

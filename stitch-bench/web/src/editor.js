import { EditorView, basicSetup } from "codemirror";
import { EditorState, StateEffect, StateField, Prec } from "@codemirror/state";
import { Decoration, keymap, ViewPlugin } from "@codemirror/view";
import { indentWithTab, undo, redo } from "@codemirror/commands";
import { python, pythonLanguage } from "@codemirror/lang-python";
import { HighlightStyle, syntaxHighlighting, indentUnit, syntaxTree } from "@codemirror/language";
import { setDiagnostics } from "@codemirror/lint";
import { tags as t } from "@lezer/highlight";

const mark = StateEffect.define();
const marked = StateField.define({
  create: () => Decoration.none,
  update(d, tr) {
    d = d.map(tr.changes);
    for (const e of tr.effects) if (e.is(mark)) d = e.value == null ? Decoration.none : Decoration.set([Decoration.line({ class: "cm-step" }).range(e.value)]);
    return d;
  },
  provide: (f) => EditorView.decorations.from(f),
});
const colours = HighlightStyle.define([
  { tag: [t.keyword, t.operatorKeyword, t.controlKeyword], color: "var(--code-key)" },
  { tag: [t.string], color: "var(--code-str)" },
  { tag: [t.number, t.bool], color: "var(--code-num)", fontWeight: "500" },
  { tag: [t.comment], color: "var(--muted)" },
]);

// -- colouring by layer: fluent API, work planes, OCC ------------------------------
const DIRECT = new Set(["Solid", "Face", "Wire", "Edge", "Shell", "Compound", "Vertex", "Shape", "occ_impl", "wrapped"]);
const PLANES = new Set(["Workplane", "Plane", "Sketch"]);
let groups = {};
const style = Object.fromEntries(["fluent", "plane", "occ"].map((k) => [k, Decoration.mark({ class: "api-" + k })]));
/** Decide which layer each name in the script belongs to. */
function layers(state) {
  const out = [], occ = new Set(), direct = new Set(), text = (n) => state.sliceDoc(n.from, n.to), tree = syntaxTree(state);
  // Names brought in from OCP, or from CadQuery's shape layer.
  tree.iterate({ enter: (n) => {
    if (n.name !== "ImportStatement") return;
    const s = text(n), from = /^from\s+([\w.]+)\s+import\s+([\s\S]+)/.exec(s), imp = /^import\s+(OCP[\w.]*)(?:\s+as\s+(\w+))?/.exec(s);
    if (imp) occ.add(imp[2] || "OCP");
    if (from) for (const part of from[2].replace(/[()]/g, "").split(",")) {
      const [orig, alias] = part.trim().split(/\s+as\s+/), name = alias || orig;
      if (/^OCP\b/.test(from[1])) occ.add(name); else if (/^cadquery/.test(from[1]) && DIRECT.has(orig)) direct.add(name);
    }
  } });
  const isOcc = (n) => { // does the expression to the left of the dot start in the OCC layer?
    if (/\.(val|findSolid)\(\s*\)(?!.*Workplane)/s.test(text(n))) return true; // .val() hands back a bare shape
    const first = /^[\s(]*([A-Za-z_]\w*)(?:\.(\w+))?/.exec(text(n));
    return !!first && (occ.has(first[1]) || direct.has(first[1]) || (/^(cq|cadquery)$/.test(first[1]) && DIRECT.has(first[2])));
  };
  tree.iterate({ enter: (n) => {
    let g = null;
    if (n.name === "VariableName") { const s = text(n); if (occ.has(s) || direct.has(s)) g = "occ"; else if (PLANES.has(s)) g = "plane"; }
    else if (n.name === "PropertyName") {
      const s = text(n), left = n.node.parent?.firstChild, known = groups[s];
      if (DIRECT.has(s) || (left && isOcc(left))) g = "occ";
      else if (PLANES.has(s) || known?.includes("plane")) g = "plane";
      else if (known?.includes("fluent")) g = "fluent";
      else if (known) g = "occ";
    }
    if (g && n.to > n.from) out.push(style[g].range(n.from, n.to));
  } });
  return Decoration.set(out, true);
}
const refresh = StateEffect.define();
const byLayer = ViewPlugin.fromClass(class {
  constructor(v) { this.decorations = layers(v.state); this.tree = syntaxTree(v.state); }
  update(u) {
    if (u.docChanged || this.tree !== syntaxTree(u.state) || u.transactions.some((t) => t.effects.some((e) => e.is(refresh)))) { this.tree = syntaxTree(u.state); this.decorations = layers(u.state); }
  }
}, { decorations: (p) => p.decorations });

let words = [];
/** After a dot, offer CadQuery's own methods with their arguments. */
function complete(ctx) {
  const m = ctx.matchBefore(/\.\w*$/);
  return m && words.length ? { from: m.from + 1, options: words, validFor: /^\w*$/ } : null;
}

export class Editor {
  vocab(v) {
    groups = Object.fromEntries(Object.entries(v).map(([k, on]) => [k, on.map((o) => o.group)]));
    this.view.dispatch({ effects: refresh.of(null) });
    words = Object.entries(v).map(([label, on]) => ({ label, type: on[0].group, detail: on.map((o) => o.on)[0], boost: on[0].on === "Workplane" ? 1 : on[0].group === "occ" ? -1 : 0,
      info: () => { const d = document.createElement("div"); d.className = "help"; for (const o of on) { const c = document.createElement("code"); c.textContent = `${label}(${o.sig})`; const p = document.createElement("p"); p.textContent = o.doc; d.append(c, p); } return d; } }));
  }
  constructor(host, { onEdit, onRun, onSave }) {
    this.tracked = [];
    this.view = new EditorView({
      parent: host,
      state: EditorState.create({
        extensions: [
          Prec.highest(keymap.of([
            { key: "Mod-Enter", run: () => (onRun(), true) },
            { key: "Mod-s", run: () => (onSave(), true) },
          ])),
          basicSetup, keymap.of([indentWithTab]), python(), pythonLanguage.data.of({ autocomplete: complete }), indentUnit.of("    "), syntaxHighlighting(colours), byLayer, marked,
          EditorView.contentAttributes.of({ "aria-label": "Part code" }),
          EditorView.updateListener.of((u) => {
            if (!u.docChanged) return;
            for (const x of this.tracked) { x.from = u.changes.mapPos(x.from, -1); x.to = u.changes.mapPos(x.to, 1); }
            if (!this.silent) onEdit();
          }),
        ],
      }),
    });
  }
  get text() { return this.view.state.doc.toString(); }
  load(text) {
    this.silent = true;
    this.view.dispatch({ changes: { from: 0, to: this.view.state.doc.length, insert: text }, selection: { anchor: 0 } });
    this.silent = false;
  }
  offset(line, col) { const d = this.view.state.doc; return d.line(Math.min(Math.max(line, 1), d.lines)).from + col; }
  /** Follow pieces of code (dimension values, call arguments) as the text moves around them. */
  track(items) {
    this.tracked = items.map((x) => Object.assign(x, { from: this.offset(x.span[0], x.span[1]), to: this.offset(x.span[2], x.span[3]) }));
  }
  replace(item, text) { this.view.dispatch({ changes: { from: item.from, to: item.to, insert: text }, userEvent: "input" }); }
  insertLine(line, text) {
    const d = this.view.state.doc, end = line > d.lines;
    const from = end ? d.length : d.line(line).from;
    this.view.dispatch({ changes: { from, insert: end ? "\n" + text : text + "\n" }, scrollIntoView: true, selection: { anchor: from + (end ? 1 : 0) } });
  }
  /** Replace only what differs, so undo and the cursor behave. */
  swap(next) {
    const now = this.text; let a = 0, b = 0;
    while (a < now.length && a < next.length && now[a] === next[a]) a++;
    while (b < now.length - a && b < next.length - a && now[now.length - 1 - b] === next[next.length - 1 - b]) b++;
    this.view.dispatch({ changes: { from: a, to: now.length - b, insert: next.slice(a, next.length - b) } });
  }
  insertHere(text) { const s = this.view.state.selection.main; this.view.dispatch({ changes: { from: s.from, to: s.to, insert: text }, selection: { anchor: s.from + text.length } }); this.view.focus(); }
  showLine(line) {
    if (line == null) return this.view.dispatch({ effects: mark.of(null) });
    const p = this.offset(line, 0);
    this.view.dispatch({ effects: [mark.of(p), EditorView.scrollIntoView(p, { y: "nearest", yMargin: 60 })] });
  }
  error(e) {
    let ds = [];
    if (e) { const l = this.view.state.doc.line(Math.min(Math.max(e.line, 1), this.view.state.doc.lines)); ds = [{ from: l.from + (l.text.length - l.text.trimStart().length), to: Math.max(l.to, l.from), severity: "error", message: e.message }]; }
    this.view.dispatch(setDiagnostics(this.view.state, ds));
    if (e) this.view.dispatch({ effects: EditorView.scrollIntoView(this.offset(e.line, 0), { y: "center" }) });
  }
  undo() { undo(this.view); }
  redo() { redo(this.view); }
}

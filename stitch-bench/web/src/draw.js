// Drawing on a flat face: click shapes on, adjust the numbers, then cut or raise them.
import * as THREE from "three";
import { $, el, api, tidy } from "./ui.js";
import { evaluate } from "./expr.js";

const NAMES = { rect: "Rectangle", circle: "Circle", slot: "Slot", path: "Outline" };
const HOW = {
  rect: "Click one corner, then the opposite one.", circle: "Click the centre, then the edge.",
  slot: "Click the centre of each end.", path: "Click each corner. Click the first one again to close it.",
};
const FIELDS = {
  rect: [["size", "Width"], ["height", "Height"]], circle: [["size", "Diameter"]],
  slot: [["size", "Length"], ["height", "Width"], ["angle", "Angle"]], path: [],
};

export class Draw {
  constructor(app, body, selector, face) {
    Object.assign(this, { app, V: app.viewer, body, selector, face, shapes: [], kind: "rect", pts: [], on: -1 });
    this.o = new THREE.Vector3(...face.origin); this.x = new THREE.Vector3(...face.x); this.y = new THREE.Vector3(...face.y); this.n = new THREE.Vector3(...face.n);
    this.plane = new THREE.Plane().setFromNormalAndCoplanarPoint(this.n, this.o);
    const raw = face.size / 40, p = Math.pow(10, Math.floor(Math.log10(raw)));
    this.grid = [1, 2, 5, 10].map((k) => k * p).find((g) => g >= raw) || 1;
    this.layer = new THREE.Group();
    this.V.scene.add(this.layer);
    this.V.controls.enableRotate = false;
    this.V.highlight("selected", null); this.V.measureLine(null);
    // Look straight on, with the face's own X to the right.
    this.up = this.V.camera.up.clone();
    this.V.lookAlong(face.n);
    this.V.tool = { move: (m) => this.move(m), click: (m) => this.click(m) };
    this.panel(); this.paint();
  }
  names() { return Object.fromEntries(this.app.S.dims.map((d) => [d.name, d.value])); }
  num(v) { return evaluate(v, this.names()); }
  world(u, v) { return this.o.clone().addScaledVector(this.x, u).addScaledVector(this.y, v); }
  local([mx, my]) {
    const hit = this.V.ray(mx, my).ray.intersectPlane(this.plane, new THREE.Vector3());
    if (!hit) return null;
    hit.sub(this.o);
    const raw = [hit.dot(this.x), hit.dot(this.y)];
    const near = (list, tol) => { let b = null, bd = tol; for (const s of list) { const q = this.V.project(this.world(s[0], s[1])), d = Math.hypot(q[0] - mx, q[1] - my); if (d < bd) { bd = d; b = s; } } return b; };
    if (this.kind === "path" && this.pts.length > 2 && near([this.pts[0]], 12)) return [...this.pts[0], "close"];
    const s = near([...this.face.snaps, ...this.shapes.filter((k) => k.kind !== "path").map((k) => [this.num(k.x), this.num(k.y), "shape centre"])], 10);
    if (s) return s;
    return raw.map((c) => +(Math.round(c / this.grid) * this.grid).toFixed(6));
  }
  move(m) {
    this.at = this.local(m);
    this.V.tag("snap", this.at?.[2] ? { at: this.world(this.at[0], this.at[1]).toArray(), text: this.at[2] === "close" ? "Close the outline" : `Snap to ${this.at[2]}`, cls: "plane" } : this.at && this.pts.length ? { at: this.world(this.at[0], this.at[1]).toArray(), text: this.reading(), cls: "measure" } : null);
    this.paint();
  }
  reading() {
    const [a, b] = [this.pts.at(-1), this.at], dx = Math.abs(b[0] - a[0]), dy = Math.abs(b[1] - a[1]);
    return this.kind === "rect" ? `${tidy(dx)} × ${tidy(dy)}` : this.kind === "circle" ? `⌀${tidy(2 * Math.hypot(dx, dy))}` : tidy(Math.hypot(dx, dy));
  }
  click(m) {
    const p = this.local(m);
    if (!p) return;
    if (this.kind === "path") {
      if (p[2] === "close") { this.add({ kind: "path", points: this.pts.map((q) => q.slice(0, 2).map(tidy)) }); return; }
      this.pts.push(p.slice(0, 2));
    } else if (!this.pts.length) this.pts = [p.slice(0, 2)];
    else {
      const s = this.make(this.pts[0], p);
      if (s) this.add(s);
    }
    this.paint();
  }
  make(a, b) {
    const d = Math.hypot(b[0] - a[0], b[1] - a[1]), T = tidy, mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    if (d < 1e-6) return null;
    if (this.kind === "circle") return { kind: "circle", x: T(a[0]), y: T(a[1]), size: T(2 * d), mirror: "" };
    if (this.kind === "rect") { const w = Math.abs(b[0] - a[0]), h = Math.abs(b[1] - a[1]); return w && h ? { kind: "rect", x: T(mid[0]), y: T(mid[1]), size: T(w), height: T(h), mirror: "" } : null; }
    const w = Math.max(this.grid, +(d / 2).toPrecision(2)); let ang = (Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI;
    if (ang <= -90) ang += 180; if (ang > 90) ang -= 180;
    return { kind: "slot", x: T(mid[0]), y: T(mid[1]), size: T(d + w), height: T(w), angle: T(ang), mirror: "" };
  }
  add(s) { this.shapes.push(s); this.pts = []; this.on = this.shapes.length - 1; this.V.tag("snap", null); this.panel(); this.paint(); }

  /** Closed loops of [u, v] for one shape, repeats included. */
  loops(s) {
    if (s.kind === "path") return [s.points.map((p) => p.map((c) => this.num(c)))];
    const x = this.num(s.x), y = this.num(s.y), a = this.num(s.size), b = this.num(s.height ?? 0);
    let at = [[x, y]];
    if (["x", "both"].includes(s.mirror) && x) at.push([-x, y]);
    if (["y", "both"].includes(s.mirror) && y) at.push(...at.map(([p, q]) => [p, -q]));
    const arc = (cx, cy, r, f, t, n) => Array.from({ length: n + 1 }, (_, i) => { const g = f + ((t - f) * i) / n; return [cx + r * Math.cos(g), cy + r * Math.sin(g)]; });
    let base;
    if (s.kind === "circle") base = arc(0, 0, a / 2, 0, 2 * Math.PI, 48);
    else if (s.kind === "rect") base = [[-a / 2, -b / 2], [a / 2, -b / 2], [a / 2, b / 2], [-a / 2, b / 2]];
    else {
      const h = (a - b) / 2, g = (this.num(s.angle || 0) * Math.PI) / 180, P = Math.PI / 2;
      base = [...arc(h, 0, b / 2, -P, P, 16), ...arc(-h, 0, b / 2, P, 3 * P, 16)].map(([p, q]) => [p * Math.cos(g) - q * Math.sin(g), p * Math.sin(g) + q * Math.cos(g)]);
    }
    return at.map(([p, q]) => base.map(([u, v]) => [p + u, q + v]));
  }
  paint() {
    this.V._clear(this.layer);
    const css = (n) => this.V.css(n);
    const line = (loop, col, w, closed = true) => {
      const pts = (closed ? [...loop, loop[0]] : loop).map(([u, v]) => this.world(u, v)), pos = [];
      for (let i = 1; i < pts.length; i++) pos.push(...pts[i - 1].toArray(), ...pts[i].toArray());
      if (!pos.length || pos.some((x) => !isFinite(x))) return;
      const l = this.V._fat(pos, css(col), w, { depthTest: false }); l.renderOrder = 12; this.layer.add(l);
    };
    const e = this.face.size * 1.15;
    line([[-e, 0], [e, 0]], "--muted", 1, false); line([[0, -e], [0, e]], "--muted", 1, false);
    this.shapes.forEach((s, i) => this.loops(s).forEach((l) => line(l, i === this.on ? "--pick" : "--blue", 3)));
    if (this.pts.length && this.at) {
      if (this.kind === "path") line([...this.pts, this.at], "--pick", 2.5, false);
      else { const s = this.make(this.pts[0], this.at); if (s) this.loops(s).forEach((l) => line(l, "--pick", 2.5)); }
    }
    if (this.at) this.layer.add(this.V._points([this.world(this.at[0], this.at[1]).toArray()], css("--pick"), this.layer));
    this.V.draw();
  }
  panel() {
    const P = $("toolpanel"), err = el("div", { class: "bad", role: "alert" });
    const input = (s, k, label) => el("label", { class: "form" }, el("span", {}, label), el("input", { class: "num", value: s[k], spellcheck: false, autocomplete: "off", oninput: (e) => { s[k] = e.target.value; e.target.classList.toggle("bad", !isFinite(this.num(s[k]))); this.paint(); } }));
    const rows = this.shapes.map((s, i) => {
      const open = i === this.on;
      const head = el("div", { class: "obj" }, el("button", { class: "name", "aria-expanded": String(open), onclick: () => { this.on = open ? -1 : i; this.panel(); this.paint(); } }, NAMES[s.kind]), el("button", { class: "tog", "aria-label": `Remove ${NAMES[s.kind]} ${i + 1}`, onclick: () => { this.shapes.splice(i, 1); this.on = -1; this.panel(); this.paint(); } }, "Remove"));
      if (!open) return head;
      if (s.kind === "path") return el("div", {}, head, el("p", { class: "quiet" }, `${s.points.length} corners`));
      const rep = el("select", { "aria-label": "Repeat", onchange: () => { s.mirror = rep.value; this.paint(); } }, [["", "Once"], ["x", "Mirrored left and right"], ["y", "Mirrored up and down"], ["both", "All four corners"]].map(([v, t]) => el("option", { value: v }, t)));
      rep.value = s.mirror;
      return el("div", {}, head, FIELDS[s.kind].map(([k, l]) => input(s, k, l)), input(s, "x", "Centre across"), input(s, "y", "Centre up"), rep);
    });
    this.op ??= "pocket"; this.depth ??= "";
    const op = el("select", { "aria-label": "What to do", onchange: () => { this.op = op.value; if (this.op === "boss" && !this.depth) this.depth = "5"; this.panel(); } }, el("option", { value: "pocket" }, "Cut into the part"), el("option", { value: "boss" }, "Raise from the face"));
    op.value = this.op;
    const depth = el("input", { class: "num", value: this.depth, "aria-label": "Depth", placeholder: this.op === "pocket" ? "through" : "", oninput: () => { this.depth = depth.value; } });
    const go = el("button", { class: "main", disabled: !this.shapes.length, onclick: async () => {
      go.disabled = true; err.textContent = "";
      try {
        const r = await api("draw", { body: this.body, selector: this.selector, shapes: this.shapes, op: this.op, depth: this.depth });
        this.close(); this.app.editor.insertLine(r.line, r.code); await this.app.run();
      } catch (x) { err.textContent = x.message; go.disabled = false; }
    } }, this.op === "pocket" ? "Cut" : "Raise");
    P.hidden = false;
    P.replaceChildren(
      el("h2", {}, "Draw on this face"),
      el("div", { class: "row" }, Object.keys(NAMES).map((k) => el("button", { class: "line", "aria-pressed": String(k === this.kind), onclick: () => { this.kind = k; this.pts = []; this.panel(); this.paint(); } }, NAMES[k]))),
      el("p", { class: "quiet" }, HOW[this.kind], " Right-drag moves the view, Escape leaves."), ...rows,
      el("label", { class: "form" }, el("span", {}, "Snap every"), el("input", { type: "number", class: "num", min: 0.01, step: "any", value: this.grid, onchange: (e) => { if (+e.target.value > 0) this.grid = +e.target.value; } })),
      el("div", { class: "form" }, op, depth),
      this.shapes.length && this.app.S.dims.length ? el("p", { class: "quiet" }, "Sizes can use your dimensions, like width / 2.") : "",
      el("div", { class: "row" }, go, el("button", { class: "line", onclick: () => this.close() }, "Cancel")), err);
  }
  close() {
    this.V._clear(this.layer); this.V.scene.remove(this.layer); this.V.tag("snap", null);
    this.V.tool = null; this.V.controls.enableRotate = true;
    $("toolpanel").hidden = true;
    this.app.S.tool = null; this.V.view("iso"); this.app.inspector();
  }
}

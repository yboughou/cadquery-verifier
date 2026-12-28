import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { LineSegments2 } from "three/examples/jsm/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/examples/jsm/lines/LineSegmentsGeometry.js";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";

const V = (a) => new THREE.Vector3(a[0], a[1], a[2]);
const segs = (lines) => {
  const out = [];
  for (const l of lines) for (let i = 0; i + 5 < l.length; i += 3) out.push(l[i], l[i + 1], l[i + 2], l[i + 3], l[i + 4], l[i + 5]);
  return out;
};

export const VIEWS = {
  iso: [1, -1.1, 0.8], front: [0, -1, 0], back: [0, 1, 0], right: [1, 0, 0], left: [-1, 0, 0], top: [0, -0.0001, 1], bottom: [0, -0.0001, -1],
};

export class Viewer {
  constructor(host, on) {
    this.host = host;
    this.on = on;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.localClippingEnabled = true;
    host.prepend(this.renderer.domElement);
    this.labels = document.createElement("div");
    this.labels.className = "labels";
    host.append(this.labels);
    this.scene = new THREE.Scene();
    this.ortho = new THREE.OrthographicCamera(-1, 1, 1, -1, -1e5, 1e5);
    this.persp = new THREE.PerspectiveCamera(32, 1, 0.1, 1e5);
    this.camera = this.ortho;
    for (const c of [this.ortho, this.persp]) c.up.set(0, 0, 1);
    this.ambient = new THREE.HemisphereLight(0xffffff, 0x8a949b, 1.5);
    this.key = new THREE.DirectionalLight(0xffffff, 1.9);
    this.scene.add(this.ambient, this.key, this.key.target);
    this.root = new THREE.Group();       // the part
    this.marks = new THREE.Group();      // highlights that belong to no body
    this.sketchLayer = new THREE.Group();
    this.planeLayer = new THREE.Group();
    this.helpers = new THREE.Group();
    this.ghost = new THREE.Group();
    this.context = new THREE.Group();    // other objects waiting to be joined
    this.lanes = {};
    this.scene.add(this.root, this.ghost, this.context, this.marks, this.sketchLayer, this.planeLayer, this.helpers);
    this.bodies = [];
    this.sketches = [];
    this.planes = [];
    this.hl = {};
    this.tags = [];
    this.opts = { filter: "auto", transparent: false, edges: true, zebra: false, grid: false, axes: false, planes: false, explode: 0, perspective: false, light: 1, gloss: 0.35 };
    this.clip = { x: null, y: null, z: null };
    this.clipPlanes = [];
    this.colors = {};
    this.box = new THREE.Box3(new THREE.Vector3(-20, -20, -20), new THREE.Vector3(20, 20, 20));
    this._controls();
    this._events();
    new ResizeObserver(() => this.resize()).observe(host);
    this.resize();
    this.view("iso", false);
  }

  _controls() {
    const target = this.controls ? this.controls.target.clone() : new THREE.Vector3();
    this.controls?.dispose();
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.target.copy(target);
    this.controls.zoomToCursor = true;
    this.controls.enableDamping = false;
    this.controls.addEventListener("change", () => this.draw());
    this.controls.addEventListener("start", () => { this.moving = true; this.anim = null; });
    this.controls.addEventListener("end", () => { this.moving = false; });
    this.controls.enabled = !this.locked;
  }

  // -- drawing ---------------------------------------------------------------
  draw() {
    if (this.queued) return;
    this.queued = true;
    requestAnimationFrame(() => { this.queued = false; this.render(); });
  }
  render() {
    if (this.anim) {
      const a = this.anim, t = Math.min(1, (performance.now() - a.t0) / a.ms), k = 1 - Math.pow(1 - t, 3);
      const dir = a.d0.clone().lerp(a.d1, k);
      if (dir.lengthSq() < 1e-6) dir.copy(a.d1);
      dir.normalize();
      this.controls.target.lerpVectors(a.t0v, a.t1v, k);
      this.camera.position.copy(this.controls.target).addScaledVector(dir, a.r0 + (a.r1 - a.r0) * k);
      if (this.camera === this.ortho) this.ortho.zoom = a.z0 + (a.z1 - a.z0) * k;
      this.camera.lookAt(this.controls.target);
      this.camera.updateProjectionMatrix();
      if (t < 1) this.draw(); else { this.anim = null; this.controls.update(); }
    }
    this.camera.updateMatrixWorld();
    const q = this.camera.quaternion;
    this.key.position.copy(this.controls.target).add(new THREE.Vector3(-0.45, 0.75, 1).applyQuaternion(q).multiplyScalar(1000));
    this.key.target.position.copy(this.controls.target);
    this.renderer.render(this.scene, this.camera);
    this._placeLabels();
    this.on.camera?.(this.camera);
  }
  resize() {
    const w = Math.max(1, this.host.clientWidth), h = Math.max(1, this.host.clientHeight);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(w, h);
    this.w = w; this.h = h;
    const s = this.span || 60;
    this.ortho.left = (-s * w) / h / 2; this.ortho.right = (s * w) / h / 2;
    this.ortho.top = s / 2; this.ortho.bottom = -s / 2;
    this.ortho.updateProjectionMatrix();
    this.persp.aspect = w / h;
    this.persp.updateProjectionMatrix();
    this.draw();
  }

  // -- camera ------------------------------------------------------------------
  size() { return Math.max(this.box.getSize(new THREE.Vector3()).length(), 1); }
  view(name, animate = true, dirOverride) {
    const d1 = (dirOverride || V(VIEWS[name])).clone().normalize();
    if (Math.abs(d1.z) > 0.9999) d1.set(0, -0.0002, Math.sign(d1.z)).normalize();
    const c = this.box.getCenter(new THREE.Vector3()), size = this.size();
    // Fit the box as seen from this direction, leaving room for the panels' controls.
    const right = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 0, 1), d1).normalize(), up = new THREE.Vector3().crossVectors(d1, right);
    let mw = 0, mh = 0;
    for (let i = 0; i < 8; i++) {
      const p = new THREE.Vector3(i & 1 ? this.box.max.x : this.box.min.x, i & 2 ? this.box.max.y : this.box.min.y, i & 4 ? this.box.max.z : this.box.min.z).sub(c);
      mw = Math.max(mw, Math.abs(p.dot(right))); mh = Math.max(mh, Math.abs(p.dot(up)));
    }
    const need = Math.max(mh * 2 / 0.68, (mw * 2 * this.h) / this.w / 0.78, 0.5);
    if (!this.span) { this.span = need; this.resize(); }
    const z1 = (this.ortho.top - this.ortho.bottom) / need;
    const r1 = this.camera === this.persp ? need / 2 / Math.tan((this.persp.fov * Math.PI) / 360) + size * 0.3 : size * 3;
    this._fly(d1, c, r1, z1, animate);
  }
  _fly(d1, t1v, r1, z1, animate) {
    const off = this.camera.position.clone().sub(this.controls.target);
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.anim = { t0: performance.now(), ms: animate && !reduce ? 320 : 0.001, d0: off.lengthSq() ? off.clone().normalize() : d1.clone(), d1, t0v: this.controls.target.clone(), t1v, r0: off.length(), r1, z0: this.ortho.zoom, z1 };
    if (this.anim.ms < 1) this.anim.t0 -= 10;
    this.draw();
  }
  /** Zoom out, keeping the angle, when a preview has outgrown the view. */
  refit(animate) { this.view(null, animate, this.camera.position.clone().sub(this.controls.target)); }
  lookAlong(n) { this.view(null, true, V(n)); }
  setPerspective(on) {
    this.opts.perspective = on;
    const dir = this.camera.position.clone().sub(this.controls.target).normalize();
    this.camera = on ? this.persp : this.ortho;
    this.camera.position.copy(this.controls.target).addScaledVector(dir, this.size() * 3);
    this._controls();
    this.view(null, false, dir);
  }

  // -- the part ------------------------------------------------------------------
  setScene(data, keepView) {
    this.hover = null;
    this.data = data;
    this._clear(this.root); this._clear(this.sketchLayer); this._clear(this.planeLayer);
    for (const k of Object.keys(this.hl)) this.highlight(k, null);
    this.measureLine(null);
    this.bodies = data.bodies.map((b) => this._body(b));
    this.box = new THREE.Box3();
    for (const b of this.bodies) this.box.union(b.box);
    this._sketches(data.sketches);
    this._context(data.others || []);
    for (const s of this.sketches) for (const l of s.lines) for (let i = 0; i < l.length; i += 3) this.box.expandByPoint(new THREE.Vector3(l[i], l[i + 1], l[i + 2]));
    if (this.box.isEmpty()) this.box.set(new THREE.Vector3(-20, -20, -20), new THREE.Vector3(20, 20, 20));
    this.planes = data.planes;
    this._planes();
    this._helpers();
    this.applyLook();
    this.setExplode(this.opts.explode);
    this.applyClip();
    if (!keepView) this.view(null, false, this.first ? this.camera.position.clone().sub(this.controls.target) : V(VIEWS.iso));
    this.first = true;
    this.draw();
  }
  _clear(g) {
    g.traverse((o) => { o.geometry?.dispose?.(); if (o.material) [].concat(o.material).forEach((m) => m.dispose()); });
    g.clear();
  }
  _body(b) {
    const group = new THREE.Group(), geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(b.positions, 3));
    geo.setIndex(b.indices);
    geo.computeVertexNormals();
    geo.computeBoundingBox();
    const mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }));
    const cap = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ side: THREE.BackSide }));
    cap.visible = false;
    const lines = this._fat(segs(b.edges), 0x000000, 1.3);
    group.add(mesh, cap, lines);
    this.root.add(group);
    if (b.origin) {
      // Colour each face by the object it came from.
      const col = new Float32Array(b.positions.length), c = new THREE.Color();
      b.faces.forEach(([at, n], f) => {
        c.set(b.origin.faces[f] ? this.lane(b.origin.faces[f]) : this.css("--part"));
        for (let i = at; i < at + n; i++) c.toArray(col, b.indices[i] * 3);
      });
      geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    }
    // Which face each triangle belongs to.
    const triFace = new Uint32Array(b.indices.length / 3);
    b.faces.forEach(([s, n], f) => triFace.fill(f, s / 3, (s + n) / 3));
    const box = geo.boundingBox.isEmpty() ? new THREE.Box3() : geo.boundingBox.clone();
    if (!b.positions.length) for (const l of b.edges) for (let i = 0; i < l.length; i += 3) box.expandByPoint(new THREE.Vector3(l[i], l[i + 1], l[i + 2]));
    return { ...b, group, mesh, cap, lines, triFace, box, show: true, showEdges: true };
  }
  _fat(positions, color, width, extra = {}) {
    const g = new LineSegmentsGeometry();
    g.setPositions(positions.length ? positions : [0, 0, 0, 0, 0, 0]);
    const m = new LineMaterial({ color, linewidth: width, ...extra });
    const l = new LineSegments2(g, m);
    l.visible = positions.length > 0;
    l.frustumCulled = false;
    return l;
  }
  css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  lane(name) { return this.colors[name] || this.css("--o" + ((this.lanes[name] ?? 0) % 8)); }
  byOrigin(b) { return !!b.origin && !!(this.stepping || this.opts.origin); }
  _context(list) {
    this._clear(this.context);
    this.others = list.map((b) => {
      const g = new THREE.BufferGeometry(), col = this.lane(b.name), group = new THREE.Group();
      g.setAttribute("position", new THREE.Float32BufferAttribute(b.positions, 3)); g.setIndex(b.indices); g.computeVertexNormals();
      const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: col, transparent: true, opacity: 0.28, roughness: 0.8, depthWrite: false, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 2 }));
      const l = this._fat(segs(b.edges), col, 1.4, { transparent: true, opacity: 0.85 });
      group.add(m, l);
      group.visible = this.opts.others !== false;
      this.context.add(group);
      return { ...b, group };
    });
  }
  color(b) { return this.colors[b.name] || b.color || (this.stepping ? this.lane(b.name) : this.css("--part")); }

  applyLook() {
    const o = this.opts;
    this.ambient.intensity = 1.5 * o.light;
    this.key.intensity = 1.9 * o.light;
    for (const b of this.bodies) {
      const alpha = Math.min(b.alpha ?? 1, o.transparent ? 0.35 : 1);
      b.mesh.material.dispose();
      if (o.zebra) b.mesh.material = zebra();
      else {
        b.mesh.material = new THREE.MeshStandardMaterial({ color: this.byOrigin(b) ? 0xffffff : this.color(b), vertexColors: this.byOrigin(b), roughness: 1 - o.gloss, metalness: 0.05, side: THREE.DoubleSide });
      }
      Object.assign(b.mesh.material, { polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, transparent: alpha < 1, opacity: alpha, depthWrite: alpha >= 1 });
      b.cap.material.color.set(this.color(b)).multiplyScalar(0.62);
      b.lines.material.color.set(this.css("--edge"));
      b.mesh.visible = b.show;
      b.lines.visible = b.showEdges && o.edges && b.edges.length > 0;
      b.group.visible = true;
    }
    this.applyClip();
    this.draw();
  }
  setExplode(k) {
    this.opts.explode = k;
    const c = this.box.getCenter(new THREE.Vector3());
    for (const b of this.bodies) {
      const d = this.bodies.length > 1 && !b.box.isEmpty() ? b.box.getCenter(new THREE.Vector3()).sub(c) : new THREE.Vector3();
      b.group.position.copy(d.multiplyScalar(k * 1.5));
    }
    this.draw();
  }

  // -- clipping --------------------------------------------------------------------
  setClip(axis, t) { this.clip[axis] = t; this.applyClip(); }
  applyClip() {
    this.clipPlanes = [];
    ["x", "y", "z"].forEach((a) => {
      if (this.clip[a] == null) return;
      const n = new THREE.Vector3(); n[a] = -1;
      const lo = this.box.min[a], hi = this.box.max[a], pad = (hi - lo) * 0.002 + 1e-4;
      this.clipPlanes.push(new THREE.Plane(n, lo - pad + (hi - lo + 2 * pad) * this.clip[a]));
    });
    for (const b of this.bodies) {
      for (const m of [b.mesh.material, b.cap.material, b.lines.material]) m.clippingPlanes = this.clipPlanes;
      b.mesh.material.side = this.clipPlanes.length ? THREE.FrontSide : THREE.DoubleSide;
      b.cap.visible = b.show && this.clipPlanes.length > 0 && !this.opts.transparent;
    }
    this.draw();
  }
  _clipped(p) { return this.clipPlanes.some((c) => c.distanceToPoint(p) < -1e-6); }

  // -- helpers: grid and axes ----------------------------------------------------------
  _helpers() {
    this._clear(this.helpers);
    const s = this.size(), step = Math.pow(10, Math.floor(Math.log10(s / 4))), n = Math.ceil((s * 0.9) / step / 5) * 5;
    this.gridStep = step;
    if (this.opts.grid) {
      const minor = [], major = [];
      for (let i = -n; i <= n; i++) (i % 5 ? minor : major).push([i * step, -n * step, 0, i * step, n * step, 0], [-n * step, i * step, 0, n * step, i * step, 0]);
      const add = (l, o) => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(l.flat(), 3)); this.helpers.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: this.css("--muted"), transparent: true, opacity: o }))); };
      add(minor, 0.16); add(major, 0.38);
    }
    if (this.opts.axes) [["--ax", [1, 0, 0]], ["--ay", [0, 1, 0]], ["--az", [0, 0, 1]]].forEach(([c, d]) => {
      const l = this._fat([0, 0, 0, ...d.map((x) => x * s * 0.62)], this.css(c), 2, { depthTest: false });
      l.renderOrder = 6; this.helpers.add(l);
    });
    this.draw();
  }
  set(name, v) {
    this.opts[name] = v;
    if (name === "grid" || name === "axes") this._helpers();
    else if (name === "planes") this._planes();
    else this.applyLook();
  }

  // -- sketches and planes ----------------------------------------------------------------
  _sketches(list) {
    this.sketches = list.map((s) => {
      const line = this._fat(segs(s.lines), this.css("--blue"), 2.6, { depthTest: false });
      line.renderOrder = 8;
      this.sketchLayer.add(line);
      return { ...s, line };
    });
  }
  markSketch(i) {
    this.sketches.forEach((s, j) => { s.line.material.linewidth = i === j ? 4.5 : 2.6; s.line.material.color.set(this.css(i === j ? "--pick" : "--blue")); });
    this.draw();
  }
  planeSize() { return this.size() * 0.36; }
  _planes() {
    this._clear(this.planeLayer);
    this.planeMeshes = [];
    const show = this.opts.planes || this.forcePlanes, h = this.planeSize();
    if (!show) return this.draw();
    this.planes.forEach((p, i) => {
      const m = new THREE.Matrix4().makeBasis(V(p.x), V(p.y), V(p.n)).setPosition(V(p.origin)), g = new THREE.Group();
      g.applyMatrix4(m);
      const quad = new THREE.Mesh(new THREE.PlaneGeometry(2 * h, 2 * h), new THREE.MeshBasicMaterial({ color: this.css("--plane"), transparent: true, opacity: 0.07, side: THREE.DoubleSide, depthWrite: false }));
      quad.userData.plane = i;
      const b = this._fat([-h, -h, 0, h, -h, 0, h, -h, 0, h, h, 0, h, h, 0, -h, h, 0, -h, h, 0, -h, -h, 0], this.css("--plane"), 1, { transparent: true, opacity: 0.55 });
      const x = this._fat([0, 0, 0, h * 0.35, 0, 0], this.css("--ax"), 2.4, { depthTest: false }), y = this._fat([0, 0, 0, 0, h * 0.35, 0], this.css("--ay"), 2.4, { depthTest: false });
      x.renderOrder = y.renderOrder = 7;
      g.add(quad, b, x, y);
      this.planeLayer.add(g);
      this.planeMeshes.push(quad);
    });
    this.draw();
  }

  // -- highlights ----------------------------------------------------------------------------
  /** spec: {body, kind, ids, points} or null */
  highlight(name, spec, color = "--pick", strong = true) {
    for (const o of this.hl[name] || []) { o.parent?.remove(o); o.geometry.dispose(); o.material.dispose(); }
    this.hl[name] = [];
    for (const s of [].concat(spec || [])) {
      const b = this.bodies[s.body], out = this.hl[name], col = this.css(color);
      if (s.points?.length) out.push(this._points(s.points, col, this.marks));
      if (!b || !s.ids?.length) continue;
      if (s.kind === "face") {
        const idx = [];
        for (const f of s.ids) { const [a, n] = b.faces[f]; for (let i = a; i < a + n; i++) idx.push(b.indices[i]); }
        const g = new THREE.BufferGeometry();
        g.setAttribute("position", b.mesh.geometry.getAttribute("position").clone());
        g.setIndex(idx);
        const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: strong ? 0.62 : 0.3, side: THREE.DoubleSide, depthWrite: false, clippingPlanes: this.clipPlanes }));
        m.renderOrder = 3;
        b.group.add(m); out.push(m);
      } else if (s.kind === "edge") {
        const pos = segs(s.ids.map((i) => b.edges[i]));
        const l = this._fat(pos, col, strong ? 4.5 : 3.2, { clippingPlanes: this.clipPlanes });
        const back = this._fat(pos, col, strong ? 2.5 : 1.5, { depthTest: false, transparent: true, opacity: 0.4, clippingPlanes: this.clipPlanes });
        l.renderOrder = 5; back.renderOrder = 4;
        b.group.add(l, back); out.push(l, back);
      } else if (s.kind === "vertex") out.push(this._points(s.ids.map((i) => b.vertices[i]), col, b.group));
    }
    this.draw();
  }
  _points(pts, col, parent) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pts.flat(), 3));
    const p = new THREE.Points(g, new THREE.PointsMaterial({ color: col, size: 9, sizeAttenuation: false, depthTest: false, map: disc(), transparent: true, alphaTest: 0.4 }));
    p.renderOrder = 9; parent.add(p);
    return p;
  }
  measureLine(m) {
    for (const o of this.mline || []) { this.marks.remove(o); o.geometry.dispose(); o.material.dispose(); }
    this.mline = [];
    this.tag("measure", null);
    if (m) {
      const [a, b] = m.line, ink = this.css("--ink");
      const l = this._fat([...a, ...b], ink, 2.2, { depthTest: false });
      l.renderOrder = 10;
      this.marks.add(l);
      this.mline = [l, this._points([a, b], ink, this.marks)];
      this.tag("measure", { at: a.map((x, i) => (x + b[i]) / 2), text: m.headline, cls: "measure" });
    }
    this.draw();
  }
  /** Compare with the previous run: draw it as an outline. */
  setGhost(bodies, color = "--pick") {
    this._clear(this.ghost);
    for (const b of bodies || []) {
      const l = this._fat(segs(b.edges), this.css(color), 1.5, { transparent: true, opacity: color === "--pick" ? 0.75 : 0.45, depthTest: false });
      l.renderOrder = 6;
      this.ghost.add(l);
    }
    this.draw();
  }

  // -- floating labels ---------------------------------------------------------------------------
  tag(key, t) {
    const old = this.tags.find((x) => x.key === key);
    if (old) { old.el.remove(); this.tags.splice(this.tags.indexOf(old), 1); }
    if (t) {
      const el = document.createElement("div");
      el.className = "tag " + (t.cls || "");
      el.textContent = t.text;
      this.labels.append(el);
      this.tags.push({ key, el, at: V(t.at) });
    }
    this.draw();
  }
  clearTags(prefix) { for (const t of [...this.tags]) if (t.key.startsWith(prefix)) this.tag(t.key, null); }
  project(v) { const p = v.clone().project(this.camera); return [((p.x + 1) / 2) * this.w, ((1 - p.y) / 2) * this.h, p.z]; }
  _placeLabels() { for (const t of this.tags) { const [x, y] = this.project(t.at); t.el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -150%)`; } }

  // -- picking --------------------------------------------------------------------------------------
  _events() {
    const el = this.renderer.domElement;
    let down = null;
    el.addEventListener("pointermove", (e) => {
      this.mouse = [e.offsetX, e.offsetY];
      if (this.moving && e.buttons) return;
      if (this.tool?.move) return this.tool.move(this.mouse, e);
      if (this.hq) return;
      this.hq = true;
      requestAnimationFrame(() => { this.hq = false; if (!this.mouse) return; const h = this.pick(...this.mouse); this.setHover(h); });
    });
    el.addEventListener("pointerleave", () => { this.mouse = null; this.setHover(null); });
    el.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY, e.button]; });
    el.addEventListener("pointerup", (e) => {
      if (!down || down[2] !== 0 || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
      const p = [e.offsetX, e.offsetY];
      if (this.tool?.click) return this.tool.click(p, e);
      this.on.pick?.(this.pick(...p), e.shiftKey || e.ctrlKey || e.metaKey);
    });
    el.addEventListener("dblclick", (e) => { if (this.tool) return; const h = this.pick(e.offsetX, e.offsetY); if (h?.normal) this.lookAlong(h.normal); });
  }
  setHover(h) {
    const key = (x) => x && `${x.type}|${x.body}|${x.kind}|${x.id}`;
    if (key(h) === key(this.hover)) return;
    this.hover = h;
    this.highlight("hover", h?.type === "piece" ? { body: h.body, kind: h.kind, ids: [h.id] } : null, "--pick", false);
    this.renderer.domElement.style.cursor = h ? "pointer" : "";
    this.on.hover?.(h);
  }
  ray(x, y) {
    const r = new THREE.Raycaster();
    r.setFromCamera(new THREE.Vector2((x / this.w) * 2 - 1, 1 - (y / this.h) * 2), this.camera);
    return r;
  }
  pick(x, y) {
    const f = this.opts.filter;
    // Sketch lines are drawn on top, so they are picked first.
    let best = null, bd = 7;
    if (f === "auto") this.sketches.forEach((s, i) => { for (const l of s.lines) { const d = this._near(l, x, y, null); if (d && d.px < bd) { bd = d.px; best = i; } } });
    if (best != null) return { type: "sketch", id: best };
    const ray = this.ray(x, y);
    let face = null;
    for (const b of this.bodies) {
      if (!b.show) continue;
      const hit = ray.intersectObject(b.mesh, false).find((h) => !this._clipped(h.point));
      if (hit && (!face || hit.distance < face.distance)) face = { distance: hit.distance, type: "piece", body: b.id, kind: "face", id: b.triFace[hit.faceIndex], point: hit.point, normal: hit.face.normal.toArray() };
    }
    const eps = this.size() * 0.004, limit = face ? face.distance + eps : Infinity, o = ray.ray.origin, d = ray.ray.direction;
    const depth = (p) => p.clone().sub(o).dot(d);
    const find = (kind, tol) => {
      let hit = null;
      for (const b of this.bodies) {
        if (!b.show && !b.showEdges) continue;
        const off = b.group.position;
        if (kind === "vertex") b.vertices.forEach((v, i) => {
          const p = V(v).add(off), s = this.project(p), px = Math.hypot(s[0] - x, s[1] - y);
          if (px < (hit?.px ?? tol) && depth(p) < limit && !this._clipped(p)) hit = { px, type: "piece", body: b.id, kind, id: i };
        });
        else b.edges.forEach((l, i) => {
          const n = this._near(l, x, y, off);
          if (n && n.px < (hit?.px ?? tol) && depth(n.p) < limit && !this._clipped(n.p)) hit = { px: n.px, type: "piece", body: b.id, kind, id: i };
        });
      }
      return hit;
    };
    if (f === "vertex") return find("vertex", 14);
    if (f === "edge") return find("edge", 12);
    if (f === "face") return face;
    if (f === "body") return face && { ...face, kind: "body", id: 0 };
    return find("vertex", 6) || find("edge", 6) || face;
  }
  _near(l, x, y, off) {
    let best = null, a = null, pa = null;
    for (let i = 0; i < l.length; i += 3) {
      const p = new THREE.Vector3(l[i], l[i + 1], l[i + 2]);
      if (off) p.add(off);
      const b = this.project(p);
      if (a) {
        const dx = b[0] - a[0], dy = b[1] - a[1], L = dx * dx + dy * dy, t = L ? Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / L)) : 0;
        const px = Math.hypot(a[0] + t * dx - x, a[1] + t * dy - y);
        if (!best || px < best.px) best = { px, p: pa.clone().lerp(p, t) };
      }
      a = b; pa = p;
    }
    return best;
  }
  retheme() {
    if (this.data) this._context(this.data.others || []); this._planes(); this._helpers(); this.applyLook(); this.markSketch(null); }
}

let discTex;
function disc() {
  if (!discTex) {
    const c = document.createElement("canvas"); c.width = c.height = 32;
    const g = c.getContext("2d"); g.fillStyle = "#fff"; g.beginPath(); g.arc(16, 16, 14, 0, 7); g.fill();
    discTex = new THREE.CanvasTexture(c);
  }
  return discTex;
}
function zebra() {
  return new THREE.ShaderMaterial({
    clipping: true, side: THREE.DoubleSide,
    vertexShader: `varying vec3 vN; varying vec3 vP;
      #include <clipping_planes_pars_vertex>
      void main(){ vec4 mvPosition = modelViewMatrix*vec4(position,1.); vN=normalMatrix*normal; vP=mvPosition.xyz;
      #include <clipping_planes_vertex>
      gl_Position=projectionMatrix*mvPosition; }`,
    fragmentShader: `varying vec3 vN; varying vec3 vP; uniform bool ortho;
      #include <clipping_planes_pars_fragment>
      void main(){
      #include <clipping_planes_fragment>
      vec3 n=normalize(vN); if(!gl_FrontFacing) n=-n;
      vec3 r=reflect(vec3(0.,0.,-1.),n); float s=sin(18.*atan(r.y,r.z+1.2)); float w=fwidth(s);
      float k=smoothstep(-w,w,s); gl_FragColor=vec4(mix(vec3(.34,.40,.45),vec3(.95),k)*(.75+.25*n.z),1.); }`,
  });
}

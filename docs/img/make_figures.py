"""Generate the SVG figures used by docs/conventions.md.

Run from the repo root:  python docs/img/make_figures.py
No dependencies beyond the standard library.
"""
import math
from pathlib import Path

OUT = Path(__file__).parent

# Palette
INK, MUTED, LINE = "#2C2C2A", "#5F5E5A", "#888780"
PLATE = ("#FAC775", "#EF9F27", "#BA7517")   # top, +x face, +y face (isometric)
PLATE_SIDE, PLATE_EDGE = "#F5C46A", "#8A5A0B"
STEEL = ("#D3D1C7", "#B4B2A9", "#888780")
DATUM, OK, BAD, WARN, ACCENT = "#D85A30", "#1D9E75", "#E24B4A", "#EF9F27", "#534AB7"
HOLE = "#444441"

STYLE = f"""<style>
text{{font-family:-apple-system,'Segoe UI',Helvetica,Arial,sans-serif;fill:{INK}}}
.t{{font-size:13px}} .s{{font-size:12px;fill:{MUTED}}} .h{{font-size:14px;font-weight:600}}
.d{{font-size:12px;fill:{DATUM};font-weight:600}} .mono{{font-family:Menlo,Consolas,monospace;font-size:12px}}
.big{{font-size:22px}}
</style>"""

DEFS = f"""<defs>
<marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9 z" fill="{MUTED}"/></marker>
<marker id="ard" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9 z" fill="{DATUM}"/></marker>
</defs>"""


def svg(name, w, h, body):
    s = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
         f'{STYLE}{DEFS}<rect width="{w}" height="{h}" fill="#FFFFFF"/>{body}</svg>\n')
    (OUT / f"{name}.svg").write_text(s, encoding="utf-8")


def text(x, y, s, cls="t", anchor="start", **kw):
    extra = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in kw.items())
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}"{extra}>{s}</text>'


def line(x1, y1, x2, y2, col=MUTED, w=1.0, dash=None, arrow=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    m = ""
    if arrow:
        mk = "ard" if col == DATUM else "ar"
        if arrow in ("end", "both"):
            m += f' marker-end="url(#{mk})"'
        if arrow in ("start", "both"):
            m += f' marker-start="url(#{mk})"'
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{col}" stroke-width="{w}"{d}{m}/>'


def rect(x, y, w, h, fill="none", stroke=LINE, sw=1.0, rx=0, dash=None, op=1):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{sw}" fill-opacity="{op}"{d}/>')


def poly(pts, fill, stroke=INK, sw=0.7, op=1):
    p = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return f'<polygon points="{p}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" fill-opacity="{op}" stroke-linejoin="round"/>'


def circle(cx, cy, r, fill="none", stroke=LINE, sw=1.0, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>'


def box_label(x, y, s, col=DATUM):
    return rect(x - 11, y - 11, 22, 22, fill="#FFFFFF", stroke=col, sw=1.2, rx=2) + text(x, y + 5, s, "d", "middle", style=f"fill:{col}")


# ---------- isometric helpers ----------
class Iso:
    """Same view as the CadQuery editor: +X right and slightly down, +Y back and to the right, +Z up.
    Visible faces are +Z, +X and -Y."""
    def __init__(self, ox, oy, s):
        self.ox, self.oy, self.s = ox, oy, s
        self.c = math.cos(math.pi / 6)

    def p(self, x, y, z):
        return (self.ox + (x + y) * self.c * self.s, self.oy + ((x - y) * 0.5 - z) * self.s)

    def box(self, x0, x1, y0, y1, z0, z1, col=PLATE):
        P = self.p
        return (poly([P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)], col[0])
                + poly([P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)], col[1])
                + poly([P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)], col[2]))

    def hole(self, f, r, n=32):
        return poly([self.p(*f(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n))) for i in range(n)],
                    HOLE, "#2C2C2A", 0.6)

    def gusset(self, x0, z0, a, y0, tg, col=PLATE):
        P = self.p
        y1 = y0 + tg
        slant = poly([P(x0 + a, y0, z0), P(x0 + a, y1, z0), P(x0, y1, z0 + a), P(x0, y0, z0 + a)], col[0])
        front = poly([P(x0, y0, z0), P(x0 + a, y0, z0), P(x0, y0, z0 + a)], col[2])
        return slant + front

    def seg(self, a, b, col=MUTED, w=1.0, dash=None, arrow=None):
        p, q = self.p(*a), self.p(*b)
        return line(p[0], p[1], q[0], q[1], col, w, dash, arrow)


def iso_L(iso, L, W, H, t, holes_base=(), holes_up=(), gussets=(), hole_r=4.5, col=PLATE):
    g = iso.box(0, t, 0, W, 0, H, col)
    g += "".join(iso.hole(lambda a, b, u=u, v=v: (t, v + a, u + b), hole_r) for u, v in holes_up)
    g += iso.box(t, L, 0, W, 0, t, col)
    g += "".join(iso.hole(lambda a, b, u=u, v=v: (u + a, v + b, t), hole_r) for u, v in holes_base)
    for yg, tg, a in gussets:
        g += iso.gusset(t, t, a, yg, tg, col)
    return g


def legend_rows(x, y, rows, dy=26):
    """rows: (marker_svg_fn(x, y) or None, text). Left-aligned rows, marker column 28 px wide."""
    g = ""
    for k, (mk, s) in enumerate(rows):
        yy = y + k * dy
        if mk:
            g += mk(x + 11, yy)
        g += text(x + 32, yy + 4, s, "t")
    return g


# ---------- side-view bent plate ----------
def bent_plate(P, t, R, S, ox, oy, fill=PLATE_SIDE):
    """P: centreline vertices in mm (y up). Returns (svg, screen sharps, screen pts)."""
    xs, ys = [p[0] for p in P], [p[1] for p in P]
    mx, my = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    Q = [(ox + (x - mx) * S, oy - (y - my) * S) for x, y in P]
    h = t * S / 2
    rc = (R + t / 2) * S

    def sub(a, b): return (a[0] - b[0], a[1] - b[1])
    def add(a, b): return (a[0] + b[0], a[1] + b[1])
    def mul(a, k): return (a[0] * k, a[1] * k)
    def nrm(a):
        l = math.hypot(*a)
        return (a[0] / l, a[1] / l)
    def cr(a, b): return a[0] * b[1] - a[1] * b[0]
    def isect(p, d, q, e):
        tt = cr(sub(q, p), e) / cr(d, e)
        return add(p, mul(d, tt))

    d = f"M{Q[0][0]:.1f},{Q[0][1]:.1f}"
    sharps, extra = {}, ""
    for i in range(1, len(Q) - 1):
        a, b = nrm(sub(Q[i], Q[i - 1])), nrm(sub(Q[i + 1], Q[i]))
        c = cr(a, b)
        phi = math.acos(max(-1, min(1, a[0] * b[0] + a[1] * b[1])))
        dd = rc * math.tan(phi / 2)
        p1, p2 = sub(Q[i], mul(a, dd)), add(Q[i], mul(b, dd))
        d += f" L{p1[0]:.1f},{p1[1]:.1f} A{rc:.1f},{rc:.1f} 0 0 {1 if c > 0 else 0} {p2[0]:.1f},{p2[1]:.1f}"
        na = (-a[1], a[0]) if c > 0 else (a[1], -a[0])
        nb = (-b[1], b[0]) if c > 0 else (b[1], -b[0])
        sh = isect(sub(Q[i], mul(na, h)), a, sub(Q[i], mul(nb, h)), b)
        sharps[i] = sh
        o1, o2 = sub(p1, mul(na, h)), sub(p2, mul(nb, h))
        extra += line(o1[0], o1[1], sh[0], sh[1], DATUM, 1, "4 3") + line(o2[0], o2[1], sh[0], sh[1], DATUM, 1, "4 3")
        extra += circle(sh[0], sh[1], 4, DATUM, DATUM)
    d += f" L{Q[-1][0]:.1f},{Q[-1][1]:.1f}"
    body = (f'<path d="{d}" fill="none" stroke="{PLATE_EDGE}" stroke-width="{2 * h + 1.6:.1f}" stroke-linejoin="round"/>'
            f'<path d="{d}" fill="none" stroke="{fill}" stroke-width="{2 * h:.1f}"/>' + extra)
    return body, sharps, Q


# =====================================================================
def fig_pipeline():
    boxes = [("Prompt", "customer's words", "#EFEFEF", "#878787"),
             ("Spec", "the answer key", "#EEEDFE", ACCENT),
             ("CadQuery script", "model's answer", "#EFEFEF", "#878787"),
             ("Fact sheet", "probe measures the part", "#E1F5EE", OK),
             ("Score", "share of checks passed", "#E1F5EE", OK)]
    g, x, w, gap = "", 20, 116, 15
    for i, (a, b, f, s) in enumerate(boxes):
        g += rect(x, 30, w, 60, f, s, 1, 8) + text(x + w / 2, 55, a, "h", "middle") + text(x + w / 2, 74, b, "s", "middle")
        if i < 4:
            g += line(x + w + 2, 60, x + w + gap - 2, 60, MUTED, 1.2, arrow="end")
        x += w + gap
    g += line(78 + 131, 92, 78 + 131, 118, ACCENT, 1, "3 3")
    g += text(209, 134, "Same spec reused: Stage 2 reward, Stage 2 prompt generator (run in reverse), Stage 6 agent's first step", "s", "middle")
    svg("pipeline", 680, 150, g)


def fig_prompt_to_spec():
    cols = [("Stated", "in the words", ["“two M8 holes each side”", "“3mm plate”", "“no gusset”"], "check", "#E6F1FB", "#185FA5"),
            ("Implied", "words + a standard", ["M8 → ISO 273 diameter", "“L-bracket” → θ = 90°", "40 mm strut → W ≤ 40"], "check + assumption", "#FAEEDA", "#854F0B"),
            ("Free", "not determined", ["leg lengths", "inner radius R_i", "hole positions"], "no check (design rules only)", "#EFEFEF", "#5E5E5E")]
    g = ""
    for i, (h, sub, ex, out, f, s) in enumerate(cols):
        x = 20 + i * 220
        g += rect(x, 20, 200, 150, f, s, 1, 10) + text(x + 100, 46, h, "h", "middle") + text(x + 100, 64, sub, "s", "middle")
        for k, e in enumerate(ex):
            g += text(x + 100, 94 + k * 22, e, "t", "middle")
        g += line(x + 100, 172, x + 100, 196, MUTED, 1.2, arrow="end")
        g += rect(x + 15, 200, 170, 34, "#FFFFFF", s, 1, 6) + text(x + 100, 222, out, "t", "middle")
    g += text(340, 262, "Rule: if two competent engineers could read it differently, it is free or a written assumption.", "s", "middle")
    svg("prompt-to-spec", 680, 275, g)


def fig_anatomy():
    iso = Iso(230, 260, 3.0)
    L, W, H, t = 60, 40, 55, 4
    g = iso_L(iso, L, W, H, t, holes_base=[(24, 20), (46, 20)], holes_up=[(24, 20), (44, 20)], gussets=[(0, 4, 26)])
    g += iso.seg((0, 0, 0), (0, W, 0), DATUM, 2, "6 4")
    a, b = iso.p(L + 6, 0, 0), iso.p(L + 6, W, 0)
    g += line(a[0], a[1], b[0], b[1], MUTED, 1, arrow="both")
    right = [((36, 32, t), "Base leg (mounting leg)"),
             ((46, 20, t), "Hole on a leg"),
             ((L, W, t / 2), "Thickness t"),
             ((L + 6, W / 2, 0), "Width W, along the bend line")]
    for k, (q, s_) in enumerate(right):
        x, y = iso.p(*q)
        ry = [150, 205, 255, 330][k]
        g += line(x, y, 532, ry - 4, LINE, 0.8, "3 2") + circle(x, y, 2.5, INK, INK) + text(538, ry, s_)
    left = [((t, 34, 46), "Upright leg", 70),
            ((t + 6, 0, t + 8), "Gusset", 300),
            ((0, 6, 0), "Bend line at the virtual sharp", 350)]
    for q, s_, ry in left:
        x, y = iso.p(*q)
        g += line(x, y, 196, ry - 4, LINE, 0.8, "3 2") + circle(x, y, 2.5, INK, INK) + text(190, ry, s_, "t", "end")
    g += text(190, 317, "flush with the front face", "s", "end") + text(190, 367, "(hidden, dashed)", "s", "end")
    svg("anatomy", 760, 390, g)


def fig_types():
    T = [("flat", [(0, 0), (70, 0)], "1 leg, no bend"),
         ("L", [(55, 0), (0, 0), (0, 45)], "2 legs, θ = 90°"),
         ("L_gusset", [(55, 0), (0, 0), (0, 45)], "L + 1–2 gussets"),
         ("L_angled", [(55, 0), (0, 0), (-22.5, 39)], "2 legs, θ ≠ 90°"),
         ("U", [(0, 40), (0, 0), (55, 0), (55, 40)], "3 legs, bends same way"),
         ("Z", [(55, 0), (20, 0), (20, 38), (-20, 38)], "3 legs, bends opposite")]
    g = ""
    for k, (name, P, sub) in enumerate(T):
        cx, cy = 115 + (k % 3) * 225, 100 + (k // 3) * 205
        body, sh, Q = bent_plate(P, 4, 3, 2.2, cx, cy)
        if name == "L_gusset":
            i0 = Q[1]
            gx, gy = i0[0] + 4.4, i0[1] - 4.4
            g += poly([(gx, gy), (gx + 55, gy), (gx, gy - 55)], "#F0B44A", PLATE_EDGE, 1)
        g += body
        g += text(cx, cy + 78, name, "h", "middle") + text(cx, cy + 96, sub, "s", "middle")
    g += text(340, 438, "Side views. Every type is a chain of flat legs joined by bends; orange dots are virtual sharps.", "s", "middle")
    svg("types", 680, 452, g)


def fig_datums():
    iso = Iso(150, 250, 2.6)
    L, W, H, t = 60, 40, 55, 4
    g = poly([iso.p(-8, -8, 0), iso.p(L + 12, -8, 0), iso.p(L + 12, W + 10, 0), iso.p(-8, W + 10, 0)], DATUM, DATUM, 0.8, 0.10)
    g += poly([iso.p(0, -8, -6), iso.p(0, W + 10, -6), iso.p(0, W + 10, H + 10), iso.p(0, -8, H + 10)], ACCENT, ACCENT, 0.8, 0.10)
    g += iso_L(iso, L, W, H, t)
    g += poly([iso.p(-8, 0, -6), iso.p(L + 12, 0, -6), iso.p(L + 12, 0, H + 10), iso.p(-8, 0, H + 10)], OK, OK, 0.8, 0.10)
    g += iso.seg((0, 0, 0), (L + 30, 0, 0), INK, 1.3, arrow="end") + iso.seg((0, 0, 0), (0, W + 30, 0), INK, 1.3, arrow="end")
    g += iso.seg((0, 0, 0), (0, 0, H + 24), INK, 1.3, arrow="end")
    for q, s_ in [((L + 35, 0, 0), "x"), ((0, W + 36, 0), "y"), ((0, 0, H + 30), "z")]:
        x, y = iso.p(*q)
        g += text(x, y + 5, s_, "h", "middle")
    o = iso.p(0, 0, 0)
    g += circle(o[0], o[1], 4.5, "#FFFFFF", INK, 1.5)
    x, y = iso.p(L + 4, W + 6, 0)
    g += box_label(x, y, "A")
    x, y = iso.p(0, W + 6, H + 2)
    g += box_label(x, y, "B", ACCENT)
    x, y = iso.p(L + 6, 0, H + 2)
    g += box_label(x, y, "C", OK)
    g += text(o[0] - 10, o[1] + 22, "O", "h", "end")
    rows = [(lambda x, y: box_label(x, y, "A"), "A (primary): z = 0, outer face of the mounting leg"),
            (lambda x, y: box_label(x, y, "B", ACCENT), "B (secondary): x = 0, outer face of the upright"),
            (lambda x, y: box_label(x, y, "C", OK), "C (tertiary): y = 0, side face, at the front in this view"),
            (lambda x, y: circle(x, y, 5, "#FFFFFF", INK, 1.5), "O (origin): where A, B and C meet, the virtual sharp at side C")]
    g += rect(20, 410, 640, 122, "#F8F8F6", "#E5E4DF", 1, 8) + legend_rows(36, 434, rows)
    svg("datums", 680, 545, g)


def fig_datums_types():
    W, t, BLUE = 40, 4, "#185FA5"
    g = f'<defs><marker id="aru" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,1 L9,5 L0,9 z" fill="{BLUE}"/></marker></defs>'

    def panel(ox, oy, x0, L, H, body, marks, title, sub, cx):
        iso, h, out = Iso(ox, oy, 2.1), H + 8, ""
        P = iso.p
        out += poly([P(x0, -8, 0), P(L + 10, -8, 0), P(L + 10, W + 8, 0), P(x0, W + 8, 0)], DATUM, DATUM, 0.8, 0.12)
        out += poly([P(0, -8, -6), P(0, W + 8, -6), P(0, W + 8, h), P(0, -8, h)], ACCENT, ACCENT, 0.8, 0.14)
        for a, b, c, d in body:
            out += iso.box(a, b, 0, W, c, d)
        out += poly([P(x0, 0, -6), P(L + 10, 0, -6), P(L + 10, 0, h), P(x0, 0, h)], OK, OK, 0.8, 0.08)
        for q, n, dx, dy in [((L + 26, 0, 0), "x", 9, 9), ((0, W + 26, 0), "y", 9, 1), ((0, 0, H + (44 if x0 < -20 else 30)), "z", 0, -8)]:
            e = P(*q)
            out += iso.seg((0, 0, 0), q, INK, 1.1, arrow="end") + text(e[0] + dx, e[1] + dy, n, "h", "middle")
        o = P(0, 0, 0)
        out += circle(o[0], o[1], 4.5, "#FFFFFF", INK, 1.5)
        # u of each leg: dot at u = 0, arrow in the direction of increasing u
        for a, b, lab, dx, dy, anchor in marks:
            p1, p2 = P(*a), P(*b)
            out += line(p1[0], p1[1], p2[0], p2[1], BLUE, 2).replace("/>", ' marker-end="url(#aru)"/>') + circle(p1[0], p1[1], 3.2, BLUE, BLUE)
            for k, l in enumerate(lab):
                out += text((p1[0] + p2[0]) / 2 + dx, (p1[1] + p2[1]) / 2 + dy + 15 * k, l, "t", anchor, style=f"fill:{BLUE};font-weight:{600 if k else 400}")
        q = P(L + 10, W + 8, 0)
        out += box_label(q[0] + 8, q[1] - 10, "A")
        q = P(0, W + 8, h)
        out += box_label(q[0] + 2, q[1] - 8, "B", ACCENT)
        q = P(x0, 0, -6 if x0 < -20 else h)
        out += box_label(q[0] - 4, q[1] + (14 if x0 < -20 else -12), "C", OK)
        return out + text(cx, 366, title, "h", "middle") + text(cx, 385, sub, "s", "middle")

    e = -11  # offset of the u arrows from the part, in the y = 0 plane
    g += panel(50, 212, -8, 80, 14, [(0, 80, 0, t)],
               [((0, 0, e), (80, 0, e), ("base", "u = x"), -10, 20, "end")], "flat", "origin: corner of the plate", 160)
    g += panel(400, 212, -8, 50, 40, [(0, t, 0, 40), (t, 50 - t, 0, t), (50 - t, 50, 0, 40)],
               [((-13, 0, 0), (-13, 0, 40), ("upright_1", "u = z"), -8, -4, "end"),
                ((0, 0, e), (50, 0, e), ("base", "u = x"), -10, 18, "end"),
                ((50, 46, 0), (50, 46, 40), ("upright_2", "u = z"), 9, 0, "start")], "U", "origin: outside corner at bend 1", 470)
    g += panel(740, 212, -42, 40, 40, [(-36, 0, 40 - t, 40), (0, t, 0, 40), (t, 40, 0, t)],
               [((-11, 0, 0), (-11, 0, 40 - t - 2), ("web", "u = z"), -8, 2, "end"),
                ((0, 0, e), (40, 0, e), ("base", "u = x"), -10, 18, "end"),
                ((t, 20, 40), (t - 40, 20, 40), ("top", "u = t − x"), -52, -50, "end")], "Z", "origin: bend 1, not the box corner", 780)
    y0 = 406
    g += rect(20, y0, 900, 40, "#F8F8F6", "#E5E4DF", 1, 8)
    for x, mk, s_ in [(42, box_label(42, y0 + 20, "A"), "z = 0, mounting face"),
                      (212, box_label(212, y0 + 20, "B", ACCENT), "x = 0, outer face at bend 1"),
                      (420, box_label(420, y0 + 20, "C", OK), "y = 0, side face"),
                      (558, circle(558, y0 + 20, 5, "#FFFFFF", INK, 1.5), "origin"),
                      (636, circle(626, y0 + 20, 3.2, BLUE, BLUE) + line(626, y0 + 20, 646, y0 + 20, BLUE, 2), "u from its zero; v = y on every leg")]:
        g += mk + text(x + 18, y0 + 24, s_, "t")
    svg("datums-types", 940, 460, g)


def fig_leg_coords():
    g, S = "", 3.0
    g += text(30, 28, "Base leg from above (looking −Z)", "h")
    g += text(30, 46, "x to the right, y up, as the CadQuery top view", "s")
    x0, y0 = 60, 220
    g += rect(x0, y0 - 40 * S, 60 * S, 40 * S, PLATE_SIDE, PLATE_EDGE, 1)
    g += rect(x0, y0 - 40 * S, 4 * S, 40 * S, "#E8A93F", PLATE_EDGE, 1)
    g += line(x0, y0 + 12, x0, y0 - 40 * S - 10, DATUM, 2, "6 4")
    g += line(x0 - 12, y0, x0 + 60 * S + 12, y0, OK, 2)
    hx, hy = x0 + 45 * S, y0 - 20 * S
    g += circle(hx, hy, 4.5 * S, HOLE, INK) + line(hx - 18, hy, hx + 18, hy, INK, 0.6) + line(hx, hy - 18, hx, hy + 18, INK, 0.6)
    g += line(x0, y0 + 30, hx, y0 + 30, MUTED, 1, arrow="both") + text((x0 + hx) / 2, y0 + 46, "u = 45", "t", "middle")
    g += line(hx, hy + 14, hx, y0 + 36, LINE, 0.7, "3 2")
    g += line(hx + 42, y0, hx + 42, hy, MUTED, 1, arrow="both") + text(hx + 48, (y0 + hy) / 2 + 4, "v = 20", "t")
    g += line(hx + 14, hy, hx + 48, hy, LINE, 0.7, "3 2")
    g += line(x0 + 205, y0 + 62, x0 + 245, y0 + 62, INK, 1, arrow="end") + text(x0 + 250, y0 + 66, "+x", "s")
    g += line(x0 + 205, y0 + 62, x0 + 205, y0 + 22, INK, 1, arrow="end") + text(x0 + 211, y0 + 24, "+y", "s")
    X0, Y0 = 400, 235
    g += text(380, 28, "Upright from the inside (looking −X)", "h")
    g += text(380, 46, "y to the right, z up", "s")
    g += rect(X0, Y0 - 55 * S, 40 * S, 55 * S, PLATE_SIDE, PLATE_EDGE, 1)
    g += line(X0 - 12, Y0, X0 + 40 * S + 12, Y0, DATUM, 2, "6 4")
    g += line(X0, Y0 + 10, X0, Y0 - 55 * S - 10, OK, 2)
    hx, hy = X0 + 20 * S, Y0 - 44 * S
    g += circle(hx, hy, 4.5 * S, HOLE, INK)
    g += line(X0 + 40 * S + 26, Y0, X0 + 40 * S + 26, hy, MUTED, 1, arrow="both") + text(X0 + 40 * S + 32, (Y0 + hy) / 2, "u = 44", "t")
    g += line(hx + 14, hy, X0 + 40 * S + 32, hy, LINE, 0.7, "3 2")
    g += line(X0, hy + 34, hx, hy + 34, MUTED, 1, arrow="both") + text((X0 + hx) / 2, hy + 52, "v = 20", "t", "middle")
    g += line(hx, hy + 14, hx, hy + 40, LINE, 0.7, "3 2")
    rows = [(lambda x, y: line(x - 10, y, x + 12, y, DATUM, 2, "6 4"), "Bend at the virtual sharp: u = 0"),
            (lambda x, y: line(x - 10, y, x + 12, y, OK, 2), "Datum C (y = 0): v = 0"),
            (None, "Base: (x, y) = (u, v).   Upright: (z, y) = (u, v).")]
    g += rect(20, 318, 640, 96, "#F8F8F6", "#E5E4DF", 1, 8) + legend_rows(36, 342, rows)
    svg("leg-coords", 680, 428, g)


def fig_strut():
    g = ""
    t = 4
    for k, title, sub in [(0, "Bend line across the strut (chosen)", "W ≤ 40, legs free"),
                          (1, "Bend line along the strut", "base leg ≤ 40, W free")]:
        iso = Iso(170 + k * 340, 175, 1.2)
        g += iso.box(-20, 20, -70, 70, -40, 0, STEEL)
        g += iso.seg((24, 30, -40), (24, 66, -40), MUTED, 1, arrow="end")
        if k == 0:
            g += iso.box(-20, 20, t, 60, 0, t)
            g += iso.hole(lambda a, b: (a, 22 + b, t), 4.5) + iso.hole(lambda a, b: (a, 46 + b, t), 4.5)
            g += iso.box(-20, 20, 0, t, 0, 60)
            g += iso.hole(lambda a, b: (a, 0, 22 + b), 4.5) + iso.hole(lambda a, b: (a, 0, 46 + b), 4.5)
            g += iso.seg((-20, 0, 0), (20, 0, 0), BAD, 2.2, "6 4")
        else:
            g += iso.box(-20, -20 + t, -30, 30, 0, 40)
            g += iso.hole(lambda a, b: (-20 + t, -15 + a, 25.5 + b), 4.5) + iso.hole(lambda a, b: (-20 + t, 15 + a, 25.5 + b), 4.5)
            g += iso.box(-20 + t, 20, -30, 30, 0, t)
            g += iso.hole(lambda a, b: (5.5 + a, -15 + b, t), 4.5) + iso.hole(lambda a, b: (5.5 + a, 15 + b, t), 4.5)
            g += iso.seg((-20, -30, 0), (-20, 30, 0), BAD, 2.2, "6 4")
        g += text(170 + k * 340, 300, title, "h", "middle") + text(170 + k * 340, 319, sub, "s", "middle")
    rows = [(lambda x, y: line(x - 10, y, x + 12, y, BAD, 2.2, "6 4"), "Bend line"),
            (lambda x, y: line(x - 10, y, x + 12, y, MUTED, 1, arrow="end"), "Strut axis (40 × 40 mm strut)")]
    g += legend_rows(200, 348, rows, 24)
    svg("strut", 680, 390, g)


def arc(cx, cy, r, a0, a1, col, w=3.5):
    x0, y0 = cx + r * math.cos(math.radians(a0)), cy - r * math.sin(math.radians(a0))
    x1, y1 = cx + r * math.cos(math.radians(a1)), cy - r * math.sin(math.radians(a1))
    if abs((a1 - a0) % 360) < 1e-6:
        return circle(cx, cy, r, "none", col, w)
    large = 1 if (a1 - a0) % 360 > 180 else 0
    return f'<path d="M{x0:.1f},{y0:.1f} A{r},{r} 0 {large} 0 {x1:.1f},{y1:.1f}" fill="none" stroke="{col}" stroke-width="{w}"/>'


def fig_hole_detection():
    g = text(30, 28, "1. Probe returns cylindrical faces", "h") + text(420, 28, "2. Group by axis, centre, radius", "h")
    faces = [(18, 90, 180, LINE), (22, 0, 180, OK), (28, 90, 180, LINE), (22, 180, 360, OK), (22, 180, 360, OK), (22, 0, 180, OK)]
    for k, (r, a0, a1, c) in enumerate(faces):
        x = 50 + k * 58
        g += arc(x, 92, r, a0, a1, c) + text(x, 140, f"face {k + 1}", "s", "middle")
    g += line(378, 92, 404, 92, MUTED, 1.2, arrow="end")
    groups = [(445, "face 1", "90°, concave", "not a hole", [(18, 90, 180, LINE)], BAD),
              (535, "face 3", "90°, convex", "not a hole", [(28, 90, 180, LINE)], BAD),
              (630, "faces 2 + 5", "360°, concave", "hole Ø9.0", [(22, 0, 180, OK), (22, 180, 360, OK)], OK),
              (730, "faces 4 + 6", "360°, concave", "hole Ø9.0", [(22, 0, 180, OK), (22, 180, 360, OK)], OK)]
    for x, a, b, verdict, arcs, col in groups:
        for r, a0, a1, c in arcs:
            g += arc(x, 92, r, a0, a1, c)
        g += text(x, 140, a, "s", "middle") + text(x, 158, b, "s", "middle") + text(x, 180, verdict, "h", "middle", fill=col)
    rows = [(lambda x, y: arc(x, y + 6, 9, 90, 180, LINE, 3), "Bend faces: cylinders too, but only 90° each"),
            (lambda x, y: arc(x, y, 8, 0, 180, OK, 3), "Hole halves: OCC often splits one hole at its seam"),
            (None, "A group counts as a hole only if it covers 360° and is concave (material outside).")]
    g += rect(20, 202, 760, 96, "#F8F8F6", "#E5E4DF", 1, 8) + legend_rows(36, 226, rows)
    svg("hole-detection", 800, 312, g)


def fig_gusset_detection():
    g = text(30, 28, "Side view: the inside-corner region", "h")
    S, t, R = 3.0, 4, 3
    X, Y = 60, 250
    g += rect(X, Y - 60 * S, t * S, 60 * S, PLATE_SIDE, PLATE_EDGE, 1) + rect(X, Y - t * S, 70 * S, t * S, PLATE_SIDE, PLATE_EDGE, 1)
    g += poly([(X + t * S, Y - t * S), (X + (t + 32) * S, Y - t * S), (X + t * S, Y - (t + 32) * S)], "#F0B44A", PLATE_EDGE, 1)
    d = (t + R) * S
    g += rect(X + d, Y - 60 * S, 70 * S - d, 60 * S - d, ACCENT, ACCENT, 1, 0, "5 3", 0.08)
    g += text(X + 100, Y - 60 * S + 26, "region: x > t + R_i", "s", fill=ACCENT) + text(X + 100, Y - 60 * S + 42, "and z > t + R_i", "s", fill=ACCENT)
    g += text(400, 28, "From above: where the gusset sits", "h")
    for k, (lab, yg) in enumerate([("middle", 18), ("flush, y = 0", 0)]):
        bx, by, s2 = 410, 70 + k * 105, 2.6
        g += rect(bx, by, 70 * s2, 30 * s2, PLATE_SIDE, PLATE_EDGE, 1) + rect(bx, by, t * s2, 30 * s2, "#E8A93F", PLATE_EDGE, 1)
        gy = by + (30 - yg - 4) * s2
        g += rect(bx + t * s2, gy, 32 * s2, 4 * s2, "#F0B44A", PLATE_EDGE, 1)
        g += text(bx + 70 * s2 + 10, by + 30, lab, "t") + text(bx + 70 * s2 + 10, by + 48, "→ 1 piece", "s")
    rows = [(None, "Intersect the solid with the region: each separate solid left is one gusset; its Y extent is its thickness."),
            (None, "Also works for a flush gusset, whose outer face merges into the side face.")]
    g += rect(20, 282, 640, 64, "#F8F8F6", "#E5E4DF", 1, 8) + legend_rows(4, 306, rows, 22)
    svg("gusset-detection", 680, 360, g)


def pos_symbol(cx, cy, r=9):
    return circle(cx, cy, r, "none", INK, 1.6) + line(cx - r - 5, cy, cx + r + 5, cy, INK, 1.6) + line(cx, cy - r - 5, cx, cy + r + 5, INK, 1.6)


def fig_fcf():
    g = ""
    cells = [("SYM", 50), ("Ø0.5 Ⓜ", 100), ("A", 42), ("B", 42), ("C", 42)]
    x0, y0, h = 170, 30, 46
    x, centres = x0, []
    for s_, w in cells:
        g += rect(x, y0, w, h, "#FFFFFF", INK, 1.4)
        g += pos_symbol(x + w / 2, y0 + h / 2) if s_ == "SYM" else text(x + w / 2, y0 + 31, s_, "big", "middle")
        centres.append(x + w / 2)
        x += w
    notes = [("Characteristic", "position"), ("Tolerance zone", "Ø = cylinder, Ⓜ = at MMC"),
             ("Primary datum", "3-point contact"), ("Secondary", "2-point"), ("Tertiary", "1-point")]
    cols = [70, 200, 330, 450, 570]
    for (a, b), cx, nx in zip(notes, centres, cols):
        g += f'<path d="M{cx:.1f},{y0 + h + 2} L{cx:.1f},{y0 + h + 22} L{nx:.1f},{y0 + h + 40} L{nx:.1f},{y0 + h + 48}" fill="none" stroke="{LINE}" stroke-width="0.8" stroke-dasharray="3 2"/>'
        g += text(nx, y0 + h + 66, a, "t", "middle") + text(nx, y0 + h + 84, b, "s", "middle")
    g += rect(20, 196, 640, 52, "#F8F8F6", "#E5E4DF", 1, 8)
    g += text(340, 218, "Reads: the hole axis lies in a Ø0.5 mm cylinder at its true position from A, B, C;", "s", "middle")
    g += text(340, 236, "Ⓜ lets the zone grow as the hole gets bigger than its smallest size.", "s", "middle")
    svg("fcf", 680, 262, g)


def fig_position_zone():
    g = text(30, 28, "Position: is the hole centre inside the zone?", "h")
    cx, cy, R = 190, 160, 75
    g += f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="{OK}" fill-opacity="0.08" stroke="{OK}" stroke-width="1.2" stroke-dasharray="5 3"/>'
    g += line(cx - 110, cy, cx + 110, cy, LINE, 0.6) + line(cx, cy - 110, cx, cy + 110, LINE, 0.6)
    for (dx, dy, ok) in [(0.08, 0.05, True), (-0.17, 0.12, True), (0.24, -0.22, False)]:
        g += circle(cx + dx * 300, cy - dy * 300, 6, OK if ok else BAD, "#FFFFFF", 1.5)
    g += line(cx, cy, cx + R * 0.707, cy - R * 0.707, MUTED, 1, arrow="end") + text(cx + 58, cy - 58, "r = 0.25", "s")
    g += text(cx, 292, "Ø0.5 mm zone around the true position, drawn ×300", "s", "middle")
    rows = [(lambda x, y: circle(x, y, 6, OK, "#FFFFFF", 1.5), "Centre inside the zone: pass"),
            (lambda x, y: circle(x, y, 6, BAD, "#FFFFFF", 1.5), "Centre outside the zone: fail"),
            (lambda x, y: line(x - 10, y, x + 12, y, LINE, 0.8), "True position, from A, B, C")]
    g += legend_rows(380, 80, rows, 28)
    g += text(380, 190, "It's a circle, not a ± box: a ±0.25 box would", "s") + text(380, 207, "allow 0.35 mm at its corners.", "s")
    svg("position-zone", 680, 305, g)


def fig_mmc_bonus():
    g = text(30, 28, "Material condition on a hole: M8 medium Ø9.00 +0.22/0, position Ø0.5", "h")
    X0, Y0, Wd, Ht = 90, 250, 360, 170
    xs = lambda d: X0 + (d - 9.0) / 0.22 * Wd
    ys = lambda tol: Y0 - (tol - 0.4) / 0.4 * Ht
    g += line(X0, Y0, X0 + Wd + 12, Y0, INK, 1, arrow="end") + line(X0, Y0, X0, Y0 - Ht - 12, INK, 1, arrow="end")
    for d in (9.00, 9.11, 9.22):
        g += line(xs(d), Y0, xs(d), Y0 + 5, INK) + text(xs(d), Y0 + 20, f"{d:.2f}", "s", "middle")
    for tol in (0.5, 0.6, 0.72):
        g += line(X0 - 5, ys(tol), X0, ys(tol), INK) + text(X0 - 9, ys(tol) + 4, f"Ø{tol:.2f}", "s", "end")
        g += line(X0, ys(tol), X0 + Wd, ys(tol), "#E5E4DF", 0.8)
    g += text(X0 + Wd / 2, Y0 + 40, "actual hole size, mm", "s", "middle")
    g += text(X0, Y0 - Ht - 20, "allowed position zone", "s", "middle")
    g += text(xs(9.0), Y0 + 56, "MMC", "t", "middle") + text(xs(9.22), Y0 + 56, "LMC", "t", "middle")
    g += line(xs(9.0), ys(0.5), xs(9.22), ys(0.5), MUTED, 2.5)
    g += line(xs(9.0), ys(0.5), xs(9.22), ys(0.72), OK, 2.5)
    g += line(xs(9.0), ys(0.72), xs(9.22), ys(0.5), ACCENT, 2.5, "6 4")
    rows = [(lambda x, y: line(x - 10, y, x + 14, y, OK, 2.5), "Ⓜ MMC: grows as the hole opens"),
            (lambda x, y: line(x - 10, y, x + 14, y, MUTED, 2.5), "RFS: zone fixed (v1 default)"),
            (lambda x, y: line(x - 10, y, x + 14, y, ACCENT, 2.5, "6 4"), "Ⓛ LMC: grows as the hole shrinks")]
    g += legend_rows(486, 90, rows, 30)
    g += rect(20, 322, 740, 58, "#F8F8F6", "#E5E4DF", 1, 8)
    g += text(36, 345, "Bonus tolerance = actual size − MMC.  A Ø9.10 hole at Ⓜ gets a Ø0.60 zone.", "s")
    g += text(36, 365, "Virtual condition = MMC − position tol = 9.00 − 0.50 = 8.50 mm: the largest fixed pin that always fits.", "s")
    svg("mmc-bonus", 780, 394, g)


def fig_design_rules():
    g = text(30, 28, "Design rules on one leg, face-on (scored apart from the spec)", "h")
    S, t, R = 3.4, 3, 3
    X0, Y0 = 60, 230
    L, W, d0 = 60, 40, 9
    g += rect(X0, Y0 - W * S, L * S, W * S, PLATE_SIDE, PLATE_EDGE, 1)
    g += rect(X0, Y0 - W * S, t * S, W * S, "#E8A93F", PLATE_EDGE, 1)
    for u, v in [(20, 20), (45, 20)]:
        hx, hy = X0 + u * S, Y0 - v * S
        g += circle(hx, hy, 1.5 * d0 * S, "none", WARN, 1, "3 3") + circle(hx, hy, 1.2 * d0 * S, "none", BAD, 1, "5 3")
        g += circle(hx, hy, d0 / 2 * S, HOLE, INK)
    hx1, hx2, hy = X0 + 20 * S, X0 + 45 * S, Y0 - 20 * S
    g += line(hx1, Y0 + 22, hx2, Y0 + 22, MUTED, 1, arrow="both") + text((hx1 + hx2) / 2, Y0 + 38, "p", "t", "middle")
    g += line(hx2, Y0 + 22, X0 + L * S, Y0 + 22, MUTED, 1, arrow="both") + text((hx2 + X0 + L * S) / 2, Y0 + 38, "e₁", "t", "middle")
    g += line(X0 + L * S + 18, hy, X0 + L * S + 18, Y0 - W * S, MUTED, 1, arrow="both") + text(X0 + L * S + 24, hy - 30, "e₂", "t")
    g += line(hx2 + 15, hy, X0 + L * S + 24, hy, LINE, 0.7, "3 2")
    g += line(X0 + t * S, Y0 + 56, hx1 - d0 / 2 * S, Y0 + 56, MUTED, 1, arrow="both") + text((X0 + t * S + hx1) / 2 - 8, Y0 + 72, "b", "t", "middle")
    g += line(hx1 - d0 / 2 * S, hy + 10, hx1 - d0 / 2 * S, Y0 + 62, LINE, 0.7, "3 2")
    g += text(X0 + 2, Y0 - W * S - 8, "other leg", "s")
    rows = [(lambda x, y: line(x - 10, y, x + 12, y, BAD, 1.6, "5 3"), "Red, r = 1.2·d₀: an edge inside fails (EN 1993-1-8)"),
            (lambda x, y: line(x - 10, y, x + 12, y, WARN, 1.6, "3 3"), "Amber, r = 1.5·d₀: an edge inside warns"),
            (None, "p  hole spacing ≥ 2.2·d₀"),
            (None, "e₁, e₂  centre to edge ≥ 1.2·d₀"),
            (None, "b  to other leg's inner face ≥ 2t + R_i (bent), 2t (welded)"),
            (None, "R_i ≥ t, bent only (practice for mild steel)")]
    g += legend_rows(330, 70, rows, 27)
    svg("design-rules", 760, 320, g)


def fig_pipeline():
    boxes = [("Prompt", "customer's words", "#EFEFEF", "#878787"),
             ("Spec", "the answer key", "#EEEDFE", ACCENT),
             ("CadQuery script", "model's answer", "#EFEFEF", "#878787"),
             ("Fact sheet", "probe measures it", "#E1F5EE", OK),
             ("Score", "checks passed", "#E1F5EE", OK)]
    g, x, w, gap = "", 20, 116, 15
    for i, (a, b, f, s_) in enumerate(boxes):
        g += rect(x, 24, w, 60, f, s_, 1, 8) + text(x + w / 2, 49, a, "h", "middle") + text(x + w / 2, 68, b, "s", "middle")
        if i < 4:
            g += line(x + w + 2, 54, x + w + gap - 2, 54, MUTED, 1.2, arrow="end")
        x += w + gap
    g += rect(20, 102, 640, 36, "#F8F8F6", "#E5E4DF", 1, 8)
    g += text(340, 125, "The same spec is reused as the Stage 2 reward, for the prompt generator, and as the Stage 6 agent's first step.", "s", "middle")
    svg("pipeline", 680, 150, g)


def fig_prompt_to_spec():
    cols = [("Stated", "in the words", ["“two M8 holes each side”", "“3mm plate”", "“no gusset”"], "a check", "#E6F1FB", "#185FA5"),
            ("Implied", "words + a standard", ["M8 → ISO 273 diameter", "“L-bracket” → θ = 90°", "40 mm strut → W ≤ 40"], "a check + an assumption", "#FAEEDA", "#854F0B"),
            ("Free", "not determined", ["leg lengths", "inner radius R_i", "hole positions"], "no check, rules only", "#EFEFEF", "#5E5E5E")]
    g = ""
    for i, (h, sub, ex, out, f, s_) in enumerate(cols):
        x = 20 + i * 220
        g += rect(x, 20, 200, 150, f, s_, 1, 10) + text(x + 100, 46, h, "h", "middle") + text(x + 100, 64, sub, "s", "middle")
        for k, e in enumerate(ex):
            g += text(x + 100, 96 + k * 22, e, "t", "middle")
        g += line(x + 100, 172, x + 100, 196, MUTED, 1.2, arrow="end")
        g += rect(x + 15, 200, 170, 34, "#FFFFFF", s_, 1, 6) + text(x + 100, 222, out, "t", "middle")
    g += rect(20, 248, 640, 36, "#F8F8F6", "#E5E4DF", 1, 8)
    g += text(340, 271, "If two competent engineers could read it differently, it's free or a written assumption.", "s", "middle")
    svg("prompt-to-spec", 680, 296, g)


def fig_virtual_sharp():
    g = ""
    for i, R in enumerate((2, 12)):
        ox = 170 + i * 340
        body, sh, Q = bent_plate([(55, 0), (0, 0), (0, 45)], 5, R, 3.2, ox, 140)
        g += body
        s = sh[1]
        g += line(s[0], s[1] + 26, s[0] + 57.5 * 3.2, s[1] + 26, MUTED, 1, arrow="both")
        g += text(s[0] + 28.75 * 3.2, s[1] + 44, "base 57.5 mm to virtual sharp", "s", "middle")
        g += line(s[0] - 22, s[1], s[0] - 22, s[1] - 47.5 * 3.2, MUTED, 1, arrow="both")
        g += text(s[0] - 30, s[1] - 70, "47.5", "s", "end")
        g += text(ox, 26, f"Inner radius R_i = {R} mm", "h", "middle")
    g += text(340, 290, "Orange dot = virtual sharp: where the outer faces would meet. Lengths to it don't change with R_i.", "s", "middle")
    svg("virtual-sharp", 680, 305, g)


def fig_iso2768():
    g = text(30, 28, "ISO 2768-1 class m: default ± tolerance for stated sizes", "h")
    bands = [(0.5, 3, 0.1), (3, 6, 0.1), (6, 30, 0.2), (30, 120, 0.3), (120, 400, 0.5), (400, 1000, 0.8)]
    X0, Y0, Wd, Ht = 80, 220, 560, 160
    lx = lambda v: X0 + (math.log10(v) - math.log10(0.5)) / (3 - math.log10(0.5)) * Wd
    ly = lambda t: Y0 - t / 0.9 * Ht
    g += line(X0, Y0, X0 + Wd + 10, Y0, INK, 1, arrow="end") + line(X0, Y0, X0, Y0 - Ht - 10, INK, 1, arrow="end")
    for a, b, t in bands:
        g += rect(lx(a), ly(t), lx(b) - lx(a), Y0 - ly(t), "#E6F1FB", "#185FA5", 1)
        g += text((lx(a) + lx(b)) / 2, ly(t) - 6, f"±{t}", "t", "middle")
    for v in (0.5, 3, 6, 30, 120, 400, 1000):
        g += line(lx(v), Y0, lx(v), Y0 + 5, INK) + text(lx(v), Y0 + 19, str(v), "s", "middle")
    g += text(X0 + Wd / 2, Y0 + 40, "nominal size, mm (log scale)", "s", "middle")
    g += circle(lx(80), ly(0.3), 5, DATUM, "#FFFFFF", 1.5) + text(lx(80) - 8, ly(0.3) + 24, "80 mm leg → ±0.3", "s", "end")
    svg("iso2768", 680, 272, g)


if __name__ == "__main__":
    for f in [fig_pipeline, fig_prompt_to_spec, fig_anatomy, fig_virtual_sharp, fig_types, fig_datums, fig_datums_types,
              fig_leg_coords, fig_strut, fig_hole_detection, fig_gusset_detection, fig_fcf, fig_position_zone,
              fig_mmc_bonus, fig_iso2768, fig_design_rules]:
        f()
    print("wrote", len(list(OUT.glob("*.svg"))), "figures to", OUT)

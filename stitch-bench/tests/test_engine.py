"""Runs against real CadQuery:  python -m pytest tests"""
import math
from pathlib import Path

import pytest

from stitchbench.worker import Engine, UserError

EX = Path(__file__).parent.parent / "stitchbench" / "examples"
E = Engine(lambda line: None)
HEAD = "import cadquery as cq\n"


def run(code):
    return E.do_run(HEAD + code, "/tmp")


@pytest.mark.parametrize("f", sorted(EX.glob("*.py")), ids=lambda p: p.stem)
def test_examples_and_every_step_draw(f):
    r = E.do_run(f.read_text(), str(EX))
    assert r["error"] is None and r["bodies"]
    assert all(b["valid"] for b in E.do_scene()["bodies"])
    for s in r["steps"]:
        E.do_scene(s["id"])


@pytest.mark.parametrize("f", sorted(EX.glob("*.py")), ids=lambda p: p.stem)
def test_suggestions_pick_exactly_what_was_clicked(f):
    E.do_run(f.read_text(), str(EX))
    p = E._picker({"body": 0})
    for kind in ("face", "edge", "vertex"):
        for i in range(len(p.items[kind])):
            s = E.do_suggest([{"body": 0, "kind": kind, "id": i}])
            assert s["exact"], (kind, i)
            for x in s["exact"]:
                assert p.run(x["expr"]) == (kind, [i])
            for x in s["wider"]:
                k, ids = p.run(x["expr"])
                assert k == kind and i in ids and ids == x["ids"]


def test_step_arguments_point_at_the_source():
    code = 'é = "ü"; r = cq.Workplane("XY").box(10, 20.5, -3 + 6)\nr = (r\n  .edges("|Z")\n  .fillet(1.25))\nshow_object(r)'
    r = run(code)
    assert [s["name"] for s in r["steps"]] == ["Workplane", "box", "edges", "fillet"]
    a = r["steps"][1]["args"]
    lines = (HEAD + code).split("\n")
    l, c, l2, c2 = a[1]["span"]
    assert lines[l - 1][c:c2] == "20.5" and a[1]["editable"] and not a[2]["editable"]
    assert [s["line"] for s in r["steps"]] == [2, 2, 4, 5]


def test_dimensions():
    d = run("w = 10.0  # mm, wide\nn = 4\nt = -2.5\nq = w * 2\nshow_object(cq.Workplane().box(w,w,1))")["dims"]
    assert [(x["name"], x["value"], x["int"], x["note"]) for x in d] == [
        ("w", 10.0, False, "mm, wide"), ("n", 4, True, ""), ("t", -2.5, False, "")]


def test_error_keeps_earlier_steps():
    r = run('r = cq.Workplane().box(10,10,10)\nr = r.edges("|Z").fillet(50)\nshow_object(r)')
    assert r["error"]["line"] == 3 and r["steps"][-1]["error"] and r["steps"][-1]["name"] == "fillet"
    assert E.do_scene(1)["bodies"]


def test_sketch_labels():
    run('r = cq.Workplane().rect(30, 10)\nr = r.moveTo(5, 2).circle(3)\nr=r.moveTo(20,0).slot2D(12,4)')
    s = E.do_scene(len(E.steps) - 1)["sketches"]
    assert [x["title"] for x in s] == ["Rectangle 30 × 10", "Circle ⌀6", "Slot 12 × 4"]
    assert dict(s[1]["main"])["Centre on plane"] == "5, 2"
    run("r = cq.Workplane().lineTo(10,0).lineTo(10,5)")
    s = E.do_scene(2)["sketches"][0]
    assert not s["closed"]


def face(sel, b=0):
    return {"body": b, "kind": "face", "id": E.do_select(sel)["ids"][0]}


def test_measure():
    run('r = cq.Workplane().box(40,20,10).faces(">Z").workplane().pushPoints([(-10,0),(10,0)]).hole(5)\nshow_object(r)')
    m = lambda a, b: dict(E.do_measure(a, b)["main"])
    assert m(face(">Z"), face("<Z"))["Between faces"] == "10 mm"
    assert m(face(">Z"), face(">X"))["Angle between normals"] == "90°"
    h = E.do_select("%CYLINDER")["ids"]
    a, b = ({"body": 0, "kind": "face", "id": i} for i in h)
    assert m(a, b)["Centre to centre"] == "20 mm"
    assert m(a, face("<X") if E._piece(a).Center().x < 0 else face(">X"))["Centre to face"] == "10 mm"
    d = E.do_inspect(a)
    assert d["title"] == "Hole" and ["Diameter", "5 mm"] in d["main"]


def test_boss_is_not_a_hole():
    run("show_object(cq.Workplane().circle(4).extrude(9))")
    assert E.do_inspect(face("%CYLINDER"))["title"] == "Round boss"


@pytest.mark.parametrize("op,sel,v,dv", [
    ("hole", '.faces(">Z")', {"size": 6, "x": 5, "y": 0}, -math.pi * 9 * 10),
    ("hole", '.faces(">Z")', {"size": 6, "depth": 4}, -math.pi * 9 * 4),
    ("boss", '.faces(">Z")', {"shape": "circle", "size": 6, "depth": 4}, math.pi * 9 * 4),
    ("pocket", '.faces(">X")', {"shape": "rect", "size": 6, "height": 4, "depth": 2}, -48),
    ("pocket", '.faces(">Z")', {"shape": "rect", "size": 6, "height": 4}, -240),
    ("shell", '.faces(">Z")', {"size": 1}, -(38 * 18 * 9)),
])
def test_features_change_volume_correctly(op, sel, v, dv):
    code = "r = cq.Workplane().box(40,20,10)\nshow_object(r)"
    run(code)
    f = E.do_feature(0, sel, op, v)
    assert abs(f["change"] - dv) < 0.01 and f["line"] == 3
    lines = (HEAD + code).split("\n")
    lines.insert(f["line"] - 1, f["code"])
    r = E.do_run("\n".join(lines), "/tmp")
    assert r["error"] is None
    assert abs(E.shown[0]["shape"].Volume() - (8000 + dv)) < 0.01


def test_bad_features_are_refused():
    run("r = cq.Workplane().box(40,20,10)\nshow_object(r)")
    for op, sel, v in [("fillet", '.edges("|Z")', {"size": 90}), ("hole", '.faces(">Z")', {"size": 5, "x": 500}),
                       ("fillet", '.edges("|Z")', {"size": 0}), ("hole", '.faces(">Z")', {"size": "nan"})]:
        with pytest.raises(UserError):
            E.do_feature(0, sel, op, v)


def test_assembly_placement_and_no_show_object():
    run('b = cq.Workplane().box(2,2,2)\na = cq.Assembly(name="a").add(b, name="one", color=cq.Color("red"))\n'
        'a = a.add(b, name="two", loc=cq.Location((10,0,0)))\nshow_object(a)')
    assert [b["name"] for b in E.shown] == ["one", "two"] and E.shown[0]["color"] == "#ff0000"
    assert abs(E.shown[1]["shape"].Center().x - 10) < 1e-6
    r = run("thing = cq.Workplane().box(1,1,1)")
    assert r["bodies"][0]["name"] == "thing" and r["bodies"][0]["canEdit"]
    assert E.do_feature(0, '.edges("|Z")', "fillet", {"size": .1})["line"] == 3


def test_sizes_are_exact_after_drawing():
    run("show_object(cq.Workplane().box(95,50,60).edges('|Z').fillet(3))")
    E.do_scene()
    d = E.do_inspect({"body": 0, "kind": "body", "id": 0})
    assert d["main"][0] == ["Size", "95 × 50 × 60 mm"] and d["valid"]


def test_features_can_use_the_scripts_own_dimensions():
    run("w = 20.0\nr = cq.Workplane().box(40,w,10)\nshow_object(r)")
    f = E.do_feature(0, '.faces(">Z")', "pocket", {"shape": "circle", "size": "w / 4", "depth": "w/10", "x": "-w/2"})
    assert f["code"].endswith(".center(-w/2, 0).circle((w / 4) / 2).cutBlind(-(w/10))")
    assert abs(f["change"] + math.pi * 2.5 ** 2 * 2) < 0.01
    for bad in ("nope", "__import__('os')", "w.real", "w/0", "(1).__class__"):
        with pytest.raises(UserError):
            E.do_feature(0, '.faces(">Z")', "hole", {"size": bad})


def test_drawing_on_a_face():
    code = "w = 20.0\nr = cq.Workplane().box(40,w,10)\nshow_object(r)"
    run(code)
    p = E.do_face_plane(0, '.faces(">Z")')
    assert p["origin"] == [0, 0, 5] and [20.0, 10.0, "corner"] in p["snaps"]
    shapes = [{"kind": "circle", "x": 15, "y": "w/2 - 4", "size": 4, "mirror": "both"},
              {"kind": "rect", "x": 0, "y": 0, "size": 8, "height": 5},
              {"kind": "slot", "x": 0, "y": 7, "size": 10, "height": 2, "angle": 0, "mirror": "y"},
              {"kind": "path", "points": [[-10, -2], [-6, -2], [-6, 2]]}]
    want = -(4 * math.pi * 4 + 40 + 2 * (8 * 2 + math.pi) + 8)
    f = E.do_draw(0, '.faces(">Z")', shapes, "pocket", "")
    assert abs(f["change"] - want * 10) < 0.01
    assert abs(E.do_draw(0, '.faces(">Z")', shapes, "boss", 3)["change"] + want * 3) < 0.01
    lines = (HEAD + code).split("\n")
    lines.insert(f["line"] - 1, f["code"])
    assert E.do_run("\n".join(lines), "/tmp")["error"] is None
    assert abs(E.shown[0]["shape"].Volume() - (8000 + want * 10)) < 0.01


def test_sweep_finds_the_limit_and_leaves_the_part_alone():
    code = HEAD + 'r1 = 1.0\nr = cq.Workplane().box(10,10,10).edges("|Z").fillet(r1)\nshow_object(r)'
    E.do_run(code, "/tmp")
    before = E.shown
    assert E.do_sweep(code, "/tmp", {"r1": 4})["ok"] and not E.do_sweep(code, "/tmp", {"r1": 6})["ok"]
    assert E.shown is before


def test_vocab():
    v = E.do_vocab()
    assert v["cboreHole"][0]["sig"].startswith("diameter, cboreDiameter")


def test_promote_a_value():
    code = HEAD + '\nw = 20.0  # mm\n\nr = cq.Workplane().box(40, w, 7.5)\nshow_object(r)'
    l = code.split("\n").index("r = cq.Workplane().box(40, w, 7.5)") + 1
    c = code.split("\n")[l - 1].index("7.5")
    new = E.do_promote(code, [l, c, l, c + 3], "height")["code"]
    assert "w = 20.0  # mm\nheight = 7.5  # mm\n" in new and "box(40, w, height)" in new
    assert E.do_run(new, "/tmp")["error"] is None
    bare = HEAD + "r = cq.Workplane().box(40, 5, 7.5)"
    new = E.do_promote(bare, [2, 23, 2, 25], "length")["code"]
    assert new == HEAD + "\nlength = 40  # mm\nr = cq.Workplane().box(length, 5, 7.5)"
    for bad in ("w", "2x", "for", "a b"):
        with pytest.raises(UserError):
            E.do_promote(code, [l, c, l, c + 3], bad)


def test_users_checks(tmp_path):
    run("t = 3.0\nr = cq.Workplane().box(4,4,t)\nshow_object(r)")
    assert E.do_checks(str(tmp_path)) == {"found": False, "rows": []}
    f = tmp_path / "checks.py"
    f.write_text("def check(shape, dims):\n    yield 'thick', dims['t'] > 2\n    yield 'big', shape.Volume() > 100, 'too small'\n")
    assert [(r["ok"], r["note"]) for r in E.do_checks(str(tmp_path))["rows"]] == [(True, ""), (False, "too small")]
    f.write_text("def check(shape, dims):\n    return 1/0")
    assert "line 2" in E.do_checks(str(tmp_path))["error"]
    f.write_text("x = 1")
    assert "needs a function" in E.do_checks(str(tmp_path))["error"]


def test_direct_shape_calls_are_steps_too():
    r = run("a = cq.Solid.makeBox(10,10,10)\nb = cq.Solid.makeCylinder(2, 10, cq.Vector(5,5,0))\nc = a.cut(b)\n"
            "e = cq.Edge.makeLine(cq.Vector(0,0,0), cq.Vector(5,0,0))\nw = cq.Wire.makeCircle(3, cq.Vector(), cq.Vector(0,0,1))\nshow_object(c)")
    assert r["error"] is None
    assert [(s["name"], s["kind"]) for s in r["steps"]] == [
        ("Solid.makeBox", "occ"), ("Solid.makeCylinder", "occ"), ("cut", "occ"), ("Edge.makeLine", "occ"), ("Wire.makeCircle", "occ")]
    for s in r["steps"]:
        E.do_scene(s["id"])
    assert E.do_scene(4)["sketches"][0]["title"] == "Circle ⌀6"
    assert E.do_feature(0, '.faces(">Z")', "hole", {"size": 1, "x": 4})["code"].startswith('c = cq.Workplane("XY").newObject([c]).faces')


def test_checks_see_exact_sizes_even_after_drawing(tmp_path):
    run("show_object(cq.Workplane().circle(40).extrude(10))")
    E.do_scene()
    (tmp_path / "checks.py").write_text("def check(shape, dims):\n    yield 'x', abs(shape.BoundingBox().xlen - 80) < 1e-4, str(shape.BoundingBox().xlen)\n")
    r = E.do_checks(str(tmp_path))["rows"][0]
    assert r["ok"], r


BRACKET = (EX / "flanged_bracket.py").read_text()


def test_tuple_and_calculated_dimensions():
    r = E.do_run(BRACKET, "/tmp")
    assert [(d["name"], d["value"]) for d in r["dims"]] == [
        ("flange_l", 80), ("flange_w", 100), ("thickness", 6), ("hole_d", 11.0), ("gusset_pct", 0.75), ("inner_fillet", 6.0)]
    c = {x["name"]: x for x in r["calc"]}
    assert set(c) == {"hole_clr", "hole_x", "hole_points"}
    assert c["hole_clr"]["value"] == 13.2 and [p["value"] for p in c["hole_clr"]["parts"]] == [1.2]
    assert c["hole_points"]["value"][0] == [61.3, 25.0] and [p["value"] for p in c["hole_points"]["parts"]] == [4, 3, 4, 2, 4, 2, 3, 4]
    s = E.do_sweep(BRACKET, "/tmp", {"flange_l": 90, "flange_w": 120, "thickness": 8})
    p = s["scene"]["bodies"][0]["positions"]
    assert s["ok"] and [round(max(p[i::3]) - min(p[i::3]), 2) for i in range(3)] == [90, 120, 90]


def test_history_is_split_by_object():
    r = E.do_run(BRACKET, "/tmp")
    g = {x["var"]: x for x in r["groups"]}
    assert list(g) == ["flange", "flange_u", "gusset1", "gusset2", "upright", "bracket", "result"]
    assert g["upright"]["uses"] == ["flange_u"] and g["bracket"]["uses"] == ["flange", "upright", "gusset1", "gusset2"]
    assert list(g["bracket"]["joins"].values()) == [["upright"], ["gusset1"], ["gusset2"]]
    assert sorted(i for x in r["groups"] for i in x["steps"]) == list(range(len(r["steps"])))
    first = E.do_scene(g["bracket"]["steps"][0])
    assert [o["name"] for o in first["others"]] == ["gusset1", "gusset2"] and first["joining"][0]["name"] == "upright"
    assert set(first["bodies"][0]["origin"]["names"]) == {"flange", "upright"}
    o = E.do_scene()["bodies"][0]["origin"]
    assert set(o["names"]) == {"flange", "upright", "gusset1", "gusset2"}
    assert o["faces"].count(None) == 2  # only the two fillets are new


def test_history_with_reused_names_loops_and_functions():
    r = run("def peg(h):\n    p = cq.Workplane().circle(2)\n    return p.extrude(h)\n"
            "r = cq.Workplane().box(20,20,4)\nfor x in (-5, 5):\n    r = r.union(peg(9).translate((x,0,0)))\nr = r.edges('|Z').fillet(1)\nshow_object(r)")
    assert r["error"] is None
    assert [g["var"] for g in r["groups"]] == ["r", "p", "peg", "r", "p", "peg", "r", "r"]
    for s in r["steps"]:
        E.do_scene(s["id"])


def test_sweep_notices_a_selector_changing_its_mind():
    code = HEAD + 'h = 12.0\nr = cq.Workplane().box(10,10,10).union(cq.Workplane().circle(2).extrude(h))\nr = r.faces(">Z").edges()\nshow_object(r)'
    a, b = (E.do_sweep(code, "/tmp", {"h": h})["picks"] for h in (12, 3))
    assert a != b
    assert E.do_sweep(code, "/tmp", {"h": 15})["picks"] == a


def test_rounded_rectangle_and_triangle_labels():
    run("s = cq.Workplane().sketch().rect(30,20).vertices().fillet(4).finalize()\nt = cq.Workplane().lineTo(3,0).lineTo(0,4).close()")
    t = [k["title"] for i in range(len(E.steps)) for k in E.do_scene(i)["sketches"]]
    assert "Rounded rectangle 30 × 20, R4" in t and "Triangle 3 × 4 × 5" in t


def test_sweep_warns_when_holes_merge():
    n = lambda v: E.do_sweep(BRACKET, "/tmp", v)["holes"]
    assert n({}) == 6 and n({"flange_l": 110}) == 6 and n({"hole_d": 30.0}) < 6


def test_a_venv_inside_the_parts_folder_is_left_alone(tmp_path):
    from stitchbench.worker import own_module
    f = str(tmp_path)
    assert own_module(f + "/helpers.py", f) and own_module(f + "/lib/gears.py", f)
    assert not own_module(f + "/.venv/Lib/site-packages/numpy/__init__.py", f)
    assert not own_module(f + "-other/x.py", f) and not own_module(None, f)
    (tmp_path / "helpers.py").write_text("size = 3")
    code = HEAD + "import helpers\nshow_object(cq.Workplane().box(helpers.size, 1, 1))"
    for n in (3, 44):
        (tmp_path / "helpers.py").write_text(f"size = {n}")
        assert E.do_run(code, f)["error"] is None
        assert abs(E.shown[0]["shape"].Volume() - n) < 1e-6

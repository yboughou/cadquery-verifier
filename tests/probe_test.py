import json
from pathlib import Path

import cadquery as cq
import pytest

from verifier.geometry.probe import find_holes
from verifier.runner.execute import execute

BENCHMARK = Path(__file__).parents[1] / "benchmark"


def plate():
    return cq.Workplane().box(60, 40, 10).faces(">Z").workplane()


def channel():
    return cq.Workplane().box(60, 40, 60).cut(
        cq.Workplane().box(50, 40, 60).translate((0, 0, 5)))


def on_leg(part):
    return part.faces(">X").workplane(centerOption="CenterOfBoundBox")


def drill(part, x, length):
    return part.cut(cq.Workplane("YZ", origin=(x, 0, 0)).circle(4.5).extrude(length))


# name: (part, expected [(diameter, length), ...])
SHAPES = {
    "no hole": (cq.Workplane().box(60, 40, 10), []),
    "one hole": (plate().hole(9), [(9, 10)]),
    "two in a row": (plate().pushPoints([(-15, 0), (15, 0)]).hole(9), [(9, 10)] * 2),
    "two on a diagonal": (plate().pushPoints([(-15, -8), (15, 8)]).hole(9), [(9, 10)] * 2),
    "two by two": (plate().rect(30, 20, forConstruction=True).vertices().hole(9), [(9, 10)] * 4),
    "tilted": (plate().hole(9).rotate((0, 0, 0), (0, 1, 0), 30), [(9, 10)]),
    "countersunk": (plate().cskHole(6.6, 13, 90), [(6.6, 10)]),
    "countersunk upside down": (
        plate().cskHole(6.6, 13, 90).rotate((0, 0, 0), (1, 0, 0), 180), [(6.6, 10)]),
    "counterbored": (plate().cboreHole(6.6, 11, 4), [(6.6, 10)]),
    "counterbored both sides": (
        plate().cboreHole(6.6, 11, 3).faces("<Z").workplane().cboreHole(6.6, 11, 3), [(6.6, 10)]),
    "blind": (plate().hole(9, 3), []),
    "blind from both sides": (plate().hole(9, 3).faces("<Z").workplane().hole(9, 3), []),
    "peg": (plate().circle(4).extrude(10), []),
    "square hole": (plate().rect(9, 9).cutThruAll(), []),
    "channel": (on_leg(channel()).hole(9), [(9, 5)] * 2),
    "channel, one leg counterbored": (on_leg(channel()).cboreHole(9, 15, 2), [(9, 5)] * 2),
    "channel, one leg blind": (on_leg(channel()).hole(9, 58), [(9, 5)]),
    "channel, one leg blind from inside": (
        drill(drill(channel(), 25, 5), -28, 3), [(9, 5)]),
}


class ReversedFaces:
    """The same shape with its faces listed the other way round."""

    def __init__(self, shape):
        self.shape = shape

    def Faces(self):
        return self.shape.Faces()[::-1]

    def isInside(self, point):
        return self.shape.isInside(point)


def sizes(shape):
    return sorted((round(h["diameter"], 3), round(h["length"], 3)) for h in find_holes(shape))


@pytest.mark.parametrize("wrap", [lambda s: s, ReversedFaces], ids=["", "faces reversed"])
@pytest.mark.parametrize("name", SHAPES)
def test_hole_sizes(name, wrap):
    part, expected = SHAPES[name]
    assert sizes(wrap(part.val())) == expected


@pytest.mark.parametrize("name, expected", [
    ("bkt-001", [(9, 3)] * 4),
    ("bkt-002", [(6.6, 3)] * 2),
    ("bkt-003", [(11, 6)] * 6),
])
def test_reference_scripts(name, expected):
    r = execute((BENCHMARK / f"{name}.py").read_text(encoding="utf-8"))
    assert sizes(r["shape"]) == expected


def test_report_is_plain_data():
    holes = find_holes(plate().center(10, 5).hole(9).val())
    assert json.loads(json.dumps(holes)) == [
        {"diameter": 9.0, "length": 10.0, "axis": [0.0, 0.0, 1.0], "centre": [10.0, 5.0, 0.0]}]


@pytest.mark.parametrize("name", ["tilted", "two by two", "channel"])
def test_report_does_not_depend_on_face_order(name):
    shape = SHAPES[name][0].val()
    assert str(find_holes(shape)) == str(find_holes(ReversedFaces(shape)))


def test_numbers_are_rounded():
    part = plate().center(1 / 3, 2 / 3).hole(20 / 3).rotate((0, 0, 0), (0, 1, 0), 30)
    hole, = find_holes(part.val())
    numbers = [hole["diameter"], hole["length"], *hole["axis"], *hole["centre"]]
    assert numbers == [round(n, 3) for n in numbers]
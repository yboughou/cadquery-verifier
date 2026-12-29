import ast

import pytest

from verifier.dataset.normalise import (
    ALREADY_RESULT, COMPLEX_TARGET, NAME_USED_AFTER, NO_ASSIGNMENT, OK,
    OK_STRIPPED, RESULT_NAME_TAKEN, SYNTAX_ERROR, normalise,
)

# CAD-Coder style: the same name reassigned down a chain, ending on a comment
# with no trailing newline.
CHAIN = (
    "import cadquery as cq\n\n"
    "# Create a new workplane\nr = cq.Workplane(\"XY\")\n\n"
    "r = r.moveTo(0.0, 0.0) \\\n     .lineTo(0.0624, 0.0) \\\n     .close()\n\n"
    "# Extrude the sketch\nr = r.extrude(0.0125)\n\n"
    "r = r.rotate((0, 0, 0), (1, 0, 0), 90) \\\n     .rotate((0, 0, 0), (0, 0, 1), 90)\n\n"
    "# The final model is represented as 'r'"
)
# CAD-Coder style: final alias, with a commented-out show_object after it.
ALIAS = (
    "import cadquery as cq\n\nextrusion = cq.Workplane(\"XY\").rect(1, 2).extrude(0.5)\n\n"
    "# Assign the final model to 'r'\nr = extrusion\n\n#show_object(r)"
)


def assigns_result(src):
    tree = ast.parse(src)
    return any(isinstance(n, ast.Name) and n.id == "result" and isinstance(n.ctx, ast.Store)
               for n in ast.walk(tree))


# ------------------------------------------------------------ final_target

@pytest.mark.parametrize("src, expected", [
    ("r = 1\n", "result = 1\n"),
    ("r = 0\nprint(str(r))\nr = 1\n", "r = 0\nprint(str(r))\nresult = 1\n"),   # earlier reads are fine
    ("r: int = 1\n", "result: int = 1\n"),
    ("x = 'é'; r = 2\n", "x = 'é'; result = 2\n"),                              # byte offsets
    ("a = 1\r\nr = a\r\n", "a = 1\r\nresult = a\r\n"),                           # CRLF kept
    ("a = 1\rr = 2\r", "a = 1\rresult = 2\r"),                                   # lone CR
    ("r = 1\nf(r=2)\nx.r\n", "result = 1\nf(r=2)\nx.r\n"),                       # kwarg/attribute are not reads
])
def test_final_target_renames(src, expected):
    assert normalise(src) == (expected, OK)


def test_final_target_chain_renames_only_the_last_line():
    out, reason = normalise(CHAIN)
    assert reason == OK
    assert "r = r.extrude(0.0125)" in out
    assert "result = r.rotate((0, 0, 0), (1, 0, 0), 90)" in out
    assert out.count("result") == 1
    assert out.endswith("# The final model is represented as 'r'")   # comments kept


def test_final_target_alias_ignores_commented_show_object():
    out, reason = normalise(ALIAS)
    assert reason == OK
    assert "result = extrusion" in out and out.endswith("#show_object(r)")


@pytest.mark.parametrize("src, reason", [
    ("r = (1,\n", SYNTAX_ERROR),
    ("import cadquery as cq\ncq.Workplane().box(1, 1, 1)\n", NO_ASSIGNMENT),
    ("# x = 1\nprint('y = 2')\n", NO_ASSIGNMENT),                 # text, not assignments
    ("def f():\n    r = 1\n    return r\nf()\n", NO_ASSIGNMENT),   # not top level
    ("r = 1\nr: int\n", NO_ASSIGNMENT),                            # declaration only
    ("a, b = 1, 2\n", COMPLEX_TARGET),
    ("a = b = 1\n", COMPLEX_TARGET),
    ("x.y = 1\n", COMPLEX_TARGET),
    ("d['a'] = 1\n", COMPLEX_TARGET),
    ("*a, = [1]\n", COMPLEX_TARGET),
    ("r = 1\nr += 1\n", NAME_USED_AFTER),
    ("r = 1; use(r)\n", NAME_USED_AFTER),                          # same line
    ("part = 1\nuse(part)\n", NAME_USED_AFTER),                    # not a display call
    ("part = 1\nfor i in range(2):\n    print(part)\n", NAME_USED_AFTER),   # nested later read
    ("print(result)\nr = 1\n", RESULT_NAME_TAKEN),
    ("import numpy as result\nr = 1\n", RESULT_NAME_TAKEN),
    ("def result():\n    pass\nr = 1\n", RESULT_NAME_TAKEN),
])
def test_final_target_skips(src, reason):
    assert normalise(src) == (None, reason)


@pytest.mark.parametrize("mode", ["final_target", "append"])
@pytest.mark.parametrize("src", [
    "r = 1\nresult = r\n",
    "result = 1\nprint(result)\n",          # reading result after is fine
    "result = 1\nresult += 1\n",            # result is still the final value
])
def test_already_result_is_unchanged(mode, src):
    assert normalise(src, mode) == (src, ALREADY_RESULT)


# `result` assigned earlier, but something else is assigned last, so `result`
# holds an old shape. append re-points it; final_target skips.
STALE_RESULT = [
    "result = 1\nh = 5\n",
    "result = x\nr = result\nr = r.circle(1)\nprint(r)\n",
    "result = x\nr = result\n#show_object(r)",     # the 3 CAD-Coder cases
]


@pytest.mark.parametrize("src", STALE_RESULT)
def test_stale_result_final_target_skips(src):
    assert normalise(src, "final_target") == (None, RESULT_NAME_TAKEN)


def test_stale_result_append_repoints_result():
    assert normalise(STALE_RESULT[0], "append") == ("result = 1\nh = 5\nresult = h\n", OK)
    out, reason = normalise(STALE_RESULT[1], "append")
    assert reason == OK_STRIPPED and out.endswith("r = r.circle(1)\nresult = r\n")
    out, reason = normalise(STALE_RESULT[2], "append")
    assert reason == OK and out.endswith("#show_object(r)\nresult = r\n")


# ------------------------------------------------------------ append

def test_append_adds_one_line():
    assert normalise("r = 1\n", "append") == ("r = 1\nresult = r\n", OK)


def test_append_after_comment_without_newline():
    out, reason = normalise(CHAIN, "append")
    assert reason == OK
    assert out.endswith("# The final model is represented as 'r'\nresult = r\n")


@pytest.mark.parametrize("src", [
    "part = 1\nuse(part)\n",             # read after: fine when appending
    "r = 1\nr += 1\n",                   # augmented: r still holds the final value
    "print(result)\nr = 1\n",            # appended line comes last, so no clash
])
def test_append_works_where_final_target_skips(src):
    out, reason = normalise(src, "append")
    assert reason == OK and assigns_result(out)


@pytest.mark.parametrize("src, reason", [
    ("r = (1,\n", SYNTAX_ERROR),
    ("print(1)\n", NO_ASSIGNMENT),
    ("a, b = 1, 2\n", COMPLEX_TARGET),
])
def test_append_skips(src, reason):
    assert normalise(src, "append") == (None, reason)


def test_bad_mode_raises():
    with pytest.raises(ValueError):
        normalise("r = 1\n", "rename")


# ------------------------------------------------------------ both

@pytest.mark.parametrize("mode", ["final_target", "append"])
def test_output_parses_and_assigns_result(mode):
    for src in (CHAIN, ALIAS):
        out, reason = normalise(src, mode)
        assert reason == OK and assigns_result(out)


# ------------------------------------------------------------ stripping display calls

@pytest.mark.parametrize("tail", [
    "show_object(r)",
    "print(r)",
    "r",                                        # bare name: CadQuery editor display
    "show_object(r, name='part', options={'color': 'red'})",
    "cq.exporters.export(r, 'out.stl')",
    "show_object(r)\nprint(r)",                 # several, all display-only
])
def test_final_target_strips_display_tail(tail):
    src = f"import cadquery as cq\nr = cq.Workplane().box(1, 1, 1)\n\n# Display\n{tail}\n"
    out, reason = normalise(src)
    assert reason == OK_STRIPPED
    assert out == "import cadquery as cq\nresult = cq.Workplane().box(1, 1, 1)\n"


def test_strips_same_line_display_call():
    assert normalise("r = 1; show_object(r)\n") == ("result = 1\n", OK_STRIPPED)


def test_append_strips_then_appends():
    out, reason = normalise("r = 1\nshow_object(r)\n", "append")
    assert (out, reason) == ("r = 1\nresult = r\n", OK_STRIPPED)


def test_strip_keeps_crlf():
    out, reason = normalise("a = 1\r\nr = a\r\nshow_object(r)\r\n")
    assert (out, reason) == ("a = 1\r\nresult = a\r\n", OK_STRIPPED)


@pytest.mark.parametrize("tail", [
    "show_object(r.translate((1, 0, 0)), other)",  # another variable in the args
    "show_object(r)\nuse(r)",                      # one non-display statement
    "if True:\n    show_object(r)",               # not a plain expression statement
    "save(r)",                                     # not on the allow-list
])
def test_final_target_does_not_strip_other_tails(tail):
    assert normalise(f"r = 1\n{tail}\n") == (None, NAME_USED_AFTER)


def test_commented_display_call_is_left_alone():
    out, reason = normalise("r = 1\n# Display\n#show_object(r)")
    assert (out, reason) == ("result = 1\n# Display\n#show_object(r)", OK)


def test_deeply_nested_source_is_skipped():
    assert normalise("r = " + "-" * 50_000 + "1") == (None, SYNTAX_ERROR)

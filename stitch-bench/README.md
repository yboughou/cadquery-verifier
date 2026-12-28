# Stitch Bench

A browser workbench for CadQuery, to use in place of CQ-editor. It runs on your own computer, works offline after the first start, and your parts stay as ordinary `.py` files.

## Start it

You need Python 3.11 or newer.

* **Mac or Linux:** `sh start.sh`
* **Windows:** double-click `start.bat`. It uses the first Python 3.11+ with CadQuery that it finds: the one in `STITCH_PYTHON`, then `..\.venv` (your repo's), then its own `.venv`.

The first start sets up CadQuery in a `.venv` folder, which takes a few minutes. If you already have a Python environment with CadQuery in it, skip that and run this from the unzipped folder:

    python -m stitchbench                     # uses ./parts
    python -m stitchbench path/to/my/parts    # uses a folder of yours

**Updating:** close Stitch Bench first, including its terminal window, then replace the `stitchbench` folder.

## What to try first

1. **Click a face.** The panel on the right shows its size and the selector that picks exactly that face. Hover over a group to see what else a wider selector would catch.
2. **Shift-click a second face, edge or corner** to measure between the two.
3. **Click a step at the bottom.** Steps are split into one row per object, named after the variable in your code, and each row says what it goes into. You see the object being built in its own colour, the others waiting to be joined, and a faint outline of the finished part. Left and right arrow keys move along the steps.
4. **Drag a dimension.** Any `name = 40.0` or `l, w = (80, 60)` at the top level of your script becomes a slider, and the number in your code changes with it. Values worked out from them, such as `clearance = 1.2 * hole_d` or a list of hole positions, are listed underneath. Open one to change the numbers inside it.
5. **Select a face, then Draw…** to put circles, slots, rectangles and outlines on it. Sizes can use your dimensions, such as `width / 4`. The result is written into your script as CadQuery.
6. **Test ranges** rebuilds the part across a range of each dimension, then in twelve mixes, and shows each size on the model as it goes. It flags sizes that don't build, selectors that land on a different feature, holes that merge or run off the part, and failures in your `checks.py`. Your code only changes if you click one of the bars.

## Colours

The same three colours run through the code, the autocomplete and the step strip:

* **Blue:** the fluent API, such as `.box()`, `.faces()`, `.fillet()`
* **Teal:** work planes, such as `Workplane()`, `.workplane()`, `.center()`, `.sketch()`
* **Rust:** OCC. That covers anything from `OCP`, plus CadQuery's direct shape layer: `cq.Solid.makeBox()`, and calls after `.val()`

In the 3D view, sketches are blue, work planes are teal and your selection is pink. When a part is made from several objects, tick **Colour by original object** to see which face came from which.

## Your own checks

Put a `checks.py` in your parts folder and its results show beside the finished part after every run:

```python
def check(shape, dims):
    """shape is the finished CadQuery shape; dims is {"width": 50.0, ...}"""
    yield "One solid", len(shape.Solids()) == 1
    yield "Fits the strut", dims["width"] <= 60, f"{dims['width']} mm wide"
```

Each result is a name, pass or fail, and an optional note. This is the place to plug in the Project Stitch verifier.

## Good to know

* Click a number in a step's panel to edit it in the code, or use "Turn into a dimension" to name it and move it to the top.
* Direct shape calls show up as steps. Raw `OCP` calls are coloured in the code but aren't steps.

* `show_object(part, name="bracket", options={"color": "#7d9a8c", "alpha": 0.2})` works as in CQ-editor. With no `show_object`, it shows `result`, or the last thing you built.
* Every selector offered has been run against your part and picks exactly what you clicked. One marked "uses fixed coordinates" may miss after a resize.
* New features are tried on the real shape first. If they fail, your script isn't touched. Ctrl+Z in the code panel undoes them.
* Files save as you type. If VS Code or an agent changes the open file, the new version loads by itself, or you're asked which to keep.
* A script that crashes the kernel or loops for more than 60 seconds is stopped, and the line is named. Change the limit with `--timeout 300`.
* Running a part runs its Python with your permissions, exactly as `python part.py` would. The app only listens on your own computer.

## Limits

* Test ranges can't tell a good design from a bad one. If a gusset hangs past its flange, it still builds. Put rules like that in `checks.py`.
* Turning or moving a part after joining its pieces loses the colours of the original objects.
* Sketches snap to a grid and to existing points, but there is no constraint solver.
* Features you add by clicking go at the end of the script. To change an earlier step, click it and edit its values, or edit the code.
* Clicking features on needs a named part: `show_object(result)`, not `show_object(result.fillet(1))`. Assemblies can be viewed and measured but not edited by clicking.

## Changing it

* `stitchbench/worker.py` runs scripts, `tracing.py` records steps, `history.py` sorts them by object, `selecting.py` finds selectors, `geometry.py` measures and labels.
* The interface is in `web/src`. After a change, run `npm install` and `./build.sh` in `web`.
* Tests: `pip install pytest`, then `python -m pytest tests`.

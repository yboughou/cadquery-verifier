
# Bracket conventions and spec format

Convention version **1.0** (draft, Stage 1). Every verifier report records the convention version alongside the fact sheet and check library versions.

## 1. Why specs exist

A prompt is a customer's description. The verifier can't score a description. It can only compare measured geometry with something measurable. The **spec** is that measurable thing: the part of an engineering drawing that the prompt actually determines, written as characteristics a machine can check, each with a tolerance.

The analogy is first-article inspection. The spec is the ballooned drawing, the fact sheet is the CMM report, and the score is the fraction of characteristics that conform.

The same spec does four jobs over the year:

| Stage | Job                                                                                                                                                                                |
| ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1     | **Benchmark.** Score a model's script against its prompt.                                                                                                                    |
| 2     | **Reward.** The GRPO reward is the same checks.                                                                                                                              |
| 2     | **Training data.** The prompt generator runs in reverse: sample a spec, then have an LLM write a messy prompt from it. Every training prompt then comes with its answer key. |
| 6     | **Agent.** "Parse intent into a spec" is the agent's first step. The fields the spec leaves free are what Bayesian optimisation searches over.                               |

Without a spec, the only check left is "is it a valid solid", and a plain box passes that.

## 2. Standards referenced

| Standard                 | What this convention takes from it                                                                                                                                                           |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ISO 80000 (SI)           | Millimetres and degrees, right-handed axes                                                                                                                                                   |
| ISO 5459                 | Datums A, B, C and the datum reference frame                                                                                                                                                 |
| ISO 129-1                | Dimensions measured from datums (baseline dimensioning)                                                                                                                                      |
| ISO 1101                 | Position tolerance for hole centres                                                                                                                                                          |
| ISO 2768-1:1989, class m | Default tolerance for any stated dimension that has no tolerance of its own. A revised ISO 2768 is being published to replace it. The verifier pins the 1989 tables until we decide to move. |
| ISO 273                  | Clearance hole diameters (fine, medium and coarse series)                                                                                                                                    |
| ISO 286                  | Size tolerance of those series (H12, H13, H14)                                                                                                                                               |
| EN 1993-1-8, Table 3.3   | Minimum edge distance and hole spacing (design-rule warnings only)                                                                                                                           |

Sheet-metal practice, not a standard: dimensioning to the virtual sharp, inner bend radius ≥ t, holes kept clear of bends.

## 3. Bracket model

Every supported bracket is a **chain of flat legs** of uniform thickness `t` and width `W`, joined by **bends**. **Gussets** stiffen bends. **Features** (holes and slots) sit on legs.

- **Leg.** A flat plate with an outer face and an inner face. Its length is an outside dimension, measured to the virtual sharp of each bend it joins.
- **Bend.** Joins two legs. It has an included angle `θ` between the legs (90° means square), an inner radius `R_i`, and a direction (up or down relative to the previous leg's inner face).
- **Virtual sharp.** The line where the outer faces of two joined legs would meet if the bend had zero radius. All leg lengths are measured to it. This is standard sheet-metal dimensioning, and it makes lengths independent of `R_i`.
- **Gusset.** A triangular plate of thickness `t_g` in the inside corner of a bend, perpendicular to the bend line.
- **Width `W`.** The dimension parallel to the bend lines, shared by every leg. It is not necessarily the shorter side: a bracket with 40 mm legs can be 60 mm wide.

**Angle convention.** `θ` is always the *included* angle between the legs (an L-bracket has θ = 90°). Many sheet-metal tools state the bend angle as `180° − θ`. A spec always stores `θ`.

## 4. Bracket types

| Type                                   | Legs | Bends                  | Description                                                     | Tier       |
| -------------------------------------- | ---- | ---------------------- | --------------------------------------------------------------- | ---------- |
| `flat`                               | 1    | 0                      | Mounting plate. Useful for sanity cases.                        | v1         |
| `L`                                  | 2    | 1 (θ = 90°)          | Angle bracket                                                   | v1         |
| `L_gusset`                           | 2    | 1                      | L with 1–2 gussets. The core of the plan.                      | v1         |
| `L_angled`                           | 2    | 1 (θ ≠ 90°)         | Opened or closed angle bracket. Needs no extra checks.          | v1         |
| `U`                                  | 3    | 2, same direction      | Channel or clevis. The holes in the uprights are often coaxial. | v1.1       |
| `Z`                                  | 3    | 2, opposite directions | Offset bracket. Base and top flange are parallel.               | v1.1       |
| T, welded stiffened angle, multi-piece | —   | —                     | Not a single bent chain                                         | Later list |

v1.1 types need no new kinds of check, only more legs and bends. Add them to the benchmark only after the L-family tests pass (ground rule: one part family).

### Catalogue names

Supplier catalogues mix two kinds of name: some describe the **shape** and some describe the **job** the bracket does. Only shape is a `type`. Job goes in the `use` field. It doesn't change the geometry checks, but it selects the Stage 4 load case. Prompts should use all of these names, because real users do, and the spec maps each name to a type.

| Catalogue name                                              | Kind  | Maps to                                                                                                          |
| ----------------------------------------------------------- | ----- | ---------------------------------------------------------------------------------------------------------------- |
| L bracket                                                   | Shape | `L`                                                                                                            |
| Angle bracket                                               | Shape | `L`, or `L_angled` if not 90°                                                                               |
| Corner / angle corner bracket                               | Shape | `L` or `L_gusset` (joins two perpendicular members)                                                          |
| Gusset bracket                                              | Shape | `L_gusset`                                                                                                     |
| Flat bracket / mending plate                                | Shape | `flat`                                                                                                         |
| U bracket                                                   | Shape | `U`                                                                                                            |
| Z bracket                                                   | Shape | `Z`                                                                                                            |
| T bracket, flat T-plate                                     | Shape | Later: a flat plate with a non-rectangular outline                                                               |
| T bracket, T-section (web joined to the middle of a flange) | Shape | Later: a tee junction, not a bend                                                                                |
| Mounting bracket                                            | Job   | Any type; `use: "mounting"`                                                                                    |
| Support / shelf bracket                                     | Job   | Usually `L_gusset`; `use: "support"` (load on the free leg, base fixed)                                      |
| Cantilever bracket                                          | Job   | `L` / `L_gusset`; `use: "cantilever"` (load offset from the fixing)                                        |
| Pipe support, U-bolt type                                   | Job   | `L` or `flat` with a U-bolt hole pair (two holes spaced at pipe OD + bolt diameter); `use: "pipe_support"` |
| Pipe support, saddle or clamp type                          | Job   | Later: needs curved features                                                                                     |

## 5. Datum reference frame

Every bracket has three datums (ISO 5459), and the global coordinate system is built from them.

- **A (primary): the outer face of the mounting leg**, the face that sits on the structure. Plane `z = 0`, with material on the +Z side.
- **B (secondary): the outer face of the leg joined to the mounting leg at its first bend.** For a flat plate, B is one short edge face. B is perpendicular to A, lies on the plane `x = 0`, and the mounting leg extends in +X.
- **C (tertiary): one side face**, perpendicular to A and B. Plane `y = 0`. The width runs over `0 ≤ y ≤ W`, so bend lines are parallel to Y.
- **Origin:** the point where A, B and C meet, i.e. the virtual sharp of the first bend on side C. For the L family this is also the minimum corner of the bounding box.

This matches CadQuery's `box(length, width, height)`, which puts length on X, width on Y and thickness on Z, so the natural way to build a bracket already follows the convention. The model is told the convention in its system prompt, in the same way it is told to assign `result`.

L-bracket, viewed along +Y (x to the right, z up):

```
 z
 ^
 |██            upright: outer face = datum B (x = 0)
 |██
 |██\
 |██ \          gusset
 |██  \
 |██___\________
 |███████████████   base (mounting leg): outer face = datum A (z = 0)
 O---------------> x
 origin = virtual sharp (datum C is the y = 0 face, nearest you)
```

## 6. Leg coordinates for features

Each leg has a local 2-D frame `(u, v)`:

- `u` is the distance along the leg, from the virtual sharp of its **reference bend** towards the free end (or towards its next bend).
- `v` is the distance from datum C across the width. It equals global `y`.
- A leg's reference bend is its lowest-numbered bend.

Each feature is located by the `(u, v)` of its centre on the leg's outer face, and holes run normal to the leg.

L-bracket mapping: a hole at `(u, v)` on the base is at `(x, y) = (u, v)`, and a hole at `(u, v)` on the upright is at `(z, y) = (u, v)`.

Why leg coordinates: "40 mm up from the bend, centred" is how people describe holes, and it's how a drawing dimensions them, from the bend. A feature's position also stays valid when other legs change length.

## 7. Frame for each type

| Type                | Legs, in order                   | Frame                                                                                                                                                                                                                                                         |
| ------------------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `flat`            | `[base]`                       | A = underside, B = one short edge (`x = 0`), plate extends +X, C at `y = 0`. Features: `(u, v) = (x, y)`.                                                                                                                                               |
| `L`, `L_gusset` | `[base, upright]`              | Bend 1 is up, θ = 90°. Base runs along +X, upright along +Z, width along +Y.                                                                                                                                                                                |
| `L_angled`        | `[base, upright]`              | As for L, but the upright is rotated about the Y axis so the included angle is θ. On the upright, `u` is measured along the leg.                                                                                                                           |
| `U`               | `[upright_1, base, upright_2]` | The base is the mounting leg (A). B is the outer face of `upright_1` (`x = 0`). The outside length of the base `L` puts the outer face of `upright_2` at `x = L`. Inner gap = `L − 2t`, which is often what users state ("fits a 30 mm sensor"). |
| `Z`               | `[base, web, top]`             | Bend 1 is up, bend 2 is down. B is the outer face of the web at bend 1 (`x = 0`). The base runs along +X. The top flange runs along −X with its outer face at `z = H`, where H is the offset measured outside to outside.                                |

`mounting_leg` in the spec names the leg that carries datum A. It defaults to `base`.

## 8. Features

### Holes

- **"M8 hole" on a bracket means a clearance hole**, unless the prompt says tapped or threaded.
- ISO 273 clearance hole diameters, in mm:
  | Bolt | Fine (H12) | Medium (H13) | Coarse (H14) |
  | ---- | ---------- | ------------ | ------------ |
  | M4   | 4.3        | 4.5          | 4.8          |
  | M5   | 5.3        | 5.5          | 5.8          |
  | M6   | 6.4        | 6.6          | 7.0          |
  | M8   | 8.4        | 9.0          | 10.0         |
  | M10  | 10.5       | 11.0         | 12.0         |
  | M12  | 13.0       | 13.5         | 14.5         |
- **If the spec names a series**, the diameter must lie within that series' ISO 286 tolerance. For example, M8 medium is 9.0 mm with tolerance H13 (+0.22 / 0).
- **If no series is named**, any of the three series passes. Prompts almost never say which.
- **If the prompt gives a diameter** ("9 mm holes"), ISO 2768-m applies.
- **Position:** when the prompt fixes positions, the hole centre must lie within an ISO 1101 position zone of ⌀0.5 mm relative to A, B and C. CAD values are exact, so this zone catches wrong positions, not rounding. When the prompt gives no positions, only the count, the leg and the design rules are checked.
- Holes go through the leg.
- Instead of explicit positions, a spec may give a pattern: `count`, `layout` (`row_v` is one row across the width) and `symmetric_v` (symmetric about mid-width).

### Slots

A slot is obround. Its width is the clearance diameter of its bolt. It has a centre-to-centre travel `s`, an axis (`u` or `v`), and is located by its centre `(u, v)`.

### Gussets

- A gusset has a count, a thickness `t_g`, leg lengths `a` and `b` measured along the inner faces of the two legs, and the position `v` of its mid-plane. When there are two gussets, they are symmetric about mid-width by default.
- A corner snipe (a chamfer at the inside corner, to clear the bend radius and the weld) is allowed and is not checked.

## 9. Tolerances

Precedence, highest first:

1. A tolerance stated in the prompt
2. An explicit `tol` in the spec
3. The feature rule: ISO 273 / 286 for hole sizes, the ⌀0.5 zone for hole positions
4. ISO 2768-1, class m

ISO 2768-1, class m:

| Linear, nominal (mm) | Deviation | Angular, shorter leg (mm) | Deviation |
| -------------------- | --------- | ------------------------- | --------- |
| 0.5–3               | ±0.1     | ≤ 10                     | ±1°     |
| > 3–6               | ±0.1     | > 10–50                  | ±0°30′ |
| > 6–30              | ±0.2     | > 50–120                 | ±0°20′ |
| > 30–120            | ±0.3     | > 120–400                | ±0°10′ |
| > 120–400           | ±0.5     | > 400                     | ±0°5′  |
| > 400–1000          | ±0.8     |                           |           |

Generated CAD is exact, so any miss means the model chose a different number. The general tolerance only keeps checks robust to how a dimension is measured.

Vague wording ("about 100 mm", "roughly a 5 mm plate") becomes a range written by the spec author, by default ±10%. The range is recorded in `assumptions`.

## 10. Design rules

Design rules are not prompt requirements, so they are reported as **warnings with their own score** and never count towards the spec score. They do two jobs:

- They flag geometry that technically meets the spec but is nonsense (anti-gaming for Stage 2).
- They feed the margins and assumptions section of the Stage 6 report.

| Rule                                             | Limit                            | Source                                                |
| ------------------------------------------------ | -------------------------------- | ----------------------------------------------------- |
| Hole centre to leg edge (e1, e2)                 | ≥ 1.2·d₀; warn below 1.5·d₀ | EN 1993-1-8, Table 3.3                                |
| Hole centre to hole centre                       | ≥ 2.2·d₀                      | EN 1993-1-8, Table 3.3 (p1; p2 is 2.4·d₀)           |
| Hole edge to the inner face of the adjoining leg | ≥ 2t + R_i                      | Sheet-metal practice (1.5t–3t depending on the shop) |
| Inner bend radius                                | R_i ≥ t                         | Practice for mild steel; depends on material          |

Here `d₀` is the hole diameter.

## 11. From prompt to spec

A prompt carries three kinds of information:

- **Stated:** in the words. Always a check.
- **Implied:** follows from the words plus a standard or plain geometry. M8 implies an ISO 273 diameter. "Fits a 30 mm sensor" implies a U inner gap ≥ 30. Implied information is a check, and the spec records the reasoning in `assumptions`.
- **Free:** not determined by the prompt. Not checked. These are what the model chooses, and later what BO optimises.

**Rule:** if two competent engineers could read the prompt differently, the item is either free or a written assumption. Never pick one reading silently.

Loads and materials are carried in the spec for Stage 4 and are not checked in Stage 1.

### Worked example

> "L-bracket to hang a 5 kg pump off a 40 mm strut, two M8 holes each side, beefed up with a gusset."

| Information                                   | Kind                   | Check                                                                                     |
| --------------------------------------------- | ---------------------- | ----------------------------------------------------------------------------------------- |
| L-bracket with a gusset                       | Stated                 | type `L_gusset`: 2 legs, 1 bend                                                         |
| Square bend                                   | Implied ("L")          | θ = 90° ± ISO 2768-m                                                                   |
| Two holes on each leg                         | Stated                 | hole count: base = 2, upright = 2                                                         |
| M8                                            | Implied (ISO 273)      | each hole diameter is in {8.4, 9.0, 10.0}, within that series' H tolerance                |
| One gusset                                    | Stated                 | gusset count = 1                                                                          |
| 40 mm strut                                   | Implied, an assumption | Bend line across the strut, so W ≤ 40 (the base sits on one strut face without overhang) |
| 5 kg pump                                     | Load                   | carried for Stage 4; not checked                                                          |
| Leg lengths, t, R_i, hole positions, material | Free                   | design rules only                                                                         |

```json
{
  "spec_version": "1.0",
  "convention": "1.0",
  "id": "bkt-001",
  "prompt": "L-bracket to hang a 5 kg pump off a 40 mm strut, two M8 holes each side, beefed up with a gusset.",
  "type": "L_gusset",
  "mounting_leg": "base",
  "legs": [
    {"id": "base",    "holes": {"count": 2, "bolt": "M8"}},
    {"id": "upright", "holes": {"count": 2, "bolt": "M8"}}
  ],
  "bends": [{"legs": ["base", "upright"], "angle": {"nominal": 90}}],
  "width": {"max": 40},
  "gussets": {"count": {"nominal": 1}},
  "assumptions": [
    "M8 holes are clearance holes; any ISO 273 series is accepted",
    "Bend line runs across the strut, so the width sits on one 40 mm face without overhang: W <= 40"
  ],
  "load": {"mass_kg": 5, "on_leg": "upright", "checked": false}
}
```

That gives nine checks: valid solid, frame, type (legs and bends), bend angle, two hole counts, hole diameters, width and gusset count. The score is the fraction that pass.

**The strut assumption is a choice.** The bracket could also sit with its bend line along the strut. Then the base leg must be ≤ 40 and the width is free. Both readings are valid. This benchmark takes "across" because it's the more natural way to hang a load off a strut, and the spec records that choice in `assumptions`. A model that builds the other orientation fails the width check, and the failure analysis should note that its reading was reasonable, not wrong.

**What the assumption does to the design.** Two M8 holes across a 40 mm width need 1.2·d₀ + 2.2·d₀ + 1.2·d₀ = 41.4 mm, so they don't fit. A correct answer puts each leg's holes in a row along the leg, and the hole-to-bend and end-distance rules then need legs of about 60 mm. A matching reference script: W = 40, legs 60, t = 3, R_i = 3, holes centred at u = 20 and 45, and a 3 mm gusset with 30 mm legs, flush with the y = 0 side face.

## 12. Spec format

Each dimensional field takes one of three forms:

- `{"nominal": x}`: tolerance from section 9
- `{"nominal": x, "tol": [lower, upper]}`: an explicit tolerance, as deviations from nominal
- `{"min": a, "max": b}`: a range; either bound may be left out

A field that is absent is free and is not checked.

| Field                                                | Notes                                                                                                                |
| ---------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `spec_version`, `convention`, `id`, `prompt` | Required                                                                                                             |
| `type`                                             | One of the section 4 types                                                                                           |
| `use`                                              | `mounting`, `support`, `cantilever` or `pipe_support`. Selects the Stage 4 load case; not checked in Stage 1 |
| `mounting_leg`                                     | Defaults to `base`                                                                                                 |
| `thickness`, `width`                             | Global, because legs are uniform in v1                                                                               |
| `legs[]`                                           | `id`, `length`, `holes`, `slots`                                                                             |
| `bends[]`                                          | `legs`, `angle` (θ), `inner_radius`                                                                           |
| `gussets`                                          | `count`, `thickness`, `a`, `b`, `positions`                                                                |
| `volume`                                           | Optional range; sanity check and anti-gaming                                                                         |
| `assumptions[]`                                    | Plain text, one entry per implied check or vague-wording range                                                       |
| `load`, `material`                               | Carried for Stages 4–6; not checked in Stage 1                                                                      |

## 13. Checks

| Spec field               | Check id                                                            | How it is measured                                                                                                                                                                                                                                                                                                |
| ------------------------ | ------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| (always)                 | `valid_solid`                                                     | The validity gate                                                                                                                                                                                                                                                                                                 |
| (always)                 | `frame`                                                           | Datums A, B and C found where section 5 puts them                                                                                                                                                                                                                                                                 |
| `type`                 | `topology`                                                        | Number of legs (pairs of parallel planar faces separated by `t`) and number of bends                                                                                                                                                                                                                            |
| `legs[].length`        | `leg_length.<id>`                                                 | Extent along the leg, from the virtual sharp (the intersection of the outer-face planes)                                                                                                                                                                                                                          |
| `width`                | `width`                                                           | Extent in Y                                                                                                                                                                                                                                                                                                       |
| `thickness`            | `thickness`                                                       | Distance between the opposed planar faces of each leg                                                                                                                                                                                                                                                             |
| `bends[].angle`        | `bend_angle.<k>`                                                  | θ = 180° − the angle between the two legs' outer-face normals                                                                                                                                                                                                                                                  |
| `bends[].inner_radius` | `bend_radius.<k>`                                                 | Radius of the concave cylindrical face, with axis parallel to X, at the bend                                                                                                                                                                                                                                      |
| `legs[].holes`         | `hole_count.<id>`, `hole_diameter.<id>`, `hole_position.<id>` | Cylindrical faces grouped by axis, centre and radius. A group counts as a hole only if it covers 360° and is concave. This keeps the bend fillet out of the count.                                                                                                                                               |
| `legs[].slots`         | `slot.<id>`                                                       | Obround through-cut: width, travel, axis                                                                                                                                                                                                                                                                          |
| `gussets`              | `gusset_count`, `gusset_thickness`                              | Intersect the solid with the inside-corner region (beyond `t + R_i` from both legs' outer faces). Each separate solid left is one gusset, and its extent in Y is its thickness. Counting face pairs doesn't work, because a gusset flush with a side face shares that face and leaves only one face of its own. |
| `volume`               | `volume`                                                          | Solid volume                                                                                                                                                                                                                                                                                                      |
| (always)                 | `rule.*`                                                          | Section 10, reported separately                                                                                                                                                                                                                                                                                   |

## 14. Open decisions

- **Frame fallback.** If `frame` fails, should the verifier retry the other 23 axis-aligned orientations and score the rest against the best match? Then one wrong axis wouldn't zero every check after it. Decide after the first baselines.
- **Position zone of ⌀0.5 mm.** Revisit once real model output has been measured.
- **Volume range.** Is it worth an author's time per prompt, or should it be derived from the bounds on the free parameters?
- **v1.1 types.** Should U and Z enter the 50-prompt set? Suggested: at most 10 of the 50, and only after the L-family checks pass their tests.

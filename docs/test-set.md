# Stage 1 test set

50 prompt/spec pairs in `tests/reference/spec-bkt-*.json`. Specs follow [conventions.md](conventions.md).

| Type | Count |
|---|---|
| `flat` | 5 |
| `L` | 14 |
| `L_gusset` | 17 |
| `L_angled` | 6 |
| `U` | 5 |
| `Z` | 3 |

U and Z (v1.1 types) make up 8 of the 50, within the limit of 10 in conventions section 16.

**Provenance.** 39 specs are marked `"provenance": "llm-draft"`: Claude drafted them. Review each one and change it to `"reviewed"`. Rewrite a good share of the prompts in your own words before running baselines, because Claude is one of the models being tested and a test set written in its own style can flatter it. Report the split in the baseline README.

**Buildable.** Every spec was checked against the design rules in conventions section 11: for each leg, at least one hole layout exists that meets edge distance, spacing and bend clearance, and keeps washers clear of the gussets. No prompt is impossible to satisfy.

| ID | Type | Use | Prompt | What it tests |
|---|---|---|---|---|
| bkt-001 | `L_gusset` | mounting | L-bracket to hang a 5 kg pump off a 40 mm strut, two M8 holes each side, beefed up with a gusset. | Strut orientation assumption; holes must go along the legs |
| bkt-002 | `L` | mounting | Can you do me a simple angle bracket 3mm plate, legs roughly 50 mm, 30 wide. One M6 hole on each leg, centred across the width. It's for fixing a junction box to a wall. | Vague leg length (range); centred holes |
| bkt-003 | `L_gusset` | mounting | Need a heavy-duty corner bracket to bolt a motor mounting plate onto a frame. 6 mm steel, 100 mm wide, 80 mm legs, with a gusset near each edge. 4x M10 on the base in a 2x2 pattern and 2x M10 on the upright. | Corner bracket name; 2×2 grid; two symmetric gussets |
| bkt-004 | `flat` | mounting | Flat mending plate to join two 40x40 timber battens end to end. 100 x 40, 3mm galvanised steel, two M6 holes each end. | Mending plate name; joint layout free |
| bkt-005 | `flat` | mounting | Mounting plate for a small PLC. 150mm by 100mm aluminium plate, 4mm thick, M5 holes in each corner, 10mm in from each edge. | Explicit hole positions from edges |
| bkt-006 | `flat` | mounting | need a simple flat bracket about 6 inches long and 1 inch wide, 1/8 in thick, three M5 holes in a line along the length | Inches and fractions; vague length; row of three |
| bkt-007 | `flat` | mounting | Steel flat plate 120 x 80 x 6 with a 2x2 pattern of M10 holes to bolt a bearing block down. | 2×2 grid on a flat plate |
| bkt-008 | `flat` | mounting | Joining plate 200 long x 50 wide x 5 thick, mild steel, slotted at both ends so I can adjust it. M8 slots, 20mm travel along the length, one at each end, centred. | Slots with travel |
| bkt-009 | `L` | support | Small L bracket for a shelf, 40 x 40mm, 20mm wide, 2mm thick, one M4 hole on each leg. | Small part; support use |
| bkt-010 | `L` | mounting | Angle bracket 75 x 75 x 50 wide, 5mm steel, two M10 holes on each leg in a line along the leg. | Row along the leg |
| bkt-011 | `L` | mounting | I need a bracket to mount a relay box to a cabinet wall. L shape, legs about 60 and 40, 1.5mm aluminium, 50 wide. Two M5 on the long leg side by side, one M5 on the short leg in the middle. | Which leg is the base; side by side vs centred |
| bkt-012 | `L` | mounting | 2 x 2 inch angle bracket, 1.5 inch wide, 3/16 inch thick, one M6 hole per leg | All-imperial dimensions |
| bkt-013 | `L` | cantilever | Cantilever bracket to hold a 2kg flow sensor out from a wall. The arm should stick out 100mm, wall leg 60mm, 40 wide, 4mm plate. Two M8 into the wall one above the other, one M6 on the arm near the end to hang the sensor from. | Cantilever: wall leg is the base; vague hole position |
| bkt-014 | `L` | mounting | Angle bracket, no holes on the upright, I'll weld that side. Base has four M6 holes in a 2x2 grid. Legs 80 x 50 (80 is the base), 60 wide, 3mm. | Hole count = 0 on one leg; grid |
| bkt-015 | `L` | mounting | Stainless L bracket for a wet area, 316, 2.5mm, 50x50 legs, 25 wide, single M6 each leg. | Material stated, not checked |
| bkt-016 | `L` | mounting | L bracket with a slot in the base so I can slide it +/-10mm. Base 80, upright 60, 40 wide, 4mm. Base: one M8 slot along the base, 20mm travel, centred. Upright: two M6 holes side by side. | Slot on one leg, holes on the other |
| bkt-017 | `L` | mounting | Heavy angle bracket 150 x 150, 100 wide, 10mm plate, three M12 holes on each leg in a row across the width. | Three large holes across the width (tight fit) |
| bkt-018 | `L` | mounting | can you make me a little angle bracket, something like 1 inch each way, thin, with a hole in each side for a small M4 screw | Very vague: free thickness and width |
| bkt-019 | `L` | pipe_support | Pipe support bracket. L shape, base bolts to the floor with two M10, the upright takes an M8 U-bolt around a 60.3mm OD pipe. Upright 120 tall, base 80, 100 wide, 6mm steel. | Pipe support: implied U-bolt pitch |
| bkt-020 | `L` | mounting | Right angle bracket to fix a 40mm aluminium extrusion to a wall. One M8 into the extrusion slot, one M8 into the wall. 40 x 40 legs, 40 wide, 5mm. | Implied centring from an extrusion slot; tight bend clearance |
| bkt-021 | `L` | mounting | Angle bracket at least 4mm thick, legs 60, width 30, two M6 on each leg along the leg. | Minimum thickness only |
| bkt-022 | `L_gusset` | support | Shelf bracket with a gusset for a 10kg shelf. 200mm along the wall, 150mm under the shelf, 30 wide, 4mm steel. Two M6 screws into the wall, two into the shelf. | Shelf bracket; holes must dodge the gusset |
| bkt-023 | `L_gusset` | mounting | Gusseted angle for a motor plate. 100 x 100 legs, 80 wide, 8mm plate, 8mm gusset in the middle, two M12 each side placed either side of the gusset. | Centred gusset with holes either side |
| bkt-024 | `L_gusset` | mounting | Corner bracket with two gussets. 120 x 120, 150 wide, 6mm, four M10 on each leg in a 2x2 pattern between the gussets. | Two gussets and a grid on each leg |
| bkt-025 | `L_gusset` | cantilever | Cantilever arm with a gusset underneath. Arm 150mm long, wall plate 100 tall, 50 wide, 5mm. Two M8 into the wall along the plate, one M10 at the end of the arm. | Cantilever with gusset |
| bkt-026 | `L_gusset` | mounting | 4 x 4 inch gusset angle, 3 inch wide, 1/4 plate, two M10 holes per leg. | Imperial gusset angle |
| bkt-027 | `L_gusset` | mounting | Aluminium gusset bracket, 6061, 5mm. Legs 70 and 50 (70 on the base), width 60, one gusset at each edge, single M8 in the centre of each leg. | Gusset at each edge; centred holes |
| bkt-028 | `L_gusset` | support | Heavy duty support bracket for a 50kg pump skid. Legs 200 x 200, 120 wide, 10mm plate, two gussets 10mm thick. 4x M12 on the base, 4x M12 on the upright. | Heavy duty: counts only; gusset thickness |
| bkt-029 | `L_gusset` | mounting | Bracket like a normal angle bracket but with a small triangular stiffener in the corner. 50 x 50, 40 wide, 3mm, one M6 on each leg. | Gusset described, not named |
| bkt-030 | `L_gusset` | mounting | Bent steel angle with a gusset. 5mm plate bent with a 10mm inside radius, 90 x 90, 60 wide, two M8 each leg. | Stated inner bend radius |
| bkt-031 | `L_gusset` | mounting | Gusseted bracket to hang a 15kg control panel. 250 x 100 (250 against the wall), 80 wide, 6mm. Slotted holes in the wall leg: two M10 slots, vertical, 25mm travel. | Slots on the wall leg; upright free |
| bkt-032 | `L_gusset` | mounting | Corner brace for a steel frame. Legs 100, 50 wide, 6mm, one gusset, two M10 on each leg, holes no closer than 20mm to any edge. | Stated edge distance |
| bkt-033 | `L_gusset` | mounting | Two-gusset bracket, gussets at least as thick as the plate. 8mm plate, 150 x 100 (base 150), 120 wide, four M12 on the base in two rows, two M12 on the upright. | Gusset thickness minimum; ambiguous rows |
| bkt-034 | `L_gusset` | support | Support bracket with a gusset for a 600mm wide shelf carrying 30kg. 300 x 250, 40 wide, 6mm. Three screws into the wall in a line, two into the shelf. | No screw size: counts only |
| bkt-035 | `L_gusset` | mounting | Weld-on gusset bracket, no holes at all. 60 x 60, 40 wide, 6mm, one gusset. | No holes at all |
| bkt-036 | `L_gusset` | mounting | Gusseted angle, 4mm plate but a 6mm gusset in the middle. 80 x 80, 70 wide, M8 holes, two per leg, keep them clear of the gusset. | Gusset thicker than the plate |
| bkt-037 | `L_angled` | mounting | Angle bracket opened out to 135 degrees. Legs 60, 40 wide, 3mm, one M6 each leg. | Opened-out angle (135°) |
| bkt-038 | `L_angled` | mounting | 45 degree angle bracket, 50mm legs, 30 wide, 4mm, single M6 in each leg. | Ambiguous "45 degree": angle left free |
| bkt-039 | `L_angled` | mounting | Bracket bent to 120 degrees included, for a sloped roof panel. Base 80, sloped leg 60, 50 wide, 5mm. Two M8 on the base across the width, one M8 on the sloped leg. | 120° with a row across the base |
| bkt-040 | `L_angled` | mounting | Acute bracket, legs at 60 degrees to each other, 70 and 70, 30 wide, 3mm, one M5 per leg. | Acute angle (60°) |
| bkt-041 | `L_angled` | mounting | Sensor mount: flat base 60 x 40 with two M5, and a tab bent up to 100 degrees (included), 50 long, with one M4 for the sensor. 2mm aluminium. | Bent-up sensor tab (100°) |
| bkt-042 | `L_angled` | mounting | Angle bracket with the legs at 150 degrees, 100 and 100, 80 wide, 6mm, three M10 on each leg across the width. | Shallow 150° with three holes across |
| bkt-043 | `U` | mounting | U-bracket to clamp around a 30mm wide sensor body. 3mm plate, uprights 40mm, 40mm wide strip. Two M5 in the base to mount it, one M4 through each upright, lined up. | U clamp: inner gap sets base length; coaxial holes |
| bkt-044 | `U` | mounting | Clevis style U bracket, 3mm plate, 50 wide, lugs 50 tall, 30mm gap between the lugs, a 12.5mm hole through both lugs for the pin (lined up), two M8 in the base across the width. | Clevis: explicit pin diameter; coaxial |
| bkt-045 | `U` | mounting | Channel bracket to hold a 50mm square tube. U shape, 50 inside, sides 40 tall, 4mm plate, 60mm long along the tube. An M8 through each side (lined up) to bolt through the tube, two M10 in the bottom. | Channel around a square tube; width along the tube |
| bkt-046 | `U` | mounting | Saddle type U channel, 2mm stainless, inside width 40, legs 30, 20 wide, one M5 in the base, nothing on the legs. | U with no holes on the legs |
| bkt-047 | `U` | mounting | Wall bracket in a U shape to hold a 70mm wide junction box from the sides. The base screws to the wall with two M6, arms 60 long, 2mm aluminium, 50 wide, an M4 through each arm near the tip. | U holding a box: vague arm holes |
| bkt-048 | `Z` | mounting | Z bracket to stand a sensor bracket off a wall by 30mm. Offset 30, both flanges 40 long, 30 wide, 3mm, one M6 in each flange. | Z stand-off: offset = web length |
| bkt-049 | `Z` | mounting | Offset (joggle) bracket with a 50mm step. Flanges 60 each, 50 wide, 5mm, two M8 on each flange side by side. | Joggle name; rows across both flanges |
| bkt-050 | `Z` | mounting | Z-bracket to mount a panel 25mm proud of the frame. 2mm steel, base flange 30 with one M5, top flange 50 with two M5 along it, 25 wide. | Z with different flange lengths |

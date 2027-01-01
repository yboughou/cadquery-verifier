def round_vec(vec):
    round_3 = lambda r: round(r,3)
    vec = tuple(map(round_3, vec.toTuple()))
    return vec

def fix_sign(axis):
    first = next(x for x in axis if x != 0)
    sign = 1 if first > 0 else -1
    return tuple(sign * x + 0.0 for x in axis)   # + 0.0 turns -0.0 into 0

def is_circle(edges):
    if any(e.geomType() != "CIRCLE" for e in edges):
        return False
    first = edges[0]
    return all(
        abs(e.radius() - first.radius()) < 0.001
        and (e.arcCenter() - first.arcCenter()).Length < 0.001
        for e in edges
    )

def group_by_axis(rims):
    groups = []

    for rim in rims:
            c2, n2 = (rim["centre"], rim["normal"])
            
            for i, group in enumerate(groups):
                c1, n1 = (group[0]["centre"], group[0]["normal"]) 
                d = c2 - c1

                if d.cross(n1).Length < 0.001 and n1.cross(n2).Length < 0.001:
                    groups[i].append(rim)
                    break
            else:
                groups.append([rim])
    
    return groups

def save(current, holes):
    if not current or current[0]["kind"] != "entry" or current[-1]["kind"] != "exit":
        return
    start, end = current[0]["centre"], current[-1]["centre"]
    holes.append({
        "diameter": round(2 * min(h["radius"] for h in current), 3),
        "length": round((end - start).Length, 3),
        "axis": fix_sign(round_vec(current[0]["normal"])),
        "centre": round_vec((start + end) / 2),
    })

def is_blocked(shape, a, b, steps=20):
    return any(shape.isInside(a + (b - a) * (k / steps)) for k in range(1, steps))           

def find_holes(shape):
    rims = []

    for face in shape.Faces():
        if face.geomType() != "PLANE":
            continue

        normal = face.normalAt()
        for wire in face.innerWires():
            edges = wire.Edges()
            
            if is_circle(edges):
                rims.append(
                    {
                        "radius": edges[0].radius(),
                        "centre": edges[0].arcCenter(),
                        "normal": normal
                    }
                )
    holes = []
    
    groups = group_by_axis(rims)

    for group in groups:
        axis = group[0]["normal"]
        group.sort(key=lambda r: r["centre"].dot(axis))

        current = []
        
        for r in group:
            r["kind"] = "exit" if r["normal"].dot(axis) > 0 else "entry"

            if current:
                last = current[-1]
                new_hole = last["kind"] == "exit" and r["kind"] == "entry"
                if new_hole or is_blocked(shape, last["centre"], r["centre"]):
                    save(current, holes)      # saves only if it's a through hole
                    current = []              # always empties

            current.append(r)

        save(current, holes)

    return sorted(holes, key=lambda h: (h["centre"], h["axis"]))
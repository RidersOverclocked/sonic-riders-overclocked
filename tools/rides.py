"""Path rides ("Pfadfahrt") for stage archives.

A ride = trigger sphere + path. The path is appended to the stage's object paths
(archive group 0xC9); the game patch (patches_us.RIDE_*) starts the game's own
ActionPathMove_Task when a rider enters the trigger.

ride dict (Riders units): {"trigger": [x, y, z], "radius": r, "points": [[x, y, z], ...],
                          "ups": optional [[x, y, z], ...] per point (loops), "spacing": 6.5}
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import paths  # noqa: E402

OBJECT_PATHS = 0xC9


def arc(a, b, height, n=24):
    """Points from a to b with a parabolic hump of `height` (for tests / jumps)."""
    out = []
    for k in range(n + 1):
        t = k / n
        out.append([a[i] + (b[i] - a[i]) * t + (height * 4 * t * (1 - t) if i == 1 else 0) for i in range(3)])
    return out


RIDE_TRIGGER_MIN = 30.0      # Riders units: half the road width


TRIGGER_AHEAD = 0.6          # sphere centre this many radii ahead of the path start (in driving direction)


def trigger_centre(pts, r, course=None):
    """trigger sphere centre: TRIGGER_AHEAD * r ahead of the first path point, level (user 2026-12-05, Oasis and
    Mystic: the sphere round pts[0] caught riders up to 30 units BEFORE the path start and pulled them to it,
    log Mystic 33 units). Now the capture starts 0.4 r before the start on the line and still reaches
    0.8 r sideways at the start point (Storm test: riders pass up to 22 beside it). Direction: the course line
    at the start (course = route points, Riders units), so the sphere stays on the road where the path starts
    at an angle (Oasis / Storm 28 deg); without course points the first path piece."""
    a = pts[0]
    if course is not None and len(course) > 2:
        i = min(range(len(course)), key=lambda k: sum((course[k][j] - a[j]) ** 2 for j in range(3)))
        p, q = course[max(i - 1, 0)], course[min(i + 1, len(course) - 1)]
        dx, dz = q[0] - p[0], q[2] - p[2]
    else:
        b = next((q for q in pts[1:] if math.hypot(q[0] - a[0], q[2] - a[2]) > 2.0), None)
        if b is None:
            return list(a)
        dx, dz = b[0] - a[0], b[2] - a[2]
    L = math.hypot(dx, dz)
    if L < 1e-6:
        return list(a)
    return [a[0] + dx / L * r * TRIGGER_AHEAD, a[1], a[2] + dz / L * r * TRIGGER_AHEAD]


def from_route(route):
    """Rides drawn in Strecken-Editor.html (route.json, Heroes units) -> ride dicts in Riders units."""
    sc = route.get("scale", 7)
    out = []
    course = [[v / sc for v in q["p"]] for q in route.get("points", ())]
    for rd in route.get("rides", []):
        pts = [[v / sc for v in p] for p in rd["points"]]
        if len(pts) >= 2:
            # trigger as wide as the road (user test 2026-12-03, Storm Temple: the rider passed 20-22 beside
            # the start point, radius 18 missed him, he rode on and fell through)
            r = max(rd.get("radius", 14), RIDE_TRIGGER_MIN)
            r = float(rd["ausloeser_radius"]) if rd.get("ausloeser") and rd.get("ausloeser_radius") else r   # 24.12. Mystic Stammende: kleine Kugel (Riders-Einheiten), nur mit festem ausloeser
            # optional fixed sphere centre (route units), e.g. Rooftop Run 07.12.: on the road before the spring
            tc = [v / sc for v in rd["ausloeser"]] if rd.get("ausloeser") else trigger_centre(pts, r, course)
            out.append({"trigger": tc, "radius": r, "points": pts,
                        "orient": rd.get("orient", "upright"),
                        # 25.12. (user, Mystic: path ride without cranking): route ride "kurbeln": false -> path
                        # head +0x1E "Art" 2 (PlayerPathLeverRotate returns at once: no cranking, no air refill)
                        "kurbeln": rd.get("kurbeln", True)})
    return out


def add_rides(src, dst, rides):
    """Copies stage archive src -> dst with the ride paths appended.
    Returns trigger tuples (x, y, z, radius, path id) for patches_us."""
    groups, comp = paths.load_stage(src)
    g = next((g for g in groups if g["id"] == OBJECT_PATHS), None)
    if g is None:
        # some stages (Splash Canyon) have no object path group: add one, keeping the id order;
        # path 0 = a harmless dummy far below (code reads path 0 without checking the count)
        dummy = [[0.0, -9000.0, 0.0], [0.0, -9000.0, 10.0], [0.0, -9000.0, 20.0], [0.0, -9000.0, 30.0]]
        g = {"id": OBJECT_PATHS, "first": 0, "files": [paths.write_paths([paths.make_path(dummy, 10.0)])]}
        k = next((i + 1 for i, x in enumerate(groups) if x["id"] == OBJECT_PATHS - 1), len(groups))   # after 0xC8
        groups.insert(k, g)
    blob = g["files"][0]
    plist = paths.read_paths(blob)
    import struct
    n0 = struct.unpack_from(">I", blob, 8)[0]
    for p, o in zip(plist, struct.unpack_from(">%dI" % n0, blob, 12)):
        p["sphere"] = list(struct.unpack_from(">4f", blob, o + 0x0C))
    # own rides from path id 8 on (15.12., user: "dann packen wir es da halt mal auf 8"): ActionPathMove_Task takes a
    # fixed camera from CameraOnPathTableForObjPath for ids < 8 (stage 3 ids 3/4, stages 4/12 ids 0-5) -> Mystic
    # (Green Cave base, ride = path 1) had the Green Cave centipede camera. Fillers = copies of path 0 / a dummy below.
    if rides:
        fueller = [[0.0, -9000.0, 0.0], [0.0, -9000.0, 10.0], [0.0, -9000.0, 20.0], [0.0, -9000.0, 30.0]]
        while len(plist) < 8:
            plist.append(paths.make_path(fueller, 10.0))
    triggers = []
    for r in rides:
        pid = len(plist)
        plist.append(paths.make_path(r["points"], r.get("spacing", 6.5), r.get("ups"), r.get("orient", "upright")))
        if r.get("kurbeln", True) is False:
            plist[-1]["tail"] = struct.pack(">H", 2) + bytes(0x10)          # Art 2 = no cranking
        triggers.append((*r["trigger"], r.get("radius", 12.0), pid))
    g["files"][0] = paths.write_paths(plist)
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    paths.save_stage(dst, groups, comp)
    return triggers

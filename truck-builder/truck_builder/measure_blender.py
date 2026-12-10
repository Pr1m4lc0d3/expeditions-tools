# Run by Blender (measure.py): measures a body model by casting rays at it and writes the result
# as JSON. Space: X forward, Y left, Z up, metres, the body's lowest point at Z 0.
import bpy, json, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

spec = json.loads(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8").read())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=spec["body_glb"])
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
verts, faces = [], []
for o in meshes:
    base = len(verts)
    M = o.matrix_world
    verts += [M @ v.co for v in o.data.vertices]
    faces += [[i + base for i in p.vertices] for p in o.data.polygons]
V = np.array([tuple(v) for v in verts])

# generated models face -y with left +x and up z; a recipe can name another front
FRONTS = {"-y": lambda p: (-p[:, 1], p[:, 0]), "+y": lambda p: (p[:, 1], -p[:, 0]),
          "+x": lambda p: (p[:, 0], p[:, 1]), "-x": lambda p: (-p[:, 0], -p[:, 1])}
fx, fy = FRONTS[spec["front"]](V)
raw = np.column_stack((fx, fy, V[:, 2]))
raw_len = float(np.ptp(raw[:, 0]))
scale = spec["length"] / raw_len
P = raw * scale
P[:, 2] -= P[:, 2].min()
P[:, 0] -= (P[:, 0].max() + P[:, 0].min()) / 2 if spec.get("centre", True) else 0
tree = BVHTree.FromPolygons([Vector(p) for p in P], faces)


def ray(o, d):
    h = tree.ray_cast(Vector(o), Vector(d))[0]
    return None if h is None else tuple(h)


x0, x1 = float(P[:, 0].min()), float(P[:, 0].max())
roof = float(P[:, 2].max())

# half width: the side skin, from rays at mid height (the bounding box includes the mirrors)
ys = [h[1] for x in np.linspace(x0 * 0.7, x1 * 0.7, 25) for z in np.linspace(roof * 0.35, roof * 0.6, 7)
      if (h := ray((x, 5, z), (0, -1, 0)))]
half_width = float(np.median(ys))

# lower edge along the side: rays up from below, just inside the side skin. Arches show as the
# two stretches where the edge rises well above the sills.
xs = np.arange(x0, x1, 0.02)
prof = []
for x in xs:
    zs = [h[2] for f in (0.80, 0.86, 0.92) for s in (1, -1) if (h := ray((x, s * f * half_width, -1), (0, 0, 1)))]
    prof.append(float(np.median(zs)) if zs else np.nan)
prof = np.array(prof)
sill = float(np.nanpercentile(prof, 25))
up = (prof > sill + 0.15) | np.isnan(prof)
runs, start = [], None
for i, u in enumerate(np.append(up, False)):
    if u and start is None:
        start = i
    if not u and start is not None:
        runs.append((start, i)); start = None
inner = [r for r in runs if r[0] > 0 and r[1] < len(xs)]
inner.sort(key=lambda r: r[1] - r[0], reverse=True)
arches = sorted(inner[:2], key=lambda r: -xs[r[0]])
out = {"scale": scale, "nose_x": x1, "tail_x": x0, "roof": roof, "half_width": half_width, "sill": sill,
       "arches": [{"x": float((xs[a] + xs[b - 1]) / 2), "from": float(xs[a]), "to": float(xs[b - 1]),
                   "top": float(np.nanmax(prof[a:b]))} for a, b in arches]}

# floor: rays up under the middle of the truck, between the arches
if len(arches) == 2:
    mid0, mid1 = out["arches"][1]["to"], out["arches"][0]["from"]
    zs = [h[2] for x in np.linspace(mid0 + 0.2, mid1 - 0.2, 7) for y in (-0.45, 0.0, 0.45) if (h := ray((x, y, -1), (0, 0, 1)))]
    out["floor"] = float(min(zs)) if zs else None


def components(mask):
    """connected runs of True in a 2D mask, largest first, as lists of (row, col)"""
    seen = np.zeros(mask.shape, bool)
    found = []
    for i, j in zip(*np.nonzero(mask)):
        if seen[i, j]:
            continue
        stack, cells = [(i, j)], []
        seen[i, j] = True
        while stack:
            a, b = stack.pop()
            cells.append((a, b))
            for c, d in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if 0 <= c < mask.shape[0] and 0 <= d < mask.shape[1] and mask[c, d] and not seen[c, d]:
                    seen[c, d] = True
                    stack.append((c, d))
        found.append(cells)
    return sorted(found, key=len, reverse=True)


STEP = 0.02
DEEP = 0.40        # a ray going this far past the skin has gone through an opening
FILLED = 0.6       # an opening fills most of its box; the ring round a rounded cab edge does not


def openings(u, v, cast, skin, deep=DEEP):
    """Holes in a face. cast(u, v) gives the depth of the first hit, or None; skin is the depth
    of the face itself. Returns the grid and each hole as a box."""
    grid = np.full((len(v), len(u)), np.nan)
    for i, b in enumerate(v):
        for j, a in enumerate(u):
            d = cast(a, b)
            if d is not None:
                grid[i, j] = d
    # a miss counts too: a ray through both side windows hits nothing. Misses above the roof or
    # past the ends are outside the truck, so a run touching the grid's edge is not a hole
    hole = (grid > skin + deep) | np.isnan(grid)
    boxes = []
    for cells in components(hole):
        if len(cells) * STEP * STEP < 0.03:
            continue
        rows = [c[0] for c in cells]; cols = [c[1] for c in cells]
        if min(rows) == 0 or min(cols) == 0 or max(rows) == len(v) - 1 or max(cols) == len(u) - 1:
            continue
        if len(cells) / ((max(rows) - min(rows) + 1) * (max(cols) - min(cols) + 1)) < FILLED:
            continue
        boxes.append({"u": [float(u[min(cols)]), float(u[max(cols)])], "v": [float(v[min(rows)]), float(v[max(rows)])],
                      "area": round(len(cells) * STEP * STEP, 3)})
    return grid, boxes


# windscreen: from ahead, depth back from the nose. Upper part of the truck only: a body's
# underside and arches also let rays through.
ygrid = np.arange(-half_width - 0.1, half_width + 0.1, STEP)
zgrid = np.arange(roof * 0.4, roof, STEP)
depth_front = lambda y, z: (lambda h: None if h is None else x1 - h[0])(ray((x1 + 1, y, z), (-1, 0, 0)))
gf, panes = openings(ygrid, zgrid, depth_front, float(np.nanmedian(np.array([depth_front(y, roof * 0.42) or np.nan for y in ygrid[::10]]))))
out["front_openings"] = panes

# the window face: the frame all round the opening. The line through it in the side view is
# where the glass belongs (hand-set glass left a gap on the first truck: its face lies back at
# the foot), so points come from just outside each opening, and x is fitted against z.
if panes:
    foot = min(p["v"][0] for p in panes); head = max(p["v"][1] for p in panes)
    yin = [abs(c) for p in panes for c in p["u"]]
    pts = []
    for p in panes:
        for y in np.arange(p["u"][0] + 0.03, p["u"][1] - 0.03, 0.05):
            for z in (foot - 0.04, foot - 0.07, head + 0.04, head + 0.07):
                if (h := ray((x1 + 1, y, z), (-1, 0, 0))):
                    pts.append((h[0], z))
    pts = np.array(pts)
    b, a = np.polyfit(pts[:, 1], pts[:, 0], 1)                 # x = a + b z
    out["windscreen"] = {"x_at_0": float(a), "dx_dz": float(b), "foot_z": float(foot), "head_z": float(head),
                         "y_in": float(min(yin)), "y_out": float(max(yin))}

# side windows: from the left, depth in from the side skin
xgrid = np.arange(x0, x1, STEP)
depth_side = lambda x, z: (lambda h: None if h is None else half_width - h[1])(ray((x, 5, z), (0, -1, 0)))
gs, sides = openings(xgrid, zgrid, depth_side, 0.0, 0.15)      # seats stand close behind a side window
out["side_openings"] = sides

# cab floor: the lowest surface above the chassis floor, inside the cab. Rays go down through
# every surface they meet: seats and raised footwells stand on it.
if "windscreen" in out and out.get("floor") is not None:
    w = out["windscreen"]
    zs = []
    for dx in np.arange(-1.3, -0.2, 0.1):
        for y in np.arange(-1.1, 1.11, 0.2):
            o = Vector((w["x_at_0"] + w["dx_dz"] * w["foot_z"] + dx, y, w["foot_z"] + 0.3))
            while (h := tree.ray_cast(o, Vector((0, 0, -1)))[0]) is not None:
                if h.z > out["floor"] + 0.05:
                    zs.append(h.z)
                o = h - Vector((0, 0, 0.002))
    # a floor is wide and flat: the 2 cm band holding the most hits, not the lowest stray surface
    if zs:
        zs = np.array(zs)
        edges = np.arange(zs.min(), zs.max() + 0.02, 0.02)
        band = int(np.argmax(np.histogram(zs, edges)[0]))
        out["cab_floor"] = float(np.median(zs[(zs >= edges[band]) & (zs < edges[band + 1])]))
    # the side skin at the cab, for the glass
    ys = [h[1] for x in np.arange(w["x_at_0"] + w["dx_dz"] * w["foot_z"] - 1.0, w["x_at_0"] + w["dx_dz"] * w["foot_z"] - 0.4, 0.1)
          for z in (w["foot_z"] - 0.15, w["head_z"] + 0.1) if (h := ray((x, 5, z), (0, -1, 0)))]
    out["cab_half_width"] = float(np.median(ys)) if ys else None
print("MEASURED " + json.dumps(out))

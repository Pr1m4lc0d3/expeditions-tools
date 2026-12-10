# Run by Blender (build.py): builds the truck's meshes and exports the FBX from a spec file.
# Cab numbers are the Wanderer's, moved by cab_dx, cab_dz and cab_ys to fit each body.
import bpy, bmesh, json, sys
import numpy as np
from mathutils import Vector, Matrix
spec = json.loads(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8").read())
bpy.ops.wm.read_factory_settings(use_empty=True)

def imp(p):
    before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=p)
    o = [o for o in bpy.data.objects if o not in before and o.type == "MESH"][0]
    for x in [x for x in bpy.data.objects if x not in before and x is not o]:
        bpy.data.objects.remove(x)
    o.data.transform(o.matrix_world); o.parent = None; o.matrix_world = Matrix.Identity(4)
    return o

# Everything is placed in export space: X forward, Y left, Z up from the ground
# (engine (x, y, z) = (X, Z, Y)). Tripo space is front -y, left +x, up z, so a
# Tripo point turns into it with (-y, x, z): a rotation, winding kept.
def mat(name):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    return m

def imp_all(p):
    before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=p)
    found = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    for x in [x for x in bpy.data.objects if x not in before and x not in found]:
        bpy.data.objects.remove(x)
    for o in found:
        o.data.transform(o.matrix_world); o.parent = None; o.matrix_world = Matrix.Identity(4)
    return found

own_glass = None
own_top = None
own_carrier = None
own_pieces = {}
PIECE_KEYS = ("fbumper", "rbumper", "fstock", "rstock", "flares", "heal")   # flares: the stock flares as an addon (owner 11-15); heal: rides in the tube fenders (owner 11-16)
if spec["glass_part"]:
    found = imp_all(spec["body_glb"])
    body = next(o for o in found if o.name.startswith("body"))
    # a body split by the generator itself (Tripo Segment, 11-08) brings its hardtop as a piece
    # named "top": that is the removable top as it is, nothing cut out of the body for it
    own_top = next((o for o in found if o.name.startswith("top")), None)
    if own_top is not None and (spec.get("top") or {}).get("clear_header"):
        # the CC0 '57's windshield header came up through the top's paint from |x| 0.36 to 0.58 (up to
        # 8 mm, the raised windshield): the crossing drew a ragged chrome edge (owner 11-13). The top's
        # front is lifted to clear the header by `clear_header`, the lift smoothed across the width and
        # faded out going back. GLB space here: x across, -y forward, z up.
        from mathutils.bvhtree import BVHTree
        CL = spec["top"]["clear_header"]
        tm = own_top.data; tm.calc_loop_triangles()
        tree_t = BVHTree.FromPolygons([v.co.copy() for v in tm.vertices], [tuple(t.vertices) for t in tm.loop_triangles], all_triangles=True)
        TP = np.array([tuple(v.co) for v in tm.vertices]); y0 = TP[:, 1].min()
        BP = np.array([tuple(v.co) for v in body.data.vertices])
        near = BP[(BP[:, 1] > y0) & (BP[:, 1] < y0 + 0.10) & (np.abs(BP[:, 0]) < 0.585)                             # the header, not the vent wings beside the corners
                  & (BP[:, 2] > TP[TP[:, 1] < y0 + 0.10, 2].min() - 0.05)]
        xs = np.arange(-0.80, 0.805, 0.01); need = np.zeros(len(xs))
        for p in near:                                   # the paint over it, found from above
            hit = tree_t.ray_cast(Vector((p[0], p[1], p[2] + 0.5)), Vector((0, 0, -1)), 0.5 + 0.04)
            if hit[0] is None or hit[1].z < 0:
                continue
            d = p[2] + CL - hit[0].z
            if d > 0:
                i = int(round((p[0] - xs[0]) / 0.01)); need[i] = max(need[i], d)
        need = np.maximum(need, need[::-1])              # the same both sides
        k = np.exp(-0.5 * (np.arange(-8, 9) * 0.01 / 0.03) ** 2)
        grow = np.array([need[max(0, i - 4): i + 5].max() for i in range(len(xs))])    # cover each peak, then smooth
        lift = np.convolve(grow, k / k.sum(), mode="same")
        w = np.clip((y0 + 0.16 - TP[:, 1]) / 0.08, 0, 1); w = w * w * (3 - 2 * w)
        TP[:, 2] += np.interp(TP[:, 0], xs, lift) * w
        tm.vertices.foreach_set("co", TP.ravel()); tm.update()
        print(f"TOP HEADER CLEAR: {int((need > 0).sum())} cm of width under, lift max {lift.max() * 1000:.1f} mm", flush=True)
    # the spare carrier, exported as its own piece (export_cc0.py, owner 11-12): an addon when the recipe says so
    own_carrier = next((o for o in found if o.name.startswith("carrier")), None)
    # the bumpers as their own pieces (export_cc0.py, owner 11-13): off-road pair and the factory chrome pair
    own_pieces = {k: o for k in PIECE_KEYS for o in found if o.name.startswith(k)}
    own_glass = next((o for o in found if o.name.startswith("glass")), None) or next(o for o in found if o not in (body, own_top, own_carrier, *own_pieces.values()))
    # a generated body can carry a painted skin over its glass: the windscreen you see is then that
    # skin, opaque. A face goes if a line along its own normal meets the glass within 6 cm.
    # A body with real modelled glass (glass_cut false) keeps every face: the cut there eats the
    # header and dash next to the glass in saw teeth (CC0 '57, owner 11-12)
    from mathutils.bvhtree import BVHTree
if spec["glass_part"] and spec.get("glass_cut", True):
    me = own_glass.data; me.calc_loop_triangles()
    tree = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [tuple(t.vertices) for t in me.loop_triangles], all_triangles=True)
    reach = 0.06 * (max(v.co.y for v in body.data.vertices) - min(v.co.y for v in body.data.vertices)) / spec["body_length"]
    bm = bmesh.new(); bm.from_mesh(body.data); bm.faces.ensure_lookup_table()
    over = [f for f in bm.faces if any(tree.ray_cast(f.calc_center_median(), s * f.normal, reach)[0] is not None for s in (1, -1))]
    bmesh.ops.delete(bm, geom=over, context="FACES")
    bm.to_mesh(body.data); bm.free()
    print("OVER GLASS", len(over), flush=True)
if not spec["glass_part"]:
    body = imp(spec["body_glb"])
body.data.materials.clear(); body.data.materials.append(mat(spec["mat_body"]))

# body: uniform scale only, its lowest edge at EDGE
# the lowest point of the body and its bumper pieces: the bumpers were part of the body until 11-13, and the
# off-road front bumper is the car's lowest point, so taking the body alone would drop the whole car
zmin = min(min(v.co.z for v in o.data.vertices) for o in (body, *own_pieces.values()))
sb = spec["sb"]
for v in body.data.vertices:
    v.co = Vector((-v.co.y * sb, v.co.x * sb, (v.co.z - zmin) * sb + spec["edge"]))
for extra in (own_glass, own_top, own_carrier, *own_pieces.values()):
    if extra:
        for v in extra.data.vertices:
            v.co = Vector((-v.co.y * sb, v.co.x * sb, (v.co.z - zmin) * sb + spec["edge"]))
CDX, CDZ, CYS = spec["cab_dx"], spec["cab_dz"], spec["cab_ys"]
if spec["cut_cab"]:
    # the Tripo cab's own dash and wheel go (owner 11-02: "the interior is really horrible");
    # the shared dash below replaces them. Kept: the windscreen (within 6 cm of its rake),
    # the side walls and the floor (1.18); its seats go too and are rebuilt (dash section)
    bm = bmesh.new(); bm.from_mesh(body.data)
    ws = lambda z: 2.42 - 0.4545 * (z - 1.62)
    def in_cab(c):
        c = Vector((c.x - CDX, c.y / CYS, c.z - CDZ))           # in the reference cab's space
        return abs(c.y) < 1.10 and c.x < ws(c.z) - 0.14 and (   # 14 cm clear of the rake: its windscreen frame and wipers stay
            (1.55 < c.x < 2.34 and 1.19 < c.z < 2.08) or       # dash and wheel
            (0.95 < c.x <= 1.55 and 1.19 < c.z < 2.35))        # its seats: rebuilt below (owner: "see right through the seats")
    # any corner inside: its long slivers have their centres outside (owner's cockpit view)
    gone = [f for f in bm.faces if any(in_cab(v.co) for v in f.verts)]
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(body.data); bm.free()
    print("CAB faces removed", len(gone))

# the body's floor where the rails go: the lowest underside under the middle, found
# by rays cast up from the ground (the clean body's floor is a few big faces, no vertices)
from mathutils.bvhtree import BVHTree
tree = BVHTree.FromPolygons([v.co.copy() for v in body.data.vertices], [p.vertices[:] for p in body.data.polygons])
MID = (spec["hub_f_x"] + spec["hub_r_x"]) / 2
hits = [tree.ray_cast(Vector((MID + x, y, 0.0)), Vector((0, 0, 1)))[0]
        for x in (-0.5, -0.25, 0.0, 0.25, 0.5) for y in (-0.45, 0.0, 0.45)]
floor = min(h.z for h in hits if h is not None)
print("FLOOR", round(floor, 3))
if spec["check_floor"] and abs(floor - spec["floor"]) > 0.005:
    raise SystemExit(f"floor {floor:.3f}: the frames were placed for {spec['floor']}")

# wheel tubs (clash gate 12-06, owner "fix the well corner"): the body's tub wall leans out over the tyre's inner
# shoulder; every vertex of that wall and the floor edge, within each tub's length, goes onto one upright plane
# further in. The tub ceiling stretches in to meet it; nothing else moves.
WW = spec.get("well_wall")
if WW:
    moved = 0
    for v in body.data.vertices:
        c = v.co
        if (WW["heights"][0] < c.z < WW["heights"][1] and WW["inner"] <= abs(c.y) <= WW["outer"]
                and any(x0 <= c.x <= x1 for x0, x1 in WW["x"])):
            c.y = WW["inner"] if c.y > 0 else -WW["inner"]
            moved += 1
    print("WELL WALL moved", moved, "vertices to", WW["inner"])

# ---- steel parts, built in export space ----
def cube(bm, M):
    r = bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=M, verts=r["verts"])

def frame_of(d):
    d = d.normalized()
    a = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
    a = (a - d * a.dot(d)).normalized()
    b = d.cross(a)
    return a, b, d                         # right handed: a x b = d

def beam(bm, p0, p1, w, h):
    # box from p0 to p1; w across (horizontal where it can be), h the other way
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0
    up, side, ax = frame_of(d)             # up, side, along
    M = Matrix.Identity(4)
    for i, col in enumerate((d, up * h, side * w)):    # (d, up, side) right handed: faces out
        for r in range(3):
            M[r][i] = col[r]
    M.translation = (p0 + p1) / 2
    cube(bm, M)

def cyl(bm, p0, p1, r, seg=16):
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0
    a, b, ax = frame_of(d)
    M = Matrix.Identity(4)
    for i, col in enumerate((a, b, ax)):
        for row in range(3):
            M[row][i] = col[row]
    M.translation = (p0 + p1) / 2
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length, matrix=M)

def plan_prism(bm, pts, z0, z1, bevel=0.0):
    """polygon in XY (anticlockwise from above) extruded from z0 to z1, edges rounded"""
    lo = [bm.verts.new((x, y, z0)) for x, y in pts]
    hi = [bm.verts.new((x, y, z1)) for x, y in pts]
    fs = [bm.faces.new(hi), bm.faces.new(lo[::-1])]
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        fs.append(bm.faces.new((lo[i], lo[j], hi[j], hi[i])))
    if bevel:
        bmesh.ops.bevel(bm, geom=list({e for f in fs for e in f.edges}), offset=bevel,
                        segments=2, affect="EDGES", profile=0.5)

def block(bm, lo, hi, bevel=0.0):
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    plan_prism(bm, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, bevel)

CELLS = spec["cells"]
def kit():
    from collections import defaultdict
    return defaultdict(bmesh.new)

def finish(parts, name):
    """one object, one material; each colour's faces on its palette cell"""
    objs = []
    for key, bm in parts.items():
        if not bm.verts:
            bm.free(); continue
        uv = bm.loops.layers.uv.new("UVMap"); c = CELLS[key]
        if key == "worn":
            bm.normal_update()
            # rusted steel is a picture, not one colour: each face is laid across the
            # cell, its long side (across the truck, y) along u, its short side along v
            lo = [min(v.co[i] for v in bm.verts) for i in range(3)]
            hi = [max(v.co[i] for v in bm.verts) for i in range(3)]
            t = lambda p, i: (p[i] - lo[i]) / max(hi[i] - lo[i], 1e-6) - 0.5
            for f in bm.faces:
                n = f.normal
                for l in f.loops:
                    p = l.vert.co
                    if abs(n.y) > max(abs(n.x), abs(n.z)):      # end caps
                        u, v = t(p, 0), t(p, 2)
                    elif abs(n.z) > abs(n.x):                     # top and underside
                        u, v = t(p, 1), t(p, 0)
                    else:                                         # rear and front faces
                        u, v = t(p, 1), t(p, 2)
                    l[uv].uv = (c[0] + u * 0.23, c[1] + v * 0.23)
        else:
            for f in bm.faces:
                for l in f.loops:
                    l[uv].uv = c
        me = bpy.data.meshes.new(f"{name}_{key}"); bm.to_mesh(me); bm.free()
        me.materials.append(mat(spec["mat_steel"]))
        o = bpy.data.objects.new(f"{name}_{key}", me); bpy.context.scene.collection.objects.link(o)
        objs.append(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name; o.data.name = name
    return o

import math
# ---- the owner's chassis, rebuilt clean on its own lines and measurements (frame,
# coil-overs, nerf bars, then its rear axle for both ends, owner 11-02); no Tripo mesh left ----
C = spec["ch_zones"]
CO = spec["coilover"]; CZ, SZ = spec["coil_z"], spec["shock_z"]
F = kit()

# the rusty body's rear doors (owner 11-02: "no proper door jamb"): rubber seals laid on its
# back face round the same double doors the restored body has, a centre seam, hinges and a
# drip cap. Each point is found on the face by a ray from behind, so the seals follow it.
if spec["rear_door_seals"]:
    (dy, dz0, dz1) = spec["rear_door"]
    def on_back(y, z, out=0.003):
        hit = tree.ray_cast(Vector((-3.5, y, z)), Vector((1, 0, 0)))[0]
        return Vector((hit.x - out, y, z)) if hit else None
    def seal(pts, w=0.007, h=0.005):              # thin, like the restored body's 12 mm gaps (owner: 16 mm read heavy)
        ps = [p for p in (on_back(y, z) for y, z in pts) if p is not None]
        for p0, p1 in zip(ps[:-1], ps[1:]):
            vertical = abs(p1.z - p0.z) > abs(p1.y - p0.y)
            beam(F["rubber"], p0, p1, *((w, h) if vertical else (h, w)))
    lin = lambda a, b, n: [tuple(a[i] + (b[i] - a[i]) * t for i in range(2)) for t in np.linspace(0, 1, n)]
    for (a, b) in (((-dy, dz0), (dy, dz0)), ((dy, dz0), (dy, dz1)), ((dy, dz1), (-dy, dz1)), ((-dy, dz1), (-dy, dz0)), ((0, dz0), (0, dz1))):
        seal(lin(a, b, 24))
    for s in (1, -1):
        for z in (1.05, 1.65, 2.25):
            p = on_back(s * (dy - 0.04), z, 0.0)
            if p:
                block(F["steel"], (p.x - 0.03, s * (dy - 0.08) if s > 0 else -dy, z - 0.06), (p.x + 0.004, dy if s > 0 else -(dy - 0.08), z + 0.06), 0.003)
    p = on_back(0, dz1 + 0.05, 0.0)
    if p:
        block(F["steel"], (p.x - 0.035, -dy - 0.05, dz1 + 0.04), (p.x + 0.004, dy + 0.05, dz1 + 0.055), 0.003)
    # the restored body's handles (build_alpine_clean_body); the Tripo body's handle recess
    # at the foot of the seam stays open (owner 11-03 disliked the plate over it) with a
    # chrome T-handle and lock barrel on each door, set on the recess floor
    face = on_back(0.30, 1.50, 0.0)
    if face:
        fx = face.x
        for s in (1, -1):
            y0, y1 = sorted((s * 0.04, s * 0.08))
            block(F["steel"], (fx - 0.035, y0, 1.40), (fx + 0.004, y1, 1.62), 0.003)
            y0, y1 = sorted((s * 0.03, s * 0.09))
            block(F["steel"], (fx - 0.025, y0, 1.36), (fx + 0.004, y1, 1.39), 0.002)
        for s in (1, -1):
            fl = on_back(s * 0.12, 1.13, 0.0)
            if fl is None:
                continue
            rx = fl.x
            y0, y1 = sorted((s * 0.08, s * 0.16))
            block(F["steel"], (rx - 0.006, y0, 1.07), (rx + 0.004, y1, 1.19), 0.002)        # escutcheon
            cyl(F["chrome"], (rx - 0.006, s * 0.12, 1.16), (rx - 0.012, s * 0.12, 1.16), 0.011, 12)   # lock barrel
            cyl(F["chrome"], (rx - 0.006, s * 0.12, 1.11), (rx - 0.030, s * 0.12, 1.11), 0.008, 10)   # stem
            beam(F["chrome"], (rx - 0.034, s * 0.07, 1.11), (rx - 0.034, s * 0.17, 1.11), 0.014, 0.012)   # T bar
RT = spec["rail_top"]; RD = spec["rail_depth"]; ry0, ry1 = spec["rail_y"]
def rail_top(x):
    return float(np.interp(x, [p[0] for p in RT], [p[1] for p in RT]))
def xz_prism(bm, pts, y0, y1, bevel=0.0):
    """polygon in XZ extruded along Y from y0 to y1, edges rounded"""
    a = [bm.verts.new((x, y0, z)) for x, z in pts]
    b = [bm.verts.new((x, y1, z)) for x, z in pts]
    fs = [bm.faces.new(a), bm.faces.new(b[::-1])]
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        fs.append(bm.faces.new((a[i], a[j], b[j], b[i])))
    bmesh.ops.recalc_face_normals(bm, faces=fs)
    if bevel:
        bmesh.ops.bevel(bm, geom=list({e for f in fs for e in f.edges}), offset=bevel,
                        segments=2, affect="EDGES", profile=0.5)
top = [(x, z) for x, z in RT]
side = top + [(x, z - RD) for x, z in reversed(RT)]
for s in (1, -1):
    y0, y1 = sorted((s * ry0, s * ry1))
    xz_prism(F["steel"], side, y0, y1, 0.008)
    for x in np.arange(RT[0][0] + 0.15, RT[-1][0] - 0.32, 0.30):   # bolt heads down the outer face
        z = rail_top(x) - RD / 2
        cyl(F["chrome"], (x, s * ry1, z), (x, s * (ry1 + 0.008), z), 0.011, 8)
for s in (1, -1):                                   # bumper mounting plates on the front horns
    xe = RT[-1][0]
    block(F["steel"], (xe - 0.012, s * 0.4725 - 0.07, rail_top(xe) - RD - 0.03), (xe, s * 0.4725 + 0.07, rail_top(xe) + 0.02), 0.003)
for x, z0, z1 in spec["cross"]:
    block(F["steel"], (x - 0.04, -ry0, z0), (x + 0.04, ry0, z1), 0.008)
# link hangers: two plates under the rail either side of each link's eye, and the pin through them
for L in spec["links"]:
    x, y, z = L["top"]
    for e in (-0.042, 0.042):
        block(F["steel"], (x - 0.05, z + e - 0.006, y - 0.05), (x + 0.05, z + e + 0.006, rail_top(x) - RD + 0.01), 0.003)
    cyl(F["chrome"], (x, z - 0.055, y), (x, z + 0.055, y), 0.012, 10)
# coil towers: a box out from each rail over its coil and shock, with a gusset
for a in CO.values():
    xs = sorted((a["coil"][0], a["shock"][0]))
    for s in (1, -1):
        y0, y1 = sorted((s * ry1, s * 0.72))
        block(F["steel"], (xs[0] - 0.07, y0, CZ[1] + 0.025), (xs[1] + 0.06, y1, rail_top(xs[0]) + 0.03), 0.008)
        g0, g1 = sorted((s * ry1, s * 0.70))
        xz_prism(F["steel"], [(xs[0] - 0.02, CZ[1] + 0.03), (xs[1] + 0.01, CZ[1] + 0.03),
                              ((xs[0] + xs[1]) / 2, rail_top(xs[0]) - RD)], *sorted((s * 0.49, s * 0.51)), 0.0)
# rubber body mounts where the frame dips under the floor
for x in C["mounts"]:
    for s in (1, -1):
        topz = rail_top(x)
        if floor - topz > 0.012:
            block(F["rubber"], (x - 0.05, s * 0.4725 - 0.045, topz - 0.005), (x + 0.05, s * 0.4725 + 0.045, floor - 0.012), 0.008)
            block(F["steel"], (x - 0.07, s * 0.4725 - 0.06, floor - 0.012), (x + 0.07, s * 0.4725 + 0.06, floor), 0.003)
# nerf bars (owner 11-13): a step tube bolted straight to the rocker plate, its ends and a middle
# leg turned in to the plate; nothing reaches the frame (it is to be replaced). Built with the
# plates below, once their face is known
N = spec["nerf"]; out, nz, nr = N["out"], N["z"], N["r"]
def tube_path(bm, path, s, r):
    """a bent tube through the points (export space, y for the + side), mirrored to side s"""
    pts = []
    for i in range(len(path) - 1):                  # rounded corners: Catmull-Rom through the points
        p0 = Vector(path[max(i - 1, 0)]); p1 = Vector(path[i]); p2 = Vector(path[i + 1]); p3 = Vector(path[min(i + 2, len(path) - 1)])
        straight = (p2 - p1).normalized().dot((p3 - p0).normalized()) > 0.999
        for t in ((0.0,) if straight else np.linspace(0, 1, 5, endpoint=False)):   # a straight run is one piece
            t2, t3 = t * t, t * t * t
            q = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
            pts.append(Vector((q.x, s * q.y, q.z)))
    pts.append(Vector((path[-1][0], s * path[-1][1], path[-1][2])))
    for p0, p1 in zip(pts[:-1], pts[1:]):
        d = (p1 - p0) * 0.06
        cyl(bm, p0 - d, p1 + d, r, 12)
    for p in pts[1:-1]:                              # the frame mesh has a 65,534-vertex cap: small joints
        bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=5, radius=r, matrix=Matrix.Translation(p))
# transfer case on its own crossmember; the front shaft leaves its nose, the rear one
# (the owner's, on the links) enters its back
ax, ay, az = spec["shaft_a"]                        # engine (x, y up, z left)
for y in (-0.10, 0.10):                             # straps up to the crossmember
    block(F["steel"], (ax - 0.08, y - 0.015, ay + 0.10), (ax - 0.02, y + 0.015, ay + 0.16), 0.003)
C = kit()                                           # its own kit: the transfer case mesh
block(C["steel"], (spec["shaft_ra"][0] + 0.04, az - 0.13, ay - 0.08), (ax - 0.04, az + 0.13, ay + 0.11), 0.02)
cyl(C["steel"], (ax - 0.04, az, ay), (ax, az, ay), 0.055)
rx_, ry_, rz_ = spec["shaft_ra"]
cyl(C["steel"], (rx_, rz_, ry_), (rx_ + 0.04, rz_, ry_), 0.055)    # rear output
case_part = finish(C, "case")

# bumpers: full width, steel, edges rounded
def shackle(parts, x, y, z, d):
    """a D shackle on a tab, its bow pointing along d (+1 forward, -1 back)"""
    block(parts["steel"], (min(x, x + d * 0.07), y - 0.012, z - 0.045), (max(x, x + d * 0.07), y + 0.012, z + 0.045), 0.004)
    xp = x + d * 0.045
    cyl(parts["chrome"], (xp, y - 0.05, z), (xp, y + 0.05, z), 0.013, 10)
    pts = [(xp + d * 0.05 * math.cos(a), y + 0.045 * math.sin(a), z) for a in np.linspace(-math.pi / 2, math.pi / 2, 9)]
    for p0, p1 in zip(pts[:-1], pts[1:]):
        beam(parts["shackle"], p0, p1, 0.02, 0.02)

# front bumper: none of our own; the truck takes the stock Tatra 805 and Yar 87 bumpers (stock_bumpers)
B = F if spec["build_rear_bumper"] else kit()        # a body with its own bumper builds this to nowhere
b0, b1, z0, z1, hw = spec["bumper_r"]
# the rusty truck's bumper is as old as its body (owner 11-02: "too clean")
plan_prism(B["worn" if spec["bumper_worn"] else "steel"],[(b1 + 0.04, -hw), (b0, -hw), (b0, hw), (b1 + 0.04, hw), (b1, hw - 0.08), (b1, -hw + 0.08)], z0, z1, 0.018)   # shallow chamfer: the ends stay outside the body (x -2.465)
block(B["tread"], (b1 + 0.01, -0.50, z1), (b0 - 0.02, 0.50, z1 + 0.012), 0.004)     # the step
block(B["steel"], (b1 - 0.12, -0.05, z0 + 0.04), (b1 + 0.02, 0.05, z0 + 0.14), 0.006)          # hitch receiver
cyl(B["chrome"], (b1 - 0.08, -0.07, z0 + 0.09), (b1 - 0.08, 0.07, z0 + 0.09), 0.012, 10)
ty, tz = spec["tail"]
for s in (1, -1):
    shackle(B, b1, s * 0.62, z0 + 0.12, -1)
    if spec["tail_lamps"]:                          # red over amber in a black housing
        y0, y1 = sorted((s * (ty - 0.23), s * (ty + 0.13)))
        block(B["rubber"], (b1 - 0.012, y0, tz - 0.16), (b1 + 0.02, y1, tz + 0.06), 0.004)
        y0, y1 = sorted((s * (ty - 0.21), s * (ty - 0.13)))
        block(B["lens"], (b1 - 0.018, y0, tz - 0.14), (b1, y1, tz + 0.04), 0.003)         # reversing lamp
        block(B["red"], (b1 - 0.018, s * ty - 0.11, tz - 0.04), (b1, s * ty + 0.11, tz + 0.04), 0.003)
        block(B["amber"], (b1 - 0.018, s * ty - 0.11, tz - 0.14), (b1, s * ty + 0.11, tz - 0.06), 0.003)
    for y in (0.30, 0.74):
        for z in (z0 + 0.05, z1 - 0.05):
            cyl(B["chrome"], (b1 - 0.01, s * y, z), (b1, s * y, z), 0.014, 8)
# clean coil-overs. Coil: a wound wire on a seat on the axle, up to a seat under the tower.
def coil(parts, x, y, z0, z1, r=0.044, wire=0.011, turns=7.5, steps=20):
    n = int(turns * steps)
    pts = [Vector((x + r * math.cos(2 * math.pi * i / steps), y + r * math.sin(2 * math.pi * i / steps),
                   z0 + wire + (z1 - z0 - 2 * wire) * i / n)) for i in range(n + 1)]
    for p0, p1 in zip(pts[:-1], pts[1:]):
        d = (p1 - p0) * 0.08                        # a touch of overlap, no seams at the joins
        cyl(parts["shackle"], p0 - d, p1 + d, wire, 8)
# The axle drops 0.325 at full droop and the coil is 0.345 long, so it telescopes: an outer
# coil hangs from the tower (an IK piston's body, CoilXX) and an inner one stands on the axle
# seat (its slider, CoilXXb), running up into the tower; 7 cm still overlap at full droop.
axle_kits = {"axle_f": kit(), "axle_r": kit()}
coil_parts = {}
for a, key in (("F", "axle_f"), ("R", "axle_r")):
    x, y = CO[a]["coil"]
    for side, s in (("L", 1), ("R", -1)):
        A = axle_kits[key]
        cyl(A["steel"], (x, s * y, CZ[0] - 0.03), (x, s * y, CZ[0]), 0.062, 24)        # lower seat
        cyl(F["steel"], (x, s * y, CZ[1]), (x, s * y, CZ[1] + 0.025), 0.062, 24)       # upper seat
        n = f"Coil{a}{side}"
        T = kit(); coil(T, x, s * y, CZ[0] + 0.005, CZ[1], r=0.050, turns=7.5)
        coil_parts[n] = finish(T, n)
# Shock: body and top eye on the frame, rod and bottom eye on the axle; the rod runs well
# up inside the body so the piston never shows a gap at full droop
shock_parts = {}
for a in ("F", "R"):
    x, y = CO[a]["shock"]
    for side, s in (("L", 1), ("R", -1)):
        n = f"Shock{a}{side}"
        T = kit()
        cyl(T["rubber"], (x, s * y, SZ[1] - 0.03), (x, s * y, SZ[0] + 0.035), 0.031, 16)
        cyl(T["steel"], (x, s * y, SZ[0] + 0.035), (x, s * y, SZ[0] + 0.055), 0.034, 16)  # body cap
        cyl(T["steel"], (x - 0.03, s * y, SZ[1]), (x + 0.03, s * y, SZ[1]), 0.022, 12)   # top eye
        cyl(T["rubber"], (x - 0.032, s * y, SZ[1]), (x + 0.032, s * y, SZ[1]), 0.012, 8)
        shock_parts[n] = finish(T, n)
        R = kit()
        cyl(R["chrome"], (x, s * y, SZ[0] + 0.02), (x, s * y, SZ[1] + 0.035), 0.012, 12)   # up into the tower
        cyl(R["steel"], (x, s * y, SZ[0] + 0.015), (x, s * y, SZ[0] + 0.035), 0.02, 12)
        cyl(R["steel"], (x - 0.03, s * y, SZ[0]), (x + 0.03, s * y, SZ[0]), 0.022, 12)   # bottom eye
        cyl(R["rubber"], (x - 0.032, s * y, SZ[0]), (x + 0.032, s * y, SZ[0]), 0.012, 8)
        shock_parts[n + "b"] = finish(R, n + "b")
def cone(bm, p0, p1, r0, r1, seg=20):
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0
    a, b, ax = frame_of(d)
    M = Matrix.Identity(4)
    for i, col in enumerate((a, b, ax)):
        for row in range(3):
            M[row][i] = col[row]
    M.translation = (p0 + p1) / 2
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r0, radius2=r1, depth=d.length, matrix=M)

# Drive shafts and links, each a tube hinged at the chassis end and a rod sliding in it from the
# axle end. The tube's overlap must survive full droop: the shaft stretches about 12 cm, a link 13.
ex = lambda p: Vector((p[0], p[2], p[1]))            # engine (x, y up, z left) to export space
def ujoint(parts, p, u):
    # a cross and the yoke's ears, on the shaft's line at p
    side = Vector((0, 1, 0)); up = u.cross(side).normalized()
    cyl(parts["chrome"], p - side * 0.042, p + side * 0.042, 0.013, 10)
    cyl(parts["chrome"], p - up * 0.042, p + up * 0.042, 0.013, 10)
    bmesh.ops.create_uvsphere(parts["steel"], u_segments=12, v_segments=6, radius=0.024, matrix=Matrix.Translation(p))
link_parts = {}
for S in spec["shafts"]:
    A, B = ex(S["top"]), ex(S["bot"]); u = (B - A).normalized()
    T = kit()
    ujoint(T, A, u)
    cone(T["steel"], A + u * 0.03, A + u * 0.08, 0.018, 0.04, 16)
    cyl(T["steel"], A + u * 0.08, A + u * 0.45, 0.04, 18)            # the tube
    cyl(T["chrome"], A + u * 0.43, A + u * 0.46, 0.047, 18)          # slip yoke's dust collar
    link_parts[S["name"]] = finish(T, S["name"])
    R = kit()
    ujoint(R, B, u)
    cone(R["steel"], B - u * 0.03, B - u * 0.07, 0.018, 0.03, 16)
    cyl(R["chrome"], B - u * 0.07, B - u * 0.56, 0.028, 16)          # splined stub, up inside the tube
    link_parts[S["name"] + "b"] = finish(R, S["name"] + "b")
for L in spec["links"]:
    A, B = ex(L["top"]), ex(L["bot"]); u = (B - A).normalized(); across = Vector((0, 1, 0))
    T = kit()
    cyl(T["steel"], A - across * 0.03, A + across * 0.03, 0.04, 16)  # eye
    cyl(T["rubber"], A - across * 0.033, A + across * 0.033, 0.022, 12)
    cyl(T["steel"], A + u * 0.03, A + u * 0.55, 0.03, 14)            # the tube
    cyl(T["steel"], A + u * 0.52, A + u * 0.56, 0.036, 14)           # its collar
    link_parts[L["name"]] = finish(T, L["name"])
    R = kit()
    cyl(R["steel"], B - across * 0.03, B + across * 0.03, 0.04, 16)
    cyl(R["rubber"], B - across * 0.033, B + across * 0.033, 0.022, 12)
    cyl(R["steel"], B - u * 0.03, B - u * 0.72, 0.021, 12)           # the rod, up inside the tube
    link_parts[L["name"] + "b"] = finish(R, L["name"] + "b")

# Axles: the owner's rear axle, rebuilt clean, used at both ends; the front one turned
# round so both pinions face the transfer case. Banjo housing on round tubes, domed cover,
# pinion nose and yoke (the drive shafts end on it), drums and hub caps, coil pedestals,
# shock tabs, link brackets; the front one adds steering knuckles, arms and a tie rod.
def clean_axle(A, xa, d, front, a):
    H = spec["hub_y"]; st = A["steel"]
    AW = spec["track"] - 1.05                                                # axle ends follow the track
    cyl(st, (xa, -0.80 - AW, H), (xa, 0.80 + AW, H), 0.058, 20)                       # tubes
    for s in (1, -1):
        cyl(st, (xa, s * 0.25, H), (xa, s * 0.20, H), 0.075, 20)             # tube collars at the banjo
        cyl(st, (xa, s * (0.74 + AW), H), (xa, s * (0.77 + AW), H), 0.078, 20)             # end flanges
        cyl(st, (xa, s * (0.77 + AW), H), (xa, s * (0.89 + AW), H), 0.16, 28)              # brake drum
        cyl(A["chrome"], (xa, s * (0.89 + AW), H), (xa, s * (0.93 + AW), H), 0.085, 20)    # hub cap
        x, y = CO[a]["coil"]                                                 # coil pedestal under the seat
        block(st, (x - 0.06, s * y - 0.06, H + 0.03), (x + 0.06, s * y + 0.06, CZ[0] - 0.03), 0.005)
        x, y = CO[a]["shock"]                                                # shock tabs either side of the eye
        for e in (-0.04, 0.04):
            block(st, (x - 0.035, s * y + e - 0.006, H), (x + 0.035, s * y + e + 0.006, SZ[0] + 0.03), 0.003)
        for e in (-0.05, 0.05):                                              # lower link brackets
            block(st, (xa + d * 0.02 - 0.05, s * spec["link_z"] + e - 0.006, H - 0.14), (xa + d * 0.02 + 0.05, s * spec["link_z"] + e + 0.006, H), 0.003)
    cyl(st, (xa - 0.09, 0, H), (xa + 0.09, 0, H), 0.17, 28)                  # banjo
    bmesh.ops.create_uvsphere(st, u_segments=24, v_segments=12, radius=1.0,
        matrix=Matrix.Translation((xa - d * 0.09, 0, H)) @ Matrix.Diagonal((0.07, 0.15, 0.15, 1)))
    cyl(st, (xa - d * 0.085, 0, H), (xa - d * 0.105, 0, H), 0.165, 28)       # cover flange
    cone(st, (xa + d * 0.09, 0, H), (xa + d * 0.30, 0, H), 0.11, 0.065)      # pinion nose
    cyl(st, (xa + d * 0.30, 0, H), (xa + d * 0.325, 0, H), 0.075, 16)        # yoke flange
    if front:
        xr = xa + 0.18
        for s in (1, -1):
            bmesh.ops.create_uvsphere(st, u_segments=20, v_segments=10, radius=0.10,
                                      matrix=Matrix.Translation((xa, s * (0.72 + AW), H)))       # knuckle
            cyl(st, (xa, s * (0.72 + AW), H + 0.07), (xa, s * (0.72 + AW), H + 0.14), 0.045, 16)        # kingpin caps
            cyl(st, (xa, s * (0.72 + AW), H - 0.14), (xa, s * (0.72 + AW), H - 0.07), 0.045, 16)
            beam(st, (xa, s * (0.72 + AW), H - 0.05), (xr, s * (0.66 + AW), H - 0.05), 0.04, 0.035)     # steering arm
        cyl(st, (xr, -0.68 - AW, H - 0.05), (xr, 0.68 + AW, H - 0.05), 0.025, 12)                    # tie rod

parts = {}
for a, key, xa, d, front in (("F", "axle_f", spec["hub_f_x"], -1, True), ("R", "axle_r", spec["hub_r_x"], 1, False)):
    clean_axle(axle_kits[key], xa, d, front, a)
    parts[key] = finish(axle_kits[key], key)

# ---- the cab's dash, both trucks (owner 11-02: "the dash needs details"). Left-hand drive:
# the driver sits at y +0.60 (Driver Pos), the wheel at the SteeringBone (1.62, 0.60, 1.90).
# Sloped dash with a padded lip, a gauge hood with speedo and tach, a centre stack (radio,
# climate knobs, switches), vents, a glovebox, the column and a three-spoke wheel, and the
# gear and transfer levers between the seats. Its own mesh: the frame's is near the
# converter's 65534-vertex limit.
D = kit()
xz_prism(D["dash"], [(2.26, 1.20), (2.26, 1.72), (2.00, 1.80),   # front kept 2.26: 2.36 showed through the rusty cowl
                     (1.93, 1.775), (1.93, 1.66),
                     (2.02, 1.56), (2.02, 1.20)], -1.12, 1.12, 0.012)
xz_prism(D["dash"], [(2.06, 1.78), (1.90, 1.865), (1.875, 1.80), (1.935, 1.70)], 0.30, 0.90, 0.01)   # gauge hood
def gauge(y, z, r, x=1.934, ticks=9, needle=-35):
    cyl(D["chrome"], (x + 0.004, y, z), (x - 0.004, y, z), r + 0.008, 24)
    cyl(D["gauge"], (x + 0.002, y, z), (x - 0.006, y, z), r, 24)
    for k in range(ticks):                          # tick marks round 270 degrees
        a = math.radians(225 - 270 * k / (ticks - 1))
        c = Vector((x - 0.0065, y + 0.82 * r * math.cos(a), z + 0.82 * r * math.sin(a)))
        block(D["white"], (c.x - 0.001, c.y - 0.003, c.z - 0.003), (c.x + 0.001, c.y + 0.003, c.z + 0.003))
    a = math.radians(needle)
    beam(D["needle"], (x - 0.007, y, z), (x - 0.007, y + 0.72 * r * math.cos(a), z + 0.72 * r * math.sin(a)), 0.004, 0.002)
    cyl(D["chrome"], (x - 0.006, y, z), (x - 0.009, y, z), 0.008, 10)
gauge(0.48, 1.735, 0.052, needle=150)               # speedo
gauge(0.72, 1.735, 0.052, needle=110)               # tach
gauge(0.35, 1.725, 0.026, ticks=5, needle=60)       # fuel
gauge(0.85, 1.725, 0.026, ticks=5, needle=80)       # temperature
# centre stack: radio, climate knobs, a row of toggle switches
block(D["dash"], (1.975, -0.17, 1.28), (2.03, 0.17, 1.66), 0.008)
block(D["gauge"], (1.968, -0.11, 1.555), (1.976, 0.11, 1.615), 0.003)          # radio
block(D["needle"], (1.966, -0.05, 1.59), (1.968, 0.03, 1.60))                     # its dial window
for y in (-0.085, 0.085):
    cyl(D["chrome"], (1.968, y, 1.572), (1.955, y, 1.572), 0.011, 12)
for y in (-0.09, 0.0, 0.09):                        # climate
    cyl(D["gauge"], (1.975, y, 1.47), (1.966, y, 1.47), 0.024, 18)
    cyl(D["chrome"], (1.966, y, 1.47), (1.952, y, 1.47), 0.014, 12)
for k in range(6):                                  # switches
    y = -0.125 + 0.05 * k
    block(D["gauge"], (1.970, y - 0.012, 1.36), (1.975, y + 0.012, 1.40), 0.002)
    cyl(D["chrome"], (1.970, y, 1.38), (1.950, y, 1.388), 0.004, 8)
    block(D["white"], (1.973, y - 0.008, 1.405), (1.975, y + 0.008, 1.41))
# vents in the lip, the glovebox on the passenger side
for y in (-1.00, -0.13, 0.13, 1.00):
    block(D["gauge"], (1.926, y - 0.06, 1.685), (1.932, y + 0.06, 1.745), 0.003)
    for k in range(4):
        z = 1.695 + 0.013 * k
        block(D["dash"], (1.924, y - 0.055, z), (1.928, y + 0.055, z + 0.005))
for a, b in (((-0.88, 1.672), (-0.32, 1.672)), ((-0.32, 1.672), (-0.32, 1.765)), ((-0.32, 1.765), (-0.88, 1.765)), ((-0.88, 1.765), (-0.88, 1.672))):
    beam(D["gauge"], (1.927, a[0], a[1]), (1.927, b[0], b[1]), *((0.004, 0.004)))
block(D["chrome"], (1.922, -0.63, 1.735), (1.928, -0.57, 1.75), 0.002)          # latch
# column and wheel; the wheel faces the driver, its axis up the column
W = Vector((1.62, 0.60, 1.90)); n = Vector((-0.81, 0.0, 0.59)).normalized()
u = Vector((0, 1, 0)); v = n.cross(u).normalized()
cyl(D["dash"], W - n * 0.03, W - n * 0.47, 0.03, 14)
cone(D["dash"], W - n * 0.42, W - n * 0.52, 0.045, 0.07, 16)                     # column shroud at the dash
cyl(D["dash"], W - n * 0.04, W + n * 0.015, 0.055, 20)                           # hub
cyl(D["gauge"], W + n * 0.015, W + n * 0.025, 0.045, 20)                         # horn pad
rim = [W + 0.20 * (math.cos(t) * u + math.sin(t) * v) for t in np.linspace(0, 2 * math.pi, 33)]
for p0, p1 in zip(rim[:-1], rim[1:]):
    d = (p1 - p0) * 0.1
    cyl(D["gauge"], p0 - d, p1 + d, 0.016, 10)
for t in (0.0, math.pi, math.pi / 2):               # three spokes: left, right, down (v points down the rim)
    e = math.cos(t) * u + math.sin(t) * v
    beam(D["dash"], W + e * 0.05, W + e * 0.19 - n * 0.01, 0.035, 0.012)
block(D["rubber"], (0.95, -1.12, 1.18), (2.26, 1.12, 1.215), 0.004)     # floor mat, the whole cab floor
if spec["cut_cab"]:                                 # the cab's seats, in place of the model's own
    for s in (1, -1):
        y = s * 0.60
        block(D["seat"], (1.12, y - 0.25, 1.20), (1.50, y + 0.25, 1.38), 0.03)          # base
        block(D["seat"], (1.10, y - 0.26, 1.38), (1.56, y + 0.26, 1.50), 0.035)         # cushion
        beam(D["seat"], (1.08, y, 1.50), (0.99, y, 2.12), 0.50, 0.13)                    # back
        block(D["seat"], (0.97, y - 0.15, 2.12), (1.07, y + 0.15, 2.30), 0.03)          # head rest
    block(D["seat"], (1.05, -0.25, 1.20), (1.50, 0.25, 1.42), 0.03)                     # middle seat
    block(D["dash"], (0.86, -1.10, 1.18), (0.89, 1.10, 2.44), 0.005)                    # cab back wall
# gear lever and transfer lever between the seats, in rubber boots
for (x, y, h, k) in ((1.50, 0.16, 0.34, 0.022), (1.44, 0.06, 0.26, 0.017)):
    cone(D["rubber"], (x, y, 1.20), (x, y, 1.27), 0.055, 0.025, 14)
    cyl(D["chrome"], (x, y, 1.26), (x - 0.04, y, 1.20 + h), 0.008, 8)
    bmesh.ops.create_uvsphere(D["gauge"], u_segments=12, v_segments=6, radius=k,
                              matrix=Matrix.Translation((x - 0.04, y, 1.20 + h + k * 0.6)))

frame = finish(F, "frame")
dash = finish(D, "dash")
if not spec["build_dash"]:                          # the body has its own interior
    bpy.data.objects.remove(dash)
    dash = None
if dash and (CDX or CDZ or CYS != 1.0):             # the reference cab, moved to fit this body
    dash.data.transform(Matrix.Translation((CDX, 0, CDZ)) @ Matrix.Diagonal((1, CYS, 1, 1)))
# window glass, both trucks: two windscreen panes on the cab's rake and the cab side windows,
# 2 cm inside the outer skin (build_alpine_clean_body.py's openings), alpha-blended
gb = bmesh.new()
def pane(pts2, origin, u, v, n, d0, d1):
    o, u, v, n = Vector(origin), Vector(u), Vector(v), Vector(n)
    a = [gb.verts.new(o + u * p + v * q + n * d0) for p, q in pts2]
    b = [gb.verts.new(o + u * p + v * q + n * d1) for p, q in pts2]
    gb.faces.new(a); gb.faces.new(b[::-1])
    for i in range(len(pts2)):
        j = (i + 1) % len(pts2)
        gb.faces.new((a[i], a[j], b[j], b[i]))
def rrect(u0, v0, u1, v1, r, seg=4):
    pts = []
    for cu, cv, a0 in ((u1 - r, v0 + r, -90), (u1 - r, v1 - r, 0), (u0 + r, v1 - r, 90), (u0 + r, v0 + r, 180)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append((cu + r * math.cos(a), cv + r * math.sin(a)))
    return pts
P0, P1 = Vector((2.42, 0, 1.62)), Vector((2.02, 0, 2.50))
t = (P1 - P0).normalized(); nrm = Vector((t.z, 0, -t.x)); L = (P1 - P0).length
v0, v1, g0, g1, side_x = 0.13, L + 0.04, -0.026, -0.018, 1.92          # to the opening's top (owner 11-03)
if spec["rusty_glass"]:
    # that rake is the restored body's. The rusty body's window face (frame, post and side edges
    # alike, ray-measured 11-04) lies 11 cm behind it at the foot and 1 cm at the head, so glass on
    # it leaned out of the cab and left a slot beside the sunken post (owner 11-04: "a gap").
    # Laid on the real face, just behind the frame, 3 cm under the opening's foot and 5 past its head
    P0, P1 = P0 + nrm * -0.110, P0 + t + nrm * -0.010
    t = (P1 - P0).normalized(); nrm = Vector((t.z, 0, -t.x))
    v0, v1, g0, g1, side_x = 0.20, 0.97, -0.018, -0.010, 2.02          # side openings reach x 2.00
G = spec["glass_fit"]
if own_glass:
    pass                                            # the body's own glass, below
elif G:                                               # on the measured window face and openings
    P0, P1 = Vector((G["foot"][0], 0, G["foot"][1])), Vector((G["head"][0], 0, G["head"][1]))
    t = (P1 - P0).normalized(); nrm = Vector((t.z, 0, -t.x))
    v0, v1 = G["v"]; g0, g1 = -0.018, -0.010
    a, b = G["y"]
    for y0, y1 in ((a, b), (-b, -a)):
        pane(rrect(y0, v0, y1, v1, 0.06), P0, (0, 1, 0), t, nrm, g0, g1)
    for s in (1, -1):
        for u0, w0, u1, w1 in G["side"]:
            pane(rrect(u0, w0, u1, w1, 0.04), (0, s * G["side_y"], 0), (1, 0, 0), (0, 0, 1), (0, s, 0), -0.026, -0.018)
else:
    for y0, y1 in ((0.03, 1.09), (-1.09, -0.03)):
        pane(rrect(y0, v0, y1, v1, 0.06), P0, (0, 1, 0), t, nrm, g0, g1)
    for s in (1, -1):
        pane(rrect(1.13, 1.77, side_x, 2.39, 0.06), (0, s * 1.25, 0), (1, 0, 0), (0, 0, 1), (0, s, 0), -0.026, -0.018)
bmesh.ops.recalc_face_normals(gb, faces=gb.faces)
gme = bpy.data.meshes.new("glass"); gb.to_mesh(gme); gb.free()
gme.materials.append(mat(spec["mat_glass"]))
guv = gme.uv_layers.new(name="UVMap")
for l in guv.data:
    l.uv = (0.5, 0.5)
glass = bpy.data.objects.new("glass", gme); bpy.context.scene.collection.objects.link(glass)
if own_glass:
    bpy.data.objects.remove(glass)
    glass = own_glass
    glass.data.materials.clear(); glass.data.materials.append(mat(spec["mat_glass"]))
    for l in ([] if spec.get("glass_keep_uv") else glass.data.uv_layers[0].data):
        l.uv = (0.5, 0.5)
    if spec.get("glass_outside"):
        # outer faces dark, inner faces clear: a pane is a thin slab, so a face is outer when it looks away from the
        # cab's middle. Panes at the nose or tail (lamp covers) stay clear.
        cs = [glass.matrix_world @ v.co for v in glass.data.vertices]
        nm = glass.matrix_world.to_3x3()
        lo, hi = [min(c[i] for c in cs) for i in range(3)], [max(c[i] for c in cs) for i in range(3)]
        long_ax = max(range(3), key=lambda i: hi[i] - lo[i])
        mid = (Vector(lo) + Vector(hi)) / 2; mid.z = lo[2]
        uvs, dark = glass.data.uv_layers[0].data, 0
        for p in glass.data.polygons:
            c = glass.matrix_world @ p.center
            out = (nm @ p.normal).dot(c - mid) > 0 and abs(c[long_ax]) < 2.7
            dark += out
            for li in p.loop_indices:
                uvs[li].uv = (0.75 if out else 0.25, 0.5)
        print("GLASS OUTSIDE faces", dark, "of", len(glass.data.polygons), flush=True)
# The driveline: axles and everything joining them to the frame, one mesh weighted to bones, as
# stock trucks are. A shaft, link or coil runs from the chassis bone at its top to
# the axle bone at its bottom, the weight changing along it, so it stays straight and on both
# mounts wherever the axle goes. A shock is a body on the chassis and a rod on the axle.
skinned = []
def weigh(o, rule):
    groups = {}
    for v in o.data.vertices:
        for bone, w in rule(o.matrix_world @ v.co):
            if w > 0:
                if bone not in groups:
                    groups[bone] = o.vertex_groups.new(name=bone)
                groups[bone].add([v.index], w, "REPLACE")
    skinned.append(o)
def along(top, bot, bone):
    A, B = ex(top), ex(bot); L = (B - A).length; u = (B - A) / L
    def rule(co):
        t = min(1.0, max(0.0, (co - A).dot(u) / L))
        return ((bone, t), ("ChassisBone_cdt", 1 - t))
    return rule
rigid = lambda bone: lambda co: ((bone, 1.0),)
weigh(parts["axle_f"], rigid("BoneFF")); weigh(parts["axle_r"], rigid("BoneRR"))
for S in spec["struts"]:
    n, bone = S["name"], "BoneFF" if S["axle"] == "F" else "BoneRR"
    if n.startswith("Shock"):
        weigh(shock_parts[n], rigid("ChassisBone_cdt")); weigh(shock_parts[n + "b"], rigid(bone))
    elif n.startswith("Coil"):
        weigh(coil_parts[n], along(S["top"], S["bot"], bone))
    else:
        weigh(link_parts[n], along(S["top"], S["bot"], bone)); weigh(link_parts[n + "b"], along(S["top"], S["bot"], bone))
bpy.ops.object.select_all(action="DESELECT")
for o in skinned:
    o.select_set(True)
bpy.context.view_layer.objects.active = skinned[0]
bpy.ops.object.join()
driveline = skinned[0]
driveline_rear = None            # chassis "split_rear" (Canyon Raider 12-08): the rear axle's rigid parts as a second skinned mesh
# a bought chassis in place of the built one (recipe "chassis", owner 11-13: the GAZ-69's, prepared by
# Custom Items\Espolon Chassis\work\gaz_prep.py in this space). The built frame, case and driveline are
# emptied and the chassis's parts go in by their "kind": frame and case stay on the chassis; each axle
# is rigid on its bone; springs and shocks run from the axle seat (axle bone) out to their eyes (chassis
# bone); shafts run from the transfer case (chassis) to their axle. Its own material and UVs are kept.
if spec.get("corner_bones") and not spec.get("chassis"):
    raise SystemExit("independent: the built driveline is two solid axles; an independent truck needs a chassis with corner kinds")
if spec.get("chassis"):
    CH = spec["chassis"]
    with bpy.data.libraries.load(CH["blend"]) as (src, dst):
        dst.objects = src.objects
    got = [o for o in dst.objects if o and o.type == "MESH"]
    # parts the recipe leaves out by object name (OREV 11-28 owner: no battery pack model, it came up through
    # the cab floor; the engine ghost shows the drive)
    got = [o for o in got if o.name not in CH.get("drop", [])]
    cm = mat(spec["mat_chassis"])
    case_x = CH.get("case_x", 0.1)
    CB = spec.get("corner_bones") or {}
    def along_pts(a, b, bone):
        """as along(), on export-space points: weight 0 (chassis) at a rising to 1 (the wheel's bone) at b. Under
        the wheel bone's travel a straight arm stays straight (it shears), a spring or strut shortens evenly"""
        A, B = Vector(a), Vector(b); L = (B - A).length; u = (B - A) / L
        def rule(co):
            t = min(1.0, max(0.0, (co - A).dot(u) / L))
            return ((bone, t), ("ChassisBone_cdt", 1 - t))
        return rule
    hub = {"BoneFF": spec["hub_f_x"], "BoneRR": spec["hub_r_x"]}
    def spring_rule(bone):
        hx = hub[bone]
        return lambda co: ((bone, 1 - min(1.0, max(0.0, (abs(co.x - hx) - 0.08) / 0.40))),
                           ("ChassisBone_cdt", min(1.0, max(0.0, (abs(co.x - hx) - 0.08) / 0.40))))
    def shaft_rule(co):
        bone = "BoneFF" if co.x > case_x else "BoneRR"
        t = min(1.0, max(0.0, (co.x - case_x) / (hub[bone] - case_x)))
        return ((bone, t), ("ChassisBone_cdt", 1 - t))
    for keep in (frame, driveline, case_part):          # the built ones go; their objects and slots stay
        bm_ = bmesh.new(); bm_.to_mesh(keep.data); bm_.free()
    stat, case_o, skin, skin_r = [], [], [], []
    for o in got:
        bpy.context.scene.collection.objects.link(o)
        o.data.materials.clear(); o.data.materials.append(cm)
        uvs = list(o.data.uv_layers)                  # one map, named as the built pieces' so a join keeps it
        if uvs:
            uvs[0].name = "UVMap"
            for l in uvs[1:]: o.data.uv_layers.remove(l)
        k = o.get("kind", "frame")
        if k == "frame": stat.append(o)
        elif k == "case": case_o.append(o)
        else:
            if k == "corner_rigid":                  # independent: rides one wheel's bone (knuckle); a front one
                SB = spec.get("steer_bones") or {}    # rides that wheel's knuckle bone, which the game steers
                steer = o["corner"] in SB and o.get("steer", True)
                rule = rigid(SB[o["corner"]] if steer else CB[o["corner"]])
            elif k == "corner_along":                # independent: chassis at "a" -> that wheel at "b" (arms, struts)
                SB = spec.get("steer_bones") or {}    # a steered corner: EVERY part's wheel end rides the knuckle
                bone = SB[o["corner"]] if o["corner"] in SB else CB[o["corner"]]   # bone (11-22 owner: "nothing is
                # connected": arms on the axle bone stayed put while the knuckle turned off their ball joints)
                rule = along_pts(o["a"], o["b"], bone)
            elif k == "front_axle": rule = rigid("BoneFF")
            elif k == "rear_axle": rule = rigid("BoneRR")
            elif k == "along":                       # solid axle: chassis at "a" -> axle bone at "b", by position ALONG
                rule = along_pts(o["a"], o["b"], o["bone"])   # the part (Canyon Raider 11-29: spring_rule weighs by x
                # distance from the hub, so a near-vertical shock beside the axle moved as one block, off both mounts)
            elif k == "front_spring": rule = spring_rule("BoneFF")
            elif k == "rear_spring": rule = spring_rule("BoneRR")
            else: rule = shaft_rule
            skinned.clear(); weigh(o, rule)
            (skin_r if k == "rear_axle" and CH.get("split_rear") else skin).append(o)
    def join_into(target, objs):
        if not objs:
            return
        bpy.ops.object.select_all(action="DESELECT")
        for o in objs: o.select_set(True)
        target.select_set(True); bpy.context.view_layer.objects.active = target
        bpy.ops.object.join()
    join_into(frame, stat); join_into(case_part, case_o); join_into(driveline, skin)
    if skin_r:                                   # 65,534 faces per mesh: front axle + links + shafts in one, the rear axle in its own
        driveline_rear = skin_r[0]; join_into(driveline_rear, skin_r[1:])
        print("CHASSIS driveline_rear", len(driveline_rear.data.polygons), flush=True)
    print("CHASSIS", {"frame": len(frame.data.polygons), "case": len(case_part.data.polygons),
                      "driveline": len(driveline.data.polygons)}, flush=True)
pieces = {"body": body, "frame": frame, "glass": glass, "case": case_part}
# a modelled cab interior (recipe "interior"), already in truck space: one piece, its own material
if spec.get("interior"):
    io = imp_all(spec["interior"]["glb"])
    bpy.ops.object.select_all(action="DESELECT")
    for o in io: o.select_set(True)
    bpy.context.view_layer.objects.active = io[0]
    if len(io) > 1: bpy.ops.object.join()
    io = io[0]; io.name = io.data.name = "interior"
    io.data.materials.clear(); io.data.materials.append(mat(spec["mat_interior"]))
    for uvl in list(io.data.uv_layers)[1:]: io.data.uv_layers.remove(uvl)
    pieces["interior"] = io
    print("INTERIOR faces", len(io.data.polygons), flush=True)
# a generated glass piece can carry solid things, such as the inside mirror: drawn as glass they
# read as a ghost, so they come out into the steel frame piece, which already has a place in the tree. The box is ((x0, x1), (y0, y1), (z0, z1)).
if spec.get("glass_solid"):
    B = spec["glass_solid"]
    gm = bmesh.new(); gm.from_mesh(glass.data); gm.faces.ensure_lookup_table()
    solid = [f for f in gm.faces if all(B[i][0] < f.calc_center_median()[i] < B[i][1] for i in range(3))]
    keep_b = gm.copy(); keep_b.faces.ensure_lookup_table()
    idx = {f.index for f in solid}
    bmesh.ops.delete(keep_b, geom=[f for f in keep_b.faces if f.index not in idx], context="FACES")
    bmesh.ops.delete(gm, geom=solid, context="FACES")
    gm.to_mesh(glass.data); gm.free()
    sme = bpy.data.meshes.new("glass_solid"); keep_b.to_mesh(sme); keep_b.free()
    slot = next(i for i, m in enumerate(frame.data.materials) if m.name == mat(spec["mat_steel"]).name)
    for poly in sme.polygons:
        poly.material_index = slot
    fb = bmesh.new(); fb.from_mesh(frame.data); fb.from_mesh(sme); fb.to_mesh(frame.data); fb.free()
    bpy.data.meshes.remove(sme)
    print("GLASS SOLID faces", len(solid), flush=True)
# rear-view mirror glass: out of "glass" into its own mesh per mirror, the MeshFrame a <Mirror> draws its view on.
# one flat face toward the driver, on the opaque body material (see below)
for M_ in spec.get("mirrors") or []:
    B = M_["box"]
    gm = bmesh.new(); gm.from_mesh(glass.data); gm.faces.ensure_lookup_table()
    inside = lambda f: all(B[i][0] < f.calc_center_median()[i] < B[i][1] for i in range(3))
    took = [f for f in gm.faces if inside(f)]
    if not took:
        raise SystemExit(f"mirror {M_['frame']}: no glass faces in its box")
    mb = gm.copy(); mb.faces.ensure_lookup_table()
    bmesh.ops.delete(mb, geom=[f for f in mb.faces if not inside(f)], context="FACES")
    bmesh.ops.delete(gm, geom=took, context="FACES")
    gm.to_mesh(glass.data); gm.free()
    # only the flat face toward the driver stays (OREV 11-27 20:36: the whole alpha-glass slab drew BLACK in game;
    # every stock mirror frame -- Tatra 805, Don 71, Loadstar, Khan 39, Yar 87 -- is a small flat piece on the truck's
    # OPAQUE body material, UVs a small patch of its atlas: the game draws the mirror view itself)
    cd = Vector(M_.get("clip_blender", (-1, 0, 0)))
    bmesh.ops.delete(mb, geom=[f for f in mb.faces if f.normal.dot(cd) < 0.9], context="FACES")
    bmesh.ops.delete(mb, geom=[v for v in mb.verts if not v.link_faces], context="VERTS")
    if not mb.faces:
        raise SystemExit(f"mirror {M_['frame']}: no glass face toward the driver")
    ys = [v.co.y for v in mb.verts]; zs = [v.co.z for v in mb.verts]
    uvl = mb.loops.layers.uv.active or mb.loops.layers.uv.new("UVMap")
    for f in mb.faces:
        for l in f.loops:
            l[uvl].uv = M_["uv"]
    mme = bpy.data.meshes.new(M_["frame"]); mb.to_mesh(mme); mb.free()
    mme.materials.append(mat(spec["mat_body"]))
    mo = bpy.data.objects.new(M_["frame"], mme); bpy.context.scene.collection.objects.link(mo)
    pieces[M_["frame"]] = mo
    print("MIRROR", M_["frame"], "faces", len(mme.polygons), "y", round(min(ys), 3), round(max(ys), 3), "z", round(min(zs), 3), round(max(zs), 3), flush=True)
def add(bm, V, Fc, smooth=True):
    """new built geometry is smooth shaded: flat facets on glass and tube read as blocks in
    the game's reflections (owner 11-07: windscreen "way too pixelated")"""
    vs = [bm.verts.new(Vector(tuple(v))) for v in V]
    for f in Fc:
        bm.faces.new([vs[i] for i in f]).smooth = smooth
def to_frame(bm_, cell):
    """new steel parts join the frame piece, on one palette cell"""
    uv = bm_.loops.layers.uv.new("UVMap")
    for f in bm_.faces:
        for l in f.loops:
            l[uv].uv = CELLS[cell]
    me = bpy.data.meshes.new("to_frame"); bm_.to_mesh(me); bm_.free()
    slot = next(i for i, m in enumerate(frame.data.materials) if m.name == mat(spec["mat_steel"]).name)
    for poly in me.polygons:
        poly.material_index = slot
    fb = bmesh.new(); fb.from_mesh(frame.data); fb.from_mesh(me); fb.to_mesh(frame.data); fb.free()
    bpy.data.meshes.remove(me)
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# the roll cage, one clean tube (cage.py); the generated one is dropped from the body below
cage_obj = None
rocker_obj = None
if spec.get("cage"):
    import cage
    K = spec["cage"]
    cb = bmesh.new()
    if "tubes" in K:                                  # designed: bends with their own radius, foot plates
        add(cb, *cage.build_tubes(K["tubes"], K["r"], K.get("plates", ())))
    else:
        add(cb, *cage.build(K["side"], K["cross"], K["front_leg"], K["r"], K["bend"], K.get("bars", ())))
    if K.get("addon"):                                # its own addon (owner 11-13): the truck comes without it
        cuv = cb.loops.layers.uv.new("UVMap")
        for f in cb.faces:
            for l in f.loops:
                l[cuv].uv = CELLS[K["cell"]]
        cme = bpy.data.meshes.new("cage_01"); cb.to_mesh(cme); cb.free()
        cme.materials.append(mat(spec["mat_steel"]))
        cage_obj = bpy.data.objects.new("cage_01", cme)
        print("CAGE faces (addon)", len(cme.polygons), flush=True)
    else:
        to_frame(cb, K["cell"])
# clean glazing (glazing.py): the windscreen and wing windows are built fresh from their measured
# edges, and what the generator fused there (glass, frames, painted skin) leaves the body
if spec.get("windshield"):
    import glazing
    from mathutils.kdtree import KDTree
    W = spec["windshield"]
    S = glazing.windscreen(W["bottom"], W["top"], W["bow"], n=W["grid"][0], m=W["grid"][1])
    gbm = bmesh.new()
    add(gbm, *glazing.slab(S, W["glass_thick"]))
    cbm = bmesh.new()
    add(cbm, *glazing.windscreen_moulding(S, *W["moulding"], header=W.get("header")))
    L = W["wing"]
    (gV, gF), (cV, cF) = glazing.side_light(L["front_bot"], L["front_top"], L["rear_top"], L["rear_bot"],
                                            *L["frame"], *L["post"], thick=W["glass_thick"])
    for V, Fc, bm_ in ((gV, gF, gbm), (cV, cF, cbm)):
        add(bm_, V, Fc); add(bm_, *glazing.mirrored(V, Fc))
    # the old glass goes entirely (its rear-view mirror is already out, in the frame piece)
    gbm.to_mesh(glass.data); gbm.free()
    gl = glass.data.uv_layers[0] if glass.data.uv_layers else glass.data.uv_layers.new(name="UVMap")
    for l in gl.data:
        l.uv = (0.5, 0.5)
    to_frame(cbm, "chrome")
    # body faces the new pieces replace: on the windscreen above its foot (the cowl under the
    # moulding stays), and inside each wing window's frame above the belt
    fine = glazing.windscreen(W["bottom"], W["top"], W["bow"], n=160, m=40)
    kd = KDTree(fine.shape[0] * fine.shape[1])
    for r in range(fine.shape[0]):
        for c in range(fine.shape[1]):
            kd.insert(Vector(fine[r, c]), r * fine.shape[1] + c)
    kd.balance()
    Q = np.array([L["front_bot"], L["front_top"], L["rear_top"], L["rear_bot"]], float)
    qn = np.cross(Q[2] - Q[0], Q[1] - Q[3]); qn /= np.linalg.norm(qn)
    def in_wing(c):
        p = np.array([c.x, abs(c.y), c.z])
        if abs((p - Q.mean(0)) @ qn) > W["clear"] or p[2] < Q[3][2] + 0.015:
            return False
        e = W["clear"] * 0.5          # inside the quad (seen side on), with a margin round it
        xs = lambda z, a, b: a[0] + (b[0] - a[0]) * (z - a[2]) / (b[2] - a[2])
        return xs(p[2], Q[3], Q[2]) - e < p[0] < xs(p[2], Q[0], Q[1]) + e and p[2] < max(Q[1][2], Q[2][2]) + e
    def glazing_cut(f):
        """'wing': inside a wing window, always rebuilt; 'screen': by the windscreen, rebuilt
        unless it belongs to a removable top; 'lip': above its top edge, the top's own front lip
        (owner 11-07: "a significant amount of the roof missing")"""
        c = f.calc_center_median()
        if in_wing(c):
            return "wing"
        _, i, d = kd.find(c)
        r, k = divmod(i, fine.shape[1])
        # the generator's own header and pillars stand up to 8 cm past the glass edge (11-07):
        # beyond the top and side edges the new moulding replaces them; the cowl under the foot stays
        edge = r == fine.shape[0] - 1 or (r >= 1 and k in (0, fine.shape[1] - 1))
        if r == fine.shape[0] - 1 and d < W["clear_edge"] and c.z > fine[r, k, 2] + 0.005:
            return "lip"             # above the glass: the top's front lip, fused into the header skin (11-07)
        return "screen" if (d < W["clear"] and r >= 1) or (edge and d < W["clear_edge"]) else None
    if not spec.get("top"):                      # with a top, the roof split decides (below)
        bm = bmesh.new(); bm.from_mesh(body.data)
        gone = [f for f in bm.faces if glazing_cut(f)]
        bmesh.ops.delete(bm, geom=gone, context="FACES")
        bm.to_mesh(body.data); bm.free()
        print("GLAZING body faces replaced", len(gone), flush=True)
else:
    glazing_cut = lambda f: None
# rocker plates (owner 11-12): black sheet along the bottom of the body between the arches,
# following the skin's own curve, with a lip turned under
if spec.get("rocker"):
    RK = spec["rocker"]; rx0, rx1 = RK["x"]; rz0, rz1 = RK["z"]
    bv = np.array([tuple(body.matrix_world @ v.co) for v in body.data.vertices])
    # one straight, level plate just outside the widest skin in its band: following the skin made
    # it step in and out (the doors' lower skin sits ~10 cm inside the fenders', owner render 11-12)
    lo_x, hi_x = min(rx0, rx1), max(rx0, rx1)
    q = bv[(bv[:, 0] > lo_x) & (bv[:, 0] < hi_x) & (bv[:, 2] > rz0) & (bv[:, 2] < rz1)]
    yo = np.abs(q[:, 1]).max() + 0.006
    rb = bmesh.new()
    def slab(x0, x1, y0, y1, z0, z1):                # create_cube: faces wound outward
        bmesh.ops.create_cube(rb, size=1.0, matrix=Matrix.LocRotScale(
            Vector(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)), None, Vector((x1 - x0, y1 - y0, z1 - z0))))
    lip, t, step = RK.get("lip", 0.06), 0.005, 0.01
    # the plate runs from flare to flare (owner 11-13: a gap showed at both ends). The flares stand
    # proud of the plate, so past each flare's lowest point the plate's end follows the flare's lower
    # edge and tucks in behind it, never down into the wheel opening
    fl = bv[(np.abs(bv[:, 1]) > yo + 0.02) & (bv[:, 2] < rz1 + 0.3)]
    def flare_z(x):
        c = fl[np.abs(fl[:, 0] - x) < step / 2 + 0.004]
        return c[:, 2].min() if len(c) else None
    def end(direction):
        """(x of the flare's lowest point, [(x, bottom z)] beyond it) going out one way"""
        xs = np.arange(hi_x if direction > 0 else lo_x, (1.4 if direction > 0 else -1.4), direction * step)
        zs = [(x, flare_z(x)) for x in xs]
        hit = [(x, z) for x, z in zs if z is not None and z < rz1]
        if not hit:
            return xs[0], []
        xlow = min(hit, key=lambda p: p[1])[0]
        tail = []
        for x, z in zs:
            if direction * (x - xlow) <= 0:
                continue
            if z is None:
                break
            zb = max(rz0, z - 0.005)
            if zb >= rz1 - 0.01:
                break
            tail.append((x, zb))
        return xlow, tail
    xr, tail_r = end(-1)
    xf, tail_f = end(1)
    cols = [(x, rz0) for x, _ in reversed(tail_r)] + [(xr, rz0), (xf, rz0)] + tail_f     # the full run needs no columns
    cols.sort()
    for s in (1, -1):
        vo, vi = [], []
        for x, zb in cols:                           # outer and inner sheet, bottom then top
            vo.append((rb.verts.new((x, s * (yo + t), zb)), rb.verts.new((x, s * (yo + t), rz1))))
            vi.append((rb.verts.new((x, s * yo, zb)), rb.verts.new((x, s * yo, rz1))))
        for a, b in zip(range(len(cols) - 1), range(1, len(cols))):
            rb.faces.new((vo[a][0], vo[b][0], vo[b][1], vo[a][1]))
            rb.faces.new((vi[a][1], vi[b][1], vi[b][0], vi[a][0]))
            rb.faces.new((vo[a][1], vo[b][1], vi[b][1], vi[a][1]))
            rb.faces.new((vi[a][0], vi[b][0], vo[b][0], vo[a][0]))
        for k in (0, -1):
            rb.faces.new((vo[k][0], vo[k][1], vi[k][1], vi[k][0]))
        slab(xr, xf, *sorted((s * (yo - lip), s * (yo + t))), rz0 - t, rz0)     # the lip turned under
        if spec["build_nerf"]:                       # the step tube, on the plate
            zl = rz0 + 0.035
            a, b = xr + 0.10, xf - 0.10
            tube_path(rb, [(a, yo, zl), (a + 0.05, out - 0.035, nz + 0.012), (a + 0.15, out, nz), (b - 0.15, out, nz),
                           (b - 0.05, out - 0.035, nz + 0.012), (b, yo, zl)], s, nr)
            m = (a + b) / 2
            tube_path(rb, [(m, out, nz), (m, (out + yo) / 2, (nz + zl) / 2 - 0.004), (m, yo, zl)], s, nr * 0.85)
            for x in (a, m, b):                      # round weld flanges on the plate's face
                cyl(rb, (x, s * (yo + t), zl), (x, s * (yo + t + 0.006), zl), nr * 1.6, 16)
    bmesh.ops.recalc_face_normals(rb, faces=rb.faces)                           # closed solids: wound outward
    if RK.get("addon"):                              # its own addon (owner 11-13): the stock car has bare sills
        ruv = rb.loops.layers.uv.new("UVMap")
        for f in rb.faces:
            for l in f.loops:
                l[ruv].uv = CELLS[RK.get("cell", "steel")]
        rme = bpy.data.meshes.new("rocker_01"); rb.to_mesh(rme); rb.free()
        rme.materials.append(mat(spec["mat_steel"]))
        rocker_obj = bpy.data.objects.new("rocker_01", rme)
    else:
        to_frame(rb, RK.get("cell", "steel"))
    print(f"ROCKER plates x {cols[0][0]:.2f}..{cols[-1][0]:.2f} (flare lows {xr:.2f}, {xf:.2f}) y {yo:.3f}", flush=True)
if dash:
    pieces["dash"] = dash
# a removable top comes off the body into its own mesh, for its own addon
roof_obj = None
if spec.get("top") and own_top is not None:
    rme = own_top.data; rme.name = "roof_01"
    rme.materials.clear()
    for m in body.data.materials:                    # a new mesh has no slots: without these the game draws nothing
        rme.materials.append(m)
    bpy.data.objects.remove(own_top)                 # its mesh goes on as the addon's, not into the truck
    roof_obj = bpy.data.objects.new("roof_01", rme)
    print("TOP faces (generator's own piece)", len(rme.polygons), flush=True)
elif spec.get("top"):
    T = spec["top"]
    from mathutils.kdtree import KDTree
    bm = bmesh.new(); bm.from_mesh(body.data); bm.faces.ensure_lookup_table()
    # the top's base: the body is split on a level line there first, so what lies under it (the
    # body's own chrome strip along the deck, owner 11-07) stays on the car with a straight edge
    B_ = T.get("base")
    if B_:
        near = [f for f in bm.faces if f.calc_center_median().x < B_["x_max"]
                and abs(f.calc_center_median().z - B_["z"]) < 0.06]
        geom = list({v for f in near for v in f.verts}) + list({e for f in near for e in f.edges}) + near
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, B_["z"]), plane_no=(0, 0, 1))
        bm.faces.ensure_lookup_table()
    # the paint, for new painted pieces: the body texture's colour where paint_at lies
    paint_uv = None
    if T.get("paint_at"):
        uvl = bm.loops.layers.uv.active
        pa = Vector(T["paint_at"])
        f0 = min(bm.faces, key=lambda f: (f.calc_center_median() - pa).length)
        paint_uv = tuple(sum((l[uvl].uv for l in f0.loops), Vector((0, 0))) / len(f0.loops))
    # The bake merged the generated parts into one skin, so a box cut by height took bits of
    # the window frames and left roof skin on the windscreen (owner 11-07). Instead each face
    # takes the part of the nearest measured part points (fwd, left, up, part), and the roof
    # is exactly its own parts.
    pts = np.load(T["parts"])
    xyz = pts[:, :3].astype(np.float64)
    lab = pts[:, 3].astype(int)
    body_kd = KDTree(len(bm.verts))
    for v in bm.verts:
        body_kd.insert(v.co, v.index)
    body_kd.balance()
    # the points were taken off the parts before the bake: slide them onto the skin first
    pi = np.arange(0, len(xyz), 40)
    for _ in range(6):
        d = np.array([tuple(body_kd.find(Vector(q))[0]) for q in xyz[pi]]) - xyz[pi]
        near = np.linalg.norm(d, axis=1) < 0.05
        xyz += np.median(d[near], axis=0)
    gap = np.median([body_kd.find(Vector(q))[2] for q in xyz[pi]])
    print("TOP PARTS fit: median gap", round(float(gap), 4), "near", round(float(near.mean()), 3), flush=True)
    if gap > 0.02 or near.mean() < 0.85:              # the bake re-skinned the parts: ~1.2 cm off them (11-07)
        raise SystemExit("top part points do not line up with the body")
    part_kd = KDTree(len(xyz))
    for i, q in enumerate(xyz):
        part_kd.insert(Vector(q), i)
    part_kd.balance()
    # each face: 0 stays on the car, 1 goes to the roof, 2 is dropped. Dropped: parts rebuilt
    # clean elsewhere (the cage, cage.py) - except where the generator fused the side window
    # frame into the same part, outside the cage tube (|y| beyond roof_beyond_y): that goes
    # with the roof (owner 11-07)
    roof_parts = set(T["roof_parts"])
    R = T.get("rebuilt") or {"parts": [], "roof_beyond_y": 9.0, "roof_above_z": 0.0}
    rebuilt = set(R["parts"])
    zlo = xyz[np.isin(lab, list(roof_parts | rebuilt)), 2].min() - 0.01
    # pieces rebuilt clean that the generator labelled as something else, found by where they
    # stand: the rear window frame's foot, labelled interior (owner 11-07). Each is a slab round
    # the line (x0, z0)-(x1, z1) seen side on: within thick of it, |y| under half_y, above z_min
    def with_top(c):
        for S_ in T.get("with_top", []):
            (x0, z0), (x1, z1) = S_["line"]
            ux, uz = x1 - x0, z1 - z0; L_ = (ux * ux + uz * uz) ** 0.5; ux, uz = ux / L_, uz / L_
            t = (c.x - x0) * ux + (c.z - z0) * uz
            if (-0.05 < t < L_ + 0.05 and abs((c.x - x0) * uz - (c.z - z0) * ux) < S_["thick"]
                    and abs(c.y) < S_["half_y"] and c.z > S_["z_min"]):
                return True
        return False
    def vote(f):
        c = f.calc_center_median()
        if with_top(c):
            return 2
        if B_ and c.x < B_["x_max"] and c.z < B_["z"]:
            return 0
        if c.z < zlo:
            return 0
        hits = part_kd.find_n(c, 7)
        if not hits or hits[0][2] > 0.05:
            return 0
        n_roof = sum(1 for _, i, _ in hits if lab[i] in roof_parts)
        n_reb = sum(1 for _, i, _ in hits if lab[i] in rebuilt)
        if n_reb >= 4:             # the window frame's legs run down inside the doors: below the belt they drop
            return 1 if abs(c.y) > R["roof_beyond_y"] and c.z > R["roof_above_z"] else 2
        return 1 if n_roof >= 4 else 0
    on = {f.index: vote(f) for f in bm.faces}
    # where two parts meet, votes speckle: a face goes with most of its neighbours
    for _ in range(3):
        new = {}
        for f in bm.faces:
            nb = [on[g.index] for e in f.edges for g in e.link_faces if g is not f]
            if nb:
                top = max(set(nb), key=nb.count)
                if top != on[f.index] and nb.count(top) * 2 > len(nb):
                    new[f.index] = top
        on.update(new)
    for f in bm.faces:                           # the glazing's rebuilt zones: the top keeps its own faces
        g = glazing_cut(f)
        if g == "wing" or (g == "screen" and on[f.index] != 1):
            on[f.index] = 2
        elif g == "lip":
            on[f.index] = 1
    drop = [f for f in bm.faces if on[f.index] == 2]
    print("TOP faces dropped (rebuilt clean)", len(drop), flush=True)
    sel = [f for f in bm.faces if on[f.index] == 1]
    rb = bm.copy(); rb.faces.ensure_lookup_table()
    idx = {f.index for f in sel}
    bmesh.ops.delete(rb, geom=[f for f in rb.faces if f.index not in idx], context="FACES")
    bmesh.ops.delete(bm, geom=sel + drop, context="FACES")
    bm.to_mesh(body.data); bm.free()
    rme = bpy.data.meshes.new("roof_01"); rb.to_mesh(rme); rb.free()
    for m in body.data.materials:                    # a new mesh has no slots: without these the game draws nothing
        rme.materials.append(m)
    RW = T.get("rear_window")
    if RW:
        # the back window rebuilt clean (owner 11-07: "a mess"): glass, a chrome bead at its edge,
        # and a painted surround out to the shell where the generated frame was
        import glazing
        for m in (mat(spec["mat_steel"]), mat(spec["mat_glass"])):
            rme.materials.append(m)
        i_body, i_steel, i_glass = 0, len(rme.materials) - 2, len(rme.materials) - 1
        Sg = glazing.rear_light(RW["origin"], RW["up"], RW["out"], RW["v"][0], RW["v"][1], RW["hw"][0], RW["hw"][1],
                                RW["r"][0], RW["r"][1], RW["d0"], RW["wrap"])
        rbm = bmesh.new(); rbm.from_mesh(rme)
        uvl = rbm.loops.layers.uv.active or rbm.loops.layers.uv.new("UVMap")
        def put(V, Fc, mi, uv):
            vs = [rbm.verts.new(Vector(tuple(v))) for v in V]
            for fi in Fc:
                f = rbm.faces.new([vs[i] for i in fi]); f.smooth = True; f.material_index = mi
                for l in f.loops:
                    l[uvl].uv = uv
        put(*glazing.slab(Sg, W["glass_thick"] if spec.get("windshield") else 0.006), i_glass, (0.5, 0.5))
        put(*glazing.windscreen_moulding(Sg, *RW["bead"], out=RW["bead_out"]), i_steel, CELLS["chrome"])
        put(*glazing.windscreen_moulding(Sg, *RW["band"], out=RW["band_out"]), i_body, paint_uv or (0.5, 0.5))
        rbm.to_mesh(rme); rbm.free()
        print("TOP rear window built", flush=True)
    # no shift: an addon mesh is measured from the truck's zero, like the Shiba roof, not from the chassis bone
    roof_obj = bpy.data.objects.new("roof_01", rme)
    print("TOP faces", len(rme.polygons), flush=True)
# a body too big for one mesh goes in slices along its length: the converter takes 65,534 per mesh
n = spec["body_chunks"]
if n > 1:
    # 11-22 Cybertruck: the game lights each chunk as its own object, so a cut through a panel shows as a hard tone
    # edge mid-door (owner: rear doors "do not blend"). With "body_skin_mask" (id png, red = outer skin, sampled at
    # each face's UV centre) the whole outer skin is chunk 0 and only the rest is sliced along the length.
    polys = body.data.polygons
    xs = np.array([p.center.x for p in polys])
    skin = np.zeros(len(polys), bool)
    if spec.get("body_skin_mask"):
        im = bpy.data.images.load(spec["body_skin_mask"]); W_, H_ = im.size
        px = np.empty(W_ * H_ * 4, np.float32); im.pixels.foreach_get(px); px = px.reshape(H_, W_, 4)
        uvd = body.data.uv_layers[0].data
        for p in polys:
            u = sum((uvd[i].uv for i in p.loop_indices), uvd[p.loop_indices[0]].uv * 0) / len(p.loop_indices)
            c = px[min(H_ - 1, max(0, int(u.y * H_))), min(W_ - 1, max(0, int(u.x * W_)))]
            skin[p.index] = c[0] > 0.5 and c[1] < 0.5
    rest = ~skin
    k = n - 1 if skin.any() else n
    cuts = np.quantile(xs[rest], np.linspace(0, 1, k + 1)); cuts[-1] += 1
    groups = ([skin] if skin.any() else []) + [rest & (xs >= cuts[i]) & (xs < cuts[i + 1]) for i in range(k)]
    for i, keep in enumerate(groups):
        o = body.copy(); o.data = body.data.copy(); bpy.context.scene.collection.objects.link(o)
        bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table()
        gone = [f for f in bm.faces if not keep[f.index]]
        bmesh.ops.delete(bm, geom=gone, context="FACES")
        bm.to_mesh(o.data); bm.free()
        pieces[f"body_{i}"] = o
        print("BODY CHUNK", i, "skin" if (skin.any() and i == 0) else "slice", "faces", int(keep.sum()), flush=True)
    bpy.data.objects.remove(pieces.pop("body"))
for n, o in pieces.items():
    print("MATS", n, [m.name for m in o.data.materials])

# ChassisBone_cdt is a real bone, weighted like mod_scout's BoneChassis_cdt. reroot_fbx() then
# puts it above the Armature node: the game needs it as the one root (11-03 20:10 on), and the
# converter adds RootNode unless the top bone is weighted (measured 11-05). Bones point along +y
# with no roll, so their frames stay unrotated.
bl = lambda p: Vector((p[0], p[2], p[1]))            # engine (x, y up, z left) to export space
rig = bpy.data.objects.new("Armature", bpy.data.armatures.new("rig"))
bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
made = {}
for b in (b for b in spec["nodes"] if b.get("bone")):
    e = made[b["name"]] = rig.data.edit_bones.new(b["name"])
    e.head = bl(b["at"]); e.tail = e.head + Vector((0, 0.1, 0)); e.roll = 0
    if b["parent"]:
        e.parent = made[b["parent"]]
bpy.ops.object.mode_set(mode="OBJECT")
worlds = {}
objs = {}
for n in spec["nodes"]:
    if n.get("bone"):
        continue
    W = Matrix.Translation(bl(n["at"]))
    worlds[n["name"]] = W
    if "src" in n:
        o = pieces[n["src"]]; o.name = n["name"]
        o.data.transform(W.inverted())
    elif "box" in n:
        lo, hi = n["box"]; bm = bmesh.new(); r = bmesh.ops.create_cube(bm, size=1.0)
        for v in r["verts"]:
            w = [(lo[i] + hi[i]) / 2 + v.co[i] * (hi[i] - lo[i]) for i in range(3)]
            v.co = Vector((w[0], w[2], w[1])) - bl(n["at"])
        me = bpy.data.meshes.new(n["name"]); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(n["name"], me); bpy.context.scene.collection.objects.link(o)
    else:
        o = bpy.data.objects.new(n["name"], None); bpy.context.scene.collection.objects.link(o)
    o.parent = rig; o.parent_type = "BONE"; o.parent_bone = n["parent"]
    bpy.context.view_layer.update()
    o.matrix_world = W
    objs[n["name"]] = o
    if o.type == "MESH":
        print("VERTS", n["name"], len(o.data.vertices))

driveline.name = "driveline"; driveline.parent = rig
driveline.modifiers.new("rig", "ARMATURE").object = rig
if driveline_rear is not None:
    driveline_rear.name = "driveline_rear"; driveline_rear.data.name = "driveline_rear"; driveline_rear.parent = rig
    driveline_rear.modifiers.new("rig", "ARMATURE").object = rig

# the spare carrier comes out of the scene before the truck is exported: it goes on as its own addon
carrier_obj = None
if own_carrier is not None:
    cme = own_carrier.data; cme.name = "carrier_01"; cme.materials.clear()
    cme.materials.append(mat(spec["mat_body"]))       # the body object is split into chunks by now: by name
    bpy.data.objects.remove(own_carrier)
    carrier_obj = bpy.data.objects.new("carrier_01", cme)
# the bumper pieces likewise: out of the scene now, each exported as its own addon after the truck
piece_objs = {}
for k, o in own_pieces.items():
    pme = o.data; pme.name = f"{k}_01"; pme.materials.clear(); pme.materials.append(mat(spec["mat_body"]))
    bpy.data.objects.remove(o)
    piece_objs[k] = bpy.data.objects.new(f"{k}_01", pme)
# a roof rack as its own addon (rack.py): shaped to the top, clamped to the cage. Built before the
# truck is exported but kept out of the scene, as the top is
rack_obj = None
if spec.get("rack"):
    import rack as rack_mod
    if roof_obj is None:
        raise SystemExit("rack: the rack is shaped to the top, and this truck has none")
    tv = np.array([tuple(v.co) for v in roof_obj.data.vertices])
    RV, RF = rack_mod.build(tv, spec["rack"])
    rb = bmesh.new(); add(rb, RV, RF)
    uv = rb.loops.layers.uv.new("UVMap")
    for f in rb.faces:
        for l in f.loops:
            l[uv].uv = CELLS[spec["rack"].get("cell", "steel")]
    kme = bpy.data.meshes.new("rack_01"); rb.to_mesh(kme); rb.free()
    kme.materials.append(mat(spec["mat_steel"]))
    rack_obj = bpy.data.objects.new("rack_01", kme)
    print("RACK faces", len(kme.polygons), flush=True)
lightbar_obj, lightbar_points = None, []
if spec.get("rack") and spec["rack"].get("lightbar") is not None:
    parts, lightbar_points = rack_mod.lightbar(tv, spec["rack"], spec["rack"]["lightbar"])
    lb = bmesh.new(); luv = lb.loops.layers.uv.new("UVMap")
    for cell, PV, PF in parts:
        vs = [lb.verts.new(Vector(tuple(v))) for v in PV]
        for f in PF:
            face = lb.faces.new([vs[i] for i in f]); face.smooth = True
            for l in face.loops:
                l[luv].uv = CELLS[cell]
    lme = bpy.data.meshes.new("lightbar_01"); lb.to_mesh(lme); lb.free()
    lme.materials.append(mat(spec["mat_steel"]))
    lightbar_obj = bpy.data.objects.new("lightbar_01", lme)
    print("LIGHTBAR faces", len(lme.polygons), flush=True)
fullrack_obj = None
if spec.get("fullrack"):
    # the full-size rack (fullrack.py, owner 11-15): its own addon in the short rack's socket
    import fullrack as fullrack_mod
    fb = bmesh.new(); fuv = fb.loops.layers.uv.new("UVMap")
    for cell, PV, PF in fullrack_mod.build(spec["fullrack"]):
        vs = [fb.verts.new(Vector(tuple(v))) for v in PV]
        for f in PF:
            face = fb.faces.new([vs[i] for i in f]); face.smooth = True
            for l in face.loops:
                l[fuv].uv = CELLS[cell]
    fme = bpy.data.meshes.new("fullrack_01"); fb.to_mesh(fme); fb.free()
    fme.materials.append(mat(spec["mat_steel"]))
    fullrack_obj = bpy.data.objects.new("fullrack_01", fme)
    print("FULLRACK faces", len(fme.polygons), flush=True)
frlightbar_obj = None
if spec.get("fullrack") and spec["fullrack"].get("lightbar") is not None:
    # the same LED bar, set over the full rack's prow (fullrack.lightbar); own names, so nothing gets .001
    fl = bmesh.new(); fluv = fl.loops.layers.uv.new("UVMap")
    for cell, PV, PF in fullrack_mod.lightbar(spec["fullrack"], spec["fullrack"]["lightbar"])[0]:
        vs = [fl.verts.new(Vector(tuple(v))) for v in PV]
        for f in PF:
            face = fl.faces.new([vs[i] for i in f]); face.smooth = True
            for l in face.loops:
                l[fluv].uv = CELLS[cell]
    flme = bpy.data.meshes.new("frlightbar_01"); fl.to_mesh(flme); fl.free()
    flme.materials.append(mat(spec["mat_steel"]))
    frlightbar_obj = bpy.data.objects.new("frlightbar_01", flme)

# ROOT: FBX_SCALE_ALL + apply_unit_scale=True (build_proto_truck.py, measured 11-01)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.fbx(filepath=spec["out"], use_selection=True, path_mode="STRIP",
    embed_textures=False, bake_anim=False, add_leaf_bones=False,
    axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
    apply_scale_options="FBX_SCALE_ALL",
    object_types={"MESH", "EMPTY", "ARMATURE"}, mesh_smooth_type="FACE")
print("OBJECTS", len(objs))
if roof_obj:
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.scene.collection.objects.link(roof_obj)
    # the shape every stock addon has: BoneAddon_cdt the root with its collision box, and under it
    # a physics bone with its own box and the visible mesh, side by side
    lo = [min(v.co[i] for v in roof_obj.data.vertices) for i in range(3)]
    hi = [max(v.co[i] for v in roof_obj.data.vertices) for i in range(3)]
    mid = Vector(((lo[i] + hi[i]) / 2 for i in range(3)))
    def cube(name, parent, at):
        box = bmesh.new(); bmesh.ops.create_cube(box, size=1.0)
        for v in box.verts:
            v.co = Vector((v.co[i] * (hi[i] - lo[i]) for i in range(3))) + mid - at
        me = bpy.data.meshes.new(name); box.to_mesh(me); box.free()
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        o.parent = parent
        o.location = (0, 0, 0)
        return o
    root_e = bpy.data.objects.new("BoneAddon_cdt", None); bpy.context.scene.collection.objects.link(root_e)
    bone_e = bpy.data.objects.new("BoneRoof_cdt", None); bpy.context.scene.collection.objects.link(bone_e)
    bone_e.parent = root_e
    bone_e.location = mid
    c1 = cube("cdt_BoneAddon", root_e, Vector((0, 0, 0)))
    c2 = cube("cdt_BoneRoof", bone_e, mid)
    roof_obj.parent = root_e
    for o in (root_e, bone_e, c1, c2, roof_obj):
        o.select_set(True)
    bpy.ops.export_scene.fbx(filepath=spec["top_out"], use_selection=True, path_mode="STRIP",
        embed_textures=False, bake_anim=False, add_leaf_bones=False,
        axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
        apply_scale_options="FBX_SCALE_ALL", object_types={"MESH", "EMPTY"}, mesh_smooth_type="FACE")
    print("TOP OK", flush=True)
def export_addon(obj, bone, out, hull=False):
    """an addon mesh in the shape every stock addon has: BoneAddon_cdt, its box, a physics bone with
    its own box, and the visible mesh"""
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.scene.collection.objects.link(obj)
    lo = [min(v.co[i] for v in obj.data.vertices) for i in range(3)]
    hi = [max(v.co[i] for v in obj.data.vertices) for i in range(3)]
    mid = Vector(((lo[i] + hi[i]) / 2 for i in range(3)))
    def box(name, parent, at):
        b = bmesh.new()
        if hull:     # 11-22 owner hit a rock: the bounding box put solid corners where the part slopes away (skid)
            for v in obj.data.vertices:
                b.verts.new(v.co - at)
            bmesh.ops.convex_hull(b, input=b.verts[:])
            bmesh.ops.delete(b, geom=[v for v in b.verts if not v.link_faces], context="VERTS")
        else:
            bmesh.ops.create_cube(b, size=1.0)
            for v in b.verts:
                v.co = Vector((v.co[i] * (hi[i] - lo[i]) for i in range(3))) + mid - at
        me = bpy.data.meshes.new(name); b.to_mesh(me); b.free()
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        o.parent = parent; o.location = (0, 0, 0)
        return o
    root = bpy.data.objects.new("BoneAddon_cdt", None); bpy.context.scene.collection.objects.link(root)
    bn = bpy.data.objects.new(bone, None); bpy.context.scene.collection.objects.link(bn)
    bn.parent = root; bn.location = mid
    k1 = box("cdt_BoneAddon", root, Vector((0, 0, 0))); k2 = box("cdt_" + bone.replace("_cdt", ""), bn, mid)
    obj.parent = root
    for o in (root, bn, k1, k2, obj):
        o.select_set(True)
    bpy.ops.export_scene.fbx(filepath=out, use_selection=True, path_mode="STRIP",
        embed_textures=False, bake_anim=False, add_leaf_bones=False,
        axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
        apply_scale_options="FBX_SCALE_ALL", object_types={"MESH", "EMPTY"}, mesh_smooth_type="FACE")
    bpy.context.scene.collection.objects.unlink(obj)   # out of the scene before the next addon goes out
    # the helpers are DELETED, not just unlinked: a kept object keeps its name taken, and the next
    # addon's bone came out "BoneRackSlot1_cdt.001" -- not the ModelFrame its class names, so the
    # parts case and battery never worked (owner 11-14; only the first piece per slot, the fuel can, did)
    for o in (k1, k2, bn, root):
        me_ = o.data
        bpy.data.objects.remove(o)
        if me_ is not None and me_.users == 0:
            bpy.data.meshes.remove(me_)
if rack_obj:
    export_addon(rack_obj, "BoneRoofrack_cdt", spec["rack_out"])
    print("RACK OK", flush=True)
if spec.get("tube_fenders_npz"):
    # the tube fenders (tubework/fender_addon.py, owner 11-15): built in export space before this stage, wound
    # outward; one steel-cell mesh, its own frame and bone (no .001)
    _tf = np.load(spec["tube_fenders_npz"])
    tb_ = bmesh.new(); tuv = tb_.loops.layers.uv.new("UVMap")
    vs = [tb_.verts.new(Vector(tuple(v))) for v in _tf["V"]]
    for f in _tf["F"]:
        try:
            face = tb_.faces.new([vs[int(i)] for i in f])
        except ValueError:                       # a degenerate or repeated triangle: skip it
            continue
        face.smooth = True
        for l in face.loops:
            l[tuv].uv = CELLS["steel"]
    # split every edge sharper than 60 deg: the sheet is a 4 mm slab whose top shared its corners with the edge
    # faces, so smooth shading tilted its top's normals ~45 deg and the flat sheet shaded wavy (owner 11-15/16,
    # "a bit wrinkly", "still off"). The tubes (12 sides, 30 deg) stay round.
    import math
    tb_.normal_update()
    bmesh.ops.split_edges(tb_, edges=[e for e in tb_.edges if e.is_manifold and e.calc_face_angle(0) > math.radians(60)])
    tme = bpy.data.meshes.new("tubefenders_01"); tb_.to_mesh(tme); tb_.free()
    tme.materials.append(mat(spec["mat_steel"]))
    if "heal" in piece_objs:
        # the body's skin over the stock flares' round cut (export_cc0 "heal", owner 11-16: "heal the fenders a bit
        # more so the well gap is not seen on the outside of the flare"): it comes with the tube fenders, so with the
        # stock flares the body is as it was. Body material and the body atlas: it takes the paint like the body.
        hb_ = bmesh.new(); hb_.from_mesh(tme); n0_ = len(hb_.faces)
        hb_.from_mesh(piece_objs["heal"].data); hb_.faces.ensure_lookup_table()
        for f in hb_.faces[n0_:]:
            f.material_index = 1
        hb_.to_mesh(tme); hb_.free()
        tme.materials.append(mat(spec["mat_body"]))
        print("TUBEFENDERS heal faces", len(tme.polygons) - n0_, flush=True)
    if "poly_rear" in _tf:
        # the black liner (liner.py, owner 11-16): the body's skin inside each fender's line, 1.5 mm off the paint,
        # in the steel cell, so what shows inside the flare reads as flare metal
        import liner
        polys_ = [_tf[k] for k in _tf.files if k.startswith("poly_")]
        lb_ = bmesh.new(); lb_.from_mesh(tme); luv_ = lb_.loops.layers.uv["UVMap"]; n1_ = len(lb_.faces)
        srcs_ = [o for k, o in pieces.items() if k.startswith("body")] + ([piece_objs["heal"]] if "heal" in piece_objs else [])
        for src_ in srcs_:
            sm_ = src_.data
            C_ = np.array([tuple(src_.matrix_world @ p.center) for p in sm_.polygons])
            N_ = np.array([tuple((src_.matrix_world.to_3x3() @ p.normal).normalized()) for p in sm_.polygons])
            pick_ = np.nonzero(liner.faces(C_, N_, polys_))[0]
            made_ = {}
            for pi in pick_:
                vv = []
                for vi in sm_.polygons[pi].vertices:
                    if vi not in made_:
                        v_ = sm_.vertices[vi]
                        made_[vi] = lb_.verts.new(src_.matrix_world @ (v_.co + v_.normal * liner.LIFT))
                    vv.append(made_[vi])
                try:
                    f = lb_.faces.new(vv)
                except ValueError:
                    continue
                f.smooth = True; f.material_index = 0
                for l in f.loops:
                    l[luv_].uv = CELLS["steel"]
        lb_.to_mesh(tme); lb_.free()
        print("TUBEFENDERS liner faces", len(tme.polygons) - n1_, flush=True)
    print("TUBEFENDERS verts", len(tme.vertices), flush=True)
    tubefenders_obj = bpy.data.objects.new("tubefenders_01", tme)
    print("TUBEFENDERS faces", len(tme.polygons), flush=True)
    export_addon(tubefenders_obj, "BoneTubeFenders_cdt", spec["tube_fenders_out"])
    print("TUBEFENDERS OK", flush=True)
if fullrack_obj:
    export_addon(fullrack_obj, "BoneFullrack_cdt", spec["fullrack_out"])
    print("FULLRACK OK", flush=True)
if frlightbar_obj:
    export_addon(frlightbar_obj, "BoneFrLightbar_cdt", spec["fullrack_lightbar_out"])
    print("FULLRACK LIGHTBAR OK", flush=True)
if spec.get("fullrack_deck_out"):
    # the Cargo Deck (fullrack.deck): tie-down tracks on the slats, its own addon
    db = bmesh.new(); duv = db.loops.layers.uv.new("UVMap")
    for cell, PV, PF in fullrack_mod.deck(spec["fullrack"]):
        vs = [db.verts.new(Vector(tuple(v))) for v in PV]
        for f in PF:
            face = db.faces.new([vs[i] for i in f])
            for l in face.loops:
                l[duv].uv = CELLS[cell]
    dme = bpy.data.meshes.new("frdeck_01"); db.to_mesh(dme); db.free()
    dme.materials.append(mat(spec["mat_steel"]))
    export_addon(bpy.data.objects.new("frdeck_01", dme), "BoneFrDeck_cdt", spec["fullrack_deck_out"])
    print("FULLRACK DECK OK", len(dme.polygons), flush=True)
if spec.get("fullrack_tiedowns_out"):
    # the Rear Tie-Downs (fullrack.tiedowns): the tracks across the tent's space, for its nine slots
    tb = bmesh.new(); tuv = tb.loops.layers.uv.new("UVMap")
    for cell, PV, PF in fullrack_mod.tiedowns(spec["fullrack"]):
        vs = [tb.verts.new(Vector(tuple(v))) for v in PV]
        for f in PF:
            face = tb.faces.new([vs[i] for i in f])
            for l in face.loops:
                l[tuv].uv = CELLS[cell]
    tme_ = bpy.data.meshes.new("frtie_01"); tb.to_mesh(tme_); tb.free()
    tme_.materials.append(mat(spec["mat_steel"]))
    export_addon(bpy.data.objects.new("frtie_01", tme_), "BoneFrTie_cdt", spec["fullrack_tiedowns_out"])
    print("FULLRACK TIEDOWNS OK", len(tme_.polygons), flush=True)
if spec.get("fullrack_tent"):
    # the roof-top tent (the CJ-7's, the owner's Tripo model), uniform-scaled to its length, on the deck's tracks
    T = spec["fullrack_tent"]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=T["glb"])
    ms = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in ms:
        o.select_set(True)
    bpy.context.view_layer.objects.active = ms[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if len(ms) > 1:
        bpy.ops.object.join()
    tent = bpy.context.view_layer.objects.active
    for o in list(bpy.data.objects):
        if o not in before and o is not tent:
            bpy.data.objects.remove(o)
    if len(tent.data.polygons) > T["faces"]:
        dm = tent.modifiers.new("dec", "DECIMATE"); dm.ratio = T["faces"] / len(tent.data.polygons)
        bpy.ops.object.modifier_apply(modifier=dm.name)
    tme = tent.data
    P = np.array([tuple(v.co) for v in tme.vertices]); lo, hi = P.min(0), P.max(0)
    if hi[1] - lo[1] > hi[0] - lo[0]:                                     # its long side along the truck
        tme.transform(Matrix.Rotation(math.pi / 2, 4, "Z"))
        P = np.array([tuple(v.co) for v in tme.vertices]); lo, hi = P.min(0), P.max(0)
    xc, zb, length = T["place"]
    s_ = length / (hi[0] - lo[0])
    tme.transform(Matrix.Translation(Vector((xc, 0, zb))) @ Matrix.Diagonal((s_, s_, s_, 1.0))
                  @ Matrix.Translation(Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))))
    tme.materials.clear(); tme.materials.append(mat(T["material"]))
    for p in tme.polygons:
        p.use_smooth = True
    tent.name = tme.name = "frtent_01"
    bpy.context.scene.collection.objects.unlink(tent)
    export_addon(tent, "BoneFrTent_cdt", T["out"])
    print("FULLRACK TENT OK", len(tme.polygons), "faces, width %.3f" % ((hi[1] - lo[1]) * s_), flush=True)
if spec.get("fullrack_boards"):
    # the recovery boards on the wing (fullrack.boards_place): the CJ-7's Tripo MAXTRAX MKII, four copies
    B = spec["fullrack_boards"]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=B["glb"])
    ms = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in ms:
        o.select_set(True)
    bpy.context.view_layer.objects.active = ms[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if len(ms) > 1:
        bpy.ops.object.join()
    one_b = bpy.context.view_layer.objects.active
    for o in list(bpy.data.objects):
        if o not in before and o is not one_b:
            bpy.data.objects.remove(o)
    if len(one_b.data.polygons) > B["faces"]:
        dm = one_b.modifiers.new("dec", "DECIMATE"); dm.ratio = B["faces"] / len(one_b.data.polygons)
        bpy.ops.object.modifier_apply(modifier=dm.name)
    bme = one_b.data
    P = np.array([tuple(v.co) for v in bme.vertices]); lo, hi = P.min(0), P.max(0); ext = hi - lo
    # the board's own axes: length = longest, depth = thinnest (cleats toward its -depth side, as the CJ-7
    # build found: glTF -y, Blender -z); bring them to x width, y length, z depth, back face at z 0
    order = np.argsort(ext)                       # depth, width, length
    R_ = Matrix.Identity(4)
    cols = {0: order[1], 1: order[2], 2: order[0]}
    for new, old in cols.items():
        for j in range(3):
            R_[new][j] = 1.0 if j == old else 0.0
    if R_.to_3x3().determinant() < 0:
        R_[0] = -R_[0]
    s_ = B["length"] / ext[order[2]]
    bme.transform(Matrix.Diagonal((s_, s_, s_, 1.0)) @ R_ @ Matrix.Translation(Vector(tuple(-(lo + hi) / 2))))
    zmax = max(v.co.z for v in bme.vertices)
    bme.transform(Matrix.Translation(Vector((0, 0, -zmax))))
    bb = bmesh.new()
    for pl in B["place"]:
        o_, m_ = pl[:3], pl[3:]
        M = Matrix(((m_[0], m_[3], m_[6], o_[0]), (m_[1], m_[4], m_[7], o_[1]), (m_[2], m_[5], m_[8], o_[2]), (0, 0, 0, 1)))
        tmp = bme.copy(); tmp.transform(M); bb.from_mesh(tmp); bpy.data.meshes.remove(tmp)
    nb = len(bb.faces)
    puv = bb.loops.layers.uv.active or bb.loops.layers.uv.new("UVMap")
    for cell, PV, PF in fullrack_mod.board_pins(spec["fullrack"]):     # the pins: steel palette, material 1
        vs = [bb.verts.new(Vector(tuple(v))) for v in PV]
        for f in PF:
            face = bb.faces.new([vs[i] for i in f]); face.material_index = 1
            for l in face.loops:
                l[puv].uv = CELLS[cell]
    # materials FIRST, then the faces: clearing a mesh's materials afterwards put every pin face back on slot 0,
    # the orange board (owner 11-16: "I said I wanted the pins black" -- measured 0 faces on the steel slot)
    bfm = bpy.data.meshes.new("frboards_01")
    bfm.materials.append(mat(B["material"])); bfm.materials.append(mat(spec["mat_steel"]))
    bb.to_mesh(bfm); bb.free()
    if sum(1 for p in bfm.polygons if p.material_index == 1) == 0:
        raise SystemExit("boards: no faces on the steel slot -- the pins would draw orange")
    for i, p in enumerate(bfm.polygons):
        p.use_smooth = i < nb
    bpy.data.objects.remove(one_b)
    export_addon(bpy.data.objects.new("frboards_01", bfm), "BoneFrBoards_cdt", B["out"])
    print("FULLRACK BOARDS OK", len(bfm.polygons), "faces; one board", [round(e * s_, 3) for e in ext[order]], flush=True)
for k, o in piece_objs.items():
    if spec.get("piece_out", {}).get(k):
        export_addon(o, f"Bone{k.capitalize()}_cdt", spec["piece_out"][k])
        print("PIECE OK", k, len(o.data.polygons), flush=True)
    else:
        print("! piece", k, "in the body file but not in the recipe: left out", flush=True)
if rocker_obj is not None:
    export_addon(rocker_obj, "BoneRocker_cdt", spec["rocker_out"])
    print("ROCKER OK", len(rocker_obj.data.polygons), flush=True)
if cage_obj is not None:
    export_addon(cage_obj, "BoneCage_cdt", spec["cage_out"])
    print("CAGE OK", flush=True)
if spec.get("rack_gear"):
    # gear on the rack (rack_gear.py): each Tripo model sized to its slot, sat on the bed (which
    # follows the roof crown, so each piece is pitched to it), and exported once per slot
    RG, K = spec["rack_gear"], spec["rack"]
    bed, _ = rack_mod.crown(tv, K["front"], K["back"])
    deck = lambda x: bed(x) + K.get("gap", 0.014) + 2 * K.get("r", 0.016)
    RVa = np.asarray(RV, float)
    def rest_on_bars(x, y, hx, hy):
        """(base height at the slot centre, pitch): a flat base laid on the rack's real crossbars.
        The deck is bars ~15 cm apart on the roof crown, not the smooth deck() curve (owner 11-14:
        the cans floated ~1 cm on the front slots and sat crooked on the rear): the base is the
        lowest line that every bar top under the footprint stays below -- it rests on two bars."""
        S = RVa[(np.abs(RVa[:, 0] - x) <= hx) & (np.abs(RVa[:, 1] - y) <= hy)]
        S = S[np.array([p[2] < deck(p[0]) + 0.03 for p in S], bool)] if len(S) else S           # the bed, not hoops or rails
        if len(S) == 0:
            return deck(x), math.atan2(deck(x + 0.05) - deck(x - 0.05), 0.10)
        S = S[np.argsort(S[:, 0])]
        tops, cur = [], [S[0]]
        for p in S[1:]:                                                    # one top per bar
            if p[0] - cur[-1][0] > 0.02:
                c = np.array(cur); tops.append((c[:, 0].mean(), c[:, 2].max())); cur = [p]
            else:
                cur.append(p)
        c = np.array(cur); tops.append((c[:, 0].mean(), c[:, 2].max()))
        best = None
        cands = [(0.0, max(t[1] for t in tops))]
        for a in range(len(tops)):
            for b in range(a + 1, len(tops)):
                (x0, z0), (x1, z1) = tops[a], tops[b]
                sl = (z1 - z0) / (x1 - x0)
                cands.append((sl, z0 - sl * (x0 - x)))
        for sl, zc in cands:
            if all(zt <= zc + sl * (xt - x) + 1e-5 for xt, zt in tops) and (best is None or zc < best[1]):
                best = (sl, zc)
        return best[1], math.atan(best[0])
    for k, it in RG["items"].items():
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=it["glb"])
        new = [o for o in bpy.data.objects if o not in before]
        ms = [o for o in new if o.type == "MESH"]
        bpy.ops.object.select_all(action="DESELECT")
        for o in ms:
            o.select_set(True)
        bpy.context.view_layer.objects.active = ms[0]
        bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        if len(ms) > 1:
            bpy.ops.object.join()
        src = bpy.context.view_layer.objects.active
        for o in new:
            if o is not src and o.name in bpy.data.objects:
                bpy.data.objects.remove(o)
        if len(src.data.polygons) > it["faces"]:
            dm = src.modifiers.new("dec", "DECIMATE"); dm.ratio = it["faces"] / len(src.data.polygons)
            bpy.ops.object.modifier_apply(modifier=dm.name)
        me = src.data
        # level it by its TOP, then flatten its base plate. Owner 11-15: the cans still leaned toward
        # the truck's middle -- Tripo's red body is level but its black plate is skewed ~2.4 deg, and
        # squaring the plate (least height, and the lowest-4 % plane before it) tipped the body.
        def square_to_top(me):
            """level a piece by its TOP (owner 11-15: the cans' red bodies leaned toward the truck's middle
            while their skewed base plates sat flat), then flatten only the base plate onto one plane"""
            zs = np.array([p.center.z for p in me.polygons]); zmid = (zs.min() + zs.max()) / 2
            n = np.zeros(3)
            for p in me.polygons:                                         # upward faces in the upper half: the top
                if p.center.z > zmid and p.normal.z > math.cos(math.radians(20)):
                    n += np.array(p.normal) * p.area
            up = Vector(n).normalized()
            me.transform(up.rotation_difference(Vector((0, 0, 1))).to_matrix().to_4x4())
            P = np.array([tuple(v.co) for v in me.vertices]); z0 = P[:, 2].min(); H = np.ptp(P[:, 2]); band, plate = 0.16 * H, 0.08 * H
            B = P[P[:, 2] < z0 + band]                                    # the plate's underside: lowest point per cell
            cell = np.floor((B[:, :2] - B[:, :2].min(0)) / 0.02).astype(int)
            low = {}
            for c, p in zip(map(tuple, cell), B):
                if c not in low or p[2] < low[c][2]:
                    low[c] = p
            L = np.array(list(low.values()))
            a, b, c = np.linalg.lstsq(np.c_[L[:, 0], L[:, 1], np.ones(len(L))], L[:, 2], rcond=None)[0]
            zt = min(a * x + b * y + c for x, y in L[:, :2])               # the plate's lowest corner stays put
            for v in me.vertices:
                pz = a * v.co.x + b * v.co.y + c                          # where the skewed plate's bottom is here
                t = (v.co.z - pz - plate) / (band - plate)               # the plate moves whole; the body's foot takes it up
                if t < 1:
                    v.co.z -= (pz - zt) * (1 - min(max(t, 0.0), 1.0))
            return "turned %.2f deg, plate was %.1f / %.1f deg" % (math.degrees(up.angle(Vector((0, 0, 1)))),
                                                                  math.degrees(math.atan(a)), math.degrees(math.atan(b)))
        print(f"RACK GEAR {k}: " + square_to_top(me), flush=True)
        P = np.array([tuple(v.co) for v in me.vertices])
        lo, hi = P.min(0), P.max(0)
        s_ = it["fit"] / max(hi[0] - lo[0], hi[1] - lo[1])            # uniform: its longer side fits
        me.transform(Matrix.Translation(Vector((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))))
        me.transform(Matrix.Diagonal((s_, s_, s_, 1.0)))
        me.materials.clear(); me.materials.append(mat(it["material"]))
        for p in me.polygons:
            p.use_smooth = True
        hx = (hi[0] - lo[0]) * s_ / 2; hy = (hi[1] - lo[1]) * s_ / 2
        for i, (x, y) in enumerate(RG["slots"]):
            gm = me.copy(); gm.name = f"gear_{k}_{i + 1}"
            z_c, pitch = rest_on_bars(x, y, hx, hy)
            yaw = math.pi if y < 0 else 0.0                                    # handles face outward, both sides
            gm.transform(Matrix.Translation(Vector((x, y, z_c))) @ Matrix.Rotation(-pitch, 4, "Y") @ Matrix.Rotation(yaw, 4, "Z"))
            print(f"RACK GEAR {k} slot {i + 1}: base {z_c:.3f} pitch {math.degrees(pitch):+.2f} deg", flush=True)
            go = bpy.data.objects.new(gm.name, gm)
            export_addon(go, f"BoneRackSlot{i + 1}_cdt", RG["out"][f"{i}_{k}"])
        FG = spec.get("fullrack_gear")
        for i, (x, y, z_b) in enumerate(FG["slots"] if FG else []):           # the Expedition Rack's flat bed
            gm = me.copy(); gm.name = f"frgear_{k}_{i + 1}"
            yaw = math.pi if y < 0 else 0.0
            gm.transform(Matrix.Translation(Vector((x, y, z_b))) @ Matrix.Rotation(yaw, 4, "Z"))
            go = bpy.data.objects.new(gm.name, gm)
            export_addon(go, f"BoneFrSlot{i + 1}_cdt", FG["out"][f"{i}_{k}"])
        print(f"RACK GEAR {k}: {len(me.polygons)} faces, x{s_:.3f}, h {(hi[2] - lo[2]) * s_:.3f}", flush=True)
        bpy.data.objects.remove(src)
if lightbar_obj:
    export_addon(lightbar_obj, "BoneLightbar_cdt", spec["lightbar_out"])
    open(spec["lightbar_out"] + ".json", "w").write(json.dumps([list(map(float, p)) for p in lightbar_points]))
    print("LIGHTBAR OK", flush=True)
# the spare carrier as its own addon, and the spare wheel (spare.py) as a gear slot on it
if carrier_obj is not None:
    if spec.get("carrier_out"):
        export_addon(carrier_obj, "BoneCarrier_cdt", spec["carrier_out"])
        print("CARRIER OK", len(carrier_obj.data.polygons), flush=True)
    else:
        print("! carrier piece in the body file but no carrier addon in the recipe: left out", flush=True)
for sp_ in spec.get("spares") or ([{**spec["spare"], "out": spec["spare_out"]}] if spec.get("spare_out") else []):
    d = np.load(sp_["npz"])
    P, F, UV, M = d["P"], d["F"], d["UV"], d["M"]
    sme = bpy.data.meshes.new("spare_01")
    sme.from_pydata([tuple(p) for p in P], [], [tuple(int(i) for i in f) for f in F]); sme.update()
    uvl = sme.uv_layers.new(name="UVMap")
    lv = np.empty(len(sme.loops), np.int64); sme.loops.foreach_get("vertex_index", lv)
    uvl.data.foreach_set("uv", np.column_stack([UV[lv, 0], 1 - UV[lv, 1]]).ravel())
    for m in sp_["materials"]:
        sme.materials.append(mat(m["name"]))
    sme.polygons.foreach_set("material_index", M.astype(np.int32))
    for p in sme.polygons:
        p.use_smooth = True
    spare_obj = bpy.data.objects.new("spare_01", sme)
    export_addon(spare_obj, "BoneSpare_cdt", sp_["out"])
    print("SPARE OK", len(sme.polygons), flush=True)
# model add-ons (model_addons.py, owner 11-22): each GLB is already in export space; its objects join into one mesh
# that keeps every material (names must stay exact: they key the converter's material rows and the textures)
for key, MA in (spec.get("model_addons") or {}).items():
    before_ = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=MA["glb"])
    new_ = [o for o in set(bpy.data.objects) - before_ if o.type == "MESH"]
    for o in new_:
        o.data.transform(o.matrix_world); o.parent = None; o.matrix_world = Matrix.Identity(4)
    bpy.ops.object.select_all(action="DESELECT")
    for o in new_:
        o.select_set(True)
    bpy.context.view_layer.objects.active = new_[0]
    if len(new_) > 1:
        bpy.ops.object.join()
    ma_obj = bpy.context.view_layer.objects.active
    for i_, m in enumerate(ma_obj.data.materials):
        if m and "." in m.name and m.name.rsplit(".", 1)[1].isdigit():
            base_ = m.name.rsplit(".", 1)[0]
            if base_ in MA.get("shared", []) and base_ in bpy.data.materials:
                ma_obj.data.materials[i_] = bpy.data.materials[base_]   # the truck's own material (its body's)
                continue
            raise SystemExit(f"model add-on {key}: material {m.name} got a .00N suffix: its maps would not match")
    for o in [o for o in set(bpy.data.objects) - before_ if o is not ma_obj]:
        bpy.data.objects.remove(o)
    ma_obj.name = MA["frame"]; ma_obj.data.name = MA["frame"]
    for o in bpy.context.scene.collection.objects:
        o.select_set(False)
    bpy.context.scene.collection.objects.unlink(ma_obj)    # export_addon links it again
    export_addon(ma_obj, MA["bone"], MA["out"], hull=MA.get("collision") == "hull")
    print("MODEL ADDON OK", key, len(ma_obj.data.polygons), "faces", [m.name for m in ma_obj.data.materials], flush=True)

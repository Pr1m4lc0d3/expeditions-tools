"""Blender (-b -P photo_rim_blender.py -- spec.json): a rim generated from a PHOTO (Tripo GLB) into game rims.

Run by make_wheels.py for recipes with "rim": {"kind": "photo", ...}. The recipe for photo rims, proven on the
CJ-7 Abrams (Toolkit/docs/CUSTOM_RIM_FROM_PHOTO.md), kept here:
  * Tripo's mesh and its own shading normals are kept; it is only moved by a matrix + transform_apply and its
    corner normals written back (never remove_doubles / normals_make_consistent / shade_smooth / decimate);
  * Tripo's normal map is kept (OpenGL -> DirectX: green flipped by make_wheels.py);
  * the outside of the wheel ends at Blender -Y (= engine -Z);
  * colours sit on their own materials with SOLID albedos (Tripo's atlas is hundreds of tiny chips that the
    game's mip levels blend together), the detail comes from the normal map and a baked AO shading map.
Zones (per face): ring = the beadlock ring (outer band at the front), bolt = ring faces whose texel is
gold/yellow-ish or bright metal, body = everything else. A centre cap (dome) closes the bore if "cap" is set.

spec: glb, R, y_face, y_back (target, tyre units), materials {trim, paint, bolt, cap}, colours [key..],
      rgb [[r,g,b]..], body_rgb, ring_r, ring_d, remove [{a, da, r_max, y_min}], min_part, cap {r, dome},
      nrm_png (out: Tripo's normal map), ao_png (out), name, fbx_dir, renders, tyre_npz, zones_png
"""
import json
import math
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

spec = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
MATN = spec["materials"]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=spec["glb"])
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1:
    bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
ob.parent = None
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
me = ob.data
cn = me.corner_normals
ORIG_N = [Vector(cn[li].vector) for li in range(len(me.loops))]

# ---- the base colour and normal images (before materials are replaced)
alb_img, nrm_img = None, None
for mat in me.materials:
    for n in (mat.node_tree.nodes if mat and mat.use_nodes else []):
        if n.type == "TEX_IMAGE" and n.image:
            for l in n.outputs["Color"].links:
                if l.to_socket.name == "Base Color":
                    alb_img = n.image
                if l.to_node.type == "NORMAL_MAP":
                    nrm_img = n.image
if alb_img is None:
    raise SystemExit("no base colour image in the GLB")

# ---- orient: axle (shortest extent) -> Y, the face (where the hub's mass sits) at -Y, centred
co = np.array([v.co[:] for v in me.vertices])
lo, hi = co.min(0), co.max(0); ext = hi - lo; c = (lo + hi) / 2
axle = int(np.argmin(ext)); radial = [i for i in range(3) if i != axle]
R0 = float(max(ext[radial[0]], ext[radial[1]]) / 2)
rel = co - c
rr = np.hypot(rel[:, radial[0]], rel[:, radial[1]])
side = -1.0 if rel[rr < 0.35 * R0, axle].mean() > 0 else 1.0     # hub mass at +axle -> that end becomes -Y
if spec.get("flip"):
    side = -side
E = np.eye(3)
y = E[axle] * side; x = E[radial[0]]; z = np.cross(x, y)
L = np.array([x, y, z])
Mf = Matrix.Identity(4)
for i in range(3):
    for j in range(3):
        Mf[i][j] = float(L[i, j])
t = -(L @ c)
for i in range(3):
    Mf[i][3] = float(t[i])
ob.matrix_world = Mf
bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
Lm = Matrix([[float(L[i, j]) for j in range(3)] for i in range(3)])
me.normals_split_custom_set([(Lm @ n).normalized() for n in ORIG_N])
me.update()


def front_facing():
    pc = [p for p in me.polygons if math.hypot(p.center.x, p.center.z) < 0.3 * R0 and p.center.y < 0]
    return sum(p.normal.y for p in pc) / max(len(pc), 1)


if front_facing() > 0:                   # the hub's faces must look out (-Y)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.flip_normals(); bpy.ops.object.mode_set(mode="OBJECT")
report = {"R0": R0, "tris_in": sum(len(p.vertices) - 2 for p in me.polygons)}

# ---- junk: small loose parts (after welding Tripo's UV seams by position) and the recipe's regions
P = np.array([v.co[:] for v in me.vertices])
key = np.round(P / (2e-4 * R0)).astype(np.int64)
_, wid = np.unique(key, axis=0, return_inverse=True); wid = wid.ravel()
par = np.arange(wid.max() + 1)


def find(a):
    while par[a] != a:
        par[a] = par[par[a]]; a = par[a]
    return a


for p in me.polygons:
    r0 = find(wid[p.vertices[0]])
    for v in p.vertices[1:]:
        r1 = find(wid[v])
        if r1 != r0:
            par[r1] = r0
froot = np.array([find(wid[p.vertices[0]]) for p in me.polygons])
ids, cnt = np.unique(froot, return_counts=True)
small = set(ids[cnt < spec.get("min_part", 0.02) * len(me.polygons)].tolist())
drop = [p.index for p in me.polygons if froot[p.index] in small]
for reg in spec.get("remove", []):
    for p in me.polygons:
        cx, cy, cz = p.center
        a = math.degrees(math.atan2(cz, cx))
        if (abs((a - reg["a"] + 180) % 360 - 180) <= reg["da"] and math.hypot(cx, cz) <= reg["r_max"] * R0
                and cy >= reg["y_min"] * R0):
            drop.append(p.index)
drop = sorted(set(drop))
bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[bm.faces[i] for i in drop], context="FACES")
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context="VERTS")
bm.to_mesh(me); bm.free(); me.update()
report["removed_faces"] = len(drop); report["loose_parts"] = len(small)


def corner_store():
    """Tripo's corner normals keyed by place, to put back after bmesh cuts (Blender re-shades split faces)"""
    from mathutils.kdtree import KDTree
    cnn = me.corner_normals
    rows = [(Vector(me.vertices[me.loops[li].vertex_index].co), Vector(p.normal), Vector(cnn[li].vector))
            for p in me.polygons for li in p.loop_indices]
    kd = KDTree(len(rows))
    for i, (co_, _fn, _n) in enumerate(rows):
        kd.insert(co_, i)
    kd.balance()
    return kd, rows


def corner_restore(kd, rows, tol):
    """each corner takes the stored normal at (or nearest) its vertex whose face faced most like its own face"""
    out = []
    for p in me.polygons:
        for li in p.loop_indices:
            co_ = me.vertices[me.loops[li].vertex_index].co
            near = kd.find_range(co_, tol) or [kd.find(co_)]
            best = max(near, key=lambda h: rows[h[1]][1].dot(p.normal) - h[2] / tol)
            out.append(rows[best[1]][2])
    me.normals_split_custom_set(out); me.update()


if spec.get("fill_holes", True):
    # Tripo leaves small holes (owner 11-20: two see-through spots at its valve stems, in its raw model too). Close
    # every open loop of up to fill_sides edges; the window openings are walled through-holes, not open loops.
    kd_h, rows_h = corner_store()
    bm = bmesh.new(); bm.from_mesh(me)
    # Tripo's mesh is split along every UV seam, so a seam is two open edges lying on each other: only an open
    # edge with no twin is a real hole's rim (filling seams stitched shards all over the ring, 11-20)
    def k_(e):
        a_, b_ = (tuple(round(c / (2e-4 * R0)) for c in v.co) for v in e.verts)
        return (a_, b_) if a_ <= b_ else (b_, a_)
    from collections import Counter
    open_ = [e for e in bm.edges if e.is_boundary]
    cnt_ = Counter(k_(e) for e in open_)
    bnd = [e for e in open_ if cnt_[k_(e)] == 1]
    res = bmesh.ops.holes_fill(bm, edges=bnd, sides=spec.get("fill_sides", 40))
    nf = len(res.get("faces", []))
    if nf:
        bmesh.ops.triangulate(bm, faces=res["faces"])
    bm.to_mesh(me); bm.free(); me.update()
    if nf:
        corner_restore(kd_h, rows_h, 0.006 * R0)
    report["holes_filled"] = nf

if spec.get("clamp_spikes", True):
    # Tripo's fringe: hair-thin spikes off the ring's edge and the barrel's back lip (owner 11-20 "messy"). Per slice
    # along the axle, any point further out than that slice's own outline (97th percentile + 2 mm-ish) is pulled
    # back onto it; along the axle, the back lip is clamped the same way. Real edges sit inside the outline.
    co_ = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co_); co_ = co_.reshape(-1, 3)
    r_ = np.hypot(co_[:, 0], co_[:, 2]); band = 0.012 * R0
    yb = np.floor((co_[:, 1] - co_[:, 1].min()) / band).astype(int)
    cap = np.zeros(yb.max() + 1)
    for i in range(len(cap)):
        s_ = yb == i
        cap[i] = np.percentile(r_[s_], 97) + 0.004 * R0 if s_.sum() > 20 else np.inf
    over = r_ > cap[yb]
    f_ = np.where(over, cap[yb] / np.maximum(r_, 1e-9), 1.0)
    co_[:, 0] *= f_; co_[:, 2] *= f_
    # nothing wider than the ring's own outer edge: Tripo's back lip came out wider and its fringe peeked out
    # all round the ring in a face view (owner 11-20 "messy")
    rr2 = np.hypot(co_[:, 0], co_[:, 2])
    front_ = co_[:, 1] < co_[:, 1].min() + 0.05 * R0
    rcap = np.percentile(rr2[front_], 99.5) + 0.002 * R0
    f2 = np.where(rr2 > rcap, rcap / np.maximum(rr2, 1e-9), 1.0)
    co_[:, 0] *= f2; co_[:, 2] *= f2
    over = over | (rr2 > rcap)
    ymx = np.percentile(co_[:, 1], 99.7) + 0.004 * R0
    back = co_[:, 1] > ymx
    co_[back, 1] = ymx
    me.vertices.foreach_set("co", co_.ravel()); me.update()
    report["spikes_clamped"] = int(over.sum() + back.sum())

if spec.get("window_slivers", True):
    # the windows are holes in the face plate: map where the plate's front is in (x, z), and delete every face
    # of the plate band whose centre sits well inside a hole (window walls sit on the hole's edge and stay)
    P_ = np.array([v.co[:] for v in me.vertices])
    rr_ = np.hypot(P_[:, 0], P_[:, 2])
    plate = [p for p in me.polygons if p.normal.y < -0.7 and 0.30 * R0 < math.hypot(p.center.x, p.center.z) < 0.80 * R0
             and p.center.y > float(P_[:, 1].min()) + 0.10 * R0]
    if plate:
        G = 0.012 * R0; N_ = int(2 * R0 / G) + 3
        occ = np.zeros((N_, N_), bool)
        for p in plate:                          # rasterise each plate face's footprint
            q = np.array([[me.vertices[v].co.x, me.vertices[v].co.z] for v in p.vertices])
            i0, j0 = np.floor((q.min(0) + R0) / G).astype(int); i1, j1 = np.ceil((q.max(0) + R0) / G).astype(int)
            occ[i0:i1 + 1, j0:j1 + 1] = True
        y_plate = float(np.median([p.center.y for p in plate]))
        grow = occ.copy()
        for _ in range(2):                       # two cells of margin round the plate
            g2 = grow.copy(); g2[1:] |= grow[:-1]; g2[:-1] |= grow[1:]; g2[:, 1:] |= grow[:, :-1]; g2[:, :-1] |= grow[:, 1:]
            grow = g2
        sl = []
        for p in me.polygons:
            cx, cy, cz = p.center; r_ = math.hypot(cx, cz)
            if not (0.36 * R0 < r_ < 0.78 * R0 and abs(cy - y_plate) < 0.10 * R0):
                continue
            i, j = int((cx + R0) / G), int((cz + R0) / G)
            if 0 <= i < N_ and 0 <= j < N_ and not grow[i, j]:
                sl.append(p.index)
        if sl:
            bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[bm.faces[i] for i in sl], context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
            bm.to_mesh(me); bm.free(); me.update()
        report["window_slivers"] = len(sl)

# ---- flatten: regions whose normal-map relief must go (a maker's lettering, marks on the hidden barrel).
#      Their faces' UV outlines go to make_wheels.py, which paints the normal map flat under them.
if spec.get("flatten"):
    uv0 = me.uv_layers.active.data
    polys = []
    for p in me.polygons:
        cx, cy, cz = p.center
        a = math.degrees(math.atan2(cz, cx)); r_ = math.hypot(cx, cz) / R0
        for reg in spec["flatten"]:
            if (abs((a - reg.get("a", 0) + 180) % 360 - 180) <= reg.get("da", 180) and reg.get("r_min", 0) <= r_ <= reg.get("r_max", 9)
                    and reg.get("y_min", -9) * R0 <= cy <= reg.get("y_max", 9) * R0):
                polys.append([[uv0[li].uv.x, uv0[li].uv.y] for li in p.loop_indices]); break
    report["flattened_faces"] = len(polys)
    # the relief itself: Tripo carves lettering shallowly into the mesh and bakes it into its corner normals.
    # "plane": press every vertex within plane_tol of the region's front plane onto it, normals straight out
    # (window edges and other real features sit deeper and stay); "radial": smooth cylinder normals (barrel).
    cnl = [Vector(n.vector) for n in me.corner_normals]
    moved = 0
    for reg in spec["flatten"]:
        if not (reg.get("plane") or reg.get("radial")):
            continue
        sel = [p for p in me.polygons
               if abs((math.degrees(math.atan2(p.center.z, p.center.x)) - reg.get("a", 0) + 180) % 360 - 180) <= reg.get("da", 180)
               and reg.get("r_min", 0) <= math.hypot(p.center.x, p.center.z) / R0 <= reg.get("r_max", 9)
               and reg.get("y_min", -9) * R0 <= p.center.y <= reg.get("y_max", 9) * R0]
        if reg.get("plane"):
            front = [p for p in sel if p.normal.y < -0.8]
            if not front:
                continue
            y0 = float(np.median([p.center.y for p in front]))
            tol = reg.get("plane_tol", 0.012) * R0
            vs = {v for p in sel for v in p.vertices if abs(me.vertices[v].co.y - y0) <= tol}
            for v in vs:
                me.vertices[v].co.y = y0
            moved += len(vs)
            for p in sel:
                if all(v in vs for v in p.vertices):
                    for li in p.loop_indices:
                        cnl[li] = Vector((0.0, -1.0, 0.0))
        if reg.get("radial"):
            for p in sel:
                for li in p.loop_indices:
                    v = me.vertices[me.loops[li].vertex_index].co
                    if cnl[li].x * v.x + cnl[li].z * v.z > 0:          # outward-facing barrel skin only
                        cnl[li] = Vector((v.x, 0.0, v.z)).normalized()
    me.normals_split_custom_set(cnl); me.update()
    report["relief_pressed_verts"] = moved
    if nrm_img is not None and polys:                # paint Tripo's normal map flat under them (renders see it too)
        Wn, Hn = nrm_img.size
        mask = np.zeros((Hn, Wn), bool)
        for poly in polys:
            q = np.array(poly) * [Wn, Hn]
            x0, y0 = np.floor(q.min(0)).astype(int); x1, y1 = np.ceil(q.max(0)).astype(int)
            x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, Wn - 1), min(y1, Hn - 1)
            if x1 < x0 or y1 < y0:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            for k in range(1, len(q) - 1):           # fan triangles
                (ax, ay), (bx, by), (cx_, cy_) = q[0], q[k], q[k + 1]
                d = (by - cy_) * (ax - cx_) + (cx_ - bx) * (ay - cy_)
                if abs(d) < 1e-12:
                    continue
                l1 = ((by - cy_) * (gx - cx_) + (cx_ - bx) * (gy - cy_)) / d
                l2 = ((cy_ - ay) * (gx - cx_) + (ax - cx_) * (gy - cy_)) / d
                ins = (l1 >= -0.02) & (l2 >= -0.02) & (1 - l1 - l2 >= -0.02)
                mask[y0:y1 + 1, x0:x1 + 1] |= ins
        for _ in range(2):                           # grow 2 texels over the seams
            m2 = mask.copy(); m2[1:] |= mask[:-1]; m2[:-1] |= mask[1:]; m2[:, 1:] |= mask[:, :-1]; m2[:, :-1] |= mask[:, 1:]
            mask = m2
        npx = np.empty(Wn * Hn * 4, np.float32); nrm_img.pixels.foreach_get(npx); npx = npx.reshape(Hn, Wn, 4)
        npx[mask, 0] = 0.5; npx[mask, 1] = 0.5; npx[mask, 2] = 1.0
        nrm_img.pixels.foreach_set(npx.ravel()); nrm_img.update()
        report["flattened_pct"] = float(mask.mean() * 100)

# ---- the ring's colour boundary cut ON the line: a plane at the ring's depth (its outer side) and a circle at its
#      inner radius, so the paint edge is a clean line, not Tripo's irregular triangles (exact cuts rule)
if spec.get("clean_ring", True):
    kd_, rows_ = corner_store()
    P_ = np.array([v.co[:] for v in me.vertices]); yf_ = float(P_[:, 1].min())
    RR, RD = spec.get("ring_r", 0.80) * R0, spec.get("ring_d", 0.08) * R0
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, yf_ + RD, 0), plane_no=(0, 1, 0))
    # circle: split every front-band edge that crosses r = RR at the crossing, then join the two new points per face
    newv = set()
    for e in list(bm.edges):
        a_, b_ = e.verts[0].co, e.verts[1].co
        if max(a_.y, b_.y) > yf_ + RD + 1e-6:
            continue
        ra, rb = math.hypot(a_.x, a_.z), math.hypot(b_.x, b_.z)
        if (ra - RR) * (rb - RR) >= 0:
            continue
        lo_t, hi_t = 0.0, 1.0                    # bisection on the segment for r = RR
        for _ in range(30):
            m_ = (lo_t + hi_t) / 2; q = a_.lerp(b_, m_)
            if (math.hypot(q.x, q.z) - RR) * (ra - RR) > 0:
                lo_t = m_
            else:
                hi_t = m_
        ne, nv = bmesh.utils.edge_split(e, e.verts[0], (lo_t + hi_t) / 2)
        newv.add(nv)
    for f in list(bm.faces):
        vs = [v for v in f.verts if v in newv]
        if len(vs) == 2 and not any(e for e in vs[0].link_edges if e.other_vert(vs[0]) is vs[1]):
            bmesh.ops.connect_verts(bm, verts=vs)
    bm.to_mesh(me); bm.free(); me.update()
    corner_restore(kd_, rows_, 0.004 * R0)
    report["ring_cut_points"] = len(newv)

# ---- zones per face
W_, H_ = alb_img.size
px = np.empty(W_ * H_ * 4, np.float32); alb_img.pixels.foreach_get(px); px = px.reshape(H_, W_, 4)
uvl = me.uv_layers.active.data
P = np.array([v.co[:] for v in me.vertices]); y_front = float(P[:, 1].min())
RING_R, RING_D = spec.get("ring_r", 0.80) * R0, spec.get("ring_d", 0.08) * R0
zone = []
for p in me.polygons:
    u = sum(uvl[li].uv.x for li in p.loop_indices) / p.loop_total
    v = sum(uvl[li].uv.y for li in p.loop_indices) / p.loop_total
    r_, g_, b_ = px[min(H_ - 1, max(0, int(v * H_))), min(W_ - 1, max(0, int(u * W_))), :3]
    on_ring = math.hypot(p.center.x, p.center.z) >= RING_R and p.center.y <= y_front + RING_D
    goldish = (r_ + g_) / 2 - b_ > 0.08 and r_ > 0.25          # the photo's zinc-yellow bolts
    zone.append("bolt" if on_ring and goldish else ("ring" if on_ring else "body"))
zone = np.array(zone)
report["zones"] = {z: int((zone == z).sum()) for z in ("ring", "bolt", "body")}
ringv = np.unique(np.concatenate([list(me.polygons[i].vertices) for i in np.nonzero(zone == "ring")[0]]))
face_y0 = float(np.percentile(P[ringv, 1], 5))        # the ring's flat front, under the bolt heads
bolt_h0 = face_y0 - y_front

# ---- materials: body / ring / bolt (solid colours in game; Tripo's normal map + baked AO carry the detail)
me.materials.clear()
def mk(name, rgb, metal, rough):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*[(c / 255) ** 2.2 for c in rgb], 1)
    b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    if nrm_img is not None:                             # renders: Tripo's normal map on every zone
        tn = m.node_tree.nodes.new("ShaderNodeTexImage"); tn.image = nrm_img
        nm = m.node_tree.nodes.new("ShaderNodeNormalMap")
        m.node_tree.links.new(tn.outputs["Color"], nm.inputs["Color"]); m.node_tree.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    me.materials.append(m)
    return len(me.materials) - 1
I_BODY = mk(MATN["trim"], spec.get("body_rgb", [22, 22, 24]), 0.0, 0.45)
I_RING = mk(MATN["paint"], spec["rgb"][0], 0.0, 0.3)
I_BOLT = mk(MATN.get("bolt", MATN["trim"] + "_bolt"), spec.get("bolt_rgb", [196, 178, 112]), 1.0, 0.3)
for p, z in zip(me.polygons, zone):
    p.material_index = {"body": I_BODY, "ring": I_RING, "bolt": I_BOLT}[z]

# ---- AO onto Tripo's UVs (the shading map's blue channel), and Tripo's normal map out for make_wheels.py
if spec.get("ao_png"):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.samples = 48; sc.cycles.device = "CPU"; sc.render.bake.margin = 8
    sc.world = sc.world or bpy.data.worlds.new("ao"); sc.world.light_settings.distance = 0.06 * R0
    S = spec.get("ao_size", 2048)
    aoi = bpy.data.images.new("ao", S, S, alpha=False, float_buffer=True); aoi.colorspace_settings.name = "Non-Color"
    for mt in me.materials:
        n = mt.node_tree.nodes.new("ShaderNodeTexImage"); n.image = aoi; mt.node_tree.nodes.active = n
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.object.bake(type="AO")
    for mt in me.materials:
        for n in list(mt.node_tree.nodes):
            if n.type == "TEX_IMAGE" and n.image is aoi:
                mt.node_tree.nodes.remove(n)
    aoi.filepath_raw = spec["ao_png"]; aoi.file_format = "PNG"; aoi.save()
if spec.get("nrm_png") and nrm_img is not None:
    nrm_img.filepath_raw = spec["nrm_png"]; nrm_img.file_format = "PNG"; nrm_img.save()
report["has_normal_map"] = nrm_img is not None

# ---- size: radius uniformly to R; along the axle the face keeps its depth (scaled with R), the barrel stretches
#      so the back meets the class's inner face (the Abrams rule: never push the face into the wheel)
R, YF, YB = spec["R"], spec["y_face"], spec["y_back"]
k = R / R0
P = np.array([v.co[:] for v in me.vertices]); ymax = float(P[:, 1].max())
r_all = np.hypot(P[:, 0], P[:, 2])
FD = float(np.percentile(P[r_all < 0.8 * R0, 1], 95)) - face_y0 + 0.02 * R0   # the face's own depth
FD = min(FD, (ymax - face_y0) * 0.9)
tail = ymax - (face_y0 + FD)
kb = ((YB - YF) / k - FD) / tail if tail > 1e-6 else 1.0
kb = min(kb, spec.get("max_stretch", 1.25))          # owner 11-20 "really messy": the barrel stays near Tripo's own
for v in me.vertices:
    d = v.co.y - face_y0
    d2 = d if d <= FD else FD + (d - FD) * kb
    v.co = Vector((v.co.x * k, YF + d2 * k, v.co.z * k))
me.update()
report["face_depth"] = FD * k; report["barrel_stretch"] = kb; report["bolt_h"] = bolt_h0 * k

# ---- centre cap: a closed dome in the bore, seated on the hub's front
if spec.get("cap"):
    C = spec["cap"]
    bm = bmesh.new(); bm.from_mesh(me)
    uvc = bm.loops.layers.uv.active
    P = np.array([v.co[:] for v in me.vertices]); r_all = np.hypot(P[:, 0], P[:, 2])
    hub = (r_all < 0.42 * R) & (P[:, 1] < YF + 0.6 * (YB - YF))
    bore = float(np.percentile(r_all[hub], 1))                     # the bore's radius
    rc = C.get("r", 1.06) * bore
    near = hub & (r_all > bore) & (r_all < bore + 0.08 * R)
    lip = float(np.percentile(P[near, 1], 10)) - 0.004               # just proud of the hub pad
    seat = lip + C.get("seat", 0.06)
    dome = C.get("dome", 0.08) * R
    I_CAP = mk(MATN.get("cap", MATN["trim"] + "_cap"), spec.get("cap_rgb", [16, 16, 18]), 0.0, 0.15)
    SEG = 64
    prof = [(rc, seat), (rc, lip), (rc * 0.95, lip - 0.15 * dome)]
    for t_ in range(1, 7):
        u = t_ / 6
        prof.append((rc * 0.95 * math.cos(u * math.pi / 2), lip - 0.15 * dome - 0.85 * dome * math.sin(u * math.pi / 2)))
    rings = [[bm.verts.new((rr_ * math.cos(2 * math.pi * i / SEG), yy, rr_ * math.sin(2 * math.pi * i / SEG)))
              for i in range(SEG)] if rr_ > 1e-6 else [bm.verts.new((0, yy, 0))] for rr_, yy in prof]
    new = []
    for kk in range(len(rings) - 1):
        a_, b_ = rings[kk], rings[kk + 1]
        for i in range(SEG):
            f = bm.faces.new((a_[i], b_[0], a_[(i + 1) % SEG]) if len(b_) == 1 else
                             (a_[i], b_[i], b_[(i + 1) % SEG], a_[(i + 1) % SEG]))
            new.append(f)
    new.append(bm.faces.new(rings[0]))
    for f in new:
        f.material_index = I_CAP
        for l_ in f.loops:
            l_[uvc].uv = (0.999, 0.999)
    bmesh.ops.recalc_face_normals(bm, faces=new)
    cnn = [n.vector.copy() for n in me.corner_normals]                 # keep Tripo's normals on the rim
    nloops_old = len(me.loops)
    bm.to_mesh(me); bm.free(); me.update()
    capfaces = [p for p in me.polygons if p.material_index == I_CAP]
    front = min(capfaces, key=lambda p: p.center.y)
    if front.normal.y > 0:
        for p in capfaces:
            p.flip()
    me.update()
    full = [n.vector.copy() for n in me.corner_normals]
    full[:nloops_old] = cnn
    for p in capfaces:
        for li in p.loop_indices:
            full[li] = p.normal.copy()
    me.normals_split_custom_set(full); me.update()
    report["cap"] = {"bore": bore, "r": rc, "lip": lip, "dome": dome}

P = np.array([v.co[:] for v in me.vertices])
report["lo"] = P.min(0).tolist(); report["hi"] = P.max(0).tolist()
report["tris"] = sum(len(p.vertices) - 2 for p in me.polygons)
ob.name = "rim"; me.name = "rim"

for key, rgb in zip(spec["colours"], spec["rgb"]):
    me.materials[I_RING].name = f'{MATN["paint"]}_{key}'
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=f'{spec["fbx_dir"]}/{spec["name"]}_{key}.fbx', use_selection=True,
                             path_mode="STRIP", embed_textures=False, bake_anim=False, add_leaf_bones=False,
                             axis_forward="Y", axis_up="Z", apply_unit_scale=False, global_scale=1.0,
                             object_types={"MESH"}, mesh_smooth_type="FACE")
report["materials"] = [m.name for m in me.materials]

if spec.get("renders"):
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import render_blender
    render_blender.render(spec, ob, me.materials[I_RING], R)

print("REPORT " + json.dumps(report))

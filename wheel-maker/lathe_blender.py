"""Blender (-b -P lathe_blender.py -- spec.json): one lathed rim, exported once per colour.

Run by make_wheels.py. Units = tyre units (Radius 1). Axle along Blender Y; the OUTSIDE of the wheel
faces -Y (= engine -Z, proven 11-16), so no turn is needed. Each band of the profile is its own zone,
so paint and trim lines are exact.

spec: {"loop": [[r, y, zone], ...] (profiles.resolve), "R", "y_face", "segments",
       "bolts", "bolt_ring", "bolt_r", "bolt_h", "materials": {zone: base material name},
       "colours": [key, ...], "rgb": [[r,g,b], ...], "trim_rgb", "name", "fbx_dir", "renders" (optional)}
Exports <fbx_dir>/<name>_<key>.fbx: one object "rim", materials <trim>, <back>, <paint>_<key>.
Prints REPORT {...} (bounds, tris) as its last line.
"""
import json
import math
import re
import sys

from pathlib import Path

import bpy
import bmesh
from mathutils import Vector

spec = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
R, D = spec["R"], spec["y_face"]
SEG = spec.get("segments", 128)
LOOP = [tuple(p) for p in spec["loop"]]
MATN = spec["materials"]                      # {"paint": ..., "trim": ..., "back": ...}

bpy.ops.wm.read_factory_settings(use_empty=True)

me = bpy.data.meshes.new("rim")
ob = bpy.data.objects.new("rim", me)
bpy.context.scene.collection.objects.link(ob)
mats = {}
HUB_ZONES = {"hub": ((0.13, 0.13, 0.12), 0.6, 0.6), "chrome": ((0.6, 0.6, 0.62), 1.0, 0.15), "dial": ((0.6, 0.35, 0.05), 0.5, 0.4)}
for z in ("trim", "back", "paint", "bolt", "cap", *(HUB_ZONES if spec.get("hubs") else ())):     # bolt / cap: own materials only when the recipe colours them
    if z not in MATN or (z == "cap" and spec.get("hubs")):
        continue
    m = bpy.data.materials.new(MATN[z]); m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    col, met, rough = {"trim": ((0.80, 0.80, 0.82), 1.0, 0.06), "back": ((0.03, 0.03, 0.03), 0.0, 0.55),
                       "paint": ((0.50, 0.85, 0.82), 0.0, 0.15), "bolt": ((0.75, 0.68, 0.45), 1.0, 0.25),
                       "cap": ((0.03, 0.03, 0.03), 0.0, 0.3), **HUB_ZONES}[z]
    if spec.get(f"{z}_rgb") and z in ("bolt", "cap"):          # the recipe's own colour (renders)
        col = tuple((c / 255) ** 2.2 for c in spec[f"{z}_rgb"])
    p.inputs["Base Color"].default_value = (*col, 1); p.inputs["Metallic"].default_value = met
    p.inputs["Roughness"].default_value = rough
    me.materials.append(m); mats[z] = len(me.materials) - 1

bm = bmesh.new()
uvl = bm.loops.layers.uv.new("UVMap")
# UVs: u = angle round the axle, v = distance along the profile in 0..0.95; bolts get 0.96..1.
pts = LOOP + [LOOP[0]]
arc = [0.0]
for k in range(len(pts) - 1):
    (r0, y0, _a), (r1, y1, _b) = pts[k], pts[k + 1]
    arc.append(arc[-1] + (0.0 if (r0 < 1e-6 and r1 < 1e-6) else math.hypot(r1 - r0, y1 - y0)))
VS = [0.95 * x / arc[-1] for x in arc]


def face_uv(f, ks, iis):
    for loop, k, i in zip(f.loops, ks, iis):
        loop[uvl].uv = (i / SEG, VS[k])


PRS = spec.get("poly_rings") or []        # 11-22 Cybertruck aero cover: flat facets; profile rings inside r_range
                                           # become regular polygons (corner radius = the profile radius)


def ring_r(r, a):
    for pr_ in PRS:
        if pr_["r_range"][0] * R - 1e-9 <= r <= pr_["r_range"][1] * R + 1e-9:
            n_, ph_ = pr_["sides"], pr_.get("phase", 0.0)
            phi = ((a - ph_) % (2 * math.pi / n_)) - math.pi / n_
            return r * math.cos(math.pi / n_) / math.cos(phi)
    return r


rings = []
for r, y, _z in LOOP:
    ring = []
    for i in range(SEG if r > 1e-6 else 1):
        a = 2 * math.pi * i / SEG
        rr_ = ring_r(r, a)
        ring.append(bm.verts.new((rr_ * math.cos(a), y, rr_ * math.sin(a))))
    rings.append(ring)
n = len(LOOP)
for k in range(n - 1):
    a_, b_ = rings[k], rings[k + 1]
    if len(a_) == 1 and len(b_) == 1:   # front centre -> back centre: no band
        continue
    zone = LOOP[k + 1][2]
    for i in range(SEG):
        if len(a_) == 1:
            f = bm.faces.new((a_[0], b_[i], b_[(i + 1) % SEG])); face_uv(f, (k, k + 1, k + 1), (i + 0.5, i, i + 1))
        elif len(b_) == 1:
            f = bm.faces.new((a_[i], b_[0], a_[(i + 1) % SEG])); face_uv(f, (k, k + 1, k), (i, i + 0.5, i + 1))
        else:
            f = bm.faces.new((a_[i], b_[i], b_[(i + 1) % SEG], a_[(i + 1) % SEG]))
            face_uv(f, (k, k + 1, k + 1, k), (i, i, i + 1, i + 1))
        f.material_index = mats[zone]
a_, b_ = rings[-1], rings[0]            # close the back to the outer start
for i in range(SEG):
    f = bm.faces.new((a_[i], b_[i], b_[(i + 1) % SEG], a_[(i + 1) % SEG])); f.material_index = mats[LOOP[0][2]]
    face_uv(f, (n - 1, n, n, n - 1), (i, i, i + 1, i + 1))

BOLT = mats.get("bolt", mats["trim"])
CAP = mats.get(spec.get("cap_zone", "cap"), mats["trim"])


def outward(mesh):
    """the rim's outer face must point -Y (outside). Decided by the whole outer skin, area-weighted: every polygon in the
    outermost 1.5 cm of the front votes with normal.y x area (11-26: the old test used the ONE polygon nearest the centre;
    on a capped, windowed beadlock that was a cap or window wall, it voted wrong and the Raven's rims came out inside out)"""
    y0 = min(p.center.y for p in mesh.polygons)
    vote = sum(p.normal.y * p.area for p in mesh.polygons if p.center.y < y0 + .015)
    if vote > 0:
        mesh.flip_normals()


def chaikin(pts, it=2):
    for _ in range(it):
        out = []
        for k in range(len(pts)):
            a, b = pts[k], pts[(k + 1) % len(pts)]
            out += [(0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]),
                    (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])]
        pts = out
    return pts


if spec.get("windows"):
    # spoke windows (owner 11-20, the Raceline-style beadlock): trapezoids, wide end out, corners rounded,
    # cut through the face plate with an exact boolean; the cut walls take the body (trim) material
    # one window family, or a list of them (11-22 the Cybertruck Core wheel: 3 families of 7); a family whose cutter
    # stops short of the back (dy1) is a blind pocket (the aero cover's channels)
    WL = spec["windows"] if isinstance(spec["windows"], list) else [spec["windows"]]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free(); me.update(); outward(me)
    cut = bpy.data.meshes.new("cut"); cb = bmesh.new()
    for Wd in WL:
      ri, ro, ai, ao = (Wd.get("r_in", 0) * R, Wd.get("r_out", 0) * R, Wd.get("a_in", 0), Wd.get("a_out", 0))
      # inner arc (-ai .. +ai), then the outer arc back (+ao .. -ao): one closed outline in (r, angle)
      if Wd.get("outline"):                # a traced outline (measure_rim_blender.py): one side out, the other back
        ol = Wd["outline"]
        poly = [(rr * R, -h) for rr, h in ol] + [(rr * R, h) for rr, h in reversed(ol)]
      else:
        poly = [(ri, -ai + 2 * ai * t / 3) for t in range(4)] + [(ro, ao - 2 * ao * t / 6) for t in range(7)]
      poly = chaikin([(r * math.cos(a), r * math.sin(a)) for r, a in poly], Wd.get("round", 2))
      y0, y1 = D + Wd["dy0"], D + Wd["dy1"]
      for j in range(Wd["count"]):
        th = 2 * math.pi * j / Wd["count"] + Wd.get("phase", 0.0)
        c, s = math.cos(th), math.sin(th)
        ring = [(x * c - z * s, x * s + z * c) for x, z in poly]
        lo_ = [cb.verts.new((x, y0, z)) for x, z in ring]; hi_ = [cb.verts.new((x, y1, z)) for x, z in ring]
        if Wd.get("bevel"):
            # 11-22 owner "you are cutting away the beveled edges": the outline is the SEE-THROUGH opening; the face
            # edge of the bevel is that outline grown by bevel*R all round (normal offset, windows are convex), and
            # the cut slopes from it (bevel_dy[0]) down to the see-through outline (bevel_dy[1], rim radii)
            n_ = len(ring); bw = Wd["bevel"] * R
            mx_ = sum(x for x, _z in ring) / n_; mz_ = sum(z for _x, z in ring) / n_

            def grown(k):
                (ax, az), (bx, bz) = ring[k - 1], ring[(k + 1) % n_]
                tx, tz = bx - ax, bz - az; ln = math.hypot(tx, tz) or 1.0
                nx, nz = tz / ln, -tx / ln
                if nx * (ring[k][0] - mx_) + nz * (ring[k][1] - mz_) < 0:      # point it outward
                    nx, nz = -nx, -nz
                return ring[k][0] + nx * bw, ring[k][1] + nz * bw
            ya, yb = D + Wd["bevel_dy"][0] * R, D + Wd["bevel_dy"][1] * R
            for v in lo_:
                cb.verts.remove(v)
            G_ = [grown(k) for k in range(n_)]
            lo_ = [cb.verts.new((x, y0, z)) for x, z in G_]
            ma = [cb.verts.new((x, ya, z)) for x, z in G_]
            mb = [cb.verts.new((x, yb, z)) for x, z in ring]
            for A_, B_ in ((lo_, ma), (ma, mb), (mb, hi_)):
                for k in range(n_):
                    cb.faces.new((A_[k], A_[(k + 1) % n_], B_[(k + 1) % n_], B_[k]))
        elif Wd.get("taper"):
            # 11-22 Cybertruck Core: spokes are ridges, their sides slope down into the windows. The cut is the
            # traced outline at the face (taper_dy[0]) and shrinks by taper*R by taper_dy[1] (both rim radii
            # behind the outer face): the spoke tops stay narrow, the sides slope, like the photo.
            n_ = len(ring); tp = Wd["taper"] * R
            # narrow ACROSS the window only, in proportion (sides can never cross, the tips stay put): in the
            # window's own frame (x along its spoke line, z across) z shrinks so the widest point loses taper*R
            zmax = max(abs(z) for _x, z in poly) or 1.0
            kz = max(0.0, 1.0 - tp / zmax)
            small = [(x, z * kz) for x, z in poly]

            def inset(k):
                x, z = small[k]
                return x * c - z * s, x * s + z * c
            ya, yb = D + Wd["taper_dy"][0] * R, D + Wd["taper_dy"][1] * R
            ma = [cb.verts.new((x, ya, z)) for x, z in ring]
            mb = [cb.verts.new((*(lambda p: (p[0], yb, p[1]))(inset(k)),)) for k in range(n_)]
            hi2 = [cb.verts.new((*(lambda p: (p[0], y1, p[1]))(inset(k)),)) for k in range(n_)]
            for v in hi_:
                cb.verts.remove(v)
            hi_ = hi2
            for A_, B_ in ((lo_, ma), (ma, mb), (mb, hi_)):
                for k in range(n_):
                    cb.faces.new((A_[k], A_[(k + 1) % n_], B_[(k + 1) % n_], B_[k]))
        else:
            for k in range(len(ring)):
                cb.faces.new((lo_[k], lo_[(k + 1) % len(ring)], hi_[(k + 1) % len(ring)], hi_[k]))
        # caps as triangle fans from the window's centre (owner 11-20 "closer": one ~290-corner cap per end, slightly
        # concave at the corners, came out of the exact boolean lopsided)
        mx = sum(x for x, _z in ring) / len(ring); mz = sum(z for _x, z in ring) / len(ring)
        cl, ch = cb.verts.new((mx, y0, mz)), cb.verts.new((mx, y1, mz))
        for k in range(len(ring)):
            cb.faces.new((cl, lo_[(k + 1) % len(ring)], lo_[k])); cb.faces.new((ch, hi_[k], hi_[(k + 1) % len(ring)]))
    bmesh.ops.recalc_face_normals(cb, faces=cb.faces)
    cb.to_mesh(cut); cb.free()
    # the cut walls take the trim colour, or the dark back colour with "walls": "back" (11-22 Cybertruck Core: in
    # the photo the window walls read dark, so the openings read at their full size)
    wm_ = next((w["mat"] for w in WL if w.get("mat") in mats), None)       # "mat": the zone the cut walls take
    cut.materials.append(me.materials[mats[wm_ or ("back" if any(w.get("walls") == "back" for w in WL) else "trim")]])
    co = bpy.data.objects.new("cut", cut); bpy.context.scene.collection.objects.link(co)
    mod = ob.modifiers.new("windows", "BOOLEAN"); mod.operation = "DIFFERENCE"; mod.object = co
    mod.solver = "EXACT"; mod.material_mode = "TRANSFER"
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(co); bpy.data.meshes.remove(cut)
    bm = bmesh.new(); bm.from_mesh(me)
    uvl = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")

if spec.get("pocket"):
    # 11-22 owner "you are neglecting the hexagonal centercap area": a regular N-sided pocket sunk into the hub
    # (the Cybertruck Core wheel: 7 sides, a corner at each spoke root), with a bevelled edge like the windows.
    # spec: sides, r (corner radius, x R), phase (rad), bevel (x R), dy0 / dy_face / dy_floor (tyre units, D-relative)
    Pk = spec["pocket"]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free(); me.update(); outward(me)
    nS, rc, ph0 = Pk["sides"], Pk["r"] * R, Pk.get("phase", 0.0)
    inr = rc * math.cos(math.pi / nS); bw = Pk.get("bevel", 0.0) * R
    grow = (inr + bw) / inr                              # a regular polygon grown by bw along its side normals
    base = [(rc * math.cos(ph0 + 2 * math.pi * k / nS), rc * math.sin(ph0 + 2 * math.pi * k / nS)) for k in range(nS)]
    pm = bpy.data.meshes.new("pocket"); pb = bmesh.new()
    ys = [(D + Pk["dy0"], grow), (D + Pk["dy_face"], grow), (D + Pk["dy_face"] + bw, 1.0), (D + Pk["dy_floor"], 1.0)]
    rings_ = [[pb.verts.new((x * g, y, z * g)) for x, z in base] for y, g in ys]
    for A_, B_ in zip(rings_[:-1], rings_[1:]):
        for k in range(nS):
            pb.faces.new((A_[k], A_[(k + 1) % nS], B_[(k + 1) % nS], B_[k]))
    for rg in (rings_[0], rings_[-1]):
        cvert = pb.verts.new((0.0, rg[0].co.y, 0.0))
        for k in range(nS):
            pb.faces.new((cvert, rg[k], rg[(k + 1) % nS]))
    bmesh.ops.recalc_face_normals(pb, faces=pb.faces)
    pb.to_mesh(pm); pb.free()
    pm.materials.append(me.materials[mats.get(Pk.get("mat", "trim"), mats["trim"])])
    po = bpy.data.objects.new("pocket", pm); bpy.context.scene.collection.objects.link(po)
    mod = ob.modifiers.new("pocket", "BOOLEAN"); mod.operation = "DIFFERENCE"; mod.object = po
    mod.solver = "EXACT"; mod.material_mode = "TRANSFER"
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(po); bpy.data.meshes.remove(pm)
    bm = bmesh.new(); bm.from_mesh(me)
    uvl = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")


def hex_heads(count, ring, rad, h, y, mat, v, phase=0.5, sides=6):
    """count hex heads on a circle (ring, rad fractions of R) seated at depth y, h proud of it"""
    for j in range(count):
        a = 2 * math.pi * (j + phase) / count
        c = Vector((R * ring * math.cos(a), y, R * ring * math.sin(a)))
        top, bot = [], []
        for i in range(sides):
            t = a + math.pi / sides + 2 * math.pi * i / sides
            off = Vector((R * rad * math.cos(t), 0, R * rad * math.sin(t)))
            bot.append(bm.verts.new(c + off + Vector((0, 0.004, 0))))
            top.append(bm.verts.new(c + off * 0.92 + Vector((0, -h, 0))))
        for i in range(sides):
            f = bm.faces.new((bot[i], bot[(i + 1) % sides], top[(i + 1) % sides], top[i])); f.material_index = mat
            for loop in f.loops:
                loop[uvl].uv = ((j + 0.5) / count, v)
        f = bm.faces.new(top); f.material_index = mat
        for loop in f.loops:
            loop[uvl].uv = ((j + 0.5) / count, v + 0.02)


if spec.get("lugs"):                    # lug nuts on the hub face
    L = spec["lugs"]
    hex_heads(L["count"], L["ring"], L["r"], L["h"], D + L["dy"], mats.get(L.get("mat"), BOLT), 0.93, phase=L.get("phase", 0.0), sides=L.get("sides", 6))

if spec.get("studs"):                   # a ring of clamp bolts on the disc (GAZ-66 style)
    L = spec["studs"]
    hex_heads(L["count"], L["ring"], L["r"], L["h"], D + L["dy"], mats.get(L.get("mat"), mats["paint"]), 0.93)

if spec.get("cap"):                     # centre cap: a closed dome sitting in the bore
    C = spec["cap"]; rc = C["r"] * R
    CS = C.get("sides")                 # a flat-faceted pyramid with that many sides (corners at "phase")
    if CS:
        prof = [(rc, D + C["dy_base"]), (rc, D + C["dy_lip"]), (0.0, D + C["dy_lip"] - C["dome"])]
    else:
        prof = [(rc, D + C["dy_base"]), (rc, D + C["dy_lip"]), (rc * 0.96, D + C["dy_lip"] - 0.006)]
        for t in range(1, 7):               # dome
            u = t / 6
            prof.append((rc * 0.96 * math.cos(u * math.pi / 2), D + C["dy_lip"] - 0.006 - (C["dome"] * math.sin(u * math.pi / 2))))
    NS = CS or SEG
    cph = C.get("phase", 0.0) if CS else 0.0
    cr = []
    for r_, y_ in prof:
        cr.append([bm.verts.new((r_ * math.cos(cph + 2 * math.pi * i / NS), y_, r_ * math.sin(cph + 2 * math.pi * i / NS)))
                   for i in range(NS)] if r_ > 1e-6 else [bm.verts.new((0, y_, 0))])
    for k in range(len(cr) - 1):
        a_, b_ = cr[k], cr[k + 1]
        for i in range(NS):
            if len(b_) == 1:
                f = bm.faces.new((a_[i], a_[(i + 1) % NS], b_[0]))
            else:
                f = bm.faces.new((a_[i], a_[(i + 1) % NS], b_[(i + 1) % NS], b_[i]))
            f.material_index = CAP
            for loop in f.loops:
                loop[uvl].uv = (i / NS, 0.90)
    f = bm.faces.new(cr[0][::-1]); f.material_index = CAP      # closed back

if spec.get("bars"):
    # 11-22 Cybertruck aero cover: raised radial bars of constant width with bevelled top edges, following a depth
    # path along the radius. spec: count, phase (rad), width, bevel, depth (all x R), path [[r, dy], ...] (top
    # surface, dy x R behind the outer face D), sink (how far the bottom goes below the top), zone
    Bs = spec["bars"]; hw = Bs["width"] * R / 2; bv = Bs.get("bevel", 0.0) * R; sk = Bs.get("sink", 0.08) * R
    BZ = mats.get(Bs.get("zone", "trim"), mats["trim"])
    for j in range(Bs["count"]):
        th = Bs.get("phase", 0.0) + 2 * math.pi * j / Bs["count"]
        u = Vector((math.cos(th), 0, math.sin(th))); v = Vector((-math.sin(th), 0, math.cos(th)))
        secs = []
        for rr_, dy_ in Bs["path"]:
            y_t = D + dy_ * R
            c0 = u * (rr_ * R)
            secs.append([bm.verts.new(c0 - v * hw + Vector((0, y_t + sk, 0))), bm.verts.new(c0 - v * (hw - bv) + Vector((0, y_t, 0))),
                         bm.verts.new(c0 + v * (hw - bv) + Vector((0, y_t, 0))), bm.verts.new(c0 + v * hw + Vector((0, y_t + sk, 0)))])
            # the bevel: the top is narrower by bv each side and the sides slope down to full width
        for A_, B_ in zip(secs[:-1], secs[1:]):
            for k in range(3):
                f = bm.faces.new((A_[k], A_[k + 1], B_[k + 1], B_[k])); f.material_index = BZ
                for loop in f.loops:
                    loop[uvl].uv = (0.5, 0.92)
        for s_ in (secs[0], secs[-1][::-1]):
            f = bm.faces.new(s_[::-1]); f.material_index = BZ
            for loop in f.loops:
                loop[uvl].uv = (0.5, 0.92)

NB = spec.get("bolts", 0)
RB, HB = R * spec.get("bolt_r", 0.0), spec.get("bolt_h", 0.0)
for j in range(NB):                     # hex bolt heads standing proud of the face
    a = 2 * math.pi * (j + spec.get("bolt_phase", 0.5)) / NB
    c = Vector((R * spec["bolt_ring"] * math.cos(a), D, R * spec["bolt_ring"] * math.sin(a)))
    top, bot = [], []
    for i in range(6):
        t = a + math.pi / 6 + 2 * math.pi * i / 6
        off = Vector((RB * math.cos(t), 0, RB * math.sin(t)))
        bot.append(bm.verts.new(c + off + Vector((0, 0.004, 0))))
        top.append(bm.verts.new(c + off * 0.92 + Vector((0, -HB, 0))))
    for i in range(6):
        f = bm.faces.new((bot[i], bot[(i + 1) % 6], top[(i + 1) % 6], top[i])); f.material_index = BOLT
        for loop in f.loops:
            loop[uvl].uv = ((j + 0.5) / NB, 0.97)
    f = bm.faces.new(top); f.material_index = BOLT
    for loop in f.loops:
        loop[uvl].uv = ((j + 0.5) / NB, 0.99)

bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(me); bm.free()
me.update()
outward(me)
for p in me.polygons:
    p.use_smooth = True
me.set_sharp_from_angle(angle=math.radians(spec.get("sharp_angle", 40)))     # 11-22 aero cover: 20 keeps its facets flat

parts = [ob]
if spec.get("save_rear"):               # dual rear, first pass: only the rear pair's body with its hub, kept for pass two
    spec["hubs"]["front"] = spec["hubs"]["rear"]
if spec.get("hubs"):                    # two models in one mesh: rim_front / rim_back (the game picks by axle)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hub_blender
    Hb = spec["hubs"]
    base = me.copy(); parts = []
    for nm, kind in (("rim_front", Hb["front"]), ("rim_back", Hb["rear"])):
        hm = hub_blender.build(kind, Hb["r"], D + Hb["dy_mouth"], D + Hb["dy_floor"], {z: me.materials[mats[z]] for z in ("hub", "chrome", "dial", "back")})
        body = bpy.data.objects.new(nm, base.copy()); ho = bpy.data.objects.new("h", hm)
        for o_ in (body, ho):
            bpy.context.scene.collection.objects.link(o_)
        bpy.ops.object.select_all(action="DESELECT"); body.select_set(True); ho.select_set(True)
        bpy.context.view_layer.objects.active = body; bpy.ops.object.join()
        body.data.name = nm; parts.append(body)
    bpy.data.objects.remove(ob); ob = parts[0]; me = ob.data
if spec.get("save_rear"):
    bpy.data.libraries.write(spec["save_rear"], {parts[1].data})
    print("REPORT {}")
    sys.exit(0)
if spec.get("rear_blend"):              # second pass: the rear pair's own body in place of the copy
    with bpy.data.libraries.load(spec["rear_blend"]) as (src, dst):
        dst.meshes = list(src.meshes)
    rm = dst.meshes[0]
    own = {m.name: m for m in me.materials}
    for i, m in enumerate(rm.materials):
        rm.materials[i] = own[re.sub(r"[.][0-9]{3}$", "", m.name)]
    parts[1].data = rm
    rm.name = "rim_back"
vs_ = [v for o_ in parts for v in o_.data.vertices]
lo = [min(v.co[i] for v in vs_) for i in range(3)]
hi = [max(v.co[i] for v in vs_) for i in range(3)]
report = {"lo": lo, "hi": hi, "verts": len(me.vertices), "tris": sum(len(p.vertices) - 2 for o_ in parts for p in o_.data.polygons)}

for key in spec["colours"]:
    me.materials[mats["paint"]].name = f'{MATN["paint"]}_{key}'
    bpy.ops.object.select_all(action="DESELECT")
    for o_ in parts:
        o_.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.fbx(filepath=f'{spec["fbx_dir"]}/{spec["name"]}_{key}.fbx', use_selection=True,
                             path_mode="STRIP", embed_textures=False, bake_anim=False, add_leaf_bones=False,
                             axis_forward="Y", axis_up="Z", apply_unit_scale=False, global_scale=1.0,
                             object_types={"MESH"}, mesh_smooth_type="FACE")

if spec.get("renders"):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x = sc.render.resolution_y = 700
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.35, 0.37, 0.40, 1)
    for loc, e in (((2, -4, 3), 300), ((-3, -3, -1), 150), ((0, 4, 2), 60), ((3, -5, -2), 120)):
        ld = bpy.data.lights.new("l", "AREA"); ld.energy = e; ld.size = 3
        lo_ = bpy.data.objects.new("l", ld); lo_.location = loc; sc.collection.objects.link(lo_)
        lo_.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    # black tyre stand-in so the look reads (render only)
    if spec.get("tyre_npz"):                         # the class's own stock tyre (render only)
        import numpy as np
        d = np.load(spec["tyre_npz"])
        tme = bpy.data.meshes.new("tyre")
        tme.from_pydata([tuple(map(float, p)) for p in d["P"]], [], [tuple(map(int, f)) for f in d["F"]])
        tme.update()
        for p in tme.polygons:
            p.use_smooth = True
        ty = bpy.data.objects.new("tyre", tme); sc.collection.objects.link(ty)
    else:
        bpy.ops.mesh.primitive_torus_add(major_radius=R + 0.235, minor_radius=0.23, major_segments=96,
                                         minor_segments=32, rotation=(math.pi / 2, 0, 0))
        ty = bpy.context.object; ty.scale = (1, 1, 1.45)
    tm = bpy.data.materials.new("tyre"); tm.use_nodes = True
    tm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
    tm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    ty.data.materials.append(tm)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
    sc.camera = cam; cam.data.type = "ORTHO"; cam.data.ortho_scale = 2.2
    cam.location = (0, -6, 0); bpy.ops.render.render()          # EEVEE warm-up
    if spec.get("trim_rgb"):                                     # the recipe's trim colour (render only)
        tp = me.materials[mats["trim"]].node_tree.nodes["Principled BSDF"]
        tp.inputs["Base Color"].default_value = (*[(c / 255) ** 2.2 for c in spec["trim_rgb"]], 1)
        if max(spec["trim_rgb"]) < 90:
            tp.inputs["Metallic"].default_value = 0.0; tp.inputs["Roughness"].default_value = 0.5
    pm = me.materials[mats["paint"]].node_tree.nodes["Principled BSDF"]
    for key, rgb in zip(spec["colours"], spec["rgb"]):
        pm.inputs["Base Color"].default_value = (*[(c / 255) ** 2.2 for c in rgb], 1)
        for tag, loc, show_tyre in (("face", (0, -6, 0), True), ("34", (4.2, -4.0, 1.4), True),
                                    ("side", (6, 0, 0), True), ("cut", (6, 0, 0), False), ("back", (2.5, 5, 1.2), False),
                                    ("close", (0, -6, 0), False), ("close34", (3.6, -4.6, 1.6), False),
                                    ("rear_close", (0, -6, 0), False), ("rear_close34", (3.6, -4.6, 1.6), False)):
            if tag.startswith("rear") and len(parts) < 2:
                continue
            if len(parts) == 2:
                parts[0].hide_render = tag.startswith("rear"); parts[1].hide_render = not tag.startswith("rear")
            if tag in ("side", "cut", "back", "close") and key != spec["colours"][0]:
                continue
            cam.data.ortho_scale = 2.5 * R if "close" in tag else 2.2     # the rim alone, filling the frame
            ty.hide_render = not show_tyre
            cam.location = loc
            cam.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat("-Z", "Z").to_euler()
            sc.render.filepath = f'{spec["renders"]}/{spec["name"]}_{key}_{tag}.png'
            bpy.ops.render.render(write_still=True)

print("REPORT " + json.dumps(report))

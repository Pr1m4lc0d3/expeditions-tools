"""Axle hubs for the rims (run inside lathe_blender.py). The hub belongs to the truck's axle, so front and rear differ:
  lockout  manual lock-out hub: cast body with six bolt pockets, chrome ring with six screws, turning dial with two slots
           (proportions traced on a photo of the Scout 80/800 part: base 1, chrome ring 0.80, its face 0.71, dial 0.585,
           height 1.38, all x base radius)
  tapered  semi-floating rear axle: hub stub with washer, castle nut and the axle's threaded end
  flange   full-floating rear axle: drive flange with eight bolts
  cap      a plain domed centre cap over the hub
  tall     GAZ-66 style truck hub (both axles): a tall barrel with a flange of ten bolts and a domed cap
Axle along Y, outside = -Y. spec: r (base radius), y_mouth (the wheel's bore opening), y_floor (bore floor).
"""
import math

import bmesh
import bpy


def build(kind, r, y_mouth, y_floor, mats):
    """-> a mesh; mats = {zone: material}, zones hub / chrome / dial / back"""
    zones = ["hub", "chrome", "dial", "back"]
    me = bpy.data.meshes.new("hub_" + kind)
    for z in zones:
        me.materials.append(mats[z])
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")

    def add(faces, zone):
        bmesh.ops.recalc_face_normals(bm, faces=faces)
        for f in faces:
            f.material_index = zones.index(zone)
            for lp in f.loops:
                lp[uvl].uv = (0.5, 0.5)

    def P(rad, a, h, off=(0.0, 0.0)):              # h = height above the bore mouth, outward (x r)
        return bm.verts.new((r * (rad * math.cos(a) + off[0]), y_mouth - r * h, r * (rad * math.sin(a) + off[1])))

    def lathe(prof, zone, seg=48, off=(0.0, 0.0), turn=0.0):
        """a closed solid: (radius, height) from the bottom centre to the top centre"""
        rings = [[P(rad, turn + 2 * math.pi * i / seg, h, off) for i in range(seg)] if rad > 1e-6 else [P(0, 0, h, off)]
                 for rad, h in prof]
        fs = []
        for A, B in zip(rings[:-1], rings[1:]):
            for i in range(seg):
                j = (i + 1) % seg
                if len(A) == 1:
                    fs.append(bm.faces.new((A[0], B[i], B[j])))
                elif len(B) == 1:
                    fs.append(bm.faces.new((A[i], B[0], A[j])))
                else:
                    fs.append(bm.faces.new((A[i], B[i], B[j], A[j])))
        add(fs, zone)

    def knob(rad, a, h0, h1, size, sides, zone):
        c = (rad * math.cos(a), rad * math.sin(a))
        lathe([(0, h0), (size, h0), (size, h1 - 0.15 * (h1 - h0)), (size * 0.85, h1), (0, h1)], zone, sides, c, a)

    fl = (y_mouth - y_floor) / r                   # the bore floor's height (negative)
    if kind == "lockout":
        lathe([(0, fl), (0.97, fl), (0.99, 0.10), (0.96, 0.16), (0, 0.16)], "hub")
        lathe([(0, 0.05), (0.66, 0.05), (0.70, 1.12), (0, 1.12)], "hub")              # the core behind the pockets
        half = math.radians(13.5)
        for k in range(6):                                                            # ribs between the pockets
            a0 = 2 * math.pi * k / 6
            N = 5
            lo, hi = [], []
            for sec, h, ro, hw in ((lo, 0.08, 0.975, half), (hi, 1.12, 0.775, half * 1.12)):
                for t in range(N + 1):
                    sec.append(P(ro, a0 - hw + 2 * hw * t / N, h))
                for t in range(N, -1, -1):
                    sec.append(P(0.5, a0 - hw + 2 * hw * t / N, h))
            n = len(lo)
            fs = [bm.faces.new((lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i])) for i in range(n)]
            for s in (lo, hi):
                fs += [bm.faces.new((s[t], s[t + 1], s[n - 2 - t], s[n - 1 - t])) for t in range(N)]
            add(fs, "hub")
            knob(0.83, a0 + math.pi / 6, 0.12, 0.27, 0.085, 6, "chrome")              # bolt in the pocket
            knob(0.765, a0 + math.pi / 6, 1.20, 1.335, 0.052, 12, "back")             # ring screw
        lathe([(0, 1.06), (0.80, 1.06), (0.805, 1.19), (0.79, 1.22), (0.71, 1.36), (0.60, 1.38), (0.60, 1.30), (0, 1.30)],
              "chrome", 64)
        # dial: a disc with two crescent slots cut in (bulging away from the middle)
        rd, t0, t1, floor = 0.585, 1.28, 1.375, 1.31
        dm = bpy.data.meshes.new("dial"); db = bmesh.new()

        def prism(b, pts, ha, hb):
            A = [b.verts.new((r * x, y_mouth - r * ha, r * z)) for x, z in pts]
            B = [b.verts.new((r * x, y_mouth - r * hb, r * z)) for x, z in pts]
            m = len(pts)
            for i in range(m):
                b.faces.new((A[i], A[(i + 1) % m], B[(i + 1) % m], B[i]))
            b.faces.new(A[::-1]); b.faces.new(B)
            bmesh.ops.recalc_face_normals(b, faces=b.faces)
        prism(db, [(rd * math.cos(2 * math.pi * i / 64), rd * math.sin(2 * math.pi * i / 64)) for i in range(64)], t0, t1)
        db.to_mesh(dm); db.free(); dm.materials.append(mats["dial"])
        do = bpy.data.objects.new("dial", dm); bpy.context.scene.collection.objects.link(do)
        for sgn in (1, -1):
            N = 16
            mid = [(-0.74 + 1.48 * i / N) for i in range(N + 1)]
            line = [(x, 0.36 + 0.26 * (1 - (x / 0.74) ** 2)) for x in mid]
            th = [0.125 * (1 - abs(x / 0.74) ** 8) + 0.02 for x in mid]
            pts = [(rd * x, rd * sgn * (y + w)) for (x, y), w in zip(line, th)]
            pts += [(rd * x, rd * sgn * (y - w)) for (x, y), w in reversed(list(zip(line, th)))]
            cm = bpy.data.meshes.new("slot"); cb = bmesh.new(); prism(cb, pts, floor, t1 + 0.1)
            cb.to_mesh(cm); cb.free(); cm.materials.append(mats["back"])
            co = bpy.data.objects.new("slot", cm); bpy.context.scene.collection.objects.link(co)
            mod = do.modifiers.new("s", "BOOLEAN"); mod.operation = "DIFFERENCE"; mod.object = co
            mod.solver = "EXACT"; mod.material_mode = "TRANSFER"
            bpy.context.view_layer.objects.active = do
            bpy.ops.object.modifier_apply(modifier=mod.name)
            bpy.data.objects.remove(co)
        slot_of = [zones.index("dial") if m == mats["dial"] else zones.index("back") for m in dm.materials]
        vs = [bm.verts.new(v.co) for v in dm.vertices]
        for p in dm.polygons:
            f = bm.faces.new([vs[i] for i in p.vertices]); f.material_index = slot_of[p.material_index]
            for lp in f.loops:
                lp[uvl].uv = (0.5, 0.5)
        bpy.data.objects.remove(do)
    elif kind == "tapered":
        lathe([(0, fl - 0.02), (0.98, fl - 0.02), (0.98, fl + 0.06), (0.62, fl + 0.12), (0.50, fl + 0.22),
               (0.46, 0.42), (0.43, 0.46), (0, 0.46)], "hub")
        lathe([(0, 0.44), (0.36, 0.44), (0.36, 0.50), (0, 0.50)], "chrome", 32)
        lathe([(0, 0.49), (0.31, 0.49), (0.31, 0.66), (0.28, 0.69), (0, 0.69)], "chrome", 6)
        for k in range(6):                                                            # castle nut's crown
            knob(0.205, 2 * math.pi * k / 6, 0.66, 0.79, 0.075, 4, "chrome")
        lathe([(0, 0.60), (0.15, 0.60), (0.15, 0.84), (0.12, 0.87), (0, 0.87)], "hub", 20)
    elif kind == "flange":
        lathe([(0, fl), (0.97, fl), (0.97, 0.20), (0.93, 0.26), (0.45, 0.26), (0.40, 0.40), (0.30, 0.44), (0, 0.44)], "hub")
        for k in range(8):
            knob(0.72, 2 * math.pi * (k + 0.5) / 8, 0.24, 0.37, 0.085, 6, "chrome")
    elif kind == "tall":
        lathe([(0, fl), (0.97, fl), (0.97, fl + 0.12), (0.84, fl + 0.18), (0.84, 0.78), (0.95, 0.84), (0.95, 0.94),
               (0.92, 0.98), (0.56, 0.98), (0.52, 1.10), (0.44, 1.18), (0.25, 1.24), (0, 1.26)], "hub")
        for k in range(10):
            knob(0.755, 2 * math.pi * (k + 0.5) / 10, 0.96, 1.09, 0.085, 6, "chrome")
    elif kind == "cap":
        lathe([(0, fl), (0.98, fl), (0.98, 0.06), (0.94, 0.12), (0.80, 0.16), (0.74, 0.12), (0.70, 0.12), (0.62, 0.20),
               (0.40, 0.27), (0.20, 0.30), (0, 0.31)], "chrome", 64)
    else:
        raise SystemExit(f"hub {kind!r}: lockout, tapered, flange, tall or cap")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(32))
    return me

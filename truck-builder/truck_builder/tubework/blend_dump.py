"""Blender side of survey._blend_dump: named objects of a builder .blend, labelled and moved into truck space.

spec: {"file", "out", "labels": {label: [object name prefixes]}, "to_engine": {"dy": float}}
The builder's blend has the car's front at -y, driver at +x, up z (tbird57_cc0_offroad_tripo.blend); in
engine axes that is x = -y, y = z + dy, z = x (dy: the build's lift, measured against the pak's body).
Reads only; the .blend is never saved.
"""
import json
import sys

import bpy
import numpy as np

spec = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
dy = spec["to_engine"]["dy"]
out, labels = {}, []
dg = bpy.context.evaluated_depsgraph_get()
for label, prefixes in spec["labels"].items():
    P, F, base = [], [], 0
    for o in bpy.data.objects:
        if o.type != "MESH" or not any(o.name.startswith(p) for p in prefixes):
            continue
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        M = o.matrix_world
        v = np.array([tuple(M @ x.co) for x in me.vertices])
        t = np.array([tuple(tr.vertices) for tr in me.loop_triangles], dtype=np.int32).reshape(-1, 3)
        ev.to_mesh_clear()
        if not len(v):
            continue
        P.append(np.c_[-v[:, 1], v[:, 2] + dy, v[:, 0]]); F.append(t + base); base += len(v)
    if P:
        out[f"{label}_P"] = np.concatenate(P); out[f"{label}_F"] = np.concatenate(F); labels.append(label)
        print(f"LABEL {label} {base} verts", flush=True)
np.savez_compressed(spec["out"], labels=np.array(labels), **out)
print("DUMP OK", flush=True)

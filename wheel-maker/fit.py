"""Where a new rim goes, measured from the game's own wheels: no guessing, no hand-set depths.

A rim belongs to a wheel class (classes/wheels/<base>.xml). Every class's tyre is a mesh in tyre
units (Radius 1), and the whole wheel is scaled by the truck's CompatibleWheels line, so a new rim
only has to match its class's STOCK rims in those units:

  R       rim radius incl. its lip      = median of the stock rims' largest radius ON THEIR FRONT HALF
  y_back  inner face (towards the hub)  = median of the stock rims' inner face
  bead    where the tyre meets the rim  = median of the tyres' outer face at their inner edge
  y_face  the rim's outer face          = bead + the median stock lip offset (stock rims stand
                                          about 2-3 cm proud of the bead; owner 11-18: a rim
                                          further out than that "sticks too far out of the tyres")

Axle = mesh Z; the outside of the wheel is -Z (proven 11-16).
"""
from __future__ import annotations

import re
import struct
import zipfile
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np

from saber.stock_mesh import blocks, frame_blocks

PROUD_TOL = 0.010          # a built rim's face may sit this far from the stock lip offset (tyre units)


@dataclass
class Fit:
    base: str
    R: float               # rim outer radius
    y_back: float          # rim inner face
    bead: float            # tyre outer face at the rim (negative = outward)
    bulge: float           # tyre sidewall, furthest out
    lip: float             # stock lip offset from the bead (negative = proud)
    lip_range: tuple       # (most proud, least proud) over the stock rims
    y_face: float          # the new rim's outer face
    tyres: list
    rims: list

    def as_dict(self) -> dict:
        return asdict(self)


def class_meshes(xml: str) -> tuple[list[str], list[str]]:
    """(tyre meshes, rim meshes) a wheel class names, as 'wheels/<stem>'"""
    tyres = re.findall(r'<TruckTire\b[^>]*\bMesh="([^"]+)"', xml)
    rims = re.findall(r'<TruckRim\b[^>]*\bMesh="([^"]+)"', xml)
    return list(dict.fromkeys(tyres)), list(dict.fromkeys(rims))


def points(blob: bytes, axle: str = "") -> np.ndarray:
    """axle "front" / "back": only that axle's model (tire_front, rim_back ...) of a dual-rear wheel"""
    bl = blocks(blob)
    if axle:
        fr = {k: v for k, v in frame_blocks(blob).items() if v}
        bl = next((v for k, v in fr.items() if k.lower().endswith("_" + axle)), [])
        if not bl:
            raise ValueError(f"no {axle} model in this mesh ({sorted(fr)})")
    return np.vstack([b.positions for b in bl])


def measure(tyre_blobs: dict, rim_blobs: dict, base: str = "", axle: str = "") -> Fit:
    """tyre/rim blobs: {mesh: converted mesh bytes}"""
    if not tyre_blobs or not rim_blobs:
        raise ValueError(f"{base}: need at least one stock tyre and one stock rim to measure against")
    rims = {}
    for k, b in rim_blobs.items():
        # the rim's FRONT half only: many stock rims are widest at a back flange hidden inside the tyre
        # (11-20 sweep: the tayga and dual-wheel rims), which is neither the size nor the face you see
        p = points(b, axle); r = np.hypot(p[:, 0], p[:, 1])
        if axle:      # a dually's rim: measured at its flanges only, the hub sticks out past them
            Rf = float(r.max()); fl = r > 0.9 * Rf
            rims[k] = {"R": Rf, "back": float(p[fl, 2].max()), "lip": float(p[fl, 2].min())}
            continue
        front = p[:, 2] < (p[:, 2].min() + p[:, 2].max()) / 2
        Rf = float(r[front].max())
        rims[k] = {"R": Rf, "back": float(p[:, 2].max()), "lip": float(p[front & (r > 0.9 * Rf), 2].min())}
    R = float(np.median([v["R"] for v in rims.values()]))
    tyres = {}
    for k, b in tyre_blobs.items():
        # the bead: the tyre's outer face at its own inner edge, where it meets the rim
        p = points(b, axle); r = np.hypot(p[:, 0], p[:, 1]); out = p[:, 2] < 0
        if axle == "back":                       # the OUTER tyre's outer half
            out &= p[:, 2] < p[:, 2].min() * 0.6
        near = out & (r < r.min() + 0.06)
        if not near.any():
            raise ValueError(f"{k}: no tyre surface at its inner edge")
        tyres[k] = {"bead": float(p[near, 2].min()), "bulge": float(p[out, 2].min())}
    bead = float(np.median([v["bead"] for v in tyres.values()]))
    offs = [v["lip"] - bead for v in rims.values()]
    lip = float(np.median(offs))
    return Fit(base=base, R=round(R, 4), y_back=round(float(np.median([v["back"] for v in rims.values()])), 4),
               bead=round(bead, 4), bulge=round(float(np.median([v["bulge"] for v in tyres.values()])), 4),
               lip=round(lip, 4), lip_range=(round(min(offs), 4), round(max(offs), 4)),
               y_face=round(bead + lip, 4), tyres=sorted(tyres), rims=sorted(rims))


def from_game(base_xml: str, shared_pak: Path, base: str = "", extra: dict | None = None, axle: str = "") -> Fit:
    """measure a class against the game's meshes (shared.pak [meshes]/wheels_<stem>) and, for a mod
    class, its own converted meshes (extra: {'prebuild/meshes/wheels_<stem>': bytes})"""
    tyres, rims = class_meshes(base_xml)
    extra = extra or {}
    with zipfile.ZipFile(shared_pak) as z:
        names = set(z.namelist())

        def blob(mesh: str):
            k = "prebuild/meshes/" + mesh.replace("/", "_")
            if k in extra:
                return extra[k]
            g = "[meshes]/" + mesh.replace("/", "_")
            return z.read(g) if g in names else None
        tb = {m: b for m in tyres if (b := blob(m)) is not None}
        rb = {m: b for m in rims if (b := blob(m)) is not None}
    if axle:                                  # only the meshes that have both models
        def two(b):
            return {"front", "back"} <= {k.lower().rsplit("_", 1)[-1] for k, v in frame_blocks(b).items() if v}
        tb, rb = ({m: b for m, b in d.items() if two(b)} for d in (tb, rb))
    return measure(tb, rb, base, axle)


def root_bbox(blob: bytes) -> np.ndarray:
    """a converted mesh's whole bounds (lo xyz, hi xyz), as the game reads them: right after the magic"""
    n = struct.unpack_from("<I", blob, 0)[0]
    return np.array(struct.unpack_from("<6f", blob, 4 + n + 8))


def check_built(fit: Fit, rim_blob: bytes, bolt_h: float) -> dict:
    """the converted rim against the fit: its face must stand off the bead as the stock lips do.
    From the mesh's own bounds: x/y = +-R, z min = the outermost point (bolt tops), z max = inner face."""
    bb = root_bbox(rim_blob)
    R = float(max(bb[3] - bb[0], bb[4] - bb[1]) / 2)
    face = float(bb[2]) + bolt_h                  # bolt tops are the outermost points; the face is under them
    proud = face - fit.bead
    lo, hi = fit.lip_range
    ok = (lo - PROUD_TOL) <= proud <= (hi + PROUD_TOL) and abs(R - fit.R) < 0.005
    return {"face": round(face, 4), "proud_cm_tyre_units": round(-proud * 100, 2), "R": round(R, 4),
            "back": round(float(bb[5]), 4), "ok": bool(ok)}

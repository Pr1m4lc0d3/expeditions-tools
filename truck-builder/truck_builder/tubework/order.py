"""The order: one truck's Tubeworks request as a small JSON file (spec section 2).

Claude writes it from the owner's sentence and shows it back before anything is built. The owner's OK is stamped
into it with a hash of the BUILT geometry, so any change after the OK clears it and install refuses (spec section 7).

    {"truck": "thunderbird_cc0", "fit": "fits/espolon.json", "style": {...},
     "pieces": [{"kind": "tube_flares", ...}],
     "approved": {"<piece kind>": {"by": "owner", "date": "2026-11-17", "geometry": "<sha256>"}}}

Pure python and numpy; reads and writes only the order file.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import re
from pathlib import Path

import numpy as np

KINDS = ("roof_rack", "rock_sliders", "tube_flares", "front_bumper", "rear_bumper", "link")

# the styles (spec section 2): one tube family per truck, so flares match the sliders and the rack
STYLES = {
    "espolon": {"main_r": 0.019, "minor_r": 0.014, "bend_r": 0.06, "caps": "chrome_bullet", "finish": "satin_black"},
    "trail_armor": {"main_r": 0.0222, "minor_r": 0.016, "bend_r": 0.07, "caps": "ball", "finish": "black_powder"},
}

# words -> order fields (spec section 2). A phrase not in here is never guessed: Claude asks what it means, and the
# answer is added here so the next request uses it. Each entry: phrase -> (piece kind, {field path: value}).
WORDS = {
    "full-length rack": ("roof_rack", {"length": "full"}),
    "short rack": ("roof_rack", {"length": "cab"}),
    "rear legs to the bumper": ("roof_rack", {"rear.legs": "to_bumper_ends"}),
    "spread front rail": ("roof_rack", {"front.rail": "spread"}),
    "matching the sliders": ("tube_flares", {"match": "rock_sliders"}),
    "no drill": (None, {"mounts": "clamp_only"}),
    "clamp-on": (None, {"mounts": "clamp_only"}),
    # owner 11-15/16, the Espolón fenders
    "flat like the jeep": ("tube_flares", {"flat": True}),
    "fit seamlessly against the body": ("tube_flares", {"hug": True}),
    "heal the fenders": ("tube_flares", {"heal": True}),
    "black inside the flare": ("tube_flares", {"liner": True}),
    "a straight jaunt": ("tube_flares", {"reach_shape": "straight"}),
}


class OrderError(ValueError):
    pass


def words(sentence: str) -> tuple[list[tuple[str, str | None, dict]], str]:
    """the table's phrases found in a sentence, and what's left over (for Claude to ask about, never to guess)"""
    s = sentence.lower()
    found = []
    for phrase in sorted(WORDS, key=len, reverse=True):
        if phrase in s:
            kind, fields = WORDS[phrase]
            found.append((phrase, kind, fields))
            s = s.replace(phrase, " ")
    rest = re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", " ", s)).strip()
    return found, rest


def load(path: Path) -> dict:
    o = json.loads(Path(path).read_text(encoding="utf-8"))
    check(o)
    return o


def check(o: dict) -> None:
    """the order's shape; raises OrderError naming the first fault"""
    for k in ("truck", "fit", "style", "pieces"):
        if k not in o:
            raise OrderError(f"order: no '{k}'")
    fam = o["style"].get("family")
    if fam not in STYLES:
        raise OrderError(f"order: style family {fam!r} is not one of {sorted(STYLES)}")
    if not o["pieces"]:
        raise OrderError("order: no pieces")
    for i, p in enumerate(o["pieces"]):
        if p.get("kind") not in KINDS:
            raise OrderError(f"order piece {i}: kind {p.get('kind')!r} is not one of {KINDS}")
        if p["kind"] == "tube_flares":
            for key, ln in p.get("lines", {}).items():
                if len(ln.get("pts", [])) < 2:
                    raise OrderError(f"order piece {i}: line {key!r} needs at least 2 points")
                if not ln.get("reach"):
                    raise OrderError(f"order piece {i}: line {key!r} has no reach")


def style(o: dict) -> dict:
    return {**STYLES[o["style"]["family"]], **{k: v for k, v in o["style"].items() if k != "family"}}


def geometry_hash(parts) -> str:
    """sha256 over the built pieces, vertices rounded to 0.1 mm: [(cell, V, F), ...] in build order"""
    h = hashlib.sha256()
    for cell, V, F in parts:
        h.update(str(cell).encode())
        h.update(np.round(np.asarray(V, float) * 1e4).astype(np.int64).tobytes())
        h.update(np.asarray([i for f in F for i in f], np.int64).tobytes())
    return h.hexdigest()


def stamp(path: Path, geometry: str, kind: str, by: str = "owner", note: str = "") -> dict:
    """write the owner's OK for one piece's exact geometry into the order file"""
    o = json.loads(Path(path).read_text(encoding="utf-8"))
    a = o.get("approved") or {}
    if "geometry" in a:                            # an order stamped before stamps were per piece: its fenders
        a = {"tube_flares": a}
    a[kind] = {"by": by, "date": datetime.date.today().isoformat(), "geometry": geometry, **({"note": note} if note else {})}
    o["approved"] = a
    Path(path).write_text(json.dumps(o, indent=2) + "\n", encoding="utf-8")
    return o


def approved(o: dict, geometry: str, kind: str) -> bool:
    """True only when that piece's stamp covers this exact geometry"""
    a = o.get("approved") or {}
    if "geometry" in a:
        a = {"tube_flares": a}
    s = a.get(kind) or {}
    return s.get("by") == "owner" and s.get("geometry") == geometry


def piece(o: dict, kind: str) -> dict | None:
    return next((p for p in o["pieces"] if p["kind"] == kind), None)

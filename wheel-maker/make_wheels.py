#!/usr/bin/env python3
"""Wheel Maker: a new set of rims, in any colours, fitted to a truck's tyres, from one recipe file.

    python make_wheels.py recipes/my_rims.json --plan      # measure the fit; changes nothing
    python make_wheels.py recipes/my_rims.json             # build the rims + renders (no game files touched)
    python make_wheels.py recipes/my_rims.json --install   # also put them on the recipe's truck (game closed)
    python make_wheels.py recipes/my_rims.json --remove    # take out exactly what --install added

What it makes: one lathed rim (profiles.py) in every colour the recipe lists, sized and set to the
depth of the stock rims of the wheel class it copies (fit.py), plus a wheel class: the base class's
tyres renamed "<prefix> - All-Terrain" etc. (so the set is told apart in the tyre menu) with the new
rims as its only rims. The truck gets one CompatibleWheels line beside each of its base-class lines,
at the same scale and offset, so every tyre size the truck takes gets the new set too.

Targets (recipe "target"):
  {"mod_dir": "<installed truck mod folder>", "truck": "<truck stem>"}   edit that mod's paks
  {"media_truck": "<truck stem>"}                                          a truck you author in Media

Recipe keys: see README.md and recipes/*.json.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from saber import convert as cv, gamepaths, tga  # noqa: E402
import fit as fitmod  # noqa: E402
import lugs as lugmod  # noqa: E402
import profiles  # noqa: E402

TOOL = "make_wheels.py"
BAK = ".wheelmaker_bak"
TEMPLATE_UI = {"allterrain": "All-Terrain", "offroad": "Offroad", "mudtires": "Mud", "highway": "Highway",
               "chains": "Chains", "chain": "Chains"}
ROMAN = ["", " II", " III", " IV", " V", " VI"]
DEFAULT_SHADING = {"chrome": (255, 13, 255), "dark": (0, 140, 220), "paint": (20, 40, 235)}  # R metal, G rough, B AO


# ---------------------------------------------------------------- recipe
HUB_AT = {"r": 0.245, "dy_mouth": 0.212, "dy_floor": 0.332}     # the bore the hub comes through (profile's "hub_at")
HUB_LOOK = {"hub": ((104, 104, 100), (150, 150, 235)), "chrome": ((205, 205, 208), (255, 45, 245)),
            "dial": ((205, 160, 62), (120, 110, 240))}          # zone -> (albedo, shading)


class Recipe:
    def __init__(self, path: Path):
        self.path = Path(path).resolve()
        d = json.loads(self.path.read_text(encoding="utf-8"))
        self.d = d
        self.name = d["name"]
        self.rear_fit = None                     # set by measure() for a dual-rear recipe ("dual": {"rear_face_at": ..})
        if not re.fullmatch(r"[a-z0-9_]+", self.name):
            raise SystemExit(f"recipe name {self.name!r}: lower case letters, digits and _ only")
        self.ui = d["ui"]
        self.base = d["base"]
        self.profile = profiles.get(d.get("profile", "deep_beadlock"))
        self.colours = {k: (v[0], tuple(v[1])) for k, v in d["colours"].items()}
        self.desc = d.get("desc", "{ui} rim in {colour}.")
        mats = d.get("materials", {})
        self.mat = {"trim": mats.get("trim", f"{self.name}_trim"), "back": mats.get("back", f"{self.name}_back"),
                    "paint": mats.get("paint", f"{self.name}_paint")}
        self.trim_rgb = tuple(d.get("trim_rgb", (168, 168, 176)))
        self.back_rgb = tuple(d.get("back_rgb", (16, 16, 16)))
        self.trim_sh = tuple(d.get("trim_shading", DEFAULT_SHADING["chrome"] if max(self.trim_rgb) > 90
                                   else DEFAULT_SHADING["dark"]))
        self.back_sh = tuple(d.get("back_shading", DEFAULT_SHADING["dark"]))
        self.paint_sh = tuple(d.get("paint_shading", DEFAULT_SHADING["paint"]))
        # optional own colours for the bolts/lug nuts and the centre cap (else they take the trim colour);
        # "cap_paint": true paints the cap in each variant's colour, like the painted parts
        self.bolt_rgb = tuple(d["bolt_rgb"]) if "bolt_rgb" in d else None
        self.bolt_sh = tuple(d.get("bolt_shading", DEFAULT_SHADING["chrome"]))
        self.cap_rgb = tuple(d["cap_rgb"]) if "cap_rgb" in d else None
        self.cap_sh = tuple(d.get("cap_shading", DEFAULT_SHADING["paint"]))
        self.cap_zone = "paint" if d.get("cap_paint") else ("cap" if self.cap_rgb else "trim")
        if self.bolt_rgb:
            self.mat["bolt"] = mats.get("bolt", f"{self.name}_bolt")
        if self.cap_rgb:
            self.mat["cap"] = mats.get("cap", f"{self.name}_cap")
        self.tyre_prefix = d.get("tyre_prefix", self.ui)
        self.tyre_names = d.get("tyre_names")
        self.keep_stock_rims = bool(d.get("keep_stock_rims", False))
        self.target = {k: (os.path.expandvars(os.path.expanduser(v)) if k == "mod_dir" else v)
                       for k, v in d.get("target", {}).items()}
        self.mark = f"<!-- {self.name} wheels ({TOOL}) -->"
        self.out = self.path.parent / "out" / self.name
        # "rim": {"kind": "photo", "glb": ...}: a rim generated from a photo (Tripo) instead of a lathe profile
        self.rim = dict(d.get("rim", {"kind": "lathe"}))
        self.photo = self.rim.get("kind") == "photo"
        if self.photo:
            self.rim["glb"] = str((self.path.parent / os.path.expandvars(self.rim["glb"])).resolve())
            self.mat.setdefault("bolt", f"{self.name}_bolt"); self.mat.setdefault("cap", f"{self.name}_cap")
            self.bolt_rgb = self.bolt_rgb or (196, 178, 112)
            self.cap_rgb = self.cap_rgb or (16, 16, 18)
            self.maps = self.out / "maps"
        # hubs (the axle's, lugs.py): the mesh then holds rim_front + rim_back, each with its own hub
        self.hubs = None if self.photo else lugmod.hubs(d, self.target)
        if self.hubs:
            for z in HUB_LOOK:
                self.mat[z] = mats.get(z, f"{self.name}_{z}")

    def lugs(self) -> tuple:
        """(the lugs this rim gets on its truck or None, a note): the truck decides the count (lugs.py), not the design.
        A photo rim's lugs are part of its model: it states them as rim "lugs" and must match its truck."""
        if self.photo:
            n, pat = self.rim.get("lugs"), lugmod.need(self.d, self.target)
            if pat and n != pat[0]:
                raise SystemExit(f"this truck takes {pat[0]} lugs; the photo rim's \"lugs\" says {n}")
            return None, f"lugs: {n or 'not stated'} (photo rim)"
        lg, pk = ({**(self.profile.get(k) or {}), **(self.d.get(k) or {})} for k in ("lugs", "pocket"))
        return lugmod.fitted(self.d, self.target, lg, pk) if lg else (None, "")

    def tex(self, stem: str) -> str:
        return f"trucks/{stem}.tga"

    def textures(self) -> dict:
        """texture stem -> solid 64 px RGB (albedo __d / shading __sh_d: R metal, G roughness, B AO), or an
        image file (a photo rim's normal and shading maps, made by its Blender step)"""
        if self.photo:
            t = {f"{self.mat['trim']}__d": self.trim_rgb, f"{self.name}__n_d": self.maps / "normal_dx.png",
                 f"{self.name}__sh_d": self.maps / "shading.png", f"{self.name}__nflat_d": (128, 128, 255),
                 f"{self.mat['bolt']}__d": self.bolt_rgb, f"{self.mat['bolt']}__sh_d": self.bolt_sh,
                 f"{self.mat['cap']}__d": self.cap_rgb, f"{self.mat['cap']}__sh_d": self.cap_sh}
            t.update({f"{self.mat['paint']}_{k}__d": rgb for k, (_ui, rgb) in self.colours.items()})
            return t
        t = {f"{self.mat['trim']}__d": self.trim_rgb, f"{self.mat['trim']}__sh_d": self.trim_sh,
             f"{self.mat['back']}__d": self.back_rgb, f"{self.mat['back']}__sh_d": self.back_sh,
             f"{self.mat['paint']}__sh_d": self.paint_sh, f"{self.name}__n_d": (128, 128, 255)}
        t.update({f"{self.mat['paint']}_{k}__d": rgb for k, (_ui, rgb) in self.colours.items()})
        for z, rgb, sh in (("bolt", self.bolt_rgb, self.bolt_sh), ("cap", self.cap_rgb, self.cap_sh)):
            if z in self.mat:
                t[f"{self.mat[z]}__d"] = rgb; t[f"{self.mat[z]}__sh_d"] = sh
        for z in HUB_LOOK if self.hubs else ():
            t[f"{self.mat[z]}__d"], t[f"{self.mat[z]}__sh_d"] = HUB_LOOK[z]
        return t

    def zones(self) -> list:
        """extra material zones the mesh has: a cap gives way to the hubs"""
        z = [k for k in ("bolt", "cap") if k in self.mat and not (k == "cap" and self.hubs)]
        return z + (list(HUB_LOOK) if self.hubs else [])

    def mesh_name(self, key: str) -> str:
        return f"{self.name}_{key}"

    def mesh_xml(self, key: str) -> str:
        def mat(name, alb, sh, nrm=None):
            return (f'\t<Material Name="{name}" AlbedoMap="{self.tex(alb)}" NormalMap="{self.tex(nrm or self.name + "__n_d")}" '
                    f'ShadingMap="{self.tex(sh)}" SnowUpIntensity="0.0" />\n')
        if self.photo:          # body, ring, bolts on Tripo's normal map + baked AO; the cap is ours (flat normal)
            t, p, b, c = self.mat["trim"], self.mat["paint"], self.mat["bolt"], self.mat["cap"]
            sh = f"{self.name}__sh_d"
            return ('<CombineXMesh Type="Wheel">\n' + mat(t, f"{t}__d", sh) + mat(f"{p}_{key}", f"{p}_{key}__d", sh)
                    + mat(b, f"{b}__d", f"{b}__sh_d") + mat(c, f"{c}__d", f"{c}__sh_d", f"{self.name}__nflat_d")
                    + "</CombineXMesh>\n")
        t, b, p = self.mat["trim"], self.mat["back"], self.mat["paint"]
        return ('<CombineXMesh Type="Wheel">\n' + mat(t, f"{t}__d", f"{t}__sh_d") + mat(b, f"{b}__d", f"{b}__sh_d")
                + mat(f"{p}_{key}", f"{p}_{key}__d", f"{p}__sh_d")
                + "".join(mat(self.mat[z], f"{self.mat[z]}__d", f"{self.mat[z]}__sh_d") for z in self.zones()) + "</CombineXMesh>\n")


# ---------------------------------------------------------------- the wheel class
def tyre_ui_names(base_xml: str, prefix: str, explicit: dict | None) -> dict:
    """{tyre Name: new UiName}: '<prefix> - All-Terrain', '<prefix> - Offroad II', ... from each tyre's _template"""
    if explicit:
        return dict(explicit)
    out, seen = {}, {}
    for tag in re.findall(r"<TruckTire\b[^>]*\bName=\"[^\"]+\"[^>]*>", base_xml):
        name = re.search(r'\bName="([^"]+)"', tag).group(1)
        t = re.search(r'_template="([^"]+)"', tag)
        src = (t.group(1) if t else name).lower()        # "Allterrain", "ScoutAllterrain", "allterrain_1" ...
        kind = next((v for k, v in TEMPLATE_UI.items() if k in src), src.replace("_", " ").title())
        n = seen.get(kind, 0); seen[kind] = n + 1
        out[name] = f"{prefix} - {kind}{ROMAN[n] if n < len(ROMAN) else f' {n + 1}'}"
    return out


def wheel_class(r: Recipe, base_xml: str) -> str:
    x = re.sub(r'\s+AddonUnlockByObjective="true"', "", base_xml)
    for name, ui in tyre_ui_names(base_xml, r.tyre_prefix, r.tyre_names).items():
        x, n = re.subn(rf'(<TruckTire\b[^>]*\bName="{re.escape(name)}".*?UiName=")[^"]*(")', rf"\g<1>{ui}\g<2>",
                       x, count=1, flags=re.S)
        if n != 1:
            raise SystemExit(f"tyre {name} not found in {r.base}")
    rims = "".join(
        f'\t\t<TruckRim Mesh="wheels/{r.mesh_name(k)}" Name="{r.name}_{k}">\n\t\t\t<GameData>\n'
        f'\t\t\t\t<UiDesc UiDesc="{r.desc.format(ui=r.ui, colour=ui)}" UiName="{r.ui} - {ui}" />\n'
        f'\t\t\t</GameData>\n\t\t</TruckRim>\n' for k, (ui, _rgb) in r.colours.items())
    i, j = x.index("<TruckRims>"), x.index("</TruckRims>")
    x = (x[:j].rstrip(" \t") + rims + "\t" + x[j:]) if r.keep_stock_rims else (x[:i] + "<TruckRims>\n" + rims + "\t" + x[j:])
    if not balanced(x):
        raise SystemExit("wheel class came out unbalanced")
    return x


def balanced(xml: str) -> bool:
    body = re.sub(r"<!--.*?-->", "", xml, flags=re.S)
    depth = 0
    for m in re.finditer(r"<(/?)([A-Za-z_][\w.:-]*)[^>]*?(/?)>", body):
        if m.group(3):
            continue
        depth += -1 if m.group(1) else 1
        if depth < 0:
            return False
    return depth == 0


def patch_truck(xml: str, r: Recipe, cls_type: str) -> str:
    """beside the truck's CompatibleWheels lines for the base class, the same lines for ours"""
    x = unpatch_truck(xml, r)
    nl = "\r\n" if "\r\n" in x else "\n"
    lines = re.findall(rf'([ \t]*)<CompatibleWheels\b([^>]*?)Type="{re.escape(r.base)}"\s*/>', x)
    if not lines:
        raise SystemExit(f"the truck has no CompatibleWheels line for {r.base}: pick a base class it uses")
    last = x.rfind(f'Type="{r.base}"'); at = x.index("\n", last) + 1
    ind = lines[0][0]
    block = [f"{ind}{r.mark}"] + [f'{ind}<CompatibleWheels{a}Type="{cls_type}" />' for _i, a in lines]
    return x[:at] + nl.join(block) + nl + x[at:]


def unpatch_truck(xml: str, r: Recipe) -> str:
    return re.sub(rf"[ \t]*{re.escape(r.mark)}\r?\n(?:[ \t]*<CompatibleWheels[^\n]*Type=\"{re.escape(r.name)}\"[^\n]*\n)*",
                  "", xml)


def truck_base_classes(xml: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r'<CompatibleWheels\b[^>]*\bType="([^"]+)"', xml)))


# ---------------------------------------------------------------- game files
def client_paks() -> Path:
    g = gamepaths.game_dir()
    p = Path(g) / "preload" / "paks" / "client" if g else None
    if not p or not (p / "initial.pak").is_file():
        raise SystemExit("can't find the game's preload/paks/client (set SABER_GAME or install the game)")
    return p


def base_class_xml(r: Recipe, mod_paks: list[Path]) -> tuple[str, dict]:
    """the base class XML and the mod meshes it may name (a mod's own class), else the game's"""
    for p in mod_paks:
        with zipfile.ZipFile(p) as z:
            hit = [n for n in z.namelist() if n.endswith(f"classes/wheels/{r.base}.xml")]
            if hit:
                extra = {n: z.read(n) for n in z.namelist() if n.startswith("prebuild/meshes/wheels_")}
                return z.read(hit[0]).decode("utf-8-sig"), extra
    with zipfile.ZipFile(client_paks() / "initial.pak") as z:
        # the base game's classes sit in [media]/classes/wheels, each DLC's in [media]/_dlc/<dlc>/classes/wheels
        hit = sorted((n for n in z.namelist() if n.endswith(f"/classes/wheels/{r.base}.xml")), key=len)
        if not hit:
            raise SystemExit(f"no wheel class {r.base} in the game or the target mod")
        return z.read(hit[0]).decode("utf-8-sig"), {}


def game_running() -> bool:
    out = subprocess.run(["tasklist"], capture_output=True, text=True).stdout if sys.platform == "win32" else ""
    return bool(re.search(r"^Expeditions\.exe\s", out, re.M | re.I))


def free_gb(p: Path) -> float:
    return shutil.disk_usage(p.anchor).free / 1e9


# ---------------------------------------------------------------- build
def build(r: Recipe, fit: fitmod.Fit, renders: bool = True, tyre_blob: bytes | None = None) -> dict:
    """Blender lathe -> FBX per colour -> the game's converter. Returns {key: converted mesh bytes};
    the converted meshes stay in Media/prebuild/meshes (the editor's own place for them)."""
    media = gamepaths.media_root()
    fbx_dir = media / "meshes" / "wheels"; fbx_dir.mkdir(parents=True, exist_ok=True)
    if r.photo:
        return build_photo(r, fit, renders, tyre_blob, media, fbx_dir)
    return build_lathe(r, fit, renders, tyre_blob, media, fbx_dir, r.profile)


def lathe_spec(r, fit, fbx_dir, prof, face_at=None) -> dict:
    sc = prof.get("scale", "width")
    kR = fit.R if sc == "R" else 1.0                       # depth numbers of a measured profile are in rim radii
    # "face_at": put the spoke face (points marked "face", the windows, lugs and cap) at that fraction of the
    # rim's width, measured from its outer face; "face_ref" = where the profile has the face plate now
    at = face_at if face_at is not None else r.d.get("face_at", prof.get("face_at"))
    shift = at * (fit.y_back - fit.y_face) - prof.get("face_ref", 0.0) * kR if at is not None else 0.0
    loop = profiles.resolve(prof["points"], fit.R, fit.y_face, fit.y_back, prof.get("ref_width", 0.665), sc, shift)
    spec = {"loop": loop, "R": fit.R, "y_face": fit.y_face, "y_back": fit.y_back, "segments": r.d.get("segments", 128),
            "bolts": r.d.get("bolts", prof["bolts"]), "bolt_ring": prof["bolt_ring"], "bolt_r": prof["bolt_r"],
            "bolt_h": prof["bolt_h"] * kR, "bolt_phase": prof.get("bolt_phase", 0.5), "materials": r.mat, "colours": list(r.colours),
            "rgb": [c[1] for c in r.colours.values()], "trim_rgb": list(r.trim_rgb), "name": r.name,
            "fbx_dir": str(fbx_dir), "cap_zone": r.cap_zone,
            "bolt_rgb": list(r.bolt_rgb) if r.bolt_rgb else None, "cap_rgb": list(r.cap_rgb) if r.cap_rgb else None}
    if r.d.get("sharp_angle"):
        spec["sharp_angle"] = r.d["sharp_angle"]
    for k in ("bars", "poly_rings"):                     # 11-22 aero cover: passed as they are (rim radii)
        if prof.get(k):
            spec[k] = prof[k]
    for k in ("windows", "lugs", "cap", "pocket", "studs"):      # profile features; a recipe may change their numbers
        if prof.get(k) or r.d.get(k):
            src = r.d.get(k) or prof.get(k)
            items = src if isinstance(src, list) else [{**(prof.get(k) or {}), **(r.d.get(k) or {})}]
            out_ = []
            for it in items:                                # windows may be a list of families
                it = dict(it)
                for d_ in ("dy0", "dy1", "dy", "h", "dy_base", "dy_lip", "dome", "dy_face", "dy_floor"):
                    if d_ in it:
                        it[d_] = it[d_] * kR + (shift if d_ in ("dy0", "dy1", "dy", "dy_base", "dy_lip", "dy_face", "dy_floor") else 0.0)
                out_.append(it)
            spec[k] = out_ if isinstance(src, list) else out_[0]
    if r.hubs:
        bore = {**HUB_AT, **(prof.get("hub_at") or {}), **(r.d.get("hub_at") or {})}
        spec["hubs"] = {"front": r.hubs[0], "rear": r.hubs[1], "r": bore["r"] * fit.R,
                        "dy_mouth": bore["dy_mouth"] * kR + shift, "dy_floor": bore["dy_floor"] * kR + shift}
        spec.pop("cap", None)
    if spec.get("lugs"):                                 # the truck decides the count
        lg = r.lugs()[0]
        spec["lugs"].update(count=lg["count"], phase=lg.get("phase", 0.0))
    return spec


def run_lathe(spec: dict, sp: Path) -> dict:
    sp.write_text(json.dumps(spec), encoding="utf-8")
    p = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P", str(HERE / "lathe_blender.py"),
                        "--", str(sp)], capture_output=True, text=True, timeout=1800)
    line = next((l for l in p.stdout.splitlines() if l.startswith("REPORT ")), None)
    if p.returncode or not line:
        print(p.stdout[-3000:], p.stderr[-3000:]); raise SystemExit("Blender step failed")
    return json.loads(line[7:])


def build_lathe(r, fit, renders, tyre_blob, media, fbx_dir, prof):
    kR = fit.R if prof.get("scale", "width") == "R" else 1.0
    spec = lathe_spec(r, fit, fbx_dir, prof)
    with tempfile.TemporaryDirectory() as tmp:
        if renders:
            (r.out / "renders").mkdir(parents=True, exist_ok=True); spec["renders"] = str(r.out / "renders")
            if tyre_blob:                    # the class's real tyre round the rim, so the renders show the fit
                from saber.stock_mesh import blocks
                bl = blocks(tyre_blob); P, F, o = [], [], 0
                for b in bl:
                    P.append(b.positions); F.append(b.faces + o); o += len(b.positions)
                P = np.vstack(P)[:, [0, 2, 1]]          # engine (x, y, z) -> Blender (x, z, y)
                np.savez(Path(tmp) / "tyre.npz", P=P, F=np.vstack(F))
                spec["tyre_npz"] = str(Path(tmp) / "tyre.npz")
        if r.rear_fit:                           # dual rear: the rear pair is its own body, made first
            rs = lathe_spec(r, r.rear_fit, fbx_dir, prof, r.d["dual"]["rear_face_at"])
            rs["save_rear"] = spec["rear_blend"] = str(Path(tmp) / "rear.blend")
            run_lathe(rs, Path(tmp) / "rear.json")
        rep = run_lathe(spec, Path(tmp) / "spec.json")
    print(f"lathe: {rep['tris']:,d} tris, bounds {np.round(rep['lo'], 3)} .. {np.round(rep['hi'], 3)}")
    write_tgas(r, media)
    lo, hi = np.array(rep["lo"])[[0, 2, 1]], np.array(rep["hi"])[[0, 2, 1]]   # Blender -> engine (x, z, y)
    out = {}
    for key in r.colours:
        name = r.mesh_name(key)
        (fbx_dir / f"{name}.xml").write_text(r.mesh_xml(key), encoding="utf-8")
        res = cv.convert(name, "wheels")
        if not res["ok"]:
            print("\n".join(cv.interesting(res["log"])) or res["log"][-3000:])
            raise SystemExit(f"the game's converter refused {name} (code {res['code']})")
        blob = Path(res["output"]).read_bytes()
        bb = fitmod.root_bbox(blob)
        err = max(np.abs(bb[:3] - lo).max(), np.abs(bb[3:] - hi).max())
        refs = sorted({t.decode() for t in re.findall(rb"[A-Za-z0-9_./-]+\.tga", blob)})
        want = len(set(re.findall(r'"(trucks/[^"]+[.]tga)"', r.mesh_xml(key))))
        if err > 0.01 or len(refs) != want:
            raise SystemExit(f"{name}: converted mesh is off (bounds err {err * 1000:.1f} mm, textures {refs})")
        out[key] = blob
    fit = r.rear_fit or fit                      # a dually's outermost point is the rear pair's lip
    chk = fitmod.check_built(fit, out[next(iter(out))], prof["bolt_h"] * kR)
    lo_, hi_ = fit.lip_range
    print(f"depth check: face {chk['face']:+.3f}, {stand(-chk['proud_cm_tyre_units'] / 100)} "
          f"(stock rims {stand(lo_)} .. {stand(hi_)}), R {chk['R']:.3f} (stock {fit.R:.3f}) -> "
          f"{'OK' if chk['ok'] else 'OFF'}")
    if not chk["ok"]:
        raise SystemExit("the built rim does not sit where the stock rims do")
    print(f"converted {len(out)} rims" + (f"; renders in {r.out / 'renders'}" if renders else ""))
    return out


def tyre_npz(tyre_blob: bytes, path: Path) -> str:
    from saber.stock_mesh import blocks
    P, F, o = [], [], 0
    for b in blocks(tyre_blob):
        P.append(b.positions); F.append(b.faces + o); o += len(b.positions)
    np.savez(path, P=np.vstack(P)[:, [0, 2, 1]], F=np.vstack(F))     # engine (x, y, z) -> Blender (x, z, y)
    return str(path)


def build_photo(r: Recipe, fit: fitmod.Fit, renders: bool, tyre_blob, media: Path, fbx_dir: Path) -> dict:
    """a rim from a photo (Tripo GLB): photo_rim_blender.py cleans, zones, sizes and exports it per colour; its
    normal map (Tripo's, OpenGL -> DirectX) and AO become the shared maps; then the converter, as for lathed rims"""
    from PIL import Image, ImageOps
    rim = r.rim
    r.maps.mkdir(parents=True, exist_ok=True)
    spec = {"glb": rim["glb"], "R": fit.R, "y_face": fit.y_face, "y_back": fit.y_back, "materials": r.mat,
            "colours": list(r.colours), "rgb": [c[1] for c in r.colours.values()], "body_rgb": list(r.trim_rgb),
            "bolt_rgb": list(r.bolt_rgb), "cap_rgb": list(r.cap_rgb), "name": r.name, "fbx_dir": str(fbx_dir),
            "ao_png": str(r.maps / "ao.png"), "nrm_png": str(r.maps / "normal_gl.png")}
    for k in ("ring_r", "ring_d", "remove", "min_part", "cap", "flip", "ao_size", "flatten", "max_stretch", "clean_ring", "window_slivers", "clamp_spikes", "fill_holes", "fill_sides"):
        if k in rim:
            spec[k] = rim[k]
    with tempfile.TemporaryDirectory() as tmp:
        if renders:
            (r.out / "renders").mkdir(parents=True, exist_ok=True); spec["renders"] = str(r.out / "renders")
            if tyre_blob:
                spec["tyre_npz"] = tyre_npz(tyre_blob, Path(tmp) / "tyre.npz")
        sp = Path(tmp) / "spec.json"; sp.write_text(json.dumps(spec), encoding="utf-8")
        p = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P", str(HERE / "photo_rim_blender.py"),
                            "--", str(sp)], capture_output=True, text=True, timeout=3600)
    line = next((l for l in p.stdout.splitlines() if l.startswith("REPORT ")), None)
    if p.returncode or not line:
        print(p.stdout[-3000:], p.stderr[-3000:]); raise SystemExit("Blender step failed")
    rep = json.loads(line[7:])
    print(f"photo rim: {rep['tris_in']:,d} -> {rep['tris']:,d} tris, removed {rep['removed_faces']} faces "
          f"({rep['loose_parts']} loose parts), zones {rep['zones']}, barrel x{rep['barrel_stretch']:.2f}, holes filled {rep.get('holes_filled', 0)}, spikes clamped {rep.get('spikes_clamped', 0)}, window slivers {rep.get('window_slivers', 0)}, ring cut points {rep.get('ring_cut_points', 0)}"
          + (f", cap r {rep['cap']['r']:.3f}" if rep.get("cap") else "")
          + (f", normal map flat under {rep['flattened_faces']} faces ({rep.get('flattened_pct', 0):.1f} %), relief pressed at {rep.get('relief_pressed_verts', 0)} verts" if "flattened_faces" in rep else ""))
    if not rep.get("has_normal_map"):
        raise SystemExit("the GLB has no normal map: the rim would be flat")
    nx = Image.open(r.maps / "normal_gl.png").convert("RGB")
    rr, gg, bb = nx.split(); ndx = Image.merge("RGB", (rr, ImageOps.invert(gg), bb))
    ndx.save(r.maps / "normal_dx.png")
    ao = np.array(Image.open(r.maps / "ao.png").convert("L"))
    sh = np.dstack([np.zeros_like(ao), np.full_like(ao, r.paint_sh[1]), ao])     # R metal 0, G roughness, B AO
    Image.fromarray(sh.astype(np.uint8)).save(r.maps / "shading.png")
    write_tgas(r, media)
    lo, hi = np.array(rep["lo"])[[0, 2, 1]], np.array(rep["hi"])[[0, 2, 1]]
    out = {}
    for key in r.colours:
        name = r.mesh_name(key)
        (fbx_dir / f"{name}.xml").write_text(r.mesh_xml(key), encoding="utf-8")
        res = cv.convert(name, "wheels")
        if not res["ok"]:
            print("\n".join(cv.interesting(res["log"])) or res["log"][-3000:])
            raise SystemExit(f"the game's converter refused {name} (code {res['code']})")
        blob = Path(res["output"]).read_bytes(); bb_ = fitmod.root_bbox(blob)
        err = max(np.abs(bb_[:3] - lo).max(), np.abs(bb_[3:] - hi).max())
        refs = sorted({t.decode() for t in re.findall(rb"[A-Za-z0-9_./-]+[.]tga", blob)})
        want = len(set(re.findall(r'"(trucks/[^"]+[.]tga)"', r.mesh_xml(key))))
        if err > 0.01 or len(refs) != want:
            raise SystemExit(f"{name}: converted mesh is off (bounds err {err * 1000:.1f} mm, textures {refs})")
        out[key] = blob
    chk = fitmod.check_built(fit, out[next(iter(out))], rep["bolt_h"])
    lo_, hi_ = fit.lip_range
    print(f"depth check: face {chk['face']:+.3f}, {stand(-chk['proud_cm_tyre_units'] / 100)} "
          f"(stock rims {stand(lo_)} .. {stand(hi_)}), R {chk['R']:.3f} (stock {fit.R:.3f}) -> {'OK' if chk['ok'] else 'OFF'}")
    if not chk["ok"]:
        raise SystemExit("the built rim does not sit where the stock rims do")
    print(f"converted {len(out)} rims" + (f"; renders in {r.out / 'renders'}" if renders else ""))
    return out


def stand(off: float) -> str:
    """a face offset from the tyre bead (negative = outward) in words, cm in tyre units"""
    return f"{-off * 100:.1f} cm proud" if off <= 0 else f"{off * 100:.1f} cm set in"


def write_tgas(r: Recipe, root: Path) -> list[Path]:
    d = root / "textures" / "trucks"; d.mkdir(parents=True, exist_ok=True)
    out = []
    for stem, rgb in r.textures().items():
        if isinstance(rgb, Path):
            from PIL import Image
            im = np.array(Image.open(rgb).convert("RGB")); a = np.dstack([im, np.full(im.shape[:2], 255, np.uint8)])
            out.append(tga.create(d / f"{stem}.tga", a)); continue
        a = np.zeros((64, 64, 4), np.uint8); a[..., :3] = rgb; a[..., 3] = 255
        out.append(tga.create(d / f"{stem}.tga", a))
    return out


def convert_textures(r: Recipe) -> dict:
    """TGA -> .pct with the game's converter; {pak member: bytes}"""
    conv, cwd = gamepaths.resource_converter(), gamepaths.bin_editor()
    if not conv or not Path(conv).is_file():
        raise SystemExit("ResourceConverter not found: install the Expeditions editor (or set SABER_GAME)")
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve(); write_tgas(r, root)
        for stem in r.textures():
            o = root / "prebuild" / "textures" / "pct" / f"trucks_{stem}.pct"
            o.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([str(conv), "--mod-convert", "-s", "--all-pct", "--make-pct-headers",
                            "-i", f"textures/trucks/{stem}.tga", "-o", str(o), "-r", str(root)],
                           capture_output=True, text=True, timeout=300, cwd=str(cwd))
            if not o.is_file():
                raise SystemExit(f"texture conversion failed for {stem}")
            for f in (o, o.with_suffix(".pct_header")):
                if f.is_file():
                    out[f"prebuild/textures/pct/{f.name}"] = f.read_bytes()
    return out


def clean_media(r: Recipe) -> int:
    """the build's sources and outputs in the editor's Media (often on a full C:)"""
    media = gamepaths.media_root()
    stems = {r.mesh_name(k) for k in r.colours} | set(r.textures())
    gone = 0
    for d in (media / "meshes" / "wheels", media / "prebuild" / "meshes", media / "textures" / "trucks",
              media / "prebuild" / "textures" / "dds", media / "prebuild" / "textures" / "pct"):
        if d.is_dir():
            for f in d.iterdir():
                s = f.name.split(".")[0]
                if f.is_file() and (s in stems or s.removeprefix("wheels_") in stems or s.removeprefix("trucks_") in stems):
                    f.unlink(); gone += 1
    return gone


# ---------------------------------------------------------------- install: a mod's paks
def find_member(names, tail: str) -> str | None:
    hits = [n for n in names if n == tail or n.endswith("/" + tail)]
    return hits[0] if hits else None


def rewrite(pak: Path, put: dict, drop: set) -> None:
    """the pak with members replaced/added/removed, written beside it and swapped in once it reads back"""
    tmp = pak.with_name(pak.name + ".wheelmaker_tmp")
    with zipfile.ZipFile(pak) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            if info.filename in put or info.filename in drop:
                continue
            dst.writestr(info.filename, src.read(info), compress_type=info.compress_type)
        for n, b in put.items():
            dst.writestr(n, b, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() is not None or any(z.read(n) != b for n, b in put.items()) or set(z.namelist()) & drop:
            tmp.unlink(); raise SystemExit(f"{pak.name} did not read back -- nothing changed")
    tmp.replace(pak)


def mod_paks(mod: Path, truck: str) -> tuple[Path, str, Path]:
    for p in sorted(mod.glob("*.pak")):
        if p.name.lower() == "pc.pak":
            continue
        with zipfile.ZipFile(p) as z:
            m = find_member(z.namelist(), f"classes/trucks/{truck}.xml")
        if m:
            return p, m, mod / "pc.pak"
    raise SystemExit(f"no classes/trucks/{truck}.xml in any pak in {mod}")


def install_mod(r: Recipe, meshes: dict, mod: Path, truck: str, remove: bool = False) -> None:
    main, tmember, pc = mod_paks(mod, truck)
    with zipfile.ZipFile(main) as z:
        names = set(z.namelist()); txml = z.read(tmember).decode("utf-8-sig")
    cls_member = f"classes/wheels/{r.name}.xml"
    mine = {n for n in names if n == cls_member or n.startswith(f"prebuild/meshes/wheels_{r.name}_")}
    if not remove and cls_member in names and r.mark not in txml:
        raise SystemExit(f"{main.name} already has a wheel class {r.name} this tool didn't add: pick another name")
    for p in (main, pc):
        b = p.with_name(p.name + BAK)
        if p.is_file() and not b.exists():
            shutil.copy2(p, b)
    if remove:
        rewrite(main, {tmember: unpatch_truck(txml, r).encode("utf-8")}, mine)
        if pc.is_file():
            with zipfile.ZipFile(pc) as z:
                tex = {n for n in z.namelist() if any(f"/trucks_{s}.pct" in n for s in r.textures())}
            if tex:
                rewrite(pc, {}, tex)
        print(f"removed {r.name} from {truck}. A save with these rims fitted names them: refit stock rims in game first.")
        return
    base_xml, _extra = base_class_xml(r, [main])
    put = {tmember: patch_truck(txml, r, r.name).encode("utf-8"), cls_member: wheel_class(r, base_xml).encode("utf-8")}
    put.update({f"prebuild/meshes/wheels_{r.mesh_name(k)}": b for k, b in meshes.items()})
    if not balanced(put[tmember].decode("utf-8")):
        raise SystemExit("truck XML no longer balances -- not writing")
    tex = convert_textures(r)
    stale = mine - set(put)                       # colours dropped from the recipe since the last install
    rewrite(main, put, stale)
    if pc.is_file():
        rewrite(pc, tex, set())
    else:
        with zipfile.ZipFile(pc, "w", zipfile.ZIP_DEFLATED) as z:
            for n, b in tex.items():
                z.writestr(n, b)
    with zipfile.ZipFile(main) as a, zipfile.ZipFile(pc) as b:
        ok = all(a.read(n) == v for n, v in put.items()) and all(b.read(n) == v for n, v in tex.items())
    print(f"installed {len(meshes)} rims + class {r.name} into {main.name} ({truck}: "
          f"{put[tmember].decode('utf-8').count('Type=' + chr(34) + r.name + chr(34))} wheel line(s)), {len(tex)} texture files into pc.pak; "
          f"read back {'OK' if ok else 'FAILED'} (first backups *{BAK})")
    if not ok:
        raise SystemExit("read-back failed")


# ---------------------------------------------------------------- install: a truck in Media
def install_media(r: Recipe, truck: str, remove: bool = False) -> None:
    media = gamepaths.media_root()
    tx = media / "classes" / "trucks" / f"{truck}.xml"
    if not tx.is_file():
        raise SystemExit(f"{tx} not found")
    cls = media / "classes" / "wheels" / f"{r.name}.xml"
    b = tx.with_name(tx.name + BAK)
    if not b.exists():
        shutil.copy2(tx, b)
    xml = tx.read_text(encoding="utf-8-sig")
    if remove:
        tx.write_text(unpatch_truck(xml, r), encoding="utf-8"); cls.unlink(missing_ok=True)
        print(f"removed {r.name} from {truck} (Media); run clean to drop its meshes")
        return
    base_xml, _ = base_class_xml(r, [])
    cls.parent.mkdir(parents=True, exist_ok=True)
    cls.write_text(wheel_class(r, base_xml), encoding="utf-8")
    tx.write_text(patch_truck(xml, r, r.name), encoding="utf-8")
    write_tgas(r, media)
    print(f"Media: class {cls.name}, {truck}.xml patched (backup {b.name}); pack the mod as usual")


# ---------------------------------------------------------------- main
def measure(r: Recipe) -> tuple[fitmod.Fit, str]:
    t = r.target
    paks = [mod_paks(Path(t["mod_dir"]), t["truck"])[0]] if t.get("mod_dir") else []
    base_xml, extra = base_class_xml(r, paks)
    if r.d.get("dual"):
        r.rear_fit = fitmod.from_game(base_xml, client_paks() / "shared.pak", r.base, extra, "back")
    f = fitmod.from_game(base_xml, client_paks() / "shared.pak", r.base, extra, "front" if r.rear_fit else "")
    for k, v in r.d.get("fit", {}).items():          # hand overrides (tyre units): R, y_face, y_back
        if k not in ("R", "y_face", "y_back"):
            raise SystemExit(f'recipe "fit" takes R, y_face, y_back, not {k}')
        print(f"  fit override: {k} {getattr(f, k):+.4f} -> {v:+.4f}")
        setattr(f, k, float(v))
    if paks:
        with zipfile.ZipFile(paks[0]) as z:
            used = truck_base_classes(z.read(mod_paks(Path(t["mod_dir"]), t["truck"])[1]).decode("utf-8-sig"))
        if r.base not in used:
            raise SystemExit(f"{t['truck']} doesn't take {r.base}; it takes: {', '.join(used)}")
    return f, base_xml


def render_tyre(r: Recipe, f: fitmod.Fit) -> bytes | None:
    """the first stock tyre the fit measured, for the renders"""
    if not f.tyres:
        return None
    k = "[meshes]/" + f.tyres[0].replace("/", "_")
    with zipfile.ZipFile(client_paks() / "shared.pak") as z:
        if k in z.namelist():
            return z.read(k)
    t = r.target
    if t.get("mod_dir"):
        with zipfile.ZipFile(mod_paks(Path(t["mod_dir"]), t["truck"])[0]) as z:
            m = "prebuild/meshes/" + f.tyres[0].replace("/", "_")
            return z.read(m) if m in z.namelist() else None
    return None


def show(r: Recipe, f: fitmod.Fit, base_xml: str) -> None:
    lo, hi = f.lip_range
    print(f"{r.ui}: {len(r.colours)} colours ({', '.join(c[0] for c in r.colours.values())}), "
          f"{'photo rim ' + Path(r.rim['glb']).name if r.photo else 'profile ' + (r.d.get('profile', 'deep_beadlock') if isinstance(r.d.get('profile', ''), str) else 'from the recipe')}, base class {r.base}")
    print(f"  measured from {len(f.rims)} stock rims, {len(f.tyres)} tyres: R {f.R:.3f}, inner face {f.y_back:+.3f}, "
          f"tyre bead {f.bead:+.3f} (sidewall {f.bulge:+.3f})")
    print(f"  stock rims sit {stand(lo)} .. {stand(hi)} of the tyre bead -> new face at {f.y_face:+.3f} ({stand(f.lip)})")
    if r.hubs:
        print(f"  hubs: front {r.hubs[0]}, rear {r.hubs[1]}")
    if r.lugs()[1]:
        print("  " + r.lugs()[1])
    if f.R > 1.0 or f.y_back - f.y_face > 1.5 * (abs(f.bead) * 2 + 0.2):
        print("  WARNING: this class's stock rims are unusual (bigger than the tyre, or much wider): check the renders")
    print("  tyres: " + ", ".join(tyre_ui_names(base_xml, r.tyre_prefix, r.tyre_names).values()))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Wheel Maker: lathed rims in any colours, fitted to a truck's tyres")
    ap.add_argument("recipe", type=Path)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--plan", action="store_true", help="measure the fit and show what would be made")
    g.add_argument("--install", action="store_true", help="build, then put the rims on the recipe's truck")
    g.add_argument("--remove", action="store_true", help="take out what --install added")
    g.add_argument("--clean", action="store_true", help="delete this recipe's build files from the editor's Media")
    ap.add_argument("--no-renders", action="store_true")
    a = ap.parse_args(argv)
    r = Recipe(a.recipe)
    t = r.target
    if a.clean:
        print(f"cleaned {clean_media(r)} build files from {gamepaths.media_root()}")
        return 0
    if a.remove:
        if game_running():
            raise SystemExit("Expeditions.exe is running: close the game first")
        if t.get("mod_dir"):
            install_mod(r, {}, Path(t["mod_dir"]), t["truck"], remove=True)
        elif t.get("media_truck"):
            install_media(r, t["media_truck"], remove=True)
        return 0
    f, base_xml = measure(r)
    show(r, f, base_xml)
    if a.plan:
        return 0
    if a.install and game_running():
        raise SystemExit("Expeditions.exe is running: close the game first")
    media = gamepaths.media_root()
    gb0 = free_gb(media)
    meshes = build(r, f, renders=not a.no_renders, tyre_blob=render_tyre(r, f))
    if a.install:
        if t.get("mod_dir"):
            install_mod(r, meshes, Path(t["mod_dir"]), t["truck"])
            print(f"cleaned {clean_media(r)} build files from Media")
        elif t.get("media_truck"):
            install_media(r, t["media_truck"])
        else:
            raise SystemExit('the recipe has no "target"')
    else:
        print(f"the build is in {media} (meshes/wheels, prebuild/meshes, textures/trucks); --clean removes it")
    print(f"free space where Media lives: {gb0:.1f} GB before, {free_gb(media):.1f} GB after")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

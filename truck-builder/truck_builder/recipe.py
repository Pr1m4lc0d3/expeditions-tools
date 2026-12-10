"""A truck recipe: one JSON file holding every value that makes this truck this truck.

Design keys must be given. Keys the body can answer (see derive.py) may be left out and are then
measured. A recipe can start from another with "extends": everything comes across except what
measuring works out, so a new body is never built on another truck's measurements.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import derive

DESIGN = frozenset("""name ui_name ui_desc mod_id category body_length body_front body_glb body_rust truck_xml suspension_xml ui_shot
ui_badge paint_skin headlamps paints size_limits cargo_name cargo_desc rear_door rear_door_seals rusty_glass tail_lamps
cut_cab bumper_worn hub_y tyre_max rail_y rail_depth link_z palette glass root default_bumper stock_bumpers spare_wheel
gear_racks gear_rack cab_racks black_racks cab_lights cab_light_offset metal_detector sideboard_slots""".split())
FILES = ("body_glb", "body_rust", "truck_xml", "suspension_xml")
# what a body may bring itself; a truck built on a bare shell leaves these out
OPTIONS = {"build_dash": True, "build_nerf": True, "build_rear_bumper": True, "gear": True, "paint": True,
           "glass_part": None, "glass_cut": True, "rail_tail_inset": 0.35, "tyres": None, "rack": None, "fullrack": None, "inventory": None, "after_install": None, "detector": True, "lamps": None, "rocker": None, "carrier": None, "bumper_addons": None, "model_addons": None, "outfit": None, "chassis": None, "engine_bay": None, "springs": None, "paint_sets": None, "body_chunks": 1, "body_skin_mask": None, "check_floor": True,
           "tail_lamp_x": None, "body_normal": None, "visual_damage": True, "top": None, "glass_solid": None, "windshield": None, "cage": None,
           # {"pos", "wheel", "view"}: the driver, the wheel he holds and the cockpit camera, engine space (x, up, side)
           "driver": None,
           # the template's own unless given: {"default": class, "types": [...]}, and {element: sound path}
           "engine": None, "gearbox": None, "sounds": None,
           # own sound files: {"folder": name, "src": dir of .wav}. Shipped as sounds/<folder>/*.wav in pc.pak, the
           # route every working sound mod takes (VehicleImporter/port_sounds.py); "sounds" names them "<folder>/<stem>"
           "sound_files": None,
           # own engines, gearboxes and lockers (powertrain.py)
           "powertrain": None, "rock_lights": None,
           # store and physics (OREV polish 11-28): {"price", "recovery", "mass", "wheel_defaults": {"rim", "tire"}}
           "store": None,
           # tube fenders (tubework/fender_addon.py, owner 11-15): {"fit", "name", "desc", "price", "mass"}
           "tube_fenders": None,
           # the truck's own engine ghost (ghost.py): {"glb", "origin": [x, up, side], "scale", "mesh"}
           "ghost": None,
           # lamps that are whole bars (truck_xml.light_bars): {"head"|"stop"|"running": {"x","up","half","n","size"}}
           "light_bars": None, "electric": None,
           # wheel clash gate (clash.py): {"accepted": "<why a tyre inside the body is OK on this truck>"} lets a
           # failing sweep through, printed on every build; nothing else skips it
           "clash": None,
           # wheel tubs moved in (chassis_blender, 12-06 Wanderer): {"inner": m, "outer": m, "heights": [lo, hi], "x": [[x0, x1], ...]}
           # export space; body vertices in that box go onto the upright plane |y| = inner
           "well_wall": None,
           # [x, up, side] engine space: where water floods the engine's air intake. Written as BOTH <Snorkel Origin>
           # (what snorkel add-ons use) and Pos (the truck loader reads "Snorkel/Pos", IDA 11-27). OREV: roof top.
           "snorkel": None,
           # live rear-view mirrors (OREV 11-27: had glass only, no <Mirror>): [{"frame": mesh name, "box": [[x0,x1],[y0,y1],
           # [z0,z1]] export space (x fwd, y left, z up) = the glass faces split out of "glass" into that mesh (its face toward
           # the driver kept, on the opaque body material at atlas point "uv"), "pos": [x, up,
           # side] engine space = glass centre, "clip": glass normal toward the driver, "size": [w, h], "look": where the
           # driver should see (ReflectionDir is worked out from the cockpit ViewPos so the eye ray reflects onto it)}]
           "mirrors": None,
           # {"glb", "d", "n", "sh"}: a cab interior modelled in truck space (X fwd, Y left, Z up), its own piece and
           # material <name>_interior, so body paint never reaches it (OREV 11-28)
           "interior": None,
           # other mods' wheel sets copied in (wheel_sets.py)
           "wheel_sets": None,
           # {"default": class, "types": [class, ...]}: the ONLY tyre classes offered (a suspension laid out
           # for one tyre width must not take wider ones; 11-22 Cybertruck: tayga mud tyres are 0.62 m wide)
           "wheel_types": None,
           # one axle bone PER WHEEL, each <Axle IsIndependent="true"/> (vanilla Tatra 805 / Don 71 front): for
           # wishbone suspension. Needs a "chassis" whose parts carry corner kinds (chassis_blender, 11-20 Cybertruck)
           "independent": False,
           # alpha of the glass seen from outside (dark side windows you can still see out of); lamp covers keep "glass"
           "glass_outside": None,
           # {"d": rgba png, "n": normal png}: the glass piece's own texture in place of the flat pane, and its uvs
           # are kept (Canyon Raider 12-08: fluted lenses on the round driving lights; left half = the plain pane)
           "glass_tex": None,
           # {"4ws": {"chassis": {...as "chassis"...}, "mesh_out": file}}: the SAME truck built again on another chassis
           # model, converted as trucks/<name>_<key> with the truck's own materials and textures; the mesh is copied
           # to mesh_out (Canyon Raider 12-08: the 4-wheel-steer TruckReplacement class has a steering rear axle)
           "variant_meshes": None}


class RecipeError(ValueError):
    """The recipe can't be used; the message names the key or file."""


class Recipe:
    """The recipe's keys as attributes, its files as absolute paths, and the values worked out
    from them. `factory` is filled in once the body texture has been read."""

    def __init__(self, data: dict, folder: Path):
        missing, unknown = DESIGN - data.keys(), data.keys() - DESIGN - derive.KEYS - OPTIONS.keys()
        if missing:
            raise RecipeError(f"recipe is missing: {', '.join(sorted(missing))}")
        if unknown:
            raise RecipeError(f"recipe has unknown keys: {', '.join(sorted(unknown))}")
        self.__dict__.update({**OPTIONS, **data})
        for key in FILES:
            path = (folder / data[key]).resolve()
            if not path.is_file():
                raise RecipeError(f"{key}: no such file {path}")
            setattr(self, key, path)
        if self.body_normal:
            self.body_normal = (folder / self.body_normal).resolve()
        self.palette = {k: tuple(v) for k, v in self.palette.items()}     # colours: JSON lists to tuples
        self.glass = tuple(self.glass)
        self.unmeasured = sorted(derive.KEYS - data.keys())
        self.factory = None
        if not self.unmeasured:
            self.finish()

    def apply(self, values: dict) -> None:
        """Take measured values for the keys the recipe left out."""
        for key in self.unmeasured:
            setattr(self, key, values[key])
        self.unmeasured = []
        self.finish()

    def finish(self) -> None:
        self.edge = self.hub_y + self.tyre_max + 0.06 - self.arch_rise   # the body's lowest edge above the ground
        self.link_perch_y = self.hub_y - 0.09
        self.link_perch_x = {"F": self.hub_f_x - 0.02, "R": self.hub_r_x + 0.02}
        self.gear_offset = self.gear_racks[self.gear_rack]


def read(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in FILES:                                   # relative to the recipe that names them
        if key in data:
            data[key] = str((path.parent / data[key]).resolve())
    if "extends" in data:
        base = read(path.parent / data.pop("extends"))
        for key in derive.KEYS:
            base.pop(key, None)
        data = {**base, **data}
    return data


def load(path: str | Path, measured: bool = False) -> Recipe:
    """measured=True fills any keys the recipe left out from the body."""
    path = Path(path).resolve()
    r = Recipe(read(path), path.parent)
    if measured and r.unmeasured:
        from . import measure
        cab = "cab_dx" in r.unmeasured
        m = measure.measure(r.body_glb, r.body_length, r.body_front, centre=False, need_cab=cab)
        r.measured = m
        fixed = {k: getattr(r, k) for k in ("hub_f_x", "hub_r_x", "floor") if k not in r.unmeasured}
        r.apply(derive.derive(m, r.hub_y, r.tyre_max, own_bumpers=not r.build_rear_bumper, fixed=fixed,
                             rail_inset=r.rail_tail_inset))
    return r

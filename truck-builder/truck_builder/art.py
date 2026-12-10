"""Paint presets and the store and garage images."""

from __future__ import annotations

from pathlib import Path

from . import paths

paths.setup()


def scheme_skin(skin: str, accent) -> str:
    """skin name of a paint scheme: its body set + the baked accent colour, e.g. wrap_1846aa"""
    return f"{skin}_{''.join(f'{int(v):02x}' for v in accent)}"


#: The garage's CUSTOM PAINT (hue/saturation/brightness) paints the material override named exactly "skin_00"
#: (ui.garage.customization.customization_view_controller names it; every stock paintable truck has a skin_00 override,
#: e.g. trucks_don_71; owner 11-29 16:16: custom paint did nothing on the OREV, which had no skin_00).
CUSTOM_SKIN = "skin_00"


def custom_base(r) -> str | None:
    """the paint set custom paint tints: "wrap" (a plain tintable wrap) if the truck has it, else its first set"""
    sets = [st["skin"] for st in (r.paint_sets or {}).get("sets", [])]
    return ("wrap" if "wrap" in sets else sets[0]) if sets else None


def scheme_skins(r) -> list[tuple[str, str, tuple]]:
    """[(scheme skin name, body set skin, accent rgb)], unique, in preset order"""
    out = []
    P = r.paint_sets or {}
    if P.get("explicit_accents"):                    # 11-29: every plain preset names its own accent too
        for st in P.get("sets", []):
            for _l, _b, accent in st["presets"]:
                n = scheme_skin(st["skin"], accent)
                if n not in [o[0] for o in out]:
                    out.append((n, st["skin"], tuple(accent)))
    for _l, skin, _b, accent in P.get("schemes", []):
        n = scheme_skin(skin, accent)
        if n not in [o[0] for o in out]:
            out.append((n, skin, tuple(accent)))
    return out


def presets_xml(r) -> str:
    """the garage's colour buttons: Id 0 the factory paint, then r.paints. A tint is a
    multiplier on the white albedo (about 220), so a wanted colour c is tint c * 255 / 220."""
    from alpine_paint import WHITE
    fmt = "g({}; {}; {})".format
    rows = []
    if r.paint_sets:                       # sets in order, their presets numbered on from 0
        i = 0
        for s in r.paint_sets["sets"]:
            for label, *colours in s["presets"]:      # body; then interior (tint zone 2) and its accents (zone 3)
                if r.paint_sets.get("explicit_accents"):    # [label, body, accent]: own skin name, accent baked (11-29)
                    t1 = fmt(*(min(255, round(v * 255 / WHITE)) for v in colours[0]))
                    rows.append(f'\t\t<!-- {label} -->\n\t\t<CustomizationPreset Id="{i}" MaterialOverrideName="{r.name}_{scheme_skin(s["skin"], colours[1])}" '
                                f'TintColor1="{t1}" TintColor2="{t1}" TintColor3="{t1}" />')
                    i += 1
                    continue
                colours = (colours + [colours[-1]] * 2)[:3] if len(colours) > 1 else colours * 3
                t1, t2, t3 = (fmt(*(min(255, round(v * 255 / WHITE)) for v in c)) for c in colours)
                rows.append(f'\t\t<!-- {label} -->\n\t\t<CustomizationPreset Id="{i}" MaterialOverrideName="{r.name}_{s["skin"]}" '
                            f'TintColor1="{t1}" TintColor2="{t2}" TintColor3="{t3}" />')
                i += 1
        # paint schemes (OREV 11-28): [label, skin, body, accent] appended AFTER every set's presets, so the ids
        # players already saved keep their colour; accent = TintColor3 = the add-ons' paint-matched parts
        # 11-29: the BLUE tint mask did nothing on add-ons in game (accents drew white), so each scheme names a skin of
        # its own: the body reuses its set's textures under that name, the accents swap to an albedo with the colour baked in
        for label, skin, body, accent in r.paint_sets.get("schemes", []):
            t1 = fmt(*(min(255, round(v * 255 / WHITE)) for v in body))
            rows.append(f'\t\t<!-- {label} -->\n\t\t<CustomizationPreset Id="{i}" MaterialOverrideName="{r.name}_{scheme_skin(skin, accent)}" '
                        f'TintColor1="{t1}" TintColor2="{t1}" TintColor3="{t1}" />')
            i += 1
        return f'<TruckSet>\n\t<Truck Name="{r.name}">\n' + "\n".join(rows) + "\n\t</Truck>\n</TruckSet>\n"
    for i, (label, body, stripe) in enumerate(r.paints):
        if body is None:
            t1, t2 = (fmt(*c) for c in r.factory)
        else:
            t1, t2 = (fmt(*(min(255, round(v * 255 / WHITE)) for v in c)) for c in (body, stripe))
        rows.append(f'\t\t<!-- {label} -->\n\t\t<CustomizationPreset Id="{i}" MaterialOverrideName="{r.paint_skin}" '
                    f'TintColor1="{t1}" TintColor2="{t2}" TintColor3="{t2}" />')
    return f'<TruckSet>\n\t<Truck Name="{r.name}">\n' + "\n".join(rows) + "\n\t</Truck>\n</TruckSet>\n"


def ui_images(r, xml: str) -> tuple[str, dict[str, bytes], list[str]]:
    """(truck XML pointing at them, {pak path: png}, notes): vehicle_ui's images for r.name"""
    import io
    import vehicle_ui as vu
    from PIL import Image
    base, box, safe = r.ui_shot["base"], tuple(r.ui_shot["box"]), tuple(r.ui_shot["safe"])
    shot = Path(r.ui_shot["shot"])
    im = Image.open(shot).convert("RGB")
    frame = vu.vehicle_bbox(im, box)
    out, notes = {}, [f"truck found at {frame} in {shot.name}"]
    def put(fname, img):
        buf = io.BytesIO(); img.save(buf, "PNG"); out[f"ui/textures/{fname}.png"] = buf.getvalue()
    for field, tmpl, w, h, bw in vu.SLOTS:
        put(tmpl.format(n=base), vu.render(im, frame, safe, w, h, bw))
    for field, tmpl, w, h, fill in vu.CUTOUTS:
        put(tmpl.format(n=base), vu.cutout(im, box, w, h, fill))
    put(f"{base}Logo80", vu.badge(r.ui_badge))
    xml, fields = vu.patch_fields(xml, base, True, r.category)
    return xml, out, notes + fields

# Wheel Maker

Makes a new set of rims for a truck in *Expeditions: A MudRunner Game*, in as many colors as you
like, from one small recipe file. The rims are sized and set to the depth of the game's own rims for
the truck's tires, so they sit in the tire the way the stock ones do.

Not affiliated with or endorsed by Saber Interactive.

| File | What it does |
|---|---|
| `make_wheels.py` | The tool: recipe in, rims + wheel class out, onto the truck |
| `fit.py` | Measures the stock rims and tires of the wheel class the set copies: rim size, depth, where the tire's bead is |
| `lugs.py` | Each truck's lug pattern: a rim is built with its truck's lug count |
| `profiles.py` | Rim shapes, each a profile turned round the axle: `deep_beadlock`, `steelie`, or your own |
| `lathe_blender.py` | Builds a lathed rim in Blender (run in the background by `make_wheels.py`) |
| `photo_rim_blender.py` | Turns a model made from a photo into game rims: clean-up, color zones, center cap, sizing |
| `render_blender.py` | The render sheet for photo rims |
| `measure_rim_blender.py` | Measures a generated rim (face profile, window outline, bolts, lugs, bore) so it can be rebuilt as clean geometry |
| `recipes/` | Example recipes |
| `test_wheel_maker.py` | Checks that need neither the game nor Blender: `python -m pytest test_wheel_maker.py` |

It is an ordinary command-line program. It does not use AI or the internet. Keep this folder next to
[`fob-modules`](../fob-modules/), as it is in the repository (it shares the converter code).

## What you need

- **Expeditions** and its map editor, installed and run once. The game's own `ResourceConverter`
  converts the rims.
- **[Python](https://www.python.org/) 3.10+**, then `pip install -r ../fob-modules/requirements.txt`.
- **[Blender](https://www.blender.org/)** 4.x or 5.x. The tool finds it, or you can set `BLENDER`.

Close the game before `--install` or `--remove`.

## Use it

```
python make_wheels.py recipes/my_rims.json --plan      # measure the fit and show what it would make
python make_wheels.py recipes/my_rims.json             # build the rims and renders; changes no game files
python make_wheels.py recipes/my_rims.json --install   # also put them on the recipe's truck
python make_wheels.py recipes/my_rims.json --remove    # take out exactly what --install added
python make_wheels.py recipes/my_rims.json --clean     # delete this recipe's build files from Media
```

Renders of each color (face, three-quarter, cut-away, back) go to `recipes/out/<name>/renders/`.
Look at them before you install.

## The recipe

```json
{
  "name": "my_steelies",
  "ui": "Steelie",
  "base": "wheels_heavy_single",
  "profile": "steelie",
  "colours": {
    "black": ["Gloss Black", [18, 18, 20]],
    "white": ["White", [236, 236, 230]]
  },
  "target": {"mod_dir": "%USERPROFILE%/Documents/My Games/Expeditions/base/Mods/.modio/mods/<id>", "truck": "my_truck"}
}
```

| Key | Meaning |
|---|---|
| `name` | Lower case, digits and `_`. Names the wheel class, meshes and textures, so it must be new in that mod |
| `ui` | The rims' name in the garage: "Steelie - Gloss Black" |
| `base` | A wheel class the truck already takes (see its `CompatibleWheels` lines). The new set copies its tires and is measured against its rims |
| `profile` | `deep_beadlock` (deep dish, beadlock ring, 24 bolts), `window_beadlock` (cast face with nine windows, 8 lug nuts, center cap, beadlock ring with 36 bolts), `steelie` (plain pressed steel), or a profile written out in full (see `profiles.py`) |
| `windows`, `lugs`, `cap` | Change a profile's windows (count, size), lug nuts or center cap, e.g. `"windows": {"count": 8}` |
| `bolt_rgb`, `bolt_shading` | Own color for the bolts and lug nuts (default: the trim color) |
| `cap_rgb`, `cap_shading`, `cap_paint` | Own color for the center cap, or `"cap_paint": true` to paint it in each variant's color |
| `colours` | `key: [name, [r, g, b]]`, one rim per color; the color goes on the painted parts |
| `trim_rgb`, `back_rgb` | Color of the bright parts (default chrome) and of the unseen back (default near black) |
| `trim_shading`, `back_shading`, `paint_shading` | Shading-map values `[metal, roughness, AO]`, 0-255 |
| `tyre_prefix` | The tires are renamed "<prefix> - All-Terrain" etc. so the set is told apart in the tire menu (default `ui`); `tyre_names` sets them one by one |
| `keep_stock_rims` | `true` keeps the base class's own rims beside the new ones |
| `bolts`, `segments` | Bolt count and smoothness (default from the profile, 128) |
| `fit` | Hand overrides in tire units: `R`, `y_face`, `y_back`. Normally left out |
| `fits`, `lug_pattern` | The truck the rim bolts onto (default: the target's truck). `lugs.py` gives its lug count, which replaces the design's. A truck not listed there is refused until you add it or give `"lug_pattern": [count, bolt circle in mm]` |
| `target` | `{"mod_dir": ..., "truck": ...}` for an installed truck mod (its paks are edited after one backup each, `*.wheelmaker_bak`), or `{"media_truck": ...}` for a truck you are making in Media |

## A rim from a photo

For a real rim you have a photo of, don't approximate it with a profile: have Tripo (or similar) make a
model from the photo and give the recipe a `rim` block instead of `profile`:

```json
"rim": {"kind": "photo", "glb": "tripo/my_rim.glb",
        "remove": [{"a": 57, "da": 16, "r_max": 0.875, "y_min": 0.06}],
        "flatten": [{"a": 0, "da": 16, "r_min": 0.25, "r_max": 0.83, "y_max": -0.08, "plane": true},
                    {"r_min": 0.86, "y_min": -0.30, "radial": true}],
        "ring_r": 0.80, "ring_d": 0.08, "cap": {"r": 1.06, "dome": 0.08}}
```

`photo_rim_blender.py` keeps the generated mesh and its own normals and normal map (the proven route for
photo rims) and turns the face outward. It deletes small loose bits and any `remove` regions (angle `a`
± `da` degrees, inside `r_max` of the radius, behind `y_min`). It flattens any `flatten` regions:
`plane` presses carved lettering level, `radial` smooths a plain barrel. It splits the faces into body,
beadlock ring (outside `ring_r`, within `ring_d` of the front) and bolts (gold/yellow texels on the ring),
adds a center cap if asked, and sizes the rim to the base class like any other. The body takes
`trim_rgb`, the ring each color, the bolts `bolt_rgb` and the cap `cap_rgb`; the detail comes from the
normal map and a baked AO shading map. Regions use the rim's own units: angles round the axle, radii
and depths as fractions of its radius.

### When the generated mesh is too rough: measure it and rebuild

A generated rim is often rough (ragged window edges, slivers, holes) even after clean-up. A wheel is a turned,
symmetric part, so the better route is to measure the generated model and rebuild it exactly:

```
blender -b --factory-startup -P measure_rim_blender.py -- my_rim.glb measure.json out_dir
```

That writes the face profile, one window outline averaged over every window, bolt and lug counts and circles,
and the bore, plus `out_dir/measure.png`: the model face-on with the outline drawn on every window, to check by
eye. Put the numbers into a recipe's own `profile` with `"scale": "R"` (depths in rim radii) and
`"windows": {"outline": [[r, half_angle], ...], "count": ..., "phase": ...}`; the lathe then builds it with exact
circles, sharp windows and real bolt heads. Smooth the measured face (fit a curve) before using it, or the
model's noise turns into rings.

## How the fit works

Every wheel class draws its tire at radius 1, and the truck's `CompatibleWheels` line scales the whole
wheel. So a rim only has to match its class's stock rims in those units. `fit.py` reads the stock rim
and tire meshes and takes:

- **size**: the stock rims' radius, including the lip;
- **inner face**: where the stock rims end on the hub side;
- **outer face**: where the tire meets the rim (its bead), plus the median distance the stock rims
  stand proud of it, which is 1 to 3 cm on the game's own wheels.

After building, the tool checks the converted rim against the measurement and refuses to install a
rim whose face sits outside the stock rims' range. A rim that stands further out looks stuck on, not
fitted.

The set gets one `CompatibleWheels` line beside each of the truck's lines for the base class, at the
same scale and offset, so every tire size the truck takes gets the new rims.

## Limits

- The rims are lathed: round shapes with bolts, plus cut-through windows where the profile has them. For a rim copied from a
  product photo, use a photo rim (above).
- The target is a truck mod or a truck in Media. Fitting the trucks that came with the game takes a
  change to the game's own files, which this tool does not make.
- A save with the rims fitted names them. Refit other rims in game before `--remove`, or the save
  loses the part.

# D's Nutz for truck mods

Hangs **D's Nutz** off the rear hitch of a truck from a mod in *Expeditions: A MudRunner Game*:
all eight pairs, each with its perk, fitted from the garage's **Rear** menu, swinging from a shackle
on a tab under the hitch.

Not affiliated with or endorsed by Saber Interactive.

- **How it works, step by step:** [D's Nutz on mod trucks](https://pr1m4lc0d3.github.io/expeditions-map-guide/65-vehicles/ds-nutz.html), in the modding guide
- **D's Nutz on the trucks that came with the game?** You don't need this tool: get
  **Doc's Rocks D's Nutz** on [mod.io](https://mod.io/g/expeditions/m/docs-rocks-ds-nutz) (PC only, one installer).
  **Install that first anyway:** this tool copies the eight pairs from it.

| Script | What it does |
|---|---|
| `add_ds_nutz.py` | Measures the truck's rear hitch, saves a picture of it, then gives the truck an empty D's Nutz hitch slot and the eight pairs that fit it |
| `test_ds_nutz.py` | Checks that need no game: `python -m pytest test_ds_nutz.py` |
| `build_exe.py` | Builds **D's Nutz for Truck Mods.exe** from this folder |

It is an ordinary command-line program. It does not use AI or the internet. It needs no Blender
and no editor: the meshes and textures come ready-made from the D's Nutz you installed.

**No Python?** Download **D's Nutz for Truck Mods.exe** from this repository's
[Releases](https://github.com/Pr1m4lc0d3/expeditions-tools/releases) and double-click it. It asks
which mod and which truck, shows you the picture, and asks before it changes anything.

**Using an AI assistant?** Point it at [AGENTS.md](AGENTS.md) and say "put D's Nutz on my truck".

## What you need

| Dependency | What for | Cost |
|---|---|---|
| **Expeditions** on PC (Epic or Steam) | The game | You own it |
| **Doc's Rocks D's Nutz**, installed from mod.io | The eight pairs this tool copies | Free |
| **[Python](https://www.python.org/) 3.10+** with `numpy` and `Pillow` | Running the script (not needed for the exe) | Free |

## Use

Close the game first.

```
python add_ds_nutz.py
```
asks step by step. Or say it all at once:

```
python add_ds_nutz.py --mod-dir "<Documents>\My Games\Expeditions\base\Mods\.modio\mods\<id>" --truck <name> --plan
python add_ds_nutz.py --mod-dir "<...>\<id>" --truck <name>
python add_ds_nutz.py --mod-dir "<...>\<id>" --truck <name> --remove
```

| Option | What it does |
|---|---|
| `--plan` | Measure and save the picture only (`Documents\My Games\Expeditions\DsNutz\<truck>_hitch.png`) |
| `--nudge DX DY DZ` | Move the hang point by that much, in meters: x forward, y up, z to the truck's left |
| `--at X Y Z` | Use exactly this hang point (truck model space, meters) |
| `--remove` | Take D's Nutz back out: only what this tool added |
| `--release-dir` | Where D's Nutz is installed, if the tool does not find it |

## What it changes

In the truck mod's folder, after one backup of each pak (`*.dsnutz_bak`):

1. The truck class gets one empty slot, `DsNuts<Truck>M<mod id>`, at the measured hang point. The mod id in
   the name keeps a mod truck that shares a vanilla truck's name from listing the vanilla pairs too.
2. The truck's pak gets the eight pairs (`classes/trucks/.../ds_nutz/<truck>_ds_nuts_<color>.xml`) and the
   eight meshes (`prebuild/meshes/trucks_ds_nutz_*`); `pc.pak` gets the textures.

`--remove` takes out exactly that; the meshes and textures go when the last truck in that mod loses its pairs.

## How the hitch is found

The truck's converted mesh is read from the mod. Upward rays along the truck's centerline find the lowest
solid underside near the back that is flat enough for the tab (five rays agree within 12 mm); the shackle pin
goes 20.5 mm under it. Some truck builders store the whole body relative to the chassis bone: if the steel
reaches far below the ground the truck's own wheels stand on, the tool adds the chassis bone's placement.

Checked against hand-placed hitch points on seven trucks: five match to the millimeter, one is 3 cm off. Some
meshes use a layout the reader cannot follow; for those the tool says so, and you give the point with `--at`.

**Always look at the picture.** It shows the rear of the truck from the side and from behind, the wheels and
the ground in blue, and the pair in orange.

## Sharing

Changing a truck on your own PC is yours to do. Uploading someone else's truck with D's Nutz added needs their
permission or their license. A mod.io update of that truck replaces its paks: run the tool again.

**Not yet checked in game on a third-party truck mod.**

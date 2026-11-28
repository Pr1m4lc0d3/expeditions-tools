# Sticker spots

Adds exterior sticker spots to a **truck from a mod** in *Expeditions: A MudRunner Game*, so the
garage's **Exterior stickers** menu works on it like on the trucks that came with the game: every
stock sticker, plus your own **My Sticker 1-10** if you have
[Sticker Maker](https://mod.io/g/expeditions/m/docs-rocks-sticker-maker).

Not affiliated with or endorsed by Saber Interactive.

- **How it works, step by step:** [Sticker spots on mod trucks](https://pr1m4lc0d3.github.io/expeditions-map-guide/65-vehicles/sticker-spots.html), in the modding guide
- **Just want your own pictures on the trucks that came with the game?** You don't need this tool:
  get **Sticker Maker** on [mod.io](https://mod.io/g/expeditions/m/docs-rocks-sticker-maker) (PC only, one installer)

## Why it needs you

Sticker Maker only works on the game's own trucks, on purpose. Every mod truck's body is modelled
differently, and no program can tell by itself whether a spot sits on clean paint or across a door
gap, a badge, or a door the truck can swap out. So this tool **proposes, draws, and waits**: you
look at the picture, say where each spot should go, and only then does it install.

It is made to be driven by an **AI assistant** (Claude Code, Codex, or any assistant that can run
commands on your PC). Point it at [AGENTS.md](AGENTS.md) and say "add sticker slots to my
<truck>". It does the reading and the commands; you look at the pictures and say yes. You can also
run every step yourself.

It is an ordinary command-line program. It does not use AI or the internet itself, and it ships
none of the game's files: it reads the sticker list from your own installed game.

## What you need

| Dependency | What for | Cost |
|---|---|---|
| **Expeditions**, installed (Epic or Steam) | The tool reads the game's sticker list from it | You own it |
| **The truck mod**, installed through the game's mod.io browser | The truck that gets the spots | Free |
| **[Python](https://www.python.org/) 3.10+** | Running the tool. Then `pip install -r requirements.txt` | Free |
| **An AI assistant** (optional) | Driving the steps for you, from [AGENTS.md](AGENTS.md) | Varies |

Close the game and the map editor before `install` or `remove`.

## Use it

```
python sticker_spots.py trucks                                       which trucks you have, with their ids
python sticker_spots.py scan    --mod 3815132 --truck Toyota_Tundra  propose spots, draw the picture
python sticker_spots.py set     --mod 3815132 --truck Toyota_Tundra --spot door_r --centre 0.94 0.80
python sticker_spots.py add     --mod 3815132 --truck Toyota_Tundra --spot tailgate --view top --centre -2.4 0 --size 0.5
python sticker_spots.py drop    --mod 3815132 --truck Toyota_Tundra --spot roof
python sticker_spots.py preview --mod 3815132 --truck Toyota_Tundra  redraw the picture
python sticker_spots.py install --mod 3815132 --truck Toyota_Tundra  put the spots in the game
python sticker_spots.py remove  --mod 3815132 --truck Toyota_Tundra  take them out again
```

The plan and the picture go to `Documents\My Games\Expeditions\StickerSpots\`. The picture shows
the truck from the left, top and right, shaded so that **door gaps, panel edges, badges and
handles show as dark lines**, with rulers in metres. Each spot is a box: green over clear paint,
amber when something is under it (the printed `LOOK:` note says what). The first scan of a
detailed body can take a few minutes; every redraw after that takes a second or two.

In the game: garage, the truck, **Accessories > Exterior stickers**.

## Good to know

- **A mod.io update of the truck replaces its files, and the spots go with it.** Your plan is
  kept: run `install` again after an update, before loading a save that wears one of the stickers.
- **The spots are on your PC only.** A co-op partner without them sees no sticker there.
- **Never upload someone else's truck** with spots added unless you made it or its licence allows it.
- `remove` refuses while a save has a sticker fitted on one of the spots: take it off in the
  garage first.
- The first `install` leaves a copy of the mod's file beside it, `<name>.pak.stickerspots_bak`.

| File | What it does |
|---|---|
| `sticker_spots.py` | The tool: scan, picture, set/add/drop, install, remove |
| `autofit.py` | Reads the truck's body, proposes spots, makes the side and top views |
| `patch_writer.py` | Bends the flat sticker patch in `kit/` onto the body, no Blender needed |
| `spots_game.py` | Finds the game and your Expeditions folder; writes mod files safely |
| `saber/stock_mesh.py` | Reads the game's converted mesh format |
| `test_sticker_spots.py` | Checks that need neither the game nor a mod: `python -m pytest test_sticker_spots.py` |

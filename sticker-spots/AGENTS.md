# Sticker spots: instructions for an AI agent

A user who says **"add sticker slots to my truck"** (or names a mod truck) wants exterior sticker
spots on a truck from a mod: places in the garage's **Exterior stickers** menu where they can put
any sticker the game has. You do the reading and the commands. **The user decides where every
spot goes.** You never install a spot they have not seen in the picture and agreed to.

Why a person has to look: every mod body is modelled differently. A spot the scan proposes can
cross a door gap, sit on a badge, or land on a door the truck can lose. The tool marks what it
can see; only the user can say it looks right.

## Before you start

- **Windows, Python 3.10+,** then `pip install -r requirements.txt` in this folder
  (numpy, scipy, Pillow).
- **Expeditions installed** (Epic or Steam); the tool finds it. It reads the game's own sticker
  list from it, so it ships none of the game's files.
- **The truck mod installed** through the game's mod.io browser, and enabled.
- **Optional:** with [Sticker Maker](https://mod.io/g/expeditions/m/docs-rocks-sticker-maker)
  installed, the new spots also offer the user's **My Sticker 1-10**.
- **The game and the map editor closed** before `install` or `remove`; the tool refuses otherwise.
- Not for the trucks that came with the game: they already have sticker spots. For the user's own
  pictures on those, point them to Sticker Maker.

## The job

1. **Find the truck.**
   ```
   python sticker_spots.py trucks
   ```
   Each line is `--mod <id> --truck <name>    (mod title)`. One mod can hold several trucks.
   Ask which one if it is not obvious. Use those two values in every command below.

2. **Scan.**
   ```
   python sticker_spots.py scan --mod <id> --truck <name>
   ```
   It proposes up to four spots (`door_l`, `door_r`, `hood`, `roof`), writes the plan and a
   picture, and prints the paths and one line per spot:
   ```
   door_r     right centre 0.94 0.80  size 0.60 x 0.60 m
   hood       top   centre 2.26 0.00  size 0.75 x 0.75 m   LOOK: a line runs top to bottom through it at x = 2.07, 2.43
   ```

3. **Show the user the picture.** Open the `.png` (or send it to them) and look at it yourself.
   It has three views: LEFT side, TOP, RIGHT side. Each is shaded by the angle of the surface,
   so **door gaps, panel edges, badges, handles, vents and creases show as dark lines**. Rulers
   are in metres. Each spot is a box: **green** = clear paint under it, **amber** = something
   under it, explained by the `LOOK:` note. Amber is not an error; it is a reason to look.

4. **Ask the user where the spots should go,** then move them. Good places, and what to say:
   - **Doors:** the middle of one door panel, clear of the door gap, handle and window. Ask which
     door if the truck has two each side.
   - **Hood:** flat paint ahead of or behind a scoop or bulge, or the user may prefer none.
   - **Roof:** clear of roof racks the truck can carry (a rack hides it).
   - **Never on a part the truck can change:** a door, hood or panel that is an add-on with
     options (some trucks have several doors, or doorless versions) leaves the sticker floating
     when the part changes. If in doubt, ask the user whether that panel ever changes in the garage.
   - Typical sizes: door 0.5-0.6 m, hood 0.6-0.8 m, roof up to 1.1 m. A sticker is square.

   Commands (each one redraws the picture and prints the notes again):
   ```
   python sticker_spots.py set  --mod <id> --truck <name> --spot door_r --centre 0.94 0.80
   python sticker_spots.py set  --mod <id> --truck <name> --spot hood --size 0.6
   python sticker_spots.py add  --mod <id> --truck <name> --spot tailgate --view top --centre -2.4 0 --size 0.5
   python sticker_spots.py drop --mod <id> --truck <name> --spot roof
   ```
   **Coordinates:** metres in the truck's own space, read off the rulers. In the LEFT and RIGHT
   views, x runs along the truck (front is +x; the LEFT view is drawn mirrored so the front points
   left) and y is height. In the TOP view, x runs along the truck and y across it (+y is the
   truck's left side). Mirror a door spot to the other side by keeping the same x and y.

   **To centre a spot on a panel,** read the panel's two dark edge lines off the ruler and take the
   middle: a front door from x 0.36 to 1.49 has its middle at 0.925. Do the same for height
   between the window line and the bottom edge. Do not trust the scan's first guess for doors:
   on a four-door cab it can straddle the gap between the doors.

5. **Repeat 3-4 until the user says the picture is right.** Show the new picture every time.

6. **Install,** with the game and editor closed:
   ```
   python sticker_spots.py install --mod <id> --truck <name>
   ```
   Success prints `installed N sticker spot(s) on <name>: ...`. Anything else is a failure:
   report the message as it is. Never edit the mod's pak by hand.

7. **Tell the user how to check it in game:** garage, the truck, **Accessories > Exterior
   stickers**. Each new spot lists every stock sticker (and My Sticker 1-10 with Sticker Maker).
   Pick one per spot and look at it from the side. If one sits off: they tell you which way,
   you `set` it, they agree to the new picture, close the game, you `install` again. A reinstall
   replaces the old spots.

## Undo

```
python sticker_spots.py remove --mod <id> --truck <name>
```
It takes out exactly what `install` added. It refuses while a save has a sticker fitted on one
of the spots (the save would name a part that is gone): the user takes that sticker off in the
garage first. `--force` overrides that; use it only if the user says so after you explain it.
The first install also leaves a copy of the mod's pak beside it, `<pak>.stickerspots_bak`.

## Rules

- **Never install without the user's yes to the current picture.**
- **A mod.io update of the truck mod replaces its paks, and the spots go with it.** The plan is
  kept in `Documents\My Games\Expeditions\StickerSpots\`: run `install` again right after an
  update, before loading a save that wears one of the stickers.
- **The spots exist only on this PC.** In co-op, a partner without the same spots sees no
  sticker there. Untested beyond that.
- **Never upload someone else's truck** with spots added, and do not help publish one, unless the
  user is its author or shows its licence allows it. Changing it on their own PC is fine.
- One truck at a time. Spots on two trucks of the same mod are kept apart by the truck's name.
- Do not change the sticker add-on class the tool writes (camera, price, category): the garage's
  sticker menu only offers stickers on add-ons that look like the stock ones.

## Files

| Where | What |
|---|---|
| `Documents\My Games\Expeditions\StickerSpots\<id>_<truck>.json` | The plan: one entry per spot (`kind`, `view`, `centre`, `w`, `h`; `right`/`down` set the sticker's orientation, leave them) |
| `...\StickerSpots\<id>_<truck>.png` | The picture |
| In the mod's pak | `classes/trucks/stickerspots/stickerspots_<truck>_<spot>.xml`, `prebuild/meshes/trucks_stickerspots_<truck>_<spot>`, `classes/customization_presets/stickerspots.xml`, and a marked `<!-- sticker spots (sticker_spots.py) -->` socket block in the truck's class |

How it works, for a user who asks: https://pr1m4lc0d3.github.io/expeditions-map-guide/65-vehicles/sticker-spots.html

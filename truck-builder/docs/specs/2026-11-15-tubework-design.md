# Doc's Rocks Tubeworks: racks, bumpers and armor for any truck (2026-11-15)

Name: **Doc's Rocks Tubeworks** (owner 11-15). In the code it's the `truck_builder.tubework` package.

Status (2026-11-17): in progress.
- **Built:** the survey; the order (`order.py`: format, words table, OK stamp over a geometry hash); the frame graph (`frame.py`: joints, free-end check, triangle count); the fender designer, driven by the order (`orders/espolon.json`), with hug, heal panels and black liner; the clearance check; the review renders; the grid side view (`grid_view.py`); the install guard (`guard.py`: game closed, OK stamp must match, pak backup and diff), wired into `build.py --install`.
- **Proven:** the Espolón tube fenders, installed and OK'd in game 11-17. Rebuilding them from the order gives the same geometry hash as the approved install.
- **Roof rack designer built 11-17** (`pieces/roof_rack.py`). It measures the bed (top's crown + 2.5 cm + slat + floor tube), the cage clamp heights (the recipe cage's rail center line) and the bumper foot edge (the top face's vertices); the shape comes from the order (`orders/espolon.json`, roof_rack piece). **Proof: it rebuilds the Espolón full rack within 1.17 mm of the installed one** (exact surface distance, `check.parts_distance`; controls read 0.00 mm against itself and 3.00 mm for a 3 mm shift). Its checks pass: floor flat to 0.0 mm, 26.2 mm over the hardtop, the clamps and their legs off the top by 3.5 mm, the body 69.5 mm, the spare 169 mm, the carrier 164 mm. The build still uses `fullrack.DEFAULTS` until the owner OKs the switch.
- **Not built yet:** the slider and bumper designers; `parts.py` and `wire.py` as their own modules; the mod-pak and vanilla install targets; the rack's own free-end graph (fullrack builds its welds by hand).

## What it is

Tubeworks is one tool that designs, checks, renders and installs tube-and-plate add-ons for any truck in Expeditions:
- roof racks;
- bumpers (tube front hoops, stingers, rear bumpers with leg mounts);
- body armor: tube flares, rock sliders, corner and rocker guards;
- later, an exo-skeleton: tubes that tie the rack, flares, sliders and bumpers into one look.

You ask for it in a short sentence, such as "full-length rack, rear legs to the bumper, spread front rail" or "tube flares matching the sliders". Claude turns the sentence into an **order** (a small JSON file) and shows it back before anything is built.

The tool generalizes what the Espolón full rack proved on 11-15 (`truck_builder/fullrack.py`). It does **not** replace the per-truck builders. The CJ-7 builders copy real products (Garvin, MetalCloak, Rock Hard) from their makers' drawings, and they stay as they are. Tubework is for pieces designed in a style, not copied from a catalog.

## What it must never do

These are the owner's standing rules. The tool enforces each one in code, so it can't be skipped:
- **Renders and an OK before any install.** `install` refuses unless the order carries the owner's approval stamp for this exact geometry (see "Review").
- **Game closed.** `install` refuses while Expeditions.exe runs (the check in `build_cj7_rear_bumper.game_running`).
- **Never write saves.** The tool never opens CompleteSave.dat or any slot for writing. It reads nothing from saves either; the truck's fitted parts come from the order.
- **Flat floors.** A rack floor is flat across and along. The check fails if slat tops differ by more than 1 mm.
- **Human welds.** Every member ends on another member, a plate, a mount or a cap, with a weld bead. A free end fails the build.
- **Belongs to the car.** Each order names a style (below), and every piece on a truck shares one tube family, so flares match sliders and the rack.

## How it works, start to finish

1. **Survey** the truck once: read its meshes and sockets out of the paks and save a fit file.
2. **Intake**: ask the questions below before drawing anything.
3. **Your line**: you mark up a grid side view of the truck; the tool reads your line from the grid.
4. **Order**: Claude writes the order from your answers and your line, and shows it to you.
5. **Design**: each piece is built in code from the survey and the order.
6. **Self-check**, before you see anything: close-ups and the checks (below, and section 5).
7. **Render** the pieces on the truck and send you a contact sheet.
8. **Your OK**, stamped into the order.
9. **Pack and install** with the game closed, then survey the installed truck again. You check it in the game.

## Intake: the questions to ask first (owner 11-15)

Written after the Espolón fenders, where each of four wrong rounds came from a question that wasn't asked or a guess made instead. Claude asks these briefly, in one message, before drawing anything. An answer you've already given (in the request, an earlier piece, or memory) isn't asked again.

1. **What's the reference?** A real product (find the maker's install drawings first), a photo, or your own drawing. For a piece styled to the car, get your line on the grid side view (step 3).
2. **What does each end land on?** Name the part and the surface for every end: the slider's top plate, the body skin, the bumper, a post, another tube. Nothing ends in the air (the no-gaps rule).
3. **Does the body get cut?** The default is no cut beyond the tire's room (the biggest tire, at full travel, plus 5 cm). A piece sits ON the panel and goes 1 cm into it. Any bigger cut is asked about, never assumed.
4. **What must it clear?** The tire sizes the truck offers, lift and suspension travel, steering lock, and every fitted part nearby (rack legs, bumpers, lamps, grille, doors, spare).
5. **Your dimensions and angles.** How far out it stands (for example 3 in at the front, 6 in at the back), each rise and drop, and which body lines it follows (a crease, a vent's edge, the slider's end angle).
6. **Finish details.** Tube size, ball ends or caps, plates, welds, color. The default is the truck's style (section 2).
7. **How it fits in the game.** Does it replace a stock part? What does it need fitted (RequiredAddon)? Its price, and whether it's an upgrade or always fitted.

## The grid side view (owner 11-15)

Reading your strokes off a plain render cost at least two rounds: the post position and the rear slope were read wrong. So the tool renders an orthographic side view of the truck (no perspective) with a labeled grid in truck meters, every 10 cm, and the tire envelope drawn in. You draw on it. Claude reads your line from the grid lines, not by eye, and states the points it read back to you before building.

## Self-check before you see anything (owner 11-15)

Every render set gets these first, and anything wrong is fixed before it's sent:
- close-ups of the nose, each wheel well from outside and from the front, and every end and joint;
- nothing pokes through the body, the grille or the hood (wheel tubs, skirts, walls included), and no torn or jagged cut edges;
- every end lands on a part, buried past its surface, with a weld bead along the real seam;
- every piece's faces point outward;
- clearances (section 5), and the line matches your marked-up line point for point.

## 1. Survey: measuring any installed truck

The survey reads the real mesh surfaces, not bounding boxes. The first Espolón full rack cut into the hardtop because a box said it was clear.

**Where the truck comes from.** The survey finds the truck class by name in any of:
- `initial.pak` and the DLC paks (vanilla trucks);
- a mod pak (a mod.io folder like the CJ-7's `Jeeps.pak`, or a local mod);
- a truck-builder recipe (the Espolón, the Alpenlooper), after `build`.

**What it reads.**
- The truck XML: every `AddonSockets` group, its `Socket` names, `Offset`, `ParentFrame` and `DefaultAddon`.
- Every add-on class that can go in those sockets: its `Mesh`, `Category` and `InstallSocket`.
- The meshes. Shipped meshes are read with `saber/stock_mesh.frame_blocks` (frame by frame, with faces). Mod-converted meshes are read with `build_bronco_rack_mounts.decode_positions` (points only) and `frame_scales` (frame names).

**Placing the add-ons.** Each add-on mesh is put in truck space at its socket's offset on its parent frame. The memory note on removable tops says add-on meshes are measured from truck zero with no root shift; the survey uses that rule and checks it against one known part per truck (for example the stock bumper against the body's frame horns).

**What "installed" means.** The order lists the setup to measure against, for example `["hardtop", "sport_cage", "rockhard_rear_bumper_36", "spare_36"]`. Unlisted sockets use their `DefaultAddon`. For a part that comes in sizes (the CJ-7's 34/36/38 in spares), the survey measures every size the order allows and checks the worst case.

**Labels.** The tool needs to know which mesh is the hardtop, the cage, a bumper or the spare. It labels each add-on by its socket and class Category first (`top`, `bumper_front`, and so on). Anything it can't label goes into the fit file as `unknown`, and the survey stops and asks. It never guesses a label.

**Landmarks.** From the labeled surfaces the survey finds the shapes the designers use:
- the roof or hardtop crown along x (`rack.crown`), and its highest point;
- the windshield header and post lines;
- the cage side rails (center line and radius), where the cage is fitted;
- the tub sides, the tail panel plane, and the rear body corners;
- the bumper ends and the frame horns;
- the spare and carrier envelopes;
- the wheel envelope: the largest tire any fitted wheel set offers, at full suspension travel up and down, and the front wheels swept through full steering lock.

Each landmark is saved with how it was found (`auto`, or `pinned` by hand). The survey also renders each landmark on the truck (a colored line on the white body), so a wrong one shows up before it costs a design.

**The fit file.** `fits/<truck>.json` plus `fits/<truck>.npz` (the labeled point clouds and triangles). It's built once per truck and setup, and rebuilt when a pak changes (it stores each source pak's size and date).

## 2. The order

Claude writes the order from your sentence. You can also edit it by hand.

```json
{
  "truck": "thunderbird57_cc0",
  "setup": ["hardtop", "cage", "rear_bumper", "spare_carrier"],
  "style": {"family": "espolon", "finish": "satin_black", "caps": "chrome_bullet"},
  "pieces": [
    {"kind": "roof_rack", "length": "full", "floor": "flat",
     "front": {"mount": "cage_clamp", "rail": "spread"},
     "rear": {"legs": "to_bumper_ends"},
     "carry": ["detector", "drone"], "lamps": {"front": 5, "rear": "wing_tips"}},
    {"kind": "rock_sliders", "step_tube": true},
    {"kind": "tube_flares", "where": ["front", "rear"], "match": "rock_sliders"}
  ]
}
```

**From words to fields.** A fixed table maps the words to fields. A few examples:

| You say | The order gets |
|---|---|
| full-length rack | `length: full` (from over the windshield to the tail) |
| short rack | `length: cab` (over the cab only, like `rack.py`) |
| rear legs to the bumper | `rear.legs: to_bumper_ends` |
| spread front rail | `front.rail: spread` (the rail sits wider than the floor at the front, as the Espolón's ±0.66 over a ±0.55 floor) |
| matching the sliders | `match: rock_sliders` (same tube size, bend radius and ends) |
| no drill / clamp-on | mounts limited to clamps on existing parts |

A word that isn't in the table isn't guessed. Claude asks you what it means and adds the answer to the table, so the next request uses it.

**Style.** A style is a named set: tube sizes, bend radius, end caps, finish, and its lamp type. The first is `espolon`, from the full rack: main tube r 0.019 m, minor r 0.014 m, bend radius 0.06 m, chrome bullet caps, satin black. A second, `trail_armor`, matches the CJ-7's 1.75 in (r 0.0222) MetalCloak-style tube with ball ends, black powder coat. Every piece on one truck uses one style unless the order says otherwise.

## 3. The shared library

All pieces are built from the same parts, in pure numpy (as `fullrack.py` is), in export space (x forward, y left, z up). Geometry stays out of Blender until export.

**Members and joints: a frame graph.** A piece is a graph:
- a **member** is a tube along a path, a flat bar, a plate or a sheet;
- a **joint** is where one member's end lands on another member, a plate, or a mount on the truck.

The library finds the joints itself. A member end within 2 mm of another member's surface is a joint, and it gets a weld bead (`fullrack.weld`). A member end that lands on nothing fails the check and names the member. This is how "members end on members, never cut off in mid-air" becomes a rule the code keeps, not something to remember.

**Parts in the library.**

| Part | Comes from |
|---|---|
| tube along a path, lean rings (3 cm, 12 sides) | `fullrack._tube`, on `glazing.sweep` / `resample` |
| fillet a polyline to a bend radius | `cage.fillet`, `fullrack.chaikin` |
| weld bead | `fullrack.weld` |
| plate, gusset, tab, foot plate | `cage.plate`, `fullrack._box` |
| sheet between two edges (fairings, flare tops) | `rack._sheet` |
| flat slat | the `sweep` call in `fullrack.build` |
| clamp sleeve round a tube (cage, bars) | the front feet in `fullrack.build` |
| ball end, bullet cap | `build_cj7_front_flares.ball`, `fullrack.bullet` |
| bullet lamp, LED light bar | `fullrack.lamp`, `rack.lightbar_at` |
| mirror a half piece | `cage.mirror_path` / `mirror_pts` |

The lean tube is the default. The converter caps one mesh at 65,534 triangles; at 1 cm rings and 20 sides the full rack came to 123,597. The library counts triangles as it builds and drops ring density on straight runs before it ever touches bends.

**Lamps.** A lamp records where its lens tip is and which way it points. Packing turns that into `<ModelAttachments>`: `<Ignition>` flares (IgnitionSignalOrange or Red) for running lights, `<StopSignals>` for brake lights, `<MainHeadLight>` with a HeadLightRay for work lights. That's what the Espolón rack and the CJ-7 bumper already do.

## 4. The piece designers

Each kind of piece is one designer: a function from (survey, order, style) to a frame graph plus its sockets and lamps. They come in this order:

1. **Roof rack** (v1). This is `fullrack.py` with its numbers taken from the survey instead of typed in:
   - bed height: set so the floor tubes' undersides are 2.5 cm over the highest point under them;
   - length from the order (`cab` or `full`);
   - front feet from the mount kind: cage clamps (needs a cage), windshield hinge leaves, or gutter clamps;
   - rear legs: to the bumper ends, down the tail panel, or none;
   - wings, prow and spear only in the `espolon` style.

   The short rack in `rack.py` stays for trucks that already use it.
2. **Rock sliders** (v1): a step tube on gussets off a top plate, ball ends, a formed skid. The outline comes from the tub's bottom edge and the wheel openings in the survey, as `build_cj7_rocker_rails.py` does by hand.
3. **Tube flares** (v1): a tube following the wheel opening at a set reach out from the body, with a sheet top. It ends on the slider's ball or a plate, never in the air.
4. **Front and rear tube bumpers** (v2): a hoop or stinger off a plate on the frame horns, with approach and departure angles reported.
   D-ring (shackle) tabs (relayed by the drone session as the owner's words, 11-24: "Yours are square and thin, too thin to be of use in towing and recovery. They need to be fattened up and rounded") always come from the library: `Custom 3D Assets/Recovery Hardware/tow_tab_<3_4in|7_8in|1in|1_1_4in>.glb`, matched to the same-size shackle. Origin = pin center, pin along X, nose toward -Y, root at +Y 2.45 D, Z up; the shackle goes at the same origin, 1.3 mm lower (3/4in). Never a thin square plate.
5. **Exo-skeleton links** (v3): tubes from the rack's rear legs down to the bumper, from the flares to the sliders, and so on. Each link is its own add-on that needs the pieces it joins (see the open question on "needs both").

## 5. Clearance checks

All checks run on the real surfaces from the survey. Each one prints its worst point and the part it's nearest to. The thresholds below come from what was proven in game:

| Check | Pass |
|---|---|
| Rack floor and tubes over the hardtop, cage, roof | ≥ 2.5 cm (the Espolón's 1.79 m bed clears the 1.728 m crown by 2.6 cm) |
| Legs past the body's tail and corners | ≥ 2.5 cm (Espolón rear legs) |
| Legs past the spare and carrier, at every allowed spare size | ≥ 2.5 cm |
| Flares and fenders from the tire, the largest tire at full travel and full lock | ≥ 7 cm (the CJ-7 fenders) |
| Sliders and bumpers from the tire at full lock | ≥ 7 cm |
| Rack gear: the stock carrier mesh (1.22 m wide, frame ±0.608, feet ±0.31–0.43) placed at its socket | inside the rail, no contact with the rack's tubes |
| Pieces against each other (rack vs cage, flare vs slider) | no overlap except at the joints the order makes |
| Free member ends | none |
| Floor flatness | slat tops within 1 mm |
| Triangles per mesh | ≤ 65,534 |
| Every mesh frame and bone name, after conversion | matches its class exactly, no `.001` (read back with `frame_scales`) |

A piece that collides gets a red heat view in the renders, and the build stops there. The tool doesn't move things to make a check pass; it reports, and Claude changes the order or the designer with you.

Collision: sliders and bumpers aren't driven on, but gear rests on a rack. Any piece that carries gear gets its collision checked with `drive_profile.py`, so nothing floats over the slats (the drivable-surfaces rule).

## 6. Add-on and socket wiring

These rules come from in-game proof:
- **One mesh per add-on.** Mesh `trucks/tuning/<truck>_<piece>`, frame `<piece>_01`, bone `Bone<Piece>_cdt`. Every name is unique across the whole order. Export uses `chassis_blender.export_addon`, which deletes its helper objects so a later add-on's bone doesn't come out as `.001`.
- **Truck space on the right frame.** Pieces bolted to the body (racks, flares, guards) go on the cab or body frame, so they move with the body. Pieces bolted to the frame (bumpers, sliders on frame mounts) go on `ChassisBone_cdt`. The order shows which.
- **Offsets go on the truck's socket.** The game ignores an add-on's own `InstallSocket` offset.
- **A socket group is one item at a time.** Things that must coexist get separate sockets. Things that exclude each other share a group (detector or drone on a rack).
- **What it bolts to, it needs.** Every piece mounted on another add-on carries `<RequiredAddon Types="a, b" />` (any one of them) before its `InstallSocket`, with `cj7_armor_pack.require`. A rack on cage clamps needs the cage; flares on the sliders need the sliders.
- **Replacing a stock part.** When armor replaces a stock piece (flares, sill trim, fenders), that stock piece comes out of the body and becomes the `DefaultAddon` of its own socket, so the armor swaps it out. That's the CJ-7's rear-flares and sill-trim pattern.
- **Stock gear on our racks.** The detector and the drone carriers are copied from `initial.pak` and changed in four places only: RequiredAddon, InstallSocket, UiName, UiDesc (`fullrack.tool_class`). Drone carriers sit 4 cm below their mesh minimum, and they need DLC 06/07.
- **Damage multipliers.** Armor gets multipliers in the range of vanilla outer frames, as the CJ-7 cage and guards do.
- **One rack per roof.** A new rack goes in the truck's existing rack socket, so the truck has one rack or another.

**Where it installs.** Three targets, one adapter each:
- **truck-builder trucks**: through `build.pack`, the way `fullrack.addons` is wired today;
- **mod-pak trucks** (the CJ-7): read, add, validate and write the pak, as `cj7_armor_pack.install` does, with the textures into `pc.pak`;
- **vanilla trucks**: adding a socket means patching the truck's class in `initial.pak`, as the Scout 800 rock lights did on 11-14. This target is off until you say yes (open question 2).

Every install keeps a pak backup until you've checked the piece in the game, diffs the pak (nothing removed, the expected new files), and then deletes the backup, per the no-litter rule.

Consoles: PC first. The console build step is the release's job (`fob_console.py`), not this tool's.

## 7. Review: renders and your OK

**Renders.** For every order, Blender renders the pieces on the truck's own mesh (white body, smooth-shaded like the game, pieces in their finish):
- side, top, front and rear views;
- the game camera's three-quarter view;
- each piece alone;
- a clearance view: the truck in gray, any point under its threshold in red;
- a weld view: every joint marked, any free end circled.

They go on one contact sheet, with a caption line per piece giving its size, mount, sockets, needs and price. They're saved in `Custom Items\<Truck> Tubework\renders\`, with the order copied beside them.

**Your OK.** When you OK the sheet, Claude writes `"approved": {"by": "owner", "date": ..., "geometry": <hash>}` into the order. The hash covers the built geometry, so any change after the OK clears it and `install` refuses until you see new renders.

**After install.** You check in the game. Faults go back into the order or the designer, never into a hand-edited pak.

## Code layout

Everything new lives in the truck-builder repo, beside `fullrack.py`:

| File | Job |
|---|---|
| `truck_builder/tubework/survey.py` | read the truck and its add-ons from any pak, place them, label them, find landmarks, write the fit file |
| `truck_builder/tubework/order.py` | read and check an order; the words-to-fields table; the OK stamp (built) |
| `truck_builder/tubework/guard.py` | install guard: game closed, OK stamp matches, pak backup and diff (built) |
| `truck_builder/tubework/grid_view.py` | the grid side view for the owner's line (built) |
| `truck_builder/tubework/frame.py` | the member/joint graph, the free-end check, triangle counting (built) |
| `truck_builder/tubework/parts.py` | the library: thin wrappers over `fullrack`, `rack`, `cage`, `glazing` |
| `truck_builder/tubework/pieces/` | one file per designer: `roof_rack.py`, `sliders.py`, `flares.py`, later `bumpers.py`, `links.py` |
| `truck_builder/tubework/check.py` | the clearance checks and their report |
| `truck_builder/tubework/render_blender.py` | the review renders and contact sheet |
| `truck_builder/tubework/wire.py` | class XML, sockets, RequiredAddon, lamps, stock gear |
| `truck_builder/tubework/install.py` | the three targets, backups and pak diffs |

The survey's pak readers stay in the Toolkit's `saber` package and are imported from there.

`fullrack.py` stays as it is until the roof rack designer rebuilds the Espolón full rack to within 2 mm of the installed one. After that, `fullrack.py` becomes a thin call into Tubework.

Tests: unit tests for the frame graph (free ends found, welds placed), the order table, and the survey's placement on one stock part per truck. Geometry is proven by rebuilding the Espolón rack and comparing it to the installed mesh. Nothing runs a build to "smoke test" it; imports are checked with `py_compile`.

## Making it tasteful

Passing every check only proves a piece fits. It doesn't make it look good. These rules are about looks, and the tool applies them before you ever see a render.

**Start from real things.** Before any geometry, Claude collects photos of real builds of that kind of piece: tube fenders on restomods, '50s and '60s customs, and Baja and desert trucks. They go in `Custom Items\<Truck> Tubework\reference\`. You see them beside the truck and pick the direction before anything is modeled (the real-references rule). The design copies what makes the real ones work, not an average of them.

**Belong to the car's lines.** Each piece is laid out from the body's own lines in the survey, not from a box:
- a tube runs parallel to a body line it sits near (the fender crown, the belt line, the rocker), within 2°;
- a bend picks up a curve the body already has, such as the wheel opening's arc or the fin's rise;
- where two pieces meet, one line carries on through the joint: flare into slider, slider into bumper. That's the start of the exo-skeleton look.

**Restraint.**
- No tube that doesn't hold something up or close an edge.
- One tube family and one bend radius per truck, so nothing looks borrowed from another kit.
- Even spacing for repeated members (posts, gussets, slats).
- Symmetric left and right, and the same tube height across the truck where pieces sit side by side.

**Finish.** Each style keeps the truck's finish and trim: on the Espolón that's satin black tube, chrome bullet caps, and amber and red lamps only where a real one would sit.

**Choices, then detail.** For each new piece the tool first renders 2 or 3 line options on the truck: plain tubes, no plates or welds, from the side and the game camera. You pick one. Only then is it detailed (plates, welds, lamps) and checked. Fixing a line is cheap at that stage; fixing a finished piece isn't.

**The automatic look checks** catch the sloppy faults:
- kinks: a bend tighter than the style's radius;
- uneven spacing;
- a line that should run parallel to the body and doesn't;
- a joint where two lines don't carry through;
- left and right not matching.

Whether it's attractive is your call, on the renders. The tool's job is to make sure you never get shown something sloppy.

## First proof: Thunderbird tube fenders

The example truck is the Espolón, the '57 Thunderbird (`thunderbird_cc0`, mod 9100012) (owner 11-15). The first piece is **tube fender armor that upgrades its current flares**. The CJ-7 is done, so it's only used as a check case.

Today the Espolón's black flares are part of the body mesh. **Construction (owner 11-15): the CJ-7 front flare's build.** It's the MetalCloak 2262 method, as built in `build_cj7_front_flares.py`:
- two tube rails: an inner one on the body's edge and an outer one standing out past it;
- a flat sheet between them, lying across both tubes' crowns;
- the front leg has a double-angled slope: swept back in plan (MetalCloak's 15° "object deflection") and raked down to its mount.

**Stance (owner 11-15): a crouching panther.** Think of the Batmobile's fenders as the mood: the body sits low and tensed between the wheels, and the fenders rise over each wheel like shoulders and haunches, leaning forward as if ready to spring. That's the mood only: nothing copied from any film car, and no logos. The drama comes from the line, not from more tubes, and the restraint rules above still hold:
- **Haunches.** The outer rail climbs over each wheel well above the body's shoulder line (yellow on the survey sheet), then drops away fore and aft. The body between the wheels reads low.
- **Forward lean.** Each fender's peak sits ahead of its axle, and the trailing side is the long, low slope, so the truck looks poised to pounce.
- **A dart, not an arch.** Each fender's top tube starts low and forward of the wheel, sweeps up over the tire, and rakes back into a pointed tail, so the side view reads as swept and fast.
- **Rear fenders echo the fins.** The rear tube kicks up and back toward the '57's tailfin and ends in a point near it, as the full rack's wings echo the fins from above.
- **Bat-wing trailing edge.** The sheet between the tube and the body ends in 2 or 3 shallow scallops along its trailing edge, cut cleanly between the tube and a short web, never ragged.
- **Layers and shadow.** The tube stands proud of the sheet, and the sheet stands off the body on a shadow gap, so the fender has dark depth from the game camera.
- **Front brow.** The front fender's leading point leans forward like the hooded headlamp brows, with an optional small amber marker sunk into the point.
- **Finish.** Satin black throughout. Chrome only on the bullet tips, matching the rack.

The plan:
1. **Survey the Espolón** with its hardtop, cage, full rack, front bumper, rear bumper and carrier, rocker plates and nerf bars, and every wheel set it offers. The fenders must clear 42 in tires at full travel and full lock (owner 11-08: "for certain"), even though 36 in is fitted now. Render the landmarks (wheel openings, fender crowns, belt line, rocker plates) for your check.
2. **References first:** real tube fender builds that suit a '57, plus dramatic custom cars for mood (swept darts, finned fenders, scalloped edges). You pick a direction.
3. **Line options:** 3 tube layouts on the truck, in the `espolon` style (r 0.019 main tube, the full rack's bend radius), ranging from restrained to most dramatic:
   - a swept dart;
   - a dart with the bat-wing scallops;
   - a full-wing version whose rear fender rises into the fin.

   Each one ends on the rocker plates and the bumper ends. You pick one, or mix them.
4. **Detail and check:** a sheet top or open tube, weld beads, ends on plates, clearances. Then the full contact sheet, beside a render of today's flares.
5. **The swap:** the current black flares come out of the body export and become the default "Stock Flares" add-on in a new socket. The tube fenders replace them there, the same pattern as the CJ-7's rear flares. This is a body export change, so it's rendered and OK'd with the fenders.
6. **Install** with the game closed, then you check it in the game.
7. **Check case:** survey the CJ-7 with its full armor set and run only the checks. This proves the survey on a mod-pak truck. Findings come to you; nothing is changed on its own.

After that, the roof rack designer rebuilds the Espolón full rack from an order and matches the installed one within 2 mm.

## Open questions for you

1. **First truck: answered 11-15.** The Espolón, with tube fenders upgrading its flares.
2. **Vanilla trucks.** May the tool add sockets to vanilla trucks through an `initial.pak` patch, as the Scout rock lights did? Or mod and truck-builder trucks only for now?
3. **Needs both.** `RequiredAddon Types="a, b"` means "a or b". An exo-skeleton link that joins two pieces needs both. Nothing proves the game can say "a and b" yet. The likely way is to chain them (the link needs the flares, the flares need the sliders), but that needs a game test before v3.
4. **How you ask.** For v1 you tell Claude, and Claude writes the order. Do you also want it in the Truck Builder Windows app later, as a form?

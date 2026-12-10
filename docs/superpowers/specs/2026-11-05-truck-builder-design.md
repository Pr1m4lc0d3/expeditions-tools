# Truck Builder: design

Date: 2026-11-05. Status: awaiting owner review.

## Goal

A Windows app: add an image of a vehicle, get a working truck in Expeditions.

We get there in stages. The first truck (1965 Alpenlooper Wanderer 440XC, mod 9100002) took
weeks of hand fixes. A second truck goes through the tool to find what is still fiddly. The app
is built last, on top of a pipeline that has already proved itself.

## The pipeline

    image -> body model -> clean -> measure -> chassis -> truck data -> art -> gates -> install

Each stage is its own unit with one job, and hands a plain file to the next. Every stage after
"body model" can run alone, so an owner-supplied model enters at "clean". The recipe file is the
interface: the app in stage 5 only fills in a recipe and runs the same pipeline.

| Stage | Job | Starts from |
|---|---|---|
| Recipe | Name, story, body model, category, tires, gear choices, your own parts | new |
| Body model | Image to 3D through the user's own Tripo account | `tripo_studio.py`, stage 4 |
| Clean | Calm the generated mesh in place, never rebuild it | `clean_tripo_mesh.py` |
| Measure | Find floor, roof, arches, nose, tail, glass openings, lamps by ray casting | new; methods proven by hand on the Wanderer |
| Chassis | Frame, axles, driveline sized to fit under the body | `build_alpine_truck.py` |
| Truck data | Class files, suspension, wheels, lights, paint, gear sockets | `build_alpine_truck.py`, `alpine_paint.py`, `expedition_racks.py` |
| Art | Store, garage and fleet images, rendered from the model | `vehicle_ui.py`; renders replace game screenshots |
| Gates | Refuse to install anything that fails a known trap | `verify()`, extended |
| Install | Pak, local mod, later the console builds | `port_vehicle.py`, `console_build.py` |

## Rules carried in from the Wanderer

- **The body is master.** It is never stretched. The chassis is fitted under it.
- **The user's parts win.** A supplied part is fitted uniformly and cut into moving parts. It is
  never swapped for a generated one.
- **Clean, never rebuild.** The generated mesh keeps its shape, surface and texture.
- **No default gear.** Racks and carriers are chosen per truck, and the choice is saved.
- **Measure or stop.** If a value can't be measured, the tool says which one and stops. It
  never guesses and carries on.

## Proven mechanisms the chassis stage must keep

- Chassis root `ChassisBone_cdt` is a real weighted bone and the only root. `reroot_fbx()` swaps
  it above the Armature node after export.
- Axles, shafts, links, coils and shocks are one weighted mesh. No AutomaticIK on moving parts.
- Shafts, links and coils blend from the chassis bone to the axle bone along their length. A
  shock body sits on the chassis and its rod on the axle.
- Bones point along +y with no roll, so frames stay unrotated.
- Every visible mesh has a material. The body material is TwoSided.
- `TruckImageSmall` fills the fleet slot. Not yet confirmed in game on the Wanderer.

## Gates

A failed gate stops the install and names the problem in plain words.

- One root, the chassis; every frame at scale 1 and where it was built.
- Overall size and roof height inside the declared class.
- Glass: rays cast from every seat position all hit glass or body.
- Every mesh has a material; no mesh over the 65,534 vertex limit.
- Tires clear the arches at the largest size offered and at full compression.
- Struts stay on both mounts at full droop, checked in a droop render.
- Every image field points at a shipped file, with the right size and alpha. Fleet glyph fields
  use the shared category glyph.
- Textures ship as `.pct` only, never `.pct_header`.

## Build order

**Stage 1: extract and prove nothing changed.** Move the general code out of
`build_alpine_truck.py` into the `truck-builder` package, driven by a recipe. Pass: the Wanderer
builds from a recipe with hand values, and its frames, XML and images match the installed mod.

**Stage 2: measuring.** Replace hand values with measured ones. Pass: measuring the Wanderer's
body lands within tolerance of the values proven in game.

**Stage 3: the second truck.** Concept A, the orange truck the owner chose on 2026-11-03: a Tripo
cab on this chassis, with the stock flatbed and kung through one socket group. Every hand fix it
needs goes back into the tool, then the truck is rebuilt. Pass: a clean rebuild from recipe to the
owner's garage with no hand fixes between.

**Stage 4: image in.** Add the image-to-model front end. Pass: an image the tool has not seen
becomes a truck that loads and drives.

**Stage 5: Windows app.** A wrapper over the recipe, with an installer, in the style of Sign
Maker. Pass: someone without Python goes from image to truck in game.

**Release follows stage 5.** Pages and repo text are prepared along the way. Nothing goes public
without the owner's word.

## Hard problems, named now

1. **Generated models arrive with wheels and underbody fused to the body.** The Wanderer's body
   was generated without that problem being solved by a tool. Cutting a generated model at its
   arches, and rebuilding what was hidden, is the riskiest step in the app. It is why stage 4
   comes after the proof, and it may limit which images work.
2. **Addon positions.** Stock addon models can't be decoded for preview. Racks and bumpers took
   several rounds of garage screenshots. The tool calculates them from the roof and nose. This
   is the part most likely to miss on a first try, so the truck data stage reports these offsets
   and the garage check stays part of stage 3.
3. **What the app depends on.** Blender, the game's own converter, and for image input a Tripo
   account, each user paying for their own credits. The app must find these, say plainly what is
   missing, and state the credit cost before spending.
4. **Consoles.** Every release ships all platforms, but console trucks are unproven for custom
   built trucks. Stage 3 includes a console build check before any page claims them.

## Release

- Code: `Pr1m4lc0d3/expeditions-tools`, folder `truck-builder`, MIT, with its own guide.
- mod.io: added to the Modding Tools page (cover line, description, links file). Standard footer
  from `modio_footer.py`. No lists of what exists, no undated counts. Comments on.
- The guide says what is proven in game and what is not, and uses no custom mod names.
- Disclaim the outside services the tool relies on, as the other tools do.

## Out of scope

- Skid steering and tracked vehicles: the game cannot do them.
- Rigs other than a solid-axle truck for now. Independent suspension comes after the app, if asked.
- Own designed accessories: stock addons only until asked.

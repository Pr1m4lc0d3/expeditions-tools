# Expeditions tools

Tools for modding *Expeditions: A MudRunner Game*, all in one place.

Not affiliated with or endorsed by Saber Interactive.

| Tool | What it does | Where |
|---|---|---|
| **FOB module tools** | Builds custom base modules: a vanilla model with your own stats and price, a recolored vanilla model, or your own 3D model, with the descriptor, store art and packing. | [fob-modules](fob-modules/) in this repository |
| **Map model tools** | Puts your own 3D models on a map: one-command import from `.glb`, and the fix to run after every Pack terrain so the map loads. | [map-models](map-models/) in this repository |
| **Map tools** | Builds and fixes maps from the command line: objectives and story chains from one plan file, earning a custom truck and its parts, gateways and regions, the fix to run after every pack, packing checks and a watcher that tells a long pack from a frozen editor, real-world terrain, roads (joining two road overlays, finding what stands on a road), rivers, empty plant layers, subgroup repair and placed models. | [map-tools](map-tools/) in this repository |
| **Overlay tools** | Pictures for your own roads, fences and guardrails in the map editor's overlay list, and the 41-byte editor fix without which the editor never shows a custom piece's picture. How to make the overlays themselves is in [the guide](https://pr1m4lc0d3.github.io/expeditions-map-guide/20-land/making-overlays.html). | [overlay-tools](overlay-tools/) in this repository |
| **Rock lights** | Adds a five-color rock-light kit to any truck: your own truck in the editor, or on your own PC an installed truck mod. Places the pods from the truck's wheels and mounts them on its own frame. Players who want rock lights on the stock trucks can get the [Doc's Rocks Rock Lights mod](https://mod.io/g/expeditions/m/rock-lights) instead; how it works is in [the guide](https://pr1m4lc0d3.github.io/expeditions-map-guide/65-vehicles/rock-lights.html). | [rock-lights](rock-lights/) in this repository |
| **Sticker spots** | Gives a truck from a mod its own exterior sticker spots, so the garage's sticker menu works on it with every stock sticker and [Sticker Maker](https://mod.io/g/expeditions/m/docs-rocks-sticker-maker)'s My Sticker 1-10. Made to be run by an AI assistant: it proposes spots from the truck's own body and draws them, a person places them by eye, then it installs. How it works is in [the guide](https://pr1m4lc0d3.github.io/expeditions-map-guide/65-vehicles/sticker-spots.html). | [sticker-spots](sticker-spots/) in this repository |
| **Engine ghost** | Puts a truck's engine ghost (the see-through engine shown at start-up and on engine damage) in its engine bay. Reads the truck's own mesh, finds the bay, reports what is wrong, draws a picture and writes the new place into an installed mod or an editor project. How the game places the ghost is in [the guide](https://pr1m4lc0d3.github.io/expeditions-map-guide/65-vehicles/engine-ghost.html). | [engine-ghost](engine-ghost/) in this repository |
| **D's Nutz for truck mods** | Hangs all eight pairs of D's Nutz off the rear hitch of a truck from a mod, on your own PC. Measures the hitch from the truck's model and draws it before anything is installed. How it works is in [the guide](https://pr1m4lc0d3.github.io/expeditions-map-guide/65-vehicles/ds-nutz.html). | [ds-nutz](ds-nutz/) in this repository |
| **Wheel Maker** | Makes a new set of rims for a truck, in as many colors as you like, from one small recipe file, sized and set to the depth of the game's own rims for that truck's tires. | [wheel-maker](wheel-maker/) in this repository |
| **Wheel Options** | Adds more rims to the stock trucks' garage lists, and takes them back out byte for byte. PC only. | [wheel-options](wheel-options/) in this repository |
| **Truck Builder** | Builds a working truck from a recipe file. In development: read its README before expecting a new truck from it. | [truck-builder](truck-builder/) in this repository |
| **Vehicle importer** | Ports SnowRunner trucks into Expeditions: textures, bumpers, tires, store artwork and engine sound handled, plus the Expeditions systems a SnowRunner truck lacks (gear limit, supplies cameras, garage tabs) and a guide to fitting each vehicle a rack for its gear. | [expeditions-vehicle-importer](https://github.com/Pr1m4lc0d3/expeditions-vehicle-importer) |
| **Specialist builder** | Builds custom specialists: portraits, abilities, balance and mod.io publishing. | [expeditions-specialist](https://github.com/Pr1m4lc0d3/expeditions-specialist) |
| **Map and modding guide** | A plain-language guide to building maps and mods. | [expeditions-map-guide](https://pr1m4lc0d3.github.io/expeditions-map-guide/) |

**Some tools depend on outside services you set up yourself.** Making a 3D
model from a picture needs a paid [Meshy](https://www.meshy.ai/) or
[Tripo](https://studio.tripo3d.ai/) account and an image generator (the FOB tools can drive OpenAI's Codex CLI); importing a model
you already have needs Blender. None of these ships with the
tools. Each tool's README lists what it needs and what it costs; read it before
you install.

The tools are also listed on mod.io:
[Expeditions Modding Tools](https://mod.io/g/expeditions/m/expeditions-modding-tools-specialists-trucks).

## License

MIT. See [LICENSE](LICENSE).

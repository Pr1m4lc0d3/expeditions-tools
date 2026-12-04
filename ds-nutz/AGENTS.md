# D's Nutz on truck mods: instructions for an AI agent

A user who says **"put D's Nutz on my truck"** (or names a truck mod) wants the eight pairs of D's Nutz on
that truck's rear hitch, with nothing left for them to do but check it in the garage. Everything about the
pairs (model, colors, perks, prices, swing) is fixed: they are copied from the installed D's Nutz mod. Your
only job is the hitch point, and a person approves it from the picture.

## The job

1. **D's Nutz must be installed** (mod.io: "Doc's Rocks D's Nutz", run its setup). The tool says so if not.
2. **Find the truck mod.** A folder under `Documents\My Games\Expeditions\base\Mods\.modio\mods\<id>\` with a
   pak holding `classes/trucks/<name>.xml`. One mod can hold several trucks; ask which.
3. **Close the game.** The tool refuses to write while `Expeditions.exe` runs.
4. **Plan and show the picture:**
   ```
   python add_ds_nutz.py --mod-dir <folder> --truck <name> --plan
   ```
   It prints the hang point and saves `Documents\My Games\Expeditions\DsNutz\<name>_hitch.png`. Open the
   picture and show it to the user. Look yourself first: the orange pair should hang from the rear of the
   truck's steel (bumper, hitch or crossmember) and clear the blue ground line. If it does not, use
   `--nudge DX DY DZ` (meters; x forward, y up, z left) and plan again.
   If the tool says it cannot read the underside, ask the user where the hitch is, or find it from the mod's
   own rear sockets in the truck class, and use `--at X Y Z`.
5. **Only when the user approves the picture:**
   ```
   python add_ds_nutz.py --mod-dir <folder> --truck <name> [--nudge ...|--at ...]
   ```
6. Tell them: start the game, open the truck in the garage, look in **Rear**, pick a pair.

## Never

- Never run it on a mod the user wants to upload unless the truck is theirs, or they have its author's
  permission. Changes on their own PC are theirs to make.
- Never hand-edit the paks. To redo a placement: `--remove`, then run again.

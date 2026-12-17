# Skid Steer: instructions for an AI agent

A user who says **"give my truck skid steering"** (or "make it turn like a tank / a Sherp / a skid loader") wants a
**Skid Steer** suspension option on that truck and the plugin installed, with nothing left for them to do but pick
it in the garage and drive.

## The job

1. **Close the game.** The tool refuses to write while `Expeditions.exe` runs.
2. **Install the plugin once:** `python add_skid_steer.py --plugin` (or the release .exe, option 3). It refuses to
   overwrite a `version.dll` that isn't this plugin's: tell the user what owns it and stop.
3. **Find the truck mod:** a folder under `Documents\My Games\Expeditions\base\Mods\.modio\mods\<id>\` with a pak
   holding `classes/trucks/<name>.xml`. One mod can hold several trucks; ask which.
4. **Plan, then add:**
   ```
   python add_skid_steer.py --mod-dir <folder> --truck <name> --plan
   python add_skid_steer.py --mod-dir <folder> --truck <name>
   ```
5. Tell them: start the game, open the truck in the garage, pick **Skid Steer** under Suspension, and steer. F10
   makes the push stronger and F11 weaker; F8 flips the direction for the session (`Flip` in `SherpSkid.ini` keeps it).

## Never

- Never edit the game's own paks (`initial.pak`) to give a stock truck Skid Steer. The tool refuses stock trucks on
  purpose.
- Never set wheels to `Torque="full"` for "full-time 4x4". `"full"` wheels are driven only with AWD engaged, and an
  all-`"full"` truck doesn't move in 2WD. `"default"` is always driven.
- Never remove the handbrake from the copy (the idle truck rolls) and never add lockers (they tie left and right
  together, which fights skid steering).
- Never turn the plugin back into a speed controller that re-measures the wheels each step. Four such versions
  overshot (jitter, wheels wiggling after release) or were too weak to pivot. The fixed push is the design.
- Never upload someone else's truck with Skid Steer added unless their license allows it.

## Diagnosis

Set `Trace=1` in `SherpSkid.ini`. Every drive then writes `SherpSkidTrace.csv`: per wheel, 10 times a second, with
the input, the game's torque, the plugin's push, the spin and the brake. It also writes `SherpSkidCtl.csv`, the
control block. Read those before changing anything. `SherpSkid.log` says whether the hook went in and which trucks
it treats as skid trucks.

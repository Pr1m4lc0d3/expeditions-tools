# Wheel Options

Adds more rims to the stock trucks: the game's own where they fit and, with our rim mod installed, our own. They appear in the garage under Rims, with the stock tires.

Run "Wheel Options.exe", tick trucks, press Add rims (game and editor closed). Remove all puts the wheel sets back byte for byte.
PC only. Single file changed: the game's initial.pak, and in it only wheel sets. A game update or file repair undoes it: press Add rims again.
Our rims come as a wheel set that replaces the truck's stock one, so the truck's fitted wheels may go back to stock once. If the rim mod is uninstalled or switched off, press Remove all before starting the game.
A rim fitted on a truck in a save is never removed: fit a stock rim first.

| File | Job |
|---|---|
| wheel_options.py | finding the game, the plan, safe writing, command line |
| window.py | the window |
| catalog.json | which rim goes in which wheel set, for which trucks |
| build_catalog.py | makes catalog.json (size, lug count and hub must suit; developer only) |
| rim_sets.json | our wheel sets: which stock set each stands for, on which trucks |
| build_rim_mod.py | makes the rim mod (out/rim_mod) and rim_sets.json; developer only |
| build_exe.py | makes the exe |

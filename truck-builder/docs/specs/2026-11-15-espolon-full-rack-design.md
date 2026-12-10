# Espolón full-size rack: design (owner-approved 2026-11-15)

The sketch is `I:\Expeditions\Custom Items\Espolon Rack Gear\full_rack_sketch.png`. The owner drew the flare and leg lines over the first sketch, and the shape here follows them.

## Intent
This is a long rack that looks like Ford styled it with the '57 Thunderbird. It's period style done as modern-retro, not a bulky expedition basket:
- slim tube;
- a raked prow;
- one long spear-like side rail;
- rear wings that echo the tailfins.

It carries the metal detector or one drone carrier, one at a time. Its tube size and bend radius are meant to be shared later by tube flares, sliders and a front-bumper tie-in (an exo-skeleton look).

## Geometry
Truck space is x forward, up, side. Export space is (x, side, up). Measured from the installed meshes, 11-15.

| Part | Value |
|---|---|
| Bed | flat, slat tops at 1.75 m, half-width 0.55, from x +0.26 back to the tail at x −2.39 |
| Prow | from x +0.26 forward to a tip at x +0.44, dropping 17 cm toward the windshield rake; plan view is a rounded nose (0.65 × bed width at the tip); a sheet fairing fills it; chrome bullet at the tip |
| Side rail (spear) | 8 cm over the bed at the front; kicks up a further 7.5 cm between x −0.45 and −0.70, then runs straight and level to the tail |
| Wings | each side flares in one straight line from half-width 0.55 at x −0.50 to 0.80 at x −1.40, then straight to the tail; the floor is FLAT all the way across, wings included (owner 11-15, marked on the rear view) |
| Tail | a top crossbar level in the middle, rising to the spear's height at the wing tips; a flat floor crossbar under it; chrome bullet caps at the wing tips |
| Front feet | the small rack's two cage clamps (x 0.04 at 1.627 m; x −0.46 at 1.605 m; cage rail at side ±0.5) |
| Rear legs | raked back, from under the spear (x −1.88, side ±0.80, 1.91 m) down to a foot plate on the bumper end (x −2.08, side ±0.96, 0.743 m) |

Rear leg clearances:
- about 2.5 cm outside the body's tail;
- outside the spare carrier, which is only wide at its base (side 0.81 at 0.75 m, 0.38 above 1.0 m).

Tubes:
- main rail and legs: r 0.019;
- crossbars and posts: r 0.014;
- lengthwise flat slats: 45 × 8 mm.

Finish: satin black ("steel" cell), with chrome bullet caps.

## Game side
- **Rack:** the class `<name>_fullrack`, mesh `trucks/tuning/<name>_fullrack`, frame `fullrack_01`, bone `BoneFullrack_cdt`. It installs in the same socket as the short rack (`<Camel>Roofrack`), so a truck has one rack or the other. It requires the cage.
- **Short rack gear:** the fuel, parts and battery slots stay with the short rack, through their RequiredAddon.
- **Detector and drones:** one new AddonSockets group holds two sockets, `<Camel>FullRackDetector` and `<Camel>FullRackDrone`, so one item at a time. The offsets go on the truck's sockets, because the game ignores an add-on's own offset (CJ-7, 11-15).
- **Stock classes:** each class is copied from initial.pak, and only RequiredAddon (→ `<name>_fullrack`), InstallSocket and UiName/UiDesc change. The drone carriers need DLC 06/07.
- **Placement:**
  - the carrier is centered on the bed, x −1.065, base on the bed;
  - the detector is centered on the bed with the CJ-7's −0.06 drop.

## Verify before install
1. Render on the truck: side, top and rear views, plus the game-camera three-quarter view.
2. Measure clearances against the body, carrier and spare.
3. The owner OKs the renders.
4. Build and install with the game closed.
5. The owner checks it in the game.

# Truck Builder Stage 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Wanderer from a recipe file through a new `truck-builder` package, with the result matching the installed mod.

**Architecture:** Every Wanderer value moves into `recipes/wanderer.json`. The general code moves into focused modules that take a `Recipe`. The Blender script moves over unchanged and is still driven by its spec file. Stage 2 replaces hand values and the numbers inside the Blender script with measured ones, so nothing is generalized here that doesn't need to be.

**Tech Stack:** Python 3, Blender 5 (headless), the game's ResourceConverter, pytest.

## Global Constraints

- Mod id, file names and class names stay `alpine_rescue` / 9100002: the owner's save holds this truck.
- The chassis stays the only mesh root. A build that fails `gates.verify` never installs.
- Stage 1 writes paks to a folder and never touches the installed mod. Installing is `--install`, and only after the owner's OK.
- `Toolkit\build_alpine_truck.py` stays as it is until the comparison passes. The archived restored truck (`--clean`) is not carried over.
- Toolkit libraries (`saber`, `vehicle_pak`, `port_vehicle`, `expedition_racks`, `expeditions_features`, `recolor_fob`, `vehicle_ui`, `alpine_paint`) are imported from `I:\Expeditions` in stage 1. Bundling them for release belongs to the release step.
- Commits only when the owner asks.

## File structure

```
truck-builder/
  README.md
  recipes/wanderer.json        every Wanderer value
  templates/alpine_rescue.xml, s_alpine_rescue.xml
  truck_builder/
    __init__.py
    paths.py          finds Toolkit, VehicleImporter, game paths
    recipe.py         load + validate -> Recipe
    layout.py         shocks, coils, struts, nodes
    chassis_blender.py  the Blender script, unchanged
    textures.py       palette, worn steel, write_textures, material_xml
    fbx.py            reroot_fbx
    gates.py          root_frames, verify
    gear.py           stock_bumpers, expedition_gear, black_racks
    art.py            ui_images, presets_xml
    build.py          build, pack, install, CLI
  tests/
    test_recipe.py, test_layout.py, test_gates.py, test_fbx.py
  compare_pak.py      member-by-member comparison of two truck paks
```

### Task 1: Baseline and comparator

**Files:** Create `truck-builder/compare_pak.py`.

- [x] Copy the installed `alpine_rescue.pak` and `pc.pak` to the session scratchpad as the baseline.
- [x] Write `compare_pak.py A B`: every member present in both; byte-identical, or for a converted mesh, identical frame tree (name, parent, position) and mesh record sizes. Exit 1 on any difference and list it.
- [x] Positive control: compare the baseline to itself (pass), then to a copy with one member changed (fail).

### Task 2: Recipe

**Files:** Create `recipes/wanderer.json`, `truck_builder/recipe.py`, `tests/test_recipe.py`.

**Produces:** `load(path) -> Recipe`. `Recipe` exposes the recipe's keys as attributes, plus derived `edge`, and resolves file paths against the recipe's folder. A missing or unknown key raises `RecipeError` naming the key.

- [x] Test: a complete recipe loads; a missing key and an unknown key each raise and name the key; a missing body file raises naming the file.
- [x] Generate `wanderer.json` from the constants in `build_alpine_truck.py` by importing them, so no value is retyped.

### Task 3: Layout, FBX, gates

**Files:** Create `layout.py`, `fbx.py`, `gates.py`, and their tests.

**Produces:** `layout.nodes(r)`, `layout.struts(r)`, `fbx.reroot_fbx(path)`, `gates.root_frames(blob)`, `gates.verify(blob, r)`.

- [x] Tests: exactly one node with no parent that isn't a bone, and it's the chassis; every strut has top and bottom; `reroot_fbx` swaps both links in a synthetic buffer and refuses when a link is absent; `root_frames` ignores `mesh_` records and returns the chassis on the real converted mesh.

### Task 4: Textures, gear, art, build

**Files:** Create `textures.py`, `gear.py`, `art.py`, `build.py`, `chassis_blender.py`, `paths.py`.

- [x] Move each function, with `NAME` and the other constants replaced by `r.` attributes. `chassis_blender.py` is the Blender script unchanged.
- [x] `python -m truck_builder.build recipes/wanderer.json --out <dir>` builds, verifies and writes both paks to `<dir>`.

### Task 5: Prove it

- [x] Run the build and `compare_pak.py baseline <dir>`. Pass: no differences, or each one explained and shown harmless.
- [x] Report the result to the owner. Stage 1 is done when this passes. No install is needed, because the truck is the same.

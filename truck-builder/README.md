# Truck Builder

Builds a working Expeditions truck from a recipe file.

**Status: in development.** Stage 1 of the design is done: the first truck builds from its recipe,
matching the build proven in game. The recipe's measurements are still set by hand, and the Blender
script still carries that truck's cab numbers. Don't expect a new truck to work from this yet.

    python -m truck_builder.build recipes/wanderer.json --out <folder>
    python -m truck_builder.build recipes/wanderer.json --install
    python compare_pak.py <baseline.pak> <new.pak>
    python -m pytest tests

The design is in `../docs/superpowers/specs/2026-11-05-truck-builder-design.md`.

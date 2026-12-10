"""The install guard (spec "What it must never do" and section 6): Tubeworks never installs without these.

  - the game is closed (Expeditions.exe exactly: the map editor, ExpeditionsEditor.exe, may stay open);
  - every Tubeworks piece in the recipe has the owner's OK stamped for the geometry about to be built;
  - the installed paks are copied aside first, and after install the new paks are diffed against them:
    nothing that was there may be gone. The backup stays until the owner has checked the piece in the game
    (then `forget` deletes it, per the no-litter rule).

It never opens a save.
"""
from __future__ import annotations

import shutil
import os
import subprocess
import time
from pathlib import Path

BACKUPS = Path.home() / "Documents" / "My Games" / "Expeditions" / "tubeworks_backups"


class GuardError(SystemExit):
    pass


def game_running() -> bool:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Expeditions.exe"], capture_output=True, text=True).stdout
    return "expeditions.exe" in out.lower()


def approvals(r) -> list[str]:
    """each Tubeworks piece's state; raises GuardError for the first without a matching OK"""
    seen = []
    if getattr(r, "tube_fenders", None) and r.tube_fenders.get("order"):
        from . import fender_addon, order
        o = order.load(fender_addon._rel(r.tube_fenders["order"]))
        parts, _opt = fender_addon.build_parts(r)
        g = order.geometry_hash(parts)
        if not order.approved(o, g, "tube_flares"):
            raise GuardError(f"NOT INSTALLING: the tube fenders' order {r.tube_fenders['order']} has no owner OK for "
                             f"this geometry ({g[:12]}). Render it, show the owner, and stamp his OK first.")
        seen.append(f"tube fenders OK'd {o['approved']['tube_flares']['date']} ({g[:12]})")
    if getattr(r, "fullrack", None) and r.fullrack.get("order"):     # the rack, designed (pieces/roof_rack.apply)
        from . import fender_addon, order
        from .pieces import roof_rack
        o = order.load(fender_addon._rel(r.fullrack["order"]))
        g = roof_rack.geometry(r)
        if not order.approved(o, g, "roof_rack"):
            raise GuardError(f"NOT INSTALLING: the rack's order {r.fullrack['order']} has no owner OK for this geometry "
                             f"({g[:12]}). Render it, show the owner, and stamp his OK first.")
        seen.append(f"roof rack OK'd {o['approved']['roof_rack']['date']} ({g[:12]})")
    return seen


def before(r) -> list[str]:
    """run before any install work: game closed, every piece approved"""
    if game_running():
        raise GuardError("NOT INSTALLING: Expeditions.exe is running. Close the game first.")
    return approvals(r)


def snapshot(dest: Path) -> dict:
    """copy the installed paks aside; returns {pak name: (backup path, its entry names)}"""
    from .survey import read_pak
    dest = Path(dest)
    snap = {}
    paks = sorted(dest.glob("*.pak")) if dest.exists() else []
    if not paks:
        return snap
    bdir = BACKUPS / f"{dest.name}_{time.strftime('%Y%m%d_%H%M%S')}"
    bdir.mkdir(parents=True, exist_ok=True)
    for p in paks:
        shutil.copy2(p, bdir / p.name)
        snap[p.name] = (bdir / p.name, set(read_pak(p)))
    return snap


def after(snap: dict, dest: Path) -> list[str]:
    """diff the new paks against the snapshot: raises naming anything that went missing"""
    from .survey import read_pak
    lines = []
    for name, (bak, before_names) in snap.items():
        now = Path(dest) / name
        if not now.exists():
            raise GuardError(f"INSTALL CHANGED THE MOD: {name} is gone (backup {bak})")
        names = set(read_pak(now))
        gone, new = before_names - names, names - before_names
        if gone:
            raise GuardError(f"INSTALL REMOVED {len(gone)} files from {name}, e.g. {sorted(gone)[:5]} (backup {bak})")
        lines.append(f"{name}: nothing removed, {len(new)} new" + (f" ({', '.join(sorted(new)[:4])})" if new else ""))
    return lines


def restore(snap: dict, dest: Path) -> None:
    """put the snapshot's paks back (temp then swap), byte for byte"""
    import filecmp
    for name, (bak, _names) in snap.items():
        tmp = Path(dest) / (name + ".restore-tmp")
        shutil.copy2(bak, tmp); tmp.replace(Path(dest) / name)
        if not filecmp.cmp(bak, Path(dest) / name, shallow=False):
            raise GuardError(f"RESTORE FAILED for {name}: copy it back by hand from {bak}")


def after_install(r, snap: dict, dest: Path) -> list[str]:
    """the recipe's re-apply steps (tools that patch the installed paks after a build: the Mooneye rims, the Plate
    Maker plates), then the diff. Anything still missing: the backup goes back and the install fails, so the mod
    is never left with a fitted part gone (a save naming a missing class breaks, owner 11-16)."""
    lines = []
    for cmd in (getattr(r, "after_install", None) or []):
        cmd = [os.path.expanduser(str(c)) for c in cmd]       # recipes write the user folder as ~
        res = subprocess.run(cmd, capture_output=True, text=True)
        lines.append(f"re-applied: {' '.join(str(c) for c in cmd)[-80:]} (exit {res.returncode})")
        if res.returncode:
            restore(snap, dest)
            raise GuardError(f"INSTALL UNDONE: a re-apply step failed (exit {res.returncode}); backup restored.\n"
                             + res.stdout[-1500:] + res.stderr[-1500:])
    try:
        lines += after(snap, dest)
    except GuardError as e:
        restore(snap, dest)
        raise GuardError(f"{e}\nINSTALL UNDONE: the backup is back in place, byte for byte. Add the step that makes "
                         f"those files to the recipe's after_install, or remove them on purpose.")
    return lines


def forget(dest_name: str) -> int:
    """delete this mod's backups (after the owner's in-game OK)"""
    n = 0
    for d in BACKUPS.glob(f"{dest_name}_*"):
        shutil.rmtree(d); n += 1
    return n

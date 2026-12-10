r"""Build a FOB module's console zips (Switch, PS4, PS5, Xbox One, Xbox Series).

    python fob_console.py <mod folder> <pc zip> --out <dir>

mod.io serves each platform its own upload, so a PC-only module never reaches
console players. The layout copies what Saber's own packer writes:

    map            level_x_<platform>.zip = level_x.pak + level_x_<platform>.pak
                   (the platform pak carries that platform's textures)
    no textures    BaseUpgradeDesc_x_<platform>.zip = BaseUpgradeDesc_x.pak
                   + an empty <platform>.pak            (PMOR Service Center)

A module with its own textures follows the map form: the main pak, unchanged
from the PC zip, plus BaseUpgradeDesc_x_<platform>.pak holding
prebuild/textures/pct/<name>.pct converted for that platform. Meshes live in the
main pak and are shared by every platform, as a map's are.

Textures come from the mod folder's textures/models/*.tga through
ResourceConverter, the same two passes console_build.py measured for vehicles:
--all-pct --make-pct-headers gives PC + Switch, --make-console-pct on the PC
.pct gives the other four. Everything runs in a scratch copy; the mod folder is
only read. The PC .pct from pass one is compared with the shipped _pc.pak as a
check that the conversion matches what PC players already have.

⚠ Unverified on a console: no console here. mod.io sends console files to
Saber's review before they go live.
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from saber import gamepaths  # noqa: E402

CONSOLES = ("nx64", "playstation_4", "playstation_5", "xbox_one", "xbox_series")
PREFIX = "prebuild/textures/pct/"


def convert(tgas: list[Path], timeout=600) -> dict[str, dict[str, bytes]]:
    """{platform: {pct name: bytes}} for pc and every console."""
    rc = gamepaths.resource_converter("expeditions")
    out = {p: {} for p in ("pc",) + CONSOLES}
    with tempfile.TemporaryDirectory(prefix="fobcon_") as t:
        root, run = Path(t) / "root", Path(t) / "run"
        (root / "textures" / "models").mkdir(parents=True)
        run.mkdir()
        for f in tgas:
            shutil.copy2(f, root / "textures" / "models" / f.name)
        for f in tgas:                                   # pass 1: pc + Switch
            name = f"models_{f.stem}.pct"
            r = subprocess.run([rc, "--all-pct", "--make-pct-headers", "-s", "-r", str(root),
                                "-i", f"textures/models/{f.name}", "-o", PREFIX + name],
                               cwd=run, timeout=timeout, capture_output=True)
            if r.returncode:
                raise SystemExit(f"{f.name}: pc/nx conversion failed ({r.returncode})")
        for plat, sub in (("pc", "pct"), ("nx64", "nx")):
            for p in (run / "prebuild" / "textures" / sub).glob("*.pct"):
                out[plat][p.name] = p.read_bytes()
        # pass 2 reads the PC .pct + header, and only from prebuild/textures/pct under -r
        shutil.copytree(run / "prebuild" / "textures" / "pct", root / "prebuild" / "textures" / "pct")
        for name in sorted(out["pc"]):
            r = subprocess.run([rc, "--make-console-pct", "-s", "-r", str(root),
                                "-i", PREFIX + name, "-o", f"_console/{name}"],
                               cwd=run, timeout=timeout, capture_output=True)
            if r.returncode:
                raise SystemExit(f"{name}: console conversion failed ({r.returncode})")
            for plat in CONSOLES[1:]:
                out[plat][name] = (run / "_console" / name / plat / name).read_bytes()
    return out


def build(mod: Path, pc_zip: Path, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    stem = pc_zip.name.removesuffix("_pc.zip")             # BaseUpgradeDesc_<name>
    with zipfile.ZipFile(pc_zip) as z:
        main = z.read(f"{stem}.pak")
        pcpak = z.read(f"{stem}_pc.pak")
    tgas = sorted((mod / "textures" / "models").glob("*.tga")) if (mod / "textures" / "models").is_dir() else []
    written = []
    if not tgas or not pcpak:
        # no textures of its own: Saber's descriptor-only form
        for plat in CONSOLES:
            p = out / f"{stem}_{plat}.zip"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr(f"{stem}.pak", main, zipfile.ZIP_DEFLATED)
                z.writestr(f"{plat}.pak", b"", zipfile.ZIP_STORED)
            written.append(p)
        print(f"{stem}: no own textures, {len(CONSOLES)} descriptor-only console zips")
        return written

    built = convert(tgas)
    with zipfile.ZipFile(__import__("io").BytesIO(pcpak)) as z:
        shipped = {i.filename.removeprefix(PREFIX): z.read(i) for i in z.infolist()}
    if set(shipped) != set(built["pc"]):
        raise SystemExit(f"{stem}: textures differ from the shipped _pc.pak: "
                         f"{sorted(set(shipped) ^ set(built['pc']))}")
    same = sum(shipped[n] == built["pc"][n] for n in shipped)
    print(f"{stem}: {len(shipped)} textures; PC conversion byte-identical to shipped: {same}/{len(shipped)}")
    for plat in CONSOLES:
        if set(built[plat]) != set(shipped):
            raise SystemExit(f"{stem}: {plat} is missing textures")
        import io
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as pz:
            for n in sorted(built[plat]):
                pz.writestr(PREFIX + n, built[plat][n])
        p = out / f"{stem}_{plat}.zip"
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{stem}.pak", main)
            z.writestr(f"{stem}_{plat}.pak", buf.getvalue())
        print(f"   {p.name:58s} {p.stat().st_size / 1e6:6.1f} MB")
        written.append(p)
    return written


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mod", type=Path, help="the mod folder (holds textures/models/*.tga)")
    ap.add_argument("pc_zip", type=Path, help="the published BaseUpgradeDesc_<name>_pc.zip")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    build(a.mod, a.pc_zip, a.out)


if __name__ == "__main__":
    main()

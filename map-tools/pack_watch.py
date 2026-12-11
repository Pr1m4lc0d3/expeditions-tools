"""pack_watch.py -- is the editor still packing, or is it frozen?

Pack terrain on a map with many custom textured models can run for an hour or more. The whole
time the editor's window says "not responding" and its progress stays on one stage. That looks
exactly like a freeze, and killing it throws the work away. This tool watches the three things
that prove it is working. It changes nothing.

    python pack_watch.py <level>              watch until the pack is finished (Ctrl+C to stop)
    python pack_watch.py <level> --once       one reading, then exit

What a pack does, in order (measured December 2026 on a large map, about 80 minutes the first
time):
  1. level data is written to Media\\levels\\<level>\\
  2. every custom texture the map uses is converted, one at a time (ResourceConverter and
     TextureConverter run; 1 to 4 minutes for each 4K texture). Each result is cached as
     Media\\prebuild\\textures\\pct\\<name>.pct, so the next pack skips unchanged textures.
  3. the pak files are written to Media\\Mods. They sit at 0 bytes until the very end.
  4. one upload zip per platform is written to Media\\levels\\<level>_<platform>.zip.

Each reading prints: whether the editor and the converters are running, the editor's CPU
seconds (rising = working), the number of .pct files and the newest one's age, and the size of
each pak. "PACK FINISHED" is printed when every pak has a size and opens as a zip.

After it finishes: close the editor, run the after-pack fix once, then check_pack.py <level>.
"""
from __future__ import annotations

import argparse
import csv
import io
import subprocess
import sys
import time
import zipfile
from pathlib import Path

MEDIA = Path.home() / "Documents" / "My Games" / "Expeditions" / "Media"
PROCS = ("ExpeditionsEditor.exe", "ResourceConverter.exe", "TextureConverter.exe")


def processes():
    """name -> (count, total CPU seconds) for the programs a pack runs."""
    out = {p: [0, 0] for p in PROCS}
    try:
        text = subprocess.run(["tasklist", "/V", "/FO", "CSV"], capture_output=True, text=True).stdout
    except OSError:
        return out
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return out
    head = rows[0]
    cpu_col = next((i for i, h in enumerate(head) if "CPU" in h.upper()), None)
    for r in rows[1:]:
        for p in PROCS:
            if r and r[0].lower() == p.lower():
                out[p][0] += 1
                if cpu_col is not None and cpu_col < len(r):
                    try:
                        h, m, s = (int(x) for x in r[cpu_col].split(":"))
                        out[p][1] += h * 3600 + m * 60 + s
                    except ValueError:
                        pass
    return out


def paks(media: Path, level: str):
    return sorted((media / "Mods").glob(f"{level}*.pak"))


def pak_ok(p: Path) -> bool:
    if p.stat().st_size == 0:
        return False
    try:
        with zipfile.ZipFile(p) as z:
            return len(z.namelist()) > 0
    except (zipfile.BadZipFile, OSError):
        return False


def reading(media: Path, level: str, last_cpu):
    pr = processes()
    ed_n, ed_cpu = pr["ExpeditionsEditor.exe"]
    conv = pr["ResourceConverter.exe"][0] + pr["TextureConverter.exe"][0]
    pct = list((media / "prebuild" / "textures" / "pct").glob("*.pct"))
    newest = max(pct, key=lambda f: f.stat().st_mtime, default=None)
    age = (time.time() - newest.stat().st_mtime) if newest else None
    ps = paks(media, level)
    good = [p for p in ps if pak_ok(p)]
    zips = sorted((media / "levels").glob(f"{level}_*.zip"))
    print(time.strftime("%H:%M:%S"),
          "editor " + ("RUNNING" if ed_n else "not running"),
          "| editor CPU %d s%s" % (ed_cpu, "" if last_cpu is None else " (+%d)" % (ed_cpu - last_cpu)),
          "| converters running: %d" % conv,
          "| .pct files: %d%s" % (len(pct), "" if age is None else ", newest %d s old (%s)" % (age, newest.name)),
          "| paks with a size: %d of %d" % (len(good), len(ps)),
          "| upload zips: %d" % len(zips))
    done = bool(ps) and len(good) == len(ps)
    working = bool(ed_n) and ((last_cpu is not None and ed_cpu > last_cpu) or conv > 0
                              or (age is not None and age < 300))
    return ed_cpu, done, working, bool(ed_n)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Watch an editor pack: working or frozen?")
    ap.add_argument("level", help="map folder name, e.g. level_my_map")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--every", type=int, default=30, help="seconds between readings (default 30)")
    ap.add_argument("--media", type=Path, default=MEDIA)
    a = ap.parse_args(argv)
    last, quiet = None, 0
    while True:
        last, done, working, editor = reading(a.media, a.level, last)
        if done and not working:
            print("PACK FINISHED: every pak has a size and opens. Close the editor, run the "
                  "after-pack fix once, then check_pack.py", a.level)
            return 0
        if a.once:
            if not editor:
                print("The editor is not running, so no pack is in progress.")
            return 0
        if editor and not working:
            quiet += 1
            if quiet * a.every >= 600:
                print("NO SIGN OF WORK for %d minutes: no CPU time used, no converter running, "
                      "no new .pct file. It may really be frozen." % (quiet * a.every // 60))
        else:
            quiet = 0
        try:
            time.sleep(a.every)
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    sys.exit(main())

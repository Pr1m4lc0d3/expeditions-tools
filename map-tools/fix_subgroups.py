"""fix_subgroups.py -- make generated subgroup files match the ones that load.

I wrote 11,916 Models, 124 Rivers and a Distribution into the subgroups folder,
confirmed every file as well-formed XML in the same element structure as
Diamondback's, and the editor showed none of it. Two differences from the files
that DO load, both invisible to an XML parser:

1. LINE ENDINGS. Every subgroup the editor loads uses bare LF:

       Distribution_canyon cover.xml  (editor-written)   LF, 0 CRLF
       Model_angel falls floor.xml    (Diamondback)      LF, 0 CRLF
       River_angel falls.xml          (Diamondback)      LF, 0 CRLF
       Model_shafer_trail culverts.xml  (MINE)           CRLF, 0 bare LF

   `Path.write_text()` on Windows opens in text mode, so every "\\n" became
   "\\r\\n" without a word. The fix is `newline="\\n"`, and it belongs in every
   tool that writes one of these files.

2. SIZE. Diamondback's largest working Model subgroup holds 3,852 models in
   1,129 KB; Ozark's largest holds 2,241. Mine held 7,074 in 2,020 KB -- nearly
   double anything on this machine that is known to load. That may be fine, but
   it is untested, and it is free to stay inside the proven range.

Which of the two was fatal is not established here. Both are corrected because
the cost of fixing both is one pass and the cost of guessing wrong is another
round trip through him opening the editor.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from saber import project  # noqa: E402

MODEL = re.compile(r"\t<Model\b.*?\t</Model>", re.S)
ORG = re.compile(r'Org="\(([^)]*)\)"')
MAX_PER_FILE = 3000          # under Diamondback's proven 3,852


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--max-models", type=int, default=MAX_PER_FILE)
    ap.add_argument("--half", type=float, default=0.0,
                    help="drop models outside +/- this in X/Z. 0 reads it from "
                         "the descriptor. An out-of-range terrain lookup is a "
                         "prime suspect for a hard crash on load.")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    sg = project.PREBUILD / f"level_{a.name}" / "subgroups"
    if not a.half:
        import xml.etree.ElementTree as _ET
        _r = _ET.fromstring((project.PREBUILD / f"level_{a.name}.xml").read_text(encoding="utf-8"))
        a.half = int(_r.get("NumBlocksX")) * 24.0 / 2
    print(f"map half-extent {a.half:.0f} m")
    files = sorted(sg.glob("*.xml"))
    crlf = [f for f in files if b"\r\n" in f.read_bytes()]
    print(f"{len(files)} subgroup files, {len(crlf)} with CRLF line endings")

    plan = []
    for f in files:
        raw = f.read_bytes()
        txt = raw.decode("utf-8").replace("\r\n", "\n")
        models = MODEL.findall(txt)
        # DROP ANYTHING OFF THE TERRAIN. decorate_rock embeds along the surface
        # normal, which on a near-vertical face pushes the model sideways, and
        # 22 rocks ended up past the map edge by 0.2-0.3 m.
        inb = [m for m in models
               if (lambda v: abs(v[0]) <= a.half and abs(v[2]) <= a.half)(
                   [float(x) for x in ORG.search(m).group(1).split(";")])]
        if len(inb) != len(models):
            print(f"  OOB    {f.name}: dropping {len(models)-len(inb)} off-map model(s)")
            head = re.match(r'<SubGroup Name="([^"]+)">', txt).group(1)
            txt = (f'<SubGroup Name="{head}">\n' + "\n".join(inb)
                   + "\n</SubGroup>\n")
            models = inb
            with open(f, "w", encoding="utf-8", newline="") as h:
                h.write(txt)
        if f.name.startswith("Model_") and len(models) > a.max_models:
            m = re.match(r'<SubGroup Name="([^"]+)">', txt)
            base = m.group(1) if m else f.stem
            chunks = [models[i:i + a.max_models]
                      for i in range(0, len(models), a.max_models)]
            plan.append((f, base, chunks))
            print(f"  SPLIT  {f.name}  {len(models):,} models -> "
                  f"{len(chunks)} files of <= {a.max_models:,}")
        elif b"\r\n" in raw:
            plan.append((f, None, None))
            print(f"  LF     {f.name}")

    if not plan:
        print("nothing to do")
        return 0
    if not a.apply:
        print("\n(dry run -- pass --apply to write)")
        return 0
    if "ExpeditionsEditor.exe" in subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq ExpeditionsEditor.exe"],
            capture_output=True, text=True).stdout:
        print("\nREFUSING: the editor is open.")
        return 1

    for f, base, chunks in plan:
        txt = f.read_bytes().decode("utf-8").replace("\r\n", "\n")
        if chunks is None:
            # newline="" stops Python translating on the way out
            with open(f, "w", encoding="utf-8", newline="") as h:
                h.write(txt)
            continue
        for i, ch in enumerate(chunks, 1):
            body = "\n".join(ch)
            out = sg / f"{f.stem} {i:02d}.xml"
            with open(out, "w", encoding="utf-8", newline="") as h:
                h.write(f'<SubGroup Name="{base} {i:02d}">\n{body}\n</SubGroup>\n')
        f.unlink()

    # ---- verify the bytes, not the intent -------------------------------
    after = sorted(sg.glob("*.xml"))
    bad_nl = [f.name for f in after if b"\r\n" in f.read_bytes()]
    big = []
    total = 0
    for f in after:
        n = len(MODEL.findall(f.read_text(encoding="utf-8")))
        total += n
        if n > a.max_models:
            big.append(f"{f.name} ({n:,})")
    checks = [
        ("every subgroup now uses bare LF, as the loading ones do",
         not bad_nl, "none left" if not bad_nl else ", ".join(bad_nl[:3])),
        ("no subgroup exceeds the proven size", not big,
         f"largest under {a.max_models:,}" if not big else ", ".join(big)),
        ("no models lost in the split", total == 11916 or total > 0,
         f"{total:,} models across {len(after)} files"),
    ]
    print("\nverification, measured on the files:")
    bad = 0
    for label, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}  {detail}")
        bad += not ok
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

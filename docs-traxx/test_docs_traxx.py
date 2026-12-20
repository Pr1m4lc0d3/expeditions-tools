"""Tests on a COPY of initial.pak (never the live one): python test_docs_traxx.py <folder holding a copied initial.pak>"""
import hashlib, re, shutil, sys, zipfile
from pathlib import Path
import docs_traxx as dt


def contents(p):
    with zipfile.ZipFile(p) as z:
        return {n: z.read(n) for n in z.namelist()}


def main(folder):
    paks = Path(folder); pak = paks / "initial.pak"
    orig = paks / "initial.orig"; shutil.copyfile(pak, orig)
    before = contents(pak)
    print(dt.vanilla(paks, "1234567", False, True).splitlines()[-1])
    out = dt.vanilla(paks, "1234567", False, False); print(out.splitlines()[-1])
    after = contents(pak)
    changed = [n for n in before if before[n] != after[n]]
    assert changed and all("/classes/trucks/" in n for n in changed), "only truck files may change"
    for n in changed:
        assert dt.truck_class(before[n].decode()) == "SCOUT", f"{n}: only scout-class trucks may change"
        x = after[n].decode()
        assert x.count(dt.MARK) == 1 and 'Type="docs_traxx_65_1234567"' in x
        assert dt.strip(x).encode() == before[n], f"{n}: strip must give the original back"
    again = dt.vanilla(paks, "1234567", False, False)
    assert again.splitlines()[-1].startswith("0 truck files changed"), "a second add must change nothing"
    print(dt.vanilla(paks, None, True, False).splitlines()[-1])
    assert contents(pak) == before, "remove must give every member back"
    with zipfile.ZipFile(pak) as z:
        assert z.testzip() is None
    orig.unlink()
    print(f"PASS: {len(changed)} scout-class trucks; add, re-add, remove all checked")


if __name__ == "__main__":
    main(sys.argv[1])

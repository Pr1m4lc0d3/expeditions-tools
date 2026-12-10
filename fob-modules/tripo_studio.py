"""Tripo Studio (studio.tripo3d.ai) from the command line, through YOUR signed-in Chrome.

Tripo is a paid, third-party 3D generator: you need your own Tripo Studio account and
credits (see README.md, "Before you install"). This drives the Studio web page in a
Chrome you start with remote debugging and sign in to once:

    chrome.exe --remote-debugging-port=9222 --user-data-dir=<a folder of your choice>

    python tripo_studio.py generate <image> --out <model.glb> [--max-cost 45]
    python tripo_studio.py retry --out <model.glb>          Tripo's FREE retry of the last result
    python tripo_studio.py balance
    python tripo_studio.py export --out <model.glb>         save the result on screen again, no charge

Studio, not the API: a Studio plan's credits are not API credits. One HD Model costs 45
credits with the settings below (2026-10-31), and the result carries a FREE RETRY:
redo a bad result with `retry`, never by generating the same image again.

Settings live in the Generate panel's "Geometry & Texture" box and Tripo keeps them
between runs; set them once by hand: Ultra Mesh on, Texture 2K (the game's
limit; the 8K is a trial), Remove Lighting ON, PBR on, Triangle, Polycount 40000
(the default is 2,000,000 and the engine takes 65,534 per mesh). generate refuses
to run when the button's price is above --max-cost, which catches a reset.

Traps learned on the first run:
- several elements read "Export": the viewer's blue button opens a dialog, and the
  dialog's own button (next to "Send to") starts the download;
- over CDP Chrome raises no download event: set Browser.setDownloadBehavior first;
- generation takes about 3 minutes.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent

WORKSPACE = "https://studio.tripo3d.ai/workspace/generate"


def set_files(pg, selector: str, paths: list[str]) -> None:
    """Point a file input at local files. Playwright's set_input_files refuses anything
    over 50 MB on a browser it attached to over CDP ("not co-located"); Chrome runs on
    this machine, so hand it the paths through CDP and let it read them itself."""
    cdp = pg.context.new_cdp_session(pg)
    root = cdp.send("DOM.getDocument", {"depth": -1, "pierce": True})["root"]["nodeId"]
    node = cdp.send("DOM.querySelector", {"nodeId": root, "selector": selector})["nodeId"]
    if not node:
        raise SystemExit(f"no {selector} on the page")
    cdp.send("DOM.setFileInputFiles", {"nodeId": node, "files": [str(p) for p in paths]})
    cdp.detach()


def page(b):
    for c in b.contexts:
        for p in c.pages:
            if "tripo3d.ai/workspace" in p.url:
                # a tab left idle can navigate in the middle of a read; start from a fresh load
                p.reload(wait_until="domcontentloaded")
                p.wait_for_timeout(6000)
                # the shown model's Faces line loads late; read too early it is blank, and the
                # old model appearing would then look like a new result
                for _ in range(15):
                    if faces(p):
                        break
                    p.wait_for_timeout(2000)
                return p
    p = b.contexts[0].new_page()
    p.goto(WORKSPACE, wait_until="domcontentloaded")
    p.wait_for_timeout(6000)
    return p


def text(pg) -> str:
    return pg.evaluate("() => document.body.innerText")


def balance(pg) -> int | None:
    m = re.search(r"\n(\d{2,7})\n+Upgrade", text(pg))
    return int(m.group(1)) if m else None


def faces(pg) -> str:
    m = re.search(r"(\d[\d,]*)\s*/\s*(\d[\d,]*)\s*\n+\s*Vertices", text(pg))
    return m.group(0) if m else ""


def price(pg) -> int | None:
    for t in pg.evaluate("() => [...document.querySelectorAll('button')].map(b => b.innerText.replace(/\\s+/g,' ').trim())"):
        m = re.fullmatch(r"Generate\s+(?:\d+\s+)?(\d+)", t)
        if m:
            return int(m.group(1))
    return None


def wait_result(pg, before_faces: str, before_bal: int | None, limit: int = 900) -> bool:
    """A new result shows a different Faces/Vertices line and a lower balance."""
    t0 = time.time()
    while time.time() - t0 < limit:
        time.sleep(10)
        f = faces(pg)
        if f and f != before_faces and "%" not in text(pg)[:3000]:
            time.sleep(5)
            return True
    return False


def rename(pg, name: str) -> None:
    """Name the shown Tripo asset after the model, so your Tripo library matches your game
    names (Tripo names it from its own reading of the picture). Same call as the info card's pencil."""
    pid = pg.url.rstrip("/")[-36:]
    code = pg.evaluate("""async([pid, name]) => {
        const r = await fetch('https://api.tripo3d.ai/v2/studio/operation/update_name', {method: 'POST',
            credentials: 'include', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({name, project_id: pid})});
        return (await r.json()).code }""", [pid, name])
    if code != 0:
        print(f"warning: could not rename the Tripo asset to {name} (code {code})")


def export(b, pg, out: Path) -> Path:
    dl = Path(tempfile.mkdtemp(prefix="tripo_"))
    cdp = b.new_browser_cdp_session()
    cdp.send("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(dl), "eventsEnabled": True})
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(500)
    bottom = max([e for e in pg.get_by_text("Export", exact=True).all() if e.is_visible()],
                 key=lambda e: e.bounding_box()["y"])
    bottom.click()
    pg.wait_for_timeout(2500)
    t = text(pg)
    if "GLB" not in t or "2k" not in t.lower():
        raise SystemExit("export dialog is not GLB / 2k; check it by hand")
    send = pg.get_by_text("Send to").first.bounding_box()
    btns = [e for e in pg.get_by_role("button").all() if e.is_visible() and e.inner_text().strip() == "Export"]
    min(btns, key=lambda e: abs(e.bounding_box()["y"] - send["y"])).click()
    t0 = time.time()
    while time.time() - t0 < 300:
        got = [f for f in dl.glob("*.glb")]
        if got and not list(dl.glob("*.crdownload")):
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(got[0]), out)
            shutil.rmtree(dl, ignore_errors=True)
            pg.keyboard.press("Escape")
            return out
        time.sleep(3)
    raise SystemExit("no GLB downloaded within 5 minutes")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["generate", "retry", "balance", "export"])
    ap.add_argument("image", nargs="?")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--max-cost", type=int, default=45)
    a = ap.parse_args()
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
        pg = page(b)
        bal0 = balance(pg)
        if a.cmd == "balance":
            print("balance", bal0)
            return 0
        if a.cmd == "export":   # the result on screen, no charge
            print("ok", export(b, pg, a.out))
            return 0
        f0 = faces(pg)
        if a.cmd == "generate":
            set_files(pg, "input[type=file]", [str(Path(a.image).resolve())])
            pg.wait_for_timeout(4000)
            cost = price(pg)
            if cost is None or cost > a.max_cost:
                raise SystemExit(f"Generate costs {cost}, above --max-cost {a.max_cost}: settings changed? Not generating.")
            pg.locator("button", has_text=re.compile(r"^\s*Generate\s")).filter(has_not_text="Multi").first.click()
        else:
            pg.get_by_text("Free Retry", exact=True).first.click()
        if not wait_result(pg, f0, bal0):
            raise SystemExit("no new result within 15 minutes")
        export(b, pg, a.out)
        rename(pg, a.out.stem)
        nfaces = faces(pg).split(chr(10))[0]
        # the header balance updates late: read it from a fresh page (10-31: it showed no charge)
        pg.reload(wait_until="domcontentloaded")
        pg.wait_for_timeout(6000)
        bal1 = balance(pg)
        print(f"ok {a.out.name}  faces {nfaces}  credits {bal0} -> {bal1} "
              f"(used {bal0 - bal1 if bal0 and bal1 else '?'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

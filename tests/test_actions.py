"""Pinned actions on Play: pin from the library, the picker and the Feats tab; in / out of combat; skill bonus; Use spends actions."""
import os, sys, re
HERE = os.path.dirname(os.path.abspath(__file__))
APP_URL = os.environ.get("APP_URL", "http://localhost:8765/index.html")
OUT = os.environ.get("OUT_DIR", "/tmp")
LAUNCH = {"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}
from playwright.sync_api import sync_playwright
src = open(os.path.join(HERE, 'test_app.py')).read()
FAKE = src.split('FAKE = r"""')[1].split('"""')[0]
errors = []
def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: errors.append(m)
def main(pg): return pg.inner_text(".main")
def lib_pin(pg, q, name):
    pg.click("nav >> text=Rules"); pg.wait_for_timeout(150); pg.fill("#rq", q); pg.wait_for_timeout(250)
    pg.click(f".lrow:has(b:text-is(\"{name}\")) >> nth=0"); pg.wait_for_timeout(200)
    pg.click("#sheet [data-a=actPin]"); pg.wait_for_timeout(150); pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(100)
    pg.click("nav >> text=Play"); pg.wait_for_timeout(300)
def section(pg): return pg.inner_text("section:has(> [data-a=actFold])")
def used(pg): return pg.locator("[data-a=act][aria-pressed=true]").count()
with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); ctx.add_init_script(FAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(600); pg.click("text=Try a sample character"); pg.wait_for_timeout(400)
    ok("none yet" in section(pg) and pg.get_attribute("[data-a=actFold]", "aria-expanded") == "false", "Pinned actions: closed while empty")
    lib_pin(pg, "demoralize", "Demoralize")
    t = section(pg)
    ok(pg.get_attribute("[data-a=actFold]", "aria-expanded") == "true" and "IN COMBAT" in t.upper() and re.search(r"Demoralize.*Intimidation [+−-]\d", t, re.S), "Demoralize under In combat with the Intimidation bonus")
    pg.click("section:has(> [data-a=actFold]) [data-a=actUse]"); pg.wait_for_timeout(150)
    ok(used(pg) == 1, "Use spends 1 action")
    lib_pin(pg, "treat wounds", "Treat Wounds")
    t = section(pg)
    out = t.upper().split("OUT OF COMBAT")[-1]
    ok("TREAT WOUNDS" in out and "Medicine" in t, "Treat Wounds under Out of combat, with Medicine")
    # picker: your feats first
    pg.click("[data-a=actPick]"); pg.wait_for_timeout(300)
    first = pg.locator("#aqlist .lrow").first.inner_text()
    ok("your feat" in first, f"picker lists your own feats first ({first.splitlines()[0]})")
    pg.fill("#aq", "shield block"); pg.wait_for_timeout(250)
    pg.click("#aqlist .lrow:has(b:text-is('Shield Block')) >> nth=0"); pg.wait_for_timeout(150)
    pg.fill("#aq", "trip"); pg.wait_for_timeout(250)
    pg.click("#aqlist .lrow:has(b:text-is('Trip')) >> nth=0"); pg.wait_for_timeout(150)
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(200)
    t = section(pg)
    ok("Shield Block" in t and "Trip" in t and "Athletics" in t, "Shield Block and Trip pinned, Trip shows Athletics")
    pg.click(".item:has(b:text-is('Shield Block')) [data-a=actUse]"); pg.wait_for_timeout(150)
    ok(pg.get_attribute("[data-a=reaction]", "aria-pressed") == "true", "Use on a reaction uses the reaction")
    pg.click(".item:has(b:text-is('Trip')) [data-a=actUse]"); pg.click(".item:has(b:text-is('Trip')) [data-a=actUse]"); pg.wait_for_timeout(150)
    ok(used(pg) == 3, "three actions used")
    pg.click(".item:has(b:text-is('Trip')) [data-a=actUse]"); pg.wait_for_timeout(150)
    ok("Not enough actions left" in pg.inner_text("body"), "no actions left: message")
    # move between groups
    pg.click(".item:has(b:text-is('Treat Wounds')) [data-a=actMove]"); pg.wait_for_timeout(150)
    t = section(pg)
    ok("Medicine" in t.split("OUT OF COMBAT")[0] and "Medicine" not in t.split("OUT OF COMBAT")[-1], "⇅ moves Treat Wounds to In combat")
    pg.wait_for_timeout(2600); pg.locator("section:has(> [data-a=actFold])").scroll_into_view_if_needed(); pg.evaluate("window.scrollBy(0,-80)"); pg.wait_for_timeout(200)
    pg.screenshot(path=OUT + "/actions.png")
    pg.click("[data-a=actFold]"); pg.wait_for_timeout(150)
    ok(pg.get_attribute("[data-a=actFold]", "aria-expanded") == "false" and "Demoralize" in section(pg), "folds closed, names in the header")
    # Feats tab pin
    pg.click("nav >> text=Sheet"); pg.click("[data-a=stab][data-v=feats]"); pg.wait_for_timeout(300)
    ok(pg.locator(".item:has(b:text-is('Shield Block')) [data-a=actPin][aria-pressed=true]").count() == 1, "Feats tab shows Shield Block as pinned")
    pg.reload(); pg.wait_for_timeout(800); pg.click("text=Sera Vahn"); pg.wait_for_timeout(600)
    ok("Demoralize" in section(pg) and "Trip" in section(pg), "pins kept after reload")
    b.close()
print("ERRORS:", errors); sys.exit(1 if errors else 0)

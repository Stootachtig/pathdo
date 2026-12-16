"""Fist for every character, 'Add as Strike' on library weapons, gear Add opens the library (custom item as fallback)."""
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
def sheet(pg): return pg.inner_text("#sheet")
with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); ctx.add_init_script(FAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(600)
    # a quick (custom) character
    pg.click("[data-a=new]"); pg.wait_for_timeout(150); pg.click("[data-a=newQuick]"); pg.wait_for_timeout(200)
    pg.fill("input[data-d=name]", "Brakka"); pg.locator("[data-a=saveEdit]").first.click(); pg.wait_for_timeout(300)
    pg.click("nav >> text=Play"); pg.wait_for_timeout(200)
    m = main(pg)
    ok("Fist" in m and "1d4" in m and "bludgeoning" in m, "new character has a Fist strike")

    # library weapon card: Add as Strike
    pg.click("nav >> text=Rules"); pg.wait_for_timeout(200)
    pg.fill("#rq", "longsword"); pg.wait_for_timeout(200)
    pg.click(".lrow:has(b:text-is('Longsword')) >> nth=0"); pg.wait_for_timeout(200)
    ok(pg.locator("#sheet [data-a=libAddStrike]").count() == 1 and "Add to my gear only" in sheet(pg), "weapon card offers Add as Strike")
    pg.click("#sheet [data-a=libAddStrike]"); pg.wait_for_timeout(200)
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(100)
    pg.click("nav >> text=Play"); pg.wait_for_timeout(200)
    m = main(pg)
    ok("Longsword" in m and "1d8" in m and "slashing" in m, "Longsword is a Strike")
    ok(m.find("Longsword") < m.find("Fist"), "the Fist stays at the bottom of the Strikes")
    pg.click("nav >> text=Sheet"); pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(200)
    ok("Longsword" in main(pg), "Longsword also in gear")

    # gear: Add opens the library picker
    pg.click("[data-a=itemNew] >> nth=-1"); pg.wait_for_timeout(300)
    t = sheet(pg)
    ok(pg.locator("#iq").count() == 1 and "Can't find it? Add a custom item" in t, "Add item opens the library picker with a custom fallback")
    pg.click("[data-a=ipCat][data-v=Weapon]"); pg.wait_for_timeout(150)
    pg.fill("#iq", "shortbow"); pg.wait_for_timeout(250)
    pg.click("#iqlist .lrow:has(b:text-is('Shortbow'))"); pg.wait_for_timeout(200)
    t = sheet(pg)
    ok(pg.input_value("#itName") == "Shortbow" and pg.locator("#itStrike").is_checked(), "picked weapon fills the form, 'Also add as a Strike' on")
    pg.click("[data-a=itemSave]"); pg.wait_for_timeout(200)
    pg.click("nav >> text=Play"); pg.wait_for_timeout(200)
    m = main(pg)
    ok("Shortbow" in m and "1d6" in m, "Shortbow is a Strike too")
    pg.click("nav >> text=Sheet"); pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(200)
    pg.click("[data-a=itemNew] >> nth=-1"); pg.wait_for_timeout(200)
    pg.fill("#iq", "rope"); pg.wait_for_timeout(250)
    pg.click("#iqlist .lrow:has(b:text-is('Rope'))"); pg.wait_for_timeout(200)
    ok(pg.locator("#itStrike").count() == 0 and pg.input_value("#itBulk") != "", "non-weapon: no Strike option, Bulk filled in")
    pg.click("[data-a=itemSave]"); pg.wait_for_timeout(200)
    pg.click("[data-a=itemNew] >> nth=-1"); pg.wait_for_timeout(200)
    pg.fill("#iq", "zzqx lucky pebble"); pg.wait_for_timeout(250)
    ok("Nothing found" in sheet(pg), "nothing found points to the custom item")
    pg.click("[data-a=itemCustom]"); pg.wait_for_timeout(150)
    pg.fill("#itName", "Lucky pebble"); pg.click("[data-a=itemSave]"); pg.wait_for_timeout(200)
    ok("Lucky pebble" in main(pg) and "Rope" in main(pg), "custom item still works")
    pg.click("[data-a=itemNew] >> nth=-1"); pg.wait_for_timeout(200); pg.click("[data-a=ipCat][data-v=Weapon]"); pg.wait_for_timeout(200)
    pg.screenshot(path=OUT + "/itempick.png")
    pg.click("#sheet [data-a=closeOv] >> nth=-1")

    # the sample character also has a Fist
    ctx2 = b.new_context(viewport={"width": 390, "height": 844}); ctx2.add_init_script(FAKE); pg2 = ctx2.new_page()
    pg2.goto(APP_URL); pg2.wait_for_timeout(600); pg2.click("text=Try a sample character"); pg2.wait_for_timeout(400)
    ok("Fist" in main(pg2) and "Longsword" in main(pg2), "sample character gets a Fist next to its longsword")
    b.close()
print("ERRORS:", errors); sys.exit(1 if errors else 0)

"""Gunslinger: Way, deeds reminder, loaded/empty, Shoot, Reload, the Way's reload move, ammo count, special ammo,
Don't count ammo, combination weapon Gun/Melee switch."""
import os, re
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
def used(pg): return pg.locator("[data-a=act][aria-pressed=true]").count()
def tab(pg, t): pg.click(f"nav >> text={t}"); pg.wait_for_timeout(200)
def lib_open(pg, q, name):
    tab(pg, "Rules"); pg.fill("#rq", q); pg.wait_for_timeout(300)
    pg.click(f".lrow:has(b:text-is(\"{name}\")) >> nth=0"); pg.wait_for_timeout(200)
def add_gear(pg, q, name):
    lib_open(pg, q, name); pg.click("#sheet [data-a=libAddItem]"); pg.wait_for_timeout(200)
    qty = pg.input_value("#itQty"); pg.click("#sheet [data-a=itemSave]"); pg.wait_for_timeout(200)
    if pg.locator("#sheet .ovb").count(): pg.click("#sheet [data-a=closeOv] >> nth=-1")
    return qty
def gun(pg, w="Gun Sword"): return pg.locator(f"section:has-text('Strikes') > div:has(b:text-is('{w}'))").first
def gtext(pg, w="Gun Sword"): return gun(pg, w).inner_text()
def toast(pg):
    pg.wait_for_timeout(120); t = pg.locator(".toast")
    return t.last.inner_text() if t.count() else ""

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); ctx.add_init_script(FAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(600)
    pg.click("[data-a=new]"); pg.click("[data-a=newQuick]"); pg.wait_for_timeout(200)
    pg.fill("input[data-d=name]", "Rook"); pg.fill("input[data-d=cls]", "Gunslinger"); pg.locator("[data-a=saveEdit]").first.click(); pg.wait_for_timeout(300)
    lib_open(pg, "gun sword", "Gun Sword"); pg.click("#sheet [data-a=libAddStrike]"); pg.wait_for_timeout(150)
    if pg.locator("#sheet .ovb").count(): pg.click("#sheet [data-a=closeOv] >> nth=-1")
    q = add_gear(pg, "rounds gun sword", "Rounds (Gun Sword)")
    ok(q == "10", f"rounds from the library come as a pack of 10 ({q})")
    tab(pg, "Play"); pg.wait_for_timeout(1500)

    # Way and deeds
    m = main(pg)
    ok("GUNSLINGER" in m.upper() and "Which Way do you follow?" in m, "Gunslinger card asks for the Way")
    pg.click("[data-a=wayPick]:has-text('Pistolero')"); pg.wait_for_timeout(200)
    m = main(pg)
    ok("Way of the Pistolero" in m and "When you roll initiative: Ten Paces" in m, "Pistolero chosen; round 1 reminder for Ten Paces")
    ok("Reload move: Raconteur's Reload" in m and "Initial deed: Ten Paces" in m and "Advanced deed" not in m, "reload move and level 1 deed only")

    # strike card: gun mode, loaded, ammo
    t = gtext(pg)
    ok("Loaded" in t and "Normal ammo · 10" in t and "1d10" in t and "piercing" in t, f"Gun Sword starts loaded, 10 rounds, gun damage: {t!r}")
    ok(gun(pg).locator("[data-a=gunMode][data-v=ranged][aria-pressed=true]").count() == 1, "Gun/Melee switch shows Gun")
    gun(pg).locator("[data-a=gunShoot]").click(); pg.wait_for_timeout(150)
    t = gtext(pg)
    ok("Empty" in t and used(pg) == 1 and gun(pg).locator("[data-a=gunShoot][disabled]").count() == 1, "Shoot: empty, 1 action, Shoot disabled")
    ok("When you roll initiative" not in main(pg), "deed reminder gone once you've acted")
    gun(pg).locator("[data-a=gunReload]").click(); pg.wait_for_timeout(150)
    t = gtext(pg)
    ok("Loaded" in t and "Normal ammo · 9" in t and used(pg) == 2, f"Reload: loaded, 9 rounds left, 1 more action: {t!r}")

    # combination: melee half
    gun(pg).locator("[data-a=gunMode][data-v=melee]").click(); pg.wait_for_timeout(150)
    t = gtext(pg)
    ok("1d8" in t and "slashing" in t and "Melee" in t and gun(pg).locator("[data-a=gunShoot]").count() == 0 and used(pg) == 3, f"Melee: 1d8 slashing, no Shoot, switching took an action: {t!r}")
    ok("Critical fusion" in t, "loaded gun: critical fusion note in melee")
    pg.click("[data-a=next]"); pg.wait_for_timeout(150)
    gun(pg).locator("[data-a=gunMode][data-v=ranged]").click(); pg.wait_for_timeout(150)
    gun(pg).locator("[data-a=gunShoot]").click(); pg.wait_for_timeout(150)
    gun(pg).locator("[data-a=gunWay]").click(); pg.wait_for_timeout(150)
    tt = toast(pg)
    ok("Loaded" in gtext(pg) and "Raconteur's Reload" in tt and used(pg) == 3 and "Normal ammo · 8" in gtext(pg), f"Raconteur's Reload loads it (1 action): {tt!r}")

    # special ammo
    q = add_gear(pg, "glue bullet", "Glue Bullet")
    tab(pg, "Play"); pg.wait_for_timeout(300)
    gun(pg).locator("[data-a=ammoOpen]").click(); pg.wait_for_timeout(150)
    s = sheet(pg)
    ok("Ammo for Gun Sword" in s and "Glue Bullet" in s and "8 in your gear" in s, "ammo window lists normal ammo and the glue bullet")
    pg.click("#sheet [data-a=ammoSel][data-v]:not([data-v=''])"); pg.wait_for_timeout(150)
    ok("Glue Bullet · 1" in gtext(pg), "glue bullet picked for the next reload")
    pg.click("[data-a=next]"); pg.wait_for_timeout(100)
    gun(pg).locator("[data-a=gunShoot]").click(); gun(pg).locator("[data-a=gunReload]").click(); pg.wait_for_timeout(150)
    t = gtext(pg)
    ok("Loaded: Glue Bullet" in t and "Glue Bullet · 0" in t, f"reloaded with the glue bullet: {t!r}")
    gun(pg).locator("[data-a=gunShoot]").click(); pg.wait_for_timeout(100); tt = toast(pg)
    ok("with Glue Bullet" in tt, f"shot with the glue bullet: {tt!r}")
    pg.click("[data-a=next]"); gun(pg).locator("[data-a=gunReload]").click(); pg.wait_for_timeout(150); tt = toast(pg)
    t = gtext(pg)
    ok("normal ammo" in tt and "Normal ammo · 7" in t and "Glue" not in t.split("Normal")[0], f"out of glue: back to normal ammo: {tt!r}")

    # don't count ammo
    tab(pg, "Sheet"); pg.click("[data-a=settings]"); pg.wait_for_timeout(150)
    ok("Don't count ammo" in sheet(pg), "setting: Don't count ammo")
    pg.click("[data-a=setTog][data-k=noAmmo]"); pg.click("#sheet [data-a=closeOv] >> nth=-1"); tab(pg, "Play")
    pg.click("[data-a=next]"); gun(pg).locator("[data-a=gunShoot]").click(); gun(pg).locator("[data-a=gunReload]").click(); pg.wait_for_timeout(150)
    t = gtext(pg)
    ok("Loaded" in t and "Normal ammo ▾" in t, f"normal ammo isn't counted: {t!r}")
    tab(pg, "Sheet"); pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(150)
    ok(re.search(r"Rounds \(Gun Sword\)[\s\S]{0,80}?\n7\n", main(pg)) is not None or "7" in pg.inner_text(".irow:has-text('Rounds (Gun Sword)')"), "rounds stay at 7 in Gear")
    # out of ammo when counting again
    tab(pg, "Sheet"); pg.click("[data-a=settings]"); pg.click("[data-a=setTog][data-k=noAmmo]"); pg.click("#sheet [data-a=closeOv] >> nth=-1")
    pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(150)
    for _ in range(7): pg.click(".irow:has-text('Rounds (Gun Sword)') [data-a=itDn]"); pg.wait_for_timeout(40)
    tab(pg, "Play"); pg.click("[data-a=next]"); gun(pg).locator("[data-a=gunShoot]").click(); gun(pg).locator("[data-a=gunReload]").click(); tt = toast(pg)
    ok("Out of ammo" in tt and "Empty" in gtext(pg), f"no rounds left: can't reload ({tt!r})")

    # a reload 0 weapon (bow) uses arrows on each shot, a capacity weapon shows barrels
    lib_open(pg, "mace multipistol", "Mace Multipistol"); pg.click("#sheet [data-a=libAddStrike]"); pg.wait_for_timeout(150)
    if pg.locator("#sheet .ovb").count(): pg.click("#sheet [data-a=closeOv] >> nth=-1")
    tab(pg, "Play"); pg.wait_for_timeout(300)
    ok("3 of 3 loaded" in gtext(pg, "Mace Multipistol") and gun(pg, "Mace Multipistol").locator(".bd").count() == 3, "capacity 3: three barrels")
    pg.click("[data-a=next]")
    gun(pg, "Mace Multipistol").locator("[data-a=gunShoot]").click(); pg.wait_for_timeout(100)
    ok("2 of 3 loaded" in gtext(pg, "Mace Multipistol"), "one barrel fired")
    pg.click("[data-a=endFight]"); pg.wait_for_timeout(100)

    # the Gear picker finds weapons by type too
    tab(pg, "Sheet"); pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(150)
    pg.locator("[data-a=itemNew]").first.click(); pg.wait_for_timeout(300); pg.fill("#iq", "combination"); pg.wait_for_timeout(300)
    t = pg.inner_text("#sheet")
    ok("Gun Sword" in t and "Dagger Pistol" in t, "Gear picker: searching 'combination' finds combination weapons")
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(100)

    # screenshot: the Gun Sword back in gun mode with a fresh pack
    add_gear(pg, "rounds gun sword", "Rounds (Gun Sword)"); tab(pg, "Play"); pg.wait_for_timeout(300)
    gun(pg).locator("[data-a=gunReload]").click(); pg.wait_for_timeout(2600)
    pg.locator("section:has-text('Gunslinger') >> nth=0").evaluate("e=>e.scrollIntoView({block:'start'})"); pg.evaluate("window.scrollBy(0,-12)"); pg.wait_for_timeout(200)
    pg.screenshot(path=OUT + "/guns.png")
    b.close()
print("\nERRORS:", errors)
import sys
sys.exit(1 if errors else 0)

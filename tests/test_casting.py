"""Settings (hide hero points), counters in spell pickers, pinned spells and slots on Play, Cast (prepared and spontaneous,
heightening, buff effect, undo), sustain reminder, preparing spells, rest."""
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
def choose(pg, q, name):
    pg.fill("#crq", q); pg.wait_for_timeout(120)
    pg.click(f"#crlist .lrow:has(b:text-is('{name}'))"); pg.wait_for_timeout(120)
def main(pg): return pg.inner_text(".main")
def sheet(pg): return pg.inner_text("#sheet")
def add(pg, kind, name):
    pg.click(f"[data-a=crSpellPick][data-k={kind}]"); pg.wait_for_timeout(120)
    pg.fill("#sq", name.lower()); pg.wait_for_timeout(150)
    pg.click(f"#sqlist .lrow:has(b:text-is('{name}'))"); pg.wait_for_timeout(150)
    cnt = pg.inner_text("#pickcnt")
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(100)
    return cnt
def create(pg, cls, name, cantrips, spells):
    pg.click("[data-a=new]"); pg.click("[data-a=newGuided]"); pg.wait_for_function("!document.querySelector('#libprog')", timeout=30000); pg.wait_for_timeout(200)
    choose(pg, "human", "Human"); pg.click("text=Next: Heritage"); pg.click("#crlist .lrow >> nth=0")
    pg.click("text=Next: Background"); choose(pg, "acolyte", "Acolyte")
    pg.click("text=Next: Class"); choose(pg, cls.lower(), cls)
    pg.click("[data-a=crGo] >> text=Spells"); pg.wait_for_timeout(150)
    counts = [add(pg, "cantrip", n) for n in cantrips] + [add(pg, "spell", n) for n in spells]
    pg.click("[data-a=crGo] >> text=review"); pg.fill("#crName", name); pg.wait_for_timeout(80); pg.click("[data-a=crDone]"); pg.wait_for_timeout(300)
    return counts
def tab(pg, t):
    pg.click(f"nav >> text={t}"); pg.wait_for_timeout(150)
def spells_tab(pg):
    tab(pg, "Sheet"); pg.click("[data-a=stab][data-v=spells]"); pg.wait_for_timeout(200)
def pin(pg, name):
    pg.click(f".item:has(b:text-is('{name}')) [data-a=spPin] >> nth=0"); pg.wait_for_timeout(120)

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); ctx.add_init_script(FAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(600)

    # ---- a wizard: prepared caster ----
    counts = create(pg, "Wizard", "Mira", ["Electric Arc", "Shield"], ["Force Barrage", "Mystic Armor"])
    ok("in your spellbook: 1 of 10" in counts[0] and "in your spellbook: 2 of 10" in counts[1] and "in your spellbook: 1 of 5 (+2)" in counts[2], f"picker shows the count at the top: {counts[:3]}")

    # settings: hide hero points
    tab(pg, "Sheet"); pg.click("[data-a=settings]"); pg.wait_for_timeout(150)
    ok("Hide hero points" in sheet(pg), "settings menu opens")
    pg.click("[data-a=setTog][data-k=hideHero]"); pg.wait_for_timeout(100); pg.click("#sheet [data-a=closeOv] >> nth=-1")
    tab(pg, "Play")
    ok("HERO POINTS" not in main(pg).upper(), "hero points hidden on Play")

    # prepare: 2 cantrips, Force Barrage twice
    spells_tab(pg)
    ok("PREPARED TODAY" in main(pg).upper(), "prepared card for a wizard")
    ok("Wizard Spellcasting" not in main(pg), "the class's own spellcasting isn't listed under spells from choices")
    pg.locator("[data-a=prepAdd][data-r='0']").dispatch_event("click"); pg.wait_for_timeout(150)
    ok("Cantrips: 0 of 6 prepared" in sheet(pg), "prepare picker counter (5 + curriculum)")
    pg.click("#sqlist .lrow:has(b:text-is('Electric Arc'))"); pg.wait_for_timeout(120)
    pg.click("#sqlist .lrow:has(b:text-is('Shield'))"); pg.wait_for_timeout(120)
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(100)
    for _ in range(2):
        pg.locator("[data-a=prepAdd][data-r='1']").dispatch_event("click"); pg.wait_for_timeout(150)
        pg.click("#sqlist .lrow:has(b:text-is('Force Barrage'))"); pg.wait_for_timeout(150)
    ok(pg.locator("#sqlist").count() == 0 and "2 of 2" in main(pg), "rank 1 full: picker closed, 2 of 2")
    pin(pg, "Force Barrage"); pin(pg, "Electric Arc")
    tab(pg, "Play")
    m = main(pg)
    ok("PINNED SPELLS" in m.upper() and "Force Barrage" in m and "Electric Arc" in m and pg.locator(".chip.prep").count() == 4, "Play: prepared chips and pinned spells")

    # cast Force Barrage from its pin
    pg.click(".item:has(b:text-is('Force Barrage')) button:has-text('Cast')"); pg.wait_for_timeout(150)
    ok("Cast Force Barrage" in sheet(pg) and "Prepared rank 1" in sheet(pg), "cast dialog uses a prepared slot")
    pg.click("#sheet [data-a=castGo]"); pg.wait_for_timeout(200)
    ok(pg.locator(".chip.prep.cast").count() == 1, "one Force Barrage crossed off")
    pg.click("[data-a=castUndo]"); pg.wait_for_timeout(200)
    ok(pg.locator(".chip.prep.cast").count() == 0, "undo puts it back")
    for _ in range(2):
        pg.click(".item:has(b:text-is('Force Barrage')) button:has-text('Cast')"); pg.wait_for_timeout(150)
        pg.click("#sheet [data-a=castGo]"); pg.wait_for_timeout(200)
    pg.click(".item:has(b:text-is('Force Barrage')) button:has-text('Cast')"); pg.wait_for_timeout(150)
    ok("Already cast today" in sheet(pg) and pg.locator("#sheet [data-a=castGo][disabled]").count() == 1, "both cast: Cast disabled")
    pg.click("#sheet [data-a=closeOv] >> nth=-1")

    # heightening: a level 5 wizard's cantrip is rank 3
    tab(pg, "Sheet"); pg.click(".top [data-a=edit]"); pg.fill("input[data-d=level]", "5"); pg.locator("input[data-d=level]").blur(); pg.locator("[data-a=saveEdit]").first.click(); pg.wait_for_timeout(250)
    tab(pg, "Play")
    pg.click(".item:has(b:text-is('Electric Arc')) button:has-text('Cast')"); pg.wait_for_timeout(150)
    t = sheet(pg)
    ok("Cantrip at rank 3" in t and "AT RANK 3" in t.upper() and "2× The damage increases by 1d4" in t, "heightened text for rank 3")
    pg.click("#sheet [data-a=closeOv] >> nth=-1")

    # rest
    pg.fill("#amt", "6"); pg.click("[data-a=dmg]"); pg.wait_for_timeout(150)
    hp_before = int(re.search(r"Hit points\s*(\d+)", main(pg), re.I).group(1))
    pg.click("[data-a=rest]"); pg.wait_for_timeout(150)
    ok("Rest for the night" in sheet(pg) and "Spell slots, prepared spells and innate spells back" in sheet(pg), "rest dialog lists what comes back")
    pg.click("[data-a=restGo]"); pg.wait_for_timeout(250)
    hp_after = int(re.search(r"Hit points\s*(\d+)", main(pg), re.I).group(1))
    ok(hp_after > hp_before and pg.locator(".chip.prep.cast").count() == 0, f"rested: HP {hp_before} → {hp_after}, prepared spells back")

    # ---- a bard: spontaneous slots, buff effect, sustain ----
    pg.click(".top [data-a=toList]"); pg.wait_for_timeout(200)
    create(pg, "Bard", "Lark", ["Figment", "Daze"], ["Bless", "Fear"])
    spells_tab(pg)
    ok("PREPARED TODAY" not in main(pg).upper(), "no prepare card for a bard")
    pin(pg, "Bless"); pin(pg, "Figment")
    tab(pg, "Play")
    ok("HERO POINTS" in main(pg).upper(), "hero points still shown for this character (setting is per character)")
    pg.click(".item:has(b:text-is('Bless')) button:has-text('Cast')"); pg.wait_for_timeout(150)
    ok("Rank 1 · 2 left" in sheet(pg) and "Cast and apply effect" in sheet(pg), "bard: slot choice and apply-effect button")
    pg.click("#sheet [data-a=castText]"); pg.wait_for_timeout(150)
    ok(pg.locator("#sheet [data-a=castFromLib]").count() == 1 and "Cast Bless" not in sheet(pg), "full text has a Cast button")
    pg.click("#sheet [data-a=castFromLib]"); pg.wait_for_timeout(150)
    ok("Cast Bless" in sheet(pg) and "Cast and apply effect" in sheet(pg), "Cast on the full text goes back to the cast dialog")
    pg.click("#sheet [data-a=castGo][data-fx='1']"); pg.wait_for_timeout(200)
    m = main(pg)
    ok("1/2" in m and "Bless" in m.split("CONDITIONS AND EFFECTS")[-1] if "CONDITIONS AND EFFECTS" in m.upper() else "Bless" in m, "slot used and Bless effect active")
    pg.click(".item:has(b:text-is('Figment')) button:has-text('Cast')"); pg.wait_for_timeout(150)
    pg.click("#sheet [data-a=castGo]"); pg.wait_for_timeout(200)
    ok("Sustain (1 action each):" in main(pg) and pg.locator("[data-a=susRm]").count() == 1, "sustain reminder for Figment")
    pg.evaluate("window.scrollTo(0,0)")
    pg.locator("section:has-text('Pinned spells')").first.scroll_into_view_if_needed(); pg.evaluate("window.scrollBy(0,-60)"); pg.wait_for_timeout(2800)
    pg.screenshot(path=OUT + "/casting.png")
    pg.click("[data-a=susRm]"); pg.wait_for_timeout(150)
    spells_tab(pg); pg.click(".item:has(b:text-is('Fear')) button[data-a=libOpen]"); pg.wait_for_timeout(150)
    pg.click("#sheet [data-a=castFromLib]"); pg.wait_for_timeout(150)
    ok("Cast Fear" in sheet(pg), "Cast from a spell's card on the Spells tab")
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); tab(pg, "Play")
    ok("Sustain (1 action each):" not in main(pg), "stop sustaining")
    pg.reload(); pg.wait_for_timeout(800); pg.click("text=Lark"); pg.wait_for_timeout(300)
    ok("Pinned spells".upper() in main(pg).upper() and "Bless" in main(pg), "pins kept after reload")
    b.close()
print("ERRORS:", errors); sys.exit(1 if errors else 0)

"""Wizard and magic items: arcane thesis, staves (prepare, charges, give up a spell), wands (daily, overcharge, broken),
scrolls (choose the spell, used up), Drain Bonded Item, Staff Nexus makeshift staff, Spell Blending, Spell Substitution,
Experimental Spellshaping, Drain Familiar, rest."""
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
def tab(pg, t): pg.click(f"nav >> text={t}"); pg.wait_for_timeout(200)
def spells_tab(pg): tab(pg, "Sheet"); pg.click("[data-a=stab][data-v=spells]"); pg.wait_for_timeout(200)
def choose(pg, q, name):
    pg.fill("#crq", q); pg.wait_for_timeout(120); pg.click(f"#crlist .lrow:has(b:text-is('{name}'))"); pg.wait_for_timeout(120)
def add(pg, kind, name):
    pg.click(f"[data-a=crSpellPick][data-k={kind}]"); pg.wait_for_timeout(120); pg.fill("#sq", name.lower()); pg.wait_for_timeout(150)
    pg.click(f"#sqlist .lrow:has(b:text-is('{name}'))"); pg.wait_for_timeout(150); pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(100)
def add_gear(pg, q, name):
    tab(pg, "Rules"); pg.fill("#rq", q); pg.wait_for_timeout(300)
    pg.click(f".lrow:has(b:text-is(\"{name}\")) >> nth=0"); pg.wait_for_timeout(200)
    pg.click("#sheet [data-a=libAddItem]"); pg.wait_for_timeout(150); pg.click("#sheet [data-a=itemSave]"); pg.wait_for_timeout(150)
    if pg.locator("#sheet .ovb").count(): pg.click("#sheet [data-a=closeOv] >> nth=-1")
def mitem(pg, name): return pg.locator(f".mitem:has(b:text-is(\"{name}\"))").first
def toast(pg):
    pg.wait_for_timeout(120); t = pg.locator(".toast")
    return t.last.inner_text() if t.count() else ""
def cast_chips(pg): return pg.locator(".main .chip.prep.cast").count()

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); ctx.add_init_script(FAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(600)
    pg.click("[data-a=new]"); pg.click("[data-a=newGuided]"); pg.wait_for_function("!document.querySelector('#libprog')", timeout=30000); pg.wait_for_timeout(200)
    choose(pg, "human", "Human"); pg.click("text=Next: Heritage"); pg.click("#crlist .lrow >> nth=0")
    pg.click("text=Next: Background"); choose(pg, "acolyte", "Acolyte")
    pg.click("text=Next: Class"); choose(pg, "wizard", "Wizard")
    pg.click("[data-a=crGo] >> text=Spells"); pg.wait_for_timeout(150)
    for n in ["Electric Arc", "Shield"]: add(pg, "cantrip", n)
    for n in ["Force Barrage", "Mystic Armor"]: add(pg, "spell", n)
    pg.click("[data-a=crGo] >> text=review"); pg.fill("#crName", "Mira"); pg.wait_for_timeout(80); pg.click("[data-a=crDone]"); pg.wait_for_timeout(300)

    # thesis
    spells_tab(pg)
    m = main(pg)
    ok("ARCANE THESIS" in m.upper() and "Which thesis" in m, "thesis card asks which thesis")
    pg.click("[data-a=thesisPick][data-v='Staff Nexus']"); pg.wait_for_timeout(150)
    ok("Staff Nexus" in main(pg) and "makeshift staff" in main(pg), "Staff Nexus chosen, with what it changes")
    pg.locator("[data-a=prepAdd][data-r='0']").dispatch_event("click"); pg.wait_for_timeout(150)
    pg.click("#sqlist .lrow:has(b:text-is('Electric Arc'))"); pg.click("#sqlist .lrow:has(b:text-is('Shield'))"); pg.click("#sheet [data-a=closeOv] >> nth=-1")
    for n in ["Force Barrage", "Mystic Armor"]:
        pg.locator("[data-a=prepAdd][data-r='1']").dispatch_event("click"); pg.wait_for_timeout(150); pg.click(f"#sqlist .lrow:has(b:text-is('{n}'))"); pg.wait_for_timeout(150)
        if pg.locator("#sqlist").count(): pg.click("#sheet [data-a=closeOv] >> nth=-1")

    # gear: a staff, a wand and two scrolls
    add_gear(pg, "staff of fire", "Staff of Fire")
    add_gear(pg, "magic wand", "Magic Wand (1st-Rank Spell)")
    add_gear(pg, "scroll of 1st", "Scroll of 1st-rank Spell")
    tab(pg, "Play"); pg.wait_for_timeout(1200)
    m = main(pg)
    ok("MAGIC ITEMS" in m.upper() and "Staff of Fire" in m and "Not prepared today" in m, "Magic items: staff not prepared yet")
    ok("Ignition" in m and "Breathe Fire" in m and "1 charge" in m, "staff lists its spells and costs")
    ok("Which rank 1 spell is in it?" in m and pg.locator("[data-a=makeStaff]").count() == 1, "wand/scroll ask for the spell; makeshift staff offered")

    # prepare the staff, giving up a prepared spell
    mitem(pg, "Staff of Fire").locator("[data-a=staffPrep]").click(); pg.wait_for_timeout(150)
    s = sheet(pg)
    ok("From your highest spell rank: 1 charge" in s and "Force Barrage" in s, "prepare staff: 1 charge, can give up a prepared spell")
    pg.click("#sheet [data-a=staffExp]:has-text('Force Barrage')"); pg.wait_for_timeout(100)
    ok("Prepare with 2 charges" in sheet(pg), "giving up a rank 1 spell adds 1 charge")
    pg.click("#sheet [data-a=staffGo]"); pg.wait_for_timeout(150)
    ok("2 of 2 charges" in mitem(pg, "Staff of Fire").inner_text() and cast_chips(pg) == 1, "staff has 2 charges; Force Barrage crossed off")
    mitem(pg, "Staff of Fire").locator(".sprow:has-text('Breathe Fire') [data-a=castItem]").click(); pg.wait_for_timeout(150)
    ok("Cast Breathe Fire" in sheet(pg) and "1 charge (2 left)" in sheet(pg), "cast dialog spends staff charges")
    pg.click("#sheet [data-a=castGo]"); pg.wait_for_timeout(150)
    ok("1 of 2 charges" in mitem(pg, "Staff of Fire").inner_text(), "1 charge left")
    pg.click("[data-a=castUndo]"); pg.wait_for_timeout(150)
    ok("2 of 2 charges" in mitem(pg, "Staff of Fire").inner_text(), "undo gives the charge back")
    mitem(pg, "Staff of Fire").locator(".sprow:has-text('Ignition') [data-a=castItem]").click(); pg.wait_for_timeout(150)
    ok("Cantrip from the staff" in sheet(pg), "staff cantrip is free"); pg.click("#sheet [data-a=castGo]"); pg.wait_for_timeout(100)
    ok("2 of 2 charges" in mitem(pg, "Staff of Fire").inner_text(), "cantrip cost nothing")

    # scroll
    mitem(pg, "Scroll of 1st-rank Spell").locator("[data-a=itemSpellOpen]").click(); pg.wait_for_timeout(150)
    pg.fill("#isq", "fear"); pg.wait_for_timeout(150); pg.click("#isqlist .lrow:has(b:text-is('Fear'))"); pg.wait_for_timeout(150)
    ok(mitem(pg, "Scroll of Fear (rank 1)").count() == 1, "scroll renamed after its spell")
    mitem(pg, "Scroll of Fear (rank 1)").locator("[data-a=castItem]").click(); pg.wait_for_timeout(150)
    ok("Use the scroll (1 left)" in sheet(pg), "cast dialog uses the scroll"); pg.click("#sheet [data-a=castGo]"); pg.wait_for_timeout(150)
    sc = mitem(pg, "Scroll of Fear (rank 1)")
    ok(sc.count() == 1 and "gone" in sc.get_attribute("class") and "Used up" in sc.inner_text() and sc.locator("[data-a=castItem]").count() == 0, "last scroll used: still listed, struck through, no Cast")
    ok(sc.locator("b").evaluate("e=>getComputedStyle(e).textDecorationLine") == "line-through", "scroll name has a strikethrough")
    tab(pg, "Sheet"); pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(150)
    ok(pg.locator(".irow:has-text('Scroll of Fear') div[style*=line-through]").count() == 1, "Gear: used-up scroll struck through, count 0")
    tab(pg, "Play"); pg.wait_for_timeout(200)

    # wand: daily, overcharge, broken, repaired
    mitem(pg, "Magic Wand (1st-Rank Spell)").locator("[data-a=itemSpellOpen]").click(); pg.wait_for_timeout(150)
    pg.fill("#isq", "force barrage"); pg.wait_for_timeout(150); pg.click("#isqlist .lrow:has(b:text-is('Force Barrage'))"); pg.wait_for_timeout(150)
    W = "Wand of Force Barrage (rank 1)"
    mitem(pg, W).locator("[data-a=castItem]").click(); pg.wait_for_timeout(150); pg.click("#sheet [data-a=castGo]"); pg.wait_for_timeout(150)
    ok("Used today" in mitem(pg, W).inner_text(), "wand used today")
    mitem(pg, W).locator("[data-a=castItem]").click(); pg.wait_for_timeout(150)
    ok("Overcharge" in sheet(pg), "second casting: overcharge offered"); pg.click("#sheet [data-a=castGo]"); pg.wait_for_timeout(150)
    ok("DC 10 flat check" in sheet(pg), "overcharge asks for the flat check")
    pg.click("#sheet [data-a=wandRes][data-v=ok]"); pg.wait_for_timeout(150)
    ok("Broken" in mitem(pg, W).inner_text() and mitem(pg, W).locator("[data-a=wandFix]").count() == 1, "success: wand broken, Repaired button")
    mitem(pg, W).locator("[data-a=wandFix]").click(); pg.wait_for_timeout(100)
    ok("Broken" not in mitem(pg, W).inner_text(), "repaired")

    # Drain Bonded Item
    m = main(pg)
    ok("Drain Bonded Item" in m, "Drain Bonded Item on Play")
    pg.click("[data-a=drainOpen]"); pg.wait_for_timeout(150)
    pg.click("#sheet [data-a=drainGo]:has-text('Force Barrage')"); pg.wait_for_timeout(150)
    ok(cast_chips(pg) == 0 and pg.locator("[data-a=drainOpen][disabled]").count() == 1, "Force Barrage castable again; drain used today")

    # rest
    pg.click("[data-a=rest]"); pg.wait_for_timeout(100)
    s = sheet(pg)
    ok("Staff of Fire refills: 2 charges (gives up Force Barrage again)" in s and "Wands can be used again" in s, f"rest dialog says the staff refills and wands come back")
    pg.click("#sheet [data-a=restGo]"); pg.wait_for_timeout(200)
    ok("2 of 2 charges" in mitem(pg, "Staff of Fire").inner_text() and cast_chips(pg) == 1, "rest: staff refilled by itself, Force Barrage given up again")
    ok("Used today" not in mitem(pg, W).inner_text() and pg.locator("[data-a=drainOpen][disabled]").count() == 0, "rest: wand and drain back")
    pg.click("[data-a=rest]"); pg.wait_for_timeout(100); pg.click("#sheet [data-a=restGo]"); pg.wait_for_timeout(200)
    ok("2 of 2 charges" in mitem(pg, "Staff of Fire").inner_text() and cast_chips(pg) == 1, "a second rest refills the same way")

    # Staff Nexus makeshift staff
    pg.click("[data-a=makeStaff]"); pg.wait_for_timeout(150)
    s = sheet(pg)
    ok("Spells in your staff" in s and "Electric Arc" in s and "Mystic Armor" in s, "makeshift staff: choose from your spellbook")
    pg.click("#sheet [data-a=staffSpellTog][data-n='Electric Arc']"); pg.click("#sheet [data-a=staffSpellTog][data-n='Shield']"); pg.click("#sheet [data-a=staffSpellTog][data-n='Mystic Armor']"); pg.wait_for_timeout(100)
    pg.click("#sheet .btn.gold[data-a=closeOv]"); pg.wait_for_timeout(150)
    t = mitem(pg, "Makeshift staff").inner_text()
    ok("Shield" in t and "Electric Arc" not in t and "Mystic Armor" in t, f"one cantrip (the last picked) and one rank 1 spell: {t!r}")
    mitem(pg, "Makeshift staff").locator("[data-a=staffPrep]").click(); pg.wait_for_timeout(150)
    s = sheet(pg)
    ok("only gets charges from spells you give up" in s and pg.locator("#sheet [data-a=staffGo][disabled]").count() == 1, "makeshift staff: no charges from your highest rank")
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(100)

    pg.wait_for_timeout(2600)
    pg.locator("section:has-text('Magic items') >> nth=-1").evaluate("e=>e.scrollIntoView({block:'start'})"); pg.evaluate("window.scrollBy(0,-12)"); pg.wait_for_timeout(200)
    pg.screenshot(path=OUT + "/magic.png")

    # Spell Blending at level 5
    pg.evaluate("()=>{const c=cur();c.level=5;c.spell.slots={1:{max:3,used:0},2:{max:3,used:0},3:{max:2,used:0}};save(c);render(true)}")
    spells_tab(pg); pg.click("[data-a=thesisChange]"); pg.click("[data-a=thesisPick][data-v='Spell Blending']"); pg.wait_for_timeout(150)
    pg.click("[data-a=blendOpen]"); pg.wait_for_timeout(100); pg.click("#sheet [data-a=blendFrom][data-v='1']"); pg.wait_for_timeout(100)
    ok(pg.locator("#sheet [data-a=blendTo]").count() == 2, "rank 1 can become rank 2 or 3")
    pg.click("#sheet [data-a=blendTo][data-v='3']"); pg.wait_for_timeout(150)
    m = main(pg)
    ok("2 rank 1 → 1 rank 3" in m and "1 of 1" in m and "0 of 3" in m, "trade shown; rank 1 has 1 slot (1 prepared), rank 3 has 3")
    pg.click("[data-a=blendOpen]"); pg.wait_for_timeout(100); pg.click("#sheet [data-a=blendCan][data-v='2']"); pg.wait_for_timeout(150)
    ok("of 8" in main(pg) and "0 of 2" in main(pg), "a rank 2 slot became 2 extra cantrips (6 + 2)")
    tab(pg, "Play")
    ok("Rank 3" in main(pg) and "3 empty" in main(pg), "Play shows the bonus rank 3 slot")

    # Spell Substitution
    pg.evaluate("()=>{const c=cur();for(const r in c.spell.prep)c.spell.prep[r].forEach(x=>x.cast=0);save(c);render(true)}")  # nothing cast yet today
    spells_tab(pg); pg.click("[data-a=thesisChange]"); pg.click("[data-a=thesisPick][data-v='Spell Substitution']"); tab(pg, "Play")
    pg.click("[data-a=substOpen]"); pg.wait_for_timeout(100)
    pg.click("#sheet [data-a=substGo]:has-text('Force Barrage')"); pg.wait_for_timeout(150)
    ok("Prepare a rank 1 spell" in sheet(pg), "swap: picker for a new rank 1 spell")
    pg.click("#sqlist .lrow:has(b:text-is('Mystic Armor'))"); pg.wait_for_timeout(150)
    if pg.locator("#sqlist").count(): pg.click("#sheet [data-a=closeOv] >> nth=-1")
    ok(pg.locator(".main .chip.prep:has-text('Mystic Armor')").count() >= 1 and pg.locator(".main .chip.prep:has-text('Force Barrage')").count() == 0, "Force Barrage swapped for Mystic Armor")

    # Experimental Spellshaping and Improved Familiar Attunement
    spells_tab(pg); pg.click("[data-a=thesisChange]"); pg.click("[data-a=thesisPick][data-v='Experimental Spellshaping']"); pg.wait_for_timeout(150)
    pg.click("[data-a=dailyFeat]:has-text('Reach Spell')"); tab(pg, "Play")
    ok("Spellshape feat today: Reach Spell" in main(pg), "today's spellshape feat on Play")
    spells_tab(pg); pg.click("[data-a=thesisChange]"); pg.click("[data-a=thesisPick][data-v='Improved Familiar Attunement']"); tab(pg, "Play")
    ok("Drain Familiar" in main(pg) and "Drain Bonded Item" not in main(pg), "familiar thesis: Drain Familiar")
    b.close()
print("\nERRORS:", errors)
import sys
sys.exit(1 if errors else 0)

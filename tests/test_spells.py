"""Per-class spell counts in the creator, exact slot tables, and new spells during level-up."""
import os, sys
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

def start(pg, cls):
    pg.click("[data-a=new]"); pg.click("[data-a=newGuided]"); pg.wait_for_function("!document.querySelector('#libprog')", timeout=30000); pg.wait_for_timeout(200)
    choose(pg, "human", "Human"); pg.click("text=Next: Heritage"); pg.click("#crlist .lrow >> nth=0")
    pg.click("text=Next: Background"); choose(pg, "acolyte", "Acolyte")
    pg.click("text=Next: Class"); choose(pg, cls.lower(), cls)
    pg.click("[data-a=crGo] >> text=Spells"); pg.wait_for_timeout(150)

def add(pg, kind, n):
    pg.click(f"[data-a=crSpellPick][data-k={kind}]"); pg.wait_for_timeout(120)
    for _ in range(n):
        pg.click("#sqlist .lrow >> nth=0"); pg.wait_for_timeout(80)
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(100)

def slots1(pg):
    return pg.locator("[data-ui=crSlots]").input_value()

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); ctx.add_init_script(FAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(600)

    # slot tables at level 1
    want = {"Oracle": "3", "Sorcerer": "3", "Psychic": "1", "Summoner": "1", "Magus": "1", "Druid": "2", "Animist": "2"}
    for cls, n in want.items():
        start(pg, cls)
        ok(slots1(pg) == n, f"{cls} rank 1 slots {slots1(pg)} (want {n})")
        m = pg.inner_text("#app")
        if cls == "Druid": ok("prepare 5 cantrips and 2 rank 1 spells from the whole list" in m and "you often prepare" in m, "druid prepares from the whole list")
        if cls == "Sorcerer": ok("4 cantrips and 2 rank 1 spells" in m and "bloodline adds" in m and "1 of 4" not in m and "in your repertoire: 0 of 4 (+1)" in m, "sorcerer 4 + 2 plus bloodline")
        if cls == "Psychic": ok("3 cantrips and 1 rank 1 spell" in m and "psi cantrips" in m, "psychic 3 + 1 plus psi cantrips")
        if cls == "Animist": ok("prepare 2 cantrips and 1 rank 1 spell" in m and "apparition" in m, "animist 2 + 1 plus apparitions")
        pg.click("[data-a=crClose]"); pg.wait_for_timeout(150)

    # a bard: 5 cantrips and 2 spells in the repertoire
    start(pg, "Bard")
    m = pg.inner_text("#app")
    ok("How Bard spells work".upper() in m and "your repertoire: 5 cantrips and 2 rank 1 spells" in m and "2 rank 1 slots" in m, "bard repertoire explained")
    ok(slots1(pg) == "2", "bard 2 rank 1 slots")
    add(pg, "cantrip", 3); add(pg, "spell", 2)
    m = pg.inner_text("#app")
    ok("in your repertoire: 3 of 5" in m and "in your repertoire: 2 of 2 ✓" in m, "bard counters 3 of 5 and 2 of 2 ✓")
    pg.locator("section:has([data-a=crSpellPick][data-k=cantrip])").scroll_into_view_if_needed()
    pg.evaluate("window.scrollTo(0,0)"); pg.wait_for_timeout(2800)
    pg.screenshot(path=OUT + "/spells_step.png")
    add(pg, "cantrip", 2)
    ok("in your repertoire: 5 of 5 ✓" in pg.inner_text("#app"), "bard cantrips complete")
    pg.click("[data-a=crGo] >> text=review"); pg.fill("#crName", "Lark"); pg.wait_for_timeout(80); pg.click("[data-a=crDone]"); pg.wait_for_timeout(300)
    pg.click("nav >> text=Sheet"); pg.wait_for_timeout(100)
    m = pg.inner_text(".main")
    ok("to your repertoire" not in m and "Check your number of cantrips" not in m, "no spell line on the checklist when the counts match")

    # level 1 -> 2: one new rank 1 spell, 3 slots
    pg.click(".top [data-a=lvOpen]"); pg.wait_for_timeout(300)
    pg.click("[data-a=lvGo] >> text=Spells"); pg.wait_for_timeout(150)
    m = pg.inner_text("#app")
    ok("for your repertoire: 0 of 1" in m and "Add 1 rank 1 spell." in m, "level 2 bard learns 1 rank 1 spell")
    ok("Filled in from the Bard spells per day table" in m and pg.locator("#app input.in").first.input_value() == "3", "level 2 bard: 3 rank 1 slots")
    pg.click("[data-a=lvSpellPick]"); pg.wait_for_timeout(150)
    picked = pg.locator("#sqlist .lrow b").first.inner_text()
    pg.click("#sqlist .lrow >> nth=0"); pg.wait_for_timeout(150)
    ok(pg.locator("#sqlist").count() == 0 and "1 of 1 ✓" in pg.inner_text("#app"), f"picked {picked}, picker closes when done")
    pg.click("[data-a=lvGo] >> text=Review"); pg.click("[data-a=lvDone]"); pg.wait_for_timeout(300)
    pg.click("[data-a=stab][data-v=spells]"); pg.wait_for_timeout(100)
    ok(picked in pg.inner_text(".main"), "new spell on the sheet")

    # level 2 -> 3 without picking: checklist line
    pg.click(".top [data-a=lvOpen]"); pg.wait_for_timeout(300)
    pg.click("[data-a=lvGo] >> text=Spells"); pg.wait_for_timeout(150)
    ok("Add 2 rank 2 spells." in pg.inner_text("#app"), "level 3 bard learns 2 rank 2 spells")
    pg.click("[data-a=lvGo] >> text=Review"); pg.click("[data-a=lvDone]"); pg.wait_for_timeout(300)
    pg.click("[data-a=stab][data-v=skills]"); pg.wait_for_timeout(100)
    ok("Level 3: add 2 new spells for your repertoire" in pg.inner_text(".main"), "unpicked spells become a checklist line")
    b.close()
print("ERRORS:", errors); sys.exit(1 if errors else 0)

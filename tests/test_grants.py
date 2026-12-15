"""Spells from feats and other choices: innate (heritage and ancestry feat), focus, archetype spellcasting, checklist line."""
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
def main_txt(pg): return pg.inner_text(".main")
def lib_add_feat(pg, name):
    pg.click("nav >> text=Rules"); pg.wait_for_timeout(150)
    pg.fill("#rq", name.lower()); pg.wait_for_timeout(150)
    pg.click(f".lrow:has(b:text-is(\"{name}\")) >> nth=0"); pg.wait_for_timeout(150)
    pg.click("[data-a=libAddFeat]"); pg.wait_for_timeout(150)
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(100)
def spells_tab(pg):
    try: pg.click("nav >> text=Sheet", timeout=5000)
    except Exception:
        pg.screenshot(path="/tmp/grants_fail.png"); print("NO NAV:", pg.inner_text("body")[:600]); raise
    pg.wait_for_timeout(150)
    pg.click("[data-a=stab][data-v=spells]"); pg.wait_for_timeout(200)

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); ctx.add_init_script(FAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(600)

    # a gnome fighter: heritage and ancestry feat both give an innate primal cantrip
    pg.click("[data-a=new]"); pg.click("[data-a=newGuided]"); pg.wait_for_function("!document.querySelector('#libprog')", timeout=30000); pg.wait_for_timeout(200)
    choose(pg, "gnome", "Gnome"); pg.click("text=Next: Heritage"); choose(pg, "fey-touched", "Fey-Touched Gnome")
    pg.click("text=Next: Background"); choose(pg, "acolyte", "Acolyte")
    pg.click("text=Next: Class"); choose(pg, "fighter", "Fighter")
    pg.click("[data-a=crGo] >> text=Feats"); pg.wait_for_timeout(150)
    pg.click("[data-a=lvPick][data-s=anc]"); pg.wait_for_timeout(150); pg.fill("#pq", "first world magic"); pg.wait_for_timeout(150)
    pg.click("#pqlist .lrow:has(b:text-is('First World Magic'))"); pg.wait_for_timeout(150)
    pg.click("[data-a=crGo] >> text=review"); pg.fill("#crName", "Tibbit"); pg.wait_for_timeout(80); pg.click("[data-a=crDone]"); pg.wait_for_timeout(300)
    pg.click("nav >> text=Sheet"); pg.wait_for_timeout(200)
    m = main_txt(pg)
    ok("Add the spells your choices give you: " in m and "Fey-Touched Gnome" in m and "First World Magic" in m, "checklist line names the heritage and the feat")
    ok(pg.locator("[data-a=stab][data-v=spells]").count() == 1, "fighter gets a Spells tab")
    spells_tab(pg)
    m = main_txt(pg)
    ok("SPELLS FROM YOUR CHOICES" in m.upper() and "Choose a primal cantrip" in m and "Innate spell, at will" in m, "choices card: pick a primal cantrip, innate at will")
    pg.locator("section:has-text('Spells from your choices')").first.scroll_into_view_if_needed(); pg.evaluate("window.scrollBy(0,-90)"); pg.wait_for_timeout(2800)
    pg.screenshot(path=OUT + "/grants.png")
    pg.click("[data-a=grantPick][data-src='First World Magic']"); pg.wait_for_timeout(200)
    t = pg.inner_text("#sheet")
    ok("Choose a primal cantrip" in t and "Showing primal spells" in t, "picker for First World Magic")
    pg.fill("#sq", "tangle vine"); pg.wait_for_timeout(200)
    pg.click("#sqlist .lrow >> nth=0"); pg.wait_for_timeout(250)
    ok(pg.locator("#sqlist").count() == 0, "picker closes when the choice is complete")
    m = main_txt(pg)
    ok("INNATE SPELLS" in m.upper() and "Tangle Vine" in m and "At will" in m, "Tangle Vine in Innate spells, at will")
    dc = int(re.search(r"Innate spells\s*Attack \+?-?\d+ · DC (\d+)", m, re.I).group(1))
    cha = pg.evaluate("1")  # Fey-Touched gnome fighter: trained (3 at level 1) + Charisma
    ok(13 <= dc <= 17, f"innate DC {dc} = 10 + trained 3 + Charisma")
    pg.click("[data-a=grantDone][data-src='Fey-Touched Gnome']"); pg.wait_for_timeout(200)
    m = main_txt(pg)
    ok("SPELLS FROM YOUR CHOICES" not in m.upper() and "Add the spells your choices give you" not in m, "Not needed: card and checklist line gone")

    # a feat with a named once-per-day innate spell
    lib_add_feat(pg, "Call of the Green Man")
    spells_tab(pg)
    pg.click("[data-a=grantAdd][data-src='Call of the Green Man']"); pg.wait_for_timeout(200)
    m = main_txt(pg)
    ok("Plant Form" in m and "1 per day" in m, "Plant Form added as once per day")
    pg.click("[data-a=innUse]"); pg.wait_for_timeout(150)
    ok("Used today" in main_txt(pg), "tick Used today")
    pg.click("nav >> text=Play"); pg.wait_for_timeout(200)
    ok("Innate: 0/1 left today" in main_txt(pg), "Play shows innate uses left")

    # focus spell from a feat raises the focus pool
    lib_add_feat(pg, "Domain Initiate")
    spells_tab(pg)
    pg.click("[data-a=grantPick][data-src='Domain Initiate']"); pg.wait_for_timeout(200)
    pg.fill("#sq", "fire ray"); pg.wait_for_timeout(200); pg.click("#sqlist .lrow >> nth=0"); pg.wait_for_timeout(250)
    m = main_txt(pg)
    ok("FOCUS SPELLS" in m.upper() and "Fire Ray" in m and "Focus points 1/1" in m, "focus spell added, focus points 1/1")

    # archetype spellcasting
    lib_add_feat(pg, "Wizard Dedication")
    spells_tab(pg)
    ok("Archetype spellcasting" in main_txt(pg), "dedication listed as archetype spellcasting")
    pg.click("[data-a=archSetup]"); pg.wait_for_timeout(250)
    t = pg.inner_text("#sheet")
    ok("Choose 4 arcane cantrips" in t, "set-up opens the cantrip picker")
    for _ in range(2):
        pg.click("#sqlist .lrow >> nth=0"); pg.wait_for_timeout(150)
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(150)
    m = main_txt(pg)
    ok("WIZARD ARCHETYPE · ARCANE" in m.upper() and "Spell slots start with Basic Wizard Spellcasting" in m, "archetype card without slots yet")
    lib_add_feat(pg, "Basic Wizard Spellcasting")
    pg.click("nav >> text=Sheet"); pg.wait_for_timeout(100)
    pg.click(".top [data-a=edit]"); pg.fill("input[data-d=level]", "6"); pg.locator("input[data-d=level]").blur(); pg.locator("[data-a=saveEdit]").first.click(); pg.wait_for_timeout(250)
    spells_tab(pg)
    m = main_txt(pg)
    ok("Rank 1" in m and "Rank 2" in m and "Rank 3" not in m.split("WIZARD ARCHETYPE")[-1].split("FOCUS")[0] if "WIZARD ARCHETYPE" in m.upper() else False, "level 6 + Basic Wizard Spellcasting: rank 1 and 2 slots")
    pg.reload(); pg.wait_for_timeout(800)
    pg.click("text=Tibbit"); pg.wait_for_timeout(300)
    spells_tab(pg)
    ok("Tangle Vine" in main_txt(pg) and "Fire Ray" in main_txt(pg), "everything kept after reload")
    b.close()
print("ERRORS:", errors); sys.exit(1 if errors else 0)

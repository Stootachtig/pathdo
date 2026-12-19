"""Link a character imported from Pathbuilder to the rules library: the Sheet offers it, the review lists what matched
(exact, adjusted: runes and word order, a choice word merged into its feat, duplicates and your heritage removed, kept as
is), a match can be changed, the numbers that change are shown, and a linked copy is made while the original stays."""
import os, sys, json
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
F = lambda n, t="Class", l=1: {"name": n, "text": "", "type": t, "level": l}
I = lambda n, q=1, sec="gear", store="pack": {"id": "x" + str(abs(hash(n)) % 10**8), "name": n, "qty": q, "bulk": "", "sec": sec, "store": store, "note": "", "fav": False, "pin": False}
W = lambda n, die, dt, pot=0, agile=False: {"name": n, "cat": "martial", "attr": "str", "die": die, "striking": 0, "pot": pot, "dtype": dt, "dmgAttr": "str", "agile": agile, "traits": "", "extra": "", "dmgBonus": 0}
ch = {"v": 1, "id": "pbtest1", "name": "Brakka", "cls": "Exemplar", "level": 3, "ancestry": "Dwarf", "heritage": "Rock Dwarf", "background": "Warrior",
      "attrs": {"str": 1, "dex": 4, "con": 2, "int": 0, "wis": 1, "cha": 0}, "hp": 40,
      "prof": {"perception": 2, "fortitude": 2, "reflex": 1, "will": 2, "classDC": 1, "unarmored": 1, "light": 1, "medium": 1, "heavy": 0, "unarmed": 1, "simple": 1, "martial": 1, "advanced": 0, "skills": {"athletics": 1}},
      "feats": [F("Shield Block", "Awarded"), F("Canny Acumen (Perception)", "Awarded"), F("Rock Dwarf", "Heritage"), F("Energized Spark"), F("Fleet", "General", 3),
                F("Fleet", "General", 3), F("Darkvision", "Class feature", ""), F("Electricity", "Class feature", ""), F("Rock Dwarf", "Class feature", "")],
      "weapons": [W("+1 Earthbreaker", "d6", "bludgeoning", pot=1), W("Rapier", "d6", "piercing")],
      "armor": {"name": "Chain Mail", "cat": "medium", "ac": 4, "dexCap": 1, "pot": 0, "res": 0, "check": -2, "spd": -5, "str": 2},
      "shield": {"on": True, "name": "Steel Shield", "ac": 2, "hard": 5, "max": 20, "bt": 10, "hp": 18},
      "items": [I("Chain Mail", sec="aw", store="worn"), I("+1 Earthbreaker", sec="aw", store="held"), I("Rapier", sec="aw", store="held"), I("Steel Shield", sec="aw", store="held"),
                I("Clothing (Explorer's)"), I("Rations", 2), I("Moon Radish Soup")],
      "sections": [{"id": "aw", "name": "Armor & weapons"}, {"id": "gear", "name": "Gear"}], "money": {"pp": 0, "gp": 10, "sp": 0, "cp": 0}}
data = json.dumps({"format": "path-doer", "version": 1, "characters": [ch]})
with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); ctx.add_init_script(FAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(600)
    pg.click("[data-a=import]"); pg.fill("#pbText", data); pg.click("[data-a=doImport]"); pg.wait_for_timeout(300)
    pg.click("text=Brakka"); pg.wait_for_timeout(2500); pg.click("nav >> text=Sheet"); pg.wait_for_timeout(300)
    ok(pg.locator(".lkban").count() == 1 and "Imported from Pathbuilder?" in pg.inner_text(".main"), "the Sheet offers linking")
    pg.click(".lkban [data-a=lkHide]"); pg.wait_for_timeout(150)
    ok(pg.locator(".lkban").count() == 0, "'Not now' hides the offer")
    pg.click("[data-a=settings]"); pg.wait_for_timeout(150)
    ok("Link to the rules library" in pg.inner_text("#sheet"), "…and it stays in Settings")
    pg.click("#sheet [data-a=lkOpen]"); pg.wait_for_timeout(300)
    t = pg.inner_text("#sheet")
    ok("Link to the rules library" in t and "This version stays as it is" in t, "review opens")
    def row(name, n=0): return pg.locator(f"#sheet .lkrow:has(b:text-is(\"{name}\"))").nth(n)
    ok("Earthbreaker · +1 rune" in row("+1 Earthbreaker").inner_text(), "+1 Earthbreaker → Earthbreaker with its rune")
    ok("Canny Acumen" in row("Canny Acumen (Perception)").inner_text(), "Canny Acumen (Perception) → Canny Acumen")
    ok("choice for Energized Spark" in row("Electricity").inner_text(), "Electricity is the choice for Energized Spark")
    ok("already your heritage" in row("Rock Dwarf", 0).inner_text() and "already your heritage" in row("Rock Dwarf", 1).inner_text(), "heritage listed as a feat: removed (both)")
    ok("listed twice" in row("Fleet", 1).inner_text(), "Fleet listed twice: one removed")
    ok("kept as it is" in row("Darkvision").inner_text(), "Darkvision isn't matched to the spell: kept as is")
    ok("Explorer's Clothing" in row("Clothing (Explorer's)").inner_text() and "kept as it is" in row("Moon Radish Soup").inner_text(), "gear: word order fixed, unknown kept")
    ok(pg.locator("#sheet .lkrow:has(b:text-is('Chain Mail'))").count() == 1, "armor not listed again under Gear")
    ok("Rapier attack" in t and "NUMBERS THAT CHANGE" in t.upper(), "numbers that change: the Rapier gets finesse (Dex)")
    # change a match: keep Rations unlinked
    row("Rations").locator("[data-a=lkPick]").click(); pg.wait_for_timeout(150)
    ok("Match for Rations" in pg.inner_text("#sheet"), "Change opens a picker")
    pg.fill("#lkq", "ration"); pg.wait_for_timeout(200)
    ok(pg.locator("#sheet [data-a=lkSet][data-id]:not([data-id=''])").count() >= 1, "search lists library items")
    pg.click("#sheet [data-a=lkSet][data-id='']"); pg.wait_for_timeout(150)
    ok("kept as it is" in row("Rations").inner_text(), "Keep it as it is")
    pg.wait_for_timeout(2600); pg.screenshot(path=OUT + "/link_review.png")
    pg.click("#sheet [data-a=lkGo]"); pg.wait_for_timeout(300)
    ok("Linked copy made: Brakka (linked)" in pg.locator(".toast").last.inner_text(), "linked copy made")
    c = json.loads(pg.evaluate("()=>JSON.stringify(cur())"))
    names = [f["name"] for f in c["feats"]]
    ok(c["name"] == "Brakka (linked)" and c.get("linked") == 1, "the copy is open")
    ok("Energized Spark (Electricity)" in names and "Electricity" not in names and names.count("Fleet") == 1 and "Rock Dwarf" not in names, f"feats cleaned: {names}")
    ok(all(f.get("lib") for f in c["feats"] if f["name"] not in ("Darkvision",)), "matched feats are linked")
    eb = next(w for w in c["weapons"] if w["name"] == "+1 Earthbreaker"); rp = next(w for w in c["weapons"] if w["name"] == "Rapier")
    ok(eb.get("lib") and "Razing" in eb["traits"] and eb["pot"] == 1, "Earthbreaker linked, traits filled, +1 kept")
    ok(rp["attr"] == "fin", "Rapier is finesse now")
    ok(c["armor"].get("lib") and c["shield"].get("lib") and c["shield"]["hp"] == 18, "armor and shield linked, shield HP kept")
    it = {i["name"]: i for i in c["items"]}
    ok("Explorer's Clothing" in it and it["Explorer's Clothing"].get("lib") and not it["Rations"].get("lib") and not it["Moon Radish Soup"].get("lib"), "gear linked as chosen")
    ok(pg.locator(".lkban").count() == 0, "no linking offer on the linked copy")
    pg.click("[data-a=toList]:visible >> nth=0"); pg.wait_for_timeout(300)
    t = pg.inner_text("body")
    ok("Brakka (linked)" in t and t.count("Brakka") >= 2, "the original is still in the list")
    b.close()
print("\nERRORS:", errors)
sys.exit(1 if errors else 0)

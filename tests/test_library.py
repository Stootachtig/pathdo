import os
HERE=os.path.dirname(os.path.abspath(__file__))
APP_URL=os.environ.get("APP_URL","http://localhost:8765/index.html")
SERVER_URL=os.environ.get("SERVER_URL","http://localhost:8090/")
COMPOSE_DIR=os.environ.get("COMPOSE_DIR",".")
OUT=os.environ.get("OUT_DIR","/tmp")
LAUNCH={"executable_path":os.environ["CHROME"]} if os.environ.get("CHROME") else {}
import sys, json, time
from playwright.sync_api import sync_playwright
src = open(os.path.join(HERE,'test_app.py')).read()
FAKE = src.split('FAKE = r"""')[1].split('"""')[0]
PB = json.loads(src.split('PB = ')[1].split('\n\nerrors')[0].replace('True', 'true').replace('None', 'null')) if False else None
exec(src.split('PB = ')[0].split('FAKE = ')[0])  # imports only
ns = {}
exec('PB = ' + src.split('PB = ')[1].split('\nerrors')[0], ns)
PB = ns['PB']
URL = APP_URL
errors = []
def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: errors.append(m)

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); ctx.add_init_script(FAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(URL); pg.wait_for_timeout(500)
    pg.click("text=Try a sample character"); pg.wait_for_timeout(200)
    t0 = time.time(); pg.click("nav >> text=Rules")
    pg.wait_for_function("!document.querySelector('#libprog')", timeout=30000)
    print("library load ms:", int((time.time() - t0) * 1000))
    m = pg.inner_text(".main")
    ok("Quick rules" in m or "QUICK RULES" in m, "empty state shows quick rules")
    pg.click(".pick >> text=Flanking"); pg.wait_for_timeout(100)
    ok("opposite sides" in pg.inner_text("#sheet"), "flanking card opens")
    pg.click("#sheet [data-a=closeOv] >> nth=-1"); pg.wait_for_timeout(50)
    # search + typo
    for q in ["fireb", "firebal", "fierball"]:
        pg.fill("#rq", q); pg.wait_for_timeout(80)
        first = pg.locator(".lrow b").first.inner_text()
        ok(first == "Fireball", f"search '{q}' -> {first}")
    t0 = time.time(); pg.fill("#rq", "a"); pg.wait_for_timeout(10); print("1-letter search ms", int((time.time() - t0) * 1000))
    pg.fill("#rq", "fireball"); pg.wait_for_timeout(80)
    pg.click(".lrow >> nth=0"); pg.wait_for_timeout(100)
    card = pg.inner_text("#sheet")
    ok("Rank 3" in card and "500 feet" in card and "basic Reflex" in card and "6d6 fire" in card, "fireball card details")
    pg.click("[data-a=libAddSpell]"); pg.wait_for_timeout(100)
    ok(pg.locator("#sheet [data-a=castFromLib]").count() == 1, "spell added: card now offers Cast")
    pg.click("#sheet [data-a=closeOv] >> nth=-1")
    # heroism effect at rank 6
    pg.fill("#rq", "heroism"); pg.wait_for_timeout(80); pg.click(".lrow >> text=Heroism >> nth=0"); pg.wait_for_timeout(100)
    pg.click("[data-a=libRank][data-v='6']"); pg.wait_for_timeout(50)
    pg.click("[data-a=libFx]"); pg.wait_for_timeout(100)
    d = pg.locator(".def b").all_inner_texts()
    ok(d[4] == "+10" and d[1] == "+13", f"heroism rank 6 applied from library {d}")
    ok("Heroism" in pg.inner_text(".main"), "effect listed on play")
    # filters
    pg.click("nav >> text=Rules"); pg.wait_for_timeout(50)
    pg.fill("#rq", ""); pg.click("[data-a=lk][data-v=spell]"); pg.click("[data-a=lf][data-f=trad][data-v=divine]"); pg.wait_for_timeout(80)
    chips = set(pg.locator(".lrow .chip").all_inner_texts()); ok(chips == {"Spell"}, f"spell filter {chips}")
    pg.fill("#rq", "fireball"); pg.wait_for_timeout(80)
    ok("Fireball" not in [x for x in pg.locator(".lrow b").all_inner_texts()], "divine filter excludes Fireball")
    pg.click("[data-a=lk][data-v=all]"); pg.wait_for_timeout(50)
    # item into gear
    pg.fill("#rq", "healing potion minor"); pg.wait_for_timeout(80); pg.click(".lrow >> nth=0"); pg.wait_for_timeout(100)
    ok("Healing Potion (Minor)" in pg.inner_text("#sheet"), "potion card")
    pg.click("[data-a=libAddItem]"); pg.wait_for_timeout(100)
    ok(pg.input_value("#itName") == "Healing Potion (Minor)" and pg.input_value("#itBulk") == "L", "item form prefilled")
    pg.click("[data-a=itemSave]"); pg.wait_for_timeout(100)
    # feat
    pg.fill("#rq", "toughness"); pg.wait_for_timeout(80); pg.click(".lrow >> text=Toughness >> nth=0"); pg.wait_for_timeout(100)
    ok("In your feats" in pg.inner_text("#sheet"), "sample already has Toughness (match by name)")
    pg.click("#sheet [data-a=closeOv] >> nth=-1")
    pg.fill("#rq", "intimidating glare"); pg.wait_for_timeout(80); pg.click(".lrow >> nth=0"); pg.wait_for_timeout(100)
    pg.click("[data-a=libAddFeat]"); pg.wait_for_timeout(100); pg.click("[data-a=libFav]"); pg.wait_for_timeout(50)
    pg.click("#sheet [data-a=closeOv] >> nth=-1")
    # condition from library
    pg.fill("#rq", "frightened"); pg.wait_for_timeout(80); pg.click(".lrow >> nth=0"); pg.wait_for_timeout(100)
    pg.click("#sheet [data-a=applyCond]"); pg.wait_for_timeout(100)
    # empty state favourites + recent
    pg.fill("#rq", ""); pg.wait_for_timeout(80)
    m = pg.inner_text(".main").lower()
    ok("favourites" in m and "intimidating glare" in m and "recently looked up" in m, "favourites and recent in empty state")
    # sheet: gear, feats, spells
    pg.click("nav >> text=Sheet"); pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(50)
    ok("Healing Potion (Minor)" in pg.inner_text(".main"), "potion in gear")
    pg.click("[data-a=stab][data-v=feats]"); pg.wait_for_timeout(50)
    m = pg.inner_text(".main"); ok("Intimidating Glare" in m and "Demoralize" in m, "feat with library text")
    pg.click("[data-a=stab][data-v=spells]"); pg.wait_for_timeout(50)
    m = pg.inner_text(".main"); ok("Fireball" in m and "roaring blast" in m, "spell list shows library text")
    pg.click("nav >> text=Play"); pg.wait_for_timeout(50)
    ok("Frightened 1" in pg.inner_text(".main"), "condition applied from library")
    # about
    pg.click("nav >> text=Rules"); pg.click("[data-a=libAbout]"); pg.wait_for_timeout(100)
    ok("ORC Notice" in pg.inner_text("#sheet") and "Player Core" in pg.inner_text("#sheet"), "about shows ORC notice + sources")
    pg.click("#sheet [data-a=closeOv] >> nth=-1")
    pg.fill("#rq", "dragon"); pg.wait_for_timeout(100)
    pg.screenshot(path=OUT+"/lib_phone.png")
    # pathbuilder enrichment
    pg.click(".top [data-a=toList]"); pg.click("[data-a=import]"); pg.fill("#pbText", json.dumps(PB)); pg.click("[data-a=doImport]"); pg.wait_for_timeout(100)
    pg.click("nav >> text=Sheet"); pg.click("[data-a=stab][data-v=feats]"); pg.wait_for_timeout(100)
    ok("Nimble Dodge" in pg.inner_text(".main") and "+2 circumstance bonus" in pg.inner_text(".main"), "imported feat gets library text")
    # wide
    pg.set_viewport_size({"width": 1366, "height": 900}); pg.click(".side >> text=Sera Vahn"); pg.wait_for_timeout(200)
    pg.fill(".rules-side #rq", "grapple"); pg.wait_for_timeout(100)
    ok("Grapple" in pg.inner_text(".rules-side"), "laptop side panel search")
    pg.click(".rules-side .lrow >> nth=0"); pg.wait_for_timeout(100)
    pg.screenshot(path=OUT+"/lib_wide.png")
    # viewer fallback
    ctx2 = b.new_context(viewport={"width": 390, "height": 844})
    ctx2.add_init_script(FAKE.replace("n==='user'?{id:async()=>'u123'}", "n==='user'?{id:async()=>'u9',can:async()=>false}"))
    pg2 = ctx2.new_page(); pg2.goto(URL); pg2.wait_for_timeout(500)
    ok("not save online" in pg2.inner_text("#app"), "viewer: device-only mode")
    pg2.click("text=Try a sample character"); pg2.wait_for_timeout(100); pg2.reload(); pg2.wait_for_timeout(500)
    ok("Sera Vahn" in pg2.inner_text("#app"), "viewer: character kept on device")
    ctx3 = b.new_context(viewport={"width": 390, "height": 844})
    ctx3.add_init_script(FAKE.replace("set:async d=>{", "set:async d=>{throw {code:'invalid_argument'};"))
    pg3 = ctx3.new_page(); pg3.goto(URL); pg3.wait_for_timeout(500)
    pg3.click("text=Try a sample character"); pg3.wait_for_timeout(300)
    pg3.click(".top [data-a=toList]"); pg3.wait_for_timeout(100)
    ok("not save online" in pg3.inner_text("#app") and "Sera Vahn" in pg3.inner_text("#app"), "refused write -> device mode, nothing lost")
    b.close()
print("ERRORS:", errors); sys.exit(1 if errors else 0)

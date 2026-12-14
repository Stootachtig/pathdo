import os
HERE=os.path.dirname(os.path.abspath(__file__))
APP_URL=os.environ.get("APP_URL","http://localhost:8765/index.html")
SERVER_URL=os.environ.get("SERVER_URL","http://localhost:8090/")
COMPOSE_DIR=os.environ.get("COMPOSE_DIR",".")
OUT=os.environ.get("OUT_DIR","/tmp")
LAUNCH={"executable_path":os.environ["CHROME"]} if os.environ.get("CHROME") else {}
import sys
from playwright.sync_api import sync_playwright
src=open(os.path.join(HERE,'test_app.py')).read()
FAKE=src.split('FAKE = r"""')[1].split('"""')[0]
errors=[]
def ok(c,m):
    print(("PASS " if c else "FAIL ")+m)
    if not c: errors.append(m)
with sync_playwright() as p:
    b=p.chromium.launch(**LAUNCH)
    ctx=b.new_context(viewport={"width":390,"height":844},device_scale_factor=2); ctx.add_init_script(FAKE)
    pg=ctx.new_page(); pg.on("pageerror",lambda e:errors.append("JS: "+str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(400)
    pg.click("text=Try a sample character"); pg.wait_for_timeout(100)
    D=lambda: pg.locator(".def b").all_inner_texts()
    A=lambda: pg.locator(".atk b").all_inner_texts()
    # shield
    ok(pg.locator("[data-a=raise]").first.inner_text()=="Raise to block","raise-to-block shown")
    pg.fill("#amt","8"); pg.click("[data-a=shHit]"); pg.wait_for_timeout(50)
    ok("17" in pg.inner_text(".shbox"),"hit shield 8 -> 17")
    pg.click("[data-a=raise] >> nth=0"); pg.wait_for_timeout(50)
    ok("each takes 3" in pg.inner_text("[data-a=block]"),"block button when raised")
    pg.fill("#amt","20"); pg.click("[data-a=block]"); pg.wait_for_timeout(50)
    ok("Broken" in pg.inner_text(".shbox") and pg.inner_text(".hpnum")=="58","block 20: shield 2 broken, hp 58")
    ok(D()[0]=="24","broken shield gives no AC")
    pg.click("[data-a=shRepair]"); pg.click("[data-a=shFull]"); pg.wait_for_timeout(50)
    ok("20" in pg.inner_text(".shbox"),"repaired")
    pg.click("text=Shield raised"); pg.wait_for_timeout(50); ok(D()[0]=="24","shield lowered")
    # favourites default chips
    favs=pg.locator(".fav").all_inner_texts(); ok(favs==["Frightened","Off-guard","Prone"],f"default favs {favs}")
    pg.click(".fav >> text=Off-guard"); pg.wait_for_timeout(50)
    ok(D()[0]=="22","off-guard via favourite: AC 22")
    pg.click("[data-a=crm]"); pg.wait_for_timeout(50)
    # anthem +2
    pg.click("[data-a=addEff]"); pg.click("[data-a=effLv][data-key=courageous-anthem][data-v='2']"); pg.wait_for_timeout(50)
    pg.click("[data-a=starPreset][data-key=courageous-anthem]"); pg.wait_for_timeout(50)
    pg.click("[data-a=addPreset][data-key=courageous-anthem]"); pg.wait_for_timeout(50)
    ok(A()[:3]==["+16","+11","+6"],f"anthem +2 attacks {A()[:3]}")
    ok("2d8+6 slashing" in pg.inner_text(".main"),"anthem +2 damage")
    ok("Courageous Anthem +2" in pg.locator(".fav").all_inner_texts(),"anthem favourite chip")
    # heroism + frightened
    pg.click("[data-a=addEff]"); pg.click("[data-a=addPreset][data-key=heroism]"); pg.wait_for_timeout(50)
    ok(D()[4]=="+9" and A()[0]=="+16","heroism: perc +9, attack still +16 (no stacking)")
    pg.click(".fav >> text=Frightened"); pg.wait_for_timeout(50)
    d=D(); ok(d[4]=="+8" and d[0]=="23",f"heroism + frightened: {d}")
    # custom
    pg.click("[data-a=addEff]"); pg.click("text=+ Make your own effect")
    pg.fill("#ceName","Inspire Defense"); pg.select_option("#ceType","c"); pg.check("[data-ce=ac]"); pg.select_option("#ceDur","2")
    pg.click("[data-a=addCustom]"); pg.wait_for_timeout(50)
    ok(D()[0]=="24","custom +1 circumstance AC (frightened -1): 24")
    ok("Inspire Defense" in pg.locator(".fav").all_inner_texts(),"custom saved as favourite")
    pg.screenshot(path=OUT+"/effects.png",full_page=True)
    # next turn: anthem (1 round) gone, custom 2->1, frightened gone
    pg.click("text=Next turn"); pg.wait_for_timeout(50)
    m=pg.inner_text(".main")
    effs=pg.locator(".eff").all_inner_texts()
    ok(len(effs)==2 and "1 round left" in effs[1] and "Heroism" in effs[0],f"after next turn effects {effs}")
    pg.click("text=End fight"); pg.wait_for_timeout(50)
    ok(pg.locator(".eff").count()==0,"end fight clears effects")
    # persistence
    pg.wait_for_timeout(700); pg.reload(); pg.wait_for_timeout(400); print(pg.inner_text("#app")[:300]); pg.click("text=Sera Vahn"); pg.wait_for_timeout(50)
    ok(len(pg.locator(".fav").all_inner_texts())==5,"favourites persisted")
    # skills sheet blue with heroism
    pg.click("[data-a=addEff]"); pg.click("[data-a=addPreset][data-key=heroism]"); pg.click("nav >> text=Sheet"); pg.wait_for_timeout(50)
    ok("+14" in pg.inner_text(".main"),"heroism raises Athletics to +14")
    b.close()
print("ERRORS:",errors); sys.exit(1 if errors else 0)

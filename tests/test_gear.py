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
def pick_store(pg,label):
    # set the storage spot by its label (inside the item window's "More settings")
    pg.locator("#itStore").evaluate("(e,l)=>{const o=[...e.options].find(o=>o.text===l);e.value=o.value}", label)
def ok(c,m):
    print(("PASS " if c else "FAIL ")+m)
    if not c: errors.append(m)
with sync_playwright() as p:
    b=p.chromium.launch(**LAUNCH)
    ctx=b.new_context(viewport={"width":390,"height":844},device_scale_factor=2); ctx.add_init_script(FAKE)
    pg=ctx.new_page(); pg.on("pageerror",lambda e:errors.append("JS: "+str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(400)
    pg.click("text=Try a sample character"); pg.wait_for_timeout(100)
    # play: favourite gear folded by default
    ok(pg.locator("[data-a=gearFold]").get_attribute("aria-expanded")=="false","play fav gear closed by default")
    ok("2× Minor healing potion" in pg.inner_text("[data-a=gearFold]"),"closed header previews favourites")
    pg.click("[data-a=gearFold]"); pg.wait_for_timeout(50)
    pg.click("[data-a=itUse]"); pg.wait_for_timeout(50)
    ok("1 left" in pg.inner_text(".main"),"use potion -> 1 left")
    # gear tab
    pg.click("nav >> text=Sheet"); pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(50)
    heads=pg.locator(".sechead b").all_inner_texts(); ok(heads==["Combat","Healing","Adventuring gear"],f"sections {heads}")
    ok("favourite gear" in pg.inner_text(".main").lower(),"favourite strip in gear tab")
    ok("6 / 9 before" in pg.inner_text(".main"),"bulk 6/9 (backpack ignores 2)")
    # new item into new section, stored in a new bag of holding
    pg.click("[data-a=storeD] summary" if False else "#storeD summary"); pg.click("[data-a=storeNew]"); pg.click("[data-a=storeTpl][data-t=holding1]"); pg.wait_for_timeout(50)
    ok(pg.input_value("#stName")=="Bag of holding (type I)","bag template fills name")
    pg.click("[data-a=storeSave]"); pg.wait_for_timeout(50)
    ok("7 / 9 before" in pg.inner_text(".main"),"bag adds its own 1 Bulk")
    pg.click("[data-a=itemNew] >> nth=-1"); pg.wait_for_timeout(150)
    ok("Add to" in pg.inner_text("#sheet") and pg.locator("#iq").count() == 1, "Add opens the library item picker")
    pg.click("[data-a=itemCustom]"); pg.wait_for_timeout(100); pg.fill("#itName","Anvil"); pg.fill("#itQty","1"); pg.fill("#itBulk","5"); pg.fill("#itNewSec","Loot")
    pick_store(pg,"Bag of holding (type I)"); pg.check("#itFav"); pg.click("[data-a=itemSave]"); pg.wait_for_timeout(50)
    heads=pg.locator(".sechead b").all_inner_texts(); ok(heads[-1]=="Loot","new section from item form")
    ok("7 / 9 before" in pg.inner_text(".main"),"anvil in bag of holding doesn't count")
    ok("Bag of holding (type I) · 5 Bulk" in pg.inner_text(".main"),"store shown under item")
    pins=pg.locator("[data-a=itPin][aria-pressed=true]").count(); ok(pins==1,f"favourite does not pin ({pins} pinned)")
    pg.click(".irow:has-text('Anvil') [data-a=itPin]"); pg.wait_for_timeout(50)
    ok(pg.locator("[data-a=itPin][aria-pressed=true]").count()==2,"pin button pins")
    # move anvil to Worn -> encumbered
    pg.wait_for_timeout(2600); pg.click(".irow >> text=Anvil >> nth=-1"); print("OV:",pg.inner_text("#sheet")[:60]); pick_store(pg,"Worn"); pg.click("[data-a=itemSave]"); pg.wait_for_timeout(50)
    ok("12 / 9 before" in pg.inner_text(".main"),"anvil worn -> 12 Bulk")
    pg.click("nav >> text=Play"); pg.wait_for_timeout(50)
    ok("Encumbered" in pg.inner_text(".main"),"auto encumbered")
    ok("1× Anvil" in pg.inner_text("[data-a=gearFold]"),"pinned anvil on play screen")
    hdr=pg.locator("[data-a=gearFold] .lab").bounding_box(); ok(hdr["height"]<24,f"header label one line ({hdr['height']})")
    ok(pg.locator("[data-a=gearFold]").get_attribute("aria-expanded")=="true","play gear fold remembered open")
    # fold a section, delete section moves items
    pg.click("nav >> text=Sheet"); pg.wait_for_timeout(50)
    pg.click(".sechead >> text=Combat"); pg.wait_for_timeout(50)
    ok(pg.locator(".sechead").first.get_attribute("aria-expanded")=="false","fold section")
    pg.click("[data-a=secEdit] >> nth=-1"); pg.select_option("#secMoveTo",label="Healing"); pg.click("[data-a=secDel]"); pg.wait_for_timeout(50)
    heads=pg.locator(".sechead b").all_inner_texts(); ok("Loot" not in heads and "Anvil" in pg.inner_text(".main"),f"section deleted, item moved {heads}")
    pg.screenshot(path=OUT+"/gear.png",full_page=True)
    pg.wait_for_timeout(700); pg.reload(); pg.wait_for_timeout(500); print("APP:",pg.inner_text("#app")[:200].replace("\n"," | ")); pg.click("text=Sera Vahn"); pg.click("nav >> text=Sheet"); pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(50)
    ok(pg.locator(".sechead").first.get_attribute("aria-expanded")=="false","fold persisted")
    # old-format character migrates
    pg.evaluate("""()=>{const db=JSON.parse(localStorage.getItem('fakedb'));db['cold']={v:1,id:'cold',name:'Old Timer',level:1,attrs:{str:0,dex:0,con:0,int:0,wis:0,cha:0},items:[{name:'Torch',qty:2,bulk:'L',state:'held'},{name:'Tent',qty:1,bulk:'1',state:'stowed'}],conds:[],combat:{round:1,used:[]}};localStorage.setItem('fakedb',JSON.stringify(db))}""")
    pg.reload(); pg.wait_for_timeout(500); pg.click("text=Old Timer"); pg.click("nav >> text=Sheet"); pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(50)
    m=pg.inner_text(".main"); ok("Torch" in m and "Tent" in m and "Gear" in m,"old items migrate into a section")
    b.close()
print("ERRORS:",errors); sys.exit(1 if errors else 0)

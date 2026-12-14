import os
HERE=os.path.dirname(os.path.abspath(__file__))
APP_URL=os.environ.get("APP_URL","http://localhost:8765/index.html")
SERVER_URL=os.environ.get("SERVER_URL","http://localhost:8090/")
COMPOSE_DIR=os.environ.get("COMPOSE_DIR",".")
OUT=os.environ.get("OUT_DIR","/tmp")
LAUNCH={"executable_path":os.environ["CHROME"]} if os.environ.get("CHROME") else {}
import json, sys
from playwright.sync_api import sync_playwright

APP = APP_URL
FAKE = r"""
(()=>{
 const K='fakedb';const load=()=>JSON.parse(localStorage.getItem(K)||'{}');const store=()=>localStorage.setItem(K,JSON.stringify(db));
 let db=load();const subs=[];
 const snapOf=(id,d)=>({id,exists:!!d,data:()=>d&&JSON.parse(JSON.stringify(d)),metadata:{fromCache:false,hasPendingWrites:false}});
 const emit=(changes)=>subs.forEach(cb=>cb({docs:Object.keys(db).map(k=>snapOf(k,db[k])),docChanges:()=>changes,metadata:{fromCache:false}}));
 const col={doc:id=>({id,set:async d=>{const t=db[id]?'modified':'added';db[id]=JSON.parse(JSON.stringify(d));store();window.__writes=(window.__writes||0)+1;emit([{type:t,doc:snapOf(id,db[id])}])},delete:async()=>{const old=db[id];delete db[id];store();emit([{type:'removed',doc:snapOf(id,old)}])}}),
  onSnapshot:(cb)=>{subs.push(cb);setTimeout(()=>cb({docs:[],docChanges:()=>Object.keys(db).map(k=>({type:'added',doc:snapOf(k,db[k])})),metadata:{fromCache:false}}),50);return ()=>{}}};
 window.claude={use:async n=>n==='db'?{collection:p=>{window.__path=p;return col}}:n==='user'?{id:async()=>'u123'}:null};
})();
"""

PB = {"success": True, "build": {"name": "Tobble Quickfoot", "class": "Rogue", "level": 3, "ancestry": "Goblin", "heritage": "Unbreakable Goblin", "background": "Criminal", "keyability": "dex",
 "abilities": {"str": 10, "dex": 18, "con": 14, "int": 12, "wis": 10, "cha": 12},
 "attributes": {"ancestryhp": 10, "classhp": 8, "bonushp": 0, "bonushpPerLevel": 0, "speed": 25, "speedBonus": 0},
 "proficiencies": {"classDC": 2, "perception": 4, "fortitude": 2, "reflex": 4, "will": 4, "heavy": 0, "medium": 0, "light": 2, "unarmored": 2, "advanced": 0, "martial": 0, "simple": 2, "unarmed": 2, "acrobatics": 2, "stealth": 4, "thievery": 2, "deception": 2},
 "lores": [["Underworld", 2]], "feats": [["Nimble Dodge", None, "Class Feat", 1], ["Burn It!", None, "Ancestry Feat", 1]], "specials": ["Sneak Attack", "Surprise Attack"],
 "languages": ["Common", "Goblin"], "money": {"cp": 5, "sp": 3, "gp": 12, "pp": 0},
 "armor": [{"name": "Leather Armor", "qty": 1, "prof": "light", "pot": 0, "res": "", "display": "Leather Armor", "worn": True}],
 "acTotal": {"acProfBonus": 5, "acAbilityBonus": 4, "acItemBonus": 1, "acTotal": 20, "shieldBonus": None},
 "weapons": [{"name": "Rapier", "qty": 1, "prof": "martial", "die": "d6", "pot": 0, "str": "", "display": "Rapier", "damageType": "P", "attack": 9, "damageBonus": 0},
             {"name": "Shortbow", "qty": 1, "prof": "martial", "die": "d6", "pot": 0, "str": "", "display": "Shortbow", "damageType": "P", "attack": 9, "damageBonus": 0}],
 "equipment": [["Thieves' Toolkit", 1, "Invested"], ["Rope", 1]], "spellCasters": [], "focusPoints": 0}}

errors = []
def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: errors.append(msg)

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    ctx.add_init_script(FAKE)
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.on("console", lambda m: m.type == "error" and "404" not in m.text and errors.append("console: " + m.text))
    pg.goto(APP); pg.wait_for_timeout(400)
    ok("Saved online" in pg.inner_text("#app"), "synced mode with fake db")
    pg.click("text=Try a sample character"); pg.wait_for_timeout(200)
    t = pg.inner_text("#app")
    ok("Sera Vahn" in t and "Speed 20 ft" in t, "sample opens, speed 20")
    defs = pg.locator(".def b").all_inner_texts()
    ok(defs == ["24", "+11", "+7", "+10", "+8"], f"defenses {defs}")
    ok("73" in pg.inner_text(".hpnum + span") or "/ 73" in t, "max HP 73")
    atk = pg.locator(".atk b").all_inner_texts()
    ok(atk[:6] == ["+14", "+9", "+4", "+9", "+4", "−1"], f"strikes {atk}")
    ok("2d8+4 slashing" in t and "1d6+4 piercing" in t, "damage text")
    # frightened
    pg.click("[data-a=addCond]"); pg.fill("#ovq", "fri"); pg.click("#ovlist >> text=Frightened"); pg.wait_for_timeout(100)
    defs = pg.locator(".def b").all_inner_texts()
    ok(defs == ["23", "+10", "+6", "+9", "+7"], f"frightened defenses {defs}")
    ok(pg.locator(".atk b").first.inner_text() == "+13", "frightened attack")
    # damage
    pg.fill("#amt", "5"); pg.click("button.dmg"); pg.wait_for_timeout(50)
    ok(pg.inner_text(".hpnum") == "68", "damage 5 -> 68")
    pg.click("text=Raise Shield"); pg.wait_for_timeout(50)
    ok(pg.locator(".def b").first.inner_text() == "25", "raised shield AC 25 with frightened")
    pg.fill("#amt", "8"); pg.click("[data-a=block]"); pg.wait_for_timeout(50)
    ok(pg.inner_text(".hpnum") == "65", "block: hp 65")
    ok("17" in pg.inner_text(".shbox"), "block: shield 17")
    ok(pg.locator("[data-a=reaction]").get_attribute("aria-pressed") == "true", "reaction used by block")
    pg.click("[data-a=act][data-i='0']"); pg.wait_for_timeout(50)
    pg.screenshot(path=OUT+"/play.png", full_page=False)
    pg.click("text=Next turn"); pg.wait_for_timeout(50)
    ok("Round 2" in pg.inner_text("#app") and "Frightened" not in " ".join(pg.locator(".cond").all_inner_texts()), "next turn: round 2, frightened gone")
    ok(pg.locator(".def b").first.inner_text() == "24", "shield lowered next turn")
    # down to 0
    pg.fill("#amt", "100"); pg.click("button.dmg"); pg.wait_for_timeout(50)
    m = pg.inner_text(".main")
    ok("Dying 1" in m, "dying at 0 hp")
    pg.fill("#amt", "10"); pg.click("button.heal"); pg.wait_for_timeout(50)
    m = pg.inner_text(".main")
    ok("Dying" not in m and "Wounded 1" in m and pg.inner_text(".hpnum") == "10", "healed: wounded 1")
    # sheet
    pg.click("nav >> text=Sheet"); pg.wait_for_timeout(50)
    s = pg.inner_text(".main")
    ok("Athletics" in s and "+13" in s and "Warfare Lore" in s, "skills shown")
    pg.click("[data-a=stab][data-v=gear]"); pg.wait_for_timeout(50)
    ok("6 / 9 before" in pg.inner_text(".main"), "bulk 6 of 9")
    pg.click("[data-a=stab][data-v=feats]"); pg.wait_for_timeout(50)
    pg.click("text=+ Add feat or feature"); pg.fill("#nfName", "Shield Warden"); pg.click("[data-a=addFeat]"); pg.wait_for_timeout(50)
    ok("Shield Warden" in pg.inner_text(".main"), "feat added")
    pg.click("[data-a=stab][data-v=notes]"); pg.fill("textarea[data-f=notes]", "Test note"); pg.wait_for_timeout(700)
    # edit -> remove shield
    pg.click(".top >> text=Edit"); pg.wait_for_timeout(50)
    pg.uncheck("input[data-d='shield.on']"); pg.wait_for_timeout(50)
    pg.locator("[data-a=saveEdit]").first.click(); pg.wait_for_timeout(100)
    pg.click("nav >> text=Play"); pg.wait_for_timeout(50)
    ok(pg.locator(".shbox").count() == 0 and "Raise Shield" not in pg.inner_text(".main"), "no shield -> shield hidden")
    pg.wait_for_timeout(700)
    # reload: data persisted in fake db
    pg.reload(); pg.wait_for_timeout(400)
    ok("Sera Vahn" in pg.inner_text("#app"), "persisted after reload")
    pg.click("text=Sera Vahn"); pg.wait_for_timeout(50)
    ok(pg.inner_text(".hpnum") == "10", "hp persisted")
    pg.click("nav >> text=Sheet"); pg.click("[data-a=stab][data-v=notes]"); pg.wait_for_timeout(50)
    ok(pg.input_value("textarea[data-f=notes]") == "Test note", "notes persisted")
    ok(pg.evaluate("window.__path") == "data/users/u123", "private user path")
    # import
    pg.click(".top [data-a=toList]"); pg.wait_for_timeout(50)
    pg.click("[data-a=import]"); pg.fill("#pbText", json.dumps(PB)); pg.click("[data-a=doImport]"); pg.wait_for_timeout(100)
    t = pg.inner_text(".main")
    ok("Tobble Quickfoot" in t, "imported")
    defs = pg.locator(".def b").all_inner_texts()
    # AC 10+4(dex, cap 4)+5(trained lvl3)+1 = 20; Fort trained 5+2=7; Ref expert 7+4=11; Will expert 7+0=7; Per expert 7+0=7
    ok(defs == ["20", "+7", "+11", "+7", "+7"], f"imported defenses {defs}")
    atk = pg.locator(".atk b").all_inner_texts()
    ok(atk[0] == "+9" and atk[3] == "+9", f"imported strikes {atk}")
    ok("1d6 piercing" in t, "shortbow no str to damage")
    ok(pg.locator(".shbox").count() == 0, "imported rogue: no shield box")
    pg.click("nav >> text=Sheet"); pg.wait_for_timeout(50)
    s = pg.inner_text(".main")
    ok("Stealth" in s and "+11" in s and "Underworld Lore" in s, "imported skills")
    # rules tab
    pg.click("nav >> text=Rules"); pg.wait_for_selector(".lrow, .pick", timeout=20000); pg.wait_for_timeout(1500); pg.fill("#rq", "off"); pg.wait_for_timeout(100)
    ok("off-guard" in pg.inner_text(".main").lower(), "rules search")
    # wide layout
    pg.set_viewport_size({"width": 1366, "height": 900}); pg.click(".side >> text=Sera Vahn"); pg.wait_for_timeout(100)
    ok(pg.locator(".rules-side").is_visible() and pg.locator(".side").is_visible(), "wide: 3 columns")
    pg.screenshot(path=OUT+"/wide.png")
    # local mode (no claude)
    ctx2 = b.new_context(viewport={"width": 390, "height": 844})
    pg2 = ctx2.new_page(); pg2.on("pageerror", lambda e: errors.append("JS2: " + str(e)))
    pg2.goto(APP); pg2.wait_for_timeout(300)
    ok("this device only" in pg2.inner_text("#app"), "local fallback")
    b.close()

print("ERRORS:", errors)
sys.exit(1 if errors else 0)

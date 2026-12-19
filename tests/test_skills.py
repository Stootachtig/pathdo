"""Sheet › Skills: tap a skill to see its actions (from the Player Core list, grouped, with "Trained" marks and your
own skill feats), pin one to Play; the pinned action shows the skill it came from and your bonus."""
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
def main(pg): return pg.inner_text(".main")
def toast(pg):
    pg.wait_for_timeout(120); t = pg.locator(".toast")
    return t.last.inner_text() if t.count() else ""
def skills(pg):
    pg.click("nav >> text=Sheet"); pg.click("[data-a=stab][data-v=skills]"); pg.wait_for_timeout(200)
def panel(pg): return pg.inner_text(".skp") if pg.locator(".skp").count() else ""
def pinned(pg): return pg.inner_text("section:has(> [data-a=actFold])")
with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); ctx.add_init_script(FAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(600); pg.click("text=Try a sample character"); pg.wait_for_timeout(400)
    # a trained Athletics with Titan Wrestler, trained Medicine with Battle Medicine, untrained Thievery
    pg.evaluate("""()=>{const c=cur();c.prof.skills.athletics=2;c.prof.skills.medicine=1;c.prof.skills.thievery=0;c.prof.skills.religion=1;
      c.feats.push({name:'Titan Wrestler',text:'',type:'Skill',level:2},{name:'Battle Medicine',text:'',type:'Skill',level:1});save(c);render(true)}""")
    skills(pg)
    ok("Tap a skill for its actions" in main(pg) and pg.locator(".skbtn[data-v=perception]").count() == 1, "hint shown; Perception is in the list")
    pg.click(".skbtn[data-v=athletics]"); pg.wait_for_timeout(1500)
    t = panel(pg)
    ok(pg.get_attribute(".skbtn[data-v=athletics]", "aria-expanded") == "true", "Athletics opens")
    ok("FROM YOUR FEATS" in t.upper() and "Titan Wrestler" in t and pg.locator(".skp .ska:has-text('Titan Wrestler') [data-a=skPin]").count() == 0, "your skill feat listed; it's no action, so no pin")
    ok(all(x in t for x in ["IN COMBAT", "MOVING AROUND"]) or all(x in t.upper() for x in ["IN COMBAT", "MOVING AROUND"]), "grouped: In combat, Moving around")
    ok(all(x in t for x in ["Trip", "Grapple", "Shove", "Disarm", "Climb", "High Jump"]) and "Trained" in t and "Needs Trained" not in t, "Athletics actions; Disarm marked Trained")
    ok(re.search(r"Trip\s*◆", t) is not None and re.search(r"High Jump\s*◆◆", t) is not None, "action costs shown")
    pg.click(".skp .ska:has-text('Trip') [data-a=skPin]"); tt = toast(pg)
    ok(re.search(r"Pinned to Play: Trip · Athletics [+]\d", tt) is not None, f"pinning Trip: {tt!r}")
    ok(pg.get_attribute(".skp .ska:has-text('Trip') [data-a=skPin]", "aria-pressed") == "true", "Trip shows as pinned")
    # only one skill open at a time; untrained skills dim their trained-only actions
    pg.click(".skbtn[data-v=thievery]"); pg.wait_for_timeout(200)
    t = panel(pg)
    ok(pg.locator(".skp").count() == 1 and "Pick a Lock" in t and "Needs Trained" in t and pg.locator(".skp .ska.dim").count() >= 2, "Thievery (untrained): Pick a Lock greyed, 'Needs Trained'")
    ok(pg.locator(".skp .ska.dim:has-text('Pick a Lock') [data-a=skPin]").count() == 1, "…but it can still be pinned")
    # Medicine: an action from your feats, and Treat Wounds goes to Out of combat
    pg.click(".skbtn[data-v=medicine]"); pg.wait_for_timeout(200)
    ok(pg.locator(".skp .ska:has-text('Battle Medicine') [data-a=skPin]").count() == 1, "Battle Medicine (an action feat) can be pinned")
    pg.click(".skp .ska:has-text('Treat Wounds') [data-a=skPin]"); tt = toast(pg)
    ok("Treat Wounds" in tt and "Out of combat" in tt, f"Treat Wounds pinned to Out of combat: {tt!r}")
    # Recall Knowledge remembers its skill
    pg.click(".skbtn[data-v=religion]"); pg.wait_for_timeout(200)
    pg.click(".skp .ska:has-text('Recall Knowledge') [data-a=skPin]"); pg.wait_for_timeout(100)
    pg.click(".skbtn[data-v=perception]"); pg.wait_for_timeout(200)
    ok("Seek" in panel(pg) and "Sense Motive" in panel(pg), "Perception: Seek and Sense Motive")
    pg.click(".skp .ska:has-text('Seek') [data-a=skPin]"); pg.wait_for_timeout(100)
    pg.click(".skbtn[data-v=perception]"); pg.wait_for_timeout(100)
    ok(pg.locator(".skp").count() == 0, "tapping the open skill closes it")
    pg.click("nav >> text=Play"); pg.wait_for_timeout(300)
    t = pinned(pg)
    ok(re.search(r"Trip.*Athletics [+]\d", t, re.S) and re.search(r"Recall Knowledge.*Religion [+−-]?\d", t, re.S) and re.search(r"Seek.*Perception [+]\d", t, re.S), "Play: each pinned action shows its skill and bonus")
    ok("Treat Wounds" in t.upper().split("OUT OF COMBAT")[-1].title() or "TREAT WOUNDS" in t.upper().split("OUT OF COMBAT")[-1], "Treat Wounds under Out of combat on Play")
    pg.wait_for_timeout(2600)
    skills(pg); pg.click(".skbtn[data-v=athletics]"); pg.wait_for_timeout(300)
    pg.locator(".skbtn[data-v=athletics]").evaluate("e=>e.scrollIntoView({block:'start'})"); pg.evaluate("window.scrollBy(0,-70)"); pg.wait_for_timeout(200)
    pg.screenshot(path=OUT + "/skills_actions.png")
    # unpin from the skills list
    pg.click(".skp .ska:has-text('Trip') [data-a=skPin]"); tt = toast(pg)
    ok("Unpinned Trip" in tt and pg.get_attribute(".skp .ska:has-text('Trip') [data-a=skPin]", "aria-pressed") == "false", "unpin from the skills list")
    b.close()
print("\nERRORS:", errors)
sys.exit(1 if errors else 0)

"""Errors don't freeze the app silently: a red bar says something went wrong, "Copy details" copies the error and
the screen (never character data), Close and Reload work. (JS errors are expected here, so they aren't failures.)"""
import os, sys
APP_URL = os.environ.get("APP_URL", "http://localhost:8765/index.html")
LAUNCH = {"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}
HERE = os.path.dirname(os.path.abspath(__file__))
from playwright.sync_api import sync_playwright
src = open(os.path.join(HERE, 'test_app.py')).read()
FAKE = src.split('FAKE = r"""')[1].split('"""')[0]
errors = []
def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: errors.append(m)
with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}); ctx.add_init_script(FAKE)
    ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=APP_URL.split("/index")[0])
    pg = ctx.new_page()
    pg.goto(APP_URL); pg.wait_for_timeout(600); pg.click("text=Try a sample character"); pg.wait_for_timeout(500)
    ok(pg.locator("#errbar").count() == 0, "no error bar normally")
    # an error in a button
    pg.evaluate("()=>setTimeout(()=>{throw new Error('boom in a button')})"); pg.wait_for_timeout(200)
    ok(pg.locator("#errbar").count() == 1 and "Something went wrong" in pg.inner_text("#errbar") and "boom in a button" in pg.inner_text("#errbar"), "an error shows the red bar with the message")
    pg.click("#errbar [data-e=copy]"); pg.wait_for_timeout(200)
    clip = pg.evaluate("()=>navigator.clipboard.readText()")
    ok("boom in a button" in clip and "screen: " in clip and "Path-Doer" in clip and "Sera" not in clip, f"Copy details: error and screen, no character data ({clip.splitlines()[:2]})")
    pg.click("#errbar [data-e=close]"); pg.wait_for_timeout(100)
    ok(pg.locator("#errbar").count() == 0, "Close removes the bar")
    # an error while drawing the screen: the bar shows and the app keeps working
    pg.evaluate("()=>{const c=cur();c.__w=c.weapons;c.weapons=null;render(true)}"); pg.wait_for_timeout(200)
    ok(pg.locator("#errbar").count() == 1, "an error while drawing the screen shows the bar instead of freezing")
    pg.evaluate("()=>{const c=cur();c.weapons=c.__w;delete c.__w}")
    pg.click("#errbar [data-e=close]"); pg.click("nav >> text=Sheet"); pg.wait_for_timeout(200)
    ok("SKILLS" in pg.inner_text(".main").upper() and pg.locator("#errbar").count() == 0, "after closing, the app works again")
    pg.evaluate("()=>setTimeout(()=>{throw new Error('again')})"); pg.wait_for_timeout(200)
    pg.click("#errbar [data-e=reload]"); pg.wait_for_timeout(1200)
    ok(pg.locator("#errbar").count() == 0 and "Sera Vahn" in pg.inner_text("body"), "Reload reloads the app")
    b.close()
print("\nERRORS:", errors)
sys.exit(1 if errors else 0)

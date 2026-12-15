"""Keep the screen on: button on Play, taken again after the app was hidden, remembered, and a message when the browser refuses."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
APP_URL = os.environ.get("APP_URL", "http://localhost:8765/index.html")
LAUNCH = {"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}
from playwright.sync_api import sync_playwright
src = open(os.path.join(HERE, 'test_app.py')).read()
FAKE = src.split('FAKE = r"""')[1].split('"""')[0]
# a stand-in for the browser's wake lock, so the test can see requests and releases
WAKE = r"""
window.__wl = {req: 0, rel: 0, active: false, deny: false};
Object.defineProperty(navigator, 'wakeLock', {value: {request: async () => {
  if (window.__wl.deny) throw new DOMException('not allowed', 'NotAllowedError');
  window.__wl.req++; window.__wl.active = true;
  const ls = [];
  window.__wl.drop = () => { window.__wl.active = false; ls.forEach(f => f()); };
  return {release: async () => { if (!window.__wl.active) return; window.__wl.active = false; window.__wl.rel++; ls.forEach(f => f()); },
          addEventListener: (t, f) => ls.push(f)};
}}});
"""
errors = []
def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: errors.append(m)
with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    ctx = b.new_context(viewport={"width": 390, "height": 844}); ctx.add_init_script(FAKE); ctx.add_init_script(WAKE)
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    pg.goto(APP_URL); pg.wait_for_timeout(500)
    pg.click("text=Try a sample character"); pg.wait_for_timeout(400)
    btn = "[data-a=wake]"
    ok(pg.locator(btn).count() == 1 and pg.get_attribute(btn, "aria-pressed") == "false", "button on the Play screen, off")
    pg.click(btn); pg.wait_for_timeout(200)
    st = pg.evaluate("window.__wl")
    ok(pg.get_attribute(btn, "aria-pressed") == "true" and st["active"] and "stays on" in pg.inner_text("body"), "tap: screen stays on")
    # the browser drops the lock when the app is hidden; coming back takes it again
    pg.evaluate("window.__wl.drop()")
    pg.evaluate("""() => { Object.defineProperty(document, 'visibilityState', {value: 'visible', configurable: true}); document.dispatchEvent(new Event('visibilitychange')); }""")
    pg.wait_for_timeout(200)
    ok(pg.evaluate("window.__wl.req") >= 2, "taken again when the app is visible again")
    pg.reload(); pg.wait_for_timeout(600)
    pg.click("text=Sera Vahn"); pg.wait_for_timeout(300)
    ok(pg.get_attribute(btn, "aria-pressed") == "true" and pg.evaluate("window.__wl.active"), "remembered after a reload")
    pg.click(btn); pg.wait_for_timeout(200)
    ok(pg.get_attribute(btn, "aria-pressed") == "false" and not pg.evaluate("window.__wl.active") and "can turn off again" in pg.inner_text("body"), "tap again: released")
    pg.click("nav >> text=Sheet"); pg.wait_for_timeout(150)
    ok(pg.locator(btn).count() == 0, "only on the Play screen")
    pg.click("nav >> text=Play"); pg.wait_for_timeout(150)
    pg.evaluate("window.__wl.deny = true"); pg.wait_for_timeout(2600)
    pg.click(btn); pg.wait_for_timeout(200)
    ok(pg.get_attribute(btn, "aria-pressed") == "false" and "isn't allowed in this view" in pg.inner_text("body"), "refused: stays off with a message")
    pg.wait_for_timeout(2600); pg.evaluate("window.__wl.deny = false"); pg.click(btn); pg.wait_for_timeout(2900)
    pg.screenshot(path=os.environ.get("OUT_DIR", "/tmp") + "/wake.png", clip={"x": 0, "y": 0, "width": 390, "height": 300})
    b.close()
print("ERRORS:", errors); sys.exit(1 if errors else 0)

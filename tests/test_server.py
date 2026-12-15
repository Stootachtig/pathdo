import os
HERE=os.path.dirname(os.path.abspath(__file__))
APP_URL=os.environ.get("APP_URL","http://localhost:8765/index.html")
SERVER_URL=os.environ.get("SERVER_URL","http://localhost:8090/")
COMPOSE_DIR=os.environ.get("COMPOSE_DIR",".")
OUT=os.environ.get("OUT_DIR","/tmp")
LAUNCH={"executable_path":os.environ["CHROME"]} if os.environ.get("CHROME") else {}
import sys, subprocess, time, json
from playwright.sync_api import sync_playwright
URL = SERVER_URL
errors = []
def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: errors.append(m)

def register(pg, user, pw, invite):
    pg.goto(URL); pg.wait_for_selector("#loginForm", timeout=15000)
    pg.click("[data-a=loginMode][data-v=register]")
    pg.fill("#lgUser", user); pg.fill("#lgPass", pw); pg.fill("#lgInvite", invite)
    pg.click("#loginForm button[type=submit]"); pg.wait_for_timeout(800)

def login(pg, user, pw):
    pg.goto(URL); pg.wait_for_selector("#loginForm", timeout=15000)
    pg.fill("#lgUser", user); pg.fill("#lgPass", pw)
    pg.click("#loginForm button[type=submit]"); pg.wait_for_timeout(1200)

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    phone = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    laptop = b.new_context(viewport={"width": 1366, "height": 900})
    A = phone.new_page(); B = laptop.new_page()
    for pg in (A, B):
        pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
    user = "tester" + str(int(time.time()) % 100000)
    register(A, user, "secret-pass-1", "wrong")
    ok("invite code is not right" in A.inner_text("#app"), "wrong invite code refused")
    A.fill("#lgPass", "secret-pass-1"); A.fill("#lgInvite", "dragon"); A.click("#loginForm button[type=submit]"); A.wait_for_timeout(1200)
    ok("Signed in as " + user in A.inner_text("#app"), "registered and signed in")
    A.click("text=Try a sample character"); A.wait_for_timeout(1200)
    A.fill("#amt", "11"); A.click("button.dmg"); A.wait_for_timeout(1500)
    ok(A.inner_text(".hpnum") == "62", "damage on phone")
    # laptop: same account sees it
    login(B, user, "secret-pass-1")
    ok("Sera Vahn" in B.inner_text("#app") and "62 / 73" in B.inner_text("#app"), "laptop sees the character and HP")
    B.click("text=Sera Vahn"); B.wait_for_timeout(300)
    B.fill("#amt", "2"); B.click("button.heal"); B.wait_for_timeout(1500)
    # phone picks up the change when it comes back to the foreground
    A.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); A.wait_for_timeout(1500)
    ok(A.inner_text(".hpnum") == "64", "phone receives laptop change: " + A.inner_text(".hpnum"))
    # library + service worker + manifest
    A.click("nav >> text=Rules"); A.wait_for_function("!document.querySelector('#libprog')", timeout=30000)
    A.fill("#rq", "fireball"); A.wait_for_timeout(200)
    ok(A.locator(".lrow b").first.inner_text() == "Fireball", "library works on the server")
    sw = A.evaluate("navigator.serviceWorker.getRegistration().then(r=>!!r)")
    ok(sw, "service worker registered (installable app)")
    man = A.evaluate("fetch('/manifest.webmanifest').then(r=>r.json()).then(j=>j.name)")
    ok(man == "Path-Doer", "manifest served")
    # export / import round trip
    A.click("nav >> text=Play"); A.click(".top [data-a=toList]"); A.wait_for_timeout(200)
    A.click("[data-a=export]"); A.wait_for_timeout(200)
    exp = A.input_value("#expText"); d = json.loads(exp)
    ok(d["format"] == "path-doer" and len(d["characters"]) == 1, "export contains the character")
    A.click("#sheet [data-a=closeOv] >> nth=-1")
    A.click("[data-a=import]"); A.fill("#pbText", exp); A.click("[data-a=doImport]"); A.wait_for_timeout(1500)
    ok(A.locator(".cc").count() == 2, "import from export adds a copy")
    A.screenshot(path=OUT+"/server_phone.png")
    # delete on laptop syncs to phone
    B.reload(); B.wait_for_timeout(1500)
    ok(B.locator(".cc").count() == 2, "laptop sees imported copy after reload")
    # other users can't see it
    C = b.new_context(viewport={"width": 390, "height": 844}).new_page()
    register(C, user + "b", "another-pass-2", "dragon")
    ok("No characters yet" in C.inner_text("#app"), "second user has an empty, private list")
    # sign out
    A.click("[data-a=account]"); A.click("[data-a=logout]"); A.wait_for_timeout(1500)
    ok(A.locator("#loginForm").count() == 1, "sign out shows sign-in")
    login(A, user, "wrong-password")
    ok("Wrong username or password" in A.inner_text("#app"), "wrong password refused")
    b.close()

# restart the containers: data must survive
subprocess.run("cd "+COMPOSE_DIR+" && docker compose restart app db >/dev/null 2>&1", shell=True)
time.sleep(14)
with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    pg = b.new_context(viewport={"width": 390, "height": 844}).new_page()
    login(pg, user, "secret-pass-1")
    ok(pg.locator(".cc").count() == 2 and "64 / 73" in pg.inner_text("#app"), "data survives a restart")
    b.close()
out = subprocess.run("cd "+COMPOSE_DIR+" && docker compose exec -T app node server/admin.js list", shell=True, capture_output=True, text=True).stdout
ok(user in out, "admin tool lists users")
print(out)
print("ERRORS:", errors); sys.exit(1 if errors else 0)

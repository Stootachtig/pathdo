"""Self-hosted version: usage counting with GoatCounter.
An admin sets the address in Admin › Usage; the app then counts screens and feature use (never names or typed text),
the server allows that one address, players can switch it off per device, and an empty address turns it off.
Needs a fresh server started with ADMIN_USERS=boss and no INVITE_CODE (like test_admin). GoatCounter itself is
never contacted: the test answers its requests and records them."""
import os, sys, re, urllib.request
from urllib.parse import urlparse, parse_qs
SERVER_URL = os.environ.get("SERVER_URL", "http://localhost:8092/")
OUT = os.environ.get("OUT_DIR", "/tmp")
LAUNCH = {"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}
from playwright.sync_api import sync_playwright
GC = "https://pathdo.goatcounter.com"
errors = []
def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: errors.append(m)
def txt(pg): return pg.inner_text("#app")
def csp():
    return urllib.request.urlopen(SERVER_URL).headers.get("Content-Security-Policy", "")
def toast(pg):
    pg.wait_for_timeout(150); t = pg.locator(".toast")
    return t.last.inner_text() if t.count() else ""

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    hits = []
    def page():
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        ctx.add_init_script("window.PD_GC_TEST=true")  # automated browsers are otherwise never counted
        def answer(route):
            q = parse_qs(urlparse(route.request.url).query)
            hits.append({k: v[0] for k, v in q.items()}); route.fulfill(status=200, content_type="image/gif", body=b"GIF89a")
        ctx.route(GC + "/**", answer)
        pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append("JS: " + str(e))); return pg
    def paths(): return [h.get("p") for h in hits]
    def events(): return [h.get("p") for h in hits if h.get("e") == "true"]

    boss = page()
    boss.goto(SERVER_URL); boss.wait_for_selector("#loginForm"); boss.click("[data-a=loginMode][data-v=register]")
    ok("counts anonymous usage" not in txt(boss), "no counting line while no address is set")
    boss.fill("#lgUser", "boss"); boss.fill("#lgPass", "boss-pass-111"); boss.click("#loginForm button[type=submit]"); boss.wait_for_timeout(1000)
    boss.click("[data-a=quickSample]") if boss.locator("[data-a=quickSample]").count() else None
    ok(hits == [], "nothing is counted before an admin sets an address")

    # admin sets the address
    boss.click("[data-a=admin]"); boss.wait_for_timeout(600); boss.click("[data-a=admTab][data-v=use]"); boss.wait_for_timeout(200)
    ok("USAGE COUNTING (GOATCOUNTER)" in txt(boss).upper() and "no usernames, no character names" in txt(boss), "Admin › Usage explains what is counted")
    boss.fill("#gcUrl", "javascript:alert(1)"); boss.click("[data-a=admGc]"); boss.wait_for_timeout(400)
    ok("Use the address of your GoatCounter site" in txt(boss), "a wrong address is refused")
    boss.fill("#gcUrl", "pathdo.goatcounter.com/some/page"); boss.click("[data-a=admGc]"); boss.wait_for_timeout(400)
    t = toast(boss)
    ok(GC in t and "next time the app is opened" in t and boss.input_value("#gcUrl") == GC, f"address saved as https://pathdo.goatcounter.com, counting from the next opening: {t!r}")
    ok(boss.locator(f"a[href='{GC}']").count() == 1, "'Open the numbers' links to GoatCounter")
    cfg = boss.evaluate("()=>fetch('/api/config').then(r=>r.json())")
    ok(cfg.get("count") == GC and GC in csp().split("connect-src")[1].split(";")[0], "the app gets the address; the server allows only that extra site")
    ok(hits == [], "this open app doesn't count yet (the browser only allows the new site after reopening)")

    # screens and features as a player, after opening the app again
    boss.reload(); boss.wait_for_timeout(1200)
    boss.click("[data-a=new]"); boss.click("[data-a=newQuick]"); boss.wait_for_timeout(300)
    boss.fill("input[data-d=name]", "Secret Hero Name"); boss.fill("input[data-d=cls]", "Fighter"); boss.locator("[data-a=saveEdit]").first.click(); boss.wait_for_timeout(500)
    boss.click("nav >> text=Sheet"); boss.wait_for_timeout(200); boss.click("[data-a=stab][data-v=gear]"); boss.wait_for_timeout(200)
    boss.click("nav >> text=Rules"); boss.wait_for_timeout(200); boss.fill("#rq", "my private search"); boss.wait_for_timeout(300); boss.fill("#rq", "fireball"); boss.wait_for_timeout(300)
    boss.click("nav >> text=Play"); boss.wait_for_timeout(200)
    boss.click("[data-a=next]"); boss.wait_for_timeout(100)
    boss.click("[data-a=rest]"); boss.wait_for_timeout(150); boss.click("#sheet [data-a=restGo]"); boss.wait_for_timeout(300)
    P = paths()
    for s in ["/characters", "/edit", "/play", "/sheet/gear", "/rules"]:
        ok(s in P, f"screen counted: {s}")
    E = events()
    ok("new-character-quick" in E and "next-turn" in E and "rest" in E and E.count("rules-search") == 1, f"features counted, rules search once: {E}")
    every = " ".join(str(h) for h in hits).lower()
    ok("secret" not in every and "boss" not in every and "private" not in every and "fireball" not in every, "no names, usernames or search text ever sent")
    ok(all(h.get("s") for h in hits) and all(h.get("rnd") for h in hits), "screen size sent, every count unique")
    before = len(hits)
    boss.click("nav >> text=Sheet"); boss.click("nav >> text=Sheet"); boss.wait_for_timeout(200)
    ok(len(hits) == before + 1, "a screen is counted once when you stay on it")

    # a player switches it off on this device
    boss.click("[data-a=settings]"); boss.wait_for_timeout(200)
    ok("Don't count my usage" in boss.inner_text("#sheet"), "Settings: Don't count my usage")
    boss.click("[data-a=gcOpt]"); boss.wait_for_timeout(150)
    ok("isn't counted" in toast(boss), "switched off")
    boss.click("#sheet [data-a=closeOv] >> nth=-1"); n = len(hits)
    boss.click("nav >> text=Rules"); boss.wait_for_timeout(150); boss.click("nav >> text=Play"); boss.click("[data-a=next]"); boss.wait_for_timeout(200)
    ok(len(hits) == n, "nothing counted on this device after switching off")
    boss.click("nav >> text=Sheet"); boss.click("[data-a=settings]"); boss.click("[data-a=gcOpt]"); boss.click("#sheet [data-a=closeOv] >> nth=-1")

    # the sign-in screen tells new visitors
    other = page(); other.goto(SERVER_URL); other.wait_for_selector("#loginForm"); other.wait_for_timeout(300)
    ok("counts anonymous usage" in txt(other) and "/sign-in" in paths(), "sign-in screen mentions counting and is counted")

    # admin empties the address: counting stops, the server allows no extra site
    boss.click("[data-a=toList]:visible >> nth=0"); boss.wait_for_timeout(300); boss.click("[data-a=admin]"); boss.wait_for_timeout(500); boss.click("[data-a=admTab][data-v=use]")
    boss.fill("#gcUrl", ""); boss.click("[data-a=admGc]"); boss.wait_for_timeout(400)
    ok("off" in toast(boss), "address emptied: counting off")
    n = len(hits); boss.click("[data-a=toList]"); boss.wait_for_timeout(300)
    ok(len(hits) == n and "goatcounter" not in csp(), "nothing counted, the server no longer allows GoatCounter")
    b.close()
print("\nERRORS:", errors)
sys.exit(1 if errors else 0)

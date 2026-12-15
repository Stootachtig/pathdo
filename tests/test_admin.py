"""Self-hosted version: first account, admins, one-time invites, accounts, password resets and removal.
Needs a fresh server started with ADMIN_USERS=boss and no INVITE_CODE (see docs/DEVELOPING.md)."""
import os, sys, subprocess, time
SERVER_URL = os.environ.get("SERVER_URL", "http://localhost:8091/")
COMPOSE_DIR = os.environ.get("COMPOSE_DIR", ".")
OUT = os.environ.get("OUT_DIR", "/tmp")
LAUNCH = {"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}
from playwright.sync_api import sync_playwright
errors = []
def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: errors.append(m)
def txt(pg): return pg.inner_text("#app")
def sheet(pg): return pg.inner_text("#sheet")
def psql(sql):
    return subprocess.run(["bash", "-c", f'cd {COMPOSE_DIR} && docker compose exec -T db psql -U pathdoer -d pathdoer -tAc "{sql}"'], capture_output=True, text=True).stdout.strip()

def register(pg, user, pw, invite=None, url=SERVER_URL):
    pg.goto(url); pg.wait_for_selector("#loginForm", timeout=15000)
    if pg.locator("[data-a=loginMode][data-v=register][aria-pressed=false]").count(): pg.click("[data-a=loginMode][data-v=register]")
    pg.fill("#lgUser", user); pg.fill("#lgPass", pw)
    if invite is not None and pg.locator("#lgInvite").count(): pg.fill("#lgInvite", invite)
    pg.click("#loginForm button[type=submit]"); pg.wait_for_timeout(1000)

def login(pg, user, pw):
    pg.goto(SERVER_URL); pg.wait_for_selector("#loginForm", timeout=15000)
    pg.fill("#lgUser", user); pg.fill("#lgPass", pw)
    pg.click("#loginForm button[type=submit]"); pg.wait_for_timeout(1200)

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    def page(w=390, h=844):
        pg = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2).new_page()
        pg.on("pageerror", lambda e: errors.append("JS: " + str(e))); return pg
    boss, jan, eve = page(), page(), page()

    # 1. the first account on an empty server needs no code, and boss is admin from the settings
    boss.goto(SERVER_URL); boss.wait_for_selector("#loginForm"); boss.click("[data-a=loginMode][data-v=register]")
    ok(boss.locator("#lgInvite").count() == 0, "empty server: no invite field")
    register(boss, "boss", "boss-pass-111")
    ok("Signed in as boss" in txt(boss) and boss.locator("[data-a=admin]").count() == 1, "first account signed in, Admin button shown")

    # 2. after that, a code is needed
    register(eve, "eve", "eve-pass-1111", "")
    ok(eve.locator("#lgInvite").count() == 1, "second sign-up asks for an invite code")
    eve.fill("#lgPass", "eve-pass-1111"); eve.fill("#lgInvite", "WOLF-AAAA"); eve.click("#loginForm button[type=submit]"); eve.wait_for_timeout(800)
    ok("invite code is not right" in txt(eve), "made-up code refused")

    # 3. boss makes an invite for Jan
    boss.click("[data-a=admin]"); boss.wait_for_timeout(800)
    ok("No invites yet" in txt(boss) and "14 days" in txt(boss), "Admin screen, invites tab")
    boss.fill("#invNote", "Jan"); boss.click("[data-a=invNew]"); boss.wait_for_timeout(800)
    code = boss.locator(".card.serif, .card .serif").first.inner_text().strip() if False else boss.locator("[data-a=invCopy]").first.get_attribute("data-code")
    ok(code and "-" in code and "Open · until" in txt(boss) and "For Jan" in txt(boss), f"invite {code} made for Jan")
    boss.fill("#invNote", "Piet"); boss.click("[data-a=invNew]"); boss.wait_for_timeout(800)
    code2 = boss.locator("[data-a=invCopy]").first.get_attribute("data-code")
    boss.evaluate("window.scrollTo(0,0)"); boss.wait_for_timeout(2600)
    boss.screenshot(path=OUT + "/admin_invites.png")

    # 4. Jan opens the invite link: register form with the code filled in
    jan.goto(SERVER_URL + "?invite=" + code); jan.wait_for_selector("#loginForm")
    ok("You've been invited" in txt(jan) and jan.input_value("#lgInvite") == code and "invite=" not in jan.url, "invite link opens sign-up with the code filled in")
    jan.fill("#lgUser", "jan"); jan.fill("#lgPass", "jan-pass-1111"); jan.click("#loginForm button[type=submit]"); jan.wait_for_timeout(1000)
    ok("Signed in as jan" in txt(jan) and jan.locator("[data-a=admin]").count() == 0, "Jan signed up, no Admin button")
    jan.click("text=Try a sample character"); jan.wait_for_timeout(1200)

    # 5. the code works only once
    register(eve, "eve", "eve-pass-1111", code.lower())
    ok("already been used" in txt(eve), "used code refused (also typed in lower case)")

    # 6. switched off and expired codes
    boss.click("[data-a=admin]") if boss.locator("[data-a=admin]").count() else None
    boss.click(f"[data-a=invOff][data-code='{code2}']"); boss.wait_for_timeout(800)
    ok("Switched off" in txt(boss) and "Used by jan" in txt(boss), "list shows switched off and used by jan")
    register(eve, "eve", "eve-pass-1111", code2)
    ok("switched off" in txt(eve), "switched-off code refused")
    boss.click("[data-a=invNew]"); boss.wait_for_timeout(800)
    code3 = boss.locator("[data-a=invCopy]").first.get_attribute("data-code")
    psql(f"update invites set expires_at = now() - interval '1 day' where code = '{code3}'")
    register(eve, "eve", "eve-pass-1111", code3)
    ok("expired" in txt(eve), "expired code refused")

    # 7. accounts tab
    boss.click("[data-a=admTab][data-v=acc]"); boss.wait_for_timeout(800)
    t = txt(boss)
    ok("jan" in t and "1 character" in t and f"invite {code}" in t and "last seen today" in t, "accounts list: jan, 1 character, invite, last seen")
    ok(boss.locator("[data-a=accDel]").count() == 1 and "You" in t, "boss can't remove themself; jan has Remove")

    # 8. jan is not allowed to use the admin API
    st = jan.evaluate("fetch('/api/admin/users').then(r=>r.status)")
    ok(st == 403, f"non-admin gets 403 from admin API ({st})")

    # 9. reset jan's password
    jan_id = boss.locator("[data-a=accReset]").first.get_attribute("data-id")
    boss.click(f"[data-a=accReset][data-id='{jan_id}']"); boss.wait_for_timeout(300)
    ok("Reset password for jan?" in sheet(boss), "reset asks for confirmation")
    boss.click("[data-a=accResetGo]"); boss.wait_for_timeout(800)
    temp = boss.locator("#sheet .serif").nth(1).inner_text().strip()
    ok("Temporary password for jan" in sheet(boss) and len(temp) == 14, f"temporary password shown: {temp}")
    boss.click("#sheet button[data-a=closeOv]"); boss.wait_for_timeout(500)
    ok("Waiting for new password" in txt(boss), "account marked as waiting for a new password")
    jan.reload(); jan.wait_for_timeout(1200)
    ok(jan.locator("#loginForm").count() == 1, "jan was signed out")
    login(jan, "jan", "jan-pass-1111")
    ok("Wrong username or password" in txt(jan), "old password no longer works")
    login(jan, "jan", temp)
    ok("Choose a new password" in txt(jan), "temporary password leads to 'Choose a new password'")
    jan.fill("#pwA", "jan-new-2222"); jan.fill("#pwB", "jan-new-2222"); jan.click("#pwNewForm button[type=submit]"); jan.wait_for_timeout(1500)
    ok("Sera Vahn" in txt(jan), "new password saved, characters are still there")
    jan.click("[data-a=account]"); jan.click("[data-a=logout]"); jan.wait_for_timeout(1200)
    login(jan, "jan", "jan-new-2222")
    ok("Sera Vahn" in txt(jan), "jan signs in with the new password")

    # 10. account screen: change own password
    jan.click("[data-a=account]"); jan.fill("#pwOld", "jan-new-2222"); jan.fill("#pwA", "jan-third-333"); jan.fill("#pwB", "jan-third-333")
    jan.click("#pwForm button[type=submit]"); jan.wait_for_timeout(800)
    ok("Password changed" in txt(jan), "own password changed on the Account screen")
    jan.click("[data-a=toList]")

    # 11. make jan admin and back
    boss.click(f"[data-a=accAdmin][data-id='{jan_id}']"); boss.wait_for_timeout(800)
    jan.reload(); jan.wait_for_timeout(1200); jan.click("[data-a=toList]") if jan.locator("[data-a=toList]").count() else None
    ok(jan.locator("[data-a=admin]").count() == 1, "jan made admin sees the Admin button")
    boss.click(f"[data-a=accAdmin][data-id='{jan_id}']"); boss.wait_for_timeout(800)
    ok("Make admin" in txt(boss), "admin rights removed again")

    # 12. remove jan (needs the name typed)
    boss.click(f"[data-a=accDel][data-id='{jan_id}']"); boss.wait_for_timeout(300)
    ok("Remove jan?" in sheet(boss) and "1 character" in sheet(boss), "remove asks for confirmation")
    boss.fill("#delName", "ja"); boss.click("[data-a=accDelGo]"); boss.wait_for_timeout(500)
    ok("Remove jan?" in sheet(boss) and boss.input_value("#delName") == "ja", "wrong name: nothing removed, dialog stays")
    boss.fill("#delName", "jan"); boss.click("[data-a=accDelGo]"); boss.wait_for_timeout(1000)
    ok("jan" not in boss.locator(".card b").all_inner_texts(), "jan removed from the list")
    login(jan, "jan", "jan-third-333")
    ok("Wrong username or password" in txt(jan), "removed account can't sign in")
    ok(psql("select count(*) from characters c left join users u on u.id = c.user_id where u.id is null") == "0", "jan's characters are gone from the database")

    # 13. the boss account from ADMIN_USERS can't lose admin
    st = boss.evaluate("fetch('/api/admin/users').then(r=>r.json()).then(j=>fetch('/api/admin/users/'+j.users.find(u=>u.me).id+'/admin',{method:'POST',headers:{'X-PD':'1','Content-Type':'application/json'},body:'{\"admin\":false}'}).then(r=>r.status))")
    ok(st == 400, f"settings admin can't be demoted ({st})")
    b.close()

out = subprocess.run(["bash", "-c", f"cd {COMPOSE_DIR} && docker compose exec -T app node server/admin.js list"], capture_output=True, text=True).stdout
ok("boss" in out and "yes" in out, "admin tool shows admin column")
print("ERRORS:", errors); sys.exit(1 if errors else 0)

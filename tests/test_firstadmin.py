"""Self-hosted version: a server always gets an admin. Without ADMIN_USERS the first account becomes admin right
away; a server that has accounts but no admin (set up before admins existed) makes its oldest account admin at
start; once any admin exists nothing changes. Needs a fresh server with INVITE_CODE=dragon and no ADMIN_USERS."""
import os, sys, subprocess, time, urllib.request
SERVER_URL = os.environ.get("SERVER_URL", "http://localhost:8093/")
COMPOSE_DIR = os.environ.get("COMPOSE_DIR", ".")
LAUNCH = {"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}
from playwright.sync_api import sync_playwright
errors = []
def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: errors.append(m)
def sh(cmd): return subprocess.run(["bash", "-c", f"cd {COMPOSE_DIR} && {cmd}"], capture_output=True, text=True).stdout.strip()
def psql(sql): return sh(f'docker compose exec -T db psql -U pathdoer -d pathdoer -tAc "{sql}"')
def admins(): return psql("select string_agg(username, ',' order by username) from users where is_admin")
def restart():
    sh("docker compose restart app")
    for _ in range(60):
        try:
            if urllib.request.urlopen(SERVER_URL + "healthz").status == 200: return
        except Exception: pass
        time.sleep(1)

with sync_playwright() as p:
    b = p.chromium.launch(**LAUNCH)
    def register(user, pw):
        pg = b.new_context(viewport={"width": 390, "height": 844}).new_page()
        pg.on("pageerror", lambda e: errors.append("JS: " + str(e)))
        pg.goto(SERVER_URL); pg.wait_for_selector("#loginForm"); pg.click("[data-a=loginMode][data-v=register]")
        pg.fill("#lgUser", user); pg.fill("#lgPass", pw)
        if pg.locator("#lgInvite").count(): pg.fill("#lgInvite", "dragon")
        pg.click("#loginForm button[type=submit]"); pg.wait_for_timeout(1000); return pg
    frost = register("frost", "frost-pass-111")
    ok(frost.locator("[data-a=admin]").count() == 1, "first account is admin right away (no ADMIN_USERS)")
    sam = register("sam", "sam-pass-1111")
    ok(sam.locator("[data-a=admin]").count() == 0 and admins() == "frost", "second account is not admin")

    # an older server: accounts, but nobody is admin
    psql("update users set is_admin = false")
    restart()
    ok(admins() == "frost", f"no admin at start: the oldest account becomes admin ({admins()})")
    ok("frost (the oldest account) is now admin" in sh("docker compose logs app"), "the server log says so")
    frost.reload(); frost.wait_for_timeout(1200)
    ok(frost.locator("[data-a=admin]").count() == 1, "frost sees the Admin button again")

    # once any admin exists, nothing changes
    psql("update users set is_admin = (username = 'sam')")
    restart()
    ok(admins() == "sam", f"an admin exists: the oldest account is left alone ({admins()})")
    b.close()
print("\nERRORS:", errors)
sys.exit(1 if errors else 0)

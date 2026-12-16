"""Self-hosted: the 'new version' notice. Needs two local images with different BUILD_ID, tagged by PATHDOER_TAG=test and testb
(see docs/DEVELOPING.md), and a fresh stack in COMPOSE_DIR with INVITE_CODE=dragon."""
import os, sys, subprocess, time
from playwright.sync_api import sync_playwright
U=os.environ.get("SERVER_URL","http://localhost:8090/"); D=os.environ.get("COMPOSE_DIR","."); errors=[]
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":390,"height":844}, device_scale_factor=2)
    pg.goto(U); pg.wait_for_selector("#loginForm")
    pg.click("[data-a=loginMode][data-v=register]"); pg.fill("#lgUser","vera"); pg.fill("#lgPass","vera-pass-123"); pg.fill("#lgInvite","dragon"); pg.click("#loginForm button[type=submit]"); pg.wait_for_timeout(1500)
    print("signed in:", "Signed in as vera" in pg.inner_text("#app"), "banner now:", pg.locator(".newver").count())
    subprocess.run("cd "+D+" && sed -i 's/^PATHDOER_TAG=.*/PATHDOER_TAG=testb/' .env && docker compose up -d app >/dev/null 2>&1", shell=True)
    for _ in range(20):
        time.sleep(1)
        try:
            import urllib.request; 
            if b'build-B' in urllib.request.urlopen("http://localhost:8090/healthz",timeout=2).read(): break
        except Exception: pass
    # the app checks when it comes back to the foreground
    pg.evaluate("Object.defineProperty(document,'hidden',{value:false,configurable:true});document.dispatchEvent(new Event('visibilitychange'))"); pg.wait_for_timeout(1500)
    n=pg.locator(".newver").count(); print("PASS" if n else "FAIL", "notice after the server was updated"); n or errors.append("notice")
    pg.click("[data-a=reloadApp]"); pg.wait_for_timeout(2000)
    okr=pg.locator(".newver").count()==0 and pg.evaluate("window.PD_BUILD")=="build-B"; print("PASS" if okr else "FAIL","Update loads the new version"); okr or errors.append("reload")
    b.close()
subprocess.run("cd "+D+" && sed -i 's/^PATHDOER_TAG=.*/PATHDOER_TAG=test/' .env", shell=True)
print("ERRORS:", errors); sys.exit(1 if errors else 0)

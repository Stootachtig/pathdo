# Path-Doer: developer guide

This is the guide for developers who want to run, change, deploy or extend Path-Doer. For a short "just run it" version, see the [README](../README.md).

## 1. What it is

Path-Doer is a Pathfinder Second Edition (Remaster) companion app for players: character sheet, combat tracker (HP, shield, actions, conditions, buffs) and a searchable rules library. It is a single-page web app that works on phone, tablet and desktop and can be installed as a PWA.

The same front-end runs in two places:

| | Claude artifact | Self-hosted (this repo, Docker) |
|---|---|---|
| Hosting | claude.ai (Anthropic) | your server, `ghcr.io/stootachtig/pathdo` |
| Accounts | the viewer's Claude account | username and password, stored in Postgres |
| Character storage | Claude's artifact database (`window.claude.use('db')`), or `localStorage` | Postgres via the REST API below |
| Offline / install | no | service worker and web manifest |

The front-end detects which mode it is in: the server injects `window.PD_SERVER = true` into `index.html`. Without it, the page looks for `window.claude` and otherwise falls back to `localStorage`.

## 2. Repository layout

```
public/
  index.html            the whole front-end: HTML, CSS and JS in one file (~330 KB, no build step; one inline <script>)
  lib/*.json            rules library (generated, ~10 MB, ~2.5 MB gzipped)
  sw.js                 service worker (offline cache; __BUILD__ is replaced per build)
  manifest.webmanifest  PWA manifest
  icons/                app icons
server/
  server.js             Node HTTP server: static files, auth, character API (only dependency: pg)
  admin.js              admin CLI (list users, reset password, delete user, make/remove admin)
scripts/
  buildlib.py           builds public/lib/*.json from the Foundry VTT PF2e dataset
  rules_cards.py        writes public/lib/rules.json (hand-written quick rules cards)
  lint/check.sh         code checker (ESLint) for the app script, service worker and server; settings in lint/eslint.config.mjs
tests/                  end-to-end browser tests (Playwright, Python); requirements.txt pins Playwright
.github/workflows/
  docker.yml            checks (code checker, app tests, server tests), then build and push the multi-arch image to GHCR
  library.yml           monthly / manual rules-library refresh
Dockerfile
docker-compose.yml      production: app + Postgres 17 + volume
docker-compose.dev.yml  local: build from source, plain http, Postgres on 127.0.0.1:5432
```

## 3. Running it locally

### With Docker (recommended)

```bash
git clone https://github.com/Stootachtig/pathdo && cd pathdo
cp .env.example .env          # set POSTGRES_PASSWORD; INVITE_CODE optional
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
# open http://localhost:8080
```

After changing code, run the same command again; `--build` rebuilds the app image. The database volume (`pathdoer-db`) persists between runs. To start completely fresh, run `docker compose down -v`.

### Without Docker

Requirements: Node 22+, a Postgres 13+ database.

```bash
npm ci
export PGHOST=localhost PGUSER=pathdoer PGPASSWORD=... PGDATABASE=pathdoer   # or DATABASE_URL=postgres://...
COOKIE_SECURE=false npm start   # http://localhost:8080
```

The schema is created and migrated automatically on start (`migrate()` in `server.js`, idempotent `create ... if not exists`).

### Front-end only

`public/index.html` also runs from any static file server, without the Node server. It then stores characters in `localStorage`:

```bash
cd public && python3 -m http.server 8765    # http://localhost:8765
```

`fetch()` of the library needs http(s), so opening the file directly with `file://` won't load the rules library.

## 4. Configuration

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `8080` | Port inside the container. |
| `DATABASE_URL` | – | Postgres connection string. Otherwise the standard `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD` and `PGDATABASE` are used (that's what compose sets). |
| `INVITE_CODE` | empty | Optional shared sign-up code. One-time invites work alongside it. |
| `OPEN_SIGNUP` | `false` | `true` lets anyone sign up without a code when `INVITE_CODE` is empty. Otherwise sign-up needs a one-time invite (except the very first account on an empty server). |
| `ADMIN_USERS` | empty | Comma-separated usernames that are always admin (set at start-up and on each request; can't be demoted or removed in the app). Separately, when no account is admin, the oldest account becomes admin (at start-up and after each sign-up: `ensureAdmin()`), so the first account on a new server is admin and a server set up before admins existed gets one. |
| `INVITE_DAYS` | `14` | Lifetime of one-time invites. |
| `ALLOW_SIGNUP` | `true` | `false` disables new accounts. |
| `COOKIE_SECURE` | `false` (compose: `true`) | Adds `Secure` to the session cookie. Must be `true` behind https. |
| `SESSION_DAYS` | `180` | Session lifetime. |
| `BUILD_ID` | `dev` | Set at image build time (git SHA). Shown in `/healthz` and used to version the service worker cache. |

Compose-only variables (`.env`): `POSTGRES_PASSWORD`, `PATHDOER_PORT` (host port), `PATHDOER_TAG` (image tag).

## 5. Server

`server/server.js` uses plain `node:http` with no framework. Responsibilities:

- **Static files** from `public/`, held in memory, gzip-compressed, with an ETag. `lib/` and `icons/` are cached for 1 day, everything else is `no-cache`. Unknown paths without an extension return `index.html`.
- **Security headers:** CSP (allows Google Fonts, plus inline script and style because the front-end is one file; when usage counting is on, also the GoatCounter site for `connect-src` and `img-src`), `nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`.
- **Auth:**
  - passwords are hashed with scrypt (`node:crypto`)
  - sessions are random 32-byte tokens in the `sessions` table, sent as an `HttpOnly`, `SameSite=Lax` cookie `pd_session`
  - sign-in and sign-up are rate limited in memory: 20 attempts per IP per 10 minutes
  - every non-GET request must send the header `X-PD: 1` (cheap CSRF protection)
- **Health:** `GET /healthz` checks the database and returns `{ok, build}`. The Dockerfile `HEALTHCHECK` uses it.

### Database schema

```sql
users      (id serial pk, username text unique, pass text, created_at timestamptz,
            is_admin bool, must_change bool, last_seen timestamptz, invited_with text)
invites    (code text pk, note text, created_by → users on delete set null, created_at, expires_at,
            used_by → users on delete set null, used_name text, used_at, revoked bool)
sessions   (token text pk, user_id → users on delete cascade, expires_at timestamptz)
characters (user_id → users on delete cascade, id text, data jsonb, deleted bool,
            rev bigint default nextval('character_rev'), updated_at timestamptz,
            primary key (user_id, id))
```

Each character is one JSON document (`data`). Every write sets a new global `rev` from a sequence. Deletes are soft deletes (`deleted = true`, `data = null`), so other devices learn about them.

### REST API

All responses are JSON. Errors look like `{"error": "human readable message"}`.

| Method and path | Auth | Body / query | Returns |
|---|---|---|---|
| `GET /api/config` | – | – | `{signup, invite, build, count}` (`invite`: a code is needed to sign up; `count`: GoatCounter address or empty) |
| `POST /api/register` | – | `{username, password, invite?}` | `{username, admin, mustChange}` and sets the session cookie. `invite` is the shared code or a one-time code (case-insensitive); a one-time code is consumed in the same transaction. |
| `POST /api/login` | – | `{username, password}` | `{username, admin, mustChange}` and sets the session cookie |
| `POST /api/logout` | cookie | – | `{ok}` and clears the cookie |
| `GET /api/me` | cookie | – | `{username, admin, mustChange}`, or 401 |
| `GET /api/chars?since=<rev>` | cookie | – | `{rev, chars: [{id, deleted, data}]}`: everything changed after `rev` (use `0` for all) |
| `PUT /api/chars/:id` | cookie | the character JSON (max 1 MB) | `{ok}` (upsert) |
| `DELETE /api/chars/:id` | cookie | – | `{ok}` (soft delete) |
| `POST /api/account` | cookie | `{old, password}` | `{ok}` (change password; clears `mustChange`, ends the user's other sessions) |
| `GET /api/admin/users` | admin | – | `{users: [{id, username, admin, fixedAdmin, created, lastSeen, invite, characters, mustChange, me}]}` |
| `POST /api/admin/users/:id/reset` | admin | – | `{username, password}`: a temporary password, shown once. Ends their sessions and sets `mustChange`. |
| `POST /api/admin/users/:id/admin` | admin | `{admin: bool}` | `{ok}` (not for yourself or `ADMIN_USERS` accounts) |
| `DELETE /api/admin/users/:id` | admin | – | `{ok}`: deletes the account and its characters (not yourself or `ADMIN_USERS` accounts) |
| `GET /api/admin/invites` | admin | – | `{days, invites: [{code, note, by, created, expires, usedBy, usedAt, revoked, state}]}` (`state`: open, used, off, expired; newest 200) |
| `POST /api/admin/invites` | admin | `{note?}` | `{code, note, expires}` |
| `POST /api/admin/invites/:code/off` | admin | – | `{ok}` (switches off an unused invite) |
| `GET /api/admin/settings` | admin | – | `{goatcounter}` |
| `PUT /api/admin/settings` | admin | `{goatcounter}` | `{goatcounter}`: saved as a plain `https://host` address (anything else is refused); empty turns counting off. Kept in the `settings` table and re-read every minute, so all server copies agree |

Invite links are `/?invite=CODE`: the app opens sign-up with the code filled in and removes it from the address bar.

Rules: usernames are 3–32 characters from `[A-Za-z0-9_.-]`, passwords are at least 8 characters, character ids match `^[A-Za-z0-9_-]{1,64}$`.

**Sync model:** the client polls `GET /api/chars?since=<last rev>` every 15 s, and right away when the tab becomes visible or the device comes back online. Writes are debounced (500 ms), and there is one request in flight per character. A conflict is resolved as last writer wins per character document. That is fine for one player on a few devices, but it is not built for several people editing the same character at the same time.

### Admin CLI

```bash
docker compose exec app node server/admin.js list
docker compose exec app node server/admin.js reset-password <username> <new-password>   # also ends their sessions
docker compose exec app node server/admin.js delete-user <username>                     # also deletes their characters
docker compose exec app node server/admin.js make-admin <username>
docker compose exec app node server/admin.js remove-admin <username>
```

## 6. Front-end

`public/index.html` is plain JavaScript with no framework and no build step. The code is in one `<script>` block, roughly in this order:

| Section | What it holds |
|---|---|
| Rules data | `SKILLS`, `CONDS` (conditions with their numeric effects `fx`), `IMPLIES` (e.g. dying implies unconscious), `PRESETS` (bard compositions, Heroism, Bless), armor and shield tables |
| Library | `loadLib()` fetches `lib/*.json` in parallel; `libSearch()` scores matches (exact > prefix > word prefix > substring > traits > one typo); `md()` renders the description mini-markup safely |
| Character model | `blank()` is the schema with defaults; `fix()` fills in missing fields and migrates older data (run on every loaded character) |
| Rules engine | `mods()` applies bonus and penalty stacking (status, circumstance and item; the highest of each type counts, bonuses and penalties are counted separately); `stats()` derives AC, saves, Perception, skills, strikes with multiple attack penalty, max HP, speed, Bulk and actions per turn |
| Import / export | `fromPB()` reads Pathbuilder 2e JSON exports; `importPD()` and `exportText()` handle the `{"format":"path-doer"}` export; `mergePB()` updates a build from a new Pathbuilder export while keeping live state |
| Character creator | `vCreate()` steps through a draft character (`draft: true`, choices in `cr`); `buildChar()` is a pure function that turns the choices into a full level 1 character, used for the review and for Create; `crAttrs()` applies boosts and flaws; `libWeapon()` turns a library weapon into a Strike |
| Casting | `vPlaySpells()` draws slots, prepared chips and pinned spells on Play; `castOpts()` lists what a spell can be cast with (prepared slot, slot of a rank, focus point, innate use, archetype slot) and `castGo` spends it, adds a sustain reminder and optionally the buff effect; `heightText()` reads the Heightened lines for the chosen rank; `S.lastCast` holds one undo; `restGo` is the night's rest |
| Spells from choices | `grantSources()` collects feats, heritage and background with library `gs`; `grantState()` decides what's still open; `addGrantSpell()` files a spell in the right group and raises the focus pool; `archInfo()` derives archetype slots and proficiency from the Basic/Expert/Master Spellcasting feats; `spellProf()` is the single Remaster spell proficiency (highest of class, archetype, innate); `syncGrantTodo()` keeps one checklist line in step |
| Level-up | `lvPlan()` reads the class progression from the library (`prog` on class entries); `lvInit()` holds a draft in `character.lvl`; `applyLvl()` is a pure function used for both the review and confirming; `lvlUndo` keeps a snapshot for undo |
| Storage | `connect()` chooses Claude db, own server (`connectServer()` / `serverCol()`) or `localStorage`; `save()` debounces, `flush()` writes, `onSnap()` merges incoming changes (skipping characters with an edit still on its way) |
| Views | `vList`, `vChar`, `vPlay`, `vSheet`, `vRules`, `vEdit`, `vImport`, `vLogin`, `vOverlay`, `vLibCard`: functions that return HTML strings; `render()` replaces `#app` and `#sheet` (overlays) |
| Actions | `const A = {…}`: one handler per `data-a="…"` attribute, called by a single delegated click listener; after each action the page re-renders |

Conventions:

- **Escaping:** every user or library value goes through `esc()` before it joins HTML. Library descriptions use a tiny markup (`**bold**`, `• ` list items, `---`) that `md()` escapes first and then formats. No raw HTML from data is ever inserted.
- **Focus safety:** `render()` holds a re-render while a text field has focus (except forced renders after a click), so typing is never interrupted by incoming sync data.
- **Per-device preferences** (library filters) go in `localStorage`. Everything about a character, including folds and favourites, lives in the character document, so it syncs.
- **State** lives in the global object `S` (view, current tab, overlay and so on).

### Character document (abridged)

```js
{
  v: 1, id, name, ancestry, heritage, background, cls, level, keyAttr,
  attrs: {str, dex, con, int, wis, cha},          // modifiers
  hpAnc, hpCls, hpBonus, hpPerLvl, speed, hp, temp,
  prof: {perception, fortitude, reflex, will, classDC, unarmored, light, medium, heavy,
         unarmed, simple, martial, advanced, skills: {athletics: 2, …}},   // 0=U … 4=L
  lores: [{name, rank}],
  armor: {name, cat, ac, dexCap, pot, res, check, spd, str},
  shield: {on, name, ac, hard, max, bt, hp},
  weapons: [{name, cat, attr, die, striking, pot, dtype, dmgAttr, agile, traits, extra, dmgBonus, rank?,
             lib?, rl?,                // library entry; reload ('0' bows … '1'+ guns and crossbows)
             mu?: {die, dt, group, tr}, mode?: 'melee',   // combination weapons: the melee half, and which half is in use
             grip?: 2,                 // held in two hands (Two-Hand dX: the bigger die)
             load?: [null|''|itemId], ammo?}],         // per barrel: empty, normal ammo, special ammo; ammo for the next reload
  spell: {on, trad, attr, rank, slots: {1: {max, used}},
          list: [{name, rank, lib?, src?, g?: 'focus'|'innate'|'x', per?: 'day'|'will', used?, pin?}],
          prep?: {rank: [{name, lib?, cast}]},           // prepared casters: what's in each slot today (0 = cantrips)
          x?: {of, trad, attr, used: {rank: 0|1}},   // archetype spellcasting (slots computed from feats)
          done?: [source names marked "Not needed"],
          drained?,                                  // Drain Bonded Item used today
          blend?: {t: [[fromRank, toRank]], c: rank},  // Spell Blending trades (c: one slot for 2 cantrips)
          dailyFeat?},                               // Experimental Spellshaping: today's spellshape feat (lib id)
  focus: {max, cur, src?: [sources that raised the pool]},
  settings?: {hideHero, noAmmo}, sustain?: [{name, lib}],   // per-character settings; spells being sustained
  pinAct?: [{id, grp: 'in'|'out', sk?}],          // pinned actions on Play; sk = the skill it was pinned from (Sheet › Skills), shown with its bonus
  linked?: 1,                                     // a linked copy of a Pathbuilder import (no "Update from Pathbuilder")
  choice?: {way, thesis},                         // Gunslinger Way (lib id) and arcane thesis (name), when not found in feats
  focus: {max, cur}, hero,
  conds: [{k, v}], effects: [{id, key, name, mods: [{type, amt, tg}], until, left}],
  combat: {round, used: [bool], reaction, raised},
  feats: [{name, type, level, text, lib?}],
  items: [{id, name, qty, bulk, sec, store, note, fav, pin, lib?,
           charges?: {cur, max},               // a staff prepared today
           used?, oc?, broken?,                // wands: today's casting, overcharged today, broken
           spell?: {name, lib},                // the spell in a general wand or scroll
           daily?: {exp: [{name, rank}]},       // the staff prepared last: refills at Rest, giving up the same spells
           makeshift?, staff?: {spells: [{name, lib, rank}]}}],   // Staff Nexus makeshift staff
  sections: [{id, name}], stores: [{id, name, ignore, cap, self}],
  money: {pp, gp, sp, cp}, notes, languages,
  favs: [...], ui: {fold, gearOpen, favLib, recent}, updated
}
```

When you add a field, give it a default in `blank()`. `fix()` then fills it in for existing characters, and characters saved earlier keep loading.

## 7. Rules library

`public/lib/` is generated from the [Pathfinder 2e for Foundry VTT](https://github.com/foundryvtt/pf2e) dataset. Only entries with `publication.remaster === true` are included, and those are ORC-licensed.

| File | Contents |
|---|---|
| `rules.json` | Hand-written quick rules cards (`scripts/rules_cards.py`). |
| `conditions.json`, `actions.json`, `spells.json`, `feats.json`, `items.json`, `options.json` | Generated. `options.json` holds ancestries, heritages, backgrounds, classes and class features. |
| `about.json` | Source book titles (for the ORC attribution) and the dataset date. |

Entry format (short keys to keep the files small):

```
i id · n name · k kind · l level/rank · r rarity (absent = common) · tr traits[] · a actions ('1','2','3','r','f','1-3')
c category · s source book · d description (mini-markup) · m [[label, value], …] details
b Bulk (items) · tt traditions (spells) · fx {mods: [{type, tg, v: [[minRank, value], …]}], dur} (buff spells with numeric effects)
prog {hp, key, anc, cls, gen, skf, ski, ft: [[level, feature name], …]} (classes: feat and skill increase levels, class features)
gs {sp: [spell ids], innate, per, focus, list, pick: {n, c, tt}, arch: {step: dedication|basic|expert|master, of, trad, attr}} (feats, heritages, backgrounds and class features that give spells; read from the description text and its spell links)
start {att, def, sav, per, sk, add, cast} (classes: level 1 proficiencies, trained skills, extra skill count, spellcasting)
anc {hp, speed, size, b: [[options], …], f: [flaws], lang, addl} (ancestries) · her (heritages: ancestry name or '*' for versatile)
bg {b: [[options], …], sk, lore, feat} (backgrounds) · w {die, dice, dt, cat, range} (weapons) · ar {ac, dex, check, spd, str, cat} (armor) · sh [ac, hardness, hp, broken threshold] (shields)
```

The builder also turns Foundry's inline syntax into plain text: `@UUID`, `@Check`, `@Damage` (including level-scaling formulas), `@Template`, `[[/r …]]` and action glyphs.

Rebuild by hand:

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/foundryvtt/pf2e.git pf2
git -C pf2 sparse-checkout set packs/pf2e/{spells,conditions,feats,equipment,actions,ancestries,heritages,backgrounds,class-features,spell-effects,classes} static/lang
python3 scripts/buildlib.py pf2/packs/pf2e public/lib
python3 scripts/rules_cards.py public/lib
```

Or run **Actions › Update rules library › Run workflow**. It also runs on the 1st of every month, commits any changes, and starts a new image build.

## 8. CI/CD and releases

`.github/workflows/docker.yml`:

- **Triggers:** pushes to `main`, tags `v*`, pull requests (build only, no push), and manual runs.
- **Checks first (they gate the build):**
  - *Code checker:* `scripts/lint/check.sh`. Errors (unknown names, duplicate keys or functions, unreachable code…) fail; unused names are only warnings.
  - *App tests:* every browser test in `tests/` except the server ones, each in its own parallel job against `public/` served on port 8765.
  - *Server tests:* `test_server`, `test_admin`, `test_usage` and `test_firstadmin`, each on a fresh stack built from the checkout (`COMPOSE_FILE=docker-compose.yml:docker-compose.dev.yml`, `docker compose up --build --wait`). The server log is printed when one fails.
  - A failing test is run once more before the job fails (server tests on a fresh database, because of the sign-in rate limit), so a slow runner doesn't block a deploy. A real mistake fails twice.
  - `test_update` isn't in the pipeline (it needs two images with different build ids); run it by hand when touching the update notice.
- **Only when all checks pass:** the build job syntax-checks the server and validates the library JSON, then builds `linux/amd64` and `linux/arm64` with Buildx/QEMU and pushes to `ghcr.io/stootachtig/pathdo` using the workflow's `GITHUB_TOKEN`. There are no extra secrets.
- **Tags:** `latest` (default branch), `0.1.<run number>` (default branch), `sha-<short>`, `X.Y.Z` from `vX.Y.Z` tags, and `pr-N` (not pushed).

**Build numbers and automatic deploys.** Every build from `main` gets the tag `0.1.<n>`, where `n` is the workflow's run number, so it only goes up. The live site (pathdo.natpakker.nl) runs on Kubernetes with Argo CD, whose image updater follows the highest semver tag in GHCR. Each push to `main` is therefore deployed automatically, with no server-side change. Don't push `v*` tags of 0.2 or higher unless you mean to switch to manual releases: they would outrank the build numbers.

To make a manual release anyway:

```bash
git tag v1.0.0 && git push origin v1.0.0
```

Then pin it on a compose server with `PATHDOER_TAG=1.0.0` in `.env`.

**When a check fails** no image is built, so Argo CD keeps running the previous version and the live site is unaffected. The run shows a red cross in the Actions tab and GitHub emails whoever pushed (for the monthly library update: whoever last enabled that workflow). Fix and push again; for a library update that broke a test, the library commit is already on `main`, so the fix is a normal code change or a revert of that commit.

Deploying an update: `docker compose pull && docker compose up -d`. If the package is ever made private, servers need `docker login ghcr.io` with a token that has only `read:packages`.

## 9. Tests

`tests/` holds end-to-end tests: Python with Playwright and a headless Chromium.

```bash
pip install -r tests/requirements.txt && python -m playwright install chromium
```

| Test | What it covers |
|---|---|
| `test_app.py` | Combat numbers for a sample character, conditions, Shield Block, dying and wounded, Pathbuilder import, layouts, persistence (uses a fake Claude db) |
| `test_effects.py` | Shield buttons, buff effects and bonus stacking, favourites |
| `test_gear.py` | Gear sections, storage spots and Bulk, pinned gear, migration of old data |
| `test_library.py` | Library search (including typos), filters, cards, adding to the character, applying effects, Pathbuilder enrichment, the device-only fallback |
| `test_creator.py` | Level 1 character creator: ancestry/heritage/background/class pickers, boosts and flaws, skills count, background feat, spells, gear with money, drafts across reloads, review numbers |
| `test_grants.py` | Spells from feats and other choices: checklist line, "Spells from your choices" card, innate cantrip pick (heritage and ancestry feat), once-per-day innate spell and Play count, focus spell raising focus points, archetype spellcasting set-up and slots from Basic Spellcasting, Not needed |
| `test_casting.py` | Settings (hide hero points, per character), counters in spell pickers, preparing spells (wizard), pinned spells and prepared chips on Play, Cast with prepared slots, undo, heightened text, rest (HP, prepared spells back), spontaneous slots (bard), Cast and apply effect, sustain reminder |
| `test_strikes.py` | Item window layout (rules text, how many with − and +, pin on top; More settings folded), Fist Strike: asked in the creator Gear step, Add Fist Strike in Settings, kept last, Add as Strike on library weapons and in the item window (library weapon directly, custom item via Edit › Weapons), the gear Add buttons open a library picker with categories (weapons also become Strikes), Nothing found → custom item; Versatile X gets a damage type switch (`weapons[].vers = 1`); Deadly / Fatal (and Fatal Aim in two hands) get a Crit line; Two-Hand dX weapons get a 1 hand | 2 hands switch on Play (bigger die in two hands, 1 action to take it in two hands, free to let go; `weapons[].grip = 2`) |
| `test_actions.py` | Pinned actions on Play: pin from the library, the picker (your own feats first) and the Feats tab; In / Out of combat; skill bonus (Demoralize → Intimidation); Use spends actions or the reaction; folding, and In / Out of combat each fold on their own |
| `test_guns.py` | Gunslinger: choose a Way, the round 1 deed reminder, reload move and deeds; Shoot and Reload with loaded/empty, ammo counted from Gear (library rounds come in 10s), the Way's reload move, special ammo picked in the ammo window (falls back to normal when it runs out), Don't count ammo, out of ammo, combination weapon Gun/Melee (melee damage, critical fusion note), capacity weapons with one dot per barrel |
| `test_magic.py` | Wizard and magic items: choosing the arcane thesis; staves (prepare with charges from the highest rank, give up a prepared spell, cast with charges, cantrips free, undo, refills the same way at Rest, makeshift staff only from given-up spells); scrolls (choose the spell, renamed, used up: struck through on Play and in Gear); wands (daily casting, overcharge, flat check, broken and repaired); Drain Bonded Item; rest; Staff Nexus makeshift staff; Spell Blending (2 slots for a higher one, a slot for 2 cantrips); Spell Substitution; Experimental Spellshaping; Drain Familiar |
| `test_exemplar.py` | Exemplar: adding ikons, Shift Immanence (free once at initiative, then 1 action), immanence in the numbers (+2 spirit on the linked Strike, +1 status to attacks, +10 Speed), transcendence returns the spark, imbued ikon feats |
| `test_usage.py` | Self-hosted: usage counting with GoatCounter. Admin › Usage saves the address (wrong ones refused), counting starts when the app is next opened, screens and feature use are counted (never names, usernames or typed text), a screen counts once while you stay on it, "Don't count my usage" per device, the sign-in line, and an empty address turns it off. GoatCounter is never contacted: the test answers its requests. Needs a fresh server like `test_admin` (port 8092) |
| `test_skills.py` | Sheet › Skills: tapping a skill (Perception too) shows its actions from the Player Core list (`SKILL_ACTS`), grouped (In combat, Moving around, Talking, Out of combat), with costs, "Trained" marks (greyed "Needs Trained" when untrained, still pinnable) and your own skill feats (by their Prerequisites); one open at a time; pinning puts the action on Play with the skill it came from and your bonus (`pinAct[].sk`), talk/out actions go to Out of combat; unpinning |
| `test_link.py` | Link a Pathbuilder import to the rules library (`lkRows`, `lkBuild`, `vLink`): offer on the Sheet (Not now → Settings), review with exact / adjusted (runes, "Clothing (Explorer's)" word order) / choice words merged into their feat (Electricity → Energized Spark (Electricity)) / duplicates and your heritage removed / kept as is; feats only match feats, features and actions (Darkvision isn't the spell); Change a match or keep it unlinked; numbers that change (Rapier → finesse); a linked copy (`linked: 1`, no Pathbuilder update) while the original stays |
| `test_hands.py` | A shield needs a free hand: Raise Shield and Raise to block warn (two taps) while a weapon is held in two hands, and 2 hands warns while the shield is raised; persistent damage asks amount and type (`conds[]` entry `{k:'persistent damage', amt, dt}`, one per type), Next turn opens the End of your turn reminder (Take damage, Ended per entry, Still on · done) |
| `test_errors.py` | Errors don't freeze the app: a red bar ("Something went wrong") with Copy details (error, screen, device; never character data), Close and Reload; an error while drawing the screen shows the bar and the app keeps working (`render` wraps `renderNow` in try/catch; `window` error and unhandledrejection listeners) |
| `test_firstadmin.py` | A fresh stack with `INVITE_CODE=dragon` and no `ADMIN_USERS` (port 8093): the first account is admin right away, the second isn't; with accounts but no admin the oldest becomes admin at start (logged); once any admin exists nothing changes |
| `test_update.py` | Self-hosted: the "new version available" notice after the server is updated (needs two local images with different `BUILD_ID`) |
| `test_wake.py` | Keep-screen-on button on Play (Screen Wake Lock, with a stand-in lock): on/off, taken again when the app is visible again, remembered per device, message when the browser refuses |
| `test_spells.py` | Per-class spell counts (repertoire, spellbook, familiar, dirge, prepared casters), spells-per-day tables, new spells during level-up and the checklist line for unpicked spells |
| `test_levelup.py` | Level-up guide: plan per class, HP, feat pickers, proficiency suggestions, skill increase, partial boosts, drafts, to-dos, undo, update from Pathbuilder |
| `test_server.py` | The real container stack: accounts, invite code, sync between two browsers, export and import, user isolation, restart persistence, admin CLI |
| `test_admin.py` | A fresh stack with `ADMIN_USERS=boss` and no `INVITE_CODE`: first account without code, one-time invites (link prefill, single use, switched off, expired), accounts list, password reset with forced change, Account screen, admin rights, account removal, admin API access control |

Run the front-end tests against a static server:

```bash
(cd public && python3 -m http.server 8765 &)
python3 tests/test_app.py      # likewise test_effects.py, test_gear.py, test_library.py
```

Run the server test against a running stack. It uses the invite code `dragon` and expects the stack on port 8090:

```bash
# .env: INVITE_CODE=dragon, COOKIE_SECURE=false, PATHDOER_PORT=8090
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
COMPOSE_DIR=. python3 tests/test_server.py
```

The admin test needs an empty database (`docker compose down -v` first) and `.env` with `ADMIN_USERS=boss`, an empty `INVITE_CODE` and `PATHDOER_PORT=8091`:

```bash
SERVER_URL=http://localhost:8091/ COMPOSE_DIR=. python3 tests/test_admin.py
```

Run each server test once per start of the stack: the sign-in rate limit (20 attempts per 10 minutes) trips if you repeat them back to back.

Optional environment variables: `APP_URL`, `SERVER_URL`, `COMPOSE_DIR`, `OUT_DIR` (screenshots), and `CHROME` (path to a Chrome binary; otherwise Playwright's Chromium is used).

## 10. Operations

- **Backups:** `docker compose exec -T db pg_dump -U pathdoer pathdoer > backup.sql`. Restore with `psql` (see README). Players can also export their own characters from the app.
- **Reverse proxy:** terminate TLS in front of port 8080 and forward `X-Forwarded-For` (used by the rate limiter). The app needs no special paths or websockets.
- **Scaling:** run one app instance per database. The rate limiter is in memory, while sessions and data are in Postgres, so more instances would work but would each keep their own rate limit.
- **Logs:** to stdout (sign-ups, start-up, errors): `docker compose logs -f app`.

## 11. Known limitations and ideas

- No e-mail or self-service password reset: an admin resets passwords on the Admin screen.
- Sync is polling-based (15 s); live push (SSE or websockets) would make it instant.
- Last writer wins per character; there's no merge of edits made at the same moment.
- Pathbuilder exports don't include armor penalties or item Bulk; players check these under Edit after importing.
- Level-up guide: proficiency upgrades are suggested by reading the class feature text (the dataset has no structured data for them), so players confirm them. Feat prerequisites are only checked for skill ranks.
- Planned: a rest button (restore HP, slots and daily items) and more rules automation.

## 12. Licensing

The rules content is Pathfinder Second Edition Remaster material under the ORC License. The app shows the ORC notice and attribution under **Rules › About the library**, and they are repeated in the README. Path-Doer is not published, endorsed or approved by Paizo. Keep the notice and attribution if you redistribute.

## Usage counting (GoatCounter)

Self-hosted only, and off until an admin enters a GoatCounter address in **Admin › Usage** (stored in the `settings` table, no deploy change needed).
The front-end (`gcSend`, `gcScreen`, `gcAct` in `index.html`) then counts:

- **screens** as pages: `/sign-in`, `/characters`, `/play`, `/sheet/<tab>`, `/rules`, `/create`, `/level-up`, `/edit`, `/settings`, `/admin` … (once per screen while you stay on it)
- **features** as events, from a fixed list of button actions (`GC_EV`): new character, level-up finished, cast (and from a staff, wand or scroll), rest, next turn, conditions, effects, pinned actions and gear, gun buttons, Exemplar spark, wizard thesis options, library "add" buttons, settings switches; a rules search once per visit

Never sent: usernames, character names, anything typed (search text included). No cookies. Counting is skipped in the Claude artifact, in automated browsers (unless `window.PD_GC_TEST`), on devices with **Settings › Don't count my usage**, and until the app is reopened after the address changes (the page's CSP only allows the address it was loaded with). Requests go straight from the browser to GoatCounter's `/count` endpoint (`sendBeacon`, `fetch` as fallback); a failure is ignored.

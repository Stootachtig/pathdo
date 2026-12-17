# Path-Doer

A Pathfinder Second Edition (Remaster) companion app for players: character sheet, combat tracker (HP, shield, actions, conditions, buffs) and a searchable rules library. Works on phone, tablet and laptop, and can be installed as an app on Android.

This repository builds a Docker image that runs the app with its own accounts and a Postgres database.

## Run it

You need Docker with the compose plugin, and a reverse proxy with https in front of it (Nginx, Caddy, Traefik, Synology, …). https is needed to install the app on Android.

```bash
mkdir path-doer && cd path-doer
curl -O https://raw.githubusercontent.com/Stootachtig/pathdo/main/docker-compose.yml
curl -o .env https://raw.githubusercontent.com/Stootachtig/pathdo/main/.env.example
nano .env                      # set POSTGRES_PASSWORD (and later ADMIN_USERS)
docker compose up -d
```

The app listens on port `8080` (change with `PATHDOER_PORT`). Point your reverse proxy at it.

### Accounts and admins

1. Open the app and create your own account. On a new, empty server the first account needs no code, and it becomes admin right away: you see an **Admin** button on the character list.
2. Optional: put your username in `ADMIN_USERS` in `.env` and run `docker compose up -d`. Those accounts are always admin and can't be demoted in the app. (A server that has accounts but no admin at all makes its oldest account admin when it starts.)
3. On the Admin screen:
   - **Invites:** make one-time invite links. Each works once and expires after `INVITE_DAYS` days (default 14). You can switch off unused ones.
   - **Accounts:** see every account (characters, joined, last seen, which invite they used).
     - **Reset password** gives a temporary password; the player chooses their own at next sign-in.
     - **Make admin / Remove admin** hands out admin rights.
     - **Remove** deletes an account and its characters.

Players change their own password under **Account** on the character list.

### Settings (`.env`)

| Setting | What it does |
|---|---|
| `POSTGRES_PASSWORD` | Database password, used only between the app and the database. |
| `ADMIN_USERS` | Usernames that are always admin, comma separated. More admins can be made on the Admin screen. |
| `INVITE_CODE` | Optional shared code anyone can use to sign up. Empty = sign up only with one-time invites from the Admin screen. |
| `INVITE_DAYS` | Days a one-time invite stays usable (default 14). |
| `OPEN_SIGNUP` | `true` = anyone with the address can sign up without a code. Default `false`. |
| `ALLOW_SIGNUP` | `false` stops new accounts; existing users can still sign in. |
| `COOKIE_SECURE` | `true` behind https (default). `false` only for testing over plain http. |
| `PATHDOER_PORT` | Port on the host. |
| `PATHDOER_TAG` | Image version: `latest`, `sha-xxxxxxx`, or a release like `1.2.0`. |

### Data

All accounts and characters live in Postgres, in the Docker volume `pathdoer-db`. Updating or recreating the app container does not touch it.

Backup and restore:

```bash
docker compose exec -T db pg_dump -U pathdoer pathdoer > pathdoer-backup.sql
docker compose exec -T db psql -U pathdoer pathdoer < pathdoer-backup.sql
```

Players can also export their own characters from the app (character list › Export all characters) and import them elsewhere, including into the Claude version of Path-Doer.

### Updating

Every push to `main` builds a new image automatically (GitHub Actions › "Build and publish image"), tagged `latest`, `sha-<commit>` and a build number `0.1.<n>` that goes up with every build. Tools that follow the highest version number (for example Argo CD Image Updater with its default semver strategy) deploy each build on their own. With Docker compose, update by hand:

```bash
docker compose pull && docker compose up -d
```

### Admin tasks from the command line

Everything below can also be done on the Admin screen in the app.

```bash
docker compose exec app node server/admin.js list
docker compose exec app node server/admin.js reset-password <username> <new-password>
docker compose exec app node server/admin.js delete-user <username>
docker compose exec app node server/admin.js make-admin <username>
docker compose exec app node server/admin.js remove-admin <username>
```

## Pulling the image (registry access)

Images are published to `ghcr.io/stootachtig/pathdo` (amd64 and arm64).

The package is currently **public**, so `docker compose pull` works without logging in.

If you make it private (GitHub › your profile › Packages › pathdo › Package settings › Change visibility), the server needs read access: create a GitHub personal access token (classic) with only the `read:packages` scope (GitHub › Settings › Developer settings › Personal access tokens), then on the server run `echo <token> | docker login ghcr.io -u <github-username> --password-stdin`.

## For developers

See **[docs/DEVELOPING.md](docs/DEVELOPING.md)**: architecture, local setup, configuration, REST API, data model, rules library build, CI/CD, tests and operations.

## How it's built

| Path | What |
|---|---|
| `public/index.html` | The app (the same file also runs as a Claude artifact). |
| `public/lib/*.json` | The rules library. |
| `public/sw.js`, `public/manifest.webmanifest`, `public/icons/` | Installable app and offline support. |
| `server/server.js` | Serves the app; accounts, sessions and character storage in Postgres. |
| `server/admin.js` | Admin command line. |
| `scripts/` | Builds the rules library. |
| `tests/` | End-to-end browser tests (Playwright). |
| `docker-compose.dev.yml` | Local development: build from source. |
| `.github/workflows/docker.yml` | Builds and publishes the image on every push to `main` and on tags `v*`. |
| `.github/workflows/library.yml` | Monthly (or manual) refresh of the rules library; commits changes and starts a new image build. |

Run locally without Docker: start a Postgres, set `PGHOST`, `PGUSER`, `PGPASSWORD`, `PGDATABASE` (or `DATABASE_URL`), then `npm ci && COOKIE_SECURE=false npm start`.

## Rules content and license

The library contains only Pathfinder Second Edition **Remaster** content published under the ORC License, taken from the dataset of the Pathfinder 2e for Foundry VTT volunteer team. The quick rules cards are summaries written for Path-Doer. The app shows the ORC notice and attribution under Rules › About the library.

Path-Doer is not published, endorsed or approved by Paizo. Pathfinder is a trademark of Paizo Inc.

**ORC Notice:** This product is licensed under the ORC License held in the Library of Congress at TX 9-307-067 and available online at various locations including www.azoralaw.com/orclicense, www.gencon.com/orclicense, and others. All warranties are disclaimed as set forth therein.

**Reserved Material:** elements that are not rules, such as names of places, deities, characters and lore, are not licensed under the ORC License.

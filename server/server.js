'use strict';
// Path-Doer server: serves the app and the rules library, and stores each user's characters in Postgres.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const zlib = require('node:zlib');
const { Pool } = require('pg');

const PORT = Number(process.env.PORT) || 8080;
const PUB = path.join(__dirname, '..', 'public');
const INVITE = process.env.INVITE_CODE || '';
const SIGNUP = (process.env.ALLOW_SIGNUP || 'true').toLowerCase() !== 'false';
// Without a shared code, sign-up needs a one-time invite unless OPEN_SIGNUP=true.
const OPEN = (process.env.OPEN_SIGNUP || 'false').toLowerCase() === 'true';
// Usernames that are always admin (comma separated). More admins can be made in the app.
const ADMINS = String(process.env.ADMIN_USERS || '').split(',').map(x => x.trim().toLowerCase()).filter(Boolean);
const INVITE_DAYS = Number(process.env.INVITE_DAYS) || 14;
const SECURE = (process.env.COOKIE_SECURE || 'false').toLowerCase() === 'true';
const BUILD = process.env.BUILD_ID || 'dev';
const SESSION_DAYS = Number(process.env.SESSION_DAYS) || 180;
const MAX_BODY = 1024 * 1024;

// Connection: DATABASE_URL, or the standard PGHOST / PGUSER / PGPASSWORD / PGDATABASE / PGPORT variables.
const pool = new Pool(process.env.DATABASE_URL ? { connectionString: process.env.DATABASE_URL } : {});
pool.on('error', e => console.error('db pool error', e.message));

const log = (...a) => console.log(new Date().toISOString(), ...a);

// ---------- database ----------
// A server needs at least one admin. When there is none (a server set up before admins existed, or without
// ADMIN_USERS), the oldest account becomes admin: normally the person who set the server up. Runs at start and
// after each sign-up, so the very first account on a new server is admin right away. Once any admin exists it does nothing.
async function ensureAdmin() {
  const r = await pool.query(`update users set is_admin = true
    where id = (select id from users order by created_at, id limit 1) and not exists (select 1 from users where is_admin)
    returning username`);
  if (r.rows[0]) log(`no admin yet: ${r.rows[0].username} (the oldest account) is now admin`);
}

async function migrate() {
  for (let i = 1; ; i++) {
    try { await pool.query('select 1'); break; }
    catch (e) {
      if (i >= 60) throw e;
      log(`waiting for database (${e.message})`);
      await new Promise(r => setTimeout(r, 2000));
    }
  }
  await pool.query(`
    create table if not exists users (
      id serial primary key,
      username text not null unique,
      pass text not null,
      created_at timestamptz not null default now()
    );
    create table if not exists sessions (
      token text primary key,
      user_id int not null references users(id) on delete cascade,
      expires_at timestamptz not null
    );
    create sequence if not exists character_rev;
    create table if not exists characters (
      user_id int not null references users(id) on delete cascade,
      id text not null,
      data jsonb,
      deleted boolean not null default false,
      rev bigint not null default nextval('character_rev'),
      updated_at timestamptz not null default now(),
      primary key (user_id, id)
    );
    create index if not exists characters_rev on characters (user_id, rev);
    alter table users add column if not exists is_admin boolean not null default false;
    alter table users add column if not exists must_change boolean not null default false;
    alter table users add column if not exists last_seen timestamptz;
    alter table users add column if not exists invited_with text;
    create table if not exists invites (
      code text primary key,
      note text not null default '',
      created_by int references users(id) on delete set null,
      created_at timestamptz not null default now(),
      expires_at timestamptz not null,
      used_by int references users(id) on delete set null,
      used_name text,
      used_at timestamptz,
      revoked boolean not null default false
    );
    create table if not exists settings (
      key text primary key,
      value text not null default ''
    );
  `);
  await loadSettings();
  if (ADMINS.length) await pool.query('update users set is_admin = true where lower(username) = any($1) and not is_admin', [ADMINS]);
  await ensureAdmin();
  await pool.query('delete from sessions where expires_at < now()');
}

// ---------- passwords and sessions ----------
function hashPass(pw) {
  const salt = crypto.randomBytes(16);
  const h = crypto.scryptSync(pw, salt, 64, { N: 16384, r: 8, p: 1 });
  return `scrypt$${salt.toString('base64')}$${h.toString('base64')}`;
}
function checkPass(pw, stored) {
  const [kind, s, h] = String(stored).split('$');
  if (kind !== 'scrypt' || !s || !h) return false;
  const want = Buffer.from(h, 'base64');
  const got = crypto.scryptSync(pw, Buffer.from(s, 'base64'), want.length, { N: 16384, r: 8, p: 1 });
  return crypto.timingSafeEqual(want, got);
}
const DUMMY = hashPass(crypto.randomBytes(12).toString('hex'));
// Invite codes and temporary passwords: no look-alike characters (0/O, 1/I/L).
const ABC = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
const WORDS = ['WOLF', 'BEAR', 'HAWK', 'TOAD', 'LYNX', 'NEWT', 'CROW', 'DEER', 'MOTH', 'BOAR', 'GOAT', 'SEAL', 'ORCA', 'IBIS', 'MOLE', 'FROG', 'RUNE', 'TOME', 'HELM', 'BOLT', 'AXE', 'BOW', 'GEM', 'ORB', 'WAND', 'LUTE', 'KEEP', 'TOWER', 'EMBER', 'FROST', 'STORM', 'STONE'];
const rnd = n => Array.from(crypto.randomBytes(n), b => ABC[b % ABC.length]).join('');
const newInviteCode = () => WORDS[crypto.randomInt(WORDS.length)] + '-' + rnd(4);
const tempPassword = () => rnd(4) + '-' + rnd(4) + '-' + rnd(4);
const normCode = c => String(c || '').trim().toUpperCase().replace(/\s+/g, '');

function cookies(req) {
  const out = {};
  for (const part of String(req.headers.cookie || '').split(';')) {
    const i = part.indexOf('=');
    if (i > 0) { try { out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim()); } catch { /* a broken cookie is ignored */ } }
  }
  return out;
}
function sessionCookie(token, maxAge) {
  return `pd_session=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAge}${SECURE ? '; Secure' : ''}`;
}
async function currentUser(req) {
  const t = cookies(req).pd_session;
  if (!t || !/^[a-f0-9]{64}$/.test(t)) return null;
  const r = await pool.query('select u.id, u.username, u.is_admin, u.must_change, u.last_seen from sessions s join users u on u.id = s.user_id where s.token = $1 and s.expires_at > now()', [t]);
  const u = r.rows[0];
  if (!u) return null;
  if (ADMINS.includes(u.username.toLowerCase()) && !u.is_admin) { u.is_admin = true; await pool.query('update users set is_admin = true where id = $1', [u.id]); }
  if (!u.last_seen || Date.now() - u.last_seen.getTime() > 3600e3) await pool.query('update users set last_seen = now() where id = $1', [u.id]);
  return u;
}
async function startSession(res, userId) {
  const token = crypto.randomBytes(32).toString('hex');
  await pool.query(`insert into sessions (token, user_id, expires_at) values ($1, $2, now() + ($3 || ' days')::interval)`, [token, userId, String(SESSION_DAYS)]);
  res.setHeader('Set-Cookie', sessionCookie(token, SESSION_DAYS * 86400));
}

// simple brute-force brake for sign-in and sign-up
// The proxy in front (Kubernetes ingress) adds the real address at the end of X-Forwarded-For;
// earlier entries can be typed by anyone, so only the last one counts.
const attempts = new Map();
function limited(req) {
  const ip = String(req.headers['x-forwarded-for'] || req.socket.remoteAddress || '').split(',').pop().trim();
  const now = Date.now();
  const a = (attempts.get(ip) || []).filter(t => now - t < 10 * 60 * 1000);
  a.push(now); attempts.set(ip, a);
  if (attempts.size > 10000) attempts.clear();
  return a.length > 20;
}

// ---------- settings kept in the database (changed by admins in the app) ----------
// goatcounter: the address of the GoatCounter site that counts usage (empty = no counting).
// Re-read every minute so all copies of the server agree after an admin changes it.
const settings = { goatcounter: '' };
async function loadSettings() {
  const r = await pool.query('select key, value from settings');
  for (const row of r.rows) if (row.key in settings) settings[row.key] = row.value;
}
setInterval(() => loadSettings().catch(e => log('settings reload failed', e.message)), 60e3).unref();
// Only a plain https address of a site is accepted, e.g. https://pathdo.goatcounter.com
function goatcounterOrigin(v) {
  const t = String(v || '').trim();
  if (!t) return '';
  let u; try { u = new URL(/^https?:\/\//i.test(t) ? t : 'https://' + t); } catch { return null; }
  if (u.protocol !== 'https:' || u.username || u.password || !/^[a-z0-9.-]+$/i.test(u.hostname) || !u.hostname.includes('.')) return null;
  return u.origin.toLowerCase();
}

// ---------- http helpers ----------
function secHeaders() {
  const gc = settings.goatcounter ? ' ' + settings.goatcounter : '';
  return {
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'same-origin',
    'X-Frame-Options': 'SAMEORIGIN',
    'Content-Security-Policy': `default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:${gc}; connect-src 'self' https://fonts.googleapis.com https://fonts.gstatic.com${gc}; manifest-src 'self'; worker-src 'self'; frame-ancestors 'self'`
  };
}
function send(res, status, body, type = 'application/json; charset=utf-8', extra = {}) {
  const data = typeof body === 'string' || Buffer.isBuffer(body) ? body : JSON.stringify(body);
  res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store', ...secHeaders(), ...extra });
  res.end(data);
}
const fail = (res, status, error) => send(res, status, { error });
function readJson(req) {
  return new Promise((resolve, reject) => {
    let size = 0; const chunks = [];
    req.on('data', c => { size += c.length; if (size > MAX_BODY) { reject(Object.assign(new Error('too large'), { status: 413 })); req.destroy(); } else chunks.push(c); });
    req.on('end', () => { try { resolve(chunks.length ? JSON.parse(Buffer.concat(chunks).toString('utf8')) : {}); } catch { reject(Object.assign(new Error('bad json'), { status: 400 })); } });
    req.on('error', reject);
  });
}

// ---------- static files (compressed and cached in memory) ----------
const TYPES = { '.html': 'text/html; charset=utf-8', '.json': 'application/json; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.webmanifest': 'application/manifest+json', '.png': 'image/png', '.svg': 'image/svg+xml', '.ico': 'image/x-icon', '.txt': 'text/plain; charset=utf-8' };
const SERVER_HEAD = `<link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#121419"><link rel="icon" href="/icons/icon-192.png"><link rel="apple-touch-icon" href="/icons/icon-192.png"><script>window.PD_SERVER=true;window.PD_BUILD=${JSON.stringify(BUILD)};if('serviceWorker' in navigator)addEventListener('load',function(){navigator.serviceWorker.register('/sw.js').catch(function(){})});</script>`;
const cache = new Map();
function loadStatic(rel) {
  if (cache.has(rel)) return cache.get(rel);
  const file = path.join(PUB, rel);
  if (!file.startsWith(PUB + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) return null;
  let raw = fs.readFileSync(file);
  if (rel === 'index.html') raw = Buffer.from(raw.toString('utf8').replace('<!--PD_SERVER-->', SERVER_HEAD));
  if (rel === 'sw.js') raw = Buffer.from(raw.toString('utf8').replace(/__BUILD__/g, BUILD));
  const ext = path.extname(rel);
  const entry = { raw, gz: /\.(html|json|js|webmanifest|svg|txt)$/.test(ext) ? zlib.gzipSync(raw, { level: 9 }) : null, type: TYPES[ext] || 'application/octet-stream', etag: '"' + crypto.createHash('sha1').update(raw).digest('base64').slice(0, 20) + '"' };
  cache.set(rel, entry);
  return entry;
}
function serveStatic(req, res, rel) {
  const f = loadStatic(rel);
  if (!f) return false;
  const hdr = { 'Content-Type': f.type, ETag: f.etag, Vary: 'Accept-Encoding', ...secHeaders(),
    'Cache-Control': rel.startsWith('icons/') ? 'public, max-age=86400' : 'no-cache' };
  if (req.headers['if-none-match'] === f.etag) { res.writeHead(304, hdr); res.end(); return true; }
  const gz = f.gz && /\bgzip\b/.test(String(req.headers['accept-encoding'] || ''));
  if (gz) hdr['Content-Encoding'] = 'gzip';
  res.writeHead(200, hdr);
  res.end(req.method === 'HEAD' ? undefined : gz ? f.gz : f.raw);
  return true;
}

// ---------- API ----------
const ID_RE = /^[A-Za-z0-9_-]{1,64}$/;
const USER_RE = /^[A-Za-z0-9_.-]{3,32}$/;

async function api(req, res, url) {
  const p = url.pathname;
  // state-changing calls must come from the app itself (custom header blocks cross-site form posts)
  if (req.method !== 'GET' && req.headers['x-pd'] !== '1') return fail(res, 403, 'Missing app header.');

  if (p === '/api/config' && req.method === 'GET') return send(res, 200, { signup: SIGNUP, invite: !!INVITE || (!OPEN && !(await emptyServer())), build: BUILD, count: settings.goatcounter });

  if (p === '/api/register' && req.method === 'POST') {
    if (limited(req)) return fail(res, 429, 'Too many attempts. Try again in a few minutes.');
    if (!SIGNUP) return fail(res, 403, 'New accounts are switched off on this server.');
    const b = await readJson(req);
    const username = String(b.username || '').trim(), password = String(b.password || '');
    const given = String(b.invite || '').trim();
    if (!USER_RE.test(username)) return fail(res, 400, 'Username: 3 to 32 letters, digits, dots, dashes or underscores.');
    if (password.length < 8) return fail(res, 400, 'Password: at least 8 characters.');
    const shared = INVITE && given === INVITE;
    // the very first account on a new server needs no code (there is nobody yet to make invites)
    const needCode = !!INVITE || (!OPEN && !(await emptyServer()));
    // sign-in ignores upper/lower case, so "Bob" and "bob" can't both exist
    if ((await pool.query('select 1 from users where lower(username) = lower($1)', [username])).rows[0]) return fail(res, 409, 'That username is taken.');
    const client = await pool.connect();
    try {
      await client.query('begin');
      const r = await client.query('insert into users (username, pass, is_admin) values ($1, $2, $3) on conflict (username) do nothing returning id', [username, hashPass(password), ADMINS.includes(username.toLowerCase())]);
      if (!r.rows[0]) { await client.query('rollback'); return fail(res, 409, 'That username is taken.'); }
      let used = '';
      if (needCode && !shared) {
        const code = normCode(given);
        const u = await client.query(`update invites set used_by = $1, used_name = $2, used_at = now()
          where code = $3 and used_by is null and used_at is null and not revoked and expires_at > now() returning code`, [r.rows[0].id, username, code]);
        if (!u.rows[0]) {
          await client.query('rollback');
          const why = code ? await pool.query('select used_at, revoked, expires_at < now() as expired from invites where code = $1', [code]) : { rows: [] };
          const w = why.rows[0];
          return fail(res, 403, !w ? 'That invite code is not right.' : w.used_at ? 'That invite code has already been used.' : w.revoked ? 'That invite code has been switched off.' : 'That invite code has expired. Ask for a new one.');
        }
        used = code;
      }
      if (used || shared) await client.query('update users set invited_with = $1 where id = $2', [used || 'shared code', r.rows[0].id]);
      await client.query('commit');
      await ensureAdmin();
      await startSession(res, r.rows[0].id);
      log('new user', username, used ? 'invite ' + used : shared ? 'shared code' : 'open sign-up');
      return send(res, 200, { username, ...(await meInfo(r.rows[0].id)) });
    } catch (e) { await client.query('rollback').catch(() => {}); throw e; } finally { client.release(); }
  }

  if (p === '/api/login' && req.method === 'POST') {
    if (limited(req)) return fail(res, 429, 'Too many attempts. Try again in a few minutes.');
    const b = await readJson(req);
    const r = await pool.query('select id, username, pass from users where lower(username) = lower($1)', [String(b.username || '').trim()]);
    const u = r.rows[0];
    // an unknown name takes as long as a wrong password, so sign-in doesn't reveal which names exist
    if (!u) { checkPass(String(b.password || ''), DUMMY); return fail(res, 401, 'Wrong username or password.'); }
    if (!checkPass(String(b.password || ''), u.pass)) return fail(res, 401, 'Wrong username or password.');
    await startSession(res, u.id);
    return send(res, 200, { username: u.username, ...(await meInfo(u.id)) });
  }

  if (p === '/api/logout' && req.method === 'POST') {
    const t = cookies(req).pd_session;
    if (t) await pool.query('delete from sessions where token = $1', [t]);
    return send(res, 200, { ok: true }, undefined, { 'Set-Cookie': sessionCookie('', 0) });
  }

  const user = await currentUser(req);
  if (!user) return fail(res, 401, 'Please sign in.');

  if (p === '/api/me' && req.method === 'GET') return send(res, 200, { username: user.username, admin: user.is_admin, mustChange: user.must_change });
  if (p.startsWith('/api/admin/')) {
    if (!user.is_admin) return fail(res, 403, 'Only admins can do that.');
    return await adminApi(req, res, p, user);
  }

  if (p === '/api/chars' && req.method === 'GET') {
    const since = /^\d+$/.test(url.searchParams.get('since') || '') ? url.searchParams.get('since') : '0';
    const r = await pool.query('select id, data, deleted, rev from characters where user_id = $1 and rev > $2 order by rev', [user.id, since]);
    const rev = r.rows.reduce((m, x) => (BigInt(x.rev) > BigInt(m) ? String(x.rev) : m), since);
    return send(res, 200, { rev, chars: r.rows.map(x => ({ id: x.id, deleted: x.deleted, data: x.deleted ? null : x.data })) });
  }

  const m = p.match(/^\/api\/chars\/([^/]+)$/);
  if (m) {
    const id = decodeURIComponent(m[1]);
    if (!ID_RE.test(id)) return fail(res, 400, 'Bad character id.');
    if (req.method === 'PUT') {
      const data = await readJson(req);
      if (!data || typeof data !== 'object' || Array.isArray(data)) return fail(res, 400, 'Expected a character.');
      await pool.query(`insert into characters (user_id, id, data, deleted, rev, updated_at) values ($1, $2, $3, false, nextval('character_rev'), now())
        on conflict (user_id, id) do update set data = excluded.data, deleted = false, rev = nextval('character_rev'), updated_at = now()`, [user.id, id, data]);
      return send(res, 200, { ok: true });
    }
    if (req.method === 'DELETE') {
      await pool.query(`update characters set data = null, deleted = true, rev = nextval('character_rev'), updated_at = now() where user_id = $1 and id = $2`, [user.id, id]);
      return send(res, 200, { ok: true });
    }
  }

  if (p === '/api/account' && req.method === 'POST') { // change password
    const b = await readJson(req);
    const r = await pool.query('select pass from users where id = $1', [user.id]);
    if (!checkPass(String(b.old || ''), r.rows[0].pass)) return fail(res, 401, 'Current password is wrong.');
    if (String(b.password || '').length < 8) return fail(res, 400, 'Password: at least 8 characters.');
    if (String(b.password) === String(b.old)) return fail(res, 400, 'Choose a password that differs from the current one.');
    await pool.query('update users set pass = $1, must_change = false where id = $2', [hashPass(String(b.password)), user.id]);
    const t = cookies(req).pd_session;
    await pool.query('delete from sessions where user_id = $1 and token <> $2', [user.id, t]); // sign out other devices
    return send(res, 200, { ok: true });
  }

  return fail(res, 404, 'Not found.');
}

async function emptyServer() {
  const r = await pool.query('select exists (select 1 from users) as any');
  return !r.rows[0].any;
}
async function meInfo(id) {
  const r = await pool.query('select is_admin, must_change from users where id = $1', [id]);
  return { admin: r.rows[0].is_admin, mustChange: r.rows[0].must_change };
}

// ---------- admin API (admins only) ----------
async function adminApi(req, res, p, me) {
  if (p === '/api/admin/settings' && req.method === 'GET') return send(res, 200, { goatcounter: settings.goatcounter });
  if (p === '/api/admin/settings' && req.method === 'PUT') {
    const b = await readJson(req);
    const gc = goatcounterOrigin(b.goatcounter);
    if (gc === null) return fail(res, 400, 'Use the address of your GoatCounter site, like https://pathdo.goatcounter.com');
    await pool.query("insert into settings (key, value) values ('goatcounter', $1) on conflict (key) do update set value = excluded.value", [gc]);
    settings.goatcounter = gc;
    log(`usage counting ${gc ? 'set to ' + gc : 'turned off'} by ${me.username}`);
    return send(res, 200, { goatcounter: gc });
  }
  if (p === '/api/admin/users' && req.method === 'GET') {
    const r = await pool.query(`select u.id, u.username, u.is_admin, u.created_at, u.last_seen, u.invited_with, u.must_change,
        count(c.id) filter (where not c.deleted) as characters
      from users u left join characters c on c.user_id = u.id group by u.id order by lower(u.username)`);
    return send(res, 200, { users: r.rows.map(x => ({ id: x.id, username: x.username, admin: x.is_admin, fixedAdmin: ADMINS.includes(x.username.toLowerCase()),
      created: x.created_at, lastSeen: x.last_seen, invite: x.invited_with || '', characters: Number(x.characters), mustChange: x.must_change, me: x.id === me.id })) });
  }
  let m = p.match(/^\/api\/admin\/users\/(\d+)(?:\/(reset|admin))?$/);
  if (m) {
    const id = Number(m[1]), act = m[2];
    const t = await pool.query('select id, username, is_admin from users where id = $1', [id]);
    const target = t.rows[0];
    if (!target) return fail(res, 404, 'That account no longer exists.');
    if (act === 'reset' && req.method === 'POST') {
      if (target.id === me.id) return fail(res, 400, 'Change your own password under Account.');
      const pw = tempPassword();
      await pool.query('update users set pass = $1, must_change = true where id = $2', [hashPass(pw), id]);
      await pool.query('delete from sessions where user_id = $1', [id]);
      log('admin', me.username, 'reset password of', target.username);
      return send(res, 200, { username: target.username, password: pw });
    }
    if (act === 'admin' && req.method === 'POST') {
      const b = await readJson(req);
      const on = !!b.admin;
      if (!on && ADMINS.includes(target.username.toLowerCase())) return fail(res, 400, 'This admin is set in the server settings (ADMIN_USERS).');
      if (!on && target.id === me.id) return fail(res, 400, "You can't remove your own admin rights.");
      await pool.query('update users set is_admin = $1 where id = $2', [on, id]);
      log('admin', me.username, on ? 'made admin:' : 'removed admin:', target.username);
      return send(res, 200, { ok: true });
    }
    if (!act && req.method === 'DELETE') {
      if (target.id === me.id) return fail(res, 400, "You can't remove your own account here.");
      if (ADMINS.includes(target.username.toLowerCase())) return fail(res, 400, 'This admin is set in the server settings (ADMIN_USERS).');
      await pool.query('delete from users where id = $1', [id]);
      log('admin', me.username, 'removed account', target.username);
      return send(res, 200, { ok: true });
    }
  }
  if (p === '/api/admin/invites' && req.method === 'GET') {
    const r = await pool.query(`select i.code, i.note, i.created_at, i.expires_at, i.used_name, i.used_at, i.revoked, u.username as by
      from invites i left join users u on u.id = i.created_by order by i.created_at desc limit 200`);
    return send(res, 200, { days: INVITE_DAYS, invites: r.rows.map(x => ({ code: x.code, note: x.note, by: x.by || '', created: x.created_at, expires: x.expires_at,
      usedBy: x.used_name || '', usedAt: x.used_at, revoked: x.revoked,
      state: x.used_at ? 'used' : x.revoked ? 'off' : new Date(x.expires_at) < new Date() ? 'expired' : 'open' })) });
  }
  if (p === '/api/admin/invites' && req.method === 'POST') {
    const b = await readJson(req);
    const note = String(b.note || '').trim().slice(0, 60);
    for (let i = 0; i < 5; i++) {
      const code = newInviteCode();
      const r = await pool.query(`insert into invites (code, note, created_by, expires_at) values ($1, $2, $3, now() + ($4 || ' days')::interval)
        on conflict (code) do nothing returning code, expires_at`, [code, note, me.id, String(INVITE_DAYS)]);
      if (r.rows[0]) { log('admin', me.username, 'made invite', code, note); return send(res, 200, { code, note, expires: r.rows[0].expires_at }); }
    }
    return fail(res, 500, 'Could not make a code. Try again.');
  }
  m = p.match(/^\/api\/admin\/invites\/([A-Z0-9-]{4,20})\/off$/);
  if (m && req.method === 'POST') {
    const r = await pool.query('update invites set revoked = true where code = $1 and used_at is null returning code', [m[1]]);
    return r.rows[0] ? send(res, 200, { ok: true }) : fail(res, 404, 'That code is already used or gone.');
  }
  return fail(res, 404, 'Not found.');
}

// ---------- server ----------
const server = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url, 'http://local');
    if (url.pathname === '/healthz') {
      try { await pool.query('select 1'); return send(res, 200, { ok: true, build: BUILD }); }
      catch { return send(res, 503, { ok: false }); }
    }
    if (url.pathname.startsWith('/api/')) return await api(req, res, url);
    if (req.method !== 'GET' && req.method !== 'HEAD') return fail(res, 405, 'Method not allowed.');
    let rel;
    try { rel = decodeURIComponent(url.pathname).replace(/^\/+/, ''); } catch { return fail(res, 400, 'Bad path.'); }
    if (rel === '' || rel === 'index.html') rel = 'index.html';
    if (rel.includes('..')) return fail(res, 400, 'Bad path.');
    if (serveStatic(req, res, rel)) return;
    if (!path.extname(rel) && serveStatic(req, res, 'index.html')) return; // app routes
    send(res, 404, 'Not found', 'text/plain; charset=utf-8');
  } catch (e) {
    if (e && e.status) return fail(res, e.status, e.message);
    console.error(e);
    if (!res.headersSent) fail(res, 500, 'Something went wrong on the server.');
  }
});

// expired sign-ins are cleared at start and then once an hour
setInterval(() => pool.query('delete from sessions where expires_at < now()').catch(e => log('session cleanup failed', e.message)), 3600e3).unref();

migrate().then(() => {
  server.listen(PORT, () => log(`Path-Doer ${BUILD} listening on :${PORT} (signup ${SIGNUP ? (INVITE ? 'with shared or one-time code' : OPEN ? 'open' : 'with one-time invite') : 'off'}${ADMINS.length ? ', admins: ' + ADMINS.join(' ') : ''})`));
}).catch(e => { console.error('database setup failed:', e.message); process.exit(1); });

for (const sig of ['SIGTERM', 'SIGINT']) process.on(sig, () => { server.close(() => pool.end().then(() => process.exit(0))); setTimeout(() => process.exit(0), 5000).unref(); });

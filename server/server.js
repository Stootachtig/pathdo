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
const SECURE = (process.env.COOKIE_SECURE || 'false').toLowerCase() === 'true';
const BUILD = process.env.BUILD_ID || 'dev';
const SESSION_DAYS = Number(process.env.SESSION_DAYS) || 180;
const MAX_BODY = 1024 * 1024;

// Connection: DATABASE_URL, or the standard PGHOST / PGUSER / PGPASSWORD / PGDATABASE / PGPORT variables.
const pool = new Pool(process.env.DATABASE_URL ? { connectionString: process.env.DATABASE_URL } : {});
pool.on('error', e => console.error('db pool error', e.message));

const log = (...a) => console.log(new Date().toISOString(), ...a);

// ---------- database ----------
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
  `);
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
  if (kind !== 'scrypt') return false;
  const want = Buffer.from(h, 'base64');
  const got = crypto.scryptSync(pw, Buffer.from(s, 'base64'), want.length, { N: 16384, r: 8, p: 1 });
  return crypto.timingSafeEqual(want, got);
}
function cookies(req) {
  const out = {};
  for (const part of String(req.headers.cookie || '').split(';')) {
    const i = part.indexOf('=');
    if (i > 0) out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
  }
  return out;
}
function sessionCookie(token, maxAge) {
  return `pd_session=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAge}${SECURE ? '; Secure' : ''}`;
}
async function currentUser(req) {
  const t = cookies(req).pd_session;
  if (!t || !/^[a-f0-9]{64}$/.test(t)) return null;
  const r = await pool.query('select u.id, u.username from sessions s join users u on u.id = s.user_id where s.token = $1 and s.expires_at > now()', [t]);
  return r.rows[0] || null;
}
async function startSession(res, userId) {
  const token = crypto.randomBytes(32).toString('hex');
  await pool.query(`insert into sessions (token, user_id, expires_at) values ($1, $2, now() + ($3 || ' days')::interval)`, [token, userId, String(SESSION_DAYS)]);
  res.setHeader('Set-Cookie', sessionCookie(token, SESSION_DAYS * 86400));
}

// simple brute-force brake for sign-in and sign-up
const attempts = new Map();
function limited(req) {
  const ip = String(req.headers['x-forwarded-for'] || req.socket.remoteAddress || '').split(',')[0].trim();
  const now = Date.now();
  const a = (attempts.get(ip) || []).filter(t => now - t < 10 * 60 * 1000);
  a.push(now); attempts.set(ip, a);
  if (attempts.size > 10000) attempts.clear();
  return a.length > 20;
}

// ---------- http helpers ----------
const SEC_HEADERS = {
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'same-origin',
  'X-Frame-Options': 'SAMEORIGIN',
  'Content-Security-Policy': "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:; connect-src 'self' https://fonts.googleapis.com https://fonts.gstatic.com; manifest-src 'self'; worker-src 'self'; frame-ancestors 'self'"
};
function send(res, status, body, type = 'application/json; charset=utf-8', extra = {}) {
  const data = typeof body === 'string' || Buffer.isBuffer(body) ? body : JSON.stringify(body);
  res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store', ...SEC_HEADERS, ...extra });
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
  const hdr = { 'Content-Type': f.type, ETag: f.etag, Vary: 'Accept-Encoding', ...SEC_HEADERS,
    'Cache-Control': rel.startsWith('lib/') || rel.startsWith('icons/') ? 'public, max-age=86400' : 'no-cache' };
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

  if (p === '/api/config' && req.method === 'GET') return send(res, 200, { signup: SIGNUP, invite: !!INVITE, build: BUILD });

  if (p === '/api/register' && req.method === 'POST') {
    if (limited(req)) return fail(res, 429, 'Too many attempts. Try again in a few minutes.');
    if (!SIGNUP) return fail(res, 403, 'New accounts are switched off on this server.');
    const b = await readJson(req);
    const username = String(b.username || '').trim(), password = String(b.password || '');
    if (INVITE && String(b.invite || '').trim() !== INVITE) return fail(res, 403, 'That invite code is not right.');
    if (!USER_RE.test(username)) return fail(res, 400, 'Username: 3 to 32 letters, digits, dots, dashes or underscores.');
    if (password.length < 8) return fail(res, 400, 'Password: at least 8 characters.');
    const r = await pool.query('insert into users (username, pass) values ($1, $2) on conflict (username) do nothing returning id', [username, hashPass(password)]);
    if (!r.rows[0]) return fail(res, 409, 'That username is taken.');
    await startSession(res, r.rows[0].id);
    log('new user', username);
    return send(res, 200, { username });
  }

  if (p === '/api/login' && req.method === 'POST') {
    if (limited(req)) return fail(res, 429, 'Too many attempts. Try again in a few minutes.');
    const b = await readJson(req);
    const r = await pool.query('select id, username, pass from users where lower(username) = lower($1)', [String(b.username || '').trim()]);
    const u = r.rows[0];
    if (!u || !checkPass(String(b.password || ''), u.pass)) return fail(res, 401, 'Wrong username or password.');
    await startSession(res, u.id);
    return send(res, 200, { username: u.username });
  }

  if (p === '/api/logout' && req.method === 'POST') {
    const t = cookies(req).pd_session;
    if (t) await pool.query('delete from sessions where token = $1', [t]);
    return send(res, 200, { ok: true }, undefined, { 'Set-Cookie': sessionCookie('', 0) });
  }

  const user = await currentUser(req);
  if (!user) return fail(res, 401, 'Please sign in.');

  if (p === '/api/me' && req.method === 'GET') return send(res, 200, { username: user.username });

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
    await pool.query('update users set pass = $1 where id = $2', [hashPass(String(b.password)), user.id]);
    return send(res, 200, { ok: true });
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
    let rel = decodeURIComponent(url.pathname).replace(/^\/+/, '');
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

migrate().then(() => {
  server.listen(PORT, () => log(`Path-Doer ${BUILD} listening on :${PORT} (signup ${SIGNUP ? 'on' : 'off'}${INVITE ? ', invite code required' : ''})`));
}).catch(e => { console.error('database setup failed:', e.message); process.exit(1); });

for (const sig of ['SIGTERM', 'SIGINT']) process.on(sig, () => { server.close(() => pool.end().then(() => process.exit(0))); setTimeout(() => process.exit(0), 5000).unref(); });

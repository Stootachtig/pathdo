'use strict';
// Small admin tool. Run inside the app container, for example:
//   docker compose exec app node server/admin.js list
//   docker compose exec app node server/admin.js reset-password <username> <new-password>
//   docker compose exec app node server/admin.js delete-user <username>
//   docker compose exec app node server/admin.js make-admin <username>
//   docker compose exec app node server/admin.js remove-admin <username>
// Most of this can also be done in the app, on the Admin screen.
const crypto = require('node:crypto');
const { Pool } = require('pg');
const pool = new Pool(process.env.DATABASE_URL ? { connectionString: process.env.DATABASE_URL } : {});

function hashPass(pw) {
  const salt = crypto.randomBytes(16);
  const h = crypto.scryptSync(pw, salt, 64, { N: 16384, r: 8, p: 1 });
  return `scrypt$${salt.toString('base64')}$${h.toString('base64')}`;
}

(async () => {
  const [cmd, user, pw] = process.argv.slice(2);
  if (cmd === 'list') {
    const r = await pool.query(`select u.username, u.is_admin, u.created_at, count(c.id) filter (where not c.deleted) as characters
      from users u left join characters c on c.user_id = u.id group by u.id order by u.created_at`);
    console.table(r.rows.map(x => ({ user: x.username, admin: x.is_admin ? 'yes' : '', since: x.created_at.toISOString().slice(0, 10), characters: Number(x.characters) })));
  } else if ((cmd === 'make-admin' || cmd === 'remove-admin') && user) {
    const r = await pool.query('update users set is_admin = $1 where lower(username) = lower($2) returning username', [cmd === 'make-admin', user]);
    if (!r.rowCount) throw new Error('No such user.');
    console.log(r.rows[0].username, cmd === 'make-admin' ? 'is now an admin' : 'is no longer an admin');
  } else if (cmd === 'reset-password' && user && pw) {
    if (pw.length < 8) throw new Error('Password: at least 8 characters.');
    const r = await pool.query('update users set pass = $1 where lower(username) = lower($2) returning username', [hashPass(pw), user]);
    if (!r.rowCount) throw new Error('No such user.');
    await pool.query('update users set must_change = false where lower(username) = lower($1)', [user]);
    await pool.query('delete from sessions where user_id = (select id from users where lower(username) = lower($1))', [user]);
    console.log('Password changed for', r.rows[0].username);
  } else if (cmd === 'delete-user' && user) {
    const r = await pool.query('delete from users where lower(username) = lower($1) returning username', [user]);
    console.log(r.rowCount ? 'Deleted ' + r.rows[0].username + ' and their characters' : 'No such user.');
  } else {
    console.log('Usage: node server/admin.js list | reset-password <username> <new-password> | delete-user <username> | make-admin <username> | remove-admin <username>');
  }
  await pool.end();
})().catch(async e => { console.error(e.message); await pool.end(); process.exit(1); });

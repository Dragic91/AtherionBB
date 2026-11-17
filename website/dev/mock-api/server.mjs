#!/usr/bin/env node
// Atherion MOCK API — local development and e2e tests only. Implements the website endpoints of WEBSITE §5.3
// (plus LAUNCHER §2.3.1 /v1/realm/status and /v1/health) with fake, in-memory data.
//
// NOT a real auth service: it never hashes, stores or logs a password. A login "succeeds" for any existing, verified
// account unless the password starts with "wrong" (a fixed fake rule for tests). The real service is bb-api (Rust,
// server/api), which computes SRP6 salt+verifier server-side (§5.4).
//
// Dev-only control endpoints (never in bb-api): POST /__mock/reset, POST /__mock/realm {state}, GET /__mock/outbox.
import { createServer } from 'node:http';
import { createHash, createHmac, randomBytes, randomUUID } from 'node:crypto';
import { fixtures } from './fixtures.mjs';

const PORT = Number(process.env.MOCK_API_PORT ?? 8787);
const HOST = process.env.MOCK_API_HOST ?? '127.0.0.1';
const RULES_VERSION = '1';
const CAPTCHA_KEY = randomBytes(32);
const COOKIE = 'bb_session'; // prod: __Host-bb_session; Secure (needs HTTPS), so the dev mock drops the prefix
const BREACHED = new Set(['password', 'password1', '12345678', '123456789', 'qwertyuiop', 'iloveyou', 'letmein1', 'azeroth1', 'bronzebeard']);

let db;
function reset() {
  db = structuredClone(fixtures);
  db.sessions = new Map();
  db.tokens = new Map(); // token → {kind, account|pending, expiresAt}
  db.pending = new Map(); // pending registrations by name
  db.outbox = [];
  db.attempts = new Map(); // account → [timestamps]
  db.failures = new Map(); // account → count
  db.usedCaptcha = new Set();
  db.realm = 'online';
  db.bugs = []; // bug reports (POST /v1/bugs)
}
reset();

// ---------- helpers ----------
const json = (res, status, body, headers = {}) => {
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'Content-Security-Policy': "default-src 'none'; frame-ancestors 'none'", ...headers });
  res.end(body === undefined ? '' : JSON.stringify(body));
};
const noContent = (res, headers = {}) => { res.writeHead(204, { 'Cache-Control': 'no-store', ...headers }); res.end(); };
const err = (res, status, code, message, extra = {}) => json(res, status, { error: { code, message, ...extra } }, extra.retryAfter ? { 'Retry-After': String(extra.retryAfter) } : {});
const upper = (s) => String(s ?? '').toUpperCase();
const now = () => Date.now();
const iso = (t) => new Date(t).toISOString();
const token = () => randomBytes(32).toString('base64url');
const maskEmail = (e) => { const [u, d = ''] = e.split('@'); const [dn, ...tld] = d.split('.'); return `${u[0]}***@${(dn || '')[0] ?? ''}***.${tld.join('.') || 'tld'}`; };
const ipPrefix = (req) => { const ip = (req.socket.remoteAddress ?? '').replace('::ffff:', ''); return ip.includes(':') ? `${ip.split(':').slice(0, 3).join(':')}::/48` : `${ip.split('.').slice(0, 3).join('.')}.0/24`; };
const isAllowedOrigin = (o) => !o || /^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(o);

async function body(req) {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  const raw = Buffer.concat(chunks).toString('utf8');
  if (!raw) return {};
  try { return JSON.parse(raw); } catch { return null; }
}

function cookies(req) {
  return Object.fromEntries((req.headers.cookie ?? '').split(';').map((c) => c.trim().split('=')).filter((p) => p[0]).map(([k, ...v]) => [k, v.join('=')]));
}

function sessionOf(req) {
  const t = cookies(req)[COOKIE];
  const s = t && db.sessions.get(t);
  if (!s || s.expiresAt < now()) return null;
  s.lastSeenAt = now();
  return s;
}

/** Cookie-authenticated non-GET: Origin must match, X-CSRF-Token must match, body must be JSON (§5.6). */
function csrfOk(req, s) {
  if (!isAllowedOrigin(req.headers.origin)) return false;
  if (!(req.headers['content-type'] ?? '').startsWith('application/json')) return false;
  return req.headers['x-csrf-token'] === s.csrf;
}

function verifyCaptcha(payload) {
  try {
    const p = JSON.parse(Buffer.from(String(payload), 'base64').toString('utf8'));
    if (p.algorithm !== 'SHA-256') return false;
    if (createHmac('sha256', CAPTCHA_KEY).update(p.challenge).digest('hex') !== p.signature) return false;
    if (createHash('sha256').update(`${p.salt}${p.number}`).digest('hex') !== p.challenge) return false;
    const exp = Number(new URLSearchParams(p.salt.split('?')[1] ?? '').get('expires'));
    if (exp && exp * 1000 < now()) return false;
    if (db.usedCaptcha.has(p.signature)) return false; // one-time
    db.usedCaptcha.add(p.signature);
    return true;
  } catch { return false; }
}

function validateRegistration(b) {
  const errors = [];
  const account = upper(b.account);
  if (!/^[A-Z0-9]{3,17}$/.test(account)) errors.push({ field: 'account', code: 'invalid_input', message: 'Use 3–17 letters A–Z or digits 0–9.' });
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(b.email ?? '')) || String(b.email).length > 255) errors.push({ field: 'email', code: 'invalid_input', message: 'Enter a valid email address.' });
  // Shape checks only. The password is never stored, hashed or logged by this mock.
  const pw = String(b.password ?? '');
  if (pw.length < 8 || pw.length > 16) errors.push({ field: 'password', code: 'invalid_input', message: 'Use 8–16 characters.' });
  else if (upper(pw) === account) errors.push({ field: 'password', code: 'invalid_input', message: 'The password must not be your account name.' });
  else if (BREACHED.has(pw.toLowerCase())) errors.push({ field: 'password', code: 'invalid_input', message: 'This password is on a list of breached passwords.' });
  if (String(b.rulesVersion) !== RULES_VERSION) errors.push({ field: 'rulesVersion', code: 'invalid_input', message: 'Accept the current rules.' });
  return errors;
}

const mail = (to, subject, text, link) => db.outbox.push({ to: String(to).toLowerCase(), subject, text, link, at: iso(now()) });
const findByEmail = (email) => Object.values(db.accounts).find((a) => a.email.toLowerCase() === String(email ?? '').toLowerCase() && a.verified);
const nextId = () => Math.max(0, ...Object.values(db.accounts).map((a) => a.id)) + 1;

function newSession(res, account, kind = 'web', deviceName = 'Browser') {
  const t = token();
  const s = { id: randomUUID(), token: t, account, kind, deviceName, csrf: token(), createdAt: now(), lastSeenAt: now(), expiresAt: now() + 7 * 864e5, ip: '127.0.0.0/24' };
  db.sessions.set(t, s);
  res.setHeader('Set-Cookie', `${COOKIE}=${t}; HttpOnly; SameSite=Lax; Path=/; Max-Age=${7 * 86400}`);
  return s;
}

function revokeWhere(pred) { for (const [k, s] of db.sessions) if (pred(s)) db.sessions.delete(k); }

// ---------- armory ----------
const visibleChar = (c) => {
  const acc = Object.values(db.accounts).find((a) => a.id === c.accountId);
  return acc && !acc.gm && acc.armoryVisibility === 'public' && !acc.hiddenCharacters.includes(c.guid);
};
const charSummary = (c) => ({ name: c.name, level: c.level, race: c.race, class: c.class, ...(c.guild ? { guild: c.guild } : {}) });

// ---------- status ----------
function realmStatus() {
  const online = db.realm === 'online';
  return { name: 'Atherion - Warcraft Reborn', online, authOnline: db.realm !== 'offline', flags: online ? 0 : 2, population: online ? 1 : 0, uptimeSec: online ? 4 * 3600 + 17 * 60 : 0, playersOnline: online ? db.characters.filter((c) => c.online).length : 0, build: 12340, dbcSet: 'mock' };
}
function history(range) {
  const step = range === '7d' ? 3600 : 600;
  const n = range === '7d' ? 168 : 144;
  const end = Math.floor(now() / 1000 / step) * step;
  return { range, step, points: Array.from({ length: n }, (_, i) => { const t = end - (n - 1 - i) * step; const down = i % 37 === 5; return { t: iso(t * 1000), online: !down, playersOnline: down ? 0 : 2 + ((i * 7) % 11) }; }) };
}

// TOTP (RFC 6238: HMAC-SHA1, 6 digits, 30 s, ±1 step). A step that was used once is rejected afterwards.
const B32 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
const base32 = (buf) => { let bits = '', out = ''; for (const b of buf) bits += b.toString(2).padStart(8, '0'); for (let i = 0; i < bits.length; i += 5) out += B32[parseInt(bits.slice(i, i + 5).padEnd(5, '0'), 2)]; return out; };
const unbase32 = (s) => { let bits = ''; for (const c of s.replace(/=+$/, '').toUpperCase()) bits += B32.indexOf(c).toString(2).padStart(5, '0'); const out = []; for (let i = 0; i + 8 <= bits.length; i += 8) out.push(parseInt(bits.slice(i, i + 8), 2)); return Buffer.from(out); };
function totpAt(secret, step) {
  const msg = Buffer.alloc(8);
  msg.writeBigUInt64BE(BigInt(step));
  const h = createHmac('sha1', unbase32(secret)).update(msg).digest();
  const o = h[19] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1_000_000).padStart(6, '0');
}
function checkTotp(tf, secret, code) {
  if (!/^\d{6}$/.test(String(code ?? ''))) return false;
  const cur = Math.floor(now() / 30_000);
  tf.usedSteps ??= [];
  for (const step of [cur - 1, cur, cur + 1]) {
    if (totpAt(secret, step) !== code || tf.usedSteps.includes(step)) continue;
    tf.usedSteps = [...tf.usedSteps.filter((x) => x >= cur - 2), step];
    return true;
  }
  return false;
}
const normRecovery = (c) => String(c ?? '').toUpperCase().replace(/[\s-]/g, '');
function useRecovery(tf, code) {
  const i = tf.recoveryCodes.findIndex((r) => normRecovery(r) === normRecovery(code));
  if (!normRecovery(code) || i < 0) return false;
  tf.recoveryCodes.splice(i, 1);
  return true;
}
const recoveryCodes = () => Array.from({ length: 10 }, () => { const s = base32(randomBytes(7)).slice(0, 10); return `${s.slice(0, 5)}-${s.slice(5)}`; });

// ---------- router ----------
const routes = [];
const on = (method, pattern, fn, auth = null) => routes.push({ method, re: new RegExp(`^${pattern.replace(/\{(\w+)\}/g, '(?<$1>[^/]+)')}$`), fn, auth });

on('GET', '/v1/health', (req, res) => json(res, 200, { ok: true, version: 'mock-0.1.0' }));

on('GET', '/v1/realm/status', (req, res) => {
  if (db.realm === 'down') return err(res, 503, 'unavailable', 'Status service unavailable');
  json(res, 200, realmStatus(), { 'Cache-Control': 'public, max-age=15' });
});
on('GET', '/v1/realm/status/history', (req, res, { url }) => {
  if (db.realm === 'down') return err(res, 503, 'unavailable', 'Status service unavailable');
  const range = url.searchParams.get('range') === '7d' ? '7d' : '24h';
  json(res, 200, history(range));
});

on('GET', '/v1/captcha/challenge', (req, res) => {
  const maxnumber = 5000;
  const salt = `${randomBytes(12).toString('hex')}?expires=${Math.floor(now() / 1000) + 600}`;
  const number = Math.floor(Math.random() * maxnumber);
  const challenge = createHash('sha256').update(`${salt}${number}`).digest('hex');
  const signature = createHmac('sha256', CAPTCHA_KEY).update(challenge).digest('hex');
  json(res, 200, { algorithm: 'SHA-256', challenge, salt, signature, maxnumber });
});

on('POST', '/v1/account/register', (req, res, { b }) => {
  if (!isAllowedOrigin(req.headers.origin)) return err(res, 403, 'forbidden', 'Bad origin');
  const errors = validateRegistration(b);
  if (errors.length) return err(res, 400, 'invalid_input', errors[0].message, { field: errors[0].field, fields: errors });
  if (!verifyCaptcha(b.captcha)) return err(res, 400, 'captcha_failed', 'Captcha failed', { field: 'captcha' });
  const name = upper(b.account);
  if (db.accounts[name] || db.pending.has(name)) return err(res, 409, 'name_taken', 'Account name taken', { field: 'account' });
  if (Object.values(db.accounts).some((a) => a.email.toLowerCase() === String(b.email).toLowerCase())) {
    mail(b.email, 'An account already exists', 'Someone tried to register with this address. Forgot your password?', '/account/forgot/');
    return json(res, 202, { status: 'pending' });
  }
  const t = token();
  db.pending.set(name, { name, email: String(b.email), rulesVersion: String(b.rulesVersion) });
  db.tokens.set(t, { kind: 'verify', name, expiresAt: now() + 864e5 });
  mail(b.email, 'Confirm your Atherion account', `Open this link to finish creating ${name}.`, `/account/verify/#t=${t}`);
  json(res, 202, { status: 'pending' });
});

on('POST', '/v1/account/verify-email', (req, res, { b }) => {
  const t = db.tokens.get(String(b.token ?? ''));
  if (!t || t.kind !== 'verify') return err(res, 400, 'token_invalid', 'Token invalid');
  db.tokens.delete(String(b.token));
  if (t.expiresAt < now()) return err(res, 400, 'token_expired', 'Token expired');
  const p = db.pending.get(t.name);
  if (!p || db.accounts[p.name]) return err(res, 409, 'name_taken', 'Account name taken');
  db.pending.delete(p.name);
  const a = { id: nextId(), name: p.name, email: p.email, verified: true, createdAt: iso(now()), lastLogin: null, locked: false, banUntil: null, gm: false, rulesAcceptedVersion: p.rulesVersion, armoryVisibility: 'public', hiddenCharacters: [], deleteAfter: null, devices: [] };
  db.accounts[a.name] = a;
  json(res, 201, { account: { id: a.id, name: a.name } });
});

on('POST', '/v1/account/verify-email/resend', (req, res) => json(res, 202, { status: 'pending' }));

on('POST', '/v1/auth/web/login', (req, res, { b }) => {
  if (!isAllowedOrigin(req.headers.origin)) return err(res, 403, 'forbidden', 'Bad origin');
  const name = upper(b.account);
  const recent = (db.attempts.get(name) ?? []).filter((t) => t > now() - 60_000);
  if (recent.length >= 5) return err(res, 429, 'rate_limited', 'Too many attempts', { retryAfter: 60 });
  recent.push(now());
  db.attempts.set(name, recent);
  if ((db.failures.get(name) ?? 0) >= 3) {
    if (!b.captcha) return err(res, 401, 'captcha_required', 'Captcha required', { field: 'captcha' });
    if (!verifyCaptcha(b.captcha)) return err(res, 400, 'captcha_failed', 'Captcha failed', { field: 'captcha' });
  }
  const a = db.accounts[name];
  // Fake rule, see header: no password is ever compared, hashed or stored here.
  const fakeOk = a && a.verified && typeof b.password === 'string' && b.password.length > 0 && !b.password.startsWith('wrong');
  if (!fakeOk) {
    db.failures.set(name, (db.failures.get(name) ?? 0) + 1);
    return err(res, 401, 'invalid_credentials', 'Invalid credentials');
  }
  const tf = a.twoFactor;
  if (tf?.enabled) {
    if (!b.otp && !b.recoveryCode) return err(res, 401, 'otp_required', 'Two-factor code required');
    const ok = b.otp ? checkTotp(tf, tf.secret, String(b.otp)) : useRecovery(tf, b.recoveryCode);
    if (!ok) {
      db.failures.set(name, (db.failures.get(name) ?? 0) + 1);
      return err(res, 401, 'otp_required', 'Invalid two-factor code', { field: b.otp ? 'otp' : 'recoveryCode' });
    }
  }
  db.failures.delete(name);
  const s = newSession(res, a.name);
  json(res, 200, { account: { id: a.id, name: a.name }, csrfToken: s.csrf, rulesAccepted: a.rulesAcceptedVersion === RULES_VERSION });
});

on('POST', '/v1/auth/web/logout', (req, res, { s }) => {
  db.sessions.delete(s.token);
  noContent(res, { 'Set-Cookie': `${COOKIE}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0` });
}, 'web');

on('GET', '/v1/auth/session', (req, res, { s }) => json(res, 200, { account: { id: db.accounts[s.account].id, name: s.account }, expiresAt: iso(s.expiresAt), csrfToken: s.csrf }), 'web');

on('POST', '/v1/account/password/forgot', (req, res, { b }) => {
  const a = findByEmail(b.email);
  if (a && verifyCaptcha(b.captcha)) {
    const t = token();
    db.tokens.set(t, { kind: 'reset', name: a.name, expiresAt: now() + 3600_000 });
    mail(a.email, 'Reset your Atherion password', 'Open this link to choose a new password.', `/account/reset/#t=${t}`);
  }
  json(res, 202, { status: 'pending' }); // identical for known and unknown addresses (T-ENUM)
});

on('POST', '/v1/account/password/reset', (req, res, { b }) => {
  const t = db.tokens.get(String(b.token ?? ''));
  if (!t || t.kind !== 'reset') return err(res, 400, 'token_invalid', 'Token invalid');
  if (t.expiresAt < now()) { db.tokens.delete(String(b.token)); return err(res, 400, 'token_expired', 'Token expired'); }
  const pw = String(b.newPassword ?? '');
  if (pw.length < 8 || pw.length > 16) return err(res, 400, 'invalid_input', 'Use 8–16 characters.', { field: 'newPassword' });
  db.tokens.delete(String(b.token));
  revokeWhere((s) => s.account === t.name);
  db.accounts[t.name].devices = [];
  mail(db.accounts[t.name].email, 'Your password was changed', 'If this was not you, reset it again.', null);
  noContent(res);
});

on('POST', '/v1/account/password/change', (req, res, { b, s }) => {
  if (String(b.currentPassword ?? '').startsWith('wrong') || !b.currentPassword) return err(res, 401, 'invalid_credentials', 'Current password is wrong', { field: 'currentPassword' });
  const pw = String(b.newPassword ?? '');
  if (pw.length < 8 || pw.length > 16) return err(res, 400, 'invalid_input', 'Use 8–16 characters.', { field: 'newPassword' });
  revokeWhere((x) => x.account === s.account && x.token !== s.token);
  db.accounts[s.account].devices = [];
  mail(db.accounts[s.account].email, 'Your password was changed', 'If this was not you, reset it.', null);
  noContent(res);
}, 'web');

on('GET', '/v1/account/2fa', (req, res, { s }) => {
  const tf = db.accounts[s.account].twoFactor;
  json(res, 200, { enabled: !!tf?.enabled, enabledAt: tf?.enabled ? tf.enabledAt : null, pending: !tf?.enabled && !!tf?.pendingSecret, recoveryCodesLeft: tf?.enabled ? tf.recoveryCodes.length : 0 });
}, 'web');

on('POST', '/v1/account/2fa/setup', (req, res, { s }) => {
  const a = db.accounts[s.account];
  if (a.twoFactor?.enabled) return err(res, 409, '2fa_enabled', 'Two-factor authentication is already on');
  const secret = base32(randomBytes(20));
  a.twoFactor = { enabled: false, enabledAt: null, secret: null, pendingSecret: secret, recoveryCodes: [], usedSteps: [] };
  json(res, 200, { secret, otpauthUri: `otpauth://totp/Atherion:${a.name}?secret=${secret}&issuer=Atherion&algorithm=SHA1&digits=6&period=30`, issuer: 'Atherion', account: a.name, digits: 6, period: 30, algorithm: 'SHA1' });
}, 'web');

on('POST', '/v1/account/2fa/confirm', (req, res, { b, s }) => {
  const tf = db.accounts[s.account].twoFactor;
  if (tf?.enabled) return err(res, 409, '2fa_enabled', 'Two-factor authentication is already on');
  if (!tf?.pendingSecret) return err(res, 409, '2fa_not_pending', 'Start the setup first');
  if (!checkTotp(tf, tf.pendingSecret, String(b.code ?? ''))) return err(res, 400, 'invalid_input', 'Invalid two-factor code', { field: 'code' });
  const codes = recoveryCodes();
  Object.assign(tf, { enabled: true, enabledAt: iso(now()), secret: tf.pendingSecret, pendingSecret: null, recoveryCodes: [...codes] });
  json(res, 200, { enabled: true, enabledAt: tf.enabledAt, recoveryCodes: codes });
}, 'web');

on('POST', '/v1/account/2fa/disable', (req, res, { b, s }) => {
  const a = db.accounts[s.account];
  const tf = a.twoFactor;
  if (!tf?.enabled) return err(res, 409, '2fa_not_enabled', 'Two-factor authentication is off');
  if (!b.password || String(b.password).startsWith('wrong')) return err(res, 401, 'invalid_credentials', 'Password is wrong', { field: 'password' });
  if (b.recoveryCode) { if (!useRecovery(tf, b.recoveryCode)) return err(res, 400, 'invalid_input', 'Invalid recovery code', { field: 'recoveryCode' }); }
  else if (!checkTotp(tf, tf.secret, String(b.code ?? ''))) return err(res, 400, 'invalid_input', 'Invalid two-factor code', { field: 'code' });
  delete a.twoFactor;
  noContent(res);
}, 'web');

on('POST', '/v1/account/email/change', (req, res, { b, s }) => {
  const a = db.accounts[s.account];
  if (a.locked || a.banUntil) return err(res, 403, 'locked', 'Account suspended');
  if (!b.password || String(b.password).startsWith('wrong')) return err(res, 401, 'invalid_credentials', 'Password is wrong', { field: 'password' });
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(b.newEmail ?? ''))) return err(res, 400, 'invalid_input', 'Enter a valid email address.', { field: 'newEmail' });
  const t = token();
  db.tokens.set(t, { kind: 'email', name: a.name, email: b.newEmail, expiresAt: now() + 864e5 });
  mail(b.newEmail, 'Confirm your new email', 'Open this link to confirm.', `/account/security/#e=${t}`);
  mail(a.email, 'Your email is being changed', 'If this was not you, change your password.', null);
  json(res, 202, { status: 'pending' });
}, 'web');

on('POST', '/v1/account/email/confirm', (req, res, { b }) => {
  const t = db.tokens.get(String(b.token ?? ''));
  if (!t || t.kind !== 'email') return err(res, 400, 'token_invalid', 'Token invalid');
  db.tokens.delete(String(b.token));
  db.accounts[t.name].email = t.email;
  noContent(res);
});

on('GET', '/v1/account', (req, res, { s }) => {
  const a = db.accounts[s.account];
  json(res, 200, { id: a.id, name: a.name, email: maskEmail(a.email), emailVerified: a.verified, createdAt: a.createdAt, lastLogin: a.lastLogin, locked: a.locked, ...(a.banUntil ? { banUntil: a.banUntil } : {}), rulesAcceptedVersion: a.rulesAcceptedVersion, currentRulesVersion: RULES_VERSION, armoryVisibility: a.armoryVisibility, deleteAfter: a.deleteAfter });
}, 'web');

on('GET', '/v1/account/characters', (req, res, { s }) => {
  const a = db.accounts[s.account];
  json(res, 200, db.characters.filter((c) => c.accountId === a.id).map((c) => ({ name: c.name, level: c.level, race: c.race, class: c.class, online: c.online, guid: c.guid })));
}, 'web');

// bug reports (bb-api routes/bugs.rs): same checks, in memory
const BUG_CATEGORIES = ['gameplay', 'quest', 'item', 'npc', 'launcher', 'website', 'other'];
on('POST', '/v1/bugs', (req, res, { b, s }) => {
  const a = db.accounts[s.account];
  const fields = [];
  const category = String(b.category ?? '').trim().toLowerCase();
  const title = String(b.title ?? '').replace(/\s+/g, ' ').trim();
  const text = String(b.body ?? '').replace(/\r\n/g, '\n').trim();
  if (!BUG_CATEGORIES.includes(category)) fields.push({ field: 'category', code: 'invalid_input', message: `Pick a category: ${BUG_CATEGORIES.join(', ')}.` });
  if ([...title].length < 5 || [...title].length > 120) fields.push({ field: 'title', code: 'invalid_input', message: 'Use 5–120 characters.' });
  if ([...text].length < 10 || [...text].length > 8000) fields.push({ field: 'body', code: 'invalid_input', message: 'Describe the problem in 10–8000 characters.' });
  if (fields.length) return err(res, 400, 'invalid_input', fields[0].message, { field: fields[0].field, fields });
  let character = null;
  if (b.characterGuid) {
    const c = db.characters.find((x) => x.guid === b.characterGuid && x.accountId === a.id);
    if (!c) return err(res, 400, 'invalid_input', 'Pick one of your own characters', { field: 'characterGuid' });
    character = c.name;
  }
  const recent = db.bugs.filter((x) => x.account === s.account && now() - x.t < 3_600_000).length;
  if (recent >= 5) return err(res, 429, 'rate_limited', 'Too many attempts', { retryAfter: 3600 });
  const r = { id: db.bugs.length + 1, account: s.account, t: now(), category, title, body: text, character, zone: String(b.zone ?? '').trim() || null, clientVersion: b.clientVersion ?? null, launcherVersion: b.launcherVersion ?? null, source: 'web', diagnosticsAttached: !!b.diagnostics, status: 'open', staffNote: null, createdAt: iso(now()), updatedAt: iso(now()) };
  db.bugs.push(r);
  json(res, 201, { id: r.id, status: r.status, createdAt: r.createdAt });
}, 'web');
on('GET', '/v1/bugs/mine', (req, res, { s }) => {
  json(res, 200, { reports: db.bugs.filter((x) => x.account === s.account).reverse().map(({ account, t, ...r }) => r) });
}, 'web');

on('POST', '/v1/account/rules/accept', (req, res, { b, s }) => {
  if (String(b.version) !== RULES_VERSION) return err(res, 400, 'invalid_input', 'Unknown rules version');
  db.accounts[s.account].rulesAcceptedVersion = RULES_VERSION;
  noContent(res);
}, 'web');

on('GET', '/v1/account/sessions', (req, res, { s }) => {
  const a = db.accounts[s.account];
  const web = [...db.sessions.values()].filter((x) => x.account === s.account).map((x) => ({ id: x.id, kind: 'web', deviceName: x.deviceName, createdAt: iso(x.createdAt), lastSeenAt: iso(x.lastSeenAt), ipPrefix: x.ip, current: x.token === s.token }));
  const launcher = a.devices.map((d) => ({ ...d, kind: 'launcher', current: false }));
  json(res, 200, [...web, ...launcher]);
}, 'web');

on('DELETE', '/v1/account/sessions/{id}', (req, res, { s, params }) => {
  const a = db.accounts[s.account];
  const before = db.sessions.size + a.devices.length;
  revokeWhere((x) => x.account === s.account && x.id === params.id);
  a.devices = a.devices.filter((d) => d.id !== params.id);
  if (db.sessions.size + a.devices.length === before) return err(res, 404, 'not_found', 'No such session');
  noContent(res);
}, 'web');

on('POST', '/v1/account/sessions/revoke-others', (req, res, { s }) => {
  revokeWhere((x) => x.account === s.account && x.token !== s.token);
  db.accounts[s.account].devices = [];
  noContent(res);
}, 'web');

on('GET', '/v1/account/privacy', (req, res, { s }) => {
  const a = db.accounts[s.account];
  json(res, 200, { armoryVisibility: a.armoryVisibility, hiddenCharacters: a.hiddenCharacters });
}, 'web');
on('PATCH', '/v1/account/privacy', (req, res, { b, s }) => {
  const a = db.accounts[s.account];
  if (b.armoryVisibility !== undefined) {
    if (!['public', 'hidden'].includes(b.armoryVisibility)) return err(res, 400, 'invalid_input', 'armoryVisibility must be public or hidden');
    a.armoryVisibility = b.armoryVisibility;
  }
  if (b.hiddenCharacters !== undefined) {
    const own = new Set(db.characters.filter((c) => c.accountId === a.id).map((c) => c.guid));
    if (!Array.isArray(b.hiddenCharacters) || b.hiddenCharacters.some((g) => !own.has(g))) return err(res, 400, 'invalid_input', 'hiddenCharacters must be your own character guids');
    a.hiddenCharacters = b.hiddenCharacters;
  }
  json(res, 200, { armoryVisibility: a.armoryVisibility, hiddenCharacters: a.hiddenCharacters });
}, 'web');

on('GET', '/v1/account/export', (req, res, { s }) => {
  const a = db.accounts[s.account];
  const data = { exportedAt: iso(now()), account: { id: a.id, name: a.name, email: a.email, createdAt: a.createdAt, lastLogin: a.lastLogin, rulesAcceptedVersion: a.rulesAcceptedVersion }, privacy: { armoryVisibility: a.armoryVisibility, hiddenCharacters: a.hiddenCharacters }, sessions: [...db.sessions.values()].filter((x) => x.account === a.name).map((x) => ({ kind: x.kind, deviceName: x.deviceName, createdAt: iso(x.createdAt), ipPrefix: x.ip })), launcherDevices: a.devices, note: 'The password is never stored; only an SRP6 salt and verifier exist, and they are not exported.' };
  res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Content-Disposition': `attachment; filename="bronzebeard-${a.name.toLowerCase()}-export.json"`, 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(data, null, 2));
}, 'web');

on('POST', '/v1/account/delete', (req, res, { b, s }) => {
  if (!b.password || String(b.password).startsWith('wrong')) return err(res, 401, 'invalid_credentials', 'Password is wrong', { field: 'password' });
  if (upper(b.confirmName) !== s.account) return err(res, 400, 'invalid_input', 'Account name does not match', { field: 'confirmName' });
  const a = db.accounts[s.account];
  a.deleteAfter = iso(now() + 14 * 864e5);
  mail(a.email, 'Account deletion scheduled', `Your account will be deleted after ${a.deleteAfter}.`, null);
  json(res, 202, { deleteAfter: a.deleteAfter });
}, 'web');
on('POST', '/v1/account/delete/cancel', (req, res, { s }) => { db.accounts[s.account].deleteAfter = null; noContent(res); }, 'web');

on('GET', '/v1/armory/search', (req, res, { url }) => {
  const q = (url.searchParams.get('q') ?? '').trim().toLowerCase();
  const type = url.searchParams.get('type') === 'guild' ? 'guild' : 'character';
  if (q.length < 3) return err(res, 400, 'invalid_input', 'q must be at least 3 characters', { field: 'q' });
  if (type === 'guild') {
    return json(res, 200, db.guilds.filter((g) => g.name.toLowerCase().includes(q)).slice(0, 25).map((g) => ({ name: g.name, memberCount: db.characters.filter((c) => c.guild === g.name && visibleChar(c)).length })));
  }
  json(res, 200, db.characters.filter((c) => visibleChar(c) && c.name.toLowerCase().includes(q)).slice(0, 25).map(charSummary));
});

// World database search (bb-api /v1/db/search). Mock rows only (invented, dev/test use).
const DB_ROWS = {
  item: [{ id: 99000001, name: 'Mock Anvilmar Hammer', quality: 3, itemLevel: 24, requiredLevel: 19, class: 2, subclass: 4, inventoryType: 13 }, { id: 99000002, name: 'Mock Ironforge Tabard', quality: 1, itemLevel: 1, requiredLevel: 0, class: 4, subclass: 0, inventoryType: 19 }],
  npc: [{ id: 99000101, name: 'Mock Forge Keeper', subname: 'Blacksmithing Trainer', minLevel: 30, maxLevel: 30, rank: 0 }],
  quest: [{ id: 99000201, name: 'Mock Forge Errand', level: 12, minLevel: 8 }],
  spell: [{ id: 99000301, name: 'Mock Smelting', rank: 'Rank 1' }],
  zone: [{ id: 1, name: 'Dun Morogh', map: 0, parentId: null, parent: null }],
};
on('GET', '/v1/db/search', (req, res, { url }) => {
  const type = url.searchParams.get('type') ?? 'item';
  const q = (url.searchParams.get('q') ?? '').trim().toLowerCase();
  if (!DB_ROWS[type]) return err(res, 400, 'invalid_input', 'type must be item, quest, npc, spell or zone', { field: 'type' });
  if (q.length < 2) return err(res, 400, 'invalid_input', 'q must be at least 2 characters', { field: 'q' });
  const results = DB_ROWS[type].filter((r) => r.name.toLowerCase().includes(q) || String(r.id) === q);
  json(res, 200, { type, q, page: 1, pageSize: 25, hasMore: false, results });
});

on('GET', '/v1/armory/characters/{name}', (req, res, { params }) => {
  const name = decodeURIComponent(params.name).toLowerCase();
  const c = db.characters.find((x) => x.name.toLowerCase() === name);
  if (!c || !visibleChar(c)) return err(res, 404, 'not_found', 'Not found'); // hidden = unknown (no existence oracle)
  const { accountId, guid, online, ...pub } = c;
  json(res, 200, pub);
});

on('GET', '/v1/armory/guilds/{name}', (req, res, { params }) => {
  const name = decodeURIComponent(params.name).toLowerCase();
  const g = db.guilds.find((x) => x.name.toLowerCase() === name);
  if (!g) return err(res, 404, 'not_found', 'Not found');
  const roster = db.characters.filter((c) => c.guild === g.name && visibleChar(c)).map((c) => ({ name: c.name, level: c.level, class: c.class, rank: c.guildRank }));
  json(res, 200, { name: g.name, createdAt: g.createdAt, memberCount: roster.length, roster });
});

// dev-only controls
on('POST', '/__mock/reset', (req, res) => { reset(); noContent(res); });
on('POST', '/__mock/realm', (req, res, { b }) => {
  if (!['online', 'login-only', 'offline', 'down'].includes(b.state)) return err(res, 400, 'invalid_input', 'state');
  db.realm = b.state;
  noContent(res);
});
on('GET', '/__mock/outbox', (req, res, { url }) => {
  const to = (url.searchParams.get('to') ?? '').toLowerCase();
  json(res, 200, db.outbox.filter((m) => !to || m.to === to));
});
on('POST', '/__mock/launcher-device', (req, res, { b }) => {
  const a = db.accounts[upper(b.account)];
  if (!a) return err(res, 404, 'not_found', 'No such account');
  a.devices.push({ id: randomUUID(), deviceName: String(b.deviceName ?? 'Gaming PC'), createdAt: iso(now()), lastSeenAt: iso(now()), ipPrefix: '192.168.1.0/24' });
  noContent(res);
});

const server = createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host ?? 'localhost'}`);
  const path = url.pathname.replace(/^\/api(?=\/)/, ''); // tolerate an unstripped /api prefix
  const matches = routes.filter((r) => r.re.test(path));
  if (!matches.length) return err(res, 404, 'not_found', 'No such endpoint');
  const route = matches.find((r) => r.method === req.method);
  if (!route) return err(res, 405, 'invalid_input', 'Method not allowed');
  let s = null;
  if (route.auth === 'web') {
    s = sessionOf(req);
    if (!s) return err(res, 401, 'unauthorized', 'Not logged in');
    if (req.method !== 'GET' && !csrfOk(req, s)) return err(res, 403, 'forbidden', 'CSRF check failed');
  }
  const b = ['POST', 'PATCH', 'PUT', 'DELETE'].includes(req.method) ? await body(req) : {};
  if (b === null) return err(res, 400, 'invalid_input', 'Body must be JSON');
  const params = route.re.exec(path).groups ?? {};
  try { await route.fn(req, res, { b: b ?? {}, s, url, params }); } catch (e) { console.error(e); err(res, 500, 'unavailable', 'Mock error'); }
});

server.listen(PORT, HOST, () => console.log(`[mock-api] listening on http://${HOST}:${PORT} (fake data, no real auth)`));
process.on('uncaughtException', (e) => console.error('[mock-api] error (kept running):', e.message));

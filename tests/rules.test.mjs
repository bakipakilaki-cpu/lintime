import { test, before, after, beforeEach } from 'node:test';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(new URL('../web/package.json', import.meta.url));
const { initializeTestEnvironment, assertFails, assertSucceeds } = require('@firebase/rules-unit-testing');
let env; const TS = { '.sv': 'timestamp' }, T = 'a'.repeat(40);
before(async () => { env = await initializeTestEnvironment({ projectId: 'lintime', database: { host: '127.0.0.1', port: 9000, rules: readFileSync(new URL('../database.rules.json', import.meta.url), 'utf8') } }); });
after(() => env.cleanup());
const db = (u, ok = true) => (u ? env.authenticatedContext(u, { email_verified: ok }) : env.unauthenticatedContext()).database();
const seed = (p, v) => env.withSecurityRulesDisabled((c) => c.database().ref(p).set(v));
beforeEach(async () => { await env.clearDatabase(); await seed('devices/dev1/owner', 'mama'); });
test('nobody reads without signing in', async () => { for (const p of ['/', 'users/mama', 'devices/dev1/state', 'devices/dev1/control', 'invites']) await assertFails(db().ref(p).get()); });
test('a stranger cannot see or change a device', async () => { await assertFails(db('zli').ref('devices/dev1/state').get()); await assertFails(db('zli').ref('devices/dev1/control/locked').set(false)); await assertFails(db('zli').ref('devices/dev1').remove()); });
test('the device cannot change its own rules', async () => { await assertFails(db('dev1').ref('devices/dev1/control/rules/weekday').set(999)); await assertFails(db('dev1').ref('devices/dev1/owner').set('zli')); await assertFails(db('dev1').ref('devices/dev1').remove()); await assertSucceeds(db('dev1').ref('devices/dev1/control').get()); });
test('the parent controls the device and reads usage, but cannot fake usage', async () => { await assertSucceeds(db('mama').ref('devices/dev1/control/locked').set(true)); await assertSucceeds(db('mama').ref('devices/dev1/state').get()); await assertFails(db('mama').ref('devices/dev1/state/info').set({ seen: 1 })); });
test('a device reports usage only for itself', async () => { await assertSucceeds(db('dev1').ref('devices/dev1/state/days/2026-12-25/total').set(60)); await assertFails(db('dev2').ref('devices/dev1/state/days/2026-12-25/total').set(0)); });
test('a device picks its owner once', async () => { await assertSucceeds(db('dev2').ref('devices/dev2/owner').set('mama')); await assertFails(db('dev2').ref('devices/dev2/owner').set('zli')); await assertSucceeds(db('mama').ref('users/mama/devices/dev2').set(true)); await assertFails(db('zli').ref('users/zli/devices/dev2').set(true)); });
test('oversized screens are refused', async () => { await assertFails(db('dev1').ref('devices/dev1/state/screen').set({ frame: 'x'.repeat(400001) })); await assertSucceeds(db('dev1').ref('devices/dev1/state/screen').set({ frame: 'x'.repeat(1000) })); });
test('a link works once', async () => {
  await assertSucceeds(db('mama').ref('invites/' + T).set({ uid: 'mama', email: 'm@x.rs', createdAt: TS }));
  await assertSucceeds(db().ref('invites/' + T).get());
  await assertFails(db('zli').ref('invites/' + T + '/usedAt').set(TS));
  await assertSucceeds(db('mama').ref('invites/' + T + '/usedAt').set(TS));
  await assertFails(db().ref('invites/' + T).get()); await assertFails(db('mama').ref('invites/' + T + '/usedAt').set(TS));
});
test('a link dies after 24 hours and cannot be renewed or backdated', async () => {
  await seed('invites/' + T, { uid: 'mama', email: 'm@x.rs', createdAt: Date.now() - 86400001 });
  await assertFails(db().ref('invites/' + T).get()); await assertFails(db('mama').ref('invites/' + T + '/usedAt').set(TS));
  await assertFails(db('mama').ref('invites/' + T).set({ uid: 'mama', email: 'm@x.rs', createdAt: TS }));
  await assertFails(db('mama').ref('invites/' + 'b'.repeat(40)).set({ uid: 'mama', email: 'm@x.rs', createdAt: Date.now() + 9e9 }));
});
test('the 6-digit code: made with the emailed link, read only by its parent', async () => {
  const K = 'b'.repeat(64), pin = (o) => ({ token: K, code: '042137', at: TS, ...o }); await seed('invites/' + K, { uid: 'mama', email: 'm@x.rs', createdAt: Date.now() });
  await assertSucceeds(db().ref('confirm/mama').set(pin())); await assertSucceeds(db('mama', false).ref('confirm/mama').get()); await assertFails(db().ref('confirm/mama').get()); await assertFails(db('zli').ref('confirm/mama').get());
  await assertFails(db().ref('confirm/zli').set(pin())); await assertFails(db().ref('confirm/mama').set(pin({ token: 'c'.repeat(64) }))); await assertFails(db().ref('confirm/mama').set(pin({ code: '12345' }))); await assertFails(db().ref('confirm/mama').set(pin({ x: 1 }))); await assertFails(db().ref('confirm/mama').remove()); await assertFails(db('zli').ref('confirm/mama').remove());
  await assertSucceeds(db('mama', false).ref('confirm/mama').remove()); await seed(`invites/${K}/usedAt`, Date.now()); await assertFails(db().ref('confirm/mama').set(pin()));
  await seed('invites/' + K, { uid: 'mama', email: 'm@x.rs', createdAt: Date.now() - 86400001 }); await assertFails(db().ref('confirm/mama').set(pin()));
});
test('phone notifications: only my own phone, only real push services', async () => {
  const P = 'devices/dev1/control/push/', v = (url) => ({ url, pub: 'p', key: 'k' }), ok = v('https://fcm.googleapis.com/fcm/send/x');
  for (const u of ['https://fcm.googleapis.com/fcm/send/x', 'https://updates.push.services.mozilla.com/wpush/v2/x', 'https://web.push.apple.com/x', 'https://wns2-par02p.notify.windows.com/w/?token=x']) await assertSucceeds(db('mama').ref(P + 'mama/a').set(v(u)));
  for (const u of ['http://fcm.googleapis.com/x', 'https://zli.rs/fcm.googleapis.com/', 'https://evilgoogleapis.com/x', 'http://127.0.0.1/']) await assertFails(db('mama').ref(P + 'mama/a').set(v(u)));
  await assertFails(db('mama').ref(P + 'tata/a').set(ok)); await assertFails(db('dev1').ref(P + 'dev1/a').set(ok)); await assertFails(db('zli').ref(P + 'zli/a').set(ok)); await assertFails(db('mama').ref(P + 'mama/a').set({ ...ok, x: 1 })); await assertSucceeds(db('mama').ref(P + 'mama').remove());
});
test('the owner can delete the whole device', async () => { await assertSucceeds(db('mama').ref('devices/dev1').remove()); });
test('an unconfirmed parent gets one computer and no dashboard', async () => {
  await seed('devices/dev2/owner', 'mama'); await seed('devices/dev3/owner', 'mama'); const m = db('mama', false);
  await assertSucceeds(m.ref('devices/dev2/control').set({ lang: 'sr' })); await assertSucceeds(m.ref('users/mama/lang').set('sr')); await assertSucceeds(m.ref('users/mama/devices/dev2').set(true));
  await assertFails(m.ref('devices/dev3/control').set({ lang: 'sr' })); await assertFails(m.ref('users/mama/devices/dev3').set(true)); await assertFails(m.ref('users/mama/devices').remove());
  await assertFails(m.ref('devices/dev2/control/locked').set(true)); await assertFails(m.ref('devices/dev2/state').get()); await assertFails(m.ref('devices/dev2').remove());
});
test('a confirmed parent adds as many computers as they like', async () => { for (const d of ['dev2', 'dev3', 'dev4']) { await seed(`devices/${d}/owner`, 'mama'); await assertSucceeds(db('mama').ref(`devices/${d}/control`).set({ lang: 'sr' })); await assertSucceeds(db('mama').ref('users/mama/devices/' + d).set(true)); } });

const guest = (u, ok = true) => env.authenticatedContext(u, { email_verified: ok, email: u + '@x.rs' }).database();
const joinAs = (u, k = T, ok = true, fam = 'mama') => guest(u, ok).ref().update({ [`joins/${k}/usedBy`]: u, [`families/${fam}/members/${u}`]: { email: u + '@x.rs', token: k }, [`users/${u}/families/${fam}`]: true });
const invite = (at = Date.now()) => seed('joins/' + T, { family: 'mama', email: 'mama@x.rs', createdAt: at });
test('only the owner can invite to their family', async () => { await assertSucceeds(db('mama').ref('joins/' + T).set({ family: 'mama', email: 'm@x.rs', createdAt: TS })); await assertFails(db('zli').ref('joins/' + 'c'.repeat(40)).set({ family: 'mama', email: 'm@x.rs', createdAt: TS })); await assertFails(db('mama', false).ref('joins/' + 'd'.repeat(40)).set({ family: 'mama', email: 'm@x.rs', createdAt: TS })); });
test('a guardian joins with the link, once, and gets the computers', async () => {
  await seed('users/mama/devices/dev1', true); await seed('devices/dev1/control', { code: { hash: 'h', salt: 's', iter: 1 } }); await invite();
  await assertFails(guest('tata').ref('devices/dev1/state').get()); await assertFails(joinAs('tata', T, false)); await assertSucceeds(joinAs('tata')); await assertFails(joinAs('zli'));
  const p = guest('tata'); await assertSucceeds(p.ref('users/mama/devices').get()); await assertFails(p.ref('users/mama').get()); await assertSucceeds(p.ref('devices/dev1/state').get()); await assertSucceeds(p.ref('devices/dev1/control/locked').set(true));
  await assertSucceeds(p.ref('devices/dev1/control/codes/tata').set({ hash: 'x', salt: 's', iter: 1 })); await assertFails(p.ref('devices/dev1/control/codes/baka').set({ hash: 'x', salt: 's', iter: 1 })); await assertFails(p.ref('devices/dev1/control/code').set({ hash: 'x', salt: 's', iter: 1 }));
  await assertFails(p.ref('devices/dev1').remove()); await assertFails(p.ref('joins/' + 'e'.repeat(40)).set({ family: 'mama', email: 'x', createdAt: TS })); await assertFails(p.ref('families/mama/members/baka').set({ email: 'b@x.rs', token: T }));
});
test('a guardian can add a computer to the family', async () => { await invite(); await assertSucceeds(joinAs('tata')); await seed('devices/dev9/owner', 'mama'); await assertSucceeds(guest('tata').ref('users/mama/devices/dev9').set(true)); await assertFails(guest('tata').ref('users/mama/devices/dev9').remove()); await seed('devices/dev8/owner', 'neko'); await assertFails(guest('tata').ref('users/mama/devices/dev8').set(true)); });
test('an old or made up family link does nothing', async () => { await invite(Date.now() - 86400001); await assertFails(joinAs('tata')); await assertFails(joinAs('tata', 'f'.repeat(40))); await assertFails(guest('tata').ref('families/mama/members/tata').set({ email: 'tata@x.rs', token: T })); await assertFails(guest('tata').ref('users/tata/families/mama').set(true)); });
test('a removed guardian loses everything at once', async () => { await invite(); await assertSucceeds(joinAs('tata')); await assertFails(guest('zli').ref('families/mama/members/tata').remove()); await assertSucceeds(db('mama').ref('families/mama/members/tata').remove()); await assertFails(guest('tata').ref('devices/dev1/state').get()); await assertFails(guest('tata').ref('devices/dev1/control/locked').set(false)); await assertFails(guest('tata').ref('users/mama/devices').get()); await assertFails(joinAs('tata')); });

// Notifications on this phone. Every browser makes its own key; the child's computer uses it to call the phone directly, so there is no server in between.
import { del, put, read, token } from './fb.js';
import { lang } from './i18n.js';
const b64 = (b) => btoa(String.fromCharCode(...new Uint8Array(b))), url64 = (b) => b64(b).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const raw = (s) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
export const supported = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
// iPhone and iPad allow notifications only for a site added to the home screen
export const needsHome = () => !supported() && (/iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1));
const saved = () => { try { return JSON.parse(localStorage.getItem('push')); } catch { return null; } };
export const isOn = (uid) => supported() && Notification.permission === 'granted' && saved()?.uid === uid;
const place = (d, s) => `devices/${d}/control/push/${s.uid}/${s.id}`;
async function subscribe(s) {
  await navigator.serviceWorker.register('/sw.js?l=' + lang()); const reg = await navigator.serviceWorker.ready, old = await reg.pushManager.getSubscription();
  if (old && url64(old.options.applicationServerKey) === s.pub) return old;
  await old?.unsubscribe(); return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: raw(s.pub) });
}
// Run whenever the dashboard opens: a new computer, a new language or a changed address reaches every child's computer.
export async function sync(uid, ids) {
  if (!isOn(uid)) return; const s = saved(), sub = await subscribe(s), v = { url: sub.endpoint, pub: s.pub, key: s.key };
  await Promise.all(ids.map(async (d) => { if ((await read(place(d, s)))?.url !== v.url) await put(place(d, s), v); }));
}
export async function turnOn(uid, ids) {
  if ((await Notification.requestPermission()) !== 'granted') throw { key: 'nDenied' };
  const k = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
  localStorage.setItem('push', JSON.stringify({ uid, id: token().slice(0, 16), pub: url64(await crypto.subtle.exportKey('raw', k.publicKey)), key: b64(await crypto.subtle.exportKey('pkcs8', k.privateKey)) }));
  try { await sync(uid, ids); } catch (e) { console.error(e); await turnOff(ids).catch(() => {}); throw { key: 'nFail' }; }
}
export async function turnOff(ids) {
  const s = saved(); localStorage.removeItem('push'); if (!s || !supported()) return;
  await (await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription())?.unsubscribe();
  await Promise.all(ids.map((d) => del(place(d, s))));
}

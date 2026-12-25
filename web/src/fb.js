import { initializeApp } from 'firebase/app';
import { getAuth, connectAuthEmulator } from 'firebase/auth';
import { getDatabase, connectDatabaseEmulator, ref, onValue, serverTimestamp, set, update, remove, get } from 'firebase/database';
// These values identify the project; they are not secrets. database.rules.json is what protects the data.
const app = initializeApp({
  apiKey: 'AIzaSyCTofVhdusVwtP96IybyR4GS1uldsSanjc', authDomain: 'lintime.firebaseapp.com', projectId: 'lintime',
  databaseURL: 'https://lintime-default-rtdb.firebaseio.com', appId: '1:1022637517409:web:d59e07252e78a7b72f1820',
});
export const auth = getAuth(app);
export const db = getDatabase(app);
if (import.meta.env.DEV) { connectAuthEmulator(auth, 'http://127.0.0.1:9099', { disableWarnings: true }); connectDatabaseEmulator(db, '127.0.0.1', 9000); }
const at = (p) => ref(db, p);
export const now = serverTimestamp;
export const put = (p, v) => set(at(p), v), patch = (p, v) => update(at(p), v), del = (p) => remove(at(p)), read = async (p) => (await get(at(p))).val();
export const watch = (p, f, bad) => onValue(at(p), (s) => f(s.val()), bad);
// Realtime Database keys may not contain . # $ / [ ]
export const enc = (s) => s.replace(/[.#$/[\]]/g, (c) => ({ '.': ',', '#': '~h', $: '~d', '/': '~s', '[': '~l', ']': '~r' })[c]);
export const dec = (s) => s.replace(/,/g, '.').replace(/~([hdslr])/g, (_, c) => ({ h: '#', d: '$', s: '/', l: '[', r: ']' })[c]);
const hex = (b) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('');
export const token = () => hex(crypto.getRandomValues(new Uint8Array(32)));
// The child's computer checks the code offline, so it gets a slow salted hash and never the code itself.
export async function hashCode(code, salt = hex(crypto.getRandomValues(new Uint8Array(16))), iter = 600000) {
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(code), 'PBKDF2', false, ['deriveBits']);
  const bytes = new Uint8Array(salt.match(/../g).map((x) => parseInt(x, 16)));
  return { salt, iter, hash: hex(await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: bytes, iterations: iter }, key, 256)) };
}
export async function syncCode(uid, code) {
  const places = Object.keys((await read(`users/${uid}/devices`)) || {}).map((id) => `devices/${id}/control/code`);
  for (const f of Object.keys((await read(`users/${uid}/families`)) || {})) for (const id of Object.keys((await read(`users/${f}/devices`).catch(() => null)) || {})) places.push(`devices/${id}/control/codes/${uid}`);
  await Promise.all(places.map(async (p) => {
    const old = await read(p);
    if (old && (await hashCode(code, old.salt, old.iter)).hash === old.hash) return;
    await put(p, await hashCode(code));
  }));
}
export const errKey = (e) => ({ PERMISSION_DENIED: 'eAny', 'auth/too-many-requests': 'eMany', 'auth/network-request-failed': 'eNet', 'auth/weak-password': 'eShort', 'auth/invalid-credential': 'eLogin', 'auth/wrong-password': 'eLogin', 'auth/user-not-found': 'eLogin', 'auth/invalid-email': 'eLogin', 'auth/email-already-in-use': 'eUsed', 'auth/invalid-action-code': 'linkBad', 'auth/expired-action-code': 'linkBad' })[e?.code] || 'eAny';

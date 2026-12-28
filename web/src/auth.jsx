import { useEffect, useState } from 'preact/hooks';
import { applyActionCode, createUserWithEmailAndPassword, confirmPasswordReset, sendEmailVerification, sendPasswordResetEmail, signOut, signInWithEmailAndPassword, verifyBeforeUpdateEmail, verifyPasswordResetCode } from 'firebase/auth';
import { auth, del, now, patch, put, read, syncCode, token } from './fb.js';
import { lang, t } from './i18n.js';
import { Field, go, Link, Logo, useJob } from './ui.jsx';
const DAY = 864e5;
const Shell = ({ children }) => <div class="center"><Logo size={44} /><main class="sheet card" style="display:block">{children}</main></div>;
const Msg = ({ title, text, children }) => <Shell><div class="col"><h1>{title}</h1>{text && <p>{text}</p>}{children || <Link to="/panel" class="btn">{t('back')}</Link>}</div></Shell>;
async function enter(email, code) {
  auth.languageCode = lang();
  const { user } = await signInWithEmailAndPassword(auth, email.trim(), code);
  if (user.emailVerified) await syncCode(user.uid, code).catch(console.error); // a reset code must reach the computers too
  return user;
}
export function Login() {
  const [sent, setSent] = useState(false), [email, setEmail] = useState(''), [s, run] = useJob();
  if (sent) return <Msg title={t('checkMail')} text={t('checkMailD')}><button class="btn" onClick={() => setSent(false)}>{t('back')}</button></Msg>;
  return <Shell><form class="col" onSubmit={run(async (e) => { await enter(email, e.target.code.value); })}>
    <h1>{t('login')}</h1><Field label={t('email')} type="email" name="email" autocomplete="username" required value={email} onInput={(e) => setEmail(e.target.value)} />
    <Field label={t('code')} type="password" name="code" autocomplete="current-password" required />
    {s.err && <p class="err" role="alert">{s.err}</p>}<button class="btn pri" disabled={s.busy}>{t('enter')}</button>
    <div class="col" style="gap:10px;border-top:1px solid var(--line);padding-top:18px"><button type="button" class="btn" disabled={s.busy} onClick={run(async () => { if (!/^\S+@\S+$/.test(email)) { document.querySelector('[name=email]').reportValidity(); return; } auth.languageCode = lang(); try { await sendPasswordResetEmail(auth, email.trim()); } catch (x) { if (x.code !== 'auth/user-not-found') throw x; } setSent(true); })}>{t('forgot')}</button><span class="mut" style="font-size:15px">{t('forgotD')}</span></div>
  </form></Shell>;
}
const Pin = ({ err, busy }) => <><Field label={t('pin')} type="text" name="pin" class="pin" inputmode="numeric" autocomplete="one-time-code" maxLength={7} required />{err && <p class="err" role="alert">{err}</p>}<button class="btn pri" disabled={busy}>{t('pinGo')}</button></>;
// Shown until the address is confirmed; the database refuses the dashboard and further computers until then.
export function Confirm({ user, done }) {
  const [sent, setSent] = useState(false), [s, run] = useJob();
  // The page behind the emailed link shows a 6-digit code; it is typed in here, where the parent is signed in.
  const check = async (e) => {
    const pin = e.target.pin.value.replace(/\D/g, ''), c = await read(`confirm/${user.uid}`); await user.reload();
    if (!auth.currentUser.emailVerified) throw { key: 'notYet' }; if (!c || c.code !== pin) throw { key: 'pinBad' };
    await auth.currentUser.getIdToken(true); await Promise.all([put(`invites/${c.token}/usedAt`, now()), del(`confirm/${user.uid}`)]).catch(console.error); done();
  };
  return <Shell><div class="col"><h1>{t('confirm')}</h1><p>{t('confirmD', user.email)}</p><form class="col" onSubmit={run(check)}><Pin err={s.err} busy={s.busy} /></form>
    <button class="btn" aria-live="polite" disabled={s.busy || sent} onClick={run(async () => { const k = token(); await put('invites/' + k, { uid: user.uid, email: user.email, createdAt: now() }); auth.languageCode = lang(); await sendEmailVerification(user, { url: `${location.origin}/ulaz?t=${k}` }); setSent(true); })}>{t(sent ? 'again1' : 'again')}</button>
    <button class="btn" onClick={() => signOut(auth)}>{t('logout')}</button></div></Shell>;
}
// The page behind the emailed link. ?t= first entry, ?c= confirming an email change from the old address.
export function Entry() {
  const q = new URLSearchParams(location.search), tok = q.get('t'), chg = q.get('c');
  const [inv, setInv] = useState(chg ? { email: '' } : undefined), [done, setDone] = useState(false), [s, run] = useJob(), [mail, setMail] = useState('');
  useEffect(() => { if (tok) read('invites/' + tok).then((v) => setInv(v || null), () => setInv(null)); else if (!chg) setInv(null); }, []);
  if (inv === undefined) return <Shell><p>{t('loading')}</p></Shell>;
  if (inv === null) return <Msg title={t('linkBad')} text={t('linkBadD')}><Link to="/panel" class="btn pri">{t('login')}</Link></Msg>;
  if (done) return <Msg title={t('checkMail')} text={t('changeNext')} />;
  if (tok) return <Code tok={tok} inv={inv} />;
  return <Shell><form class="col" onSubmit={run(async (e) => {
    const user = await enter(inv.email || mail, e.target.code.value);
    const c = await read(`users/${user.uid}/emailChange`);
    if (!c || c.token !== chg || Date.now() - c.at > DAY) throw { key: 'linkBad' };
    await verifyBeforeUpdateEmail(user, c.email); await del(`users/${user.uid}/emailChange`); setDone(true);
  })}><h1>{t('mailOk')}</h1><p>{t('enterCodeChange')}</p>
    <Field label={t('email')} type="email" autocomplete="username" required value={inv.email || mail} readOnly={!!inv.email} onInput={(e) => setMail(e.target.value)} />
    <Field label={t('code')} type="password" name="code" autocomplete="current-password" required />{s.err && <p class="err" role="alert">{s.err}</p>}<button class="btn pri" disabled={s.busy}>{t('enter')}</button></form></Shell>;
}
// Makes the 6-digit code that the parent types on the computer (or in the browser) where LinTime is waiting.
function Code({ tok, inv }) {
  const [code, setCode] = useState(''), [s, run] = useJob();
  const make = run(async () => { const n = String(crypto.getRandomValues(new Uint32Array(1))[0] % 1000000).padStart(6, '0'); await put(`confirm/${inv.uid}`, { token: tok, code: n, at: now() }); setCode(n); });
  useEffect(() => { make(); }, []);
  return <Shell><div class="col"><h1>{t('mailOk')}</h1>{code ? <><p>{t('pinHere')}</p><output class="code6" aria-label={code.split('').join(' ')}>{code.slice(0, 3)} {code.slice(3)}</output><p class="mut">{t('pinSkip')}</p></> : s.err ? <><p class="err" role="alert">{s.err}</p><button class="btn" onClick={make}>{t('pinAgain')}</button></> : <p>{t('loading')}</p>}
    <Link to="/panel" class="btn">{t('openDash')}</Link></div></Shell>;
}
// The page behind a family invitation: /porodica?t=
export function Join() {
  const tok = new URLSearchParams(location.search).get('t'), [inv, setInv] = useState(undefined), [fresh, setFresh] = useState(true), [sent, setSent] = useState(false), [s, run] = useJob(), [mail, setMail] = useState('');
  useEffect(() => { if (!/^[0-9a-f]{64}$/.test(tok || '')) return setInv(null); read('joins/' + tok).then((v) => setInv(v || null), () => setInv(null)); return auth.onAuthStateChanged((u) => { if (u) { setMail(u.email); setFresh(false); } }); }, []);
  if (inv === undefined) return <Shell><p>{t('loading')}</p></Shell>;
  if (inv === null) return <Msg title={t('linkBad')} text={t('joinBad')}><Link to="/panel" class="btn pri">{t('login')}</Link></Msg>;
  if (sent) return <Msg title={t('checkMail')} text={t('joinMail', mail)}><button class="btn pri" onClick={() => { setSent(false); setFresh(false); }}>{t('confirmed')}</button></Msg>;
  return <Shell><form class="col" onSubmit={run(async (e) => {
    const code = e.target.code.value; auth.languageCode = lang();
    if (fresh) { if (code.length < 6) throw { key: 'eShort' }; if (code !== e.target.code2.value) throw { key: 'eMatch' }; }
    const { user } = fresh ? await createUserWithEmailAndPassword(auth, mail.trim(), code) : await signInWithEmailAndPassword(auth, mail.trim(), code);
    if (!user.emailVerified) { await sendEmailVerification(user, { url: `${location.origin}/porodica?t=${tok}` }); setSent(true); return; }
    if (user.uid === inv.family) throw { key: 'joinOwn' };
    await user.getIdToken(true); await patch('/', { [`joins/${tok}/usedBy`]: user.uid, [`families/${inv.family}/members/${user.uid}`]: { email: user.email, token: tok }, [`users/${user.uid}/families/${inv.family}`]: true });
    await syncCode(user.uid, code); go('/panel');
  })}><h1>{t('join')}</h1><p>{t('joinD', inv.email)}</p>
    <div class="row" role="group" style="justify-content:flex-start">{[true, false].map((f) => <button key={f} type="button" class={'btn' + (fresh === f ? ' pri' : '')} aria-pressed={fresh === f} onClick={() => setFresh(f)}>{t(f ? 'joinNew' : 'joinHave')}</button>)}</div>
    <Field label={t('email')} type="email" name="email" autocomplete="username" required value={mail} onInput={(e) => setMail(e.target.value)} />
    <Field label={t(fresh ? 'joinCode' : 'code')} type="password" name="code" autocomplete={fresh ? 'new-password' : 'current-password'} required />{fresh && <Field label={t('repeatCode')} type="password" name="code2" autocomplete="new-password" required />}
    {s.err && <p class="err" role="alert">{s.err}</p>}<button class="btn pri" disabled={s.busy}>{t('joinGo')}</button></form></Shell>;
}
// Handles the links Firebase puts in its emails.
export function Action() {
  const q = new URLSearchParams(location.search), mode = q.get('mode'), code = q.get('oobCode');
  const [st, set] = useState('wait'), [email, setEmail] = useState(''), [s, run] = useJob();
  useEffect(() => { (async () => { try {
    if (mode === 'resetPassword') { setEmail(await verifyPasswordResetCode(auth, code)); return set('reset'); }
    await applyActionCode(auth, code); await auth.currentUser?.reload().then(() => auth.currentUser.getIdToken(true)).catch(() => {});
    let next; try { next = new URL(q.get('continueUrl')); } catch { /* none */ }
    if (next?.origin === location.origin) go(next.pathname + next.search); else set('ok');
  } catch { set('bad'); } })(); }, []);
  if (st === 'wait') return <Shell><p>{t('loading')}</p></Shell>;
  if (st === 'bad') return <Msg title={t('linkBad')} text={t('linkBadD')}><Link to="/panel" class="btn pri">{t('login')}</Link></Msg>;
  if (st === 'ok') return <Msg title={t('mailOk')}><Link to="/panel" class="btn pri">{t('openDash')}</Link></Msg>;
  return <Shell><form class="col" onSubmit={run(async (e) => { const { a, b } = e.target; if (a.value.length < 6) throw { key: 'eShort' }; if (a.value !== b.value) throw { key: 'eMatch' }; await confirmPasswordReset(auth, code, a.value); await enter(email, a.value); go('/panel'); })}>
    <h1>{t('newCode')}</h1><input type="hidden" autocomplete="username" value={email} /><Field label={t('newCode')} type="password" name="a" autocomplete="new-password" required /><Field label={t('repeatCode')} type="password" name="b" autocomplete="new-password" required />{s.err && <p class="err" role="alert">{s.err}</p>}<button class="btn pri" disabled={s.busy}>{t('saveCode')}</button></form></Shell>;
}

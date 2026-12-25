import { useState } from 'preact/hooks';
import { t, lang, setLang, LANGS } from './i18n.js';
export const REPO = 'https://github.com/bakipakilaki-cpu/lintime';
export const CMD = 'curl -fsSL https://lintime.web.app/install.sh | sudo bash';
export const go = (p) => { history.pushState(null, '', p); dispatchEvent(new PopStateEvent('popstate')); scrollTo(0, 0); };
export const Link = ({ to, children, ...p }) => <a href={to} {...p} onClick={(e) => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); go(to); }}>{children}</a>;
export const Mark = ({ size = 40, spin }) => <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" rx="9" fill="#0B5D3B" /><circle cx="20" cy="20" r="12.5" fill="none" stroke="#FFF" stroke-width="2.6" /><g fill="none" stroke="#B4F05A" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path class={spin ? 'hands' : ''} d="M13.6 14.6 20 20l-6.4 5.4" /><path d="M22.5 25.4H27" /></g></svg>;
export const Logo = (p) => <Link to="/" class="logo"><Mark {...p} />LinTime</Link>;
export const Field = ({ label, ...p }) => <label class="f">{label}<input {...p} /></label>;
export const Langs = ({ on }) => <div class="langs" role="group" aria-label={t('language')}>{LANGS.map((l) => <button key={l} type="button" aria-pressed={lang() === l} onClick={() => { setLang(l); on(); }}><span>{l.toUpperCase()}</span></button>)}</div>;
export function Copy({ cls = 'lime' }) {
  const [ok, set] = useState(false);
  return <button type="button" class={'btn ' + cls} aria-live="polite" onClick={async () => { try { await navigator.clipboard.writeText(CMD); set(true); setTimeout(() => set(false), 2000); } catch { getSelection().selectAllChildren(document.querySelector('.cmd code')); } }}>{t(ok ? 'copied' : 'copy')}</button>;
}
const HUES = ['#3F6B1F', '#B45309', '#8A2C7A', '#1F3A5F', '#B3201B', '#9A5B00', '#4A5A52', '#2456C7'];
export function Icon({ src, name }) {
  if (src?.startsWith('data:image/')) return <img class="ic" src={src} alt="" />;
  const n = name || '?'; let h = 0; for (const c of n) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return <span class="ic" aria-hidden="true" style={{ background: HUES[h % HUES.length] }}>{n.slice(0, 1).toUpperCase() + n.slice(1, 2)}</span>;
}
// Runs an async action from a form: shows progress, turns failures into a readable message.
export function useJob() {
  const [s, set] = useState({ busy: false, err: '' });
  const run = (f) => async (e) => { e?.preventDefault?.(); set({ busy: true, err: '' }); try { await f(e); set({ busy: false, err: '' }); } catch (x) { const { errKey } = await import('./fb.js'); if (!x?.code && !x?.key) console.error(x); set({ busy: false, err: t(x?.key || errKey(x)) }); } };
  return [s, run];
}

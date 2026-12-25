import '@fontsource-variable/onest';
import '@fontsource-variable/jetbrains-mono';
import './style.css';
import { render } from 'preact';
import { lazy, Suspense } from 'preact/compat';
import { useEffect, useReducer } from 'preact/hooks';
import { lang, setLang, t } from './i18n.js';
import Home from './home.jsx';
const Panel = lazy(() => import('./panel.jsx')), Entry = lazy(() => import('./auth.jsx').then((m) => ({ default: m.Entry }))), Join = lazy(() => import('./auth.jsx').then((m) => ({ default: m.Join }))), Action = lazy(() => import('./auth.jsx').then((m) => ({ default: m.Action })));
function App() {
  const [, redraw] = useReducer((n) => n + 1, 0);
  useEffect(() => { addEventListener('popstate', redraw); return () => removeEventListener('popstate', redraw); }, []);
  const p = location.pathname.replace(/\/$/, '');
  const Page = { '/panel': Panel, '/ulaz': Entry, '/akcija': Action, '/porodica': Join }[p];
  return Page ? <Suspense fallback={<div class="center">{t('loading')}</div>}><Page redraw={redraw} key={p} /></Suspense> : <Home redraw={redraw} />;
}
const q = new URLSearchParams(location.search).get('lang'); setLang(['sr', 'en', 'ru'].includes(q) ? q : lang());
render(<App />, document.getElementById('app'));

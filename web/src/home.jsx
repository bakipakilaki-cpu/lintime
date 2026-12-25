import { useEffect, useState } from 'preact/hooks';
import { t, dur } from './i18n.js';
import { CMD, Copy, Langs, Link, Logo, Mark, REPO } from './ui.jsx';
function Demo() {
  const [step, set] = useState(3);
  useEffect(() => { if (matchMedia('(prefers-reduced-motion: reduce)').matches) return; set(0); const x = [[1, 2800], [2, 4800], [3, 5200]].map(([s, ms]) => setTimeout(() => set(s), ms)); return () => x.forEach(clearTimeout); }, []);
  const rows = [['#2456C7', 'game', 40], ['#B45309', 'browser', 30], ['#12211A', 'terminal', 15]];
  return <div class="demo" role="img" aria-label={t('demoAlt')}>
    <div class="row" style="padding:24px 28px 20px;align-items:flex-end"><div><div class="mut" style="font-size:15px">{t('demoDay')}</div><div class="huge" style="font-size:44px">{dur(85)}</div></div><strong>{dur(step === 3 ? 50 : 35)}</strong></div>
    <div style="padding:0 28px"><div class="bar"><i style={{ width: step === 3 ? '63%' : '71%' }} /></div></div>
    <ul>{rows.map(([c, k, m]) => <li key={k}><span class="ic" style={{ background: c, color: k === 'terminal' ? '#B4F05A' : '#fff' }}>{k === 'terminal' ? '>_' : t(k).slice(0, 2)}</span><span style="flex:1">{t(k)}</span><span>{dur(m)}</span></li>)}</ul>
    <footer>{step === 0 && <span class="mut">{t('noReq')}</span>}{(step === 1 || step === 2) && <div class="pop row" style="flex:1;flex-wrap:nowrap"><strong>{t('demoAsk')}</strong><span class="btn pri" style={{ transform: step === 2 ? 'scale(.94)' : 'none', background: step === 2 ? '#073F28' : '' }}>{t('approve')}</span></div>}{step === 3 && <span class="pop"><span class="hl">{t('demoAdded')}</span></span>}</footer>
  </div>;
}
export default function Home({ redraw }) {
  const table = [['w1', 'yes', 'w1c'], ['w2', 'yes', 'canAsk'], ['w3', 'yes', 'no'], ['w4', 'approves', 'canAsk'], ['w5', 'yes', 'no'], ['w6', 'viewOnly', 'seesNote']];
  return <div class="home">
    <header><div class="wrap row"><Logo spin /><div class="row" style="gap:8px 20px"><Langs on={redraw} /><a href={REPO} style="line-height:44px;font-weight:500;text-decoration:none">GitHub</a><Link to="/panel" class="btn pri">{t('dash')}</Link></div></div></header>
    <main style="display:block;padding:0">
      <section class="wrap hero"><div class="col" style="gap:24px"><h1>{t('h1a')} <span class="mark">{t('h1b')}</span></h1><p style="font-size:19px;color:#3b4b43;max-width:30em">{t('lead')}</p>
        <div class="col" style="gap:10px"><div class="row"><strong style="font-size:15px">{t('run')}</strong><Copy /></div><div class="cmd type"><code>{CMD}</code></div></div><p class="mut" style="font-size:15px">{t('free')}</p></div><Demo /></section>
      <div class="band"><section class="wrap sec"><h2>{t('steps')}</h2><ol class="steps rise">{[1, 2, 3].map((n) => <li key={n}><b>{n}</b><h3>{t('s' + n)}</h3><p style="color:#3b4b43">{t(`s${n}d`)}</p></li>)}</ol></section></div>
      <section class="wrap sec"><h2>{t('who')}</h2><div class="sheet scroll rise"><table><thead><tr><td style="width:56%" /><th scope="col">{t('parent')}</th><th scope="col">{t('child')}</th></tr></thead><tbody>{table.map((r) => <tr key={r[0]}><th scope="row">{t(r[0])}</th><td>{t(r[1])}</td><td>{t(r[2])}</td></tr>)}</tbody></table></div></section>
      <section class="cta"><div class="wrap row"><div style="flex:1 1 420px"><h2>{t('have')}</h2><p style="font-size:18px;color:#ddede4">{t('haveD')}</p></div><Link to="/panel" class="btn lime big">{t('openDash')}</Link></div></section>
    </main>
    <footer class="wrap row mut" style="padding-top:32px;padding-bottom:32px;font-size:15px"><span>{t('foot')}</span><a href={REPO}>{t('source')}</a></footer>
  </div>;
}

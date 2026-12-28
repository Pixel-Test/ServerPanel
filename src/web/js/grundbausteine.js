/* Datei: web/js/grundbausteine.js – Oberfläche, Grundbausteine: Elemente bauen (h), Server-Anfragen (api), Dialoge, Meldungen, Formate und Bauteile für alle Seiten. */
'use strict';
/* ===================== Grundbausteine ===================== */
const NS = 'http://www.w3.org/2000/svg';
const S = { me: null, page: null, view: null, lampTested: false, bkTab: 'status' };
try { const t = sessionStorage.getItem('sp_bktab'); if (['status', 'restore', 'cloud', 'settings'].includes(t)) S.bkTab = t; } catch (e) { /* egal */ }

function add(e, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k == null || k === false) continue;
    e.append(k instanceof Node ? k : document.createTextNode(String(k)));
  }
}
// append/prepend/replaceChildren schreiben null und false sonst als Text „null“ auf die Seite: hier ausfiltern
for (const k of ['append', 'prepend', 'replaceChildren']) {
  const orig = Element.prototype[k];
  Element.prototype[k] = function (...a) { return orig.apply(this, a.filter(x => x != null && x !== false)); };
}
// Ruhiges Aktualisieren: Das Panel baut Kästen mit neuen Werten alle paar Sekunden neu auf. Eingeblendet wird nur nach einem Seitenwechsel oder Klick auf einen
// Reiter, sonst steht das Neue sofort fertig da (kein Verschwinden, Hereinrutschen oder Neustart von Pulsieren und Balken).
const CALM_ENTRY = new Set(['rise', 'ledon', 'hipop', 'lampon', 'gmpop', 'gmnew', 'navbar', 'logobar']);
let calmUntil = 0, calmStill = false;
function showMotion(ms) { calmUntil = Math.max(calmUntil, performance.now() + ms); }
showMotion(1500);
document.addEventListener('click', ev => { if (ev.target.closest && ev.target.closest('.tab, [role=tab], summary, .login button')) showMotion(900); }, true);
document.addEventListener('pointermove', () => { if (calmStill) { calmStill = false; document.querySelectorAll('.still').forEach(e => e.classList.remove('still')); } }, { passive: true, capture: true });
new MutationObserver(list => {
  const fresh = performance.now() < calmUntil;
  for (const m of list) for (const n of m.addedNodes) {
    if (n.nodeType !== 1 || !n.isConnected || n.closest('.toasts, dialog > .dh')) continue;
    if (!fresh && n.closest('.main')) { n.classList.add('still'); calmStill = true; }      // auch unter dem Mauszeiger springt nichts
    if (!n.getAnimations) continue;
    for (const a of n.getAnimations({ subtree: true })) {
      if (!a.animationName) continue;
      if (a.effect.getComputedTiming().iterations === Infinity) a.startTime = 0;           // Dauer-Animationen laufen im selben Takt weiter statt von vorn
      else if (!fresh && CALM_ENTRY.has(a.animationName)) a.finish();
    }
  }
}).observe(document.documentElement, { childList: true, subtree: true });
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  if (attrs) for (const k in attrs) {
    const v = attrs[k];
    if (v == null || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'value' || k === 'checked' || k === 'disabled' || k === 'selected') e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  add(e, kids);
  return e;
}
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

const IC = {
  shield: '<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"/><path d="M9 12l2.2 2.2L15.5 10"/>',
  net: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
  gauge: '<path d="M4 16a8 8 0 1 1 16 0"/><path d="M12 16l4.2-5.4"/><circle cx="12" cy="16" r="1.3"/>',
  backup: '<rect x="3" y="14" width="18" height="6" rx="2"/><path d="M12 3v8"/><path d="M8.5 7.5L12 11l3.5-3.5"/><circle cx="17.5" cy="17" r=".8"/>',
  disk: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  users: '<circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/><circle cx="17" cy="9" r="2.4"/><path d="M17 14c2.5 0 4.5 2 4.5 4.5"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  power: '<path d="M12 3v8"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/>',
  nas: '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01M11 7.5h6M11 16.5h6"/>',
  server: '<rect x="3" y="4" width="18" height="6" rx="1.5"/><rect x="3" y="14" width="18" height="6" rx="1.5"/><circle cx="7" cy="7" r=".9"/><circle cx="7" cy="17" r=".9"/>',
  out: '<path d="M9 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4"/><path d="M16 8l4 4-4 4"/><path d="M20 12H9"/>',
  file: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  more: '<rect x="4" y="4" width="6.5" height="6.5" rx="2"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="2"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="2"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="2"/>',
  web: '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><path d="M3 9.2h18"/><circle cx="6.3" cy="6.9" r=".7"/><circle cx="8.7" cy="6.9" r=".7"/><path d="M8 14h8M8 16.6h5"/>',
  game: '<rect x="2.5" y="7" width="19" height="10.5" rx="4.5"/><path d="M7.5 10.2v4M5.5 12.2h4"/><circle cx="15.4" cy="11.2" r=".9"/><circle cx="17.6" cy="13.4" r=".9"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  play: '<path d="M7 5l12 7-12 7z"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  up: '<path d="M6 15l6-6 6 6"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
  eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  eyeoff: '<path d="M3 3l18 18"/><path d="M10.6 5.1A9.7 9.7 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3.2 3.9M6.5 6.6A17 17 0 0 0 2 12s4 7 10 7a9.6 9.6 0 0 0 4.2-1"/>',
};
function icon(n) {
  const s = document.createElementNS(NS, 'svg');
  // feste Grundgröße, damit ein Symbol nie riesig wird
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', '20'); s.setAttribute('height', '20');
  s.setAttribute('fill', 'none');
  s.setAttribute('stroke', 'currentColor');
  s.setAttribute('stroke-width', '1.9');
  s.setAttribute('stroke-linecap', 'round');
  s.setAttribute('stroke-linejoin', 'round');
  s.setAttribute('aria-hidden', 'true');
  s.innerHTML = IC[n];
  return s;
}

/* ---------- Server-Anfragen ---------- */
async function api(path, body) {
  const o = { method: body === undefined ? 'GET' : 'POST', headers: { 'X-Panel': '1' }, credentials: 'same-origin' };
  if (body !== undefined) { o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(body); }
  let r;
  try { r = await fetch(path, o); } catch (e) { throw new Error('Keine Verbindung zum Server. Ist er eingeschaltet?'); }
  let d = {};
  try { d = await r.json(); } catch (e) { /* leer */ }
  if (r.status === 401 && path !== '/api/login') {
    if (S.me) { S.me = null; showLogin('Du wurdest abgemeldet. Bitte melde dich neu an.'); }
    throw new Error(d.error || 'Bitte anmelden.');
  }
  if (!r.ok) { const er = new Error(d.error || ('Fehler ' + r.status)); er.status = r.status; er.data = d; throw er; }
  return d;
}

/* ---------- Formate ---------- */
const nf = (v, d = 1) => v.toLocaleString(LOC(), { maximumFractionDigits: d, minimumFractionDigits: 0 });
function fmtB(n) {
  if (n == null) return '–';
  const u = ['B', 'KB', 'MB', 'GB', 'TB', 'PB']; let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return nf(n, n >= 100 || i === 0 ? 0 : 1) + ' ' + u[i];
}
const fmtRate = n => fmtB(n) + '/s';
function fmtDur(s) {
  const d = Math.floor(s / 86400), hh = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
  if (d > 0) return d + (d === 1 ? ' Tag ' : ' Tagen ') + hh + ' Std';
  if (hh > 0) return hh + ' Std ' + m + ' Min';
  return m + ' Min';
}
function fmtDate(ts) {
  return new Date(ts * 1000).toLocaleString(LOC(), { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' }) + (I18N.lang === 'en' ? '' : ' Uhr');
}
function fmtShort(ts) { return new Date(ts * 1000).toLocaleString(LOC(), { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }); }
function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 90) return 'gerade eben';
  if (s < 3600) return 'vor ' + Math.round(s / 60) + ' Min';
  if (s < 86400) return 'vor ' + Math.round(s / 3600) + ' Std';
  const d = Math.round(s / 86400);
  return 'vor ' + d + (d === 1 ? ' Tag' : ' Tagen');
}
function snapTs(sn) {
  if (sn.created) return sn.created;
  const m = sn.name.match(/(\d+)-(\d+)-(\d+)_(\d\d)(\d\d)(\d\d)/);
  return m ? new Date(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6]).getTime() / 1000 : 0;
}
function octal(m) { return (m & 0o777).toString(8).padStart(3, '0'); }

/* ---------- Meldungen & Dialoge ---------- */
function toast(msg, kind) {
  let box = document.querySelector('.toasts');
  if (!box) { box = h('div', { class: 'toasts', role: 'status', 'aria-live': 'polite' }); document.body.append(box); }
  const dur = kind === 'bad' ? 7000 : 3800;
  const bye = t => { t.classList.add('out'); setTimeout(() => t.remove(), 280); };
  const same = [...box.children].find(x => x.dataset.m === String(msg) && !x.classList.contains('out'));
  if (same) {                                            // dieselbe Meldung nicht noch einmal stapeln: nur neu starten
    clearTimeout(same._t); same.style.animation = 'none'; void same.offsetWidth; same.style.animation = '';
    const bar = same.querySelector('.tb'); if (bar) { bar.style.animation = 'none'; void bar.offsetWidth; bar.style.animation = ''; }
    same._t = setTimeout(() => bye(same), dur); return;
  }
  while (box.children.length >= 4) box.firstElementChild.remove();
  const t = h('div', { class: 'toast ' + (kind || '') }, msg, h('i', { class: 'tb' }));
  t.dataset.m = String(msg); t.style.setProperty('--d', dur + 'ms');
  box.append(t);
  t._t = setTimeout(() => bye(t), dur);
}
const fail = e => toast(e.message || String(e), 'bad');

function dialog(title, body, buttons) {
  const d = h('dialog');
  d.append(
    h('div', { class: 'dh' }, title, h('button', { class: 'btn lnk x', 'aria-label': 'Schließen', onclick: () => d.close() }, icon('x'))),
    h('div', { class: 'db' }, body)
  );
  if (buttons && buttons.length) d.append(h('div', { class: 'df' }, buttons));       // kein append(null): das würde den Text „null“ in den Dialog schreiben
  d.addEventListener('close', () => d.remove());
  document.body.append(d);
  d.showModal();
  return d;
}
function askText(title, text, placeholder) {
  return new Promise(res => {
    let val = null;
    const inp = h('input', { type: 'text', placeholder: placeholder || '', 'aria-label': 'Bestätigung', autocomplete: 'off', onkeydown: e => { if (e.key === 'Enter') { val = inp.value.trim(); d.close(); } } });
    const d = dialog(title, h('div', { class: 'stack' }, h('p', null, text), inp), [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn stop', onclick: () => { val = inp.value.trim(); d.close(); } }, 'Löschen')]);
    d.addEventListener('close', () => res(val));
    inp.focus();
  });
}
function confirmBox(title, text, okLabel, kind) {
  return new Promise(res => {
    let ok = false;
    const d = dialog(title, h('p', null, text), [
      h('button', { class: 'btn grey', onclick: () => { res(false); d.close(); } }, 'Abbrechen'),
      h('button', { class: 'btn ' + (kind || 'stop'), onclick: () => { ok = true; res(true); d.close(); } }, okLabel),   // gleich antworten, nicht erst auf das „close“-Ereignis warten
    ]);
    d.addEventListener('close', () => res(ok));
  });
}
function anyDialogOpen() { return !!document.querySelector('dialog[open]'); }

/* ---------- Bauteile ---------- */
function lamp(kind, size) { return h('span', { class: 'lamp ' + (kind || '') + (size ? ' ' + size : '') }); }

function led(n, extra) {
  const e = h('div', { class: 'led ' + (extra || '') });
  for (let i = 0; i < n; i++) e.append(h('i'));
  e.set = (pct, o) => {
    o = o || {};
    const k = Math.round(clamp(pct, 0, 100) / 100 * n);
    [...e.children].forEach((c, i) => {
      if (i >= k) { c.className = ''; return; }
      const f = (i + 1) / n * 100;
      let t = '';
      if (o.color === 'teal') t = ' t'; else if (o.color === 'info') t = ' n';
      else t = f > (o.bad || 90) ? ' b' : f > (o.warn || 70) ? ' w' : '';
      c.className = 'on' + t;
    });
  };
  return e;
}
function busyLed(n) {
  const e = h('div', { class: 'led busy' });
  for (let i = 0; i < n; i++) e.append(h('i', { style: '--i:' + i }));
  return e;
}

function rocker(on, onchange, label) {
  const b = h('button', { class: 'rocker', role: 'switch', 'aria-checked': String(!!on), 'aria-label': label, type: 'button' }, h('i'));
  b.addEventListener('click', async () => {
    if (b.disabled) return;
    const want = b.getAttribute('aria-checked') !== 'true';
    b.disabled = true;
    try { await onchange(want); b.setAttribute('aria-checked', String(want)); } catch (e) { if (!e.cancel) fail(e); }
    b.disabled = false;
  });
  b.setOn = v => b.setAttribute('aria-checked', String(!!v));
  return b;
}

function svgEl(tag, attrs) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  return e;
}
/* Schreiber-Diagramm: Linien auf Rasterpapier */
function chart(series, height) {
  const W = 600, H = 150;
  const wrap = h('div', { class: 'chart', style: height ? 'height:' + height + 'px' : null });
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none' });
  for (const f of [.25, .5, .75]) { const l = svgEl('line', { x1: 0, x2: W, y1: H * f, y2: H * f, 'vector-effect': 'non-scaling-stroke' }); l.style.stroke = 'var(--line)'; l.style.strokeWidth = '1'; svg.append(l); }
  for (let i = 1; i < 5; i++) { const l = svgEl('line', { x1: W / 5 * i, x2: W / 5 * i, y1: 0, y2: H, 'vector-effect': 'non-scaling-stroke' }); l.style.stroke = 'var(--line2)'; l.style.strokeWidth = '1'; svg.append(l); }
  const els = series.map(s => {
    const area = svgEl('polygon', { points: '' }); area.style.fill = `color-mix(in srgb, ${s.color} 14%, transparent)`;
    const line = svgEl('polyline', { points: '', fill: 'none', 'vector-effect': 'non-scaling-stroke', 'stroke-linejoin': 'round', 'stroke-linecap': 'round' });
    line.style.stroke = s.color; line.style.strokeWidth = '2.4';
    if (s.fill !== false) svg.append(area);
    svg.append(line);
    return { area, line };
  });
  const top = h('span', { class: 'ax', style: 'top:0;left:0' }), bl = h('span', { class: 'ax', style: 'bottom:0;left:0' }, 'vor 10 Min'), br = h('span', { class: 'ax', style: 'bottom:0;right:0' }, 'jetzt');
  wrap.append(svg, top, bl, br);
  wrap.update = (hist, getters, max, fmt) => {
    top.textContent = fmt(max);
    if (!hist.length) return;
    const t1 = hist[hist.length - 1][0];
    getters.forEach((g, si) => {
      const pts = hist.map(r => `${(W - (t1 - r[0]) / 600 * W).toFixed(1)},${(H - clamp(g(r) / max, 0, 1) * (H - 4) - 2).toFixed(1)}`);
      els[si].line.setAttribute('points', pts.join(' '));
      const x0 = pts[0].split(',')[0];
      els[si].area.setAttribute('points', `${x0},${H} ${pts.join(' ')} ${W},${H}`);
    });
  };
  return wrap;
}

function pickFolder(title, start, choose) {
  return new Promise(res => {
    let cur = start || '/', picked = null;
    const crumbs = h('div', { class: 'crumbs' }), list = h('div'), pathIn = h('input', { type: 'text', 'aria-label': 'Pfad', value: cur });
    const chooseBtn = h('button', { class: 'btn blue', onclick: () => { picked = cur; d.close(); } }, choose || 'Diesen Ordner wählen');
    let seq = 0;
    async function go(p) {
      const my = ++seq;                                  // nur die neueste Antwort zählt
      try {
        const r = await api('/api/fs/list?dirs=1&path=' + encodeURIComponent(p));
        if (my !== seq) return;
        cur = r.path; pathIn.value = cur; chooseBtn.textContent = (choose || 'Diesen Ordner wählen');
        crumbs.replaceChildren(h('button', { onclick: () => go('/') }, 'Server'));
        let acc = '';
        cur.split('/').filter(Boolean).forEach(part => { acc += '/' + part; const a = acc; crumbs.append(h('span', null, '/'), h('button', { onclick: () => go(a) }, part)); });
        list.replaceChildren(...(r.entries.length ? r.entries.map(e => h('div', { class: 'li click', onclick: () => go((cur === '/' ? '' : cur) + '/' + e.name) }, icon('folder'), h('span', { class: 'nm' }, e.name))) : [h('div', { class: 'empty' }, 'Keine Unterordner hier.')]));
      } catch (e) { fail(e); }
    }
    pathIn.addEventListener('keydown', ev => { if (ev.key === 'Enter') { ev.preventDefault(); go(pathIn.value.trim() || '/'); } });
    const quick = h('div', { class: 'row wrap' }, ['/', '/home', '/mnt', '/media'].map(p => h('button', { class: 'btn grey sm', onclick: () => go(p) }, p)));
    const d = dialog(title, h('div', { class: 'stack' }, quick, pathIn, crumbs, h('div', { style: 'max-height:300px;overflow:auto;border:1px solid var(--line2);border-radius:6px;padding:2px 10px' }, list)), [
      h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), chooseBtn]);
    d.addEventListener('close', () => res(picked));
    go(cur);
  });
}


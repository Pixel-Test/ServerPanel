/* Datei: web/js/sprache.js – Oberfläche: Sprache (Deutsch/Englisch). Die Texte im Programm sind deutsch; ist Englisch gewählt, werden sie hier anhand der
   Tabelle vom Server (/api/sprache?dict=1) übersetzt: Textknoten und die Attribute title, placeholder, aria-label, alt, auch wenn sie später neu entstehen. */
const I18N = { lang: 'de', exact: new Map(), pats: [], cache: new Map(), nodes: new WeakMap(), attrs: new WeakMap(), have: false, inited: false, server: 'de' };
const TR_ATTRS = ['title', 'placeholder', 'aria-label', 'alt'];
const TR_SKIP = new Set(['SCRIPT', 'STYLE', 'TEXTAREA', 'NOSCRIPT']);
const LOC = () => (I18N.lang === 'en' ? 'en-GB' : 'de-DE');
const TR_ANY = '((?:(?![.!?] [A-ZÄÖÜ(\\[]| · |\\n)[\\s\\S])+?)';                                       // Platzhalter {}: beliebiger Text, aber nicht über ein Satzende, „ · “ oder eine Zeile hinweg
const TR_NUM = '([-+≈~]?\\d[\\d.,:]*(?:\\s?(?:%|[A-Za-zµ°/]{1,6}))?)';                    // Platzhalter {#}: nur eine Zahl (mit Einheit)
const trNorm = s => s.replace(/\s+/g, ' ').trim();
function trLoad(dict) {
  I18N.exact = new Map(); I18N.pats = []; I18N.cache = new Map();
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  for (const k in dict) {
    if (k.includes('{}') || k.includes('{#}')) I18N.pats.push([k.replace(/\{#?\}/g, '').length, new RegExp('^' + k.split(/(\{#?\})/).map(x => x === '{}' ? TR_ANY : x === '{#}' ? TR_NUM : esc(x)).join('') + '$'), dict[k]]);
    else I18N.exact.set(k, dict[k]);
  }
  I18N.pats.sort((a, b) => b[0] - a[0]);
  const frags = [...I18N.exact.keys()].filter(k => k.length >= 6 && (k.includes(' ') || ':–'.includes(k[k.length - 1]))).sort((a, b) => b.length - a.length);   // Bruchstücke für zusammengesetzte Texte
  I18N.frag = frags.length ? new RegExp('(?<![\\p{L}\\p{N}])(?:' + frags.map(esc).join('|') + ')(?![\\p{L}\\p{N}])', 'gu') : null;
  I18N.have = true;
}
function trDirect(core, depth) {                                               // nur Tabelle: genauer Treffer oder Muster, sonst undefined
  let r = I18N.exact.get(core);
  if (r === undefined && depth < 6) {
    for (const [, rx, v] of I18N.pats) {
      const m = rx.exec(core);
      if (!m) continue;
      const gs = m.slice(1).map(g => trDot(g, depth + 1, false));
      let i = 0;
      r = v.replace(/\{(\d*)\}/g, (_, n) => (n ? gs[+n] : gs[i++]) ?? '');
      break;
    }
  }
  return r;
}
function trFrag(core) {                                                        // bekannte Wortgruppen mitten im Text ersetzen; mitten im Satz Anfangsbuchstabe klein
  if (!I18N.frag) return core;
  return core.replace(I18N.frag, (m, ...a) => {
    const i = a[a.length - 2], prev = core[i - 1] || '', pp = core[i - 2] || '';
    let t = I18N.exact.get(m);
    if (prev && (/[\d),%]/.test(prev) || (prev === ' ' && /[\p{L}\d),%]/u.test(pp))) && t.length > 1 && /\p{Lu}/u.test(t[0]) && /\p{Ll}/u.test(t[1]) && !t.startsWith('I ')) t = t[0].toLowerCase() + t.slice(1);
    return t;
  });
}
function trDot(c, depth, direct) {                                           // Text ohne Schlusspunkt: auch mit Punkt nachschlagen (der Punkt wird wieder entfernt)
  const f = x => direct ? trDirect(x, depth) : trCore(x, depth);
  let t = f(c);
  if ((t === undefined || t === c) && !/[.!?]$/.test(c)) { const t2 = f(c + '.'); if (t2 !== undefined && t2 !== c + '.') return t2.replace(/\.$/, ''); }
  return t;
}
function trUnits(t) {                                                         // übrig gebliebene Zeiteinheiten nach Zahlen (Std, Min, Tag, Tagen) nachziehen
  return t.replace(/(\d) Std\b/g, '$1 h').replace(/(\d) Min\b/g, '$1 min').replace(/\bvor (\d+ (?:h|min|Tag(?:en)?)(?: \d+ (?:h|min))?)/g, (a, x) => x.replace(/ Tagen\b/, ' days').replace(/ Tag\b/, ' day') + ' ago');
}
function trCore(core, depth) {
  let r = I18N.cache.get(core);
  if (r !== undefined) return r;
  r = trDirect(core, depth);
  if (r === undefined && depth === 0 && core.includes('\n') && /^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d /m.test(core)) r = core.split('\n').map(z => trLine(z)).join('\n');   // Protokoll: jede Zeile für sich
  if (r === undefined && depth < 6) {                                          // zusammengesetzte Texte: Zeichen vorn, Teile an „ · “, Satzenden, „ + “ und „, “ einzeln übersetzen
    const sym = /^([ℹ⚠✓✗✔✖❗❌⚡🔒]\uFE0F?) ([\s\S]+)$/.exec(core);
    if (sym) { const t = trCore(sym[2], depth + 1); if (t !== sym[2]) r = sym[1] + ' ' + t; }
    for (const sep of (r === undefined ? ['S', ' · ', ' + ', ', '] : [])) {
      if (sep === 'S') {                                                       // Sätze und „ · “-Teile: längste zusammenhängende Gruppe, die als Ganzes bekannt ist
        const sp = core.split(/((?<=[.!?]) (?=[A-ZÄÖÜ(\[])| · )/), ps = [], sg = [];
        for (let k = 0; k < sp.length; k += 2) { ps.push(sp[k]); sg.push(sp[k + 1] || ''); }
        if (ps.length < 2) continue;
        const out = []; let i = 0, any = false;
        while (i < ps.length) {
          let took = false;
          for (let j = ps.length; j > i; j--) { let c = ''; for (let k = i; k < j; k++) c += ps[k] + (k < j - 1 ? sg[k] : ''); const t = trDot(c, depth + 1, j - i !== 1); if (t !== undefined && t !== c) { out.push(t + (j < ps.length ? sg[j - 1] : '')); i = j; took = true; any = true; break; } }
          if (!took) { out.push(ps[i] + (i < ps.length - 1 ? sg[i] : '')); i++; }
        }
        if (any) { r = out.join(''); break; }
        continue;
      }
      const parts = core.split(sep);
      if (parts.length < 2) continue;
      const tp = parts.map(x => trDot(x, depth + 1, false));
      if (tp.some((x, i) => x !== parts[i])) { r = tp.join(sep); break; }
    }
  }
  if (r === undefined) { const f = trFrag(core); if (f !== core) r = f; }
  if (r === undefined && depth === 0 && core.includes('\n')) {               // mehrzeilig: erst als ein Satz, dann Zeile für Zeile (auch Protokollzeilen mit Zeit und Name davor)
    const flat = trCore(trNorm(core), 1);
    r = flat !== trNorm(core) ? flat : core.split('\n').map(z => trLine(z)).join('\n');
  }
  if (r === undefined) r = core; else r = trUnits(r);
  if (I18N.cache.size > 8000) I18N.cache.clear();
  I18N.cache.set(core, r);
  return r;
}
const LOGRX = /^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d {1,2}[^:\n]{1,64}: )([\s\S]+)$/;
function trLine(z) {
  const m = /^(\s*)([\s\S]*?)(\s*)$/.exec(z), core = trNorm(m[2]);
  if (!core) return z;
  const lg = LOGRX.exec(core);
  if (lg) return m[1] + lg[1] + trCore(trNorm(lg[2]), 1) + m[3];
  return m[1] + trCore(core, 1) + m[3];
}
/* Übersetzt einen Text (Rand-Leerzeichen bleiben). Unbekanntes bleibt unverändert. */
function trText(s) {
  if (I18N.lang !== 'en' || !I18N.have || typeof s !== 'string') return s;
  const m = /^(\s*)([\s\S]*?)(\s*)$/.exec(s);
  if (!m[2]) return s;
  const lg = m[2].includes('\n') ? null : LOGRX.exec(trNorm(m[2]));
  if (lg) return m[1] + lg[1] + trCore(trNorm(lg[2]), 1) + m[3];
  const core = m[2].includes('\n') ? m[2].trim() : trNorm(m[2]);
  return m[1] + trCore(core, 0) + m[3];
}
const trSkip = el => !el || TR_SKIP.has(el.nodeName) || (el.closest && el.closest('[data-notr]'));
function trNode(n) {
  const p = n.parentNode;
  if (!p || trSkip(p)) return;
  const rec = I18N.nodes.get(n);
  if (rec && n.data === rec.en) { if (I18N.lang !== 'en') { n.data = rec.de; I18N.nodes.delete(n); } return; }
  if (I18N.lang !== 'en') { if (rec) I18N.nodes.delete(n); return; }
  const de = n.data, en = trText(de);
  if (en !== de) { I18N.nodes.set(n, { de, en }); n.data = en; } else if (rec) I18N.nodes.delete(n);
}
function trAttr(el, a) {
  if (trSkip(el)) return;
  let rec = I18N.attrs.get(el); const cur = el.getAttribute(a);
  if (cur == null) return;
  const r = rec && rec[a];
  if (r && cur === r.en) { if (I18N.lang !== 'en') { el.setAttribute(a, r.de); delete rec[a]; } return; }
  if (I18N.lang !== 'en') { if (r) delete rec[a]; return; }
  const en = trText(cur);
  if (en !== cur) { if (!rec) { rec = {}; I18N.attrs.set(el, rec); } rec[a] = { de: cur, en }; el.setAttribute(a, en); } else if (r) delete rec[a];
}
function trTree(root) {
  if (root.nodeType === 3) return trNode(root);
  if (root.nodeType !== 1 && root.nodeType !== 9) return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) trNode(n);
  const els = root.nodeType === 1 ? [root, ...root.querySelectorAll('[title],[placeholder],[aria-label],[alt]')] : root.querySelectorAll('[title],[placeholder],[aria-label],[alt]');
  for (const el of els) for (const a of TR_ATTRS) if (el.hasAttribute && el.hasAttribute(a)) trAttr(el, a);
}
new MutationObserver(list => {
  if (!I18N.have || I18N.lang !== 'en') return;
  for (const m of list) {
    if (m.type === 'characterData') trNode(m.target);
    else if (m.type === 'attributes') trAttr(m.target, m.attributeName);
    else for (const n of m.addedNodes) trTree(n);
  }
}).observe(document, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: TR_ATTRS });
{                                                                             // Zeichnungen (Verläufe) schreiben ihre Beschriftung selbst: auch dort übersetzen
  const ft = CanvasRenderingContext2D.prototype.fillText;
  CanvasRenderingContext2D.prototype.fillText = function (t, ...a) { return ft.call(this, trText(String(t)), ...a); };
}
async function fetchLang(dict) {
  const r = await fetch('/api/sprache' + (dict ? '?dict=1' : ''), { headers: { 'X-Panel': '1' }, credentials: 'same-origin' });
  return r.json();
}
/* Sprache umschalten (wirkt sofort auf alles, was gerade zu sehen ist). persist: für diesen Browser merken. */
async function setLang(l, persist) {
  if (l !== 'de' && l !== 'en') l = 'de';
  if (l === 'en' && !I18N.have) { try { trLoad((await fetchLang(true)).dict || {}); } catch (e) { l = 'de'; } }
  I18N.lang = l; S.lang = l;
  document.documentElement.lang = l;
  if (persist) { try { localStorage.setItem('sp_lang', l); } catch (e) { /* ohne Speicher geht es trotzdem */ } }
  trTree(document);
  document.dispatchEvent(new CustomEvent('splang', { detail: l }));
}
/* Beim Start: Sprache dieses Browsers (falls schon gewählt), sonst die des Servers. */
async function initLang() {
  if (I18N.inited) return;
  I18N.inited = true;
  let want = null;
  try { want = localStorage.getItem('sp_lang'); } catch (e) { /* egal */ }
  if (want !== 'de' && want !== 'en') want = null;
  let d = {};
  try { d = await fetchLang(want === 'en'); } catch (e) { /* Server nicht erreichbar: Deutsch */ }
  I18N.server = d.lang === 'en' ? 'en' : 'de';
  if (d.dict) trLoad(d.dict);
  await setLang(want || I18N.server, false);
}
/* Auswahl Deutsch / English (Anmeldeseite: nur dieser Browser; Server-Seite: auch als Vorgabe des Servers gespeichert) */
function langSwitch(onPick) {
  const mk = (l, t) => h('button', { type: 'button', class: 'btn sm ' + (I18N.lang === l ? 'blue' : 'grey'), 'aria-pressed': String(I18N.lang === l), 'data-notr': '', lang: l,
    onclick: async ev => { const box = ev.currentTarget.parentNode; await onPick(l); for (const b of box.children) { const on = b.lang === I18N.lang; b.className = 'btn sm ' + (on ? 'blue' : 'grey'); b.setAttribute('aria-pressed', String(on)); } } }, t);
  return h('div', { class: 'row wrap', style: 'gap:8px' }, mk('de', 'Deutsch'), mk('en', 'English'));
}

/* Datei: web/js/festplatten_zustand.js – Oberfläche: Plattenzustand, gemeinsam für Startseite und Seite Festplatten. */
/* ===================== Festplatten-Zustand (gemeinsam für Startseite und Seite Festplatten) ===================== */
const HEALTH_TXT = { ok: 'Gut', warn: 'Beobachten', bad: 'Austauschen', unknown: 'Unbekannt' };
const HEALTH_CLS = { ok: 'ok', warn: 'warn', bad: 'bad', unknown: '' };
const guardClick = fn => async ev => { const b = ev.currentTarget; if (b.disabled) return; b.disabled = true; try { await fn(); } finally { b.disabled = false; } };
function smartSetupNodes(s) {
  if (s.install === 'failed') return [h('div', { class: 'hint' }, 'Das automatische Einrichten des Prüfprogramms hat nicht geklappt' + (s.error ? ' (' + s.error + ')' : '') + '. Das ServerPanel versucht es später von selbst noch einmal. Von Hand geht es mit: sudo apt install smartmontools'),
    h('div', null, h('button', { class: 'btn grey sm', onclick: guardClick(async () => { try { await api('/api/disks/install', {}); toast('Ich versuche es im Hintergrund noch einmal.', 'ok'); } catch (e) { fail(e); } }) }, 'Jetzt noch einmal versuchen'))];
  return [h('div', { class: 'hint' }, 'Das ServerPanel richtet gerade von selbst im Hintergrund das Prüfprogramm für die Festplatten ein. Das dauert etwa eine Minute, danach erscheinen hier die Werte.')];
}
function healthBar(score, status) { return h('div', { class: 'hbar ' + (HEALTH_CLS[status] || ''), role: 'img', 'aria-label': score == null ? 'Zustand unbekannt' : 'Zustand ' + score + ' Prozent' }, h('i', { style: 'width:' + (score == null ? 0 : Math.max(3, score)) + '%' })); }

function head(title, sub, right) {
  const pg = (S && S.page && typeof PAGES !== 'undefined') ? PAGES.find(x => x[0] === S.page) : null;
  return h('div', { class: 'head' }, h('div', { class: 'hrow' }, pg ? h('span', { class: 'hicon' }, icon(pg[2])) : null, h('div', { style: 'min-width:0' }, h('h1', { class: 'h1' }, title), sub ? h('p', { class: 'sub' }, sub) : null)), right || null);
}


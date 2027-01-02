/* Datei: web/js/verlauf.js – Oberfläche, Seite Server, Bereich „Aktivitäten“: nach Tagen gruppiert, mit Suche und Filter. */
const VERLAUF_AREAS = [                                         // Reihenfolge zählt: der erste Treffer gewinnt; was nirgends passt, ist „System“
  ['login', 'Anmeldungen', /^(Angemeldet|Fehlgeschlagene Anmeldung|Anmeldung von)/],
  ['spiele', 'Spiele-Server', /^Spiele/],
  ['web', 'Webseiten', /^(Webseiten|Startadresse)/],
  ['backup', 'Backup', /^(Backup|Cloud|rclone|Ganzer Server|Klonen|Reparatur)/],
  ['disk', 'Festplatten und NAS', /^(NAS|Festplatte|Ruhemodus|Zugriffs-Messung|Dateisuche|smartmontools|Zeit für die Festplatten|.+ für \/dev\/\S+ gestartet)/],
  ['net', 'Netzwerk', /^(Netzwerk|Firewall|Fernzugriff|Wake-on-LAN|Internet-Ping)/],
  ['user', 'Benutzer', /^(Benutzer|Passwort|Gruppen? |Administrator|SSH-Schlüssel)/],
  ['sys', 'System', /(?:)/]];
const verlaufArea = text => VERLAUF_AREAS.find(a => a[2].test(text))[0];
function verlaufBad(text) {                                     // Namen in „…“ zählen nicht: ein Server namens „Fehler“ ist kein Problem
  const t = text.replace(/„[^“]*“/g, ''), test = /Backup-Selbsttest: (\d+)\/(\d+)/.exec(t);
  return test ? test[1] !== test[2] : /fehlgeschlagen|fehler|konnte nicht|ließ sich nicht|nginx lehnt|nginx meldet|unberechtigt/i.test(t);
}
const verlaufDay = (back = 0) => { const d = new Date(); d.setDate(d.getDate() - back); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); };
function verlaufDayName(day) {
  if (day === verlaufDay()) return 'Heute';
  if (day === verlaufDay(1)) return 'Gestern';
  return new Date(day + 'T12:00:00').toLocaleDateString(LOC(), { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric' });
}
const verlaufWhen = stamp => (stamp.slice(0, 10) === verlaufDay() ? '' : stamp.slice(8, 10) + '.' + stamp.slice(5, 7) + '. ') + stamp.slice(11, 16);

function verlaufView() {
  let entries = null, sig = null, shown = 100;
  const q = h('input', { type: 'search', placeholder: 'Suchen, z. B. Passwort', 'aria-label': 'Im Verlauf suchen' });
  const area = h('select', { 'aria-label': 'Bereich' }, h('option', { value: '' }, 'Alle Bereiche'), ...VERLAUF_AREAS.map(a => h('option', { value: a[0] }, a[1])));
  const bad = h('input', { type: 'checkbox' });
  const list = h('div', { class: 'vlist well' });
  const draw = () => {
    if (!entries) return;
    const needle = q.value.trim().toLocaleLowerCase();
    const hit = entries.filter(([t, user, text]) => (!area.value || verlaufArea(text) === area.value) && (!bad.checked || verlaufBad(text))
      && (!needle || (t.slice(8, 10) + '.' + t.slice(5, 7) + '.' + t.slice(0, 4) + ' ' + user + ' ' + text + ' ' + trText(text)).toLocaleLowerCase().includes(needle)));
    const rows = [];
    let day = '', prev = null, count = 0, n = 0;
    for (const [t, user, text] of hit) {
      const d = t.slice(0, 10), key = d + '\n' + user + '\n' + text;
      if (prev && prev.key === key) { prev.times.textContent = '×' + (++count); continue; }         // gleiche Meldung direkt hintereinander: nur einmal, mit Zähler
      if (n === shown) { rows.push(h('button', { class: 'btn grey sm vmore', onclick: () => { shown += 200; draw(); } }, 'Mehr anzeigen')); break; }
      if (d !== day) { day = d; rows.push(h('div', { class: 'vday' }, verlaufDayName(d))); }
      const times = h('span', { class: 'vtimes', 'data-notr': '' });
      rows.push(h('div', { class: 'vrow' + (verlaufBad(text) ? ' bad' : '') }, h('span', { class: 'vtime', 'data-notr': '' }, t.slice(11, 16)),
        h('span', { class: 'vtext' }, h('span', null, text), ' ', times),
        user === 'system' ? h('span', { class: 'vwho' }, 'automatisch') : user === '?' ? h('span', { class: 'vwho' }, 'unbekannt') : h('span', { class: 'vwho', 'data-notr': '' }, user)));
      prev = { key, times }; count = 1; n++;
    }
    list.replaceChildren(...(rows.length ? rows : [h('div', { class: 'hint vnone' }, entries.length ? 'Nichts gefunden.' : 'Noch nichts passiert.')]));
  };
  const filter = () => { shown = 100; list.scrollTop = 0; draw(); };
  q.addEventListener('input', filter); area.addEventListener('change', filter); bad.addEventListener('change', filter);
  const el = h('div', { class: 'stack' }, h('div', { class: 'vbar' }, q, area, h('label', { class: 'vcheck' }, bad, h('span', null, 'Nur Probleme'))), list);
  const load = async mark => {
    if (mark !== undefined && mark === sig) return;               // nichts Neues: Liste und Rollposition bleiben stehen
    try { entries = (await api('/api/server/verlauf')).entries; sig = mark === undefined ? sig : mark; draw(); } catch (e) { fail(e); }
  };
  return { el, load };
}

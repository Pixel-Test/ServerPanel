/* Datei: web/js/dienste.js – Oberfläche, Seite Dienste und Autostart. */
/* ===================== Seite: Dienste und Autostart ===================== */
function ViewServices(root) {
  let all = [], filter = /\/bad/.test(location.hash) ? 'bad' : 'all', q = '', busy = false;
  const list = h('div'), cnt = h('span', { class: 'r' }), failBar = h('div');
  const search = h('input', { type: 'search', placeholder: 'Dienst suchen …', 'aria-label': 'Dienst suchen', oninput: e => { q = e.target.value.toLowerCase(); draw(); } });
  const fbox = h('div', { class: 'row wrap' });
  root.append(head('Dienste und Autostart', 'Programme (Dienste), die auf dem Server laufen. Du siehst, welche laufen oder gestört sind, startest und stoppst sie und bestimmst mit dem Schalter, ob sie beim Hochfahren von selbst starten.'),
    h('div', { class: 'plate' }, failBar, h('div', { class: 'row wrap', style: 'margin-bottom:14px' }, h('div', { class: 'grow', style: 'min-width:200px' }, search), fbox), list));
  const F = [['all', 'Alle'], ['run', 'Laufen gerade'], ['auto', 'Autostart an'], ['bad', 'Gestört']];
  function drawF() { fbox.replaceChildren(...F.map(([k, t]) => h('button', { class: 'btn sm ' + (filter === k ? 'blue' : 'grey'), onclick: () => { filter = k; drawF(); draw(); } }, t))); }
  async function act(name, a, label) {
    try { await api('/api/services/action', { name, action: a }); toast(label, 'ok'); await load(); } catch (e) { fail(e); }
  }
  function draw() {
    const nbad = all.filter(s => s.active === 'failed').length;
    failBar.replaceChildren(...(nbad ? [h('div', { class: 'notice warn', style: 'margin-bottom:14px' }, h('div', { class: 'row wrap', style: 'gap:10px' },
      h('div', { class: 'grow', style: 'min-width:220px' }, h('b', null, nbad === 1 ? 'Ein Dienst ist gestört. ' : nbad + ' Dienste sind gestört. '), 'Hast du sie schon gesehen oder war es ein Programm, das du entfernt hast? Dann kannst du die Störung quittieren: Das ServerPanel zählt sie danach nicht mehr als Störung. Am Dienst selbst ändert sich nichts.'),
      h('button', { class: 'btn blue', onclick: async () => { if (await confirmBox('Alle Störungen quittieren?', 'Die Meldungen über gestörte Dienste werden zurückgesetzt. Läuft ein Dienst wirklich nicht, meldet er sich bei einem neuen Fehler wieder.', 'Alle quittieren')) act('*', 'reset-failed', 'Alle Störungen quittiert.'); } }, 'Alle quittieren')))] : []));
    const vis = all.filter(s => (!q || s.name.toLowerCase().includes(q) || (s.desc || '').toLowerCase().includes(q)) &&
      (filter === 'all' || (filter === 'run' && s.active === 'active') || (filter === 'auto' && s.enabled === 'enabled') || (filter === 'bad' && s.active === 'failed')));
    const shown = vis.slice(0, 150);
    list.replaceChildren(...(shown.length ? shown.map(s => {
      const short = s.name.replace(/\.service$/, ''), run = s.active === 'active', bad = s.active === 'failed';
      const r = s.toggle ? rocker(s.enabled !== 'disabled', async on => {
        if (!on && !await confirmBox('Autostart ausschalten?', '„' + short + '“ startet dann nicht mehr von selbst beim Hochfahren.', 'Ausschalten')) { const c = new Error('Abgebrochen'); c.cancel = true; throw c; }
        await api('/api/services/action', { name: s.name, action: on ? 'enable' : 'disable' }); toast('Autostart für ' + short + ': ' + (on ? 'AN' : 'AUS'), 'ok');
      }, 'Autostart ' + short) : h('span', { class: 'chip', title: 'Wird vom System selbst gesteuert' }, s.enabled === 'static' ? 'vom System' : s.enabled);
      return h('div', { class: 'li svcli' }, lamp(bad ? 'bad' : run ? 'ok' : ''), h('div', { class: 'grow' }, h('div', { class: 'nm' }, short), h('div', { class: 'hint', style: 'overflow:hidden;text-overflow:ellipsis;white-space:nowrap' }, s.desc || (run ? 'läuft' : bad ? 'gestört' : 'gestoppt'))),
        r, h('div', { class: 'row', style: 'gap:6px' },
          run ? h('button', { class: 'btn stop sm', disabled: s.self, onclick: async () => { if (await confirmBox('Dienst stoppen?', '„' + short + '“ wird jetzt beendet.', 'Stoppen')) act(s.name, 'stop', short + ' gestoppt'); } }, 'Stoppen') : h('button', { class: 'btn go sm', onclick: () => act(s.name, 'start', short + ' gestartet') }, 'Starten'),
          h('button', { class: 'btn grey sm', onclick: () => act(s.name, 'restart', short + ' neu gestartet') }, 'Neu starten'),
          bad ? h('button', { class: 'btn blue sm', title: 'Störung zur Kenntnis nehmen: Der Dienst wird nicht mehr als gestört gezählt', onclick: () => act(s.name, 'reset-failed', short + ': Störung quittiert.') }, 'Quittieren') : null,
          h('button', { class: 'btn grey sm', onclick: () => logs(s) }, 'Protokoll')));
    }) : [h('div', { class: 'empty' }, h('b', null, 'Nichts gefunden'), 'Versuche einen anderen Suchbegriff oder Filter.')]));
    cnt.textContent = vis.length + ' von ' + all.length;
    if (vis.length > shown.length) list.append(h('div', { class: 'hint', style: 'padding:12px' }, 'Es werden die ersten 150 gezeigt. Nutze die Suche, um weitere zu finden.'));
  }
  async function logs(s) {
    const pre = h('div', { class: 'logbox well', style: 'max-height:420px' }, 'Lade …');
    dialog('Protokoll: ' + s.name.replace(/\.service$/, ''), pre, []);
    try { const r = await api('/api/services/log?name=' + encodeURIComponent(s.name)); pre.textContent = r.log.trim() || 'Keine Einträge.'; } catch (e) { pre.textContent = e.message; }
  }
  async function load() {
    if (busy) return; busy = true;
    try { const r = await api('/api/services'); all = r.services; draw(); } catch (e) { list.replaceChildren(h('div', { class: 'notice bad' }, e.message)); }
    busy = false;
  }
  drawF(); load();
  return { poll: () => { if (!anyDialogOpen()) load(); }, interval: 8000 };
}


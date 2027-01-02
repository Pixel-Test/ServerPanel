/* Datei: web/js/platz.js – Oberfläche: Platz-Finder (oberste Karte der Seite Festplatten). */
/* ===================== Platz-Finder ===================== */
function spaceCard() {
  const rows = h('div', { class: 'stack', style: 'gap:10px' }, h('div', { class: 'hint' }, 'Einen Moment …'));
  const result = h('div', { class: 'stack pf-result' });          // bleibt derselbe Knoten, damit Aufgeklapptes offen bleibt
  const help = h('button', { class: 'btn sm grey pf-help', type: 'button', title: 'Anleitung', 'aria-label': 'Anleitung anzeigen', onclick: () => {
    const d = dialog('So findest du, was Platz braucht', h('ol', { class: 'steps' },
      h('li', null, 'Drücke bei dem vollen Laufwerk auf „Was braucht Platz?“. Das kann bei großen Platten einige Minuten dauern. Eine schlafende Platte wacht dabei auf.'),
      h('li', null, 'Die größten Ordner stehen oben. Tippe einen Ordner an, um hineinzuschauen.'),
      h('li', null, 'Das ServerPanel löscht hier nichts. Lösche nur, was du kennst: eigene Dateien, alte Backups oder alte Spiele-Welten. Finger weg von Ordnern wie /usr, /boot, /etc oder /var/lib.')),
      [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Schließen')]);
  } }, '!');
  const node = h('div', { class: 'plate s12' }, h('div', { class: 'pt' }, 'Speicherplatz', h('span', { class: 'r' }, help)), rows);
  let data = null, open = null, timer = null;
  const volName = m => m === '/' ? 'System (/)' : m;
  const bar = (pct, cls) => h('div', { class: 'hbar ' + cls, role: 'img', 'aria-label': Math.round(pct) + ' % belegt' }, h('i', { style: 'width:' + Math.max(1, Math.min(100, pct)) + '%' }));
  const run = fn => guardClick(async () => { try { await fn(); } catch (e) { fail(e); } });

  function volume(v) {
    const pct = v.used / Math.max(1, v.used + v.free) * 100, cls = pct >= 95 ? 'bad' : pct >= 85 ? 'warn' : 'ok';
    const j = data.job, busy = j && j.running, mine = busy && j.mount === v.mount;
    return h('div', { class: 'pf-vol' },
      h('div', { class: 'pf-head' }, h('b', { class: 'pf-name' }, volName(v.mount)), h('span', { class: 'hint' }, fmtB(v.free) + ' frei von ' + fmtB(v.total)), h('span', { class: 'chip ' + cls }, Math.round(pct) + ' % voll')),
      bar(pct, cls),
      cls === 'ok' ? null : h('div', { class: 'notice ' + cls }, cls === 'bad' ? 'Fast voll. Räume bald auf, sonst können Programme und Backups abbrechen.' : 'Wird langsam voll.'),
      mine ? h('div', { class: 'row wrap', style: 'gap:10px' }, h('span', { class: 'nm grow' }, 'Ich durchsuche das Laufwerk: ' + j.pct + ' % (' + nf(j.files, 0) + ' Dateien)'), h('button', { class: 'btn sm grey', onclick: run(async () => { await api('/api/space/scan', { stop: true }); await refresh(); }) }, 'Abbrechen'))
        : h('div', { class: 'row wrap', style: 'gap:8px' },
          v.scanned ? h('button', { class: 'btn sm blue', onclick: run(() => show(v.mount)) }, 'Ergebnis ansehen') : null,
          h('button', { class: 'btn sm ' + (v.scanned ? 'grey' : 'blue'), disabled: busy, onclick: run(async () => { if (open && open.mount === v.mount) close(); await api('/api/space/scan', { mount: v.mount }); open = { mount: v.mount, wait: true, trail: [] }; await refresh(); }) }, v.scanned ? 'Neu durchsuchen' : 'Was braucht Platz?'),
          v.scanned ? h('span', { class: 'hint' }, 'Stand ' + ago(v.scanned)) : null),
      open && !open.wait && open.mount === v.mount ? result : null);                    // Ergebnis direkt unter seinem Laufwerk
  }
  function draw() {
    rows.replaceChildren(...(data.volumes.length ? data.volumes.map(volume) : [h('div', { class: 'empty' }, 'Keine Laufwerke gefunden.')]));
    if (data.job && data.job.error) rows.append(h('div', { class: 'notice bad' }, 'Das Durchsuchen hat nicht geklappt: ' + data.job.error));
  }
  async function refresh() {
    data = await api('/api/space');
    draw();
    const busy = data.job && data.job.running;
    if (busy && !timer) timer = setInterval(() => { if (!node.isConnected) { clearInterval(timer); timer = null; return; } refresh().catch(() => {}); }, 1500);
    if (!busy && timer) { clearInterval(timer); timer = null; }
    if (!busy && open && open.wait) {
      const v = data.volumes.find(x => x.mount === open.mount);
      if (v && v.scanned && !data.job.error) await show(open.mount); else open = null;
    }
  }
  function close() { open = null; result.replaceChildren(); draw(); }
  async function show(mount, id, trail) {
    const r = await api('/api/space/tree?mount=' + encodeURIComponent(mount) + (id ? '&id=' + id : ''));
    open = { mount, trail: trail || [] };
    const total = r.size || 1;
    const line = (name, size, label, onclick) => h(onclick ? 'button' : 'div', { class: 'pf-item' + (onclick ? ' pf-dir' : ''), type: onclick ? 'button' : null, onclick: onclick || null },
      h('span', { class: 'pf-top' }, h('span', { class: 'pf-name', 'data-notr': '' }, (onclick ? '📁 ' : '📄 ') + name), h('b', null, fmtB(size))),
      label ? h('span', { class: 'hint' }, label) : null,
      h('span', { class: 'pf-bar' }, h('i', { style: 'width:' + Math.max(1, Math.min(100, size / total * 100)) + '%' })));
    const items = [...r.dirs.map(d => ({ size: d.size, el: line(d.name, d.size, d.label, run(() => show(mount, d.id, [...open.trail, r.id]))) })), ...r.files.map(f => ({ size: f.size, el: line(f.name, f.size, '') }))].sort((a, b) => b.size - a.size);
    const up = open.trail.length ? h('button', { class: 'btn sm grey', onclick: run(() => show(mount, open.trail[open.trail.length - 1], open.trail.slice(0, -1))) }, '← Zurück') : null;
    result.replaceChildren(
      h('div', { class: 'pf-head' }, up, h('b', { class: 'pf-name', 'data-notr': '' }, r.path), h('span', { class: 'hint' }, fmtB(r.size)), h('button', { class: 'btn sm grey pf-close', onclick: close }, 'Zuklappen')),
      h('div', { class: 'pf-list' }, ...(items.length ? items.map(i => i.el) : [h('div', { class: 'hint' }, 'Hier liegt nichts Großes (alles unter 1 MB).')])),
      r.rest > 1048576 ? h('div', { class: 'hint' }, 'Dazu viele kleine Dateien und Ordner: ' + fmtB(r.rest)) : null,
      r.hidden > 1073741824 ? h('div', { class: 'hint' }, fmtB(r.hidden) + ' sind belegt, aber keiner Datei zugeordnet (zum Beispiel Verwaltungsdaten des Dateisystems oder gelöschte Dateien, die ein Programm noch offen hält).') : null,
      r.denied ? h('div', { class: 'hint' }, nf(r.denied, 0) + ' Einträge konnten nicht gelesen werden.') : null,
      r.big.length ? h('details', { class: 'fold' }, h('summary', null, 'Die größten Dateien'), h('div', { class: 'pf-list', style: 'padding-top:8px' }, ...r.big.map(f => line(f.path, f.size, '')))) : null);
    draw();
  }
  refresh().catch(fail);
  return { node, refresh: () => { if (!timer) refresh().catch(() => {}); } };
}

/* Datei: web/js/dateien.js – Oberfläche, Seite Dateien und Rechte. */
/* ===================== Seite: Dateien & Rechte ===================== */
function ViewFiles(root) {
  const fromHash = () => { const m = location.hash.match(/^#\/files(\/.*)$/); if (!m) return null; try { return decodeURIComponent(m[1]); } catch (e) { return null; } };
  const toHash = p => '#/files' + p.split('/').map(encodeURIComponent).join('/');
  let path = fromHash() || S.filePath || '/home', seq = 0, userNames = [], groupNames = [];
  const crumbs = h('div', { class: 'crumbs' }), body = h('tbody'), info = h('div', { class: 'hint' });
  root.append(head('Dateien und Rechte', 'Wer darf eine Datei ansehen, ändern oder starten? Wähle einen Ordner und ändere die Rechte per Klick.'),
    h('div', { class: 'plate' }, h('div', { class: 'row wrap', style: 'justify-content:space-between;margin-bottom:12px' }, crumbs, info),
      h('table', { class: 'tbl' }, h('thead', null, h('tr', null, h('th', null, 'Name'), h('th', null, 'Rechte'), h('th', { class: 'hide-s' }, 'Besitzer'), h('th', { class: 'r hide-s' }, 'Größe'), h('th', null, ''))), body)));
  api('/api/users?all=1').then(d => { userNames = d.users.map(u => u.name); groupNames = d.groups.map(g => g.name); }).catch(() => { });
  function rwx(mode) { const e = h('span', { class: 'rwx', 'aria-label': 'Rechte ' + octal(mode) }); 'rwxrwxrwx'.split('').forEach((c, i) => e.append(h('i', { class: c + (mode & (1 << (8 - i)) ? ' on' : '') }))); return e; }
  async function go(p, noHist) {
    const my = ++seq;                                  // nur die neueste Antwort zählt
    try {
      const r = await api('/api/fs/list?path=' + encodeURIComponent(p));
      if (my !== seq) return;
      path = r.path; S.filePath = path; S.hash = toHash(path);
      history[noHist || location.hash === S.hash ? 'replaceState' : 'pushState'](null, '', S.hash);      // jeder Ordner ist ein Schritt im Verlauf
      crumbs.replaceChildren(h('button', { onclick: () => go('/') }, 'Server'));
      let acc = ''; path.split('/').filter(Boolean).forEach(pp => { acc += '/' + pp; const a = acc; crumbs.append(h('span', null, '/'), h('button', { onclick: () => go(a) }, pp)); });
      info.textContent = r.self ? 'Dieser Ordner: ' + octal(r.self.mode) + ', ' + r.self.owner + ':' + r.self.group : '';
      body.replaceChildren(...(r.entries.length ? r.entries.map(e => {
        const full = (path === '/' ? '' : path) + '/' + e.name;
        return h('tr', null, h('td', null, h('div', { class: 'row', style: 'gap:10px' }, icon(e.dir ? 'folder' : 'file'), e.dir ? h('button', { class: 'btn lnk', style: 'font-weight:700', onclick: () => go(full) }, e.name) : h('span', { class: 'nm' }, e.name), e.link ? h('span', { class: 'chip' }, 'Verknüpfung') : null)),
          h('td', null, h('div', { class: 'row', style: 'gap:10px' }, rwx(e.mode), h('span', { class: 'tn muted' }, octal(e.mode)))), h('td', { class: 'hide-s' }, e.owner + ':' + e.group), h('td', { class: 'r hide-s tn' }, e.dir ? '' : fmtB(e.size)),
          h('td', { class: 'r' }, e.link ? null : h('button', { class: 'btn grey sm', onclick: () => rights(full, e) }, 'Rechte')));
      }) : [h('tr', null, h('td', { colspan: 5 }, h('div', { class: 'empty' }, 'Hier ist nichts drin.')))]));
      if (r.truncated) toast('Nur die ersten 3000 Einträge werden angezeigt.');
    } catch (e) { fail(e); }
  }
  function rights(full, e) {
    let mode = e.mode & 0o777;
    const boxes = [], oct = h('input', { type: 'text', maxlength: 3, style: 'width:90px', 'aria-label': 'Rechte als Zahl' });
    const names = ['Besitzer', 'Gruppe', 'Alle anderen'], cols = ['Ansehen', 'Ändern', e.dir ? 'Öffnen' : 'Starten'];
    const rows = names.map((n, ri) => h('tr', null, h('td', { class: 'nm' }, n), ...[0, 1, 2].map(ci => { const bit = 1 << (8 - (ri * 3 + ci)); const cb = h('input', { type: 'checkbox', 'aria-label': n + ' ' + cols[ci], onchange: () => { mode = cb.checked ? mode | bit : mode & ~bit; sync(); } }); boxes.push([cb, bit]); return h('td', { style: 'text-align:center' }, cb); })));
    function sync() { boxes.forEach(([cb, b]) => { cb.checked = !!(mode & b); }); oct.value = octal(mode); }
    oct.addEventListener('input', () => { if (/^[0-7]{3}$/.test(oct.value)) { mode = parseInt(oct.value, 8); boxes.forEach(([cb, b]) => { cb.checked = !!(mode & b); }); } });
    const own = h('input', { type: 'text', value: e.owner, list: 'dl-u', autocomplete: 'off' }), grp = h('input', { type: 'text', value: e.group, list: 'dl-g', autocomplete: 'off' });
    const dlU = h('datalist', { id: 'dl-u' }, ...userNames.map(n => h('option', { value: n }))), dlG = h('datalist', { id: 'dl-g' }, ...groupNames.map(n => h('option', { value: n })));
    const rec = h('input', { type: 'checkbox' });
    const pre = (t, f, dm) => h('button', { class: 'btn grey sm', onclick: () => { mode = e.dir ? dm : f; sync(); } }, t);
    const d = dialog(e.name, h('div', { class: 'stack' }, dlU, dlG, h('div', { class: 'hint' }, full),
      h('table', { class: 'tbl' }, h('thead', null, h('tr', null, h('th', null, ''), ...cols.map(c => h('th', { style: 'text-align:center' }, c)))), h('tbody', null, ...rows)),
      h('div', { class: 'row wrap' }, h('span', { class: 'nm' }, 'Oder als Zahl:'), oct),
      h('div', { class: 'row wrap' }, pre('Nur ich', 0o600, 0o700), pre('Alle dürfen lesen', 0o644, 0o755), pre('Gruppe darf mitarbeiten', 0o664, 0o775)),
      h('div', { class: 'grid' }, h('label', { class: 'field s6' }, h('span', null, 'Besitzer'), own), h('label', { class: 'field s6' }, h('span', null, 'Gruppe'), grp)),
      e.dir ? h('label', { class: 'ck' }, rec, h('span', null, 'Auch für alle Dateien und Ordner darin ändern. ', h('span', { class: 'hint' }, 'Unterordner bekommen automatisch „Öffnen“, damit man sie noch betreten kann.'))) : null),
      [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn blue', onclick: async () => {
        try { const r = await api('/api/fs/set', { path: full, mode, owner: own.value.trim(), group: grp.value.trim(), recursive: rec.checked }); toast('Gespeichert. ' + r.changed + ' geändert' + (r.failed ? ', ' + r.failed + ' nicht möglich' : '') + '.', 'ok'); d.close(); go(path); } catch (er) { fail(er); } } }, 'Speichern')]);
    sync();
  }
  go(path, true);
  return { poll: () => { }, interval: 0, nav: () => go(fromHash() || S.filePath || '/home', true), stop: () => { seq++; } };
}


/* Datei: web/js/backup.js – Oberfläche, Seite Backup: einrichten, sichern, wiederherstellen, Notfall. */
/* ===================== Seite: Backup ===================== */
function ViewBackup(root) {
  let st = null, tab = S.bkTab, edit = null, base = '', drives = null, driveCheck = null, selftest = null, R = { snap: null };
  const tabsEl = h('div', { class: 'tabs tabs4', role: 'tablist' });
  const content = h('div');
  const T = { status: statusTab(), restore: restoreTab(), settings: settingsTab(), cloud: cloudTab() };
  root.append(head('Backup', 'Sichert deine Dateien oder den ganzen Server auf eine Festplatte, holt einzelne Dateien zurück und stellt bei Bedarf den ganzen Server wieder her.'), tabsEl, content);

  function drawTabs() {
    tabsEl.replaceChildren(...[['status', 'Status'], ['restore', 'Wiederherstellen'], ['cloud', 'Cloud'], ['settings', 'Einstellungen']].map(([k, t]) =>
      h('button', { class: 'tab' + (tab === k ? ' on' : ''), role: 'tab', 'aria-selected': String(tab === k), onclick: () => show(k) }, t)));
  }
  function show(k) {
    tab = k; S.bkTab = k; try { sessionStorage.setItem('sp_bktab', k); } catch (e) { /* egal */ } drawTabs(); content.replaceChildren(T[k].el);
    if (k === 'settings') loadDrives();
    if (st) T[k].update(st);
  }
  async function loadDrives() { try { const r = await api('/api/backup/status?drives=1'); drives = r.drives; if (st) T.settings.update(st); } catch (e) { fail(e); } }

  /* ----- Status ----- */
  function statusTab() {
    const lampE = lamp('', 'xl'), ttl = h('h2', { class: 'h1', style: 'font-size:30px' }, '…'), det = h('p', { class: 'hint', style: 'margin-top:6px' });
    const prog = h('div', { style: 'margin-top:14px' });
    const runBtn = h('button', { class: 'btn go', onclick: runNow }, icon('play'), 'Jetzt Backup machen');
    const testBtn = h('button', { class: 'btn grey', onclick: runTest }, 'Backup testen');
    const warnBox = h('div');
    const main = h('div', { class: 'plate' }, h('div', { class: 'row wrap', style: 'gap:20px;align-items:flex-start' }, lampE, h('div', { class: 'grow', style: 'min-width:240px' }, ttl, det, prog, warnBox), h('div', { class: 'row wrap' }, runBtn, testBtn)));
    const auto = rocker(false, async on => {
      await api('/api/backup/auto', { on });
      if (edit) { edit.schedule_enabled = on; const b = JSON.parse(base); b.schedule_enabled = on; base = JSON.stringify(b); T.settings.el._force = true; }   // sonst überschreibt „Speichern“ den Schalter wieder
      poll();
    }, 'Automatisches Backup');
    const autoT = h('div', { class: 'nm' }), autoS = h('div', { class: 'hint' }), spaceL = led(40, 'sm'), spaceT = h('div', { class: 'hint', style: 'margin-top:8px' });
    const auto2 = h('div', { class: 'plate' }, h('div', { class: 'row', style: 'gap:18px' }, auto, h('div', null, autoT, autoS)), h('div', { class: 'sp' }), spaceL, spaceT);
    const testBox = h('div');
    const logBox = h('div', { class: 'logbox well' });
    const logD = h('details', { class: 'plate' }, h('summary', { class: 'nm', style: 'cursor:pointer' }, 'Protokoll anzeigen'), h('div', { class: 'sp' }), logBox);
    const el = h('div', { class: 'stack' }, main, auto2, testBox, logD);
    async function runNow() { try { await api('/api/backup/run', {}); toast('Backup gestartet.'); poll(); } catch (e) { fail(e); } }
    async function runTest() {
      testBtn.disabled = true; testBtn.replaceChildren(h('span', { class: 'spin' }), ' Teste …');
      testBox.replaceChildren(h('div', { class: 'plate' }, h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Der Test legt Probedateien an, sichert sie, ändert sie, sichert noch einmal und stellt sie wieder her. Das dauert ein paar Sekunden.')));
      try { selftest = await api('/api/backup/selftest', {}); } catch (e) { selftest = null; testBox.replaceChildren(); fail(e); }
      testBtn.disabled = false; testBtn.replaceChildren('Backup testen'); drawTest(); poll();
    }
    function drawTest() {
      if (!selftest) return;
      const okN = selftest.results.filter(r => r.ok).length, all = selftest.ok;
      testBox.replaceChildren(h('div', { class: 'plate' }, h('div', { class: 'pt' }, lamp(all ? 'ok' : 'bad', 'lg'), all ? 'Backup und Wiederherstellen funktionieren' : 'Der Test hat Probleme gefunden', h('span', { class: 'r' }, okN + ' von ' + selftest.results.length + ' Prüfungen bestanden')),
        ...selftest.results.map(r => h('div', { class: 'li' }, lamp(r.ok ? 'ok' : 'bad'), h('div', { class: 'grow' }, h('span', { class: r.ok ? '' : 'bad-t nm' }, r.name), r.detail ? h('div', { class: 'hint' }, r.detail) : null)))));
    }
    function update(s) {
      const j = s.job, lb = s.last.backup, cfg = s.config, none = !cfg.target;
      prog.replaceChildren(); warnBox.replaceChildren();
      if (j.running) {
        lampE.className = 'lamp xl info';
        ttl.textContent = j.kind === 'restore' ? 'Wiederherstellung läuft …' : j.kind === 'selftest' ? 'Selbsttest läuft …' : 'Backup läuft …';
        det.textContent = j.kind === 'restore' && j.total ? nf(j.files) + ' von ' + nf(j.total) + ' Dateien' : nf(j.files) + ' Dateien bearbeitet';
        if (j.kind === 'restore' && j.total) { const l = led(40); l.set(j.files / j.total * 100, { color: 'info' }); prog.append(l); } else prog.append(busyLed(40));
      } else if (none) { lampE.className = 'lamp xl warn'; ttl.textContent = 'Noch nicht eingerichtet'; det.textContent = 'Wähle im Reiter „Einstellungen“ eine Festplatte und die Ordner, die gesichert werden sollen.'; }
      else if (lb.ok === false) { lampE.className = 'lamp xl bad'; ttl.textContent = 'Das letzte Backup ist fehlgeschlagen'; det.textContent = lb.msg + (lb.time ? ' (' + lb.time + ')' : ''); }
      else if (lb.ok === true) { lampE.className = 'lamp xl ok'; ttl.textContent = 'Das letzte Backup hat geklappt'; det.textContent = lb.msg + ' (' + lb.time + ')'; }
      else if (s.snapshots.length) { lampE.className = 'lamp xl ok'; ttl.textContent = 'Das letzte Backup war ' + ago(snapTs(s.snapshots[0])); det.textContent = fmtDate(snapTs(s.snapshots[0])); }
      else { lampE.className = 'lamp xl'; ttl.textContent = 'Noch kein Backup gemacht'; det.textContent = 'Drück „Jetzt Backup machen“, um das erste Backup anzulegen.'; }
      if (!j.running && lb.warnings && lb.warnings.length) warnBox.append(h('div', { class: 'notice warn', style: 'margin-top:12px' }, h('b', null, 'Nicht alles wurde gesichert: '), lb.warnings.slice(0, 3).join('; ')));
      runBtn.disabled = j.running || none; testBtn.disabled = j.running || none;
      auto.setOn(cfg.schedule_enabled);
      autoT.textContent = 'Automatisches Backup: ' + (cfg.schedule_enabled ? 'AN' : 'AUS');
      autoS.textContent = cfg.schedule_enabled ? 'Jeden Tag um ' + cfg.schedule_time + ' Uhr.' + (s.next ? ' Nächstes Backup ' + s.next + '.' : none ? ' Es startet, sobald eine Festplatte gewählt ist.' : '') : 'Es wird nur gesichert, wenn du „Jetzt Backup machen“ drückst.';
      if (s.target && s.target.total) { const used = (1 - s.target.free / s.target.total) * 100; spaceL.set(used, { warn: 80, bad: 92 }); spaceT.textContent = 'Backup-Festplatte ' + cfg.target + ': ' + fmtB(s.target.free) + ' frei von ' + fmtB(s.target.total); spaceL.hidden = false; }
      else { spaceL.hidden = true; spaceT.textContent = none ? '' : 'Die Backup-Festplatte ist gerade nicht erreichbar.'; }
      spaceT.hidden = !spaceT.textContent;
      logBox.textContent = s.log.slice().reverse().join('\n') || 'Noch nichts protokolliert.';
    }
    return { el, update };
  }

  /* ----- Wiederherstellen ----- */
  function restoreTab() {
    const el = h('div');
    function update(s) {
      if (R.busyDraw) return;
      if (R.snap) { drawProgress(s); return; }
      const sn = s.snapshots;
      const last = s.last.restore;
      const prog = s.job.running && s.job.kind === 'restore' ? h('div', { class: 'plate', style: 'margin-bottom:14px' }, h('div', { class: 'pt' }, h('span', { class: 'spin' }), 'Wiederherstellung läuft …', h('span', { class: 'r' }, nf(s.job.files) + (s.job.total ? ' von ' + nf(s.job.total) : '') + ' Dateien')), s.job.total ? (() => { const l = led(40); l.set(s.job.files / s.job.total * 100, { color: 'info' }); return l; })() : busyLed(40)) : null;
      if (!sn.length) { el.replaceChildren(...[prog, last && last.system ? sysResult(last) : null, emergencyPlate(s), h('div', { class: 'sp' }), h('div', { class: 'plate empty' }, h('b', null, 'Noch keine Backups auf dieser Festplatte'), 'Mach zuerst ein Backup, dann kannst du hier Dateien zurückholen.', h('div', { class: 'sp' }), h('button', { class: 'btn blue', onclick: () => show('status') }, 'Zum Backup'))].filter(Boolean)); return; }
      el.replaceChildren(...[prog, last && last.system ? sysResult(last) : null,
        last && last.msg && !last.system ? h('div', { class: 'notice ' + (last.ok ? 'ok' : 'bad'), style: 'margin-bottom:14px' }, h('b', null, last.ok ? 'Zuletzt wiederhergestellt: ' : 'Wiederherstellung fehlgeschlagen: '), last.msg + (last.dest && last.dest !== '/' ? ' Du findest die Dateien in ' + last.dest + '.' : ''), last.errors && last.errors.length ? h('div', { class: 'hint' }, last.errors.slice(0, 3).join('; ')) : null) : null,
        h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Wähle den Stand, zu dem du zurück möchtest', h('span', { class: 'r' }, sn.length + (sn.length === 1 ? ' Backup' : ' Backups'))),
          ...sn.map(b => h('div', { class: 'li' }, h('div', { class: 'grow' }, h('div', { class: 'nm' }, fmtDate(snapTs(b)), b.full ? h('span', { class: 'chip info', style: 'margin-left:10px' }, 'Ganzes System') : null), h('div', { class: 'hint' }, (b.files != null ? nf(b.files) + ' Dateien, ' + fmtB(b.bytes) + (b.compression && b.compression !== 'none' && b.stored ? ' (auf der Platte ' + fmtB(b.stored) + ')' : '') : '') + (b.new_bytes != null ? ', davon neu ' + fmtB(b.new_bytes) : '') + (b.errors ? ', ' + b.errors + ' nicht lesbar' : ''))),
            h('button', { class: 'btn blue sm', disabled: s.job.running, onclick: () => openSnap(b) }, 'Ansehen und wiederherstellen'),
            h('button', { class: 'btn grey sm', 'aria-label': 'Backup löschen', disabled: s.job.running, onclick: () => delSnap(b) }, icon('x'))))),
        h('div', { class: 'sp' }), emergencyPlate(s)].filter(Boolean));
    }
    function sysResult(r) {
      return h('div', { class: 'plate', style: 'margin-bottom:14px' }, h('div', { class: 'pt' }, h('span', { class: 'lamp ' + (r.ok ? 'ok' : 'bad') }), r.ok ? 'Der Server ist wiederhergestellt' : 'Die Wiederherstellung hatte Probleme', h('span', { class: 'r' }, r.time)),
        h('p', { class: 'hint' }, r.msg),
        ...(r.post || []).map(p => h('div', { class: 'li' }, lamp(p.ok ? 'ok' : 'warn'), h('div', { class: 'grow' }, h('div', { class: 'nm' }, p.step), p.msg ? h('div', { class: 'hint' }, p.msg) : null))),
        r.needs_reboot ? h('div', { class: 'notice warn', style: 'margin-top:12px' }, h('b', null, 'Als Nächstes: Server neu starten. '), 'Danach läuft alles wieder wie im Backup. Melde dich dann mit deinen alten Benutzern an.') : null,
        r.needs_reboot ? h('div', { class: 'row', style: 'margin-top:12px' }, h('button', { class: 'btn stop', onclick: async () => { if (await confirmBox('Server jetzt neu starten?', 'Der Server startet neu und ist etwa eine Minute nicht erreichbar.', 'Neu starten')) { try { const r = await api('/api/system/power', { action: 'reboot' }); toast(r.note || 'Der Server startet neu …'); } catch (e) { fail(e); } } } }, icon('power'), 'Jetzt neu starten')) : null);
    }
    function emergencyPlate(s) {
      return h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Notfall: ganzen Server wiederherstellen'),
        h('p', { class: 'hint', style: 'margin-bottom:12px' }, 'Wenn die Festplatte kaputt ist: Installiere Debian neu, installiere das ServerPanel, schließe die Backup-Festplatte an und starte hier den Assistenten. Er findet die Backup-Festplatte selbst, spielt das ganze System zurück und erneuert danach die Startdateien.'),
        h('button', { class: 'btn stop', disabled: s.job.running, onclick: openEmergency }, icon('back'), 'Notfall-Assistent starten'));
    }
    async function openEmergency() {
      let sel = null, ack = false, ignoreV = false, src = 'disk';
      const pane = h('div', { class: 'stack' }, h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Suche Backup-Festplatten …'));
      const choice = h('div', { class: 'row wrap' });
      const body = h('div', { class: 'stack' }, choice, pane);
      const go = h('button', { class: 'btn stop', disabled: true, onclick: run }, 'Server jetzt wiederherstellen');
      const d = dialog('Ganzen Server wiederherstellen', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), go]);
      const warn = h('div', { class: 'notice bad', hidden: true });
      function upd() { go.disabled = !(sel && ack); }
      function drawChoice() { choice.replaceChildren(...[['disk', 'Von der Backup-Festplatte'], ['cloud', 'Aus der Cloud']].map(([k, t]) => h('button', { class: 'btn ' + (src === k ? 'blue' : 'grey'), onclick: () => { if (src !== k) { src = k; drawChoice(); if (k === 'cloud') { go.hidden = true; cloudEmergencyPane(pane, () => { d.close(); toast('Die Wiederherstellung aus der Cloud hat begonnen.', 'ok'); poll(); }); } else { go.hidden = false; scan(); } } } }, t))); }
      function draw(disks) {
        if (!disks.length) { pane.replaceChildren(h('div', { class: 'notice warn' }, h('b', null, 'Keine Backup-Festplatte gefunden. '), 'Schließe die Festplatte mit den Backups an und suche noch einmal.'), h('button', { class: 'btn grey sm', onclick: scan }, 'Erneut suchen')); return; }
        const rows = [];
        disks.forEach(k => {
          rows.push(h('div', { class: 'pt', style: 'margin:8px 0 0' }, (k.label || k.path), h('span', { class: 'r' }, fmtB(k.size) + ', ' + k.fs)));
          k.snapshots.forEach(b => rows.push(h('div', { class: 'opt', onclick: () => { sel = { path: k.path, mount: k.mount, name: b.name, when: fmtDate(snapTs(b)) }; draw(disks); upd(); }, 'data-snap': b.name },
            h('input', { type: 'radio', name: 'es', checked: !!sel && sel.name === b.name && sel.path === k.path, 'aria-label': 'Backup vom ' + fmtDate(snapTs(b)) }),
            h('div', null, h('b', null, fmtDate(snapTs(b)), b.full ? h('span', { class: 'chip info', style: 'margin-left:10px' }, 'Ganzes System') : null), h('span', { class: 'hint' }, (b.files != null ? nf(b.files) + ' Dateien, ' + fmtB(b.bytes) : ''))))));
        });
        pane.replaceChildren(h('p', { class: 'hint' }, 'Diese Backups habe ich gefunden. Wähle den Stand, mit dem der Server wieder laufen soll.'), ...rows, warn,
          h('div', { class: 'notice warn' }, h('b', null, 'Das passiert: '), 'Alle Dateien aus dem Backup werden auf diesen Server zurückgespielt und überschreiben gleichnamige Dateien. Die Datei /etc/fstab bleibt unverändert, weil sie zu den Festplatten dieses Servers gehört. Danach werden die Startdateien erneuert und du startest den Server neu.'),
          h('label', { class: 'ck' }, h('input', { type: 'checkbox', checked: ack, onchange: e => { ack = e.target.checked; upd(); } }), h('span', null, 'Ich weiß, dass dieser Server dabei überschrieben wird.')));
      }
      async function scan() { pane.replaceChildren(h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Suche Backup-Festplatten …')); try { const r = await api('/api/restore/scan'); if (src === 'disk') draw(r.disks); } catch (e) { d.close(); fail(e); } }
      async function run() {
        go.disabled = true;
        try {
          await api('/api/restore/system', { path: sel.path, mount: sel.mount, snapshot: sel.name, confirm: true, ignore_version: ignoreV });
          d.close(); toast('Die Wiederherstellung hat begonnen.', 'ok'); poll();
        } catch (e) {
          if (e.status === 409) { warn.hidden = false; warn.replaceChildren(h('b', null, 'Achtung: '), e.message, h('label', { class: 'ck', style: 'margin-top:8px' }, h('input', { type: 'checkbox', onchange: ev => { ignoreV = ev.target.checked; go.disabled = !ignoreV; } }), h('span', null, 'Ich möchte trotzdem fortfahren.'))); }
          else { fail(e); go.disabled = false; }
        }
      }
      drawChoice(); scan();
    }
    async function delSnap(b) {
      if (!await confirmBox('Dieses Backup löschen?', 'Das Backup vom ' + fmtShort(snapTs(b)) + ' wird unwiderruflich gelöscht. Spätere Backups bleiben vollständig erhalten.', 'Löschen')) return;
      try { await api('/api/backup/delete', { snapshot: b.name }); toast('Backup gelöscht.'); poll(); } catch (e) { fail(e); }
    }
    function openSnap(b) {
      R = { snap: b, path: '', sel: '', mode: 'folder', dest: '/restore/' + b.name, confirm: false, entries: [] };
      drawWizard();
    }
    async function browse(p) {
      try { const r = await api('/api/backup/browse?snapshot=' + R.snap.name + '&path=' + encodeURIComponent(p)); R.path = r.path; R.entries = r.entries; drawWizard(); } catch (e) { fail(e); }
    }
    function drawWizard() {
      if (!R.entries.length && R.path === '' && !R.loaded) { R.loaded = true; browse(''); return; }
      const crumbs = h('div', { class: 'crumbs' }, h('button', { onclick: () => browse('') }, 'Ganzes Backup'));
      let acc = ''; R.path.split('/').filter(Boolean).forEach(pp => { acc += (acc ? '/' : '') + pp; const a = acc; crumbs.append(h('span', null, '/'), h('button', { onclick: () => browse(a) }, pp)); });
      const selLabel = R.sel ? '/' + R.sel : 'Alles in diesem Backup';
      const list = h('div', { style: 'max-height:340px;overflow:auto' }, ...(R.entries.length ? R.entries.map(e => {
        const full = (R.path ? R.path + '/' : '') + e.name;
        return h('div', { class: 'li' }, icon(e.dir ? 'folder' : 'file'),
          e.dir ? h('button', { class: 'btn lnk grow', style: 'text-align:left;justify-content:flex-start', onclick: () => browse(full) }, e.name) : h('span', { class: 'grow nm' }, e.name),
          e.dir ? null : h('span', { class: 'hint hide-s' }, fmtB(e.size)),
          h('button', { class: 'btn sm ' + (R.sel === full ? 'blue' : 'grey'), onclick: () => { R.sel = full; drawWizard(); } }, R.sel === full ? 'Ausgewählt' : 'Auswählen'));
      }) : [h('div', { class: 'empty' }, 'Dieser Ordner ist leer.')]));
      const dest = h('input', { type: 'text', value: R.dest, 'aria-label': 'Zielordner', oninput: e => { R.dest = e.target.value; } });
      const opt1 = h('div', { class: 'opt' + (R.mode === 'folder' ? ' sel' : ''), onclick: () => { R.mode = 'folder'; drawWizard(); } }, h('input', { type: 'radio', name: 'rm', checked: R.mode === 'folder', 'aria-label': 'In einen neuen Ordner' }),
        h('div', { class: 'grow' }, h('b', null, 'In einen neuen Ordner (sicher)'), h('div', { class: 'hint' }, 'Deine aktuellen Dateien bleiben unberührt. Du schaust dir alles in Ruhe an und kopierst, was du brauchst.'),
          R.mode === 'folder' ? h('div', { class: 'row', style: 'margin-top:10px', onclick: e => e.stopPropagation() }, dest, h('button', { class: 'btn grey sm', onclick: async () => { const p = await pickFolder('Zielordner wählen', '/', 'Diesen Ordner nehmen'); if (p) { R.dest = (p === '/' ? '' : p) + '/' + R.snap.name; drawWizard(); } } }, 'Auswählen')) : null));
      const opt2 = h('div', { class: 'opt' + (R.mode === 'original' ? ' sel' : ''), onclick: () => { R.mode = 'original'; drawWizard(); } }, h('input', { type: 'radio', name: 'rm', checked: R.mode === 'original', 'aria-label': 'An den ursprünglichen Ort' }),
        h('div', { class: 'grow' }, h('b', null, 'An den ursprünglichen Platz'), h('div', { class: 'hint' }, 'Die Dateien kommen dorthin zurück, wo sie waren. Gleichnamige Dateien werden durch die Backup-Version ersetzt. Neuere Dateien, die es im Backup nicht gibt, bleiben erhalten.'),
          R.mode === 'original' ? h('label', { class: 'ck', style: 'margin-top:10px', onclick: e => e.stopPropagation() }, h('input', { type: 'checkbox', checked: R.confirm, onchange: e => { R.confirm = e.target.checked; drawWizard(); } }), 'Ich weiß, dass vorhandene Dateien überschrieben werden.') : null));
      const go = h('button', { class: 'btn blue', disabled: R.mode === 'original' && !R.confirm, onclick: start }, 'Jetzt wiederherstellen');
      const prog = h('div', { id: 'rprog' });
      el.replaceChildren(h('div', { class: 'stack' },
        h('div', { class: 'row' }, h('button', { class: 'btn grey sm', onclick: () => { R = { snap: null }; update(st); } }, icon('back'), 'Zurück'), h('div', null, h('div', { class: 'nm' }, 'Backup vom ' + fmtShort(snapTs(R.snap))), h('div', { class: 'hint' }, fmtDate(snapTs(R.snap))))),
        h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Was soll zurückkommen?'), h('div', { class: 'notice' }, h('b', null, 'Ausgewählt: '), selLabel, R.sel ? h('button', { class: 'btn lnk', onclick: () => { R.sel = ''; drawWizard(); } }, 'Alles nehmen') : null), h('div', { class: 'sp' }), crumbs, list),
        h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Wohin?'), h('div', { class: 'stack' }, opt1, opt2)),
        prog, h('div', { class: 'row' }, go)));
      drawProgress(st);
    }
    function drawProgress(s) {
      const p = document.getElementById('rprog'); if (!p || !s) return;
      if (s.job.running && s.job.kind === 'restore') {
        const l = s.job.total ? led(40) : busyLed(40); if (s.job.total) l.set(s.job.files / s.job.total * 100, { color: 'info' });
        p.replaceChildren(h('div', { class: 'plate' }, h('div', { class: 'pt' }, h('span', { class: 'spin' }), 'Wiederherstellung läuft …', h('span', { class: 'r' }, nf(s.job.files) + (s.job.total ? ' von ' + nf(s.job.total) : '') + ' Dateien')), l));
      } else if (R.started && !s.job.running) {
        R.started = false; const r = s.last.restore;
        p.replaceChildren(h('div', { class: 'notice ' + (r.ok ? 'ok' : 'bad') }, h('b', null, r.ok ? 'Fertig. ' : 'Das hat nicht ganz geklappt. '), r.msg, r.dest && r.dest !== '/' ? ' Du findest alles in ' + r.dest + '.' : '', r.errors && r.errors.length ? h('div', { class: 'hint' }, r.errors.slice(0, 3).join('; ')) : null));
      }
    }
    async function start() {
      try {
        await api('/api/backup/restore', { snapshot: R.snap.name, path: R.sel, mode: R.mode, dest: R.dest, confirm: R.confirm });
        R.started = true; toast('Wiederherstellung gestartet.'); poll();
      } catch (e) { fail(e); }
    }
    return { el, update };
  }

  /* ----- Einstellungen ----- */
  function settingsTab() {
    const el = h('div', { class: 'stack' });
    const stTxt = h('span', { class: 'grow hint' }), undoB = h('button', { class: 'btn grey sm', onclick: () => { edit = JSON.parse(base); driveCheck = null; redraw(); } }, 'Verwerfen');
    const saveB = h('button', { class: 'btn go sm', onclick: () => save() }, 'Speichern');
    const bar = h('div', { class: 'gmsave' }, stTxt, undoB, saveB);
    const changed = () => !!edit && JSON.stringify(edit) !== base;
    function mark() { const d = changed(); saveB.disabled = undoB.disabled = !d; stTxt.textContent = d ? 'Ungespeicherte Änderungen.' : 'Alles gespeichert.'; }
    for (const ev of ['input', 'change', 'click', 'keydown']) el.addEventListener(ev, () => setTimeout(mark, 30));
    function update(s) {
      if (!edit) { edit = JSON.parse(JSON.stringify(s.config)); base = JSON.stringify(edit); }
      if (el.dataset.drawn && el._drives === drives && !el._force) return;
      el._drives = drives; el._force = false; el.dataset.drawn = '1'; draw(s);
    }
    function chipList(arr, empty) {
      return h('div', { class: 'chips' }, ...(arr.length ? arr.map((p, i) => h('span', { class: 'chip' }, p, h('button', { class: 'x', 'aria-label': p + ' entfernen', onclick: () => { arr.splice(i, 1); redraw(); } }, '×'))) : [h('span', { class: 'hint' }, empty)]));
    }
    async function openNewDisk() {
      const body = h('div', { class: 'stack' }, h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Suche Festplatten …'));
      const d = dialog('Neue Festplatte einrichten', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Schließen')]);
      async function load() {
        try {
          const r = await api('/api/disks/new');
          if (!r.disks.length) { body.replaceChildren(h('div', { class: 'notice warn' }, 'Es wurde keine zusätzliche Festplatte gefunden. Schließe sie an und öffne dieses Fenster noch einmal.')); return; }
          const row = k => h('div', { class: 'li' }, lamp(k.busy ? 'bad' : k.empty ? 'ok' : 'warn'),
            h('div', { class: 'grow' }, h('div', { class: 'nm' }, '/dev/' + k.dev + (k.model ? '  ' + k.model : ''), h('span', { class: 'hint', style: 'margin-left:10px' }, fmtB(k.size))),
              h('div', { class: 'hint' }, k.busy ? 'Wird gerade benutzt (' + k.busy_why + ') und kann nicht eingerichtet werden.' : k.empty ? 'Leer und bereit.' : 'Achtung, hier sind Daten drauf: ' + k.contents.join(', '))),
            k.busy ? null : h('button', { class: k.empty ? 'btn blue sm' : 'btn stop sm', onclick: () => setup(k) }, k.empty ? 'Einrichten' : 'Löschen und einrichten'));
          const free = r.disks.filter(k => !k.busy), used = r.disks.filter(k => k.busy);
          body.replaceChildren(h('p', { class: 'hint' }, 'Das ServerPanel richtet die Festplatte komplett selbst ein: Es legt die Aufteilung an, formatiert sie (ext4), bindet sie ein und merkt sie sich für den nächsten Start. Danach ist sie dein Backup-Ziel.'),
            ...(free.length ? free.map(row) : [h('div', { class: 'notice warn' }, 'Es wurde keine freie Festplatte gefunden. Schließe eine an und öffne dieses Fenster noch einmal.')]),
            used.length ? h('details', null, h('summary', { style: 'cursor:pointer;color:var(--info);font-weight:600' }, used.length + (used.length === 1 ? ' Festplatte wird gerade benutzt' : ' Festplatten werden gerade benutzt') + ' (nicht auswählbar)'), ...used.map(row)) : null);
        } catch (e) { d.close(); fail(e); }
      }
      async function setup(k) {
        let payload = { dev: k.dev };
        if (!k.empty) {
          const typed = await askText('Alle Daten auf /dev/' + k.dev + ' löschen?', 'Auf dieser Festplatte sind Daten (' + k.contents.join(', ') + '). Sie werden unwiderruflich gelöscht. Tippe zur Bestätigung den Namen der Festplatte ein: ' + k.dev, k.dev);
          if (typed !== k.dev) return;
          payload.confirm_name = typed;
        } else if (!await confirmBox('Festplatte /dev/' + k.dev + ' einrichten?', 'Die Festplatte (' + fmtB(k.size) + ') wird formatiert und als Backup-Ziel eingerichtet. Das dauert einen Moment.', 'Einrichten')) return;
        body.replaceChildren(h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Festplatte wird eingerichtet … bitte warten.'));
        try {
          const r = await api('/api/disks/setup', payload);
          body.replaceChildren(h('div', { class: 'notice ok' }, h('b', null, 'Fertig. '), 'Die Festplatte ist eingerichtet und unter ' + r.mount + ' eingebunden. Sie ist jetzt dein Backup-Ziel.' + (r.fstab ? '' : ' Hinweis: Der Eintrag für den nächsten Start konnte nicht gespeichert werden.')));
          edit.target = r.mount; base = JSON.stringify(Object.assign(JSON.parse(base), { target: r.mount })); driveCheck = null; await loadDrives(); check(r.mount); redraw();
        } catch (e) { fail(e); load(); }
      }
      load();
    }
    async function autoSetup() {
      try {
        let mount = null;
        const ok = (drives || []).filter(d => d.ok);
        if (ok.length === 1) mount = ok[0].mount;
        else {
          const r = await api('/api/disks/new');
          const free = r.disks.filter(k => !k.busy && k.empty);
          if (free.length !== 1) { openNewDisk(); return; }
          const k = free[0];
          if (!await confirmBox('Festplatte /dev/' + k.dev + ' (' + fmtB(k.size) + ') automatisch einrichten?', 'Sie ist leer. Das ServerPanel formatiert sie, richtet sie als Backup-Ziel ein und stellt alles Sinnvolle selbst ein: ganzes System, leichte Kompression, jede Nacht um 03:00 automatisch.', 'Alles automatisch einrichten')) return;
          const rr = await api('/api/disks/setup', { dev: k.dev }); mount = rr.mount;
        }
        const cfg = Object.assign({}, st.config, { target: mount, full_system: true, compression: 'light', schedule_enabled: true, schedule_time: st.config.schedule_time || '03:00', allow_system_disk: false });
        await api('/api/backup/config', cfg);
        toast('Fertig eingerichtet. Du kannst jetzt das erste Backup starten.', 'ok'); edit = null; driveCheck = null; await loadDrives(); poll(); el._force = true; edit = JSON.parse(JSON.stringify(cfg)); base = JSON.stringify(edit); check(mount);
      } catch (e) { fail(e); }
    }
    function redraw() { el._drives = drives; el.dataset.drawn = '1'; draw(st); }
    async function check(t) {
      driveCheck = null;
      try { driveCheck = await api('/api/backup/check?target=' + encodeURIComponent(t) + '&allow=' + (edit.allow_system_disk ? '1' : '0')); } catch (e) { driveCheck = { ok: false, problems: [e.message] }; }
      redraw();
    }
    function draw(s) {
      const dl = drives ? drives.map(d => h('div', { class: 'opt' + (edit.target === d.mount ? ' sel' : '') + (d.ok ? '' : ' dis'), onclick: () => { if (!d.ok) return; edit.target = d.mount; check(d.mount); } },
        h('input', { type: 'radio', name: 'drv', checked: edit.target === d.mount, disabled: !d.ok, 'aria-label': d.mount }),
        h('div', { class: 'grow' }, h('b', null, d.mount), h('div', { class: 'hint' }, fmtB(d.free) + ' frei von ' + fmtB(d.total) + ', Format ' + d.fs + (d.ok ? '' : ' (dafür nicht geeignet, bitte ext4 verwenden)'))))) : [h('div', { class: 'hint' }, h('span', { class: 'spin' }), ' Suche Festplatten …')];
      const manual = h('input', { type: 'text', placeholder: '/mnt/backup', value: edit.target, 'aria-label': 'Ordner der Backup-Festplatte', onchange: e => { edit.target = e.target.value.trim(); if (edit.target) check(edit.target); } });
      const noDrive = drives && !drives.length;
      const dcOK = driveCheck && driveCheck.ok;
      el.replaceChildren(
        bar,
        !s.config.target ? h('div', { class: 'plate', id: 'autoplate' }, h('div', { class: 'pt' }, 'Am einfachsten: alles automatisch'), h('p', { class: 'hint', style: 'margin-bottom:12px' }, 'Ein Klick genügt. Das ServerPanel sucht die Backup-Festplatte, richtet sie bei Bedarf komplett selbst ein (Aufteilung, Formatieren, Einbinden) und wählt gute Einstellungen. Danach brauchst du nur noch auf Backup starten zu drücken.'), h('button', { class: 'btn go', onclick: autoSetup }, icon('plus'), 'Alles automatisch einrichten')) : document.createComment(''),
        h('div', { class: 'plate' }, h('div', { class: 'pt' }, h('span', { class: 'chip info' }, '1'), 'Auf welche Festplatte soll gesichert werden?'),
          h('div', { class: 'stack' }, ...dl, h('div', null, h('button', { class: 'btn grey sm', onclick: openNewDisk }, icon('plus'), 'Neue Festplatte einrichten')), noDrive ? h('div', { class: 'notice warn' }, h('b', null, 'Keine Backup-Festplatte gefunden. '), 'Schließe eine Festplatte an, gib ihr ein Linux-Format (ext4) und binde sie ein, zum Beispiel unter /mnt/backup. Oder gib unten einen Ordner von Hand ein.') : null,
            h('details', { open: !!(edit.target && drives && !drives.some(d => d.mount === edit.target)) }, h('summary', { style: 'cursor:pointer;color:var(--info);font-weight:600' }, 'Andere Festplatte oder Ordner von Hand eintragen'), h('div', { class: 'sp' }), manual,
              h('label', { class: 'ck', style: 'margin-top:12px' }, h('input', { type: 'checkbox', checked: edit.allow_system_disk, onchange: e => { edit.allow_system_disk = e.target.checked; if (edit.target) check(edit.target); } }), h('span', { class: 'hint' }, 'Auch die Systemfestplatte erlauben (nicht empfohlen, schützt nicht vor einem Plattenausfall).'))),
            driveCheck ? (dcOK ? h('div', { class: 'notice ok' }, h('b', null, 'Diese Festplatte ist geeignet. '), fmtB(driveCheck.free) + ' frei, Format ' + (driveCheck.fs || 'unbekannt') + '.') : h('div', { class: 'notice bad' }, h('b', null, 'Das geht so nicht: '), driveCheck.problems.join(' '))) : null)),
        h('div', { class: 'plate' }, h('div', { class: 'pt' }, h('span', { class: 'chip info' }, '2'), 'Was soll gesichert werden?'),
          h('div', { class: 'stack' },
            h('div', { class: 'opt' + (edit.full_system ? ' sel' : ''), onclick: () => { edit.full_system = true; redraw(); } }, h('input', { type: 'radio', name: 'bm', checked: !!edit.full_system, 'aria-label': 'Ganzes System' }), h('div', null, h('b', null, 'Das ganze System (empfohlen)'), h('span', { class: 'hint' }, 'Alles, was dein Server zum Laufen braucht: Programme, Einstellungen, Benutzer, Daten und die Startpartition. Temporäre Dateien und andere Festplatten bleiben draußen. Damit kannst du den Server nach einem Defekt komplett zurückholen.'))),
            h('div', { class: 'opt' + (!edit.full_system ? ' sel' : ''), onclick: () => { edit.full_system = false; redraw(); } }, h('input', { type: 'radio', name: 'bm', checked: !edit.full_system, 'aria-label': 'Nur bestimmte Ordner' }), h('div', null, h('b', null, 'Nur bestimmte Ordner'), h('span', { class: 'hint' }, 'Zum Beispiel nur /home und /etc.')))),
          h('div', { class: 'sp' }),
          edit.full_system ? h('div', { class: 'notice info' }, 'Sicherung von "/" und allen eigenen Partitionen des Systems (z. B. /boot). Die Backup-Festplatte selbst wird nie mitgesichert.') : h('div', null, chipList(edit.sources, 'Noch nichts ausgewählt.'), h('div', { class: 'sp' }),
          h('button', { class: 'btn grey sm', onclick: async () => { const p = await pickFolder('Ordner zum Sichern wählen', '/home', 'Diesen Ordner sichern'); if (p && !edit.sources.includes(p)) { edit.sources.push(p); redraw(); } } }, icon('plus'), 'Ordner hinzufügen'))),
        h('div', { class: 'plate' }, h('div', { class: 'pt' }, h('span', { class: 'chip info' }, '3'), 'Was soll NICHT gesichert werden?'), h('p', { class: 'hint', style: 'margin-bottom:12px' }, 'Große oder unwichtige Ordner wie Downloads oder Videos. Ein einfacher Name wie node_modules lässt alle Ordner mit diesem Namen weg.' + (S.me.games ? ' Automatisch weggelassen werden außerdem die Backup-Ordner deiner Minecraft-Server (backups, Backups in den Plugin-Ordnern und die Sicherungen des ServerPanels), damit keine Sicherungen von Sicherungen entstehen.' : '')), chipList(edit.excludes, 'Nichts ausgeschlossen.'), h('div', { class: 'sp' }),
          h('div', { class: 'row wrap' }, h('button', { class: 'btn grey sm', onclick: async () => { const p = await pickFolder('Ordner zum Weglassen wählen', '/home', 'Diesen Ordner weglassen'); if (p && !edit.excludes.includes(p)) { edit.excludes.push(p); redraw(); } } }, icon('plus'), 'Ordner auswählen'),
            h('input', { type: 'text', style: 'max-width:260px', placeholder: 'oder Name eintippen, z. B. *.tmp', 'aria-label': 'Name oder Muster', onkeydown: e => { if (e.key === 'Enter') { e.preventDefault(); const v = e.target.value.trim(); if (v && !edit.excludes.includes(v)) { edit.excludes.push(v); redraw(); } } } }))),
        h('div', { class: 'plate' }, h('div', { class: 'pt' }, h('span', { class: 'chip info' }, '4'), 'Platz sparen (Kompression)'),
          h('div', { class: 'stack' }, ...[['none', 'Aus', 'Dateien werden unverändert abgelegt. Am schnellsten, belegt aber am meisten Platz.'],
            ['light', 'Leicht (empfohlen)', 'Spart bei Text, Programmen und Einstellungen oft die Hälfte oder mehr und belastet den Prozessor kaum. Fotos, Videos und Zip-Dateien werden übersprungen, weil sie schon klein sind.'],
            ['strong', 'Stark', 'Spart etwas mehr Platz, braucht aber spürbar mehr Rechenzeit.']].map(([v, t, d]) =>
            h('div', { class: 'opt' + ((edit.compression || 'none') === v ? ' sel' : ''), onclick: () => { edit.compression = v; redraw(); } }, h('input', { type: 'radio', name: 'comp', checked: (edit.compression || 'none') === v, 'aria-label': t }), h('div', null, h('b', null, t), h('span', { class: 'hint' }, d)))))),
        h('div', { class: 'plate' }, h('div', { class: 'pt' }, h('span', { class: 'chip info' }, '5'), 'Wann und wie oft?'),
          h('div', { class: 'grid' }, h('label', { class: 'field s4' }, h('span', null, 'Jeden Tag um'), h('input', { type: 'time', value: edit.schedule_time, onchange: e => { edit.schedule_time = e.target.value; } })),
            h('label', { class: 'field s8' }, h('span', null, 'Wie viele Backups aufheben?'), h('input', { type: 'number', min: 1, max: 365, value: edit.keep, onchange: e => { edit.keep = +e.target.value; } }), h('span', { class: 'hint', style: 'font-weight:400' }, 'Ältere Backups werden automatisch gelöscht. Unveränderte Dateien belegen keinen doppelten Platz.'))),
          h('div', { class: 'sp' }), h('div', { class: 'row' }, rocker(edit.schedule_enabled, async on => { edit.schedule_enabled = on; }, 'Automatisch jeden Tag sichern'), h('span', { class: 'nm' }, 'Automatisch jeden Tag sichern'))));
      mark();
    }
    async function save() {
      try { await api('/api/backup/config', edit); toast('Gespeichert.', 'ok'); edit = null; driveCheck = null; poll(); el._force = true; } catch (e) { fail(e); }
    }
    return { el, update, dirty: changed };
  }

  let firstPoll = true;
  async function poll() {
    try { st = await api('/api/backup/status' + (firstPoll ? '?fresh=1' : '')); firstPoll = false; } catch (e) { return; }
    T.status.update(st); T[tab].update(st);
  }
  drawTabs(); content.append(T[tab].el); poll();
  return { poll, interval: 2000, dirty: () => T.settings.dirty() || T.cloud.dirty() };
}


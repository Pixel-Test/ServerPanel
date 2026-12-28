/* Datei: web/js/benutzer.js – Oberfläche, Seite Benutzer: Benutzer und Gruppen verwalten. */
/* ===================== Seite: Benutzer ===================== */
function ViewUsers(root) {
  let data = null, showSys = false;
  const adminsR = rocker(false, async on => { await api('/api/panel/adminsonly', { on }); toast(on ? 'Nur noch Administratoren.' : 'Alle Benutzer dürfen sich anmelden.', 'ok'); load(); }, 'Nur Administratoren'), sessBox = h('div', { class: 'stack', style: 'gap:8px' }), body = h('tbody'), grpBox = h('div'), sysBtn = h('button', { class: 'btn grey sm', onclick: () => { showSys = !showSys; load(); } }, 'Systembenutzer anzeigen');
  root.append(head('Benutzer', 'Wer darf sich anmelden und was darf er? Administratoren dürfen alles auf dem Server verwalten.', h('button', { class: 'btn blue', onclick: newUser }, icon('plus'), 'Neuer Benutzer')),
    h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Benutzer', h('span', { class: 'r' }, sysBtn)),
      h('table', { class: 'tbl' }, h('thead', null, h('tr', null, h('th', null, 'Name'), h('th', null, 'Rolle'), h('th', { class: 'hide-s' }, 'Gruppen'), h('th', null, h('span', { class: 'hide-s' }, 'Anmeldung')))), body)),
    h('div', { class: 'sp' }), h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Angemeldet im Panel'), h('p', { class: 'hint', style: 'margin-bottom:8px' }, 'Wer gerade eingeloggt ist. Fremde Anmeldungen kannst du beenden, wenn dir eine verdächtig vorkommt (danach das Passwort ändern).'), sessBox, h('div', { class: 'row', style: 'margin-top:12px' }, adminsR, h('div', null, h('div', { class: 'nm' }, 'Nur Administratoren dürfen sich im Panel anmelden'), h('div', { class: 'hint' }, 'Gilt für alle. Einzelnen Benutzern kannst du den Zugang auch in ihrem Fenster sperren.')))),
    h('div', { class: 'sp' }), h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Gruppen', h('span', { class: 'r' }, h('button', { class: 'btn grey sm', onclick: newGroup }, icon('plus'), 'Neue Gruppe'))), h('p', { class: 'hint', style: 'margin-bottom:12px' }, 'Mit Gruppen steuerst du, wer auf bestimmte Dateien oder Programme zugreifen darf.'), grpBox));

  async function load() {
    try { data = await api('/api/users' + (showSys ? '?all=1' : '')); } catch (e) { fail(e); return; }
    adminsR.setOn((data.panel || {}).admins_only);
    sysBtn.textContent = showSys ? 'Systembenutzer ausblenden' : 'Systembenutzer anzeigen';
    body.replaceChildren(...data.users.map(u => h('tr', { class: 'click', tabindex: 0, onclick: () => editUser(u.name), onkeydown: e => { if (e.key === 'Enter') editUser(u.name); } },
      h('td', null, h('div', { class: 'row' }, h('span', { class: 'av' }, u.name[0].toUpperCase()), h('div', null, h('div', { class: 'nm' }, u.name + (u.name === data.me ? ' (du)' : '')), h('div', { class: 'hint', style: 'overflow-wrap:anywhere' }, u.comment || u.home)))),
      h('td', null, u.sudo ? h('span', { class: 'chip info' }, 'Administrator') : h('span', { class: 'chip' }, u.system ? 'System' : 'Benutzer')),
      h('td', { class: 'hide-s' }, h('div', { class: 'chips' }, ...u.groups.slice(0, 3).map(g => h('span', { class: 'chip' }, g)), u.groups.length > 3 ? h('span', { class: 'hint' }, '+' + (u.groups.length - 3)) : null)),
      h('td', { title: u.locked ? 'gesperrt' : u.nopass ? 'ohne Passwort' : u.can_login ? 'darf sich anmelden' : 'keine Anmeldung' }, h('div', { class: 'row', style: 'gap:8px' }, lamp(u.locked ? 'bad' : u.can_login ? 'ok' : ''), h('span', { class: 'hide-s' }, u.locked ? 'gesperrt' : u.nopass ? 'ohne Passwort' : u.can_login ? 'darf sich anmelden' : 'keine Anmeldung'))))));
    try {
      const ss = (await api('/api/sessions')).sessions;
      sessBox.replaceChildren(...ss.map(x => h('div', { class: 'li' }, h('div', { class: 'grow' }, h('div', { class: 'nm' }, x.user + (x.me ? ' (du)' : '')), h('div', { class: 'hint' }, 'von ' + x.ip + ' · ' + (x.idle < 60 ? 'gerade aktiv' : 'zuletzt aktiv vor ' + (x.idle < 3600 ? Math.round(x.idle / 60) + ' Min.' : Math.round(x.idle / 3600) + ' Std.')))),
        x.me ? h('span', { class: 'chip ok' }, 'diese Sitzung') : h('button', { class: 'btn stop sm', onclick: guardClick(async () => { if (!await confirmBox('Anmeldung beenden?', x.user + ' von ' + x.ip + ' wird abgemeldet.')) return; try { await api('/api/sessions/end', { id: x.id }); toast('Anmeldung beendet.', 'ok'); load(); } catch (e) { fail(e); } }) }, 'Beenden'))));
    } catch (e) { /* Liste ist nur eine Zugabe */ }
    const gs = data.groups.filter(g => !g.system);
    grpBox.replaceChildren(...(gs.length ? gs.map(g => h('div', { class: 'li' }, h('div', { class: 'grow', style: g.gid >= 1000 ? 'cursor:pointer' : '', title: g.gid >= 1000 ? 'Mitglieder ändern' : '', onclick: () => { if (g.gid >= 1000) editGroup(g); } }, h('div', { class: 'nm' }, g.name), h('div', { class: 'hint' }, (g.members.length ? 'Mitglieder: ' + g.members.join(', ') : 'Noch keine Mitglieder') + (g.gid >= 1000 ? ' · tippen zum Ändern' : ''))), h('button', { class: 'btn grey sm', 'aria-label': g.name + ' löschen', onclick: async () => { if (await confirmBox('Gruppe löschen?', 'Die Gruppe „' + g.name + '“ wird gelöscht. Dateien bleiben bestehen.', 'Löschen')) { try { await api('/api/groups/delete', { name: g.name }); toast('Gruppe gelöscht.'); load(); } catch (e) { fail(e); } } } }, icon('x')))) : [h('div', { class: 'hint' }, 'Es gibt noch keine eigenen Gruppen.')]));
  }
  function editGroup(g) {
    const people = data.users.filter(x => !x.system), chosen = new Set(g.members);
    const chips = people.map(x => h('label', { class: 'chip', style: 'cursor:pointer' }, h('input', { type: 'checkbox', checked: chosen.has(x.name), onchange: e => { e.target.checked ? chosen.add(x.name) : chosen.delete(x.name); } }), ' ' + x.name));
    const d = dialog('Gruppe ' + g.name, h('div', { class: 'stack' }, h('div', { class: 'hint' }, 'Wer gehört zu dieser Gruppe? Mitglieder bekommen die Rechte, die die Gruppe auf Dateien oder Programme hat.'), h('div', { class: 'chips' }, ...(chips.length ? chips : [h('span', { class: 'hint' }, 'Es gibt noch keine Benutzer.')]))),
      [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn blue', onclick: async () => { try { await api('/api/groups/members', { name: g.name, members: [...chosen] }); toast('Gespeichert.', 'ok'); d.close(); load(); } catch (e) { fail(e); } } }, 'Speichern')]);
  }
  function newUser() {
    const name = h('input', { type: 'text', autocomplete: 'off', autocapitalize: 'none', spellcheck: 'false', placeholder: 'zum Beispiel anna' }), pw = h('input', { type: 'password', autocomplete: 'new-password' }), com = h('input', { type: 'text', placeholder: 'zum Beispiel Anna Müller (freiwillig)' });
    let adm = false; const r = rocker(false, async v => { adm = v; }, 'Administrator');
    const show = h('label', { class: 'ck' }, h('input', { type: 'checkbox', onchange: e => { pw.type = e.target.checked ? 'text' : 'password'; } }), 'Passwort anzeigen');
    const d = dialog('Neuer Benutzer', h('div', { class: 'stack' },
      h('label', { class: 'field' }, h('span', null, 'Benutzername'), name, h('span', { class: 'hint', style: 'font-weight:400' }, 'Nur Kleinbuchstaben und Ziffern.')),
      h('label', { class: 'field' }, h('span', null, 'Name (freiwillig)'), com), h('label', { class: 'field' }, h('span', null, 'Passwort (mindestens 6 Zeichen)'), pw), show,
      h('div', { class: 'row' }, r, h('div', null, h('div', { class: 'nm' }, 'Administrator'), h('div', { class: 'hint' }, 'Darf alles auf dem Server verwalten (sudo).')))),
      [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn blue', onclick: async () => { try { await api('/api/users/create', { name: name.value.trim(), password: pw.value, comment: com.value, sudo: adm }); toast('Benutzer angelegt.', 'ok'); d.close(); load(); } catch (e) { fail(e); } } }, 'Benutzer anlegen')]);
    name.focus();
  }
  function newGroup() {
    const name = h('input', { type: 'text', autocomplete: 'off', placeholder: 'zum Beispiel familie' });
    const d = dialog('Neue Gruppe', h('label', { class: 'field' }, h('span', null, 'Gruppenname'), name), [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'),
      h('button', { class: 'btn blue', onclick: async () => { try { await api('/api/groups/create', { name: name.value.trim() }); toast('Gruppe angelegt.', 'ok'); d.close(); load(); } catch (e) { fail(e); } } }, 'Gruppe anlegen')]);
    name.focus();
  }
  function editUser(nm) {
    const u = data.users.find(x => x.name === nm); if (!u) return;
    const self = u.name === data.me;
    const sudoR = rocker(u.sudo, async v => { await api('/api/users/sudo', { name: u.name, on: v }); u.sudo = v; load(); }, 'Administrator');
    const lockR = rocker(u.locked, async v => { await api('/api/users/lock', { name: u.name, lock: v }); u.locked = v; load(); }, 'Konto gesperrt');
    if (self || u.uid === 0) { lockR.disabled = true; } if (u.uid === 0) sudoR.disabled = true;
    const pw = h('input', { type: 'password', autocomplete: 'new-password', placeholder: 'Neues Passwort' });
    const common = ['sudo', 'docker', 'www-data', 'adm', 'dialout', 'plugdev', 'video', 'audio', 'users', 'staff', 'systemd-journal', 'lpadmin'];
    let allG = false; const gbox = h('div', { class: 'chips' }); const checked = new Set(u.groups);
    function drawG() {
      const list = data.groups.filter(g => g.name !== u.primary && (!g.system || allG || common.includes(g.name)));
      gbox.replaceChildren(...list.map(g => h('label', { class: 'chip', style: 'cursor:pointer' }, h('input', { type: 'checkbox', checked: checked.has(g.name), onchange: e => { e.target.checked ? checked.add(g.name) : checked.delete(g.name); } }), g.name)));
    }
    drawG();
    const delHome = h('input', { type: 'checkbox' });
    const sec = (title, ...kids) => h('details', { class: 'fold' }, h('summary', null, title), h('div', { class: 'stack', style: 'gap:10px;padding:8px 0 4px' }, ...kids));
    const secBox = h('div', { class: 'hint' }, 'Wird geladen …'), keyBox = h('div', { class: 'hint' }, 'Wird geladen …');
    const lockedPol = self || u.uid === 0;
    async function loadSec() {
      let r; try { r = await api('/api/users/sec?name=' + encodeURIComponent(u.name)); } catch (e) { secBox.textContent = keyBox.textContent = e.message; return; }
      const mx = h('select', { 'aria-label': 'Passwort läuft ab nach', disabled: lockedPol }, ...[[0, 'nie'], [30, '30 Tagen'], [60, '60 Tagen'], [90, '90 Tagen'], [180, '180 Tagen'], [365, '1 Jahr']].map(([v, t]) => h('option', { value: v, selected: v === r.pw_max }, t)));
      const ex = h('input', { type: 'date', value: r.expire || '', 'aria-label': 'Konto läuft ab am', disabled: lockedPol });
      const panelR = rocker(r.panel_ok, async on => { await api('/api/users/panel', { name: u.name, allow: on }); toast(on ? 'Darf das Panel benutzen.' : 'Panel-Zugang gesperrt.', 'ok'); }, 'Zugang zum ServerPanel');
      if (self) panelR.disabled = true;
      secBox.className = 'stack'; secBox.style.gap = '10px';
      secBox.replaceChildren(
        h('div', { class: 'hint' }, (r.pw_age == null ? 'Passwort-Alter unbekannt' : 'Passwort zuletzt geändert vor ' + r.pw_age + ' Tagen') + ' · ' + (r.last ? 'zuletzt am Server angemeldet: ' + r.last : 'noch nie am Server angemeldet')),
        h('div', { class: 'row' }, panelR, h('div', null, h('div', { class: 'nm' }, 'Darf das ServerPanel benutzen'), h('div', { class: 'hint' }, 'Aus: Das Linux-Konto bleibt, nur die Anmeldung hier im Panel ist gesperrt.'))),
        h('label', { class: 'field' }, h('span', null, 'Passwort muss neu gesetzt werden nach'), mx), h('label', { class: 'field' }, h('span', null, 'Konto läuft ab am (leer = nie)'), ex),
        lockedPol ? h('div', { class: 'hint' }, 'Für root und dich selbst ist das gesperrt, damit du dich nicht aussperrst.') : h('div', null, h('button', { class: 'btn blue sm', onclick: guardClick(async () => { try { await api('/api/users/policy', { name: u.name, max_days: +mx.value, expire: ex.value }); toast('Gespeichert.', 'ok'); } catch (e) { fail(e); } }) }, 'Speichern')));
      const area = h('textarea', { rows: 3, spellcheck: 'false', placeholder: 'ssh-ed25519 AAAA… mein-laptop', 'aria-label': 'Öffentlicher SSH-Schlüssel', style: 'font-family:var(--mono,monospace)' });
      keyBox.className = 'stack'; keyBox.style.gap = '10px';
      keyBox.replaceChildren(
        h('div', { class: 'hint' }, 'Mit einem Schlüssel meldet sich ein Gerät per SSH ohne Passwort an. Füge nur den öffentlichen Teil ein (Datei mit .pub, beginnt mit ssh-ed25519 oder ssh-rsa), niemals den privaten.'),
        ...(r.keys_err ? [h('div', { class: 'notice warn' }, r.keys_err)] : []),
        ...(r.keys.length ? r.keys.map(k => h('div', { class: 'li' }, h('div', { class: 'grow', style: 'min-width:0' }, h('div', { class: 'nm' }, k.type + (k.comment ? ' · ' + k.comment : '')), h('div', { class: 'hint', style: 'word-break:break-all' }, k.fp)),
          h('button', { class: 'btn grey sm', onclick: guardClick(async () => { if (!await confirmBox('Schlüssel entfernen?', 'Das Gerät mit diesem Schlüssel kommt danach nicht mehr ohne Passwort herein.', 'Entfernen')) return; try { await api('/api/users/key/del', { name: u.name, fp: k.fp }); toast('Entfernt.', 'ok'); loadSec(); } catch (e) { fail(e); } }) }, 'Entfernen'))) : [h('div', { class: 'hint' }, 'Noch kein Schlüssel eingetragen.')]),
        area, h('div', null, h('button', { class: 'btn blue sm', onclick: guardClick(async () => { try { await api('/api/users/key/add', { name: u.name, key: area.value }); area.value = ''; toast('Schlüssel hinzugefügt.', 'ok'); loadSec(); } catch (e) { fail(e); } }) }, 'Schlüssel hinzufügen')));
    }
    loadSec();
    const d = dialog(u.name, h('div', { class: 'stack' },
      h('div', { class: 'hint' }, 'Benutzer-Nr. ' + u.uid + ', Home-Ordner ' + u.home + ', Programm ' + u.shell),
      h('div', { class: 'row' }, sudoR, h('div', null, h('div', { class: 'nm' }, 'Administrator'), h('div', { class: 'hint' }, self ? 'Du kannst dir die Rechte nicht selbst wegnehmen.' : 'Darf alles auf dem Server verwalten.'))),
      h('div', { class: 'row' }, lockR, h('div', null, h('div', { class: 'nm' }, 'Konto gesperrt'), h('div', { class: 'hint' }, 'Ein gesperrter Benutzer kann sich nicht mehr anmelden.'))),
      h('div', null, h('div', { class: 'nm', style: 'margin-bottom:8px' }, 'Passwort ändern'), h('div', { class: 'row' }, pw, h('button', { class: 'btn blue sm', onclick: async () => { try { await api('/api/users/password', { name: u.name, password: pw.value }); toast('Passwort geändert.', 'ok'); pw.value = ''; } catch (e) { fail(e); } } }, 'Ändern'))),
      h('div', null, h('div', { class: 'nm', style: 'margin-bottom:8px' }, 'Gruppen'), gbox, h('div', { class: 'row', style: 'margin-top:10px' }, h('button', { class: 'btn blue sm', onclick: async () => { const hidden = u.groups.filter(g => !data.groups.some(x => x.name === g && (!x.system || allG || common.includes(x.name)))); try { await api('/api/users/groups', { name: u.name, groups: [...checked, ...hidden] }); toast('Gruppen gespeichert.', 'ok'); load(); } catch (e) { fail(e); } } }, 'Gruppen speichern'), h('button', { class: 'btn lnk', onclick: () => { allG = !allG; drawG(); } }, 'Alle Gruppen zeigen oder verbergen'))),
      sec('Sicherheit und Anmeldung', secBox), sec('SSH-Schlüssel (Anmeldung ohne Passwort)', keyBox),
      u.uid >= 1000 && !self ? h('div', { class: 'notice bad' }, h('div', { class: 'nm', style: 'margin-bottom:8px' }, 'Benutzer löschen'), h('label', { class: 'ck' }, delHome, 'Auch den Home-Ordner mit allen Dateien löschen'), h('div', { class: 'sp' }), h('button', { class: 'btn stop sm', onclick: async () => { if (await confirmBox('Benutzer löschen?', 'Der Benutzer „' + u.name + '“ wird gelöscht' + (delHome.checked ? ' – samt allen seinen Dateien.' : '. Seine Dateien bleiben liegen.'), 'Endgültig löschen')) { try { await api('/api/users/delete', { name: u.name, remove_home: delHome.checked }); toast('Benutzer gelöscht.'); d.close(); load(); } catch (e) { fail(e); } } } }, 'Benutzer löschen')) : null), []);
  }
  load();
  return { poll: () => { if (!anyDialogOpen()) load(); }, interval: 15000 };
}


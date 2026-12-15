/* Datei: web/js/nas.js – Oberfläche, Seite NAS: Netzwerk-Speicher, Freigaben, Platten. */
/* ===================== Seite: NAS ===================== */
function ViewNas(root) {
  let st = null, busy = false, working = false;
  const body = h('div', { class: 'stack' });
  root.append(head('NAS', 'Dein Netzwerk-Speicher. Wähle die SATA-Anschlüsse für die NAS-Platten, lege Benutzer und Freigaben an. Wenn niemand zugreift, gehen die Platten schlafen.'), body);
  const ip = location.hostname;
  const MIN = [[1, '1 Minute'], [2, '2 Minuten'], [5, '5 Minuten'], [10, '10 Minuten'], [30, '30 Minuten'], [60, '1 Stunde'], [0, 'nie (immer an)']];
  const pNum = id => { const x = st && st.ports.find(q => q.port === id); return x && x.label ? x.label : id; };
  const kindChip = p => p.kind && p.kind !== 'sata' ? h('span', { class: 'chip', title: p.kind === 'usb' ? 'Über USB angeschlossen' : 'Über Thunderbolt oder USB4 angeschlossen' }, p.kind === 'usb' ? 'USB' : 'Thunderbolt') : null;
  const diskTxt = p => (p.model || 'Festplatte') + ', ' + fmtB(p.size) + (p.serial ? ', Nr. ' + p.serial : '') + ' (' + p.dev + ')';

  async function act(path, data, okMsg) {
    working = true;
    try { await api(path, data); if (okMsg) toast(okMsg, 'ok'); } catch (e) { fail(e); working = false; await load(); return false; }
    working = false; await load(); return true;
  }

  function diskConfirm(title, intro, disks, okLabel, go) {
    const ins = {};
    const rows = disks.map(p => {
      const empty = p.empty;
      if (!empty) ins[p.dev] = h('input', { type: 'text', autocomplete: 'off', autocapitalize: 'none', spellcheck: 'false', placeholder: 'Zur Bestätigung „' + p.dev + '“ tippen', 'aria-label': 'Bestätigung für ' + p.dev });
      return h('div', { class: 'notice ' + (empty ? 'info' : 'bad') }, h('div', { class: 'nm' }, diskTxt(p)),
        h('div', { class: 'hint' }, empty ? 'Die Platte ist leer.' : 'ACHTUNG: Auf dieser Platte sind schon Daten (' + ((p.contents || []).join(', ') || 'unbekannt') + '). Sie werden gelöscht und sind weg.'), ins[p.dev] || null);
    });
    const ok = h('button', { class: 'btn blue', onclick: async () => {
      ok.disabled = true; ok.textContent = 'Bitte warten … das kann dauern';
      const conf = Object.keys(ins).filter(k => ins[k].value.trim() === k);
      working = true;
      try { await go(conf); d.close(); } catch (e) { fail(e); ok.disabled = false; ok.textContent = okLabel; }
      working = false; load();
    } }, okLabel);
    const d = dialog(title, h('div', { class: 'stack' }, h('p', null, intro), ...rows), [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), ok]);
  }

  function installPlate() {
    if (st.pkgs.samba && st.pkgs.mdadm && st.pkgs.hdparm) return null;
    const run = st.install === 'running';
    return h('div', { class: 'notice warn' }, h('div', { class: 'row wrap' }, h('div', { class: 'grow', style: 'min-width:220px' },
      h('b', null, 'Es fehlen noch Programme. '), 'Fürs NAS braucht der Server Samba (Netzwerk-Freigaben), mdadm (Spiegel/RAID) und hdparm (Ruhemodus).',
      st.install === 'failed' ? h('div', { class: 'hint' }, 'Die Installation hat nicht geklappt' + (st.install_err ? ': ' + st.install_err : '') + '. Von Hand: sudo apt install samba mdadm hdparm') : null),
      h('button', { class: 'btn blue', disabled: run, onclick: guardClick(async () => { try { await api('/api/nas/install', {}); toast('Die Installation läuft im Hintergrund (ein bis zwei Minuten).', 'ok'); load(); } catch (e) { fail(e); } }) }, run ? 'Installiere …' : 'Programme installieren')));
  }

  function portsPlate() {
    const rows = st.ports.map(p => {
      const forb = p.role === 'free' && p.reason, member = p.role === 'member';
      const r = rocker(p.selected, async on => {
        if (on && p.kind && p.kind !== 'sata' && !await confirmBox('USB- oder Thunderbolt-Platte fürs NAS?', 'Achtung bei USB und Thunderbolt: Das geht, ist aber weniger zuverlässig als SATA. Kabel, Hubs und Netzteile der Gehäuse können kurz aussetzen, und manche Gehäuse lassen die Platte nie schlafen. Für ein RAID ist SATA die bessere Wahl. Wenn eine Platte kurz weg war, nimmt das ServerPanel sie ohne Neuaufbau wieder auf.', 'Trotzdem verwenden', 'blue')) { const c = new Error('Abgebrochen'); c.cancel = true; throw c; }
        const list = st.ports.filter(x => x.selected && x.port !== p.port).map(x => x.port).concat(on ? [p.port] : []);
        await api('/api/nas/ports', { ports: list }); await load();
      }, pNum(p.port) + ' gehört zum NAS');
      if (forb || member || p.extra) r.disabled = true;
      const chip = member ? h('span', { class: 'chip ok' }, 'im NAS-Speicher') : forb ? h('span', { class: 'chip bad' }, p.reason) : p.selected && p.dev ? h('span', { class: 'chip info' }, 'frei') : p.selected ? h('span', { class: 'chip' }, 'reserviert') : null;
      return h('div', { class: 'li' }, lamp(!p.dev ? '' : member ? (p.mstate === 'ok' ? 'ok' : 'warn') : forb ? 'bad' : 'info'),
        h('div', { class: 'grow' }, h('div', { class: 'nm' }, pNum(p.port), ' ', kindChip(p)), h('div', { class: 'hint' }, p.dev ? diskTxt(p) + (p.asleep ? ' – schläft' : '') : p.missing ? 'Platte gerade nicht angesteckt' : 'nichts angeschlossen')),
        chip, r);
    });
    return h('div', { class: 'plate' }, h('div', { class: 'pt' }, '1. Anschlüsse fürs NAS'),
      h('p', { class: 'hint', style: 'margin-bottom:10px' }, 'Schalte die Anschlüsse ein, an denen NAS-Platten hängen oder hängen sollen. SATA, USB und Thunderbolt gehen. USB- und Thunderbolt-Anschlüsse erscheinen hier, sobald eine Platte angesteckt ist: Erst anstecken, dann einschalten. Die System-Platte und die Backup-Platte lassen sich nicht auswählen. Die SATA-Nummer kann vom Aufdruck auf dem Mainboard abweichen, darum siehst du bei jedem Anschluss, welche Platte dran hängt.'),
      rows.length ? h('div', null, ...rows) : h('div', { class: 'empty' }, h('b', null, 'Keine Anschlüsse gefunden'), 'Stecke eine Platte an (SATA, USB oder Thunderbolt), dann erscheint ihr Anschluss hier.'));
  }

  function poolPlate() {
    const pool = st.pool, cands = st.ports.filter(p => st.candidates.includes(p.dev));
    const t = h('div', { class: 'pt' }, '2. Speicher');
    if (!pool) {
      const sel = new Set();
      let level = 'raid1';
      const lim = () => level === 'raid5' ? 6 : 2;
      const boxes = cands.map(p => h('label', { class: 'ck' }, h('input', { type: 'checkbox', onchange: e => { e.target.checked ? sel.add(p.dev) : sel.delete(p.dev); if (sel.size > lim()) { sel.delete(p.dev); e.target.checked = false; toast('Mehr Platten gehen bei dieser Art nicht.'); } } }), diskTxt(p)));
      const info = h('p', { class: 'hint' });
      const showInfo = () => { info.textContent = level === 'raid1'
        ? 'Spiegel (RAID 1): Mit einer Platte hast du noch keinen Ausfallschutz, kannst aber später jederzeit eine zweite dazustecken. Mit zwei Platten wird sofort gespiegelt, eine darf ausfallen. Nutzbar ist die Größe einer Platte.'
        : 'RAID 5: Du brauchst jetzt drei bis sechs Platten, eine darf ausfallen. Nutzbar ist der Platz aller Platten außer einer. Nachträglich Platten hinzufügen geht bei RAID 5 nicht. Platten verschiedener Größe: Es zählt nur die kleinste. Der Aufbau dauert bei großen Platten viele Stunden. Bei Stromausfall während des Schreibens ist ein Verlust einzelner Dateien möglich, ein kleines Notstromgerät (USV) hilft.'; };
      const lv = h('select', { 'aria-label': 'RAID-Art', onchange: e => { level = e.target.value; showInfo(); } }, h('option', { value: 'raid1' }, 'Spiegel (RAID 1), eine bis zwei Platten'), h('option', { value: 'raid5' }, 'RAID 5, drei bis sechs Platten'));
      showInfo();
      return h('div', { class: 'plate' }, t, h('div', { class: 'stack' }, h('label', { class: 'field' }, h('span', null, 'Art'), lv), info,
        cands.length ? h('div', { class: 'stack' }, ...boxes, h('div', null, h('button', { class: 'btn blue', disabled: !st.pkgs.mdadm || !st.pkgs.samba, onclick: () => {
          const ds = cands.filter(p => sel.has(p.dev));
          if (!ds.length) { toast('Bitte wähle mindestens eine Platte.'); return; }
          if (level === 'raid5' && ds.length < 3) { toast('Für RAID 5 brauchst du mindestens drei Platten.'); return; }
          if (level === 'raid1' && ds.length > 2) { toast('Ein Spiegel hat höchstens zwei Platten.'); return; }
          diskConfirm('NAS-Speicher einrichten', (ds.some(p => p.kind && p.kind !== 'sata') ? 'Achtung bei USB und Thunderbolt: Das geht, ist aber weniger zuverlässig als SATA. Kabel, Hubs und Netzteile der Gehäuse können kurz aussetzen, und manche Gehäuse lassen die Platte nie schlafen. Für ein RAID ist SATA die bessere Wahl. Wenn eine Platte kurz weg war, nimmt das ServerPanel sie ohne Neuaufbau wieder auf. ' : '') + (level === 'raid5' ? 'Alle ' + ds.length + ' Platten werden gelöscht und als RAID 5 eingerichtet. Danach läuft viele Stunden der Aufbau (der Server bleibt nutzbar, wird aber langsamer).' : ds.length === 2 ? 'Beide Platten werden gelöscht und als Spiegel eingerichtet. Danach läuft eine Zeit lang der Abgleich (der Server bleibt nutzbar).' : 'Die Platte wird gelöscht und als NAS-Speicher eingerichtet. Eine zweite Platte kannst du später dazustecken.'), ds, 'Einrichten', conf => api('/api/nas/create', { devs: ds.map(p => p.dev), level, confirm: conf }));
        } }, 'NAS-Speicher einrichten')))
          : h('div', { class: 'hint' }, 'Schalte oben einen Anschluss ein, an dem eine Platte hängt.')));
    }
    const r5 = pool.level === 'raid5', mem = pool.members, okN = mem.filter(m => m.state === 'ok').length, bad = mem.some(m => m.state === 'defekt');
    const deg = pool.degraded > 0 || bad, syncing = pool.pct != null;
    const used = pool.total ? Math.round((pool.total - pool.free) / pool.total * 100) : 0;
    const status = syncing ? h('div', { class: 'notice info' }, h('b', null, 'Umbau läuft: ' + nf(pool.pct, 1) + ' %. '), pool.eta != null ? 'Noch etwa ' + fmtDur(pool.eta) + ' (bei ' + nf(pool.speed / 1024, 0) + ' MB/s). ' : 'Die Restzeit wird gerade berechnet. ', 'Das NAS bleibt nutzbar, wird dabei aber langsamer. Bis der Umbau fertig ist, ist noch nicht alles gesichert.', h('div', { class: 'hbar info', style: 'margin-top:8px' }, h('i', { style: 'width:' + pool.pct + '%;background:var(--info)' })))
      : r5 && pool.degraded >= 2 ? h('div', { class: 'notice bad' }, h('b', null, 'Zwei Platten fehlen! '), 'Bei RAID 5 ist das zu viel. Schalte den Server aus und lass alle Platten dran, ich verändere hier nichts mehr.')
      : bad ? h('div', { class: 'notice bad' }, h('b', null, 'Eine Platte ist ausgefallen. '), 'Deine Daten sind noch da, aber nicht mehr gesichert. Stecke eine neue Platte an einen NAS-Anschluss und bestätige sie unten.')
      : deg ? h('div', { class: 'notice warn' }, h('b', null, r5 ? 'Eine Platte fehlt. ' : okN <= 1 ? 'Eine Platte, kein Ausfallschutz. ' : 'Eingeschränkt. '), r5 ? 'Stecke eine neue Platte an einen NAS-Anschluss und bestätige sie unten. Bis dahin darf keine zweite ausfallen.' : 'Stecke eine zweite Platte an einen NAS-Anschluss und bestätige sie unten, dann wird gespiegelt.')
      : h('div', { class: 'notice ok' }, h('b', null, r5 ? 'RAID 5. ' : 'Gespiegelt (RAID 1). '), 'Eine Platte darf ausfallen, die Daten bleiben erhalten.');
    const cand = cands.map(p => h('div', { class: 'li' }, lamp('info'), h('div', { class: 'grow' }, h('div', { class: 'nm' }, 'Neue Platte erkannt: ' + pNum(p.port)), h('div', { class: 'hint' }, diskTxt(p) + (p.empty ? '' : ' – enthält Daten'))),
      h('button', { class: 'btn blue sm', onclick: () => diskConfirm(deg ? 'Platte als Ersatz übernehmen' : 'Platte als Reserve übernehmen', deg ? 'Die Platte wird gelöscht und in den Spiegel aufgenommen. Danach werden die Daten automatisch auf sie kopiert.' : 'Der Spiegel ist vollständig. Die Platte wird gelöscht und als Reserve eingetragen: Fällt eine Platte aus, springt sie ein.', [p], 'Bestätigen und übernehmen', conf => api('/api/nas/add', { dev: p.dev, confirm: conf[0] || '' })) }, deg ? 'Als Ersatz übernehmen' : 'Als Reserve')));
    const cp = pool.capacity || {}, spare = mem.find(m => m.state === 'reserve'), goodN = mem.filter(m => m.state === 'ok').length, r1 = pool.level === 'raid1';
    const canAct = !deg && !syncing && !cp.replacing;
    const memText = { ok: 'arbeitet mit', aufbau: 'wird gerade abgeglichen', reserve: 'Reserve: bereit zum Austausch', defekt: 'defekt', ersetzt: 'wurde ersetzt, kann abgezogen werden', ersetzen: 'wird gerade ersetzt' };
    const memRows = mem.map(m => {
      const pp = st.ports.find(p => p.dev === m.disk), btns = [];
      if (m.state === 'ok' && canAct && spare) btns.push(h('button', { class: 'btn grey sm', onclick: async () => {
        if (await confirmBox('Platte ersetzen?', m.disk + ' wird durch ' + spare.disk + ' ersetzt. Die Daten werden im laufenden Betrieb auf die neue Platte kopiert, der Verbund bleibt die ganze Zeit vollständig. Das kann viele Stunden dauern. Danach darfst du ' + m.disk + ' abziehen. Ist die neue Platte größer und sind alle Platten größer, wächst der Speicher von selbst.', 'Ersetzen', 'blue')) { try { await api('/api/nas/replace', { old: m.disk, new: spare.disk }); toast('Der Austausch läuft.', 'ok'); load(); } catch (e) { fail(e); } } } }, 'Ersetzen durch ' + spare.disk));
      if (m.state === 'ok' && r1 && goodN >= 2 && canAct) btns.push(h('button', { class: 'btn grey sm', onclick: async () => {
        if (await confirmBox('Platte herausnehmen?', m.disk + ' wird aus dem Spiegel genommen. Deine Daten bleiben auf der anderen Platte. Danach kannst du ' + m.disk + ' abziehen. Ist die andere Platte größer, wächst der Speicher von selbst.', 'Herausnehmen', 'blue')) { try { await api('/api/nas/remove', { dev: m.disk }); toast('Die Platte ist aus dem Spiegel genommen.', 'ok'); load(); } catch (e) { fail(e); } } } }, 'Herausnehmen'));
      return h('div', { class: 'li' }, lamp(m.state === 'ok' ? 'ok' : m.state === 'defekt' ? 'bad' : m.state === 'ersetzt' ? 'info' : 'warn'), h('div', { class: 'grow' },
        h('div', { class: 'nm' }, m.disk + (pp && pp.model ? ' · ' + pp.model + ', ' + fmtB(pp.size) : '')), h('div', { class: 'hint' }, memText[m.state] || m.state)), ...btns);
    });
    const capNodes = [];
    if (cp.replacing) capNodes.push(h('div', { class: 'notice info' }, h('b', null, 'Austausch läuft: '), cp.replacing.old + ' wird durch ' + cp.replacing.new + ' ersetzt. Der Verbund bleibt dabei vollständig. Danach darfst du die alte Platte abziehen.'));
    if (cp.will_grow) capNodes.push(h('div', { class: 'notice ok' }, h('b', null, 'Größere Platten erkannt: '), 'Der Speicher wächst gleich von selbst, pro Platte von ' + fmtB(cp.now) + ' auf ' + fmtB(cp.possible) + '. Währenddessen kannst du das NAS ganz normal benutzen.'));
    if (cp.last && cp.last.ok && cp.last.t > Date.now() / 1000 - 7 * 86400) capNodes.push(h('div', { class: 'hint' }, 'Zuletzt gewachsen ' + ago(cp.last.t) + ': pro Platte von ' + fmtB(cp.last.from) + ' auf ' + fmtB(cp.last.to) + '.'));
    if (cp.last && cp.last.ok === false) capNodes.push(h('div', { class: 'notice warn' }, h('b', null, 'Das automatische Vergrößern hat nicht geklappt: '), cp.last.msg));
    const memHint = h('div', { class: 'hint' }, 'Platten tauschen: Neue (größere) Platte an einen NAS-Anschluss stecken, unten als Reserve übernehmen, dann bei der alten Platte auf „Ersetzen“ klicken. Sind am Ende alle Platten größer, wächst der Speicher automatisch. Bei einem Spiegel mit einer Platte: neue Platte als Ersatz übernehmen, abwarten, dann die alte „Herausnehmen“.');
    const spinFail = (st.spin_fail || []).length ? h('div', { class: 'notice warn' }, h('b', null, 'Ruhemodus klappt nicht bei ' + st.spin_fail.join(', ') + '. '), 'Das ist bei USB-Gehäusen häufig: Sie reichen den Befehl nicht an die Platte weiter. Die Platte läuft dann durch. Ein anderes Gehäuse oder SATA hilft.') : null;
    const sel = h('select', { 'aria-label': 'Schlafen nach', onchange: async e => { try { await api('/api/nas/spin', { minutes: +e.target.value }); toast('Gespeichert.', 'ok'); } catch (er) { fail(er); load(); } } }, ...MIN.map(([v, l]) => h('option', { value: v, selected: v === st.spin }, l)));
    return h('div', { class: 'plate' }, t, h('div', { class: 'stack' },
      status,
      pool.mounted ? h('div', null, h('div', { class: 'row', style: 'justify-content:space-between;margin-bottom:6px' }, h('b', null, fmtB(pool.total - pool.free) + ' von ' + fmtB(pool.total) + ' belegt'), h('span', { class: 'hint' }, fmtB(pool.free) + ' frei')), healthBar(used, used > 90 ? 'bad' : used > 75 ? 'warn' : 'ok'))
        : h('div', { class: 'notice bad' }, 'Der NAS-Speicher ist gerade nicht eingebunden. Prüfe die Platten und starte den Server neu.'),
      ...capNodes, h('div', null, ...memRows), memHint,
      cand.length ? h('div', null, ...cand) : null,
      spinFail,
      h('div', { class: 'row wrap' }, h('div', { class: 'grow', style: 'min-width:200px' }, h('div', { class: 'nm' }, 'Platten schlafen legen'), h('div', { class: 'hint' }, 'Nach so langer Zeit ohne Zugriff gehen die NAS-Platten aus. Beim nächsten Zugriff laufen sie in ein paar Sekunden wieder an.')), sel),
      h('div', { class: 'hint' }, 'Gut zu wissen: Linux prüft einen Spiegel einmal im Monat komplett. Dann laufen die Platten einige Stunden. Das ist gewollt, es findet versteckte Fehler früh.')));
  }

  const usageOf = u => (st.usage && st.usage.users || []).find(x => x.name === u);
  function usersPlate() {
    const can = st.pkgs.samba;
    const rows = st.users.map(u => h('div', { class: 'li' }, h('span', { class: 'av' }, u[0].toUpperCase()), h('div', { class: 'grow' }, h('div', { class: 'nm' }, u), h('div', { class: 'hint' }, 'Privater Ordner: \\\\' + ip + '\\' + u + (usageOf(u) && st.usage.t ? ' · belegt ' + fmtB(usageOf(u).total) : '') + ' · kein Zugang zum Server')),
      h('button', { class: 'btn grey sm', onclick: () => pwDialog(u) }, 'Passwort'),
      h('button', { class: 'btn grey sm', 'aria-label': u + ' löschen', onclick: async () => { if (await confirmBox('NAS-Benutzer löschen?', '„' + u + '“ kann danach nicht mehr aufs NAS zugreifen. Die Dateien bleiben liegen.', 'Löschen')) act('/api/nas/users/delete', { name: u }, 'Benutzer gelöscht.'); } }, icon('x'))));
    return h('div', { class: 'plate' }, h('div', { class: 'pt' }, '3. NAS-Benutzer', h('span', { class: 'r row', style: 'gap:8px' }, h('button', { class: 'btn grey sm', disabled: !st.pool || (st.usage && st.usage.scanning), onclick: guardClick(async () => { try { await api('/api/nas/usage/scan', {}); toast('Die Belegung wird berechnet. Bei vielen Dateien dauert das ein paar Minuten.', 'ok'); load(); } catch (e) { fail(e); } }) }, 'Belegung neu berechnen'), h('button', { class: 'btn blue sm', disabled: !can, onclick: newUser }, icon('plus'), 'Neuer Benutzer'))),
      h('p', { class: 'hint', style: 'margin-bottom:8px' }, 'Jeder Benutzer bekommt automatisch einen privaten Ordner, den nur er selbst sieht. Er heißt wie der Benutzer. ' + (st.usage && st.usage.scanning ? 'Die Belegung wird gerade berechnet …' : st.usage && st.usage.t ? 'Belegung berechnet ' + ago(st.usage.t) + '.' : 'Die Belegung ist noch nicht berechnet.')),
      rows.length ? h('div', null, ...rows) : h('div', { class: 'hint' }, 'Noch keine NAS-Benutzer. Lege für jede Person einen an, die aufs NAS darf.'));
  }
  function newUser() {
    const name = h('input', { type: 'text', autocomplete: 'off', autocapitalize: 'none', spellcheck: 'false', placeholder: 'zum Beispiel anna' }), pw = h('input', { type: 'password', autocomplete: 'new-password' });
    const show = h('label', { class: 'ck' }, h('input', { type: 'checkbox', onchange: e => { pw.type = e.target.checked ? 'text' : 'password'; } }), 'Passwort anzeigen');
    const d = dialog('Neuer NAS-Benutzer', h('div', { class: 'stack' }, h('label', { class: 'field' }, h('span', null, 'Benutzername'), name, h('span', { class: 'hint', style: 'font-weight:400' }, 'Nur Kleinbuchstaben, Ziffern, _ und -.')),
      h('label', { class: 'field' }, h('span', null, 'Passwort (mindestens 8 Zeichen)'), pw), show, h('div', { class: 'hint' }, 'Der Benutzer bekommt automatisch einen privaten Ordner mit seinem Namen. Den sieht nur er selbst, auch kein anderer NAS-Benutzer.')), [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'),
      h('button', { class: 'btn blue', onclick: guardClick(async () => { if (await act('/api/nas/users/create', { name: name.value.trim(), password: pw.value }, 'Benutzer angelegt.')) d.close(); }) }, 'Anlegen')]);
    name.focus();
  }
  function pwDialog(u) {
    const pw = h('input', { type: 'password', autocomplete: 'new-password' });
    const d = dialog('Passwort für ' + u, h('label', { class: 'field' }, h('span', null, 'Neues Passwort (mindestens 8 Zeichen)'), pw), [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'),
      h('button', { class: 'btn blue', onclick: guardClick(async () => { if (await act('/api/nas/users/password', { name: u, password: pw.value }, 'Passwort geändert.')) d.close(); }) }, 'Ändern')]);
    pw.focus();
  }

  function sharesPlate() {
    const ready = st.pool && st.pool.mounted && st.users.length;
    const rows = st.shares.map(s => h('div', { class: 'li' }, icon('folder'), h('div', { class: 'grow' }, h('div', { class: 'nm' }, s.name),
      h('div', { class: 'hint' }, 'Windows: \\\\' + ip + '\\' + s.name + ' · Mac/Linux: smb://' + ip + '/' + s.name),
      h('div', { class: 'chips', style: 'margin-top:6px' }, ...s.rw.map(u => h('span', { class: 'chip ok' }, u + ': lesen + schreiben')), ...s.ro.map(u => h('span', { class: 'chip' }, u + ': nur lesen')))),
      h('button', { class: 'btn grey sm', onclick: () => shareDialog(s) }, 'Ändern'),
      h('button', { class: 'btn grey sm', 'aria-label': s.name + ' entfernen', onclick: async () => { if (await confirmBox('Freigabe entfernen?', '„' + s.name + '“ ist danach im Netzwerk nicht mehr sichtbar. Die Dateien bleiben auf dem NAS liegen.', 'Entfernen')) act('/api/nas/shares/delete', { name: s.name }, 'Freigabe entfernt.'); } }, icon('x'))));
    return h('div', { class: 'plate' }, h('div', { class: 'pt' }, '4. Freigaben (Ordner im Netzwerk)', h('span', { class: 'r' }, h('button', { class: 'btn blue sm', disabled: !ready, onclick: () => shareDialog(null) }, icon('plus'), 'Neue Freigabe'))),
      rows.length ? h('div', null, ...rows) : h('div', { class: 'hint' }, ready ? 'Noch keine Freigaben. Eine Freigabe ist ein Ordner, den du ausgewählten Benutzern im Netzwerk zeigst.' : 'Dafür brauchst du erst den Speicher und mindestens einen NAS-Benutzer.'),
      h('div', { class: 'hint', style: 'margin-top:10px' }, 'Sicherheit: Das NAS ist nur in deinem Heimnetz erreichbar (nicht aus dem Internet), nur mit Benutzername und Passwort, die Verbindung wird verschlüsselt, wenn dein Gerät das kann. Leite den Port 445 niemals im Router weiter.'));
  }
  function shareDialog(s) {
    const name = h('input', { type: 'text', autocomplete: 'off', autocapitalize: 'none', spellcheck: 'false', placeholder: 'zum Beispiel familie', value: s ? s.name : '', disabled: !!s });
    const sels = st.users.map(u => {
      const cur = s ? (s.rw.includes(u) ? 'rw' : s.ro.includes(u) ? 'ro' : '') : '';
      const sel = h('select', { 'aria-label': 'Zugriff für ' + u }, ...[['', 'kein Zugriff'], ['ro', 'nur lesen'], ['rw', 'lesen + schreiben']].map(([v, l]) => h('option', { value: v, selected: v === cur }, l)));
      return [u, sel];
    });
    const d = dialog(s ? 'Freigabe ändern' : 'Neue Freigabe', h('div', { class: 'stack' }, h('label', { class: 'field' }, h('span', null, 'Name des Ordners'), name, h('span', { class: 'hint', style: 'font-weight:400' }, 'Kleinbuchstaben, Ziffern, _ und -.')),
      h('div', { class: 'nm' }, 'Wer darf was?'), h('div', { class: 'whogrid' }, ...sels.flatMap(([u, sel]) => [h('span', null, u), sel]))),
      [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn blue', onclick: guardClick(async () => {
        const rw = sels.filter(([, x]) => x.value === 'rw').map(([u]) => u), ro = sels.filter(([, x]) => x.value === 'ro').map(([u]) => u);
        if (await act('/api/nas/shares/save', { name: name.value.trim(), rw, ro }, 'Gespeichert.')) d.close();
      }) }, 'Speichern')]);
    if (!s) name.focus();
  }

  function draw() {
    const smb = st.smb;
    body.replaceChildren(...[installPlate(), portsPlate(), poolPlate(), usersPlate(), sharesPlate(),
      st.pkgs.samba && st.pool ? h('div', { class: 'hint' }, 'Samba (Netzwerk-Freigabe): ' + (smb === 'active' ? 'läuft' : 'läuft nicht (' + (smb || 'unbekannt') + ')')) : null].filter(Boolean));
  }
  async function load() {
    if (busy) return; busy = true;
    try { st = await api('/api/nas'); draw(); } catch (e) { body.replaceChildren(h('div', { class: 'notice bad' }, e.message)); }
    busy = false;
  }
  load();
  return { poll: () => { if (!anyDialogOpen() && !working) load(); }, interval: 6000 };
}


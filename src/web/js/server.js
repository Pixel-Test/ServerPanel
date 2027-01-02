/* Datei: web/js/server.js – Oberfläche, Seite Server: Updates, Einstellungen sichern, Telegram, Selbst-Update, Entfernen. */
/* ===================== Seite: Server ===================== */
function ViewServer(root) {
  const updBox = h('div', { class: 'stack' }), setBox = h('div', { class: 'stack' }), fanBox = h('div', { class: 'stack' }), verBox = h('div', { class: 'stack' });
  const gamesBox = h('div', { class: 'stack' }), kv = h('dl', { class: 'kv' }), hddBox = h('div', { class: 'stack' }), tgBox = h('div', { class: 'stack' }), verlauf = verlaufView();
  const langBox = h('div', { class: 'stack' });
  const srvOpen = {};                                           // nur in dieser Ansicht gemerkt: nach Neu laden oder erneutem Aufrufen ist alles zugeklappt
  const fold = (key, title, id, ...body) => {                                   // ein Bereich, der sich auf- und zuklappen lässt und zugeklappt eine Kurzinfo zeigt
    const sumEl = h('span', { class: 'fsum' }, '');
    const det = h('details', { class: 'plate s12 sfold', id, open: !!srvOpen[key] }, h('summary', null, h('span', { class: 'pt' }, title), sumEl), h('div', { class: 'foldbody' }, ...body));
    det.addEventListener('toggle', () => { srvOpen[key] = det.open; });
    return { el: det, sum: sumEl };
  };
  const F = { lang: fold('lang', 'Sprache / Language', 'p-lang', langBox), fan: fold('fan', 'Lüftersteuerung', 'p-fan', fanBox), hdd: fold('hdd', 'Festplatten schlafen legen', 'p-hdd', hddBox),
    games: fold('games', 'Menü und Spiele-Server', 'p-games', gamesBox), ver: fold('ver', 'Neue ServerPanel-Version', 'p-ver', verBox), upd: fold('upd', 'Updates', 'p-upd', updBox), set: fold('set', 'Einstellungen sichern', 'p-set', setBox), tg: fold('tg', 'Meldungen aufs Handy (Telegram)', 'p-tg', tgBox), log: fold('log', 'Aktivitäten', 'p-log', verlauf.el) };
  F.log.el.addEventListener('toggle', () => { if (F.log.el.open) verlauf.load(); });
  const sum = (k, t) => { F[k].sum.textContent = t; };
  sum('set', 'Komplett-Sicherung mit Passwort');
  (function drawLang() {
    const names = { de: 'Deutsch', en: 'English' };
    const show = () => { F.lang.sum.textContent = names[I18N.lang]; F.lang.sum.setAttribute('data-notr', ''); };
    show();
    langBox.replaceChildren(h('div', { class: 'hint' }, 'Die Sprache der Oberfläche und der Telegram-Meldungen. Sie wirkt sofort und wird auf dem Server gespeichert.'),
      langSwitch(async l => {
        try { await api('/api/sprache', { lang: l }); I18N.server = l; await setLang(l, true); show(); toast(l === 'en' ? 'Language saved.' : 'Sprache gespeichert.', 'ok'); } catch (e) { fail(e); }
      }));
  })();
  (function drawGames() {
    const names = [['nas', 'NAS'], ['files', 'Dateien'], ['network', 'Netzwerk']];
    const hid = () => S.me.hide || [];
    sum('games', S.me.games ? 'Spiele-Server an' : 'Spiele-Server aus');
    gamesBox.replaceChildren(
      h('div', { class: 'row' }, rocker(!!S.me.games, async on => { await api('/api/games/set', { enabled: on }); S.me.games = on; refreshNav(); sum('games', on ? 'Spiele-Server an' : 'Spiele-Server aus'); toast(on ? 'Der Menüpunkt „Spiele“ ist jetzt da.' : 'Spiele-Server sind ausgeschaltet.', 'ok'); }, 'Spiele-Server'),
        h('span', null, h('b', null, 'Spiele-Server (Minecraft)'), h('div', { class: 'hint' }, 'Schaltet den Menüpunkt „Spiele“ ein. Server laufen immer geschützt: ohne Administrator-Rechte und abgeschottet. Ausschalten geht nur, wenn kein Spiele-Server läuft.'))),
      h('div', { class: 'row', style: 'margin-top:10px' }, rocker(!!S.me.web, async on => { await api('/api/web/set', { enabled: on }); S.me.web = on; refreshNav(); toast(on ? 'Der Menüpunkt „Webseiten“ ist jetzt da.' : 'Webseiten sind ausgeschaltet und nicht mehr erreichbar.', 'ok'); }, 'Webseiten'),
        h('span', null, h('b', null, 'Webseiten veröffentlichen'), h('div', { class: 'hint' }, 'Schaltet den Menüpunkt „Webseiten“ ein: eigene Seiten mit nginx, geschützt und auf Wunsch mit HTTPS. Ausschalten nimmt alle Seiten vom Netz, die Dateien bleiben.'))),
      h('div', { class: 'pt', style: 'margin-top:8px' }, 'Menüpunkte anzeigen'),
      ...names.map(([k, t]) => h('div', { class: 'row' }, rocker(!hid().includes(k), async on => { const nx = on ? hid().filter(x => x !== k) : [...hid(), k]; await api('/api/menu/set', { hide: nx }); S.me.hide = nx; refreshNav(); }, t + ' im Menü'), h('span', null, t))),
      h('div', { class: 'hint' }, 'Ausgeblendete Seiten bleiben erhalten, nur der Menüpunkt verschwindet.'));
  })();
  root.append(head('Server', 'Angaben zu deinem Server, Neustart und Herunterfahren, Kühlung und Strom, Updates, Meldungen aufs Handy (Telegram) und die Aktivitäten im ServerPanel. Tippe auf einen Bereich, um ihn zu öffnen.'),
    h('div', { class: 'grid' },
      h('div', { class: 'plate s6' }, h('div', { class: 'pt' }, 'Dieser Server'), kv),
      h('div', { class: 'plate s6' }, h('div', { class: 'pt' }, 'Ein- und ausschalten'), h('p', { class: 'hint', style: 'margin-bottom:14px' }, 'Nach einem Neustart ist der Server etwa eine Minute nicht erreichbar. Beim Herunterfahren musst du ihn von Hand wieder einschalten.'),
        h('div', { class: 'row wrap' }, h('button', { class: 'btn stop', onclick: async () => { if (await confirmBox('Server neu starten?', 'Alle Programme werden beendet und der Server startet neu.', 'Neu starten')) try { const r = await api('/api/system/power', { action: 'reboot' }); toast(r.note || 'Der Server startet neu …'); } catch (e) { fail(e); } } }, icon('power'), 'Neu starten'),
          h('button', { class: 'btn stop', onclick: async () => { if (await confirmBox('Server herunterfahren?', 'Der Server schaltet sich aus. Du musst ihn danach von Hand wieder einschalten.', 'Herunterfahren')) try { const r = await api('/api/system/power', { action: 'poweroff' }); toast(r.note || 'Der Server fährt herunter …'); } catch (e) { fail(e); } } }, 'Herunterfahren')),
        h('div', { class: 'sp' }), h('button', { class: 'btn grey', onclick: logout }, icon('out'), 'Abmelden'),
        h('div', { class: 'row', style: 'margin-top:14px' }, rocker(true, async on => { await api('/api/ping/set', { on }); toast(on ? 'Der Ping ins Internet wird gemessen.' : 'Der Ping ins Internet ist aus.', 'ok'); }, 'Internet-Ping messen'), h('span', null, h('span', { class: 'nm' }, 'Internet-Ping messen'), h('span', { class: 'hint' }, ' Alle 10 Sekunden ein kleines Paket an 1.1.1.1 und 8.8.8.8, damit du auf der Startseite siehst, wie gut die Verbindung ist.')))),
      h('div', { class: 's12 grp' }, 'Kühlung und Strom'), F.fan.el, F.hdd.el,
      h('div', { class: 's12 grp' }, 'Wartung'), F.lang.el, F.games.el, F.ver.el, F.upd.el, F.set.el,
      h('div', { class: 's12 grp' }, 'Meldungen und Protokoll'), F.tg.el, F.log.el));
  async function tryCmd(c) {
    const pre = h('pre', { class: 'logbox well', style: 'max-height:320px;white-space:pre-wrap' }, 'Läuft …');
    const dd = dialog('/' + c.name + ' ausprobieren', h('div', { class: 'stack' }, h('div', { class: 'hint' }, 'Der Befehl wird jetzt wirklich auf dem Server ausgeführt:'), h('code', { class: 'cmdcode' }, c.cmd), pre), [h('button', { class: 'btn grey', onclick: () => dd.close() }, 'Schließen')]);
    try { const r = await api('/api/notify/commands/run', { name: c.name }); pre.textContent = r.text; } catch (e) { pre.textContent = e.message; }
  }
  async function openCmd(c) {
    const isNew = !c, v = c ? Object.assign({}, c) : { name: '', desc: '', cmd: '', confirm: true };
    const d0 = await api('/api/notify'); const list = d0.commands;
    const name = h('input', { type: 'text', maxlength: 32, value: v.name, placeholder: 'neustart_nginx', 'aria-label': 'Name des Befehls', oninput: e => { v.name = e.target.value; }, style: 'padding-left:26px' });
    const desc = h('input', { type: 'text', maxlength: 60, value: v.desc, placeholder: 'Webserver neu starten', 'aria-label': 'Beschreibung', oninput: e => { v.desc = e.target.value; } });
    const cmd = h('textarea', { rows: 3, maxlength: 500, 'aria-label': 'Befehl', placeholder: 'systemctl restart nginx', style: 'font-family:var(--mono,monospace)', oninput: e => { v.cmd = e.target.value; } }, v.cmd);
    const ck = h('input', { type: 'checkbox', checked: v.confirm !== false, onchange: e => { v.confirm = e.target.checked; } });
    const fill = (n, ds, cm) => { name.value = v.name = n; desc.value = v.desc = ds; cmd.value = v.cmd = cm; };
    const ex = isNew ? h('div', null, h('div', { class: 'hint', style: 'margin-bottom:6px' }, 'Vorlagen zum Anklicken:'), h('div', { class: 'chips' },
      ...[['Dienst neu starten', 'neustart_nginx', 'Webserver neu starten', 'systemctl restart nginx'], ['Server neu starten', 'neustart', 'Ganzen Server neu starten', 'systemctl reboot'], ['Updates installieren', 'updates', 'Debian-Updates installieren', 'apt-get update && apt-get -y upgrade']].map(([t, n, ds, cm]) => h('button', { class: 'chip info pbtn', type: 'button', onclick: () => fill(n, ds, cm) }, t)))) : null;
    const body = h('div', { class: 'stack' }, ex, h('label', { class: 'field' }, h('span', null, 'Name im Chat'), h('div', { style: 'position:relative' }, h('span', { style: 'position:absolute;left:11px;top:50%;transform:translateY(-50%);color:var(--ink3)' }, '/'), name), h('span', { class: 'hint' }, 'Kleinbuchstaben, Ziffern und _')),
      h('label', { class: 'field' }, h('span', null, 'Beschreibung (erscheint in /hilfe)'), desc), h('label', { class: 'field' }, h('span', null, 'Befehl auf dem Server'), cmd, h('span', { class: 'hint' }, 'Aus Sicherheitsgründen nur diese Programme, ohne Sonderzeichen: systemctl, service, journalctl, df, free, uptime, reboot, shutdown, apt, apt-get, ping. Mit && lassen sich bis zu 3 verbinden.')),
      h('label', { class: 'ck' }, ck, h('span', null, 'Vorher nachfragen (empfohlen): Der Bot zeigt den Befehl und wartet auf „/ja“.')));
    const save = async items => { try { await api('/api/notify/commands', { enabled: d0.cmds_enabled, items }); dlg.close(); toast('Gespeichert.', 'ok'); loadTg(); } catch (e) { fail(e); } };
    const del = isNew ? null : h('button', { class: 'btn stop', style: 'margin-right:auto', onclick: async () => { if (await confirmBox('„/' + c.name + '“ entfernen?', 'Der Befehl steht dann im Bot nicht mehr zur Verfügung.', 'Entfernen')) save(list.filter(x => x.name !== c.name)); } }, 'Entfernen');
    const dlg = dialog(isNew ? 'Neuen Befehl anlegen' : 'Befehl bearbeiten', body, [del, h('button', { class: 'btn grey', onclick: () => dlg.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: () => { const it = { name: v.name, desc: v.desc, cmd: v.cmd, confirm: v.confirm !== false }; save(isNew ? list.concat([it]) : list.map(x => x.name === c.name ? it : x)); } }, 'Speichern')]);
    name.focus();
  }
  const guard = fn => async ev => { const b = ev.currentTarget; if (b.disabled) return; b.disabled = true; try { await fn(); } finally { b.disabled = false; } };   // Knopf sperren, solange die Anfrage läuft
  async function loadTg() {
    try {
      const d = await api('/api/notify'); const rows = [];
      const num = (n, t) => h('li', null, h('b', null, n + '. '), t);
      if (!d.configured) {
        const inp = h('input', { type: 'text', placeholder: '123456789:ABCdef…', 'aria-label': 'Schlüssel des Bots', autocomplete: 'off', spellcheck: 'false' });
        rows.push(h('p', { class: 'hint' }, 'Das ServerPanel schreibt dir bei Telegram, wenn etwas ausfällt: eine Überwachungskarte geht offline, ein Backup scheitert oder eine Festplatte ist fast voll. Der Server braucht dafür Internet. So richtest du es ein (etwa zwei Minuten):'),
          h('ol', { class: 'steps' }, num(1, 'Öffne in Telegram den Kontakt „BotFather“ (@BotFather) und schreibe ihm /newbot.'), num(2, 'Gib deinem Bot einen Namen, zum Beispiel „Mein Server“. Der BotFather antwortet mit einem langen Schlüssel.'), num(3, 'Kopiere den Schlüssel und füge ihn hier ein:')),
          h('div', { class: 'row wrap' }, h('div', { class: 'grow', style: 'min-width:240px' }, inp), h('button', { class: 'btn blue', onclick: guard(async () => { try { await api('/api/notify/token', { token: inp.value.trim() }); toast('Bot verbunden.', 'ok'); await loadTg(); } catch (e) { fail(e); } }) }, 'Weiter')));
      } else if (!d.chat_ok) {
        rows.push(h('div', { class: 'notice ok' }, h('b', null, 'Bot @' + d.bot_name + ' ist verbunden. ')), h('ol', { class: 'steps' }, num(4, 'Öffne deinen Bot in Telegram (https://t.me/' + d.bot_name + ') und drücke „Start“ oder schreibe „Hallo“.'), num(5, 'Drücke danach hier auf „Empfänger suchen“.')),
          h('div', { class: 'row wrap' }, h('button', { class: 'btn blue', onclick: guard(async () => { try { const r = await api('/api/notify/find', {}); toast('Verbunden mit ' + r.chat_name + '.', 'ok'); await loadTg(); } catch (e) { fail(e); } }) }, 'Empfänger suchen'), h('button', { class: 'btn grey', onclick: async () => { if (await confirmBox('Verbindung entfernen?', 'Der Schlüssel wird vom Server gelöscht.', 'Entfernen')) { await api('/api/notify/forget', {}); loadTg(); } } }, 'Abbrechen und Schlüssel löschen')));
      } else {
        const groups = [['Überwachung und Backup', [['watch', 'Eine Überwachungskarte geht offline oder kommt zurück'], ['backup_fail', 'Ein Backup ist fehlgeschlagen'], ['backup_ok', 'Ein Backup war erfolgreich'], ['restore', 'Eine Wiederherstellung ist fertig oder gescheitert']]],
          ['Server', [['disk', 'Eine Festplatte ist fast voll'], ['disk_health', 'Eine Festplatte wird schlechter oder geht kaputt'], ['service_fail', 'Ein Dienst ist gestört'], ['temp', 'Der Server wird zu heiß'], ['fan', 'Ein Lüfter steht still oder dreht zu langsam'], ['updates', 'Es gibt Updates (vor allem Sicherheitsupdates)'], ['net', 'Das Netzwerkkabel ist ab oder die Verbindung ist weg'], ['game', 'Ein Spielserver ist abgestürzt oder eine Sicherung ist fehlgeschlagen'], ['game_join', 'Jemand tritt einem Spielserver bei']]],
          ['Sicherheit', [['login_fail', 'Mehrere falsche Anmeldungen am ServerPanel'], ['login_ok', 'Jemand meldet sich am ServerPanel an']]]];
        const save = async (patch) => { try { await api('/api/notify/save', Object.assign({ enabled: d.enabled, events: d.events, disk_pct: d.disk_pct, temp_c: d.temp_c }, patch)); } catch (e) { fail(e); loadTg(); } };
        const sel = (label, key, vals, unit) => h('label', { class: 'field', style: 'max-width:300px' }, h('span', null, label), h('select', { 'aria-label': label, onchange: async e => { d[key] = +e.target.value; await save({ [key]: d[key] }); toast('Gespeichert.', 'ok'); } }, ...vals.map(v => h('option', { value: v, selected: d[key] === v }, v + ' ' + unit))));
        rows.push(h('div', { class: 'row wrap' }, lamp(d.enabled ? 'ok' : 'off'), h('div', { class: 'grow' }, h('div', { class: 'nm' }, 'Verbunden mit ' + d.chat_name), h('div', { class: 'hint' }, 'über den Bot @' + d.bot_name)),
          h('button', { class: 'btn blue sm', onclick: guard(async () => { try { await api('/api/notify/test', {}); toast('Testnachricht ist unterwegs.', 'ok'); } catch (e) { fail(e); } }) }, 'Testnachricht senden')),
          h('div', { class: 'row' }, rocker(d.enabled, async on => { d.enabled = on; await save({ enabled: on }); loadTg(); }, 'Meldungen senden'), h('span', { class: 'nm' }, 'Meldungen senden')),
          h('div', { class: 'hint' }, 'Wann soll ich dir schreiben? Wähle genau die Meldungen, die du haben möchtest.'),
          h('div', { class: 'tggroups' }, ...groups.map(([gt, list]) => h('div', { class: 'stack', style: 'gap:8px' }, h('div', { class: 'nm' }, gt), ...list.map(([k, t]) => h('label', { class: 'ck' }, h('input', { type: 'checkbox', checked: !!d.events[k], onchange: async e => { d.events[k] = e.target.checked; await save({ events: d.events }); } }), h('span', null, t)))))),
          h('div', { class: 'grid2', style: 'grid-template-columns:1fr 1fr' }, sel('Festplatte melden ab', 'disk_pct', [80, 85, 90, 92, 95, 98], '% voll'), sel('Temperatur melden ab', 'temp_c', [65, 70, 75, 80, 85, 90], '°C')),
          h('div', { class: 'hint' }, 'Ob eine einzelne Überwachungskarte schreiben darf, stellst du in der Karte selbst ein (Stift auf der Startseite).'),
          h('div', { class: 'cmdsec' }, h('div', { class: 'nm', style: 'font-size:17px' }, 'Eigene Befehle für den Bot'),
            h('p', { class: 'hint' }, 'Lege Befehle an, die du per Telegram auslösen kannst, zum Beispiel „/neustart_nginx“. Immer dabei: /status (Zustand des Servers), /backup (Backup starten) und /hilfe.'),
            h('div', { class: 'notice warn' }, h('b', null, 'Wichtig: '), 'Befehle laufen auf dem Server mit Administrator-Rechten. Wer deinen Telegram-Zugang übernimmt, könnte sie auslösen. Schalte in Telegram deshalb unter „Einstellungen → Datenschutz und Sicherheit“ die Zwei-Schritt-Bestätigung ein. Nur dein verbundener Chat wird gehört, alles andere wird ignoriert.'),
            h('div', { class: 'row' }, rocker(d.cmds_enabled, async on => { await api('/api/notify/commands', { enabled: on, items: d.commands }); d.cmds_enabled = on; toast(on ? 'Befehle per Telegram sind erlaubt.' : 'Befehle per Telegram sind gesperrt.', 'ok'); }, 'Befehle per Telegram erlauben'), h('span', { class: 'nm' }, 'Befehle per Telegram erlauben')),
            h('div', { class: 'stack', style: 'gap:8px' }, ...(d.commands.length ? d.commands.map(c => h('div', { class: 'li cmdrow' }, h('div', { class: 'grow', style: 'min-width:0' }, h('div', { class: 'nm' }, '/' + c.name, c.confirm ? h('span', { class: 'chip', style: 'margin-left:8px' }, 'fragt vorher nach') : null), h('div', { class: 'hint' }, c.desc), h('code', { class: 'cmdcode' }, c.cmd)),
              h('div', { class: 'wtools' }, h('button', { class: 'btn grey sm', type: 'button', onclick: () => tryCmd(c) }, 'Ausprobieren'), h('button', { class: 'btn grey sm ib', type: 'button', 'aria-label': 'Bearbeiten: /' + c.name, title: 'Bearbeiten', onclick: () => openCmd(c) }, icon('edit'))))) : [h('div', { class: 'hint' }, 'Noch keine eigenen Befehle.')])),
            h('div', null, h('button', { class: 'btn blue sm', onclick: () => openCmd(null) }, icon('plus'), 'Befehl hinzufügen'))),
          h('div', null, h('button', { class: 'btn grey sm', onclick: async () => { if (await confirmBox('Telegram trennen?', 'Der Schlüssel wird gelöscht. Du bekommst dann keine Meldungen mehr.', 'Trennen')) { await api('/api/notify/forget', {}); toast('Getrennt.', 'ok'); loadTg(); } } }, 'Verbindung entfernen')));
      }
      tgBox.replaceChildren(...rows);
      sum('tg', !d.configured ? 'nicht eingerichtet' : !d.chat_ok ? 'fast fertig: Empfänger suchen' : d.enabled ? 'Verbunden mit ' + d.chat_name + ' · ' + Object.values(d.events).filter(Boolean).length + ' Meldungen an' : 'Meldungen aus');
    } catch (e) { fail(e); }
  }
  async function loadHdd() {
    try {
      const d = await api('/api/disks/power');
      const rows = [];
      if (!d.hdparm) rows.push(h('div', { class: 'notice warn' }, h('b', null, 'Dafür fehlt ein kleines Programm. '), 'Tippe einmal auf dem Server ein:  sudo apt install hdparm'));
      if (!d.disks.length) rows.push(h('p', { class: 'hint' }, 'Es wurde keine drehende Festplatte (HDD) gefunden. SSDs brauchen das nicht.'));
      else rows.push(h('p', { class: 'hint', style: 'margin-bottom:10px' }, 'Drehende Festplatten halten länger und brauchen weniger Strom, wenn sie nicht ständig laufen. Hier stellst du ein, nach wie vielen Minuten ohne Zugriff sie schlafen gehen. „Smart“ schaut selbst nach: Greift gerade nichts auf die Festplatte zu und läuft kein Backup, schläft die Backup-Festplatte nach 2 Minuten, jede andere nach 10 Minuten. Sobald etwas zugreift, beginnt die Wartezeit von vorn.'));
      d.disks.forEach(k => {
        const sel = h('select', { style: 'width:220px;flex:none', 'aria-label': 'Schlafen nach ' + k.dev, onchange: async e => { try { await api('/api/disks/power', { dev: k.dev, minutes: +e.target.value }); toast('Gespeichert.', 'ok'); } catch (er) { fail(er); loadHdd(); } } },
          ...[[-1, 'Smart (empfohlen)'], [0, 'Nie schlafen legen'], [2, 'Nach 2 Minuten'], [5, 'Nach 5 Minuten'], [10, 'Nach 10 Minuten'], [20, 'Nach 20 Minuten'], [30, 'Nach 30 Minuten'], [60, 'Nach 1 Stunde']].map(([v, t]) => h('option', { value: v, selected: v === k.minutes }, t)));
        if (k.system) { rows.push(h('div', { class: 'li' }, lamp('ok'), h('div', { class: 'grow', style: 'min-width:0' }, h('div', { class: 'nm' }, '/dev/' + k.dev + (k.model ? '  ' + k.model : '')), h('div', { class: 'hint' }, fmtB(k.size) + ' · Das ist deine System-Platte, auf ihr läuft dein Linux. Sie schläft nie von selbst, sonst würde der Server hängen.'))), ); return; }
        rows.push(h('div', { class: 'li' }, lamp(k.state === 'schläft' ? 'info' : k.state === 'läuft' ? 'ok' : 'off'), h('div', { class: 'grow', style: 'min-width:0' }, h('div', { class: 'nm' }, '/dev/' + k.dev + (k.model ? '  ' + k.model : '')), h('div', { class: 'hint' }, fmtB(k.size) + ', ' + k.state)), sel,
          h('button', { class: 'btn grey sm', onclick: async () => { try { await api('/api/disks/power', { sleep_now: k.dev }); toast('Festplatte schläft jetzt.', 'ok'); setTimeout(loadHdd, 1500); } catch (er) { fail(er); } } }, 'Jetzt schlafen')));
      });
      rows.push(h('div', { class: 'row', style: 'margin-top:14px' }, rocker(!!d.sleep_after_backup, async on => { await api('/api/disks/power', { sleep_after_backup: on }); }, 'Backup-Festplatte nach dem Backup schlafen legen'), h('span', { class: 'nm' }, 'Backup-Festplatte nach dem Backup schlafen legen')));
      hddBox.replaceChildren(...rows);
      const hd = d.disks.filter(k => !k.system), hs = hd.filter(k => k.state === 'schläft').length;
      sum('hdd', !hd.length ? 'keine drehende Platte' : hd.length + (hd.length === 1 ? ' Platte' : ' Platten') + ' · ' + (hs ? hs + ' schlafen' : 'alle laufen'));
    } catch (e) { fail(e); }
  }
  function drawSet() {
    const file = h('input', { type: 'file', accept: '.spbak,.json,application/json', hidden: true, 'aria-label': 'Sicherungsdatei auswählen' });
    const save = (name, obj) => { const a = h('a', { href: URL.createObjectURL(new Blob([JSON.stringify(obj)], { type: 'application/json' })), download: name }); document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000); };
    const pwDialog = (title, intro, twice, okLabel) => new Promise(resolve => {
      const a = h('input', { type: 'password', autocomplete: 'new-password', 'aria-label': 'Passwort' }), b = twice ? h('input', { type: 'password', autocomplete: 'new-password', 'aria-label': 'Passwort wiederholen' }) : null;
      const err = h('div', { class: 'notice bad', hidden: true });
      const dd = dialog(title, h('div', { class: 'stack' }, h('div', { class: 'hint' }, intro), h('label', { class: 'field' }, h('span', null, 'Passwort'), a), b ? h('label', { class: 'field' }, h('span', null, 'Passwort noch einmal'), b) : null, err),
        [h('button', { class: 'btn grey', onclick: () => { dd.close(); resolve(null); } }, 'Abbrechen'), h('button', { class: 'btn go', onclick: () => {
          if (a.value.length < 8) { err.textContent = 'Mindestens 8 Zeichen.'; err.hidden = false; return; }
          if (b && a.value !== b.value) { err.textContent = 'Die beiden Passwörter sind nicht gleich.'; err.hidden = false; return; }
          dd.close(); resolve(a.value); } }, okLabel)]);
      a.focus();
    });
    file.addEventListener('change', async () => {
      const f = file.files && file.files[0]; file.value = '';
      if (!f) return;
      let data;
      try { if (f.size > 90000000) throw new Error('zu groß'); data = JSON.parse(await f.text()); } catch (e) { toast('Das ist keine gültige Sicherungsdatei.', 'bad'); return; }
      if (data && data.serverpanel_backup_enc) {
        const pw = await pwDialog('Komplett-Sicherung einspielen', 'Gib das Passwort ein, mit dem du die Sicherung erstellt hast' + (data.host ? ' (von „' + data.host + '“' + (data.created ? ', ' + fmtShort(data.created) : '') + ')' : '') + '.', false, 'Weiter');
        if (!pw) return;
        if (!await confirmBox('Alles ersetzen?', 'Alle Einstellungen, der Telegram-Zugang, der Backup-Plan, das Gelernte und alles andere aus der Sicherung ersetzen die jetzigen. Danach startet das ServerPanel neu, und du musst dich neu anmelden.', 'Einspielen', 'blue')) return;
        try {
          const r = await api('/api/settings/full/import', { data, password: pw });
          const dd = dialog('Sicherung eingespielt', h('div', { class: 'stack' }, h('div', { class: 'notice ok' }, h('b', null, r.files.length + ' Dateien eingespielt. '), 'Das ServerPanel startet jetzt neu. Die Seite lädt in wenigen Sekunden neu, danach meldest du dich wieder an.'),
            r.meta && r.meta.driver ? h('div', { class: 'notice warn' }, h('b', null, 'Lüfter-Treiber: '), 'Auf dem alten Server war ein Zusatz-Treiber für die Lüfter installiert. Installiere ihn unter Server → Lüftersteuerung noch einmal, wenn dort „Treiber besorgen“ erscheint.') : null,
            h('div', { class: 'hint' }, 'Nicht gesichert und deshalb neu einzurichten: Linux-Benutzer samt Passwörtern, Passwörter der NAS-Benutzer und installierte Programme.')), [h('button', { class: 'btn blue', onclick: () => location.reload() }, 'Jetzt neu laden')]);
          setTimeout(() => location.reload(), 9000);
        } catch (e) { fail(e); }
        return;
      }
      if (!data || !data.serverpanel_settings) { toast('Das ist keine Datei des ServerPanels.', 'bad'); return; }
      if (!await confirmBox('Einstellungen einspielen?', 'Die Einstellungen aus „' + f.name + '“ ersetzen die jetzigen. Backup-Platte, NAS, Telegram-Zugang und Telegram-Befehle bleiben, wie sie sind.', 'Einspielen', 'blue')) return;
      try {
        const r = await api('/api/settings/import', { data });
        const bad = r.parts.filter(p => !p.ok);
        dialog('Einstellungen eingespielt', h('div', { class: 'stack' }, ...r.parts.map(p => h('div', { class: 'row' }, h('span', { class: 'chip ' + (p.ok ? 'ok' : 'bad') }, p.ok ? 'ok' : 'übersprungen'), h('span', { class: 'grow' }, p.name), p.msg ? h('span', { class: 'hint' }, p.msg) : null)), bad.length ? h('div', { class: 'hint' }, 'Übersprungene Teile bleiben, wie sie waren.') : null), [h('button', { class: 'btn blue', onclick: () => location.reload() }, 'Fertig')]);
      } catch (e) { fail(e); }
    });
    setBox.replaceChildren(
      h('p', { class: 'hint' }, 'Die Komplett-Sicherung speichert alles, was das ServerPanel selbst weiß: alle Einstellungen, Telegram-Zugang und -Befehle, Backup-Plan, NAS-Einstellungen, Überwachungskarten, Lüftersteuerung samt allem Gelernten, den Stromverbrauch und den Platten-Verlauf und das Sicherheitszertifikat. Nach einer Neuinstallation spielst du sie ein, und alles ist wieder da, ohne etwas neu einzurichten.'),
      h('p', { class: 'hint' }, 'Weil darin Schlüssel und Zugänge stecken, wird die Datei mit einem Passwort verschlüsselt. Ohne das Passwort kann niemand sie lesen, und du auch nicht: Merke es dir gut. Nicht gesichert werden Linux-Benutzer mit ihren Passwörtern, die Passwörter der NAS-Benutzer, die Daten auf den Platten und installierte Programme.'),
      h('div', { class: 'row wrap' }, h('button', { class: 'btn blue', onclick: guardClick(async () => {
        const pw = await pwDialog('Komplett-Sicherung erstellen', 'Wähle ein Passwort für die Datei (mindestens 8 Zeichen). Du brauchst es beim Einspielen.', true, 'Sicherung erstellen');
        if (!pw) return;
        try { const d = await api('/api/settings/full/export', { password: pw }); save('serverpanel-sicherung-' + new Date().toISOString().slice(0, 10) + '.spbak', d); toast('Die Sicherung wurde gespeichert. Bewahre sie und das Passwort an einem sicheren Ort auf.', 'ok'); } catch (e) { fail(e); }
      }) }, 'Komplett-Sicherung herunterladen'),
        h('button', { class: 'btn grey', onclick: () => file.click() }, 'Sicherung einspielen …'), file),
      h('details', { class: 'adv' }, h('summary', null, 'Nur die Einstellungen, ohne Geheimnisse'), h('div', { class: 'advb stack' }, h('div', { class: 'hint' }, 'Eine unverschlüsselte Datei mit den Einstellungen, aber ohne Passwörter, Telegram-Zugang und Befehle. Zum Weitergeben oder Vergleichen.'),
        h('div', null, h('button', { class: 'btn grey sm', onclick: guardClick(async () => { try { const d = await api('/api/settings/export'); save('serverpanel-einstellungen-' + new Date().toISOString().slice(0, 10) + '.json', d); toast('Die Datei wurde gespeichert.', 'ok'); } catch (e) { fail(e); } }) }, 'Nur Einstellungen herunterladen')))));
  }
  let fcSig = '', fcSel = null, fcMode = 'leise', fcLive = null, fcRpm = {}, fcPct = {}, fcZones = {}, fcProbe = {}, fcAuto = true, fcCalBox = null, fcDrvLog = null, fcIdleOpen = false;
  const FC_MODES = [['leise', 'Mega leise', 'Der Lüfter bleibt so lange auf dem niedrigsten sicheren Wert, bis es wirklich warm wird, und ignoriert kurze Spitzen. Er lernt, wie warm dein Server normalerweise ist und wie lange Last bei dir dauert.'],
    ['normal', 'Ausgewogen', 'Ein guter Mittelweg zwischen leise und kühl.'], ['kuehl', 'Kühl', 'Kühlt kräftig vor. Der Server bleibt kühler, ist dafür aber lauter.']];
  async function fcSave(on) {
    const r = await api('/api/fanctl/set', { on, mode: fcMode, channels: [...fcSel], zones: fcZones, autocal: fcAuto });
    fcSig = ''; await loadFan(); return r;
  }
  function drawFan(u, keep) {
    fcRpm = {}; fcPct = {}; fcProbe = {}; fcAuto = u.autocal !== false; fcLive = h('div', { class: 'hint' }); fcCalBox = h('div', { class: 'stack' });
    if (!u.supported) {
      const dv = u.driver || {}, dg = u.diag || {}, k = [];
      k.push(h('div', { class: 'notice' }, h('b', null, 'Noch nicht möglich. '), dg.text || 'Dein Mainboard erlaubt keine Lüftersteuerung über Linux. Die Lüfter regelt weiter das Mainboard, das kannst du im BIOS einstellen.'));
      if (dg.code === 'readonly_nct' || dv.running || dv.err || dv.ok) {
        k.push(h('p', { class: 'hint' }, 'Das ServerPanel kann den passenden Treiber selbst besorgen (das Projekt „nct6687d“ auf GitHub). Es installiert die Bau-Programme, lädt den Treiber, baut und testet ihn. Klappt etwas nicht, wird der alte Treiber wieder geladen und es bleibt nichts verändert. Das dauert einige Minuten, der Server braucht Internet.'));
        if (dv.secure_boot) k.push(h('div', { class: 'notice warn' }, h('b', null, 'Secure Boot ist an. '), 'Dann lädt Linux keine selbst gebauten Treiber. Schalte Secure Boot im BIOS aus oder stelle die Lüfter im BIOS ein.'));
        if (dv.running) k.push(h('div', { class: 'notice info' }, h('b', null, 'Läuft … '), dv.step || ''));
        else {
          if (dv.err) k.push(h('div', { class: 'notice bad' }, h('b', null, 'Das hat nicht geklappt. '), dv.err));
          k.push(h('div', { class: 'row wrap' }, h('button', { class: 'btn blue', disabled: !!dv.secure_boot, onclick: guardClick(async () => {
            if (!await confirmBox('Treiber von GitHub holen?', 'Das ServerPanel lädt jetzt Programmcode aus dem Internet (GitHub: Fred78290/nct6687d), baut daraus einen Treiber und lädt ihn in dein Linux. Das ist fremder Code und läuft mit Administrator-Rechten. Mach das nur, wenn du ihm vertraust. Währenddessen sind die Lüfter-Anzeigen kurz weg. Mach vorher am besten ein Backup.', 'Treiber holen', 'blue')) return;
            try { await api('/api/fanctl/driver', { action: 'install' }); toast('Der Treiber wird besorgt …', 'ok'); fcSig = ''; setTimeout(loadFan, 500); } catch (e) { fail(e); } }) }, 'Treiber besorgen und installieren')));
        }
        fcDrvLog = h('pre', { class: 'logbox well', style: 'max-height:160px;white-space:pre-wrap', hidden: !(dv.running || dv.err || dv.ok) }, (dv.log || []).join('\n'));
        k.push(fcDrvLog);
      } else k.push(h('div', { class: 'hint' }, 'Ohne Treiber hilft nur das BIOS: Starte den Server neu, drücke beim Einschalten mehrmals Entf, suche dort „Smart Fan“, „Q-Fan“ oder „Hardware Monitor“ und wähle für die Lüfter einen leisen Modus.'));
      fanBox.replaceChildren(...k); return;
    }
    fcMode = u.mode;
    if (!keep || !fcSel) {
      fcZones = {}; u.channels.forEach(c => { if (c.zone_set && c.zone_set !== 'auto') fcZones[c.id] = c.zone_set; });
      fcSel = new Set(u.channels.filter(c => c.selected).map(c => c.id));
      if (!u.on && !fcSel.size) u.channels.filter(c => c.has_fan && c.rpm >= 60).forEach(c => fcSel.add(c.id));
    }
    const rows = [];
    rows.push(h('p', { class: 'hint' }, 'Regelt deine Lüfter nach der Temperatur: leise, wenn der Server kühl ist, kräftiger, wenn er arbeitet. Das ServerPanel lernt dabei, wie warm dein Server normalerweise wird und wie lange Lastspitzen dauern, damit der Lüfter nicht bei jeder kurzen Spitze aufdreht.'));
    if (u.err) rows.push(h('div', { class: 'notice warn' }, h('b', null, 'Hinweis: '), u.err));
    rows.push(h('div', { class: 'row' }, rocker(u.on, async on => {
      if (on) {
        if (!fcSel.size) { toast('Wähle unten mindestens einen Lüfter aus.', 'bad'); const c = new Error('Abgebrochen'); c.cancel = true; throw c; }
        if (!await confirmBox('Lüftersteuerung einschalten?', 'Das ServerPanel regelt dann die ausgewählten Lüfter. Ab 80 °C drehen sie immer voll auf, und bei jedem Problem übernimmt sofort wieder das Mainboard. Wähle keine Wasserpumpe aus.', 'Einschalten', 'blue')) { const c = new Error('Abgebrochen'); c.cancel = true; throw c; }
      }
      await fcSave(on); toast(on ? 'Die Lüftersteuerung ist an.' : 'Das Mainboard regelt wieder.', 'ok');
    }, 'Lüftersteuerung'), h('span', null, h('span', { class: 'nm' }, 'Lüftersteuerung'), h('span', { class: 'hint' }, ' Aus: das Mainboard regelt wie vorher.'))));
    rows.push(h('div', { class: 'grid3', style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;align-items:stretch;margin-bottom:6px' }, ...FC_MODES.map(([id, name, txt]) => h('button', { class: 'btn fcmode ' + (fcMode === id ? 'blue' : 'grey'), 'aria-pressed': String(fcMode === id), onclick: guardClick(async () => {
      fcMode = id; if (u.on) { try { await fcSave(true); toast('Modus: ' + name, 'ok'); } catch (e) { fail(e); } } else { drawFan(Object.assign({}, u, { mode: id }), true); }
    }) }, h('b', null, name), h('div', { class: 'fcmode-t' }, txt)))));
    rows.push(h('div', { class: 'nm' }, 'Welche Lüfter sollen geregelt werden?'));
    rows.push(h('div', { class: 'hint' }, 'Jeder Lüfter regelt nach seinem passenden Fühler: der Prozessor-Lüfter nach der Prozessor-Temperatur, die anderen nach Gehäuse, Platten und Mainboard. „Automatisch“ erkennt das am Namen des Anschlusses oder geht davon aus, dass Anschluss 1 der Prozessor-Lüfter ist. Stimmt das bei dir nicht, wähle den Fühler selbst aus.'));
    const chRow = c => {
      const sp = h('span', { class: 'big md', style: 'font-size:20px' }, c.rpm == null ? '–' : nf(c.rpm, 0) + ' U/min'); fcRpm[c.id] = sp;
      const cb = h('input', { type: 'checkbox', checked: fcSel.has(c.id), 'aria-label': c.label + ' regeln', onchange: async () => {
        if (cb.checked) fcSel.add(c.id); else fcSel.delete(c.id);
        if (u.on) { if (!fcSel.size) { fcSel.add(c.id); cb.checked = true; toast('Mindestens ein Lüfter muss ausgewählt bleiben. Zum Beenden schalte die Lüftersteuerung aus.', 'bad'); return; } try { await fcSave(true); } catch (e) { fail(e); } }
      } });
      const zn = { cpu: 'Prozessor', case: 'Gehäuse', both: 'Beides', pump: 'Pumpe' };
      const zs = h('select', { 'aria-label': 'Regelt nach: ' + c.label, title: 'Automatisch: ' + c.zone_why, style: 'width:auto;max-width:210px;padding:4px 8px;font-size:13px', onchange: async () => { if (zs.value === 'auto') delete fcZones[c.id]; else fcZones[c.id] = zs.value; if (u.on) { try { await fcSave(true); } catch (e) { fail(e); } } } },
        ...[['auto', 'Automatisch: ' + zn[c.zone]], ['cpu', 'Prozessor'], ['case', 'Gehäuse, Platten, Mainboard'], ['both', 'Beides (der höhere Wert)']].map(([v, t]) => h('option', { value: v, selected: (fcZones[c.id] || 'auto') === v }, t)));
      const pc = h('span', { class: 'hint', style: 'min-width:42px;text-align:right' }, c.pct != null ? c.pct + ' %' : ''); fcPct[c.id] = pc;
      const pbx = h('div', { class: 'hint', style: 'flex-basis:100%;margin-left:30px' }, c.probe || ''); fcProbe[c.id] = pbx;
      return h('label', { class: 'row wrap', style: 'cursor:pointer' }, cb, h('span', { class: 'grow nm' }, c.label), zs, pc, c.cal_min ? h('span', { class: 'chip', title: 'So langsam dreht dieser Lüfter nie. ' + (c.plateau ? 'Unter diesem Wert wird der Lüfter nicht langsamer: Das ist seine eingebaute Mindestdrehzahl. ' : '') + (c.cal_auto ? 'Das ServerPanel hat es selbst herausgefunden.' : 'Das hat das Einmessen ergeben.') }, 'mindestens ' + nf(c.cal_min, 0) + ' %' + (c.cal_rpm ? ' (' + nf(c.cal_rpm, 0) + ' U/min)' : '') + (c.plateau ? ', tiefstmöglich' : '')) : null, c.unresp ? h('span', { class: 'chip bad', title: 'Dieser Lüfter wird nicht schneller, wenn das ServerPanel ihn aufdreht. Darum regelt ihn wieder das Mainboard.' }, 'reagiert nicht') : null, !c.has_fan ? h('span', { class: 'chip', title: 'Dieser Anschluss meldet keine Drehzahl.' }, 'ohne Drehzahl') : null, sp, pbx);
    };
    const isUsed = c => fcSel.has(c.id) || c.selected || (c.rpm || 0) > 0 || !!c.cal_min;                     // benutzt = ausgewählt, dreht sich oder wurde eingemessen
    const usedCh = u.channels.filter(isUsed), idleCh = u.channels.filter(c => !isUsed(c));
    rows.push(h('div', { class: 'stack', style: 'gap:6px' }, ...usedCh.map(chRow)));
    if (idleCh.length) {
      const dt = h('details', { class: 'adv', open: fcIdleOpen }, h('summary', null, 'Nicht benutzte Anschlüsse (' + idleCh.length + ')'), h('div', { class: 'advb stack' }, h('div', { class: 'hint' }, 'An diesen Anschlüssen dreht sich nichts. Hier ist vermutlich kein Lüfter eingesteckt.'), ...idleCh.map(chRow)));
      dt.addEventListener('toggle', () => { fcIdleOpen = dt.open; });
      rows.push(dt);
    }
    rows.push(h('div', { class: 'row' }, rocker(fcAuto, async on => { fcAuto = on; if (u.on) await fcSave(true); else await api('/api/fanctl/set', { on: false, mode: fcMode, channels: [...fcSel], zones: fcZones, autocal: on }); toast(on ? 'Das ServerPanel findet den Mindestwert selbst heraus.' : 'Der Mindestwert wird nicht mehr selbst gesucht.', 'ok'); }, 'Mindestwert selbst herausfinden'),
      h('span', null, h('span', { class: 'nm' }, 'Mindestwert selbst herausfinden'), h('span', { class: 'hint' }, ' Im Modus „Mega leise“ tastet sich jeder Lüfter in ruhigen, kühlen Phasen Schritt für Schritt nach unten, bis er gerade noch sicher dreht, und prüft das danach zehn Minuten lang. Später beobachtet er, ob der Lüfter langsamer wird (Staub, Alter), und hebt den Wert dann leicht an.'))));
    rows.push(fcLive);
    rows.push(fcCalBox);
    rows.push(h('div', { class: 'row wrap' },
      h('button', { class: 'btn grey', disabled: !u.on, title: u.on ? '' : 'Schalte zuerst die Lüftersteuerung ein.', onclick: guardClick(async () => { if (!await confirmBox('Mindestwert jetzt suchen?', 'Das ist dieselbe Suche, die das ServerPanel sonst von selbst in ruhigen Phasen macht, nur sofort: Der Lüfter wird Schritt für Schritt langsamer, bis er gerade noch sicher dreht, und danach zehn Minuten geprüft. Das dauert etwa 15 bis 25 Minuten. Starte das nur, wenn der Server kühl ist und nichts Schweres läuft. Wird es warm, bricht die Suche von selbst ab.', 'Suche starten', 'blue')) return; try { await api('/api/fanctl/calibrate', {}); toast('Die Suche läuft. Den Stand siehst du beim Lüfter.', 'ok'); fcSig = ''; setTimeout(loadFan, 500); } catch (e) { fail(e); } }) }, 'Mindestwert jetzt suchen'),
      h('button', { class: 'btn grey', onclick: guardClick(async () => { if (!await confirmBox('Gelerntes zurücksetzen?', 'Der Leerlauf, die gelernten Lastspitzen und das Einmessen werden gelöscht. Das ServerPanel lernt dann neu. Sinnvoll nach einem Umzug oder einem neuen Lüfter.', 'Zurücksetzen')) return; try { await api('/api/fanctl/reset', {}); toast('Zurückgesetzt.', 'ok'); fcSig = ''; loadFan(); } catch (e) { fail(e); } }) }, 'Gelerntes zurücksetzen')));
    if (u.driver && u.driver.installed) rows.push(h('div', { class: 'row wrap' }, h('span', { class: 'hint grow' }, 'Der Treiber nct6687d wurde vom ServerPanel installiert.'), h('button', { class: 'btn grey sm', onclick: guardClick(async () => { if (!await confirmBox('Treiber wieder entfernen?', 'Die Lüftersteuerung wird ausgeschaltet und der Standard-Treiber wird wieder geladen. Danach kannst du die Lüfter nur noch im BIOS einstellen.', 'Entfernen')) return; try { await api('/api/fanctl/driver', { action: 'remove' }); toast('Der Treiber wird entfernt …', 'ok'); fcSig = ''; setTimeout(loadFan, 800); } catch (e) { fail(e); } }) }, 'Treiber entfernen')));
    rows.push(h('div', { class: 'hint' }, 'Sicherheit: Ab 80 °C drehen alle geregelten Lüfter immer voll auf. Fehlt der Temperatursensor des Prozessors oder gibt es einen Fehler, übernimmt sofort wieder das Mainboard. Das gilt auch, wenn du die Steuerung ausschaltest oder das ServerPanel beendest.'));
    fanBox.replaceChildren(...rows);
  }
  function updFan(u) {
    sum('fan', !u.supported ? ((u.diag || {}).code === 'readonly_nct' ? 'Treiber nötig' : 'nur im BIOS') : !u.on ? 'aus · das Mainboard regelt' : (FC_MODES.find(x => x[0] === u.mode) || [0, ''])[1] + (u.active && u.pct != null ? ' · Lüfter bei ' + u.pct + ' %' : u.err ? ' · Mainboard regelt gerade' : ''));
    if (!u.supported && fcDrvLog) { fcDrvLog.textContent = ((u.driver || {}).log || []).join('\n'); }
    if (!u.supported || !fcLive) return;
    u.channels.forEach(c => { if (fcRpm[c.id]) fcRpm[c.id].textContent = c.rpm == null ? '–' : nf(c.rpm, 0) + ' U/min'; });
    u.channels.forEach(c => { if (fcPct[c.id]) fcPct[c.id].textContent = c.pct != null ? c.pct + ' %' : ''; if (fcProbe[c.id]) fcProbe[c.id].textContent = c.probe || ''; });
    const L = u.learn || {};
    const parts = [];
    if (u.cpu != null) parts.push('Prozessor ' + nf(u.cpu, 0) + ' °C');
    if (u.case != null) parts.push('Gehäuse ' + nf(u.case, 0) + ' °C' + (u.disk != null || u.board != null ? ' (' + [u.board != null ? 'Mainboard ' + nf(u.board, 0) : null, u.disk != null ? 'Platte ' + nf(u.disk, 0) : null].filter(Boolean).join(', ') + ')' : ''));
    const lz = (n, z) => z && z.idle != null ? n + ': Leerlauf etwa ' + nf(z.idle, 0) + ' °C' + (z.n >= 4 ? ', Last dauert meist ' + z.median + ' s' + (z.peak != null ? ' (bis etwa +' + z.peak + ' °C)' : '') + ', der Lüfter wartet bis zu ' + z.tau_up + ' s' : ', Lastspitzen lernt es noch') + (z.adj ? ', Schwelle ' + (z.adj > 0 ? 'später' : 'früher') + ' um ' + nf(Math.abs(z.adj), 1) + ' °C (aus den Tageshöchstwerten gelernt)' : '') : null;
    const lp = [lz('Prozessor', L.cpu), lz('Gehäuse', L.case)].filter(Boolean);
    parts.push(lp.length ? 'Gelernt: ' + lp.join(' · ') : (L.cpu && L.cpu.blocked) || (L.case && L.case.blocked) ? 'Lernt noch: Der Server war bisher zu warm oder ausgelastet, um den Leerlauf zu erkennen. Das klappt in einer ruhigen Phase von zehn Minuten.' : 'Lernt noch: In etwa zehn Minuten kennt das ServerPanel den Leerlauf deines Servers.');
    fcLive.textContent = parts.join(' · ');
    const cal = u.cal || {};
    fcCalBox.replaceChildren(...(cal.running ? [h('div', { class: 'notice info' }, h('b', null, 'Einmessen läuft … '), cal.msg || '')] : cal.msg ? [h('div', { class: 'notice ' + (cal.ok ? 'ok' : 'warn') }, cal.msg)] : []));
  }
  async function loadFan() {
    let u;
    try { u = await api('/api/fanctl'); } catch (e) { return; }
    const sig = JSON.stringify([u.supported, u.on, u.mode, u.cal.running, !!u.err, u.err, u.channels.map(c => [c.id, c.selected, c.cal_min, c.has_fan, c.zone_set, c.zone]), (u.diag || {}).code, u.autocal, u.driver && [u.driver.running, u.driver.ok, u.driver.err, u.driver.installed, u.driver.secure_boot]]);
    if (sig !== fcSig || (u.supported && !fcLive)) { fcSig = sig; drawFan(u); }
    updFan(u);
  }
  let verSig = '', verEdit = false;
  async function loadVer() {
    let u;
    try { u = await api('/api/selfupdate'); } catch (e) { return; }
    const sig = JSON.stringify([u.src, u.check, u.auto, u.running, u.found && u.found.build, u.latest && u.latest.build, u.err, u.checked, u.versions.map(v => v.file), u.systemd]);
    if (sig === verSig) return;
    verSig = sig;
    sum('ver', u.running === 'install' ? 'wird installiert …' : u.running ? 'sucht …' : !u.src ? 'keine Quelle eingestellt' : u.err ? 'Fehler' : u.found ? 'Neue Version bereit' : u.checked ? 'aktuell' : 'noch nicht geprüft');
    const rows = [];
    rows.push(h('p', { class: 'hint' }, 'Das ServerPanel holt neue Versionen von den GitHub-Releases und installiert nur, wenn die Prüfsumme stimmt. Du klickst zum Installieren. Die alte Version bleibt gesichert.'));
    rows.push(h('div', { class: 'row wrap' }, h('span', { class: 'hint' }, 'Installiert: Version ' + u.version + ' (Nr. ' + u.release + ')')));
    const inp = h('input', { type: 'text', value: u.src, placeholder: 'https://github.com/Pixel-Test/ServerPanel', 'aria-label': 'GitHub-Adresse', style: 'width:100%' });
    rows.push(h('label', { class: 'field' }, h('span', null, 'GitHub-Adresse'), inp));
    rows.push(h('div', { class: 'row wrap' }, h('button', { class: 'btn grey', onclick: guardClick(async () => { try { await api('/api/selfupdate/set', { src: inp.value.trim(), check: u.check, auto: u.auto }); toast('Gespeichert.', 'ok'); verSig = ''; loadVer(); } catch (e) { fail(e); } }) }, 'Link speichern'),
      h('button', { class: 'btn blue', disabled: !u.src || !!u.running, onclick: guardClick(async () => { try { await api('/api/selfupdate/check', {}); verSig = ''; setTimeout(loadVer, 500); } catch (e) { fail(e); } }) }, 'Jetzt nach einer neuen Version suchen')));
    if (u.running) rows.push(h('div', { class: 'notice info' }, h('b', null, u.running === 'install' ? 'Die neue Version wird installiert … ' : 'Es wird gesucht … '), u.running === 'install' ? 'Das ServerPanel startet gleich neu. Diese Seite lädt dann von selbst neu.' : 'Einen Moment.'));
    else if (u.err) rows.push(h('div', { class: 'notice bad' }, h('b', null, 'Das hat nicht geklappt. '), u.err));
    else if (u.found) rows.push(h('div', { class: 'notice ok' }, h('b', null, 'Neue Version ' + u.found.build + ' (Nr. ' + u.found.release + ') liegt bereit. '), fmtB(u.found.size) + ' · Prüfsumme ' + u.found.sha256.slice(0, 16) + '…',
      h('div', { style: 'margin-top:10px' }, h('button', { class: 'btn go', disabled: !u.systemd, onclick: guardClick(async () => {
        if (!await confirmBox('Neue Version installieren?', 'Das ServerPanel installiert jetzt ' + (u.found.verified ? 'die GitHub-Release (Prüfsumme bestätigt)' : 'die Datei aus deiner Quelle') + ' (Version ' + u.found.build + ', Prüfsumme beginnt mit ' + u.found.sha256.slice(0, 16) + '). Die Datei läuft danach mit Administrator-Rechten auf deinem Server. Du entscheidest selbst, ob du sie installierst, und trägst die Verantwortung dafür. Installiere nur Versionen aus einer Quelle, der du vertraust. Vorher wird sie auf Fehler geprüft und die jetzige Version aufgehoben. Das ServerPanel startet kurz neu, und du musst dich danach neu anmelden.', 'Installieren', 'blue')) return;
        try { await api('/api/selfupdate/install', { build: u.found.build }); toast('Die Installation läuft …', 'ok'); verSig = ''; setTimeout(loadVer, 800); let n = 0; const t = setInterval(async () => { n++; try { const r = await fetch('/api/me', { headers: { 'X-Panel': '1' } }); if (r.status === 401) { clearInterval(t); location.reload(); } else if (r.ok) { const j = await r.json().catch(() => ({})); if ((j.version && j.version !== u.version) || n > 40) { clearInterval(t); location.reload(); } } } catch (e) { /* startet gerade neu */ } }, 3000); } catch (e) { fail(e); } }) }, 'Jetzt installieren'))));
    else if (u.checked) rows.push(h('div', { class: 'notice ok' }, h('b', null, 'Du hast die neueste Version. '), u.latest ? 'In der Quelle liegt Version ' + u.latest.build + ' (Nr. ' + u.latest.release + '). ' : '', 'Zuletzt geprüft ' + ago(u.checked) + '.'));
    if (!u.systemd) rows.push(h('div', { class: 'notice warn' }, 'Auf diesem Server fehlt „systemd-run“. Das ServerPanel kann sich hier nicht selbst aktualisieren.'));
    rows.push(h('div', { class: 'row' }, rocker(u.check, async on => { await api('/api/selfupdate/set', { src: u.src, check: on, auto: u.auto && on }); toast(on ? 'Das ServerPanel schaut regelmäßig nach.' : 'Aus.', 'ok'); verSig = ''; loadVer(); }, 'Regelmäßig nach neuen Versionen suchen'), h('span', null, h('span', { class: 'nm' }, 'Regelmäßig nach neuen Versionen suchen'), h('span', { class: 'hint' }, ' Alle sechs Stunden. Du bekommst eine Telegram-Nachricht, installiert wird nichts von allein.'))));
    rows.push(h('div', { class: 'row' }, rocker(u.auto, async on => {
      if (on && !await confirmBox('Nachts automatisch installieren?', 'Dann installiert das ServerPanel jede neue Version von GitHub von selbst, nachts zwischen 4 und 5 Uhr, ohne dass du sie ansiehst. Wer Zugriff auf das GitHub-Konto des Projekts bekommt, kann damit Programme mit Administrator-Rechten auf deinem Server ausführen. Schalte das nur ein, wenn nur du dort Releases veröffentlichen kannst. Du entscheidest das selbst und trägst die Verantwortung dafür: Eine fehlerhafte oder schädliche Version würde ohne dein Zutun installiert.', 'Trotzdem einschalten')) { const c = new Error('Abgebrochen'); c.cancel = true; throw c; }
      await api('/api/selfupdate/set', { src: u.src, check: true, auto: on }); toast(on ? 'Nachts wird automatisch installiert.' : 'Es wird nichts mehr von allein installiert.', 'ok'); verSig = ''; loadVer(); }, 'Nachts automatisch installieren'),
      h('span', null, h('span', { class: 'nm' }, 'Nachts automatisch installieren'), h('span', { class: 'hint' }, ' Aus ist sicherer. Nur einschalten, wenn nur du Releases veröffentlichen kannst.'))));
    if (u.versions.length) rows.push(h('details', { class: 'adv' }, h('summary', null, 'Frühere Versionen (' + u.versions.length + ')'), h('div', { class: 'advb stack' }, h('div', { class: 'hint' }, 'Zurück zu einer aufgehobenen Version, falls die neue Probleme macht. Einstellungen bleiben.'),
      ...u.versions.map(v => h('div', { class: 'row' }, h('span', { class: 'grow' }, 'Version ' + v.build + ' (Nr. ' + v.release + ') · ' + ago(v.t)), h('button', { class: 'btn grey sm', onclick: guardClick(async () => { if (!await confirmBox('Zu Version ' + v.build + ' zurück?', 'Das ServerPanel installiert diese frühere Version und startet neu.', 'Zurück')) return; try { await api('/api/selfupdate/rollback', { file: v.file }); toast('Die frühere Version wird installiert …', 'ok'); setTimeout(() => location.reload(), 12000); } catch (e) { fail(e); } }) }, 'Zurück zu dieser'))))));
    verBox.replaceChildren(...rows);
  }
  let updSig = '', updOpen = false;
  async function loadUpd() {
    let u;
    try { u = await api('/api/updates'); } catch (e) { return; }
    const sig = JSON.stringify(u);
    if (sig === updSig) return;
    updSig = sig;
    if (!u.supported) { sum('upd', 'nicht möglich'); updBox.replaceChildren(h('div', { class: 'hint' }, 'Dieses System nutzt kein apt. Updates musst du von Hand einspielen.')); return; }
    sum('upd', u.running ? (u.running === 'install' ? 'wird installiert …' : 'sucht …') : u.err ? 'Fehler' : !u.checked ? 'noch nicht geprüft' : u.count ? u.count + (u.count === 1 ? ' Update' : ' Updates') + (u.security ? ' · ' + u.security + ' Sicherheit' : '') + (u.reboot ? ' · Neustart nötig' : '') : 'alles aktuell' + (u.reboot ? ' · Neustart nötig' : ''));
    const rows = [];
    if (u.running) rows.push(h('div', { class: 'notice info' }, h('b', null, u.running === 'install' ? 'Updates werden installiert … ' : 'Es wird nach Updates gesucht … '), u.running === 'install' ? 'Das kann einige Minuten dauern. Schalte den Server in der Zeit nicht aus.' : 'Einen Moment.'));
    else if (u.err) rows.push(h('div', { class: 'notice bad' }, h('b', null, 'Das hat nicht geklappt. '), u.err));
    else if (!u.checked) rows.push(h('div', { class: 'notice' }, 'Noch nicht geprüft.'));
    else if (!u.count) rows.push(h('div', { class: 'notice ok' }, h('b', null, 'Alles aktuell. '), 'Zuletzt geprüft ' + ago(u.checked) + '.'));
    else rows.push(h('div', { class: 'notice ' + (u.security ? 'warn' : 'info') }, h('b', null, u.count + (u.count === 1 ? ' Update ist' : ' Updates sind') + ' verfügbar. '), u.security ? u.security + ' davon ' + (u.security === 1 ? 'ist ein Sicherheitsupdate' : 'sind Sicherheitsupdates') + '. ' : '', 'Zuletzt geprüft ' + ago(u.checked) + '.'));
    if (u.last && u.last.ok && !u.running) rows.push(h('div', { class: 'hint' }, 'Zuletzt installiert ' + ago(u.last.t) + ': ' + u.last.n + ' Pakete.'));
    if (u.reboot && !u.running) rows.push(h('div', { class: 'notice warn' }, h('b', null, 'Neustart nötig. '), 'Ein Update (zum Beispiel der Kernel) wirkt erst nach einem Neustart.'));
    if (u.count && !u.running) {
      const det = h('details', { class: 'more' }, h('summary', null, 'Welche Updates?'), h('div', { class: 'stack', style: 'gap:4px;margin-top:8px' }, ...u.pkgs.map(p => h('div', { class: 'row' }, h('span', { class: 'grow' }, p.name, p.security ? h('span', { class: 'chip warn', style: 'margin-left:8px' }, 'Sicherheit') : null), h('span', { class: 'hint' }, p.old + ' → ' + p.new))), u.count > u.pkgs.length ? h('div', { class: 'hint' }, 'und ' + (u.count - u.pkgs.length) + ' weitere …') : null));
      det.open = updOpen; det.addEventListener('toggle', () => { updOpen = det.open; });
      rows.push(det);
    }
    if (u.tail && u.tail.length && u.err) rows.push(h('pre', { class: 'logbox well', style: 'max-height:200px;white-space:pre-wrap' }, u.tail.join('\n')));
    rows.push(h('div', { class: 'row wrap' },
      u.count && !u.running ? h('button', { class: 'btn go', onclick: guardClick(async () => { if (!await confirmBox('Updates installieren?', 'Es werden ' + u.count + ' Pakete aktualisiert. Eigene Einstellungen bleiben erhalten, es wird nichts entfernt. Das dauert ein paar Minuten, der Server bleibt nutzbar. Mach vorher am besten ein Backup.', 'Installieren', 'blue')) return; try { await api('/api/updates/install', {}); toast('Die Updates werden installiert …', 'ok'); updSig = ''; loadUpd(); } catch (e) { fail(e); } }) }, 'Jetzt installieren') : null,
      h('button', { class: 'btn grey', disabled: !!u.running, onclick: guardClick(async () => { try { await api('/api/updates/check', {}); updSig = ''; setTimeout(loadUpd, 400); } catch (e) { fail(e); } }) }, 'Jetzt nach Updates suchen')));
    rows.push(h('div', { class: 'row', style: 'margin-top:6px' }, rocker(u.auto, async on => { await api('/api/updates/set', { auto: on }); toast(on ? 'Der Server schaut jetzt jeden Tag nach Updates.' : 'Die tägliche Suche ist aus.', 'ok'); }, 'Täglich nach Updates suchen'), h('span', null, h('span', { class: 'nm' }, 'Täglich nach Updates suchen'), h('span', { class: 'hint' }, ' Meldet dir per Telegram, wenn es Sicherheitsupdates gibt. Installiert wird nie von allein.'))));
    updBox.replaceChildren(...rows);
  }
  async function load() {
    try {
      const d = await api('/api/server'); kv.replaceChildren(...[['Name', d.host], ['System', d.os || '–'], ['Kernel', d.kernel], ['Prozessor', d.cpu_model || d.arch], ['Angemeldet', d.sessions + (d.sessions === 1 ? ' Sitzung' : ' Sitzungen')], ['ServerPanel', 'Version ' + d.version]].flatMap(([k, v]) => [h('dt', null, k), h('dd', null, v)]));
      const last = d.log[d.log.length - 1] || '';
      sum('log', last ? 'letzter Eintrag ' + verlaufWhen(last.slice(0, 19)) : 'noch nichts passiert');
      if (F.log.el.open) verlauf.load(last + I18N.lang);
    } catch (e) { fail(e); }
  }
  load(); loadHdd(); loadTg(); loadUpd(); drawSet(); loadFan(); loadVer();
  return { poll: () => { load(); loadUpd(); loadFan(); loadVer(); }, interval: 5000 };
}


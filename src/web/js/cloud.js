/* Datei: web/js/cloud.js – Oberfläche, Backup-Reiter „Cloud“: Cloud-Dienst verbinden, hochladen (mit Tempolimit), Dateien aus der Cloud zurückholen. */
const CLOUD_SVC = [
  ['webdav', 'Nextcloud / WebDAV', 'Nextcloud, ownCloud, Synology, Hetzner Storage Box, IONOS HiDrive und viele mehr.'],
  ['s3', 'S3-Speicher', 'Backblaze B2, Wasabi, Cloudflare R2, Amazon S3 und andere. Günstig für große Backups.'],
  ['drive', 'Google Drive', 'Braucht einmalig einen Zugangs-Token von deinem Computer (Anleitung mit „!“).'],
  ['dropbox', 'Dropbox', 'Braucht einmalig einen Zugangs-Token von deinem Computer (Anleitung mit „!“).'],
];

function cloudForm(F, draw, restore) {
    const t = F.type;
    const inp = (k, label, ph, type, hint) => h('label', { class: 'field s6' }, h('span', null, label),
      h('input', { type: type || 'text', value: F[k] || '', placeholder: ph || '', autocomplete: 'off', spellcheck: 'false', oninput: e => { F[k] = e.target.value; } }), hint ? h('span', { class: 'hint', style: 'font-weight:400' }, hint) : null);
    const fields = t === 'webdav' ? [
      h('label', { class: 'field s12' }, h('span', null, 'WebDAV-Adresse'), h('input', { type: 'text', value: F.url || '', placeholder: 'https://cloud.beispiel.de/remote.php/dav/files/NAME/', autocomplete: 'off', spellcheck: 'false', oninput: e => { F.url = e.target.value; } })),
      inp('user', 'Benutzername', ''), inp('pass', 'Passwort (am besten ein App-Passwort)', '', 'password'),
      h('label', { class: 'field s6' }, h('span', null, 'Art des Servers'), h('select', { onchange: e => { F.vendor = e.target.value; } }, ...[['nextcloud', 'Nextcloud'], ['owncloud', 'ownCloud'], ['other', 'Anderer / weiß ich nicht']].map(([v, n]) => h('option', { value: v, selected: F.vendor === v }, n))))]
      : t === 's3' ? [
        h('label', { class: 'field s6' }, h('span', null, 'Anbieter'), h('select', { onchange: e => { F.provider = e.target.value; } }, ...[['Other', 'Backblaze B2 / anderer'], ['Wasabi', 'Wasabi'], ['Cloudflare', 'Cloudflare R2'], ['AWS', 'Amazon S3']].map(([v, n]) => h('option', { value: v, selected: F.provider === v }, n)))),
        inp('bucket', 'Bucket (Name des Speicherbereichs)', ''), inp('endpoint', 'Server-Adresse (Endpoint)', 'https://s3.beispiel.com'), inp('region', 'Region (falls verlangt)', 'eu-central-1'),
        inp('access_key', 'Zugangs-ID', ''), inp('secret_key', 'Geheimer Schlüssel', '', 'password')]
        : [h('label', { class: 'field s12' }, h('span', null, 'Token (von „rclone authorize“)'), h('textarea', { rows: 4, placeholder: '{"access_token":"…","token_type":"Bearer","refresh_token":"…","expiry":"…"}', spellcheck: 'false', autocomplete: 'off', oninput: e => { F.token = e.target.value; } }, F.token || ''))];
    const plain = !F.encrypt ? h('div', { class: 'notice bad' }, h('b', null, 'Nicht empfohlen: '), 'Ohne Verschlüsselung kann der Anbieter alle deine Dateien lesen, auch Passwörter und private Daten. ', h('label', { class: 'ck', style: 'margin-top:8px' }, h('input', { type: 'checkbox', checked: F.confirm_plain, onchange: e => { F.confirm_plain = e.target.checked; } }), h('span', null, 'Ich weiß das und will trotzdem unverschlüsselt hochladen.'))) : null;
    return [
      h('div', { class: 'plate' }, h('div', { class: 'pt' }, h('span', { class: 'chip info' }, '1'), (restore ? 'Wo liegt dein Cloud-Backup?' : 'Welchen Cloud-Dienst nutzt du?'), h('span', { class: 'r' }, cloudHelpBtn(F.type))),
        h('div', { class: 'stack' }, ...CLOUD_SVC.map(([v, n, d]) => h('div', { class: 'opt' + (F.type === v ? ' sel' : ''), onclick: () => { F.type = v; draw(); } }, h('input', { type: 'radio', name: 'cs', checked: F.type === v, 'aria-label': n }), h('div', null, h('b', null, n), h('span', { class: 'hint' }, d)))))),
      h('div', { class: 'plate' }, h('div', { class: 'pt' }, h('span', { class: 'chip info' }, '2'), 'Zugangsdaten'), h('div', { class: 'grid' }, ...fields)),
      h('div', { class: 'plate' }, h('div', { class: 'pt' }, h('span', { class: 'chip info' }, '3'), 'Ordner und Verschlüsselung'),
        h('div', { class: 'grid' }, inp('path', 'Ordner in der Cloud', 'serverpanel-backup', 'text', (restore ? 'Der Ordner, den du beim Einrichten des Cloud-Backups benutzt hast.' : 'Wird angelegt, falls es ihn nicht gibt.'))),
        h('div', { class: 'sp' }),
        h('label', { class: 'ck' }, h('input', { type: 'checkbox', checked: F.encrypt, onchange: e => { F.encrypt = e.target.checked; draw(); } }), h('span', null, h('b', null, 'Alles verschlüsseln (empfohlen)'), h('span', { class: 'hint', style: 'display:block' }, 'Dateien und Namen werden auf deinem Server verschlüsselt. In der Cloud sieht man nur Zeichensalat.'))),
        F.encrypt ? h('div', { style: 'margin-top:12px' }, h('div', { class: 'grid' }, h('label', { class: 'field s6' }, h('span', null, (restore ? 'Dein Schlüssel (den du aufgeschrieben hast)' : 'Eigener Schlüssel (leer lassen = automatisch erzeugen)')), h('input', { type: 'password', value: F.passphrase || '', autocomplete: 'new-password', placeholder: (restore ? '' : 'mindestens 10 Zeichen'), oninput: e => { F.passphrase = e.target.value; } }))),
          restore ? null : h('div', { class: 'notice warn', style: 'margin-top:12px' }, h('b', null, 'Wichtig: '), 'Ohne diesen Schlüssel sind die Backups in der Cloud für immer unlesbar, auch für uns. Du bekommst ihn nach dem Verbinden einmal angezeigt. Schreib ihn auf oder speichere ihn im Passwortmanager, nicht nur auf diesem Server.')) : null,
        restore ? null : plain),
    ];
}

function cloudHelp(type) {
    const li = (...k) => h('li', { style: 'margin-bottom:8px' }, ...k);
    const ol = (...k) => h('ol', { style: 'padding-left:20px;margin:0' }, ...k);
    const parts = {
      general: [h('b', null, 'So funktioniert es'), h('ul', { style: 'padding-left:20px;margin:0' },
        li('Das ServerPanel kopiert deine Dateien einmal pro Tag (oder auf Knopfdruck) in die Cloud. Beim nächsten Mal wird nur noch hochgeladen, was neu oder geändert ist.'),
        li(h('b', null, 'Verschlüsselt: '), 'Alles wird auf deinem Server verschlüsselt, bevor es hochgeladen wird. Auch der Cloud-Anbieter kann nichts lesen. Der Schlüssel steht nur auf deinem Server und in deinem Notizbuch.'),
        li(h('b', null, 'Schonend: '), 'Das Hochladen ist auf die eingestellte Geschwindigkeit begrenzt und läuft mit niedriger Priorität. So bleibt deine Internetleitung für Spiele-Server, Webseiten und alles andere frei.'),
        li(h('b', null, 'Parallel: '), 'Das Cloud-Backup und das Backup auf die Festplatte sind unabhängig und dürfen gleichzeitig laufen.'),
        li(h('b', null, 'Alte Versionen: '), 'Geänderte oder gelöschte Dateien werden nicht sofort entfernt, sondern im Archiv der Cloud so lange aufgehoben, wie du einstellst.'),
        li(h('b', null, 'Gut zu wissen: '), 'Besitzer und Dateirechte werden in der Cloud nicht mitgespeichert. Für den Notfall „ganzer Server“ nimm weiter das Festplatten-Backup. Die Cloud ist für deine Daten gedacht.'))],
      webdav: [h('b', null, 'Nextcloud / WebDAV einrichten'), ol(
        li('In Nextcloud: Einstellungen → Sicherheit → „App-Passwort“ erstellen (nicht dein normales Passwort benutzen).'),
        li('Die WebDAV-Adresse steht in Nextcloud unten links bei „Einstellungen“ der Dateien-App, sie sieht so aus: https://cloud.beispiel.de/remote.php/dav/files/DEINNAME/'),
        li('Hier Adresse, Benutzername und das App-Passwort eintragen. Die Adresse muss mit https:// beginnen. Nur im Heimnetz (z. B. 192.168.x.x) geht auch http://.'))],
      s3: [h('b', null, 'S3-Speicher einrichten (Beispiel Backblaze B2)'), ol(
        li('Beim Anbieter einen „Bucket“ (Speicherbereich) anlegen und auf privat stellen.'),
        li('Einen Zugangsschlüssel erzeugen, der nur für diesen Bucket gilt. Du bekommst eine Zugangs-ID und einen geheimen Schlüssel. Der geheime Schlüssel wird nur einmal angezeigt.'),
        li('Die Server-Adresse (Endpoint) steht beim Bucket, z. B. https://s3.eu-central-003.backblazeb2.com. Bei Amazon S3 bleibt sie leer und nur die Region wird eingetragen.'))],
      drive: [h('b', null, 'Google Drive: Token holen (einmalig)'), ol(
        li('Auf deinem normalen Computer rclone herunterladen (rclone.org/downloads) und im Terminal den Befehl rclone authorize "drive" ausführen.'),
        li('Der Browser öffnet sich. Melde dich bei Google an und erlaube den Zugriff.'),
        li('Im Terminal erscheint ein Text, der mit {"access_token": beginnt. Kopiere alles von der ersten bis zur letzten Klammer { } und füge es hier ein.'),
        li('Wichtig: Der Token ist wie ein Passwort. Gib ihn niemandem.'))],
      dropbox: [h('b', null, 'Dropbox: Token holen (einmalig)'), ol(
        li('Auf deinem normalen Computer rclone herunterladen (rclone.org/downloads) und im Terminal den Befehl rclone authorize "dropbox" ausführen.'),
        li('Der Browser öffnet sich. Melde dich bei Dropbox an und erlaube den Zugriff.'),
        li('Im Terminal erscheint ein Text, der mit {"access_token": beginnt. Kopiere alles von der ersten bis zur letzten Klammer { } und füge es hier ein.'),
        li('Wichtig: Der Token ist wie ein Passwort. Gib ihn niemandem.'))],
    };
    const d = dialog('Anleitung: Cloud-Backup', h('div', { class: 'stack' }, ...parts.general, ...(parts[type] || []),
      h('div', null, h('a', { href: 'https://rclone.org/docs/', target: '_blank', rel: 'noopener noreferrer' }, 'Dokumentation von rclone (englisch)'), ' mit allen Einzelheiten.')),
      [h('button', { class: 'btn blue', onclick: () => d.close() }, 'Verstanden')]);
  }
const cloudHelpBtn = type => h('button', { class: 'btn grey', type: 'button', title: 'Anleitung', 'aria-label': 'Anleitung anzeigen', style: 'font-weight:800;min-width:42px', onclick: () => cloudHelp(type) }, '!');



/* ----- Notfall-Assistent: ganzen Server aus der Cloud wiederherstellen ----- */
function cloudEmergencyPane(pane, onStarted) {
  const E = { st: null, info: null, F: { type: 'webdav', vendor: 'nextcloud', provider: 'Other', encrypt: true, path: 'serverpanel-backup' }, ack: false, ignoreV: false, busy: false, warn: '' };
  let timer = null;
  async function load() {
    clearTimeout(timer);
    pane.replaceChildren(h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Prüfe die Cloud …'));
    try {
      E.st = await api('/api/cloud/status'); E.info = null;
      if (E.st.rclone.installed && E.st.connected) E.info = await api('/api/restore/cloud/info');
      else if (E.st.rclone.install && E.st.rclone.install.state === 'running') timer = setTimeout(() => { if (pane.isConnected) load(); }, 3000);
    } catch (e) { fail(e); }
    draw();
  }
  async function install() { try { await api('/api/cloud/install', {}); load(); } catch (e) { fail(e); } }
  async function connect() {
    if (E.busy) return; E.busy = true; toast('Suche dein Backup in der Cloud … das dauert bis zu einer Minute.');
    try { await api('/api/cloud/connect', Object.assign({}, E.F, { restore_only: true, passphrase: E.F.encrypt ? (E.F.passphrase || '') : '' })); E.F.pass = E.F.secret_key = E.F.token = ''; E.busy = false; load(); }
    catch (e) { E.busy = false; fail(e); }
  }
  async function other() {
    if (!await confirmBox('Andere Cloud verbinden?', 'Die gespeicherte Cloud-Verbindung dieses Servers wird entfernt. Die Dateien in der Cloud bleiben.', 'Entfernen')) return;
    try { await api('/api/cloud/disconnect', { confirm: true }); load(); } catch (e) { fail(e); }
  }
  async function start(btn) {
    btn.disabled = true;
    try { await api('/api/restore/cloud/system', { confirm: true, ignore_version: E.ignoreV }); onStarted(); }
    catch (e) { if (e.status === 409) { E.warn = e.message; draw(); } else { fail(e); btn.disabled = false; } }
  }
  function guide() {
    const li = (...k) => h('li', { style: 'margin-bottom:6px' }, ...k);
    return h('details', null, h('summary', { style: 'cursor:pointer;color:var(--info);font-weight:600' }, h('span', { class: 'chip info', style: 'margin-right:8px;font-weight:800' }, '!'), 'Anleitung: Wenn beide Festplatten kaputt sind'),
      h('div', { class: 'sp' }), h('ol', { style: 'padding-left:20px;margin:0' },
        li('Debian neu installieren, am besten dieselbe Version wie vorher, und mit Netzwerk.'),
        li('ServerPanel installieren und hier anmelden.'),
        li('Hier „Aus der Cloud“ wählen. Falls nötig, rclone installieren lassen.'),
        li('Cloud-Dienst, Zugangsdaten, Ordner und deinen aufgeschriebenen Schlüssel eintragen. Das Panel sucht dein Backup.'),
        li('Haken setzen und „Server jetzt wiederherstellen“. Hier gilt kein Tempolimit, das Panel lädt so schnell wie deine Leitung hergibt. Danach den Server neu starten.')),
      h('div', { class: 'hint', style: 'margin-top:8px' }, 'Besitzer und Rechte kommen aus der Liste, die das Cloud-Backup mitsichert. Die automatische Cloud-Sicherung ist danach aus. Schalte sie im Reiter „Cloud“ wieder an, wenn der Server läuft.'));
  }
  function draw() {
    const st = E.st;
    if (!st) { pane.replaceChildren(); return; }
    if (!st.rclone.installed) {
      const ins = st.rclone.install || {};
      pane.replaceChildren(guide(), h('div', { class: 'notice warn' }, h('b', null, 'Ein Hilfsprogramm fehlt: '), 'Für die Cloud braucht das Panel das freie Programm rclone. Es wird aus den Paketquellen installiert (etwa eine Minute).'),
        ins.state === 'running' ? h('div', { class: 'row' }, h('span', { class: 'spin' }), 'rclone wird installiert …') : h('div', null, h('button', { class: 'btn go', onclick: install }, icon('plus'), 'rclone jetzt installieren')),
        ins.state === 'failed' ? h('div', { class: 'notice bad' }, h('b', null, 'Das hat nicht geklappt: '), ins.error) : null);
      return;
    }
    if (!st.connected) {
      pane.replaceChildren(guide(), ...cloudForm(E.F, draw, true), h('div', { class: 'row' }, h('button', { class: 'btn go', onclick: connect }, 'Verbinden und Backup suchen')));
      return;
    }
    const i = E.info || {};
    if (!i.has_data) {
      pane.replaceChildren(guide(), h('div', { class: 'notice bad' }, h('b', null, 'In dieser Cloud liegt kein Backup. '), 'Prüfe Ordner und Schlüssel oder verbinde eine andere Cloud.'), h('div', null, h('button', { class: 'btn grey sm', onclick: other }, 'Andere Cloud verbinden')));
      return;
    }
    const go = h('button', { class: 'btn stop', disabled: !E.ack, onclick: () => start(go) }, 'Server jetzt wiederherstellen');
    pane.replaceChildren(guide(),
      h('div', { class: 'notice ok' }, h('b', null, 'Backup gefunden: '), i.label || 'Cloud', ...(i.time ? [', zuletzt hochgeladen am ', fmtDate(i.time)] : []), ...(i.os ? [', System: ', i.os] : []), '. Wiederhergestellt wird der aktuelle Stand.',
        i.meta ? null : h('div', { class: 'hint', style: 'margin-top:6px' }, 'Achtung: Es gibt keine Liste mit Besitzern und Rechten. Die Dateien gehören nach dem Zurückspielen root.')),
      E.warn ? h('div', { class: 'notice bad' }, h('b', null, 'Achtung: '), E.warn, h('label', { class: 'ck', style: 'margin-top:8px' }, h('input', { type: 'checkbox', onchange: ev => { E.ignoreV = ev.target.checked; } }), h('span', null, 'Ich möchte trotzdem fortfahren.'))) : null,
      h('div', { class: 'notice warn' }, h('b', null, 'Das passiert: '), 'Alle Dateien aus der Cloud werden mit voller Geschwindigkeit auf diesen Server geladen und überschreiben gleichnamige Dateien. Die Datei /etc/fstab bleibt unverändert. Danach werden Besitzer und Rechte gesetzt und die Startdateien erneuert. Dann startest du den Server neu.'),
      h('label', { class: 'ck' }, h('input', { type: 'checkbox', checked: E.ack, onchange: e => { E.ack = e.target.checked; go.disabled = !E.ack; } }), h('span', null, 'Ich weiß, dass dieser Server dabei überschrieben wird.')),
      h('div', { class: 'row wrap' }, go, h('button', { class: 'btn grey sm', onclick: other }, 'Andere Cloud verbinden')));
  }
  load();
}

function cloudTab() {
  const el = h('div', { class: 'stack' });
  let cs = null, key = '', more = false, F = { type: 'webdav', vendor: 'nextcloud', provider: 'Other', encrypt: true, path: 'serverpanel-backup', confirm_plain: false }, edit = null, busy = false;
  const progBox = h('div');

  async function refresh() {
    let r; try { r = await api('/api/cloud/status'); } catch (e) { return; }
    cs = r;
    const k = JSON.stringify([r.rclone, r.connected, r.config, r.last, r.next, r.job.running, r.job.kind]);
    if (k !== key && !busy) { key = k; if (!edit || JSON.stringify(edit) === JSON.stringify(r.config)) edit = null; draw(); }
    drawProg();
  }
  function update() { refresh(); }

  const helpBtn = cloudHelpBtn;

  async function install() {
    try { await api('/api/cloud/install', {}); toast('Installation gestartet. Das dauert etwa eine Minute.'); refresh(); } catch (e) { fail(e); }
  }

  function connectForm() {
    const go = h('button', { class: 'btn go', onclick: connect }, icon('plus'), 'Verbinden und testen');
    return h('div', { class: 'stack' }, ...cloudForm(F, draw, false), h('div', { class: 'row' }, go));
  }
  async function connect() {
    if (busy) return;
    busy = true;
    const payload = Object.assign({}, F, { passphrase: F.encrypt ? (F.passphrase || '') : '' });
    toast('Teste die Verbindung … das dauert bis zu einer Minute.');
    try {
      const r = await api('/api/cloud/connect', payload);
      F.pass = F.secret_key = F.token = ''; busy = false;
      if (r.key) showKey(r.key);
      else toast('Cloud verbunden.', 'ok');
      key = ''; refresh();
    } catch (e) { busy = false; fail(e); }
  }
  function showKey(k) {
    const box = h('input', { type: 'text', readonly: true, value: k, 'aria-label': 'Schlüssel', style: 'font-family:monospace;font-size:16px', onfocus: e => e.target.select() });
    const d = dialog('Dein Schlüssel für das Cloud-Backup', h('div', { class: 'stack' },
      h('div', { class: 'notice bad' }, h('b', null, 'Jetzt aufschreiben! '), 'Diesen Schlüssel siehst du nur dieses eine Mal. Ohne ihn kann niemand die Backups in der Cloud wieder lesen, wenn dieser Server kaputt geht.'),
      box, h('button', { class: 'btn grey sm', onclick: async () => { box.select(); try { await navigator.clipboard.writeText(k); toast('Kopiert.', 'ok'); } catch (e) { toast('Bitte von Hand kopieren (Strg+C).'); } } }, 'Kopieren')),
      [h('button', { class: 'btn blue', onclick: () => d.close() }, 'Ich habe den Schlüssel gesichert')]);
  }

  function fmtEta(s) { s = Math.round(s); return s > 3600 ? Math.floor(s / 3600) + ' Std ' + Math.round(s % 3600 / 60) + ' Min' : s > 60 ? Math.round(s / 60) + ' Min' : s + ' s'; }
  function drawProg() {
    if (!cs || !cs.connected) { progBox.replaceChildren(); return; }
    const j = cs.job;
    if (!j.running) { progBox.replaceChildren(); return; }
    const l = j.total ? led(40) : busyLed(40); if (j.total) l.set(Math.min(100, j.bytes / j.total * 100), { color: 'info' });
    const rest = j.speed > 0 && j.total > j.bytes ? ' · noch etwa ' + fmtEta((j.total - j.bytes) / j.speed) : '';
    progBox.replaceChildren(h('div', { class: 'plate' }, h('div', { class: 'pt' }, h('span', { class: 'spin' }), j.kind === 'restore' ? 'Wiederherstellung aus der Cloud läuft …' : 'Cloud-Backup läuft …',
      h('span', { class: 'r' }, fmtB(j.bytes) + (j.total ? ' von ' + fmtB(j.total) : '') + ' · ' + nf(j.files) + ' Dateien')), l,
      h('div', { class: 'hint', style: 'margin-top:8px' }, (j.speed ? fmtB(j.speed) + '/s (' + (j.speed * 8 / 1e6).toFixed(1) + ' Mbit/s)' : 'Starte …') + rest + (j.src ? ' · ' + j.src : '')),
      h('div', { style: 'margin-top:10px' }, h('button', { class: 'btn grey sm', onclick: async () => { try { await api('/api/cloud/cancel', {}); toast('Wird abgebrochen …'); } catch (e) { fail(e); } } }, 'Abbrechen'))));
  }

  function connectedView() {
    const c = cs.config, lu = cs.last.upload, lr = cs.last.restore, j = cs.job;
    if (!edit) edit = JSON.parse(JSON.stringify(c));
    const dirty = () => JSON.stringify(edit) !== JSON.stringify(c);
    const num = (k, label, hint, step) => h('label', { class: 'field s4' }, h('span', null, label), h('input', { type: 'number', min: 0, step: step || 0.5, value: edit[k], onchange: e => { edit[k] = +e.target.value; mark(); } }), hint ? h('span', { class: 'hint', style: 'font-weight:400' }, hint) : null);
    const saveB = h('button', { class: 'btn go sm', disabled: true, onclick: save }, 'Speichern');
    const stTxt = h('span', { class: 'hint' }, 'Alles gespeichert.');
    function mark() { const d = dirty(); saveB.disabled = !d; stTxt.textContent = d ? 'Ungespeicherte Änderungen.' : 'Alles gespeichert.'; }
    async function save() { try { await api('/api/cloud/settings', edit); toast('Gespeichert.', 'ok'); key = ''; refresh(); } catch (e) { fail(e); } }
    mark();
    const lamps = j.running ? 'info' : lu.ok === false ? 'bad' : lu.ok === true ? (lu.warnings && lu.warnings.length ? 'warn' : 'ok') : '';
    const title = j.running ? 'Cloud-Backup läuft …' : lu.ok === false ? 'Das letzte Cloud-Backup ist fehlgeschlagen' : lu.ok === true ? 'Das letzte Cloud-Backup hat geklappt' : 'Noch kein Cloud-Backup gemacht';
    const det = lu.msg ? lu.msg + ' (' + lu.time + ')' : 'Drück „Jetzt in die Cloud sichern“, um das erste Mal hochzuladen. Das erste Mal dauert am längsten.';
    const run = h('button', { class: 'btn go', disabled: j.running, onclick: async () => { try { await api('/api/cloud/run', {}); toast('Cloud-Backup gestartet.'); refresh(); } catch (e) { fail(e); } } }, icon('play'), 'Jetzt in die Cloud sichern');
    const rest = h('button', { class: 'btn blue', disabled: j.running, onclick: openRestore }, icon('back'), 'Dateien aus der Cloud holen');
    const bwTxt = c.bw_day ? 'Hochladen mit höchstens ' + c.bw_day + ' Mbit/s' + (c.bw_night ? ', nachts (' + c.night_from + ' bis ' + c.night_to + ') ' + c.bw_night + ' Mbit/s' : '') : 'Hochladen ohne Begrenzung';
    return h('div', { class: 'stack' },
      h('div', { class: 'gmsave' }, stTxt, h('span', { class: 'grow' }), h('button', { class: 'btn grey sm', onclick: () => { edit = null; draw(); } }, 'Verwerfen'), saveB, helpBtn(c.type)),
      h('div', { class: 'plate' }, h('div', { class: 'row wrap', style: 'gap:20px;align-items:flex-start' }, lamp(lamps, 'xl'), h('div', { class: 'grow', style: 'min-width:240px' }, h('h2', { class: 'h1', style: 'font-size:26px' }, title), h('p', { class: 'hint', style: 'margin-top:6px' }, det),
        lu.warnings && lu.warnings.length ? h('div', { class: 'notice warn', style: 'margin-top:12px' }, h('b', null, 'Hinweis: '), lu.warnings.slice(0, 3).join('; ')) : null), h('div', { class: 'row wrap' }, run, rest))),
      progBox,
      lr.msg ? h('div', { class: 'notice ' + (lr.ok ? 'ok' : 'bad') }, h('b', null, lr.ok ? 'Zuletzt aus der Cloud geholt: ' : 'Wiederherstellung fehlgeschlagen: '), lr.msg + (lr.ok && lr.dest && lr.dest !== '/' ? ' Du findest die Dateien in ' + lr.dest + '.' : '')) : null,
      h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Verbunden: ' + c.label, h('span', { class: 'r' }, c.encrypt ? h('span', { class: 'chip ok' }, 'verschlüsselt') : h('span', { class: 'chip bad' }, 'unverschlüsselt'))),
        h('p', { class: 'hint' }, 'Ordner in der Cloud: ' + c.path + '. ' + bwTxt + '. ' + (c.schedule_enabled ? 'Jeden Tag um ' + c.schedule_time + ' Uhr' + (cs.next ? ' (nächstes Mal ' + cs.next + ')' : '') + '.' : 'Nur auf Knopfdruck.')),
        h('p', { class: 'hint' }, 'Gesichert wird dasselbe wie beim Festplatten-Backup (Einstellungen dort).')),
      h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Geschwindigkeit und Zeitplan'),
        h('div', { class: 'grid' }, num('bw_day', 'Höchstens hochladen (Mbit/s)', 'Wähle etwa die Hälfte deiner Upload-Geschwindigkeit, damit nichts ruckelt.', 0.5)),
        h('div', { class: 'sp' }),
        h('details', { open: more, ontoggle: e => { more = e.target.open; } }, h('summary', { style: 'cursor:pointer;color:var(--info);font-weight:600' }, 'Mehr Einstellungen'), h('div', { class: 'sp' }),
          h('div', { class: 'grid' }, num('bw_night', 'Nachts schneller (Mbit/s, 0 = wie tagsüber)', '', 0.5),
            h('label', { class: 'field s4' }, h('span', null, 'Nacht von'), h('input', { type: 'time', value: edit.night_from, onchange: e => { edit.night_from = e.target.value; mark(); } })),
            h('label', { class: 'field s4' }, h('span', null, 'Nacht bis'), h('input', { type: 'time', value: edit.night_to, onchange: e => { edit.night_to = e.target.value; mark(); } })),
            num('dl_limit', 'Herunterladen begrenzen (Mbit/s, 0 = unbegrenzt)', 'Gilt beim Zurückholen.', 1),
            h('label', { class: 'field s4' }, h('span', null, 'Jeden Tag um'), h('input', { type: 'time', value: edit.schedule_time, onchange: e => { edit.schedule_time = e.target.value; mark(); } })),
            h('label', { class: 'field s4' }, h('span', null, 'Alte Versionen aufheben (Tage)'), h('input', { type: 'number', min: 1, max: 3650, value: edit.keep_days, onchange: e => { edit.keep_days = +e.target.value; mark(); } }), h('span', { class: 'hint', style: 'font-weight:400' }, 'Geänderte und gelöschte Dateien bleiben so lange im Archiv der Cloud.'))),
          h('div', { class: 'sp' }), h('div', { class: 'row' }, rocker(edit.schedule_enabled, on => { edit.schedule_enabled = on; mark(); }, 'Automatisch jeden Tag in die Cloud sichern'), h('span', { class: 'nm' }, 'Automatisch jeden Tag in die Cloud sichern')))),
      h('details', { class: 'plate' }, h('summary', { class: 'nm', style: 'cursor:pointer' }, 'Cloud-Verbindung entfernen'), h('div', { class: 'sp' }),
        h('p', { class: 'hint' }, 'Löscht nur die Zugangsdaten und den Schlüssel von diesem Server. Die Dateien in der Cloud bleiben liegen. Zum Zurückholen brauchst du später deinen aufgeschriebenen Schlüssel.'),
        h('button', { class: 'btn stop sm', disabled: j.running, onclick: async () => { if (await confirmBox('Cloud-Verbindung entfernen?', 'Zugangsdaten und Schlüssel werden von diesem Server gelöscht. Hast du den Schlüssel aufgeschrieben? Ohne ihn sind die Backups in der Cloud nicht mehr lesbar.', 'Entfernen')) { try { await api('/api/cloud/disconnect', { confirm: true }); toast('Entfernt.'); key = ''; refresh(); } catch (e) { fail(e); } } } }, 'Verbindung entfernen')));
  }

  /* ----- Wiederherstellen aus der Cloud ----- */
  async function openRestore() {
    const R = { snap: 'current', path: '', sel: '', mode: 'folder', dest: '/restore/cloud', confirm: false, entries: [], versions: [], loading: true };
    const body = h('div', { class: 'stack' });
    const go = h('button', { class: 'btn blue', onclick: start }, 'Jetzt wiederherstellen');
    const d = dialog('Dateien aus der Cloud holen', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Schließen'), go]);
    async function load(p) {
      const my = R.seq = (R.seq || 0) + 1;                 // nur die neueste Antwort zählt
      R.loading = true; drawD();
      try { const r = await api('/api/cloud/browse?snapshot=' + R.snap + '&path=' + encodeURIComponent(p)); if (my !== R.seq) return; R.path = r.path; R.entries = r.entries; } catch (e) { if (my !== R.seq) return; fail(e); R.entries = []; }
      R.loading = false; drawD();
    }
    function drawD() {
      go.disabled = R.loading || (R.mode === 'original' && (!R.confirm || !R.sel));
      const crumbs = h('div', { class: 'crumbs' }, h('button', { onclick: () => load('') }, 'Alles'));
      let acc = ''; R.path.split('/').filter(Boolean).forEach(pp => { acc += (acc ? '/' : '') + pp; const a = acc; crumbs.append(h('span', null, '/'), h('button', { onclick: () => load(a) }, pp)); });
      const list = h('div', { style: 'max-height:260px;overflow:auto' }, ...(R.loading ? [h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Lade aus der Cloud …')] : R.entries.length ? R.entries.map(e => {
        const full = (R.path ? R.path + '/' : '') + e.name;
        return h('div', { class: 'li' }, icon(e.dir ? 'folder' : 'file'), e.dir ? h('button', { class: 'btn lnk grow', style: 'text-align:left;justify-content:flex-start', onclick: () => load(full) }, e.name) : h('span', { class: 'grow nm' }, e.name.replace(/\.rclonelink$/, ' (Verknüpfung)')),
          e.dir ? null : h('span', { class: 'hint hide-s' }, fmtB(e.size)), h('button', { class: 'btn sm ' + (R.sel === full ? 'blue' : 'grey'), onclick: () => { R.sel = full; drawD(); } }, R.sel === full ? 'Ausgewählt' : 'Auswählen'));
      }) : [h('div', { class: 'empty' }, 'Hier ist nichts.')]));
      const sel = h('select', { 'aria-label': 'Stand', onchange: e => { R.snap = e.target.value; R.sel = ''; load(''); } }, h('option', { value: 'current', selected: R.snap === 'current' }, 'Aktueller Stand (zuletzt hochgeladen)'),
        ...R.versions.map(v => h('option', { value: v, selected: R.snap === v }, 'Frühere Version vom ' + v.replace('_', ' ').replace(/(\d\d)(\d\d)(\d\d)$/, '$1:$2:$3'))));
      const dest = h('input', { type: 'text', value: R.dest, 'aria-label': 'Zielordner', oninput: e => { R.dest = e.target.value; } });
      body.replaceChildren(
        h('label', { class: 'field' }, h('span', null, 'Welcher Stand?'), sel, R.snap !== 'current' ? h('span', { class: 'hint', style: 'font-weight:400' }, 'Frühere Versionen enthalten nur die Dateien, die später geändert oder gelöscht wurden.') : null),
        h('div', { class: 'notice' }, h('b', null, 'Ausgewählt: '), R.sel ? '/' + R.sel : 'Alles in diesem Stand', R.sel ? h('button', { class: 'btn lnk', onclick: () => { R.sel = ''; drawD(); } }, 'Alles nehmen') : null),
        crumbs, list,
        h('div', { class: 'opt' + (R.mode === 'folder' ? ' sel' : ''), onclick: () => { R.mode = 'folder'; drawD(); } }, h('input', { type: 'radio', name: 'cm', checked: R.mode === 'folder', 'aria-label': 'In einen neuen Ordner' }),
          h('div', { class: 'grow' }, h('b', null, 'In einen neuen Ordner (sicher)'), h('div', { class: 'hint' }, 'Deine aktuellen Dateien bleiben unberührt.'), R.mode === 'folder' ? h('div', { class: 'row', style: 'margin-top:10px', onclick: e => e.stopPropagation() }, dest) : null)),
        h('div', { class: 'opt' + (R.mode === 'original' ? ' sel' : ''), onclick: () => { R.mode = 'original'; drawD(); } }, h('input', { type: 'radio', name: 'cm', checked: R.mode === 'original', 'aria-label': 'An den ursprünglichen Platz' }),
          h('div', { class: 'grow' }, h('b', null, 'An den ursprünglichen Platz'), h('div', { class: 'hint' }, 'Gleichnamige Dateien werden ersetzt. Dafür muss oben ein Ordner oder eine Datei ausgewählt sein.'),
            R.mode === 'original' ? h('label', { class: 'ck', style: 'margin-top:10px', onclick: e => e.stopPropagation() }, h('input', { type: 'checkbox', checked: R.confirm, onchange: e => { R.confirm = e.target.checked; drawD(); } }), 'Ich weiß, dass vorhandene Dateien überschrieben werden.') : null)));
    }
    async function start() {
      go.disabled = true;
      try { await api('/api/cloud/restore', { snapshot: R.snap, path: R.sel, mode: R.mode, dest: R.dest, confirm: R.confirm }); d.close(); toast('Wiederherstellung gestartet.', 'ok'); refresh(); } catch (e) { fail(e); drawD(); }
    }
    drawD();
    try { R.versions = (await api('/api/cloud/versions')).archive; } catch (e) { fail(e); }
    load('');
  }

  function draw() {
    if (!cs) { el.replaceChildren(h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Lade …')); return; }
    const rc = cs.rclone;
    if (!rc.installed) {
      const ins = rc.install || {};
      el.replaceChildren(h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Cloud-Backup: ein Hilfsprogramm fehlt noch'),
        h('p', { class: 'hint', style: 'margin-bottom:12px' }, 'Für das Cloud-Backup nutzt das ServerPanel das freie Programm rclone (Open Source, rclone.org). Es wird aus den Paketquellen deines Servers installiert und dauert etwa eine Minute.'),
        ins.state === 'running' ? h('div', { class: 'row' }, h('span', { class: 'spin' }), 'rclone wird installiert …') : h('button', { class: 'btn go', onclick: install }, icon('plus'), 'rclone jetzt installieren'),
        ins.state === 'failed' ? h('div', { class: 'notice bad', style: 'margin-top:12px' }, h('b', null, 'Das hat nicht geklappt: '), ins.error) : null));
      return;
    }
    el.replaceChildren(...(cs.connected ? [connectedView()] : [h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Backup in die Cloud'), h('p', { class: 'hint' }, 'Zusätzlich zur Festplatte kannst du eine Kopie in einem Cloud-Speicher ablegen. Sie ist verschlüsselt und wird schonend hochgeladen, damit deine Internetleitung nicht ausgelastet wird. Beides läuft unabhängig voneinander.')), connectForm()]));
    drawProg();
  }
  draw();
  return { el, update, dirty: () => !!(edit && cs && cs.connected && JSON.stringify(edit) !== JSON.stringify(cs.config)) };
}

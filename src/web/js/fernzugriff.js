/* Datei: web/js/fernzugriff.js – Oberfläche, Seite Fernzugriff: NetBird (Open Source). Sicherheit zuerst: nichts wird ins Internet geöffnet. */
/* ===================== Seite: Fernzugriff ===================== */
function ViewRemote(root) {
  const box = h('div', { class: 'stack' });
  const helpBtn = h('button', { class: 'btn grey', type: 'button', title: 'Anleitung', 'aria-label': 'Anleitung anzeigen', style: 'font-weight:800;min-width:42px', onclick: () => openHelp() }, '!');
  function openHelp() {
    const port = D && D.port ? D.port : 8080;
    const li = (...k) => h('li', { style: 'margin-bottom:8px' }, ...k);
    const d = dialog('Anleitung: Fernzugriff einrichten', h('div', { class: 'stack' },
      h('ol', { style: 'padding-left:20px;margin:0' },
        li(h('b', null, 'Anmelden: '), 'Hier im Panel „NetBird installieren“, dann „Mit NetBird-Konto anmelden“. Es erscheint ein Link. Öffne ihn, melde dich bei NetBird an (Google, GitHub …) und bestätige das Gerät. Danach erscheint hier eine Adresse wie 100.x.x.x. Einen Key brauchst du dafür nicht.'),
        li(h('b', null, 'Alternativ mit Setup-Key: '), 'Auf app.netbird.io „Peer to Peer“ → „Install with a setup key“ wählen. Dort steht netbird up --setup-key XXXX… Kopiere nur den Key. Im Panel unter „Manuell mit Setup-Key“ einfügen.'),
        li(h('b', null, 'Handy: '), 'NetBird-App aus dem Store, mit demselben Konto anmelden und einschalten.'),
        li(h('b', null, 'Panel benutzen: '), 'Im Browser deines Geräts http://100.x.x.x:' + port + ' öffnen. Die echte Adresse steht hier unter „Von unterwegs zugreifen“.')),
      h('div', null, h('a', { href: 'https://docs.netbird.io/get-started', target: '_blank', rel: 'noopener noreferrer' }, 'Offizielle Anleitung von NetBird (englisch)'), ' mit allen Einzelheiten.'),
      h('b', null, 'Gut zu wissen'),
      h('ul', { style: 'padding-left:20px;margin:0' },
        li(h('b', null, 'Von überall: '), 'Du musst nicht im selben WLAN oder Heimnetz sein. Es klappt auch unterwegs über Mobilfunk, solange NetBird auf deinem Gerät verbunden ist (mit demselben NetBird-Konto wie der Server).'),
        li(h('b', null, 'Feste Adresse: '), 'Die NetBird-Adresse (100.x.x.x) bleibt dem Server fest zugeordnet, auch nach Neustart oder wenn sich deine Internetadresse zu Hause ändert. Sie ändert sich nur, wenn du den Server aus NetBird entfernst und neu einbindest.'),
        li(h('b', null, 'Name statt Zahlen: '), 'Statt der Adresse geht auch der Name ' + ((D && D.st && D.st.fqdn) || 'MEINSERVER.netbird.cloud') + ', zum Beispiel http://' + ((D && D.st && D.st.fqdn) || 'MEINSERVER.netbird.cloud') + ':' + port + '. Der Name funktioniert nur, wenn NetBird auf dem Gerät verbunden ist.'),
        li(h('b', null, 'Kopieren-Knopf: '), 'Er kopiert nur den fertigen Befehl oder die Adresse in die Zwischenablage. Du fügst ihn auf deinem Gerät ins Terminal, in die SSH-App oder in die Adresszeile des Browsers ein. Das Panel verbindet sich dabei nicht selbst.')),
      h('b', null, 'Konsole (SSH) Schritt für Schritt'),
      h('ol', { style: 'padding-left:20px;margin:0' },
        li(h('b', null, 'NetBird an: '), 'Auf dem Gerät, mit dem du zugreifst, muss NetBird verbunden sein (App öffnen, Schalter an).'),
        li(h('b', null, 'Am Computer: '), 'Terminal öffnen (Windows: „Terminal“ oder „PowerShell“, Mac und Linux: „Terminal“). Den Befehl ssh BENUTZER@100.x.x.x eingeben. Der Befehl steht fertig hier unter „Konsole (SSH)“ mit Kopieren-Knopf. BENUTZER ist dein Benutzername auf dem Server, derselbe wie beim Anmelden im Panel.'),
        li(h('b', null, 'Am Handy: '), 'Eine SSH-App installieren (zum Beispiel Termius). Neuen Eintrag anlegen: Adresse = 100.x.x.x, Benutzer = dein Benutzername, Passwort = dein Passwort auf dem Server.'),
        li(h('b', null, 'Erstes Mal: '), 'Die Frage nach dem Fingerabdruck („Are you sure you want to continue connecting?“) mit yes bestätigen. Dann das Passwort eingeben. Beim Tippen erscheint nichts, das ist normal.')),
      h('b', null, 'Geht SSH nicht?'),
      h('ul', { style: 'padding-left:20px;margin:0' },
        li('Steht hier „Auf dem Server läuft kein SSH-Dienst“? Dann auf dem Server sudo apt install openssh-server ausführen.'),
        li('In der NetBird-Verwaltung (app.netbird.io, Access Control) muss es eine Regel von deinem Gerät zum Server geben, mit Protokoll „All“ oder „TCP 22“. Die Regel „Default“ passt schon.'),
        li('Ist die Firewall des Panels an, muss das Netz 100.64.0.0/10 erlaubt sein (siehe unten).'),
        li('Das Panel hält den NetBird-eigenen SSH-Server absichtlich aus. Es gilt das normale SSH mit Linux-Passwort, das ist einfacher und sicherer zu verstehen.')),
      h('div', { class: 'notice warn' }, 'Ist die Firewall an, erlaube das Netz 100.64.0.0/10. Teile Links und Setup-Keys mit niemandem.')),
      [h('button', { class: 'btn go', onclick: () => d.close() }, 'Verstanden')]);
  }
  root.append(head('Fernzugriff', 'Mit NetBird (Open Source, WireGuard) erreichst du den Server von unterwegs, auch die Konsole per SSH. Im Router wird nichts freigegeben, nur deine eigenen Geräte im NetBird-Netz kommen drauf.', helpBtn), box);
  let D = null, sig = '';
  const copyBtn = txt => h('button', { class: 'btn grey sm', onclick: async () => { try { await navigator.clipboard.writeText(txt); toast('Kopiert.', 'ok'); } catch (e) { toast('Kopieren ging nicht. Bitte von Hand markieren.', 'warn'); } } }, 'Kopieren');
  const row = (title, hint, ctl) => h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, title), hint ? h('div', { class: 'hint' }, hint) : null), ctl ? h('div', { class: 'ct' }, ctl) : null);
  async function load() {
    try {
      const r = await api('/api/nb'); const s = JSON.stringify(r);
      if (s !== sig && !anyDialogOpen()) { sig = s; D = r; render(); }
    } catch (e) { if (!D) box.replaceChildren(h('div', { class: 'hint' }, e.message)); }
  }
  let fastT = null;
  async function startLogin() {                                      // Hauptweg: Anmeldung mit dem NetBird-Konto, kein Key nötig
    try { await api('/api/nb/login', {}); } catch (e) { fail(e); return; }
    sig = ''; await load();
    clearInterval(fastT);
    fastT = setInterval(async () => { if (!document.getElementById('main') || !D || !D.login || D.login.state !== 'waiting') { clearInterval(fastT); sig = ''; load(); return; } await load(); }, 2500);
  }
  function connectDialog() {
    const key = h('input', { type: 'password', autocomplete: 'off', spellcheck: 'false', placeholder: 'Setup-Key', 'aria-label': 'Setup-Key' });
    const url = h('input', { type: 'text', autocomplete: 'off', spellcheck: 'false', placeholder: 'leer lassen = NetBird-Cloud', 'aria-label': 'Adresse des Management-Servers' });
    const body = h('div', { class: 'stack' }, h('p', null, 'Lege in der NetBird-Verwaltung (Cloud oder dein eigener Server) einen Setup-Key an. Am sichersten: „einmalig verwendbar“ und mit kurzer Gültigkeit. Der Key wird hier nicht gespeichert.'),
      h('label', { class: 'field' }, h('span', null, 'Setup-Key'), key), h('label', { class: 'field' }, h('span', null, 'Eigener Management-Server (nur https://, optional)'), url));
    const d = dialog('Mit NetBird verbinden', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: guardClick(async () => {
      try { await api('/api/nb/up', { key: key.value.trim(), url: url.value.trim() }); key.value = ''; d.close(); toast('Verbunden.', 'ok'); sig = ''; load(); } catch (e) { fail(e); }
    }) }, 'Verbinden')]);
  }
  function render() {
    if (!D) return;
    const st = D.st, nodes = [];
    nodes.push(h('details', { class: 'gmgroup' }, h('summary', { class: 'gh', style: 'cursor:pointer' }, 'Neu bei NetBird? Was ist das?'), h('div', { class: 'stack', style: 'padding:4px 18px 16px' }, h('div', null, 'NetBird baut ein privates, verschlüsseltes Netz nur zwischen deinen eigenen Geräten (Server, Handy, Computer). Jedes Gerät, das du mit demselben NetBird-Konto verbindest, erreicht den Server direkt, meist ohne Umweg über fremde Server (WireGuard, Peer-to-Peer). Im Router musst du keinen Port öffnen.'), h('div', null, 'Es ist kein klassisches VPN, über das dein ganzer Internetverkehr läuft: Nur der Weg zu deinen eigenen Geräten geht darüber. Das Verschlüsseln übernehmen deine Geräte selbst. Preise und Bedingungen stehen bei NetBird.'), h('div', null, 'Wichtig: NetBird muss auf dem Gerät eingeschaltet sein, mit dem du zugreifst. Ist es aus, kommt niemand an den Server. Das ist gewollt und macht es sicherer.'), h('div', null, h('a', { href: 'https://docs.netbird.io/get-started', target: '_blank', rel: 'noopener noreferrer' }, 'Offizielle Anleitung von NetBird (englisch)')))));
    nodes.push(h('div', { class: 'notice' }, h('b', null, 'Sicherheit: '), 'Es gibt nur den Weg über das verschlüsselte NetBird-Netz. Öffne weder das Panel noch SSH zusätzlich im Router. Lege in NetBird fest (Zugriffsregeln), welche Geräte den Server erreichen dürfen, und benutze Setup-Keys nur einmal.'));
    if (!D.installed) {
      nodes.push(h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, '1. NetBird installieren'), row('NetBird-Programm', 'Lädt das offizielle Programm von GitHub (netbirdio/netbird), prüft die Prüfsumme und richtet den Dienst ein. Der Dienst läuft als Administrator, das braucht NetBird für die Netzwerkkarte.',
        h('button', { class: 'btn blue sm', onclick: guardClick(async () => { if (!await confirmBox('NetBird installieren?', 'Es wird ein Dienst eingerichtet, der als Administrator läuft und eine Netzwerkkarte „wt0“ anlegt.', 'Installieren', 'blue')) return; try { toast('Wird heruntergeladen …', 'info'); await api('/api/nb/install', {}); toast('NetBird ist installiert.', 'ok'); sig = ''; load(); } catch (e) { fail(e); } }) }, 'Installieren'))));
    } else {
      const up = !!(st && st.daemon && st.mgm && st.ip);
      nodes.push(h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Verbindung', h('span', { style: 'margin-left:auto;font-weight:500;color:var(--ink3);font-size:13px' }, D.version || '')),
        row(up ? 'Verbunden' : 'Nicht verbunden', up ? 'Adresse im NetBird-Netz: ' + st.ip + (st.fqdn ? ' (' + st.fqdn + ')' : '') + ' · Geräte online: ' + st.peers_up + ' von ' + st.peers_total : (st && !st.daemon ? 'Der NetBird-Dienst antwortet nicht: ' + (st.text || '') : 'Verbinde den Server mit deinem NetBird-Netz.'),
          up ? h('button', { class: 'btn grey sm', onclick: guardClick(async () => { if (!await confirmBox('Verbindung trennen?', 'Du erreichst den Server dann nicht mehr von außen.', 'Trennen')) return; try { await api('/api/nb/down', {}); toast('Getrennt.', 'ok'); sig = ''; load(); } catch (e) { fail(e); } }) }, 'Trennen') : D.login && D.login.state === 'waiting' ? null : h('button', { class: 'btn blue sm', onclick: guardClick(startLogin) }, 'Mit NetBird-Konto anmelden'))));
      nodes.push(h('details', { class: 'gmgroup', open: up ? '' : null }, h('summary', { class: 'gh', style: 'cursor:pointer' }, 'Anmeldung läuft ab? Ablaufzeit einstellen'), h('div', { class: 'stack', style: 'padding:4px 18px 16px' },
        h('div', null, 'Steht in der NetBird-Verwaltung „Login required“, ist die Anmeldung dieses Servers abgelaufen. Das regelt dein NetBird-Konto, nicht das Panel. Standard sind 24 Stunden. Du kannst die Zeit verlängern (1 Stunde bis 180 Tage) oder das Ablaufen ganz ausschalten.'),
        h('ol', { style: 'padding-left:20px;margin:0' },
          h('li', { style: 'margin-bottom:8px' }, h('b', null, 'Nur für diesen Server:'), ' ', 'In der NetBird-Verwaltung unter „Peers“ den Server öffnen und „Session Expiration“ ausschalten. Dann läuft nur dieser Server nie ab.'),
          h('li', { style: 'margin-bottom:8px' }, h('b', null, 'Für alle Geräte:'), ' ', 'In der NetBird-Verwaltung „Settings“ → „Authentication“ öffnen. Bei „Peer Session Expiration“ die Zeit ändern oder den Schalter ausschalten.'),
          h('li', null, h('b', null, 'Abgelaufen?'), ' ', 'Einmal neu anmelden („Mit NetBird-Konto anmelden“). Danach gilt die neue Einstellung.')),
        h('div', { class: 'hint' }, 'Mit Setup-Key verbundene Geräte laufen nie ab. Das Panel ändert nichts im NetBird-Konto und braucht dafür keinen Zugangsschlüssel (Token).'),
        h('div', null, h('a', { href: 'https://app.netbird.io', target: '_blank', rel: 'noopener noreferrer' }, 'NetBird-Verwaltung öffnen'), ' · ', h('a', { href: 'https://docs.netbird.io/manage/settings/enforce-periodic-user-authentication', target: '_blank', rel: 'noopener noreferrer' }, 'Anleitung von NetBird (englisch)')))));
      if (!up) {
        const lg = D.login || {};
        if (lg.state === 'waiting') nodes.push(h('div', { class: 'notice' }, h('b', null, 'Anmeldung läuft. '), lg.url ? 'Öffne diesen Link, melde dich bei NetBird an und bestätige das Gerät. Diese Seite erkennt die Verbindung selbst.' : 'Der Anmelde-Link wird geholt …',
          lg.url ? h('div', { class: 'row wrap', style: 'gap:8px;margin-top:10px' }, h('a', { class: 'btn go sm', href: lg.url, target: '_blank', rel: 'noopener noreferrer' }, 'Anmeldeseite öffnen'), copyBtn(lg.url)) : h('div', { style: 'margin-top:8px' }, h('span', { class: 'spin' })),
          h('div', { class: 'hint', style: 'margin-top:8px' }, 'Der Link gilt nur für dich und wird nicht gespeichert. Teile ihn mit niemandem. Er verfällt nach etwa ' + Math.ceil(lg.left / 60) + ' Minuten.'),
          h('div', { style: 'margin-top:8px' }, h('button', { class: 'btn grey sm', onclick: guardClick(async () => { try { await api('/api/nb/login/cancel', {}); sig = ''; load(); } catch (e) { fail(e); } }) }, 'Abbrechen'))));
        else if (lg.state === 'fail') nodes.push(h('div', { class: 'notice warn' }, lg.msg || 'Die Anmeldung hat nicht geklappt.'));
        nodes.push(h('details', { class: 'gmgroup' }, h('summary', { class: 'gh', style: 'cursor:pointer' }, 'Manuell mit Setup-Key'), row('Setup-Key', 'Für Fälle ohne Browser oder mit eigenem Management-Server: Key in der NetBird-Verwaltung anlegen und hier einfügen.', h('button', { class: 'btn grey sm', onclick: connectDialog }, 'Mit Setup-Key verbinden'))));
      }
      if (up) {
        const proto = D.tls ? 'https' : 'http';
        const url = proto + '://' + st.ip + ':' + D.port, ssh = 'ssh BENUTZER@' + st.ip;
        nodes.push(h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Von unterwegs zugreifen'),
          row('Panel', 'Öffne das Panel im Browser, wenn dein Gerät im selben NetBird-Netz ist: ' + url + (D.tls ? '' : ' (der Weg ist durch NetBird verschlüsselt)'), h('div', { class: 'row', style: 'gap:8px' }, h('a', { class: 'btn grey sm', href: url, target: '_blank', rel: 'noopener' }, 'Öffnen'), copyBtn(url))),
          row('Konsole (SSH)', D.sshd ? 'Auf dem Server läuft SSH. Verbinde dich von einem Gerät im NetBird-Netz: ' + ssh + ' (BENUTZER = dein Linux-Benutzer auf dem Server). Schritt für Schritt: Knopf „!“ oben.' : 'Auf dem Server läuft kein SSH-Dienst (ssh). Installiere „openssh-server“, dann geht die Konsole über ' + ssh + '.', D.sshd ? copyBtn(ssh) : null)));
        if (D.fw) nodes.push(h('div', { class: 'notice warn' }, h('b', null, 'Die Firewall des Panels ist an. '), 'Sie lässt Verbindungen über die NetBird-Karte „wt0“ nur durch, wenn eine passende Regel besteht (Adressen 100.64.0.0/10 als „bestimmte Adresse“). Sonst kommst du von außen nicht drauf. Prüfe das im Bereich Netzwerk.'));
        if (st.peers && st.peers.length) nodes.push(h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Geräte im Netz'), ...st.peers.map(p => h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, p.name || p.ip), h('div', { class: 'hint' }, p.ip)), h('div', { class: 'ct' }, h('span', { class: 'chip ' + (p.status === 'Connected' ? 'ok' : '') }, p.status === 'Connected' ? 'online' : p.status || '–'))))));
      }
      nodes.push(h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Entfernen'), row('NetBird entfernen', 'Trennt die Verbindung, stoppt den Dienst und löscht das Programm.', h('button', { class: 'btn grey sm', onclick: guardClick(async () => { if (!await confirmBox('NetBird entfernen?', 'Du erreichst den Server dann nicht mehr von außen.', 'Entfernen')) return; try { await api('/api/nb/remove', {}); toast('Entfernt.', 'ok'); sig = ''; load(); } catch (e) { fail(e); } }) }, 'Entfernen'))));
    }
    box.replaceChildren(...nodes);
  }
  load();
  return { poll: () => { if (!anyDialogOpen()) load(); }, interval: 10000, stop: () => { clearInterval(fastT); } };
}

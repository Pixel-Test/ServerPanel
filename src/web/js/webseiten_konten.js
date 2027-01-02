// Datei: web/js/webseiten_konten.js
// Webseiten: Konten bei Anbietern (Tunnel: Cloudflare, ngrok, Tailscale; Domain: IONOS, GoDaddy, Strato), mehrere je Anbieter, mit Anleitung (!)
const KP = {
  cloudflare: { name: 'Cloudflare', kind: 'tunnel', text: 'Tunnel mit HTTPS. Deine Domain muss bei Cloudflare liegen. Das Panel richtet alles selbst ein.' },
  ngrok: { name: 'ngrok', kind: 'tunnel', text: 'Tunnel mit fester Adresse (auch im kostenlosen Konto).' },
  tailscale: { name: 'Tailscale', kind: 'tunnel', text: 'Funnel: eine öffentliche Adresse der Form name.dein-tailnet.ts.net.' },
  ionos: { name: 'IONOS', kind: 'dns', text: 'Deine Domain bei IONOS zeigt auf den Server. Das Panel setzt den Eintrag selbst.' },
  godaddy: { name: 'GoDaddy', kind: 'dns', text: 'Deine Domain bei GoDaddy zeigt auf den Server. Das Panel setzt den Eintrag selbst.' },
  strato: { name: 'Strato', kind: 'dns', text: 'Strato kennt nur DynDNS: Das Panel meldet deine Adresse dort an und hält sie aktuell.' }
};
function kpSteps(prov) {                                       // Anleitung (!): wo man Schlüssel bekommt und was zu tun ist
  const ol = (...li) => h('ol', { class: 'steps', style: 'margin-top:8px' }, ...li.map(x => h('li', null, x)));
  const router = 'Im Router musst du Port 80 und 443 an diesen Server weiterleiten (Portfreigabe). Danach schaltest du bei der Webseite unter „Sicherheit“ HTTPS ein.';
  if (prov === 'cloudflare') return cfSteps();
  if (prov === 'ngrok') return ol('Lege auf ngrok.com ein Konto an (kostenlos).', 'Auf dashboard.ngrok.com unter „Domains“ eine Domain erstellen (das Gratis-Konto bekommt eine feste Adresse wie name.ngrok-free.app). Diese Adresse brauchst du unten.', 'Unter „Your Authtoken“ den Authtoken kopieren.', 'ngrok muss auf dem Server installiert sein: Anleitung für Linux auf ngrok.com/download (nach der Installation meldet ngrok sich hier als „bereit“).', 'Authtoken und Adresse unten einfügen. Das Panel startet den Tunnel als eigenen, abgeschotteten Dienst. Im Router ist nichts nötig.');
  if (prov === 'tailscale') return ol('Tailscale muss auf dem Server installiert sein: tailscale.com/download (Linux). Das Panel startet für dieses Konto eine eigene, getrennte Tailscale-Instanz.', 'In der Tailscale-Verwaltung (login.tailscale.com) unter „DNS“ „HTTPS-Zertifikate“ aktivieren.', 'Unter „Access controls“ Funnel erlauben (dort gibt es einen Knopf „Funnel aktivieren“).', 'Unter „Settings“, „Keys“ einen „Auth key“ erzeugen und kopieren (beginnt mit tskey-).', 'Die Adresse besteht aus Gerätename, Tailnet-Name und .ts.net, zum Beispiel mein-server.tail1234.ts.net. Der Tailnet-Name steht unter „DNS“. Der erste Teil (mein-server) wird der Gerätename und darf in deinem Tailscale noch nicht vergeben sein.', 'Auth-Key und Adresse unten einfügen. Im Router ist nichts nötig.');
  if (prov === 'ionos') return ol('Deine Domain liegt bei IONOS und nutzt die IONOS-Nameserver.', 'Öffne developer.hosting.ionos.de, melde dich an und erzeuge unter „API-Schlüssel“ einen Schlüssel für die DNS-Schnittstelle.', 'Kopiere ihn in der Form „Präfix.Schlüssel“ (mit dem Punkt in der Mitte) und füge ihn unten ein.', router);
  if (prov === 'godaddy') return ol('Deine Domain liegt bei GoDaddy und nutzt die GoDaddy-Nameserver.', 'Öffne developer.godaddy.com/keys und wähle „Create New API Key“ mit der Umgebung „Production“.', 'Kopiere „Key“ und „Secret“ in die beiden Felder unten. Hinweis: GoDaddy gibt die Schnittstelle nur für Konten mit mindestens 10 Domains oder mit Domain-Pro-Tarif frei.', router);
  return ol('Strato hat keine echte DNS-Schnittstelle, nur DynDNS. Das genügt, um eine Adresse auf deinen Anschluss zeigen zu lassen.', 'Im Strato-Kundenservice: „Domains“, „Domainverwaltung“, bei der Domain „DNS-Einstellungen“ bzw. „DynDNS“ und dort DynDNS für die gewünschte Adresse (zum Beispiel www.meine-domain.de) einschalten.', 'Strato zeigt dort einen Benutzernamen (meist die Domain) und ein DynDNS-Passwort an. Beide trägst du unten ein.', 'Strato ändert nur den Eintrag der freigeschalteten Adresse. Eine weitere Adresse brauchst du als weiteres Konto.', router);
}
function kpHelp(prov) {                                         // aufklappbare Anleitung mit „!“
  return h('details', { class: 'kp-help' }, h('summary', { style: 'cursor:pointer;font-weight:600' }, h('span', { class: 'chip info', style: 'margin-right:8px;font-weight:800' }, '!'), 'Anleitung: Zugang zu ' + KP[prov].name + ' einrichten'), kpSteps(prov));
}
function kpChoose(onPick, D, cb, preId, close) {                                     // Auswahl des Anbieters
  const card = p => h('button', { class: 'btn grey', type: 'button', style: 'text-align:left;height:auto;padding:12px 14px;display:block;white-space:normal;border-radius:14px', onclick: () => onPick(p) }, h('b', null, KP[p].name), h('div', { class: 'hint', style: 'margin-top:4px;font-weight:400' }, KP[p].text));
  const grid = list => h('div', { style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-top:8px' }, ...list.map(card));
  const have = D ? D.tunnel.konten.filter(k => k.prov === 'cloudflare' || k.kind === 'dns') : [];
  const old = have.length ? h('div', null, h('b', null, 'Vorhandenes Konto benutzen'), h('div', { class: 'hint' }, 'Eine weitere Adresse über ein Konto, das schon eingerichtet ist.'),
    h('div', { style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-top:8px' }, ...have.map(k => h('button', { class: 'btn grey', type: 'button', style: 'text-align:left;height:auto;padding:12px 14px;display:block;white-space:normal;border-radius:14px', onclick: () => { close(); if (k.prov === 'cloudflare') cfConnect(D.sites, preId, cb, D.tunnel.konten.filter(x => x.prov === 'cloudflare'), k.id); else dnsConnect(D, k.id, cb, preId); } }, h('b', null, k.label), h('div', { class: 'hint', style: 'margin-top:4px;font-weight:400' }, k.name + (k.hosts.length ? ', ' + k.hosts.length + ' Adresse' + (k.hosts.length > 1 ? 'n' : '') : '')))))) : null;
  return h('div', { class: 'stack' }, old,
    h('div', null, h('b', null, 'Neues Konto: Tunnel, ohne Router-Einstellungen'), h('div', { class: 'hint' }, 'Besucher kommen über den Anbieter zu dir. Gut bei Mobilfunk oder DS-Lite.'), grid(['cloudflare', 'ngrok', 'tailscale'])),
    h('div', null, h('b', null, 'Neues Konto: Domain-Anbieter, Domain zeigt auf deinen Server'), h('div', { class: 'hint' }, 'Dafür müssen im Router Port 80 und 443 zu diesem Server offen sein.'), grid(['ionos', 'godaddy', 'strato'])));
}
function kontoAdd(D, cb, preId) {                               // „Konto hinzufügen“: erst Anbieter wählen, dann Zugangsdaten
  const area = h('div', { class: 'stack' });
  let dlg = null;
  const sites = D.sites;
  const v = { prov: '', label: '', a: '', b: '', host: '', id: preId || (sites[0] && sites[0].id) };
  const inp = (label, key, opt) => h('label', { class: 'field' }, h('span', null, label), h('input', Object.assign({ type: 'text', autocomplete: 'off', spellcheck: 'false', oninput: e => { v[key] = e.target.value; } }, opt || {})));
  const sec = (label, key, ph) => inp(label, key, { type: 'password', placeholder: ph || '' });
  function pick(p) {
    if (p === 'cloudflare') { dlg.close(); return cfConnect(sites, preId, cb, D.tunnel.konten.filter(k => k.prov === 'cloudflare'), ''); }
    v.prov = p; v.label = ''; v.a = ''; v.b = ''; v.host = '';
    const kind = KP[p].kind, miss = kind === 'tunnel' && !D.tunnel.progs[p];
    const f = [];
    f.push(h('div', { class: 'row', style: 'gap:8px;align-items:center' }, h('button', { class: 'btn grey sm', type: 'button', onclick: () => { v.prov = ''; area.replaceChildren(kpChoose(pick, D, cb, preId, () => dlg.close())); setBtn(); } }, '← Anbieter'), h('b', null, KP[p].name)));
    if (miss) f.push(h('div', { class: 'notice warn' }, h('b', null, KP[p].name + ' ist auf diesem Server noch nicht installiert. '), 'Installiere es zuerst (siehe Anleitung), dann geht es hier weiter.'));
    f.push(kpHelp(p));
    f.push(inp('Name für dieses Konto (damit du mehrere unterscheiden kannst)', 'label', { placeholder: KP[p].name + ' privat', maxlength: 40 }));
    if (kind === 'tunnel') {
      if (sites.length > 1) f.push(h('label', { class: 'field' }, h('span', null, 'Webseite'), h('select', { 'aria-label': 'Webseite', onchange: e => { v.id = e.target.value; } }, ...sites.map(s => h('option', { value: s.id, selected: s.id === v.id }, s.name)))));
      f.push(inp(p === 'ngrok' ? 'Adresse (deine ngrok-Domain)' : 'Adresse (Gerätename.Tailnet.ts.net)', 'host', { placeholder: p === 'ngrok' ? 'name.ngrok-free.app' : 'mein-server.dein-tailnet.ts.net' }));
      f.push(sec(p === 'ngrok' ? 'ngrok-Authtoken' : 'Tailscale-Auth-Key', 'a', p === 'ngrok' ? 'Authtoken hier einfügen' : 'tskey-auth-…'));
    } else if (p === 'ionos') f.push(sec('IONOS-API-Schlüssel', 'a', 'Präfix.Schlüssel'));
    else if (p === 'godaddy') { f.push(inp('Key', 'a', { type: 'password' })); f.push(sec('Secret', 'b')); }
    else { f.push(inp('DynDNS-Benutzername (meist die Domain)', 'a', { placeholder: 'meine-domain.de' })); f.push(sec('DynDNS-Passwort', 'b')); }
    f.push(h('div', { class: 'hint' }, 'Der Zugang wird nur für root lesbar auf dem Server gespeichert und nie angezeigt.'));
    area.replaceChildren(...f); setBtn();
  }
  const go = h('button', { class: 'btn go', onclick: guardClick(async () => {
    if (!v.prov) return;
    const t = KP[v.prov].kind === 'tunnel';
    if (!v.a.trim() || (t && !v.host.trim()) || (['godaddy', 'strato'].includes(v.prov) && !v.b.trim())) return toast('Bitte alle Felder ausfüllen.', 'bad');
    try {
      toast('Wird eingerichtet …', 'info');
      const r = await api('/api/web/konto_add', { prov: v.prov, label: v.label.trim(), a: v.a.trim(), b: v.b.trim(), host: v.host.trim(), id: v.id });
      dlg.close();
      if (t) { toast(r.active ? 'Verbunden: ' + v.host.trim() + ' ist über ' + KP[v.prov].name + ' erreichbar.' : 'Angelegt, aber der Tunnel läuft noch nicht. Sieh ins Protokoll.', r.active ? 'ok' : 'warn'); if (cb) cb(); }
      else { toast('Konto gespeichert. Jetzt die Adresse verbinden.', 'ok'); if (cb) cb(); dnsConnect(D, r.konto, cb, v.id, v.prov); }
    } catch (e) { fail(e); }
  }) }, 'Konto verbinden');
  function setBtn() { go.style.display = v.prov ? '' : 'none'; }
  area.replaceChildren(kpChoose(pick, D, cb, preId, () => dlg.close())); setBtn();
  dlg = dialog('Konto hinzufügen', area, [h('button', { class: 'btn grey', onclick: () => dlg.close() }, 'Abbrechen'), go]);
}
function dnsConnect(D, kid, cb, preId, prov) {                         // Adresse über ein Domain-Konto auf den Server zeigen lassen
  const k = D.tunnel.konten.find(x => x.id === kid) || { label: '', prov: prov || 'ionos' };
  const v = { id: preId || (D.sites[0] && D.sites[0].id), hostname: '' };
  const sel = D.sites.length > 1 ? h('label', { class: 'field' }, h('span', null, 'Webseite'), h('select', { 'aria-label': 'Webseite', onchange: e => { v.id = e.target.value; } }, ...D.sites.map(s => h('option', { value: s.id, selected: s.id === v.id }, s.name)))) : null;
  const d = dialog('Adresse über ' + (KP[k.prov] || KP.ionos).name + ' verbinden', h('div', { class: 'stack' },
    h('p', null, 'Das Panel setzt bei ' + (KP[k.prov] || KP.ionos).name + ' den Eintrag so, dass die Adresse auf den öffentlichen Anschluss dieses Servers zeigt, und hält ihn aktuell, wenn sich die Adresse deines Anschlusses ändert.'),
    sel, h('label', { class: 'field' }, h('span', null, 'Adresse, unter der die Seite erreichbar sein soll'), h('input', { type: 'text', placeholder: 'www.meine-domain.de', oninput: e => { v.hostname = e.target.value; } })),
    h('div', { class: 'hint' }, 'Die öffentliche Adresse wird über api.ipify.org ermittelt. Bei Mobilfunk oder DS-Lite geht das nicht, nimm dann einen Tunnel.')),
    [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Später'), h('button', { class: 'btn go', onclick: guardClick(async () => {
      if (!v.hostname.trim()) return toast('Bitte die Adresse eingeben.', 'bad');
      try {
        const r = await api('/api/web/dns_connect', { konto: kid, id: v.id, hostname: v.hostname.trim() });
        d.close(); toast(r.msg + ' ' + v.hostname.trim() + ' zeigt jetzt auf ' + r.ip + '.', 'ok');
        const dd = dialog('Fast fertig: Router und HTTPS', h('div', { class: 'stack' }, h('p', null, v.hostname.trim() + ' zeigt jetzt auf ' + r.ip + '. Es kann einige Minuten dauern, bis das überall bekannt ist.'),
          h('ol', { class: 'steps' }, h('li', null, 'Leite im Router Port 80 und 443 an diesen Server weiter.'), h('li', null, 'Öffne die Webseite, dann „Sicherheit“, und schalte HTTPS ein (kostenloses Zertifikat von Let’s Encrypt).')),
          h('div', { class: 'hint' }, 'Firewall des Servers: Port 80 ' + (r.fw && r.fw.http === 'no' ? 'blockiert' : 'frei') + ', Port 443 ' + (r.fw && r.fw.https === 'no' ? 'blockiert' : 'frei') + '.')), [h('button', { class: 'btn go', onclick: () => dd.close() }, 'Verstanden')]);
        if (cb) cb();
      } catch (e) { fail(e); }
    }) }, 'Verbinden')]);
}
function kontoRow(D, k, cb) {                                    // eine Zeile je Konto
  const t = k.kind === 'tunnel';
  const bad = t ? !k.active : !!k.err;
  const stateTxt = t ? (!k.prog ? 'Programm fehlt' : k.active ? 'läuft' : 'läuft nicht') : (k.err ? 'Fehler beim Abgleich' : k.hosts.length ? 'verbunden' : 'noch keine Adresse');
  const lbl = h('div', { class: 'lb' }, h('div', { class: 'row wrap', style: 'gap:8px;align-items:center' }, lamp(bad || !k.prog ? 'warn' : k.hosts.length ? 'ok' : 'info'), h('b', null, k.label), h('span', { class: 'chip' }, k.name), h('span', { class: 'chip ' + (bad ? 'warn' : 'ok') }, stateTxt)),
    k.hosts.length ? h('div', { class: 'row wrap', style: 'gap:6px;margin-top:8px' }, ...k.hosts.map(x => h('a', { class: 'chip ' + (bad ? 'warn' : 'ok'), href: (t ? 'https://' : 'http://') + x.host, target: '_blank', rel: 'noopener noreferrer' }, '✓ ' + x.host + '  →  ' + x.name))) : null,
    !t && k.ip ? h('div', { class: 'hint', style: 'margin-top:6px' }, 'Zeigt auf ' + k.ip + (k.at ? ', zuletzt abgeglichen ' + new Date(k.at * 1000).toLocaleString(LOC()) : '') + '.') : null,
    k.err ? h('div', { class: 'hint', style: 'margin-top:6px;color:var(--bad,#c0392b)' }, k.err) : null);
  const acts = [];
  if (k.prov === 'cloudflare') acts.push(h('button', { class: k.hosts.length ? 'btn grey sm' : 'btn go sm', disabled: !D.sites.length || !D.tunnel.installed, onclick: () => cfConnect(D.sites, null, cb, D.tunnel.konten.filter(x => x.prov === 'cloudflare'), k.id) }, 'Adresse hinzufügen …'));
  if (!t) {
    acts.push(h('button', { class: k.hosts.length ? 'btn grey sm' : 'btn go sm', disabled: !D.sites.length, onclick: () => dnsConnect(D, k.id, cb) }, 'Adresse hinzufügen …'));
    if (k.hosts.length) acts.push(h('button', { class: 'btn grey sm', onclick: guardClick(async () => { try { const r = await api('/api/web/dns_sync', { id: k.id }); toast(r.msg, 'ok'); cb(); } catch (e) { fail(e); cb(); } }) }, 'Jetzt abgleichen'));
  } else if (k.set) acts.push(h('button', { class: 'btn grey sm', onclick: guardClick(async () => { try { const r = await api('/api/web/tunnel_log', { konto: k.id }); const dd = dialog('Protokoll: ' + k.label, h('div', { class: 'stack' }, h('div', { class: 'hint' }, r.active ? 'Der Tunnel-Dienst läuft.' : 'Der Tunnel-Dienst läuft NICHT.'), h('pre', { class: 'logbox well', style: 'max-height:320px;white-space:pre-wrap;word-break:break-all' }, r.lines.length ? r.lines.join('\n') : 'Keine Meldungen.')), [h('button', { class: 'btn go', onclick: () => dd.close() }, 'Schließen')]); } catch (e) { fail(e); } }) }, 'Protokoll'));
  acts.push(h('button', { class: 'btn grey sm', onclick: guardClick(async () => {
    if (!await confirmBox('Konto entfernen?', '„' + k.label + '“ wird hier entfernt: Zugang, Dienst und Zuordnung. ' + (t ? 'Die Webseiten sind dann nicht mehr über diesen Tunnel erreichbar. ' : 'Die Einträge beim Anbieter bleiben bestehen. ') + 'Beim Anbieter selbst wird nichts gelöscht.', 'Entfernen')) return;
    try { await api('/api/web/konto_del', { id: k.id }); toast('Das Konto ist entfernt.', 'ok'); cb(); } catch (e) { fail(e); }
  }) }, 'Entfernen'));
  return h('div', { class: 'gmrow' }, lbl, h('div', { class: 'row wrap', style: 'gap:8px;justify-content:flex-end' }, ...acts));
}
function cfConnect(sites, preId, cb, kontenCF, preKonto) {      // Domain mit einem Klick über Cloudflare verbinden; mehrere Cloudflare-Konten möglich
  const kn = (kontenCF || []).filter(k => k.token || !k.manual);
  const v = { id: preId || (sites[0] && sites[0].id), hostname: '', token: '', label: '', remember: true, konto: preKonto === undefined ? (kn[0] ? kn[0].id : '') : preKonto };
  const sel = h('select', { 'aria-label': 'Webseite', onchange: e => { v.id = e.target.value; } }, ...sites.map(s => h('option', { value: s.id, selected: s.id === v.id }, s.name)));
  const ksel = h('select', { 'aria-label': 'Cloudflare-Konto', onchange: e => { v.konto = e.target.value; v.token = ''; v.label = ''; zones = []; drawTok(); loadZones(); } }, ...kn.map(k => h('option', { value: k.id, selected: k.id === v.konto }, k.label + (k.token ? '' : ' (Token fehlt)'))), h('option', { value: '', selected: !v.konto }, 'Neues Cloudflare-Konto'));
  const area = h('div', { class: 'stack' });
  let zones = [];
  const cur = () => kn.find(k => k.id === v.konto);
  const saved = () => !!(cur() && cur().token);
  function drawTok() {
    if (saved()) area.replaceChildren(h('div', { class: 'notice ok' }, h('b', null, 'Der Token von „' + cur().label + '“ ist gespeichert. '), 'Du musst nichts einfügen, nur die Adresse eintragen.'),
      zones.length ? h('div', { class: 'hint' }, 'Domains in diesem Cloudflare-Konto: ' + zones.join(', ') + '. Die Adresse muss zu einer davon gehören.') : null);
    else area.replaceChildren(h('details', { open: !v.konto }, h('summary', { style: 'cursor:pointer;font-weight:600' }, h('span', { class: 'chip info', style: 'margin-right:8px;font-weight:800' }, '!'), 'Anleitung: Cloudflare-Token erstellen (einmalig, etwa 3 Minuten)'), cfSteps(), h('div', { class: 'hint' }, 'Mit „Alle Domains“ genügt dieser eine Token für alle Webseiten und Domains dieses Cloudflare-Kontos.')),
      v.konto ? null : h('label', { class: 'field' }, h('span', null, 'Name für dieses Konto (damit du mehrere unterscheiden kannst)'), h('input', { type: 'text', maxlength: 40, placeholder: 'Cloudflare Firma', oninput: e => { v.label = e.target.value; } })),
      h('label', { class: 'field' }, h('span', null, 'Cloudflare-API-Token'), h('input', { type: 'password', autocomplete: 'off', spellcheck: 'false', placeholder: 'Token hier einfügen', oninput: e => { v.token = e.target.value; } })),
      h('label', { class: 'ck' }, h('input', { type: 'checkbox', checked: v.remember, onchange: e => { v.remember = e.target.checked; } }), h('span', null, 'Token auf diesem Server merken (nur für root lesbar), damit ich ihn bei der nächsten Webseite nicht wieder einfügen muss')));
  }
  function loadZones() { if (saved()) api('/api/web/cf_zones', { konto: v.konto }).then(r => { zones = r.zones || []; drawTok(); }).catch(() => { }); }
  drawTok(); loadZones();
  const body = h('div', { class: 'stack' }, h('p', null, 'Das ServerPanel richtet bei Cloudflare alles selbst ein: Es legt den Tunnel an, trägt die Adresse in deine Domain ein und startet den Tunnel. Danach ist die Seite unter dieser Adresse mit HTTPS erreichbar, ohne Router-Einstellungen.'),
    kn.length ? h('label', { class: 'field' }, h('span', null, 'Cloudflare-Konto'), ksel) : null,
    sites.length > 1 ? h('label', { class: 'field' }, h('span', null, 'Webseite'), sel) : null,
    h('label', { class: 'field' }, h('span', null, 'Adresse, unter der die Seite erreichbar sein soll'), h('input', { type: 'text', placeholder: 'www.meine-seite.de', oninput: e => { v.hostname = e.target.value; } })), area);
  const d = dialog('Domain mit Cloudflare verbinden', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: guardClick(async () => {
    if (!v.hostname.trim() || (!saved() && !v.token.trim())) return toast(saved() ? 'Bitte die Adresse eingeben.' : 'Bitte Adresse und Token eingeben.', 'bad');
    try {
      toast('Wird bei Cloudflare eingerichtet …', 'info');
      const r = await api('/api/web/cf_connect', { id: v.id, hostname: v.hostname.trim(), konto: v.konto, label: v.label.trim(), token: saved() ? '' : v.token.trim(), remember: v.remember });
      d.close();
      if (r.healthy) toast('Fertig: ' + r.url.replace('https://', '') + ' ist verbunden und der Tunnel ist online.', 'ok'); else { toast('Eingerichtet, aber der Tunnel meldet sich noch nicht bei Cloudflare.', 'warn'); const dd = dialog('Der Tunnel ist noch nicht online', h('div', { class: 'stack' }, h('p', null, 'Bei Cloudflare ist alles angelegt, aber das Programm auf diesem Server hat sich noch nicht gemeldet (Status: ' + (r.status || 'unbekannt') + '). Meist hilft eine Minute Geduld. Sonst steht der Grund hier:'), h('pre', { class: 'logbox well', style: 'max-height:260px;white-space:pre-wrap;word-break:break-all' }, (r.log && r.log.length ? r.log.join('\n') : 'Keine Meldungen des Tunnel-Dienstes gefunden.')), h('div', { class: 'hint' }, 'Du kannst das Protokoll später unter „Webseiten“ bei „Verbindungen ins Internet“ ansehen.')), [h('button', { class: 'btn go', onclick: () => dd.close() }, 'Verstanden')]); }
      if (cb) cb();
    } catch (e) { fail(e); }
  }) }, 'Verbinden')]);
}

/* Datei: web/js/netzwerk.js – Oberfläche, Seite Netzwerk: Anschlüsse, Adressen, Firewall. */
/* ===================== Seite: Netzwerk ===================== */
function fwInit(box, sumEl) {                               // Firewall im Bereich Netzwerk
  let ST = null, edit = null, base = '', games = null, tick = null, lastSig = '';
  const SRC = { any: 'von überall', lan: 'nur Heimnetz', cidr: 'bestimmte Adresse' }, PRO = { tcp: 'TCP', udp: 'UDP', both: 'TCP und UDP' };
  const copy = c => JSON.parse(JSON.stringify(c)), key = () => JSON.stringify(edit);
  const dirty = () => ST && key() !== base;
  const rid = () => [...crypto.getRandomValues(new Uint8Array(4))].map(b => b.toString(16).padStart(2, '0')).join('');
  async function load(force) {
    try {
      const r = await api('/api/fw');
      const first = !ST; ST = r;
      if (first || (!dirty() && force !== false)) { edit = copy(r.cfg); base = key(); }
      if (ST.pending) startTick();
      const sg = JSON.stringify([ST.mode, ST.cfg, ST.applied, ST.listening, ST.counters, !!ST.pending, edit]);
      if (sg !== lastSig) { lastSig = sg; render(); }                 // nur neu zeichnen, wenn sich etwas geändert hat: sonst springt die Seite
      if (ST.cfg.enabled) sumEl.textContent = (ST.applied ? 'an' : 'eingestellt, aber nicht aktiv') + ' · ' + ST.cfg.rules.filter(x => x.on !== false).length + ' Regeln'; else sumEl.textContent = 'aus';
    } catch (e) { if (!ST) box.replaceChildren(h('div', { class: 'hint' }, e.message)); }
  }
  function startTick() {
    if (tick) return;
    tick = setInterval(() => { if (!ST || !ST.pending) { clearInterval(tick); tick = null; return; } ST.pending.left = Math.max(0, ST.pending.left - 1); const el = box.querySelector('.fwleft'); if (el) { el.textContent = ST.pending.left + ' s'; const b = box.querySelector('.fwpb i'); if (b) b.style.width = (ST.pending.left / ST.pending.wait * 100) + '%'; } if (ST.pending.left <= 0) setTimeout(() => load(true), 1500); }, 1000);
  }
  async function apply() {
    if (edit.enabled && !await confirmBox('Firewall anwenden?', 'Die Regeln gelten sofort. Du hast danach ' + ST.wait + ' Sekunden Zeit, auf dieser Seite zu bestätigen, dass du noch drauf kommst. Sonst wird alles automatisch zurückgesetzt.', 'Anwenden', 'blue')) return;
    try { ST = await api('/api/fw/save', edit); edit = copy(ST.cfg); base = key(); if (ST.pending) { startTick(); toast('Angewendet. Bitte bestätigen!', 'ok'); } else toast('Gespeichert.', 'ok'); render(); } catch (e) { fail(e); }
  }
  async function pend(op) {
    try { await api('/api/fw/' + op, {}); toast(op === 'confirm' ? 'Die Firewall bleibt.' : 'Zurückgesetzt.', 'ok'); await load(true); } catch (e) { fail(e); }
  }
  function ruleDialog(r, isNew) {
    const v = Object.assign({ id: rid(), name: '', ports: '', proto: 'tcp', src: 'any', cidr: '', action: 'accept', on: true }, r || {});
    const sel = (label, k, opts, after) => h('label', { class: 'field' }, h('span', null, label), (() => { const s = h('select', { 'aria-label': label, onchange: e => { v[k] = e.target.value; if (after) after(); } }, ...opts.map(([x, t]) => h('option', { value: x }, t))); s.value = v[k]; return s; })());
    const cidr = h('label', { class: 'field' }, h('span', null, 'Adresse oder Netz'), h('input', { type: 'text', value: v.cidr, placeholder: '192.168.1.20 oder 192.168.1.0/24', oninput: e => { v.cidr = e.target.value; } }));
    const sync = () => { cidr.style.display = v.src === 'cidr' ? '' : 'none'; };
    const body = h('div', { class: 'stack' }, h('label', { class: 'field' }, h('span', null, 'Name'), h('input', { type: 'text', maxlength: 40, value: v.name, placeholder: 'z. B. Minecraft', oninput: e => { v.name = e.target.value; } })),
      h('label', { class: 'field' }, h('span', null, 'Port(s)'), h('input', { type: 'text', value: v.ports, placeholder: '25565 oder 80,443 oder 25565-25570', oninput: e => { v.ports = e.target.value; } })),
      h('div', { class: 'gmcols', style: 'grid-template-columns:repeat(auto-fit,minmax(200px,1fr))' }, sel('Protokoll', 'proto', Object.entries(PRO)), sel('Wer darf?', 'src', Object.entries(SRC), sync), sel('Aktion', 'action', [['accept', 'Durchlassen'], ['drop', 'Blockieren']])), cidr,
      h('div', { class: 'hint' }, 'Tipp: „nur Heimnetz“ lässt nur Geräte in deinem Netzwerk (192.168.x.x, 10.x.x.x …) durch. „Blockieren“ sperrt die Adresse und gilt vor allen Durchlassen.'));
    sync();
    const d = dialog(isNew ? 'Regel hinzufügen' : 'Regel ändern', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: () => {
      if (!v.name.trim()) return toast('Bitte einen Namen eingeben.', 'bad');
      if (!/^[\d,\-\s]+$/.test(v.ports)) return toast('Bitte Ports so angeben: 22 oder 80,443 oder 25565-25570.', 'bad');
      const nv = Object.assign({}, v, { name: v.name.trim(), ports: v.ports.replace(/\s+/g, '') });
      const i = edit.rules.findIndex(x => x.id === nv.id); if (i >= 0) edit.rules[i] = nv; else edit.rules.push(nv);
      d.close(); render();
    } }, isNew ? 'Hinzufügen' : 'Übernehmen')]);
  }
  const addRule = (name, ports, proto, src) => { if (edit.rules.some(x => !x.raw && x.ports === ports && x.proto === proto && x.action === 'accept')) return toast('Dafür gibt es schon eine Regel.', 'warn'); edit.rules.push({ id: rid(), name, ports, proto, src: src || 'any', cidr: '', action: 'accept', on: true }); render(); };
  function render() {
    if (!ST) return;
    const nodes = [];
    const UFW = ST.mode === 'ufw';
    if (ST.mode === 'firewalld') {
      box.replaceChildren(h('div', { class: 'notice' }, h('b', null, 'Auf diesem Server läuft firewalld. '), 'Das ServerPanel zeigt nur an, dass sie ' + (ST.cfg.enabled ? 'aktiv ist' : 'nicht läuft') + '. Die Regeln stellst du auf dem Server mit „firewall-cmd“ ein.'));
      return;
    }
    if (!ST.installed) {
      nodes.push(h('div', { class: 'notice warn' }, h('b', null, 'Das Programm für die Firewall (nftables) fehlt. '), 'Installiere es mit einem Klick. Die Firewall ist erst danach einstellbar.', h('div', { style: 'margin-top:10px' }, ST.apt ? h('button', { class: 'btn blue', onclick: guardClick(async () => { try { await api('/api/fw/install', {}); toast('nftables ist installiert.', 'ok'); load(true); } catch (e) { fail(e); } }) }, 'nftables installieren') : h('span', { class: 'hint' }, 'Dieses System hat kein apt-get. Installiere nftables von Hand.'))));
      box.replaceChildren(...nodes); return;
    }
    if (ST.pending) nodes.push(h('div', { class: 'notice warn fwpend' }, h('div', { class: 'row wrap', style: 'gap:12px' }, h('div', { class: 'grow', style: 'min-width:220px' }, h('b', null, 'Bitte bestätigen: '), 'Kommst du noch auf diese Seite? Sonst wird die Firewall in ', h('b', { class: 'fwleft' }, ST.pending.left + ' s'), ' automatisch zurückgesetzt.'),
      h('button', { class: 'btn go', onclick: guardClick(() => pend('confirm')) }, 'Ja, behalten'), h('button', { class: 'btn grey', onclick: guardClick(() => pend('revert')) }, 'Zurücksetzen')), h('div', { class: 'fwpb gmprog' }, h('i', { style: 'width:' + (ST.pending.left / ST.pending.wait * 100) + '%' }))));
    const d0 = dirty(), stTxt = h('span', { class: 'grow hint', style: 'color:' + (d0 ? 'var(--warn)' : ST.cfg.enabled && ST.applied ? 'var(--ok)' : '') }, d0 ? '● Ungespeicherte Änderungen' : ST.cfg.enabled ? (ST.applied ? '✓ Firewall ist aktiv' : '○ eingestellt, aber nicht geladen') : 'Keine Änderungen');
    if (d0) nodes.push(h('div', { class: 'gmsave' }, stTxt, d0 ? h('button', { class: 'btn grey sm', onclick: () => { edit = copy(ST.cfg); base = key(); render(); } }, 'Verwerfen') : null, h('button', { class: 'btn go sm', disabled: !d0 || !!ST.pending, onclick: guardClick(apply) }, 'Anwenden')));
    nodes.push(h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Schutz', h('span', { class: 'chip ' + (ST.cfg.enabled && ST.applied ? 'ok' : ''), style: 'margin-left:auto' }, ST.cfg.enabled ? (ST.applied ? 'aktiv' : 'eingestellt, nicht geladen') : 'aus'), h('span', { class: 'chip info' }, UFW ? 'ufw' : 'nftables')),
      h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Firewall einschalten'), h('div', { class: 'hint' }, UFW ? 'Das ServerPanel steuert die Firewall ufw, die schon auf diesem Server ist. Alles, was von außen kommt, wird blockiert, außer es ist erlaubt. Regeln, die du dort von Hand angelegt hast, bleiben erhalten und stehen unten. Der Zugang zum ServerPanel (Port ' + ST.panel_port + ') und zu SSH (Port ' + ST.ssh_port + ') wird beim Einschalten automatisch erlaubt, damit du dich nie aussperrst.' : 'Alles, was von außen kommt, wird blockiert, außer es ist unten erlaubt. Laufende Verbindungen und dein Zugang bleiben bestehen. Die Firewall sitzt in einer eigenen Tabelle von nftables und stört andere Regeln nicht.')), h('div', { class: 'ct sw' }, rocker(edit.enabled, async on => { edit.enabled = on; render(); }, 'Firewall'))),
      UFW ? null : h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Ping erlauben'), h('div', { class: 'hint' }, 'Andere Geräte dürfen prüfen, ob der Server antwortet.')), h('div', { class: 'ct sw' }, rocker(edit.ping, async on => { edit.ping = on; render(); }, 'Ping'))),
      UFW ? null : h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'ServerPanel und SSH nur im Heimnetz'), h('div', { class: 'hint' }, 'Zugang (Port ' + ST.panel_port + ' und SSH-Port ' + ST.ssh_port + ') ist immer offen' + (edit.lan_only ? ', aber nur aus dem Heimnetz und von deiner jetzigen Adresse (' + (ST.my_ip || '–') + ')' : ', damit du dich nie aussperrst') + '.')), h('div', { class: 'ct sw' }, rocker(edit.lan_only, async on => { edit.lan_only = on; render(); }, 'Nur Heimnetz')))));
    const cnt = ST.counters || {};
    nodes.push(h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Regeln', h('span', { style: 'margin-left:auto;font-weight:500;color:var(--ink3);font-size:13px' }, cnt.blocked ? nf(cnt.blocked.packets, 0) + ' Pakete geblockt' : '')),
      ...(edit.rules.length ? edit.rules.map(r => h('div', { class: 'gmrow fwrule' + (r.on === false ? ' off' : '') },
        r.raw ? h('div', { class: 'lb' }, h('b', null, r.name), h('div', { class: 'row wrap', style: 'gap:6px;margin-top:6px' }, h('code', { class: 'cmdcode' }, 'ufw ' + r.rawtext), h('span', { class: 'chip ' + (r.action === 'drop' ? 'bad' : 'ok') }, r.action === 'drop' ? 'Blockieren' : 'Durchlassen')), h('div', { class: 'hint' }, 'Von Hand angelegt. Das ServerPanel zeigt sie nur an; löschen kannst du sie hier.'))
          : h('div', { class: 'lb' }, h('b', null, r.name), h('div', { class: 'row wrap', style: 'gap:6px;margin-top:6px' }, h('span', { class: 'chip' }, 'Port ' + r.ports), h('span', { class: 'chip' }, PRO[r.proto]), h('span', { class: 'chip info' }, r.src === 'cidr' ? r.cidr : SRC[r.src]), h('span', { class: 'chip ' + (r.action === 'drop' ? 'bad' : 'ok') }, r.action === 'drop' ? 'Blockieren' : 'Durchlassen'),
          cnt[r.id] ? h('span', { class: 'hint' }, nf(cnt[r.id].packets, 0) + ' Pakete') : null)),
        h('div', { class: 'row', style: 'gap:6px' }, UFW || r.raw ? null : rocker(r.on !== false, async on => { r.on = on; render(); }, r.name), r.raw ? null : h('button', { class: 'btn grey sm', onclick: () => ruleDialog(r, false) }, 'Ändern'), h('button', { class: 'btn lnk', onclick: () => { edit.rules = edit.rules.filter(x => x.id !== r.id); render(); } }, 'Löschen')))) : [h('div', { class: 'gmrow' }, h('div', { class: 'hint' }, 'Noch keine eigenen Regeln. Mit „Schnell hinzufügen“ geht es in einem Klick.'))]),
      h('div', { style: 'padding:12px 16px;display:flex;flex-direction:column;gap:10px' }, h('div', { class: 'hint' }, 'Schnell hinzufügen:'), h('div', { class: 'chips' },
        ...[['SSH', '22', 'tcp'], ['Webseite (80, 443)', '80,443', 'tcp'], ['Minecraft Java', '25565', 'tcp'], ['Minecraft Bedrock', '19132', 'udp'], ['Samba (NAS)', '139,445', 'tcp'], ['DNS', '53', 'both']].map(([n, p, pr]) => h('button', { class: 'chip info pbtn', type: 'button', onclick: () => addRule(n.replace(/ \(.*\)/, ''), p, pr, n.startsWith('Samba') ? 'lan' : 'any') }, '+ ' + n)),
        ...((games || []).map(g => h('button', { class: 'chip info pbtn', type: 'button', onclick: () => addRule('Minecraft ' + g.name, String(g.port), 'tcp') }, '+ ' + g.name + ' (' + g.port + ')')))),
        h('div', null, h('button', { class: 'btn blue sm', onclick: () => ruleDialog(null, true) }, icon('plus'), 'Eigene Regel')))));
    const lp = ST.listening.filter(p => !p.local_only).map(p => Object.assign({}, p, { st: edit.enabled ? fwLocal(edit, p, ST) : 'any' }));
    const opn = lp.filter(p => p.st !== 'no'), blk = lp.filter(p => p.st === 'no');
    const stChip = p => h('span', { class: 'chip ' + (p.st === 'any' ? (edit.enabled ? 'ok' : 'warn') : 'info') }, p.st === 'any' ? 'offen für alle' : p.st === 'lan' ? 'nur Heimnetz' : 'nur bestimmte Adresse');
    nodes.push(h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Was ist gerade offen?', h('span', { style: 'margin-left:auto;font-weight:500;color:var(--ink3);font-size:13px' }, edit.enabled ? opn.length + ' erreichbar · ' + blk.length + ' blockiert' : 'Firewall aus: alles erreichbar')),
      ...(opn.length ? opn.map(p => h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Port ' + p.port + ' (' + p.proto.toUpperCase() + ')'), h('div', { class: 'hint' }, p.program || 'unbekanntes Programm')), stChip(p))) : [h('div', { class: 'gmrow' }, h('div', { class: 'hint' }, 'Von außen ist nichts erreichbar.'))]),
      blk.length ? h('details', { class: 'fwblk' }, h('summary', null, blk.length + ' blockierte Dienste anzeigen'), h('div', { class: 'chips', style: 'padding:10px 16px 14px' }, ...blk.map(p => h('button', { class: 'chip bad pbtn', type: 'button', title: 'Erlauben', onclick: () => addRule(p.program || 'Port ' + p.port, String(p.port), p.proto) }, 'Port ' + p.port + ' ' + p.proto.toUpperCase() + (p.program ? ' · ' + p.program : '') + '  + erlauben')))) : null));
    box.replaceChildren(...nodes);
  }
  function fwLocal(cfg, p, ST) {                             // gleiche Auswertung wie auf dem Server, für die Vorschau
    if (p.proto === 'tcp' && (p.port === ST.panel_port || p.port === ST.ssh_port)) return cfg.lan_only ? 'lan' : 'any';
    const rank = { no: 0, ip: 1, lan: 2, any: 3 }; let best = 'no';
    cfg.rules.forEach(r => { if (r.raw || r.on === false || r.action !== 'accept' || (r.proto !== p.proto && r.proto !== 'both')) return; if (r.ports.split(',').some(x => { const [a, b] = x.split('-').map(Number); return p.port >= a && p.port <= (b || a); })) { const l = { any: 'any', lan: 'lan', cidr: 'ip' }[r.src]; if (rank[l] > rank[best]) best = l; } });
    return best;
  }
  if (S.me && S.me.games) api('/api/games').then(r => { games = (r.servers || []).map(s => ({ name: s.name, port: s.port })); render(); }).catch(() => { });
  load(true);
  return { poll: () => load(false), stop: () => { if (tick) clearInterval(tick); }, dirty: () => !!dirty() };
}

function ViewNetwork(root) {
  const open = {};                                                  // Aufgeklapptes merkt sich nur diese Ansicht
  const mk = (key, title, id, ...body) => {
    const sumEl = h('span', { class: 'fsum' }, '');
    const det = h('details', { class: 'plate s12 sfold', id, open: !!open[key] }, h('summary', null, h('span', { class: 'pt' }, title), sumEl), h('div', { class: 'foldbody' }, ...body));
    det.addEventListener('toggle', () => { open[key] = det.open; });
    return { el: det, sum: sumEl };
  };
  const pendBox = h('div', { class: 'stack' }), nicBox = h('div', { class: 'stack' }), testBox = h('div', { class: 'stack' }), hostBox = h('div', { class: 'stack' }), wolBox = h('div', { class: 'stack' }), portBox = h('div', { class: 'stack' }), toolBox = h('div', { class: 'stack' });
  const fwBox = h('div', { class: 'stack' });
  const F = { fw: mk('fw', 'Firewall', 'n-fw', fwBox), test: mk('test', 'Verbindung prüfen', 'n-test', testBox), nic: mk('nic', 'Netzwerkkarten und IP-Adresse', 'n-nic', nicBox), host: mk('host', 'Name des Servers', 'n-host', hostBox), wol: mk('wol', 'Wake-on-LAN', 'n-wol', wolBox), ports: mk('ports', 'Offene Ports', 'n-ports', portBox), tool: mk('tool', 'Werkzeuge (Ping, DNS, Weg ins Internet)', 'n-tool', toolBox) };
  root.append(head('Netzwerk', 'Die Netzwerkkarten, die IP-Adresse, der Name des Servers und Werkzeuge, um Probleme zu finden. Tippe auf einen Bereich, um ihn zu öffnen.'), pendBox,
    h('div', { class: 'grid' }, F.nic.el, F.fw.el, F.ports.el, F.test.el, F.host.el, F.wol.el, F.tool.el));
  const fw = fwInit(fwBox, F.fw.sum);
  let N = null, sig = '', countT = null;
  const lampOf = ok => lamp(ok ? 'ok' : 'bad');
  const speedTxt = n => n.speed ? (n.speed >= 1000 ? nf(n.speed / 1000, 0) + ' GBit/s' : n.speed + ' MBit/s') : '–';

  async function loadPorts() {                                      // nur ansehen: welche Programme von außen erreichbar sind
    portBox.replaceChildren(h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Lese …'));
    try {
      const ps = (await api('/api/net/ports')).ports, ext = ps.filter(x => x.where !== 'intern'), inn = ps.filter(x => x.where === 'intern');
      const rowOf = x => h('div', { class: 'row' }, h('span', { class: 'nm' }, (x.proto === 'udp' ? 'UDP ' : '') + x.port), h('span', { class: 'hint grow' }, [x.name, x.prog].filter(Boolean).join(' · ') || 'unbekannt'),
        h('span', { class: 'chip ' + (x.where === 'alle' ? 'warn' : 'info') }, x.where === 'alle' ? 'für alle im Netzwerk' : x.where === 'intern' ? 'nur intern' : 'Adresse ' + x.addr));
      portBox.replaceChildren(h('p', { class: 'hint' }, 'Diese Programme warten auf Verbindungen. „Für alle im Netzwerk“ heißt: jedes Gerät im Heimnetz kommt heran, mit offener Firewall auch aus dem Internet. Schließe, was du nicht brauchst, mit der Firewall oder beim jeweiligen Dienst.'),
        ...(ext.length ? ext.map(rowOf) : [h('div', { class: 'notice ok' }, 'Nichts ist von außen erreichbar.')]),
        ...(inn.length ? [h('details', null, h('summary', { class: 'hint' }, inn.length + ' nur interne Ports anzeigen'), h('div', { class: 'stack' }, ...inn.map(rowOf)))] : []),
        h('div', null, h('button', { class: 'btn grey', onclick: guardClick(loadPorts) }, 'Neu lesen')));
      F.ports.sum.textContent = ext.length + (ext.length === 1 ? ' Port offen' : ' Ports offen');
    } catch (e) { portBox.replaceChildren(h('div', { class: 'notice warn' }, e.message || 'Fehler')); }
  }

  async function runCheck() {
    testBox.replaceChildren(h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Prüfe …'));
    try {
      const r = await api('/api/net/check', {});
      testBox.replaceChildren(...r.steps.map(x => h('div', { class: 'row' }, lampOf(x.ok), h('span', { class: 'nm' }, x.name), h('span', { class: 'hint grow', style: 'text-align:right' }, x.text))),
        h('div', { class: 'notice ' + (r.steps.every(x => x.ok) ? 'ok' : 'warn') }, r.fazit), h('div', null, h('button', { class: 'btn grey', onclick: guardClick(runCheck) }, 'Noch einmal prüfen')));
      F.test.sum.textContent = r.steps.every(x => x.ok) ? 'alles in Ordnung' : 'Problem gefunden';
    } catch (e) { fail(e); }
  }
  function openIp(n) {
    const v4 = n.v4[0] || { addr: '', prefix: 24 };
    const f = { mode: n.dhcp || !n.v4.length ? 'dhcp' : 'static', address: v4.addr, prefix: v4.prefix || 24, gateway: n.gateway || '', dns: (N.dns.servers || []).slice(0, 2).join(', ') };
    const inp = (label, key, attrs) => h('label', { class: 'field' }, h('span', null, label), h('input', Object.assign({ type: 'text', value: f[key], 'aria-label': label, oninput: e => { f[key] = e.target.value; } }, attrs || {})));
    const fields = h('div', { class: 'stack' });
    const draw = () => fields.replaceChildren(...(f.mode === 'static' ? [h('div', { class: 'grid2' }, inp('IP-Adresse des Servers', 'address', { placeholder: '192.168.178.50' }), inp('Netzmaske (meist 24)', 'prefix', { placeholder: '24' })), h('div', { class: 'grid2' }, inp('Router', 'gateway', { placeholder: '192.168.178.1' }), inp('DNS-Server (mit Komma)', 'dns', { placeholder: '192.168.178.1, 1.1.1.1' }))] : [h('div', { class: 'hint' }, 'Der Router vergibt die Adresse und die DNS-Server von selbst. Die Adresse kann sich dabei ändern; sie steht danach im Router.')]));
    const sel = h('select', { 'aria-label': 'Wie bekommt der Server seine Adresse?', onchange: () => { f.mode = sel.value; draw(); } }, h('option', { value: 'dhcp', selected: f.mode === 'dhcp' }, 'Automatisch (DHCP, vom Router)'), h('option', { value: 'static', selected: f.mode === 'static' }, 'Feste Adresse'));
    const here = N.client_ip && n.v4.some(a => a.addr && N.client_ip.split('.').slice(0, 3).join('.') === a.addr.split('.').slice(0, 3).join('.'));
    const body = h('div', { class: 'stack' }, h('label', { class: 'field' }, h('span', null, 'Wie bekommt der Server seine Adresse?'), sel), fields,
      h('div', { class: 'notice warn' }, h('b', null, 'So bleibst du nicht ausgesperrt: '), 'Nach dem Speichern wird die Einstellung sofort geändert. Du hast dann zwei Minuten Zeit, auf diese Seite (bei einer neuen Adresse unter der neuen Adresse) zurückzukommen und zu bestätigen. Klappt das nicht, stellt der Server die alte Einstellung von selbst wieder her.' + (here ? ' Du bist gerade über diese Karte mit dem Server verbunden.' : '')));
    draw();
    const dd = dialog('IP-Adresse von ' + n.name + ' ändern', body, [h('button', { class: 'btn grey', onclick: () => dd.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: guardClick(async () => {
      try {
        const r = await api('/api/net/ip', { iface: n.name, mode: f.mode, address: f.address.trim(), prefix: +f.prefix, gateway: f.gateway.trim(), dns: f.dns.split(/[,\s]+/).filter(Boolean) });
        dd.close(); toast('Die Änderung läuft …', 'ok'); sig = ''; load();
      } catch (e) { fail(e); }
    }) }, 'Speichern und testen')]);
  }
  function drawPend() {
    clearInterval(countT);
    const p = N && N.pending;
    if (!p) { pendBox.replaceChildren(); return; }
    const left = h('b', null, '');
    const tick = () => { const s = Math.max(0, Math.round(p.until - Date.now() / 1000)); left.textContent = s + ' Sekunden'; };
    tick(); countT = setInterval(tick, 1000);
    const here = p.new_url && location.host !== p.new_url.replace(/^https?:\/\//, '');
    pendBox.replaceChildren(h('div', { class: 'notice warn' }, h('b', null, 'Netzwerk-Änderung an ' + p.iface + ' wartet auf deine Bestätigung. '), 'Noch ', left, '. Wenn alles funktioniert, bestätige hier. Sonst wird die alte Einstellung wieder hergestellt.',
      p.new_url ? h('div', { style: 'margin-top:8px' }, 'Neue Adresse: ', h('a', { href: p.new_url }, p.new_url), here ? ' (öffne sie und bestätige dort)' : '') : h('div', { style: 'margin-top:8px' }, 'Die neue Adresse vergibt der Router. Du findest sie in der Geräteliste deines Routers.'),
      h('div', { class: 'row wrap', style: 'margin-top:10px' }, h('button', { class: 'btn go', onclick: guardClick(async () => { try { await api('/api/net/confirm', {}); toast('Bestätigt. Die neue Einstellung bleibt.', 'ok'); sig = ''; load(); } catch (e) { fail(e); } }) }, 'Ja, es funktioniert'),
        h('button', { class: 'btn stop', onclick: guardClick(async () => { try { await api('/api/net/revert', {}); toast('Die alte Einstellung wird wiederhergestellt …', 'ok'); setTimeout(() => { sig = ''; load(); }, 4000); } catch (e) { fail(e); } }) }, 'Zurücksetzen'))));
  }
  function draw() {
    drawPend();
    const nics = N.interfaces, be = { networkmanager: 'NetworkManager', ifupdown: 'ifupdown (/etc/network/interfaces)', networkd: 'systemd-networkd', unknown: 'unbekannt' }[N.backend];
    const rows = [];
    rows.push(h('div', { class: 'hint' }, (N.backend === 'unknown' ? 'Womit das Netzwerk auf diesem Server eingerichtet wird, ist nicht erkennbar. ' : 'Das Netzwerk wird auf diesem Server mit ' + be + ' eingerichtet. ') + (N.writable ? 'Das ServerPanel kann die IP-Adresse hier ändern.' : 'Das ServerPanel zeigt die Einstellungen an, ändern kannst du sie bei dieser Art der Einrichtung nur von Hand.')));
    if (!nics.length) rows.push(h('div', { class: 'notice' }, 'Es wurde keine Netzwerkkarte gefunden.'));
    nics.forEach(n => rows.push(h('div', { class: 'li nicrow', style: 'align-items:flex-start' }, lampOf(n.state === 'up'),
      h('div', { class: 'grow', style: 'min-width:0' }, h('div', { class: 'nm' }, n.name, ' ', h('span', { class: 'chip' }, n.kind === 'wlan' ? 'WLAN' : 'Kabel'), ' ', n.state === 'up' ? h('span', { class: 'chip ok' }, 'verbunden') : h('span', { class: 'chip bad' }, n.carrier ? 'aus' : 'kein Kabel')),
        h('div', { class: 'hint' }, [n.v4.length ? n.v4.map(a => a.addr + '/' + a.prefix + (a.dynamic ? ' (automatisch)' : ' (fest)')).join(', ') : 'keine IPv4-Adresse', n.gateway ? 'Router ' + n.gateway : null, n.state === 'up' ? speedTxt(n) : null, n.mac].filter(Boolean).join(' · ')),
        n.v6.length ? h('div', { class: 'hint' }, 'IPv6: ' + n.v6.map(a => a.addr).join(', ')) : null,
        n.state === 'up' && n.speed && n.speed <= 100 ? h('div', { class: 'hint', style: 'color:var(--warn)' }, 'Nur ' + speedTxt(n) + ': Prüfe das Kabel (zu alt oder beschädigt?), mit einem guten Kabel sind 1 GBit/s möglich.') : null),
      n.kind === 'ethernet' && N.writable ? h('button', { class: 'btn grey sm', disabled: !!N.pending, onclick: () => openIp(n) }, 'Ändern …') : null)));
    rows.push(h('div', { class: 'row wrap' }, h('span', { class: 'nm' }, 'DNS-Server'), h('span', { class: 'hint' }, (N.dns.servers.length ? N.dns.servers.join(', ') : 'keine eingetragen') + (N.dns.stub ? ' (über systemd-resolved)' : ''))));
    nicBox.replaceChildren(...rows);
    const main = nics.find(n => n.state === 'up' && n.v4.length);
    F.nic.sum.textContent = main ? main.name + ': ' + main.v4[0].addr + (main.speed ? ' · ' + speedTxt(main) : '') : nics.some(n => n.state === 'up') ? 'verbunden, ohne IPv4-Adresse' : 'nicht verbunden';
    // Name
    const hn = h('input', { type: 'text', value: N.hostname, maxlength: 63, 'aria-label': 'Name des Servers', style: 'max-width:320px' });
    hostBox.replaceChildren(h('p', { class: 'hint' }, 'So heißt der Server im Netzwerk und in Telegram-Nachrichten. Nur Kleinbuchstaben, Ziffern und Bindestriche. Die Anmeldung und das ServerPanel laufen unverändert weiter.'),
      h('div', { class: 'row wrap' }, hn, h('button', { class: 'btn blue', onclick: guardClick(async () => { if (!await confirmBox('Name ändern?', 'Der Server heißt dann „' + hn.value.trim().toLowerCase() + '“. Programme, die ihn unter dem alten Namen suchen, finden ihn nicht mehr.', 'Ändern', 'blue')) return; try { await api('/api/net/hostname', { name: hn.value.trim() }); toast('Der Name wurde geändert.', 'ok'); sig = ''; load(); } catch (e) { fail(e); } }) }, 'Speichern')));
    F.host.sum.textContent = N.hostname;
    // Wake-on-LAN
    const wrows = [h('p', { class: 'hint' }, 'Mit Wake-on-LAN kannst du den ausgeschalteten Server aus dem Netzwerk wieder einschalten (mit einer Handy-App oder einem Programm, das ein „Magic Packet“ schickt). Dafür muss es auch im BIOS eingeschaltet sein („Wake on LAN“ oder „Power On By PCI-E“).')];
    if (!N.ethtool) wrows.push(h('div', { class: 'notice warn' }, 'Dafür fehlt das kleine Programm „ethtool“. ', h('button', { class: 'btn blue sm', onclick: guardClick(async () => { try { await api('/api/net/ethtool', {}); toast('ethtool ist installiert.', 'ok'); sig = ''; load(); } catch (e) { fail(e); } }) }, 'Jetzt installieren')));
    else nics.filter(n => n.kind === 'ethernet').forEach(n => { const w = N.wol[n.name] || {}; wrows.push(h('div', { class: 'row' }, rocker(!!w.on, async on => { await api('/api/net/wol', { iface: n.name, on }); toast(on ? 'Wake-on-LAN ist an (auch nach einem Neustart).' : 'Wake-on-LAN ist aus.', 'ok'); sig = ''; load(); }, 'Wake-on-LAN für ' + n.name), h('span', null, h('span', { class: 'nm' }, n.name), h('span', { class: 'hint' }, w.supported ? ' MAC-Adresse zum Einschalten: ' + n.mac : ' Diese Karte kann kein Wake-on-LAN (oder es ist im BIOS aus).')))); });
    wolBox.replaceChildren(...wrows);
    F.wol.sum.textContent = !N.ethtool ? 'ethtool fehlt' : Object.values(N.wol).some(w => w.on) ? 'an' : 'aus';
  }
  function drawTools() {
    const host = h('input', { type: 'text', placeholder: 'debian.org oder 8.8.8.8', 'aria-label': 'Ziel', style: 'max-width:280px', value: '1.1.1.1' }), out = h('pre', { class: 'logbox well', style: 'max-height:320px;white-space:pre-wrap', hidden: true });
    const go = tool => guardClick(async () => { out.hidden = false; out.textContent = 'Läuft …'; try { const r = await api('/api/net/tool', { tool, host: host.value.trim() }); out.textContent = r.text; } catch (e) { out.textContent = e.message; } });
    toolBox.replaceChildren(h('p', { class: 'hint' }, 'Damit findest du heraus, wo eine Verbindung hakt. Das Ziel ist ein Rechnername oder eine IP-Adresse.'), h('div', { class: 'row wrap' }, host, h('button', { class: 'btn grey', onclick: go('ping') }, 'Ping'), h('button', { class: 'btn grey', onclick: go('dns') }, 'Name auflösen'), h('button', { class: 'btn grey', onclick: go('trace') }, 'Weg zum Ziel')), out);
    F.tool.sum.textContent = 'Ping, DNS, Weg zum Ziel';
  }
  async function load() {
    try { N = await api('/api/net'); } catch (e) { fail(e); return; }
    const s2 = JSON.stringify([N.interfaces.map(n => [n.name, n.state, n.v4, n.speed, n.gateway]), N.dns, N.hostname, N.pending && N.pending.ts, N.backend, N.wol, N.ethtool]);
    if (s2 === sig) return;
    sig = s2; draw();
  }
  testBox.replaceChildren(h('p', { class: 'hint' }, 'Prüft der Reihe nach: Kabel, Router, Internet, Namen und Webseiten. So siehst du, wo es hakt.'), h('div', null, h('button', { class: 'btn blue', onclick: guardClick(runCheck) }, 'Jetzt prüfen')));
  F.test.sum.textContent = 'Kabel, Router, Internet, DNS';
  drawTools(); load(); loadPorts();
  return { poll: () => { if (!anyDialogOpen()) { load(); fw.poll(); } }, interval: 4000, stop: () => { clearInterval(countT); fw.stop(); }, dirty: () => fw.dirty() };
}


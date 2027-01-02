/* Datei: web/js/spiele.js – Oberfläche, Seite Spiele-Server und Seite Webseiten; am Ende steht der Start der Oberfläche (boot). */
/* ---------- Spiele ---------- */
const GM_STATE = { standby: ['Standby (wacht auf Anfrage auf)', 'info'], running: ['Läuft', 'ok'], starting: ['Startet …', 'info'], stopped: ['Aus', ''], crashed: ['Abgestürzt', 'bad'], failed: ['Fehler', 'bad'], creating: ['Wird erstellt …', 'info'], copying: ['Wird kopiert …', 'info'],
  unpacking: ['Wird entpackt …', 'info'], checking: ['Wird geprüft …', 'info'], rights: ['Rechte werden gesetzt …', 'info'], importing: ['Wird importiert …', 'info'], backup: ['Sicherung läuft …', 'info'], javainst: ['Java wird installiert …', 'info'], restore: ['Wird wiederhergestellt …', 'info'],
  stopping: ['Wird beendet …', 'warn'], restarting: ['Startet neu …', 'info'], updating: ['Wird aktualisiert …', 'info'] };
const gmChip = s => { const t = GM_STATE[s] || [s, '']; return h('span', { class: 'chip gmst st-' + s + ' ' + t[1] }, h('i', { class: 'dot' }), t[0]); };
function gmStat(label, value, pct, tone, sub) {
  return h('div', { class: 'gmstat' }, h('div', { class: 'k' }, label), h('div', { class: 'v' }, value), sub ? h('div', { class: 'hint', style: 'font-size:12px;margin-top:1px' }, sub) : null,
    pct != null ? h('div', { class: 'gmbar' }, h('i', { style: 'width:' + clamp(pct, 0, 100) + '%' + (tone ? ';background:var(--' + tone + ')' : '') })) : null);
}
function gmStats(s) {                                       // Kennzahlen als Kacheln mit kleinen Balken
  const on = ['running', 'starting', 'stopping'].includes(s.state), out = [];
  if (on && s.tps && s.tps.length) { const t = s.tps[0]; out.push(gmStat('TPS', nf(t, 1), t / 20 * 100, t >= 19 ? 'ok' : t >= 15 ? 'warn' : 'bad', s.tps.length > 1 ? '5 Min ' + nf(s.tps[1], 1) + ' · 15 Min ' + nf(s.tps[2], 1) : (s.mspt ? nf(s.mspt, 1) + ' ms pro Tick' : 'Ticks pro Sekunde'))); }
  if (on) out.push(gmStat('Spieler', s.players.length + ' / ' + s.max_players, s.max_players ? s.players.length / Math.min(s.max_players, 200) * 100 : null, 'ok'));
  if (on && s.rss_mb) out.push(gmStat('Arbeitsspeicher', fmtB(s.rss_mb * 1048576), s.ram_mb ? s.rss_mb / s.ram_mb * 100 : null, s.ram_mb && s.rss_mb > s.ram_mb * 0.92 ? 'warn' : 'info', s.ram_mb ? 'von ' + fmtB(s.ram_mb * 1048576) : ''));
  if (on && s.cpu != null) out.push(gmStat('Prozessor', nf(s.cpu, 0) + ' %', s.cpu / ((s.cores || 1) * 100) * 100, s.cpu > (s.cores || 1) * 80 ? 'warn' : 'info'));
  if (on && s.uptime) out.push(gmStat('Läuft seit', fmtDur(s.uptime)));
  if (s.size_mb != null) out.push(gmStat('Größe', fmtB(s.size_mb * 1048576), null, null, s.worlds_mb != null ? 'Welten ' + fmtB(s.worlds_mb * 1048576) : ''));
  return h('div', { class: 'gmstats' }, ...out);
}
const GM_ART = {
  server: '<rect x="20" y="14" width="80" height="26" rx="6"/><rect x="20" y="50" width="80" height="26" rx="6"/><circle cx="34" cy="27" r="3" fill="currentColor"/><circle cx="34" cy="63" r="3" fill="currentColor"/><path d="M58 27h28M58 63h28"/>',
  plugin: '<path d="M40 28h16a8 8 0 1 1 16 0h12v16a8 8 0 1 0 0 16v14H68a8 8 0 1 1-16 0H40V60a8 8 0 1 0 0-16z"/>',
  backup: '<path d="M60 10 28 22v22c0 20 14 32 32 38 18-6 32-18 32-38V22z"/><path d="M46 44l10 10 20-22"/>',
};
function gmEmpty(kind, title, text, ...actions) {
  const art = h('span'); art.innerHTML = '<svg viewBox="0 0 120 90" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + GM_ART[kind] + '</svg>';
  return h('div', { class: 'plate gmempty' }, art, h('h3', null, title), h('p', null, text), actions.length ? h('div', { class: 'row wrap', style: 'justify-content:center;margin-top:6px' }, ...actions) : null);
}
const gmHue = t => { let x = 0; for (const c of String(t)) x = (x * 31 + c.charCodeAt(0)) % 360; return x; };
const gmAvatar = (name, cls) => h('span', { class: 'gmav ' + (cls || ''), style: 'background:hsl(' + gmHue(name) + ' 52% 42%)' }, String(name).charAt(0).toUpperCase());
function gmButtons(s, act, kill) {                          // Knöpfe passend zum Zustand (Karte und Kopf)
  const busy = gmBusy(s.state), on = s.state === 'running' || s.state === 'starting';
  return [
    on || busy ? null : h('button', { class: 'btn go sm', onclick: act('start', s.state === 'standby' ? 'Der Server wacht auf.' : 'Der Server startet.') }, icon('play'), s.state === 'standby' ? 'Aufwecken' : 'Starten'),
    s.state === 'standby' ? h('button', { class: 'btn grey sm', title: 'Der Server bleibt aus und wacht nicht mehr von selbst auf', onclick: act('stop', 'Standby beendet. Der Server bleibt aus.') }, 'Standby beenden') : null,
    on ? h('button', { class: 'btn stop sm', onclick: act('stop', 'Der Server wird beendet.') }, 'Stoppen') : null,
    on ? h('button', { class: 'btn grey sm', onclick: act('restart', 'Der Server startet neu.') }, 'Neu starten') : null,
    on && kill ? h('button', { class: 'btn grey sm', onclick: async () => { if (await confirmBox('Server hart beenden?', 'Der Server wird sofort abgebrochen, ohne die Welt zu speichern. Nur nutzen, wenn „Stoppen“ nicht klappt.', 'Hart beenden')) act('kill', 'Der Server wurde beendet.')(); } }, 'Hart beenden') : null,
  ];
}
function gmProg(pct) { return h('div', { class: 'gmprog' + (pct == null ? ' ind' : '') }, h('i', { style: pct == null ? '' : 'width:' + clamp(pct, 4, 100) + '%' })); }
function gmProblems(s) {                                    // Plugins, die laut Protokoll nicht zur Server-Version passen (nur Belege aus dem Protokoll)
  return (s.problems || []).map(p => {
    const name = p.plugin ? '„' + p.plugin + '“' : '';
    const [head, body] = p.kind === 'java'
      ? [p.plugin ? 'Das Plugin ' + name + ' braucht eine neuere Java-Version.' : 'Ein Plugin braucht eine neuere Java-Version.', 'Installiere die passende Java-Version bei den Server-Einstellungen oder nimm ein älteres Plugin.']
      : p.kind === 'apiver'
        ? ['Das Plugin ' + name + ' ist für eine andere Minecraft-Version gebaut.', 'Hol dir beim Entwickler die Version, die zu deinem Server passt, und ersetze die Datei unter „Plugins / Mods“.']
        : [p.plugin ? 'Das Plugin ' + name + ' passt wahrscheinlich nicht zur Server-Version.' : 'Ein Plugin passt wahrscheinlich nicht zur Server-Version. Welches, ist aus dem Protokoll nicht sicher zu sehen.',
          'Das Protokoll enthält einen Fehler, der meist heißt: Das Plugin ist zu alt für diese Minecraft-Version. Das kann dazu führen, dass Spieler beim Verbinden rausfliegen. Hol dir die neueste Version des Plugins und ersetze die Datei unter „Plugins / Mods“. Danach den Server ganz neu starten.'];
    return h('div', { class: 'notice warn', style: 'margin-top:10px' }, h('b', null, head), h('details', { style: 'margin-top:4px' }, h('summary', { style: 'cursor:pointer;color:var(--info);font-weight:600;font-size:13px' }, 'Details anzeigen'), h('div', { style: 'margin-top:4px' }, body), h('div', { class: 'hint', style: 'margin-top:4px;word-break:break-word' }, 'Protokoll: ' + p.text)));
  });
}
function gmNotes(s) {                                       // Schritt, Fehler, Hinweis, Küken
  const busy = gmBusy(s.state), chick = ['starting', 'restarting', 'stopping'].includes(s.state), bar = busy && !chick ? gmProg(s.pct) : null;
  return [s.stage ? h('div', { class: 'hint', style: 'margin-top:10px;color:var(--info);font-weight:600' }, s.stage + (s.stage_pct != null ? ' – ' + s.stage_pct + ' %' : ' …')) : null,
    s.err && !busy ? h('div', { class: 'hint', style: 'color:var(--bad);margin-top:8px' }, s.err) : null, s.notice && !busy ? h('div', { class: 'hint', style: 'color:var(--warn);margin-top:8px' }, s.notice) : null,
    s.err && !busy ? h('div', { style: 'margin-top:8px' }, gmJavaBtn(s.err, () => { })) : null, ...gmProblems(s), s.standby_info ? h('div', { class: 'hint', style: 'margin-top:8px' }, '💤 ' + s.standby_info) : null, bar, chick ? gmChick() : null];
}

const gmBusy = s => !['running', 'starting', 'stopped', 'crashed', 'failed', 'standby'].includes(s);

function gmChick() {                                        // ein Küken läuft von links nach rechts, solange der Server startet
  const Y = '#f6d84b', Y2 = '#e0b72c', O = '#f0953a', R = '#d63a3a';
  const r = (x, y, w, hh, f) => '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + hh + '" fill="' + f + '"/>';
  const svg = '<svg viewBox="0 0 10 10" width="30" height="30" shape-rendering="crispEdges" aria-hidden="true"><g class="bob">' + r(6, 1, 3, 3, Y) + r(8, 2, 1, 1, '#222') + r(9, 2, 1, 1, O) + r(9, 3, 1, 1, R) + r(1, 4, 6, 4, Y) + r(0, 4, 1, 2, Y2) + r(2, 5, 3, 2, Y2)
    + '<g class="lgA">' + r(2, 8, 1, 2, O) + r(5, 8, 1, 2, O) + '</g><g class="lgB">' + r(3, 8, 1, 2, O) + r(4, 8, 1, 2, O) + '</g></g></svg>';
  const c = h('div', { class: 'gmchick', style: 'animation-delay:-' + (Date.now() % 7000) + 'ms' }); c.innerHTML = svg;
  return h('div', { class: 'gmtrack', role: 'img', 'aria-label': 'Der Server startet' }, c);
}
function gmJavaBtn(err, after) {                            // „braucht Java 25“ -> Knopf zum Installieren
  const m = /braucht Java (\d+)/.exec(err || '');
  if (!m) return null;
  return h('button', { class: 'btn blue sm', onclick: async () => { try { await api('/api/games/install', { java: +m[1] }); toast('Java ' + m[1] + ' wird installiert. Das dauert etwas.', 'ok'); if (after) after(); } catch (e) { fail(e); } } }, 'Java ' + m[1] + ' installieren');
}
async function gmDownloadZip(id) {
  try {
    const r = await api('/api/games/zip_token', { id });
    if (r.running && !await confirmBox('Server als ZIP laden?', 'Der Server läuft. Er wird kurz am Speichern gehindert, damit die Welt stimmt. Der Download beginnt gleich und kann bei großen Welten dauern. Protokolle und Backup-Ordner sind nicht dabei.', 'Download starten', 'blue')) return;
    toast('Der Download beginnt. Bei großen Servern dauert es, bis der Browser die Datei zeigt.', 'ok');
    const a = h('a', { href: '/api/games/zip?t=' + encodeURIComponent(r.token), download: '' }); document.body.append(a); a.click(); a.remove();
  } catch (e) { fail(e); }
}
const gmStamp = () => new Date().toLocaleTimeString(LOC());
function gmEulaBox() {
  return new Promise(res => {
    let yes = false;
    const d = dialog('Minecraft-EULA', h('div', { class: 'stack' }, h('p', null, 'Für diesen Server fehlt die Zustimmung zur Minecraft-EULA (Nutzungsbedingungen von Mojang). Ohne sie startet er nicht.'),
      h('p', null, h('a', { href: 'https://aka.ms/MinecraftEULA', target: '_blank', rel: 'noopener noreferrer' }, 'EULA lesen')), h('p', { class: 'hint' }, 'Mit „Zustimmen“ schreibt das ServerPanel eula=true in den Ordner des Servers.')),
      [h('button', { class: 'btn grey', onclick: () => { res(false); d.close(); } }, 'Abbrechen'), h('button', { class: 'btn go', onclick: () => { yes = true; res(true); d.close(); } }, 'Zustimmen und starten')]);
    d.addEventListener('close', () => res(yes));
  });
}
async function gmAct(id, a, label, after) {
  try { await api('/api/games/action', { id, action: a }); toast(label, 'ok'); }
  catch (e) {
    if (/EULA/.test(e.message) && (a === 'start' || a === 'restart')) {
      if (await gmEulaBox()) { try { await api('/api/games/action', { id, action: a, eula: true }); toast(label, 'ok'); } catch (e2) { fail(e2); } }
    } else fail(e);
  }
  if (after) after();
}
let GM_FOCUS = '';
function gmUploadFile(file, onPct, raw) {                       // schickt eine Datei in Stücken zum Server; liefert die Upload-Kennung
  const id = [...crypto.getRandomValues(new Uint8Array(8))].map(b => b.toString(16).padStart(2, '0')).join('');
  const CH = 600 * 1024;
  return (async () => {
    let off = 0;
    if (!file.size) throw new Error('Die Datei ist leer.');
    while (off < file.size) {
      const buf = new Uint8Array(await file.slice(off, off + CH).arrayBuffer());
      let bin = ''; for (let i = 0; i < buf.length; i += 8192) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 8192));
      await api('/api/games/upload', { upload: id, data: btoa(bin), offset: off, last: off + buf.length >= file.size, raw: !!raw });
      off += buf.length; if (onPct) onPct(Math.round(off / file.size * 100));
    }
    return id;
  })();
}

function ViewGames(root) {
  const sub = (location.hash.match(/^#\/games\/([\w-]+)/) || [])[1];
  if (sub) return ViewGameDetail(root, sub);
  const info = h('div', { class: 'stack' }), list = h('div', { class: 'gmlist enter' }), sum = h('div', { class: 'gmsum' });
  root.append(head('Spiele', 'Deine Spielserver an einem Ort: erstellen, importieren, starten, Konsole, Einstellungen, Plugins, Spieler und Sicherungen. Alle Server laufen automatisch geschützt und ohne Administrator-Rechte.'), info, sum, list);
  list.append(h('div', { class: 'gmsk' }), h('div', { class: 'gmsk', style: 'height:110px' }));
  let D = null, sig = '', cards = new Map(), firstDraw = true;
  async function install() {
    try { await api('/api/games/install', {}); toast('Die Installation läuft.', 'ok'); load(); } catch (e) { fail(e); }
  }
  function drawInfo() {
    const t = D.tools, inst = D.install || {}, miss = [];
    if (!t.screen) miss.push('screen');
    if (!t.java.length) miss.push('Java');
    const kids = [];
    if (inst.running) kids.push(h('div', { class: 'plate' }, h('div', { class: 'row' }, h('span', { class: 'spin' }), h('b', null, 'Programme werden installiert …')), h('pre', { class: 'logbox well', style: 'margin-top:10px' }, (inst.log || []).slice(-8).join('\n'))));
    else if (miss.length) kids.push(h('div', { class: 'plate' }, h('div', { class: 'pt' }, 'Es fehlt noch etwas'), h('p', { style: 'margin:0 0 14px' }, 'Für Minecraft-Server braucht dein Server: ' + miss.join(' und ') + '.'),
      inst.err ? h('p', { class: 'hint', style: 'color:var(--bad)' }, inst.err) : null,
      t.apt ? h('div', { class: 'row wrap' }, h('button', { class: 'btn go', onclick: install }, icon('plus'), 'Jetzt installieren')) : h('p', { class: 'hint' }, 'Dieses System hat kein apt. Installiere screen und Java 21 von Hand.')));
    if (!D.user_ok && !(!D.servers.length && /gibt es nicht|does not exist/.test(D.user_why))) kids.push(h('div', { class: 'plate' }, h('p', { class: 'hint' }, D.user_why)));
    info.replaceChildren(...kids);
  }
  function drawSum() {
    const sv = D.servers, run = sv.filter(x => x.state === 'running').length, pl = sv.reduce((a, x) => a + (x.players || []).length, 0), sz = sv.reduce((a, x) => a + (x.size_mb || 0), 0);
    sum.replaceChildren(...(sv.length ? [gmStat('Server', String(sv.length), null, null, run + ' laufen'), gmStat('Spieler online', String(pl)), gmStat('Gesamtgröße', fmtB(sz * 1048576)), gmStat('Freier Platz', nf(D.free_gb, 0) + ' GB', null, null, 'im Spiele-Ordner')] : []));
  }
  const keyOf = s => JSON.stringify([s.state, s.name, s.icon, s.err, s.notice, s.problems, s.stage, s.stage_pct, s.kind_name, s.version, s.port, s.pct, s.standby_info]);
  function build(s, i) {
    const act = (a, label) => () => gmAct(s.id, a, label, load), stats = gmStats(s);
    const el = h('div', { class: 'plate gmcard', 'data-st': s.state, style: '--i:' + i },
      h('div', { class: 'row wrap', style: 'gap:14px' }, gmIcon(s, 46), h('div', { class: 'grow', style: 'min-width:0' }, h('div', { class: 'row wrap', style: 'gap:10px' }, h('a', { class: 'gmname', href: '#/games/' + s.id }, s.name), gmChip(s.state)),
        h('div', { class: 'hint' }, (s.kind_name || '') + ' ' + (s.version || '') + ' · Port ' + s.port)),
        h('div', { class: 'row wrap', style: 'gap:8px' }, ...gmButtons(s, act, false), h('a', { class: 'btn grey sm', href: '#/games/' + s.id }, 'Öffnen'))),
      stats, ...gmNotes(s));
    return { el, key: keyOf(s), stats };
  }
  function draw() {
    drawInfo(); drawSum();
    const next = new Map(), els = [];
    D.servers.forEach((s, i) => {
      let c = cards.get(s.id);
      if (!c || c.key !== keyOf(s)) c = build(s, i);
      else { const ns = gmStats(s); c.stats.replaceWith(ns); c.stats = ns; }                 // nur die Zahlen aktualisieren: kein Flackern, Knöpfe bleiben klickbar
      next.set(s.id, c); els.push(c.el);
    });
    cards = next;
    const act = h('div', { class: 'row wrap', style: 'margin-top:2px' }, h('button', { class: 'btn blue', onclick: () => createDialog(D, load) }, icon('plus'), 'Server erstellen'), h('button', { class: 'btn grey', onclick: () => importDialog(D, load) }, icon('folder'), 'Server importieren'));
    const cur = [...list.children].filter(x => x.classList.contains('gmcard'));
    const same = cur.length === els.length && cur.every((x, i) => x === els[i]) && list.lastElementChild && list.lastElementChild.dataset.act;
    if (!same) {
      act.dataset.act = '1';
      list.replaceChildren(...(els.length ? els : [gmEmpty('server', 'Noch kein Server', 'Erstelle einen neuen Minecraft-Server (Paper, Purpur, Fabric oder Vanilla) oder hole deinen vorhandenen mit „Server importieren“ herein: Ordner, ZIP auf dem Server oder ZIP hochladen.')]), act);
      if (firstDraw) setTimeout(() => list.classList.remove('enter'), 1200);
    }
    firstDraw = false;
  }
  async function load() {
    try {
      const d = await api('/api/games');
      if (!d.enabled) { S.me.games = false; refreshNav(); location.hash = '#/overview'; return; }
      const s = JSON.stringify(d); if (s === sig) return; sig = s; D = d; draw();
    } catch (e) { if (!D) list.replaceChildren(h('div', { class: 'plate' }, e.message)); }
  }
  load();
  return { poll: () => { if (!anyDialogOpen()) load(); }, interval: 2500 };
}

function createDialog(D, done) {
  const v = { kind: 'paper', version: '', name: '', ram: Math.min(2048, Math.max(1024, D.ram_total_mb - 1536)), port: 25565, eula: false, autostart: false };
  const kind = h('select', { 'aria-label': 'Art', onchange: e => { v.kind = e.target.value; loadVer(); } }, ...Object.entries({ paper: 'Paper (empfohlen: schnell, mit Plugins)', purpur: 'Purpur (Paper mit vielen Extras)', fabric: 'Fabric (Mods)', vanilla: 'Vanilla (original)' }).map(([k, t]) => h('option', { value: k }, t)));
  const ver = h('select', { 'aria-label': 'Version', onchange: e => { v.version = e.target.value; } });
  const need = h('div', { class: 'hint' });
  async function loadVer() {
    ver.replaceChildren(h('option', null, 'Lädt …')); need.textContent = '';
    try { const r = await api('/api/games/versions', { kind: v.kind }); ver.replaceChildren(...r.versions.map(x => h('option', { value: x }, x))); v.version = r.versions[0] || ''; ver.value = v.version; }
    catch (e) { ver.replaceChildren(h('option', null, '–')); need.textContent = e.message; }
  }
  const body = h('div', { class: 'stack' },
    h('label', { class: 'field' }, h('span', null, 'Name des Servers'), h('input', { type: 'text', maxlength: 40, placeholder: 'Mein Survival-Server', oninput: e => { v.name = e.target.value; } })),
    h('label', { class: 'field' }, h('span', null, 'Art'), kind), h('label', { class: 'field' }, h('span', null, 'Minecraft-Version'), ver), need,
    h('div', { class: 'gmgrid' },
      h('label', { class: 'field' }, h('span', null, 'Arbeitsspeicher (MB)'), h('input', { type: 'number', min: 512, step: 256, value: v.ram, oninput: e => { v.ram = +e.target.value; } })),
      h('label', { class: 'field' }, h('span', null, 'Port'), h('input', { type: 'number', min: 1024, max: 65535, value: v.port, oninput: e => { v.port = +e.target.value; } }))),
    h('label', { class: 'row' }, h('input', { type: 'checkbox', onchange: e => { v.autostart = e.target.checked; } }), h('span', null, 'Mit dem Server automatisch starten')),
    h('label', { class: 'row' }, h('input', { type: 'checkbox', onchange: e => { v.eula = e.target.checked; } }), h('span', null, 'Ich stimme der ', h('a', { href: 'https://aka.ms/MinecraftEULA', target: '_blank', rel: 'noopener noreferrer' }, 'Minecraft-EULA'), ' zu.')),
    h('p', { class: 'hint' }, 'Die Server-Datei kommt direkt vom Hersteller und wird auf Echtheit geprüft. Der Server läuft ohne Administrator-Rechte und abgeschottet vom Rest des Systems.'));
  const go = h('button', { class: 'btn go', onclick: async () => {
    go.disabled = true;
    try { const r = await api('/api/games/create', { kind: v.kind, version: v.version, name: v.name, ram_mb: v.ram, port: v.port, eula: v.eula, autostart: v.autostart }); d.close(); toast('Der Server wird erstellt.', 'ok'); location.hash = '#/games'; done(); }
    catch (e) { fail(e); go.disabled = false; }
  } }, 'Erstellen');
  const d = dialog('Server erstellen', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), go]);
  loadVer();
}

function importDialog(D, done) {
  const v = { source: 'folder', path: '', name: '', mode: 'copy', eula: false, fix_owner: false };
  let file = null;
  const res = h('div', { class: 'stack' }), pathBox = h('div', { class: 'stack' });
  const mode = h('div', { class: 'stack' });
  const src = h('div', { class: 'chips' });
  const setSrc = k => { v.source = k; file = null; v.path = ''; res.replaceChildren(); drawSrc(); };
  function drawSrc() {
    src.replaceChildren(...[['folder', 'Ordner auf dem Server'], ['zip', 'ZIP auf dem Server'], ['upload', 'ZIP von hier hochladen']].map(([k, t]) => h('button', { type: 'button', class: 'btn sm ' + (v.source === k ? 'blue' : 'grey'), onclick: () => setSrc(k) }, t)));
    if (v.source === 'upload') pathBox.replaceChildren(h('label', { class: 'field' }, h('span', null, 'ZIP-Datei mit dem Server'), h('input', { type: 'file', accept: '.zip', onchange: e => { file = e.target.files[0] || null; if (file && !v.name) { nm.value = v.name = file.name.replace(/\.zip$/i, ''); } } })));
    else pathBox.replaceChildren(h('label', { class: 'field' }, h('span', null, v.source === 'folder' ? 'Ordner (voller Pfad, z. B. /home/ich/minecraft)' : 'ZIP-Datei (voller Pfad, z. B. /home/ich/server.zip)'), h('div', { class: 'row' },
      h('input', { type: 'text', value: v.path, placeholder: '/…', autocomplete: 'off', oninput: e => { v.path = e.target.value.trim(); } }),
      v.source === 'folder' ? h('button', { class: 'btn grey sm', type: 'button', onclick: check }, 'Prüfen') : null)));
    mode.replaceChildren(v.source === 'folder' ? h('div', { class: 'stack', style: 'gap:8px' },
      h('label', { class: 'row' }, h('input', { type: 'radio', name: 'gmmode', checked: v.mode === 'copy', onchange: () => { v.mode = 'copy'; } }), h('span', null, h('b', null, 'Kopieren (sicher). '), 'Der alte Ordner bleibt unverändert, der Server liegt danach im Spiele-Ordner.')),
      h('label', { class: 'row' }, h('input', { type: 'radio', name: 'gmmode', checked: v.mode === 'inplace', onchange: () => { v.mode = 'inplace'; } }), h('span', null, h('b', null, 'Am Ort lassen. '), 'Spart Platz. Der Server-Benutzer muss den Ordner lesen und beschreiben dürfen.')),
      h('label', { class: 'row' }, h('input', { type: 'checkbox', onchange: e => { v.fix_owner = e.target.checked; } }), h('span', null, 'Bei „Am Ort lassen“ die Besitzrechte des Ordners auf den Server-Benutzer umstellen.'))) : null);
  }
  async function check() {
    res.replaceChildren(h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Prüfe …'));
    try {
      const i = await api('/api/games/inspect', { path: v.path });
      const row = (a, b) => h('div', { class: 'row' }, h('span', { class: 'hint', style: 'min-width:130px' }, a), h('b', null, b));
      res.replaceChildren(h('div', { class: 'well stack', style: 'gap:6px' }, row('Art', i.kind_name ? i.kind_name + ' ' + i.version : 'nicht erkannt'), row('Port', String(i.port)), row('Welten', i.worlds.join(', ') || '–'), row('Plugins / Mods', i.plugins + ' / ' + i.mods),
        row('Größe', nf(i.size_mb, 0) + ' MB'), i.ram_mb ? row('Arbeitsspeicher', i.ram_mb + ' MB (aus dem Startskript)') : null, row('Besitzer', i.owner || '–'), ...i.warnings.map(w => h('div', { class: 'hint', style: 'color:var(--warn)' }, w))));
      if (!v.name) { nm.value = v.name = (v.path.split('/').filter(Boolean).pop() || 'Server'); }
    } catch (e) { res.replaceChildren(h('div', { class: 'hint', style: 'color:var(--bad)' }, e.message)); }
  }
  const nm = h('input', { type: 'text', maxlength: 40, placeholder: 'Name des Servers', oninput: e => { v.name = e.target.value; } });
  const prog = h('div');
  const go = h('button', { class: 'btn go', onclick: async () => {
    go.disabled = true;
    try {
      const body = { source: v.source, name: v.name, mode: v.mode, eula: v.eula, fix_owner: v.fix_owner };
      if (v.source === 'upload') {
        if (!file) throw new Error('Bitte wähle eine ZIP-Datei.');
        const bar = led(24, ''); prog.replaceChildren(h('div', { class: 'hint' }, 'Wird hochgeladen …'), bar);
        body.upload = await gmUploadFile(file, p => bar.set(p, { color: 'info' }));
      } else body.path = v.path;
      await api('/api/games/import', body); d.close(); toast('Der Server wird importiert.', 'ok'); location.hash = '#/games'; done();
    } catch (e) { fail(e); prog.replaceChildren(); go.disabled = false; }
  } }, 'Importieren');
  const body = h('div', { class: 'stack' }, src, pathBox, res, h('label', { class: 'field' }, h('span', null, 'Name des Servers'), nm), mode,
    h('label', { class: 'row' }, h('input', { type: 'checkbox', onchange: e => { v.eula = e.target.checked; } }), h('span', null, 'Falls noch keine EULA da ist: Ich stimme der ', h('a', { href: 'https://aka.ms/MinecraftEULA', target: '_blank', rel: 'noopener noreferrer' }, 'Minecraft-EULA'), ' zu.')),
    h('p', { class: 'hint' }, 'Art, Version, Port, Welten, Plugins und Speicher werden aus deinen Dateien erkannt. Läuft der Server noch, beende ihn vorher mit /stop im Spiel. Ein ZIP wird sicher entpackt (keine fremden Pfade, keine Verknüpfungen).'), prog);
  drawSrc();
  const d = dialog('Server importieren', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), go]);
}

function ViewGameDetail(root, id) {
  let S0 = null, tab = (location.hash.match(/\?tab=(\w+)/) || [])[1] || 'console', sig = '', hkey = '', statsEl = null;
  if (/[?&]icon=1/.test(location.hash)) GM_ICON_OPEN = true;                  // Klick auf das Symbol: Einstellungen mit aufgeklapptem Symbol-Bereich
  const headBox = h('div', { class: 'plate gmhead' }), tabs = h('div', { class: 'tabs tabs7', role: 'tablist' }), content = h('div');
  root.append(h('div', { class: 'row', style: 'margin-bottom:8px' }, h('a', { class: 'btn lnk', href: '#/games' }, icon('back'), 'Alle Server')), headBox, tabs, content);
  const TABS = [['console', 'Konsole'], ['settings', 'Einstellungen'], ['players', 'Spieler'], ['plugins', 'Plugins / Mods'], ['files', 'Dateien'], ['backups', 'Sicherungen'], ['server', 'Server']];
  let tabView = null, gone = false;
  const act = (a, label) => () => gmAct(id, a, label, poll);
  function drawHead() {
    const s = S0;
    headBox.dataset.st = s.state;
    statsEl = gmStats(s);
    headBox.replaceChildren(h('div', { class: 'row wrap', style: 'gap:16px' }, gmIcon(s, 60), h('div', { class: 'grow', style: 'min-width:0' }, h('div', { class: 'row wrap', style: 'gap:12px' }, h('h2', { style: 'margin:0' }, s.name), gmChip(s.state)),
      h('div', { class: 'hint', style: 'margin-top:2px' }, (s.kind_name || '') + ' ' + (s.version || '') + ' · Port ' + s.port)), h('div', { class: 'row wrap', style: 'gap:8px' }, ...gmButtons(s, act, true))),
      statsEl, ...gmNotes(s));
  }
  function drawTabs() {
    tabs.replaceChildren(...TABS.map(([k, t]) => h('button', { class: 'tab' + (tab === k ? ' on' : ''), role: 'tab', 'aria-selected': String(tab === k), onclick: () => goTab(k) }, t)));
  }
  const unsaved = () => (tab === 'settings' || tab === 'server') && !!content.querySelector('button.btn.go:not(:disabled)');
  async function goTab(k) {
    if (k !== tab && unsaved() && !await confirmBox('Änderungen verwerfen?', 'Du hast Änderungen, die noch nicht gespeichert sind.', 'Verwerfen')) return;
    tab = k; S.hash = '#/games/' + id + '?tab=' + k; history.replaceState(null, '', S.hash);   // Neu laden bleibt im selben Reiter
    drawTabs(); drawTab();
  }
  function drawTab() {
    if (tabView && tabView.stop) tabView.stop();
    content.replaceChildren(); content.classList.remove('gmtabc'); void content.offsetWidth; content.classList.add('gmtabc');
    tabView = ({ console: tConsole, settings: tSettings, players: tPlayers, plugins: tPlugins, files: tFiles, backups: tBackups, server: tServer })[tab](content, () => S0, poll, goTab);
  }
  const keyOf = s => JSON.stringify([s.state, s.name, s.icon, s.err, s.notice, s.problems, s.stage, s.stage_pct, s.kind_name, s.version, s.port, s.pct, s.standby_info]);
  async function poll() {
    try {
      const d = await api('/api/games');
      if (gone) return;                                  // Seite schon verlassen: nichts mehr zeichnen und keine Zeitgeber starten
      if (!d.enabled) { S.me.games = false; refreshNav(); location.hash = '#/overview'; return; }
      const s = d.servers.find(x => x.id === id);
      if (!s) { toast('Diesen Server gibt es nicht mehr.', 'bad'); location.hash = '#/games'; return; }
      const first = !S0; S0 = s; const g = JSON.stringify(s);
      if (g !== sig) {
        sig = g;
        if (keyOf(s) !== hkey) { hkey = keyOf(s); drawHead(); } else { const ns = gmStats(s); statsEl.replaceWith(ns); statsEl = ns; }          // nur Zahlen neu: Knöpfe bleiben stehen
        if (tabView && tabView.update) tabView.update(s);
      }
      if (first) { drawTabs(); drawTab(); }
    } catch (e) { /* nächstes Mal */ }
  }
  poll();
  return { poll: () => { if (!anyDialogOpen()) poll(); }, interval: 2500, dirty: unsaved, stop: () => { gone = true; if (tabView && tabView.stop) tabView.stop(); } };
}

function gmLogLines(text) {                                 // Protokoll mit Farben: Fehler rot, Warnungen gelb, Beitritte grün …
  const frag = document.createDocumentFragment();
  text.split('\n').forEach(ln => {
    if (!ln) return;
    const cls = /TPS from last|There are \d+ of a max of|Average time per tick|Target tick rate/.test(ln) ? 'q' : /\b(ERROR|FATAL|SEVERE)\b|Exception|Caused by/.test(ln) ? 'e' : /\bWARN(ING)?\b/.test(ln) ? 'w' : /joined the game|logged in with entity/.test(ln) ? 'j' : /left the game|lost connection/.test(ln) ? 'l' : /\]: Done \(/.test(ln) ? 'd' : /Stopping server|Saving (worlds|chunks)/.test(ln) ? 's' : '';
    const m = ln.match(/^(\[[^\]]*\])\s?(.*)$/);
    frag.append(h('div', { class: 'lg ' + cls }, ...(m ? [h('span', { class: 'tm' }, m[1] + ' '), m[2]] : [ln])));
  });
  return frag;
}
function tConsole(root, get) {
  const out = h('div', { class: 'logbox well gmlog', tabindex: 0 }), inp = h('input', { type: 'text', maxlength: 250, placeholder: 'Befehl, z. B. say Hallo oder op Name', autocomplete: 'off', 'aria-label': 'Befehl' });
  let pos = -1, stopped = false, busy = false, text = '', shown = '';
  const send = async () => {
    const c = inp.value.trim(); if (!c) return;
    try { await api('/api/games/cmd', { id: get().id, cmd: c }); inp.value = ''; setTimeout(pull, 400); } catch (e) { fail(e); }
  };
  inp.addEventListener('keydown', e => { if (e.key === 'Enter') send(); });
  root.append(h('div', { class: 'plate stack' }, out, h('div', { class: 'row' }, h('div', { class: 'grow' }, inp), h('button', { class: 'btn blue', onclick: send }, 'Senden')),
    h('div', { class: 'hint' }, 'Befehle ohne führenden Schrägstrich, wie in der Server-Konsole. Beispiele: list · say Hallo · whitelist add Name · save-all. Farben: ', h('span', { style: 'color:var(--bad)' }, 'Fehler'), ' · ', h('span', { style: 'color:var(--warn)' }, 'Warnung'), ' · ', h('span', { style: 'color:var(--ok)' }, 'Beitritt'), '.')));
  async function pull() {
    if (stopped || busy) return; busy = true;
    try {
      const r = await api('/api/games/log?id=' + encodeURIComponent(get().id) + '&from=' + pos);
      const stick = out.scrollTop + out.clientHeight >= out.scrollHeight - 30 || pos < 0;
      if (pos >= 0 && r.pos < pos) text = ''; if (pos < 0) text = '';
      text = (text + r.text).slice(-60000); pos = r.pos;
      if (text !== shown) { shown = text; out.replaceChildren(text ? gmLogLines(text.split('\n').slice(-700).join('\n')) : h('div', { class: 'hint' }, 'Noch keine Ausgabe. Starte den Server.')); if (stick) out.scrollTop = out.scrollHeight; }
      else if (!out.textContent) out.replaceChildren(h('div', { class: 'hint' }, 'Noch keine Ausgabe. Starte den Server.'));
    } catch (e) { /* nächstes Mal */ }
    busy = false;
  }
  pull(); const t = setInterval(() => { if (!document.hidden) pull(); }, 1500);
  return { stop: () => { stopped = true; clearInterval(t); } };
}

const GM_GROUPS = [['Allgemein', ['max-players', 'level-name', 'level-seed']], ['Spielregeln', ['difficulty', 'gamemode', 'hardcore', 'pvp', 'force-gamemode', 'spawn-monsters', 'spawn-animals', 'allow-nether', 'allow-flight', 'enable-command-block']],
  ['Zugang und Sicherheit', ['white-list', 'online-mode', 'spawn-protection']], ['Leistung', ['view-distance', 'simulation-distance']]];
const gmPretty = k => { const t = String(k).replace(/["']/g, '').replace(/[-_.]+/g, ' ').trim(); return t.charAt(0).toUpperCase() + t.slice(1); };

function gmSplitTail(r) {                                   // trennt „Wert  # Kommentar“
  let q = '', i = 0;
  for (; i < r.length; i++) {
    const c = r[i];
    if (q) { if (c === '\\' && q === '"') { i++; continue; } if (c === q) q = ''; }
    else if (c === '"' || c === "'") q = c;
    else if (c === '#' && (i === 0 || /\s/.test(r[i - 1]))) break;
  }
  return [r.slice(0, i).trimEnd(), i < r.length ? '  ' + r.slice(i) : ''];
}
function gmQuoteEnd(s, q, from) {                           // Position der schließenden Anführungszeichen (oder -1)
  for (let i = from; i < s.length; i++) {
    if (q === '"') { if (s[i] === '\\') { i++; continue; } if (s[i] === '"') return i; }
    else if (s[i] === "'") { if (s[i + 1] === "'") { i++; continue; } return i; }
  }
  return -1;
}
function gmUnq(t, q) {
  if (q === "'") return t.replace(/''/g, "'");
  return t.replace(/\\(n|t|"|\\|\/)/g, (m, c) => ({ n: '\n', t: '\t', '"': '"', '\\': '\\', '/': '/' }[c]));
}
function gmParseCfg(text, ext) {                            // liest yml, properties und toml zeilenweise; Kommentare davor werden zur Erklärung
  const lines = text.split('\n'), fields = []; let cm = [], stack = [];
  const props = ext === 'properties', toml = ext === 'toml';
  const indentOf = s => s.match(/^\s*/)[0].length;
  const mk = (i, raw, indent, key, sep, rest, path, hint) => {
    let val = rest, tail = '';
    if (!props) [val, tail] = gmSplitTail(rest);
    let q = '', inner = val;
    if (!props && val.length >= 2 && (val[0] === '"' || val[0] === "'") && val[val.length - 1] === val[0]) { q = val[0]; inner = gmUnq(val.slice(1, -1), q); }
    let type = 'text';
    if (!q && /^(true|false)$/i.test(inner)) type = 'bool';
    else if (!q && /^-?\d+(\.\d+)?$/.test(inner)) type = 'number';
    else if (!q && !props && /^[\[{&*!'"]/.test(inner)) type = 'raw';
    return { i, indent, key, sep, val: inner, q, tail, type, path: path.slice(), hint, cr: raw.endsWith('\r') ? '\r' : '', dirty: false };
  };
  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i], ln = raw.replace(/\r$/, ''), t = ln.trim();
    if (!t) { cm = []; continue; }
    if (t[0] === '#' || (props && t[0] === '!')) { cm.push(t.replace(/^[#!]+\s?/, '')); continue; }
    const ind = indentOf(ln);
    if (props) {
      const m = ln.match(/^([^=:\s][^=:]*?)\s*[=:]\s*(.*)$/);
      if (m) fields.push(mk(i, raw, '', m[1], '=', m[2], [], cm));
    } else if (toml) {
      const sec = t.match(/^\[+\s*([^\]]+?)\s*\]+$/);
      if (sec) { stack = [{ indent: -1, key: sec[1] }]; cm = []; continue; }
      const m = ln.match(/^(\s*)([A-Za-z0-9_.\-"']+)\s*=\s*(.*)$/);
      if (m) fields.push(mk(i, raw, m[1], m[2], ' = ', m[3], stack.map(x => x.key), cm));
    } else {
      if (t.startsWith('- ') || t === '-') { cm = []; continue; }
      const m = ln.match(/^(\s*)([^\s#\-:][^:]*?|-[^\s:][^:]*?):(?:\s+(.*))?\s*$/);
      if (m) {
        const rest = (m[3] || '').trim();
        while (stack.length && stack[stack.length - 1].indent >= ind) stack.pop();
        const path = stack.map(x => x.key), v0 = gmSplitTail(rest)[0];
        if (rest === '' || rest[0] === '#') {
          let j = i + 1; while (j < lines.length && (!lines[j].trim() || lines[j].trim()[0] === '#')) j++;
          const nx = (lines[j] || '').replace(/\r$/, '');
          if (nx.trim().startsWith('- ') && indentOf(nx) >= ind) {
            let n = 0; for (let k = j; k < lines.length; k++) { const l2 = lines[k].replace(/\r$/, ''); if (!l2.trim() || l2.trim()[0] === '#') continue; if (l2.trim().startsWith('- ') && indentOf(l2) >= ind) n++; else break; }
            fields.push({ i, indent: m[1], key: m[2], type: 'list', n, path, hint: cm, dirty: false });
          } else stack.push({ indent: ind, key: m[2] });
        } else if (/^[|>][+-]?\d*$/.test(v0)) {                 // Textblock mit | oder >
          let j = i + 1, last = i; const body = [];
          while (j < lines.length) { const l2 = lines[j].replace(/\r$/, ''); if (l2.trim() && indentOf(l2) <= ind) break; body.push(l2); if (l2.trim()) last = j; j++; }
          body.length = last - i;
          const pad = Math.min(...body.filter(x => x.trim()).map(indentOf), 99);
          fields.push({ i, end: last, indent: m[1], key: m[2], sep: ': ', val: body.map(x => x.trim() ? x.slice(pad) : '').join('\n'), type: 'text', block: { hdr: v0, pad: ' '.repeat(pad === 99 ? ind + 2 : pad) }, tail: '', q: '', path, hint: cm, cr: raw.endsWith('\r') ? '\r' : '', dirty: false });
          i = last;
        } else if ((v0[0] === '"' || v0[0] === "'") && gmQuoteEnd(v0, v0[0], 1) < 0 && !(v0.length >= 2 && gmQuoteEnd(v0, v0[0], 1) === v0.length - 1)) {   // Text in Anführungszeichen über mehrere Zeilen
          const q = v0[0]; let acc = v0.slice(1).trimEnd(), j = i + 1, done = false;
          while (j < lines.length && j < i + 60) {
            const seg = lines[j].replace(/\r$/, '').trim(), e = gmQuoteEnd(seg, q, 0), part = e >= 0 ? seg.slice(0, e) : seg;
            acc += part === '' ? '\n' : ((acc && !acc.endsWith('\n') ? ' ' : '') + part);
            if (e >= 0) { done = true; break; }
            j++;
          }
          if (done) { fields.push({ i, end: j, indent: m[1], key: m[2], sep: ': ', val: gmUnq(acc, q), type: 'text', multi: true, tail: '', q, path, hint: cm, cr: raw.endsWith('\r') ? '\r' : '', dirty: false }); i = j; }
          else fields.push(Object.assign(mk(i, raw, m[1], m[2], ': ', rest, path, cm), { type: 'raw' }));
        } else {
          const f = mk(i, raw, m[1], m[2], ': ', rest, path, cm);
          const nx = (lines[i + 1] || '').replace(/\r$/, '');                                   // Text, der in der nächsten Zeile weitergeht: nicht anfassen
          if (f.type !== 'raw' && nx.trim() && indentOf(nx) > ind && !nx.trim().startsWith('#') && !/^[^\s#\-][^:]*:(\s|$)/.test(nx.trim()) && !nx.trim().startsWith('- ')) f.type = 'raw';
          fields.push(f);
        }
      }
    }
    cm = [];
  }
  return { lines, fields, props };
}
function gmEnc(f, v, props) {                               // Wert wieder so schreiben, wie die Datei ihn braucht
  if (f.type === 'bool' || f.type === 'number') return String(v);
  const s = String(v);
  if (props) return s;
  if (f.q === "'" && !/[\n\r]/.test(s)) return "'" + s.replace(/'/g, "''") + "'";
  if (f.q || /[\n\r]/.test(s)) return JSON.stringify(s);
  if (s === '' || /^\s|\s$|[:#]\s|^[-?\[\]{}&*!|>'"%@`]|^(true|false|null|yes|no|on|off|~|-?\d[\d.]*)$/i.test(s)) return JSON.stringify(s);
  return s;
}
function gmCfgText(P) {                                     // die Datei mit den geänderten Werten wieder zusammensetzen
  const L = P.lines.slice();
  P.fields.filter(f => f.dirty && f.type !== 'list').sort((a, b) => b.i - a.i).forEach(f => {
    if (f.block) L.splice(f.i, f.end - f.i + 1, f.indent + f.key + ': ' + f.block.hdr + f.cr, ...String(f.val).split('\n').map(x => (x ? f.block.pad + x : '') + f.cr));
    else if (f.multi) L.splice(f.i, f.end - f.i + 1, f.indent + f.key + ': ' + gmEnc(f, f.val, false) + f.cr);
    else L[f.i] = f.indent + f.key + f.sep + gmEnc(f, f.val, P.props) + (f.tail || '') + f.cr;
  });
  return L.join('\n');
}
function gmCfgForm(text, ext, onChange) {                   // übersichtliches Formular aus einer Konfigurationsdatei
  const P = gmParseCfg(text, ext), box = h('div', { class: 'stack', style: 'gap:12px' }), rows = [];
  const groups = new Map();
  P.fields.forEach(f => { const g = f.path[0] ? gmPretty(f.path[0]) : 'Allgemein'; if (!groups.has(g)) groups.set(g, []); groups.get(g).push(f); });
  const q = h('input', { type: 'search', placeholder: 'Einstellung suchen …', 'aria-label': 'Einstellung suchen' });
  const set = (f, v) => { f.val = v; f.dirty = true; if (onChange) onChange(); };
  const row = f => {
    let ct, sw = false;
    const wide = f.type === 'text' && (f.multi || f.block || String(f.val).length > 28 || /\s.*\s.*\s/.test(String(f.val)));
    if (f.type === 'bool') { sw = true; ct = rocker(/^true$/i.test(f.val), async on => { set(f, on ? 'true' : 'false'); }, gmPretty(f.key)); }
    else if (f.type === 'number') ct = h('input', { type: 'number', step: 'any', value: f.val, 'aria-label': gmPretty(f.key), oninput: e => set(f, e.target.value === '' ? '0' : e.target.value) });
    else if (wide) {
      const v = String(f.val), nl = (v.match(/\n/g) || []).length;
      ct = h('textarea', { rows: Math.min(12, Math.max(2, nl + 1 + Math.ceil(v.length / 90))), 'aria-label': gmPretty(f.key), spellcheck: 'false', style: 'min-height:44px;resize:vertical;line-height:1.45', oninput: e => set(f, f.multi || f.block ? e.target.value : e.target.value.replace(/\n/g, ' ')) }, v);
    }
    else if (f.type === 'text') ct = h('input', { type: 'text', value: f.val, 'aria-label': gmPretty(f.key), oninput: e => set(f, e.target.value) });
    else ct = h('span', { class: 'chip' }, f.type === 'list' ? 'Liste mit ' + f.n + ' Einträgen' : 'nur im Text');
    const r = h('div', { class: 'gmrow' + (wide ? ' wide' : '') }, h('div', { class: 'lb' }, f.path.length > 1 ? h('div', { class: 'path' }, f.path.slice(1).map(gmPretty).join(' › ')) : null, h('b', null, gmPretty(f.key)), f.hint && f.hint.length ? h('div', { class: 'hint' }, f.hint.join(' ').replace(/([!=\-_*#~.])\1{2,}/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 300)) : null),
      h('div', { class: 'ct' + (sw || f.type === 'list' || f.type === 'raw' ? ' sw' : '') }, ct));
    r.dataset.s = (gmPretty(f.key) + ' ' + f.path.join(' ') + ' ' + (f.hint || []).join(' ')).toLowerCase(); rows.push(r);
    return r;
  };
  const dets = [];
  groups.forEach((fl, g) => { const d = h('details', { class: 'gmgroup', open: groups.size <= 2 }, h('summary', null, gmPretty(g), h('span', { class: 'n' }, fl.length)), ...fl.map(row)); dets.push(d); });
  q.addEventListener('input', () => { const s = q.value.trim().toLowerCase(); rows.forEach(r => { r.style.display = !s || r.dataset.s.includes(s) ? '' : 'none'; }); dets.forEach(d => { if (s) d.open = true; d.style.display = !s || [...d.querySelectorAll('.gmrow')].some(r => r.style.display !== 'none') ? '' : 'none'; }); });
  box.append(P.fields.length > 8 ? q : null, ...dets);
  if (!P.fields.length) box.append(h('div', { class: 'hint' }, 'In dieser Datei wurden keine einfachen Einstellungen gefunden. Nutze die Textansicht.'));
  return { el: box, count: P.fields.length, getText: () => gmCfgText(P) };
}

const MC_HEX = { '0': '#000000', '1': '#0000aa', '2': '#00aa00', '3': '#00aaaa', '4': '#aa0000', '5': '#aa00aa', '6': '#ffaa00', '7': '#aaaaaa', '8': '#555555', '9': '#5555ff', a: '#55ff55', b: '#55ffff', c: '#ff5555', d: '#ff55ff', e: '#ffff55', f: '#ffffff' };
const MC_NAMES = { '0': 'Schwarz', '1': 'Dunkelblau', '2': 'Dunkelgrün', '3': 'Türkis', '4': 'Dunkelrot', '5': 'Lila', '6': 'Gold', '7': 'Grau', '8': 'Dunkelgrau', '9': 'Blau', a: 'Grün', b: 'Hellblau', c: 'Rot', d: 'Rosa', e: 'Gelb', f: 'Weiß' };
function gmMcHtml(text, target) {                           // zeigt Text mit &-Codes wie Minecraft (mit flackerndem &k)
  let col = '', fl = {}, buf = '', i = 0; const spans = [];
  const flush = () => { if (!buf) return; const sp = h('span', { class: Object.keys(fl).filter(k => fl[k] && k !== 'k').join(' ') + (fl.k ? ' mck' : ''), style: col ? 'color:' + col : '' }, buf); spans.push(sp); buf = ''; };
  while (i < text.length) {
    const c = text[i];
    if (c === '&' && i + 1 < text.length) {
      const n = text[i + 1].toLowerCase();
      if (n === '#' && /^[0-9a-fA-F]{6}$/.test(text.slice(i + 2, i + 8))) { flush(); col = '#' + text.slice(i + 2, i + 8); fl = {}; i += 8; continue; }
      if (MC_HEX[n]) { flush(); col = MC_HEX[n]; fl = {}; i += 2; continue; }
      if ('lmnok'.includes(n)) { flush(); fl = Object.assign({}, fl, { [{ l: 'b', m: 's', n: 'u', o: 'i', k: 'k' }[n]]: true }); i += 2; continue; }
      if (n === 'r') { flush(); col = ''; fl = {}; i += 2; continue; }
    }
    buf += c; i++;
  }
  flush();
  target.replaceChildren(...spans);
}
const gmHex = n => Math.round(n).toString(16).padStart(2, '0');
function gmGradient(plain, c1, c2) {                         // Farbverlauf: pro Buchstabe eine Hex-Farbe
  const a = [1, 3, 5].map(i => parseInt(c1.slice(i, i + 2), 16)), b = [1, 3, 5].map(i => parseInt(c2.slice(i, i + 2), 16)), n = Math.max(1, plain.length - 1);
  return [...plain].map((ch, k) => ch === ' ' ? ch : '&#' + [0, 1, 2].map(j => gmHex(a[j] + (b[j] - a[j]) * k / n)).join('') + ch).join('');
}
function gmRainbow(plain) {
  const hsl = (hh) => { const f = n => { const k = (n + hh / 30) % 12; return 0.5 - 0.5 * Math.max(-1, Math.min(k - 3, 9 - k, 1)); }; return [f(0) * 255, f(8) * 255, f(4) * 255]; };
  const n = Math.max(1, plain.length);
  return [...plain].map((ch, k) => ch === ' ' ? ch : '&#' + hsl(k / n * 330).map(gmHex).join('') + ch).join('');
}
const gmStrip = t => t.replace(/&#[0-9a-fA-F]{6}|&[0-9a-fk-orA-FK-OR]/g, '');

let GM_MOTD_OPEN = false, GM_ICON_OPEN = false;
const gmIcon = (s, px) => h('a', { href: '#/games/' + s.id + '?tab=settings&icon=1', title: s.icon ? 'Server-Symbol ändern' : 'Server-Symbol festlegen', style: 'display:inline-flex;flex:none;text-decoration:none' },
  s.icon ? h('img', { src: s.icon, alt: 'Server-Symbol', width: px, height: px, style: 'image-rendering:pixelated;border-radius:5px;background:#000' })
    : h('span', { class: 'gmicon0', style: 'width:' + px + 'px;height:' + px + 'px;font-size:' + Math.round(px * 0.55) + 'px' }, '＋'));

async function gmIconCard(box, get) {                       // Server-Symbol (64 x 64 PNG) ändern
  const d = await api('/api/games/icon', { id: get().id });
  let cur = d.icon, img = null, savedAt = '';
  const cv = h('canvas', { width: 64, height: 64, style: 'width:128px;height:128px;image-rendering:pixelated;border-radius:8px;background:repeating-conic-gradient(#2a2a2e 0 25%,#1e1e22 0 50%) 0 0/16px 16px;border:2px solid var(--line)' });
  const ctx = cv.getContext('2d'); ctx.imageSmoothingQuality = 'high';
  const zoom = h('input', { type: 'range', min: 1, max: 4, step: 0.05, value: 1, 'aria-label': 'Zoom' }), px = h('input', { type: 'range', min: 0, max: 100, value: 50, 'aria-label': 'Ausschnitt waagerecht' }), py = h('input', { type: 'range', min: 0, max: 100, value: 50, 'aria-label': 'Ausschnitt senkrecht' });
  const mini = h('span', { style: 'margin-left:auto;display:flex' });
  const stTxt = h('span', { class: 'grow hint' }, 'Keine Änderungen');
  const saveB = h('button', { class: 'btn go sm', disabled: true, onclick: async () => {
    try { const r = await api('/api/games/icon', { id: get().id, op: 'set', data: cv.toDataURL('image/png').split(',')[1] }); cur = r.icon; img = null; savedAt = gmStamp(); upd(); toast(r.running ? 'Gespeichert. Die Serverliste zeigt es nach dem nächsten Neustart des Servers.' : 'Gespeichert.', 'ok'); } catch (e) { fail(e); }
  } }, 'Speichern');
  const delB = h('button', { class: 'btn grey sm', onclick: async () => { if (!await confirmBox('Symbol entfernen?', 'Der Server hat danach das Standard-Symbol.', 'Entfernen')) return; try { const r = await api('/api/games/icon', { id: get().id, op: 'delete' }); cur = r.icon; img = null; upd(); toast('Entfernt.', 'ok'); } catch (e) { fail(e); } } }, 'Symbol entfernen');
  function draw() {
    ctx.clearRect(0, 0, 64, 64);
    if (img) { const side = Math.min(img.width, img.height) / zoom.value, sx = (img.width - side) * px.value / 100, sy = (img.height - side) * py.value / 100; ctx.drawImage(img, sx, sy, side, side, 0, 0, 64, 64); }
    else if (cur) { const i = new Image(); i.onload = () => { ctx.clearRect(0, 0, 64, 64); ctx.drawImage(i, 0, 0, 64, 64); }; i.src = cur; }
  }
  function upd() {
    const dirty = !!img;
    stTxt.textContent = dirty ? '● Neues Symbol noch nicht gespeichert' : (savedAt ? '✓ Gespeichert um ' + savedAt : (cur ? 'Aktuelles Symbol' : 'Noch kein eigenes Symbol')); stTxt.style.color = dirty ? 'var(--warn)' : (savedAt ? 'var(--ok)' : '');
    saveB.disabled = !dirty; delB.style.display = cur ? '' : 'none';
    mini.replaceChildren(...(cur ? [h('img', { src: cur, alt: '', width: 28, height: 28, style: 'image-rendering:pixelated;border-radius:5px' })] : []));
    draw();
  }
  const fileIn = h('input', { type: 'file', accept: 'image/*', style: 'display:none', onchange: () => {
    const f = fileIn.files[0]; fileIn.value = ''; if (!f) return;
    if (f.size > 12 * 1024 * 1024) return toast('Das Bild ist zu groß (höchstens 12 MB).', 'bad');
    const im = new Image(), url = URL.createObjectURL(f);
    im.onload = () => { img = im; zoom.value = 1; px.value = 50; py.value = 50; URL.revokeObjectURL(url); upd(); };
    im.onerror = () => { URL.revokeObjectURL(url); toast('Dieses Bild lässt sich nicht öffnen.', 'bad'); };
    im.src = url;
  } });
  [zoom, px, py].forEach(x => x.addEventListener('input', draw));
  const sl = (t, el) => h('label', { class: 'field', style: 'min-width:150px;flex:1' }, h('span', null, t), el);
  box.append(h('details', { class: 'gmgroup', style: 'overflow:visible', open: GM_ICON_OPEN, ontoggle: e => { GM_ICON_OPEN = e.target.open; } },
    h('summary', { class: 'gh', style: 'border-radius:13px;gap:12px' }, 'Symbol in der Serverliste', mini, h('span', { class: 'hint', style: 'font-weight:500;font-size:13px;white-space:nowrap' }, 'Ändern ▾')),
    h('div', { class: 'gmsave', style: 'margin:14px 14px 0' }, stTxt, delB, saveB),
    h('div', { class: 'row wrap', style: 'padding:14px;gap:20px;align-items:flex-start' }, cv,
      h('div', { class: 'stack', style: 'flex:1;min-width:260px;gap:10px' },
        h('div', { class: 'hint' }, 'Das kleine Bild neben dem Servernamen in der Minecraft-Serverliste. Wähle ein beliebiges Bild: Das Panel schneidet es quadratisch zu und macht daraus 64 × 64 Pixel (PNG). Mit den Reglern bestimmst du den Ausschnitt.'),
        h('div', { class: 'row wrap', style: 'gap:8px' }, fileIn, h('button', { class: 'btn blue sm', onclick: () => fileIn.click() }, 'Bild auswählen …')),
        h('div', { class: 'row wrap', style: 'gap:12px' }, sl('Zoom', zoom), sl('Ausschnitt ←→', px), sl('Ausschnitt ↑↓', py)),
        h('div', { class: 'hint' }, 'Minecraft liest das Symbol beim Start des Servers. Im Standby zeigt das ServerPanel es sofort.')))));
  upd();
  if (/[?&]icon=1/.test(location.hash)) setTimeout(() => { const el = box.querySelector('details:last-child'); if (el) el.scrollIntoView({ block: 'center', behavior: 'smooth' }); }, 350);
}


async function gmMotdCard(box, get) {
  const d = await api('/api/games/motd', { id: get().id });
  const lines = d.motd.replace(/\r/g, '').split('\n'); let base = JSON.stringify([d.motd, d.frames]), savedAt = '';
  const in1 = h('input', { type: 'text', maxlength: 400, value: lines[0] || '', placeholder: 'Zeile 1, z. B. &6&lMein Server', 'aria-label': 'Zeile 1' }), in2 = h('input', { type: 'text', maxlength: 400, value: lines[1] || '', placeholder: 'Zeile 2, z. B. &aViel Spaß!', 'aria-label': 'Zeile 2' });
  let focus = in1; in1.addEventListener('focus', () => { focus = in1; }); in2.addEventListener('focus', () => { focus = in2; });
  const mini = h('span', { class: 'gmmotd', style: 'margin-left:auto;padding:3px 10px;min-height:0;font-size:13px;max-width:55%;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-weight:500' });
  const prev = h('div', { class: 'gmmotd' }), frames = h('textarea', { rows: 7, spellcheck: 'false', placeholder: 'Bild 1, Zeile 1\nBild 1, Zeile 2\n---\nBild 2, Zeile 1\nBild 2, Zeile 2', style: 'font-family:var(--mono,monospace);font-size:13px', 'aria-label': 'Animation im Standby' }, d.frames.join('\n---\n'));
  const cur = () => [in1.value, in2.value].filter((x, i) => i === 0 || x.trim() !== '').join('\n');
  const frameList = () => frames.value.split(/\n-{3,}\s*\n?/).map(x => x.replace(/^\n+|\n+$/g, '')).filter(x => x.trim());
  const stTxt = h('span', { class: 'grow hint' }, 'Keine Änderungen');
  const saveB = h('button', { class: 'btn go sm', disabled: true, onclick: async () => {
    try { const r = await api('/api/games/motd', { id: get().id, op: 'set', motd: cur(), frames: frameList() }); base = JSON.stringify([cur(), frameList()]); savedAt = gmStamp(); upd(); toast(r.running ? 'Gespeichert. Die Serverliste zeigt es nach dem nächsten Neustart des Servers.' : 'Gespeichert.', 'ok'); } catch (e) { fail(e); }
  } }, 'Speichern');
  let fi = 0;
  function upd() {
    const dirty = JSON.stringify([cur(), frameList()]) !== base;
    stTxt.textContent = dirty ? '● Ungespeicherte Änderungen' : (savedAt ? '✓ Gespeichert um ' + savedAt : 'Keine Änderungen'); stTxt.style.color = dirty ? 'var(--warn)' : (savedAt ? 'var(--ok)' : ''); saveB.disabled = !dirty;
    gmMcHtml(cur() || '&7Ein Minecraft-Server', prev);
    gmMcHtml((cur().split('\n')[0]) || '&7Ein Minecraft-Server', mini);
  }
  const ins = txt => { const el = focus, a = el.selectionStart == null ? el.value.length : el.selectionStart, b = el.selectionEnd == null ? a : el.selectionEnd; el.value = el.value.slice(0, a) + txt + el.value.slice(b); el.focus(); el.setSelectionRange(a + txt.length, a + txt.length); upd(); };
  const sw = Object.keys(MC_HEX).map(k => h('button', { type: 'button', class: 'gmsw', style: 'background:' + MC_HEX[k], title: MC_NAMES[k] + ' (&' + k + ')', 'aria-label': MC_NAMES[k], onclick: () => ins('&' + k) }));
  const fm = [['&l', 'Fett', 'F', 'font-weight:800'], ['&o', 'Kursiv', 'K', 'font-style:italic'], ['&n', 'Unterstrichen', 'U', 'text-decoration:underline'], ['&m', 'Durchgestrichen', 'D', 'text-decoration:line-through'], ['&k', 'Zauber-Schrift (flackert)', '?', ''], ['&r', 'Zurücksetzen', 'Z', '']]
    .map(([c, t, l, st]) => h('button', { type: 'button', class: 'btn grey sm', title: t + ' (' + c + ')', style: st, onclick: () => ins(c) }, l));
  const c1 = h('input', { type: 'color', value: '#ff5555', 'aria-label': 'Startfarbe', style: 'width:38px;height:30px;padding:0;border:0;background:none' }), c2 = h('input', { type: 'color', value: '#5555ff', 'aria-label': 'Endfarbe', style: 'width:38px;height:30px;padding:0;border:0;background:none' });
  const onLine = fn => () => { const el = focus; el.value = fn(gmStrip(el.value)); upd(); };
  [in1, in2, frames].forEach(x => x.addEventListener('input', upd));
  box.replaceChildren(h('details', { class: 'gmgroup', style: 'overflow:visible', open: GM_MOTD_OPEN, ontoggle: e => { GM_MOTD_OPEN = e.target.open; } }, h('summary', { class: 'gh', style: 'border-radius:13px;gap:12px' }, 'Beschreibung in der Serverliste', mini, h('span', { class: 'hint', style: 'font-weight:500;font-size:13px;white-space:nowrap' }, 'Bearbeiten ▾')),
    h('div', { class: 'gmsave', style: 'margin:14px 14px 0' }, stTxt, saveB),
    h('div', { class: 'stack', style: 'padding:14px;gap:12px' },
      h('div', { class: 'hint' }, 'Das ist der Text, den Spieler unter dem Servernamen sehen. Farben und Formate mit den Knöpfen oder von Hand (&c rot, &l fett, &#ff8800 beliebige Farbe ab Minecraft 1.16).'),
      h('div', { class: 'gmtool' }, ...sw, h('span', { style: 'width:8px' }), ...fm),
      h('div', { class: 'gmtool' }, h('span', { class: 'hint' }, 'Farbverlauf:'), c1, c2, h('button', { type: 'button', class: 'btn grey sm', onclick: onLine(p => gmGradient(p, c1.value, c2.value)) }, 'auf die Zeile anwenden'), h('button', { type: 'button', class: 'btn grey sm', onclick: onLine(gmRainbow) }, '🌈 Regenbogen'), h('button', { type: 'button', class: 'btn lnk', onclick: onLine(p => p) }, 'Farben der Zeile entfernen')),
      h('div', { class: 'gmcols', style: 'grid-template-columns:repeat(auto-fit,minmax(260px,1fr))' }, h('label', { class: 'field' }, h('span', null, 'Zeile 1'), in1), h('label', { class: 'field' }, h('span', null, 'Zeile 2'), in2)),
      h('div', null, h('div', { class: 'hint', style: 'margin-bottom:6px' }, 'So sieht es aus (die Schrift in Minecraft ist etwas anders):'), prev),
      h('details', null, h('summary', { style: 'cursor:pointer;font-weight:650' }, 'Animation für den Standby (optional)'),
        h('div', { class: 'stack', style: 'gap:8px;padding-top:8px' }, h('div', { class: 'hint' }, 'Schläft der Server (Standby), beantwortet das ServerPanel die Serverliste selbst und kann dabei wechselnde Bilder zeigen (alle 1,5 Sekunden das nächste). Jedes Bild hat zwei Zeilen, Bilder trennst du mit einer Zeile ---. Beim laufenden Server liest Minecraft die Beschreibung nur beim Start. Eine Animation im Betrieb geht nur mit einem MOTD-Plugin.'), frames,
          h('div', { class: 'gmmotd', id: 'gm-anim' }, 'Vorschau: wird beim Tippen sichtbar'))))));
  const anim = box.querySelector('#gm-anim');
  const tick = () => { if (!anim.isConnected) return; const fl = frameList(); if (fl.length) { fi = (fi + 1) % fl.length; gmMcHtml(fl[fi], anim); } else anim.textContent = 'Keine Animation: Der Standby zeigt den Standardtext.'; };
  const t1 = setInterval(() => { if (!anim.isConnected) { clearInterval(t1); clearInterval(t2); return; } tick(); }, 1500);
  const t2 = setInterval(() => { box.querySelectorAll('.mck').forEach(e => { e.textContent = [...e.textContent].map(c => c === ' ' ? c : 'abcdefghijklmnopqrstuvwxyz0123456789#%&$'[Math.floor(Math.random() * 40)]).join(''); }); }, 120);
  upd(); tick();
}

function tSettings(root, get) {
  const propsBox = h('div', { class: 'stack' }), filesBox = h('div', { class: 'stack' }), motdBox = h('div', { class: 'stack', style: 'gap:10px' });
  root.append(h('div', { class: 'stack', style: 'gap:18px' }, motdBox, propsBox, h('div', null, h('h3', { style: 'margin:6px 0 4px' }, 'Plugin- und Mod-Einstellungen'), h('div', { class: 'hint' }, 'Die Konfigurationsdateien deiner Plugins, als Formular. Die Erklärungen kommen aus den Kommentaren der Dateien.')), filesBox));
  async function loadProps(saved) {
    const d = await api('/api/games/props', { id: get().id }), vals = {}, cur = d.values, sch = {}; d.schema.forEach(s => { sch[s.key] = s; });
    let saveB; const bar = h('div', { class: 'gmsave', style: 'margin-top:12px' }), cnt = h('span', { class: 'grow hint', style: saved ? 'color:var(--ok)' : '' }, saved ? '✓ Gespeichert um ' + gmStamp() : 'Keine Änderungen');
    const dirty = () => { const n = Object.keys(vals).length; cnt.textContent = n ? '● ' + n + ' Änderung(en) nicht gespeichert' + (d.running ? ' · gelten nach einem Neustart' : '') : 'Keine Änderungen'; cnt.style.color = n ? 'var(--warn)' : ''; if (saveB) saveB.disabled = !n; };
    const ctl = s => {
      const [t, lo, hi] = s.type.split(':');
      if (t === 'bool') return h('div', { class: 'ct sw' }, rocker(cur[s.key] === 'true', async on => { vals[s.key] = on; dirty(); }, s.label));
      let el;
      if (t === 'choice') { el = h('select', { 'aria-label': s.label, onchange: e => { vals[s.key] = e.target.value; dirty(); } }, ...lo.split(',').map(o => h('option', { value: o }, o))); el.value = cur[s.key] || lo.split(',')[0]; }
      else if (t === 'int') el = h('input', { type: 'number', min: lo, max: hi, value: cur[s.key], 'aria-label': s.label, oninput: e => { vals[s.key] = e.target.value; dirty(); } });
      else el = h('input', { type: 'text', value: cur[s.key], 'aria-label': s.label, oninput: e => { vals[s.key] = e.target.value; dirty(); } });
      return h('div', { class: 'ct' }, el);
    };
    const used = new Set(), cards = GM_GROUPS.map(([g, keys]) => {
      const ks = keys.filter(k => sch[k]); ks.forEach(k => used.add(k));
      return h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, g), ...ks.map(k => h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, sch[k].label), sch[k].hint ? h('div', { class: 'hint' }, sch[k].hint) : null), ctl(sch[k]))));
    });
    bar.append(cnt, h('button', { class: 'btn grey sm', onclick: () => { loadProps(); } }, 'Verwerfen'), (saveB = h('button', { class: 'btn go sm', disabled: true, onclick: async () => {
      try { await api('/api/games/props', { id: get().id, set: vals }); toast(d.running ? 'Gespeichert. Gilt nach dem nächsten Neustart des Servers.' : 'Gespeichert.', 'ok'); loadProps(true); } catch (e) { fail(e); }
    } }, 'Speichern')));
    propsBox.replaceChildren(h('div', null, h('h3', { style: 'margin:0 0 4px' }, 'Spiel-Einstellungen'), h('div', { class: 'hint' }, d.has_file ? 'Die wichtigsten Einstellungen deines Servers.' : 'Die Datei server.properties gibt es noch nicht. Sie wird beim ersten Start des Servers angelegt.')),
      ...(d.has_file ? [bar, h('div', { class: 'gmset', style: 'margin-top:14px' }, cards[1], cards[0], cards[2], cards[3])] : []));
  }
  async function loadFiles() {
    const fl = (await api('/api/games/files', { id: get().id, op: 'list' })).files.map(f => f.path || f);
    let focus = GM_FOCUS; GM_FOCUS = '';
    const list = h('div', { class: 'gmfiles' }), ed = h('div', { class: 'gmgroup', style: 'overflow:visible' }, h('div', { class: 'gh', style: 'border-radius:13px 13px 0 0' }, 'Datei wählen'), h('div', { style: 'padding:16px' }, h('div', { class: 'hint' }, 'Wähle links eine Datei.')));
    const search = h('input', { type: 'search', placeholder: 'Datei oder Plugin suchen …', 'aria-label': 'Datei suchen', value: focus || '' });
    const norm = x => x.toLowerCase().replace(/[^a-z0-9]/g, '');
    let cur = '';
    function draw() {
      const s = norm(search.value), m = fl.filter(p => !s || norm(p).includes(s));
      list.replaceChildren(...(m.length ? m.map(p => h('button', { class: 'gmfile' + (p === cur ? ' on' : ''), onclick: () => open(p) }, p)) : [h('div', { class: 'hint', style: 'padding:8px' }, 'Nichts gefunden. Neue Plugins legen ihre Dateien beim ersten Start an.')]));
    }
    async function open(p) {
      cur = p; draw();
      try {
        const r = await api('/api/games/files', { id: get().id, op: 'get', path: p }), ext = p.split('.').pop().toLowerCase();
        let mode = ['yml', 'yaml', 'properties', 'toml'].includes(ext) ? 'form' : 'text', form = null;
        const area = h('textarea', { rows: 18, spellcheck: 'false', 'aria-label': 'Dateiinhalt', style: 'font-family:var(--mono,monospace);font-size:13px', value: r.text }), body = h('div', { style: 'padding:14px' });
        const modeBtn = h('button', { class: 'btn grey sm', onclick: () => { if (mode === 'form') { area.value = form.getText(); mode = 'text'; } else { mode = 'form'; } show(); } });
        const hdr = h('div', { class: 'gh', style: 'border-radius:13px 13px 0 0' }, h('span', { class: 'grow' }, p), modeBtn);
        function show() {
          modeBtn.textContent = mode === 'form' ? 'Als Text bearbeiten' : 'Als Formular';
          if (mode === 'form') { form = gmCfgForm(area.value, ext, mark); if (!form.count) { mode = 'text'; modeBtn.textContent = 'Als Formular'; body.replaceChildren(h('div', { class: 'hint', style: 'margin-bottom:8px' }, 'Diese Datei hat keine einfachen Einstellungen (Listen oder verschachtelte Einträge), darum die Textansicht.'), area); return; } body.replaceChildren(form.el); } else { body.replaceChildren(area); }
        }
        const stx = h('span', { class: 'grow hint' }, 'Keine Änderungen');
        const save = h('button', { class: 'btn go sm', disabled: true, onclick: async () => {
          try { const res = await api('/api/games/files', { id: get().id, op: 'put', path: p, text: mode === 'form' ? form.getText() : area.value }); toast(res.running ? 'Gespeichert. Gilt nach dem nächsten Neustart.' : 'Gespeichert.', 'ok'); if (mode === 'form') { area.value = form.getText(); } stx.textContent = '✓ Gespeichert um ' + gmStamp() + (res.running ? ' · gilt nach einem Neustart' : ''); stx.style.color = 'var(--ok)'; save.disabled = true; } catch (e) { fail(e); }
        } }, 'Speichern');
        function mark() { stx.textContent = '● Ungespeicherte Änderungen'; stx.style.color = 'var(--warn)'; save.disabled = false; }
        area.addEventListener('input', mark);
        if (mode === 'text') modeBtn.style.display = 'none';
        ed.replaceChildren(hdr, h('div', { class: 'gmsave', style: 'margin:14px 14px 0' }, stx, save), body); show();
      } catch (e) { fail(e); }
    }
    search.addEventListener('input', draw);
    filesBox.replaceChildren(h('div', { class: 'gmcols' }, h('div', { class: 'gmgroup', style: 'padding:14px' }, search, list), ed));
    draw();
    if (focus) { const s = norm(focus), m = fl.filter(p => norm(p).includes(s)); if (m.length) open(m[0]); else { toast('„' + focus + '“ hat noch keine Einstellungsdatei. Sie entsteht beim ersten Start des Servers.', 'warn'); search.value = ''; draw(); } }
  }
  gmMotdCard(motdBox, get).catch(fail); gmIconCard(motdBox, get).catch(fail); loadProps().catch(fail); loadFiles().catch(fail);
  return {};
}

function tPlayers(root, get) {
  const box = h('div', { class: 'stack' }); let stopped = false;
  root.append(h('div', { class: 'plate stack' }, box));
  async function load(op, name) {
    if (stopped) return;
    try {
      const d = await api('/api/games/players', { id: get().id, op, name });
      const list = (title, names, btns) => h('div', null, h('div', { class: 'pt' }, title + ' (' + names.length + ')'), names.length ? h('div', { class: 'chips' }, ...names.map(n0 => { const n = typeof n0 === 'string' ? n0 : n0.name; return h('span', { class: 'chip gmpl', title: (n0 && n0.reason) || '' }, gmAvatar(n), n, ...btns.map(([lbl, o]) => h('button', { class: 'btn lnk', style: 'padding:0 4px;min-height:0', title: lbl, onclick: () => load(o, n) }, lbl))); })) : h('div', { class: 'hint' }, 'Niemand'));
      const inp = h('input', { type: 'text', maxlength: 20, placeholder: 'Spielername', 'aria-label': 'Spielername' });
      const one = (lbl, o, cls) => h('button', { class: 'btn sm ' + (cls || 'grey'), disabled: !d.running, onclick: () => inp.value.trim() && load(o, inp.value.trim()) }, lbl);
      box.replaceChildren(!d.running ? h('div', { class: 'hint' }, 'Der Server läuft nicht. Aktionen gehen nur, solange er läuft.') : null,
        list('Gerade online', d.online, [['Kick', 'kick']]), h('div', { class: 'row wrap' }, h('div', { class: 'grow', style: 'min-width:180px' }, inp), one('Op', 'op'), one('Op weg', 'deop'), one('Whitelist +', 'wl_add'), one('Whitelist −', 'wl_remove'), one('Sperren', 'ban', 'stop'), one('Entsperren', 'pardon')),
        list('Operatoren', d.ops, [['×', 'deop']]), list('Whitelist' + (d.whitelist_on ? ' (aktiv)' : ' (nicht aktiv)'), d.whitelist, [['×', 'wl_remove']]), list('Gesperrt', d.banned, [['×', 'pardon']]));
    } catch (e) { fail(e); }
  }
  load('list');
  return { stop: () => { stopped = true; }, update: () => { } };
}


function tPlugins(root, get, refresh, goTab) {
  const box = h('div', { class: 'stack' }); let U = null, checking = false;
  root.append(box);
  const hue = s => { let x = 0; for (const c of s) x = (x * 31 + c.charCodeAt(0)) % 360; return x; };
  async function check() {
    checking = true; load();
    try { U = (await api('/api/games/plugin_check', { id: get().id })).items; const n = U.filter(u => u.status === 'update').length; toast(n ? n + ' Update(s) gefunden.' : 'Alles aktuell.', 'ok'); } catch (e) { fail(e); }
    checking = false; load();
  }
  async function updOne(u) {
    try { await api('/api/games/plugin_update', { id: get().id, folder: u.folder, file: u.file }); toast('Aktualisiert. Gilt nach dem Start. Die alte Datei liegt in .sp-old.', 'ok'); await check(); } catch (e) { fail(e); }
  }
  async function updDev(u) {
    if (!await confirmBox('Entwickler-Build holen?', 'Das ist eine Vorabversion (' + u.dev.version + ', ' + u.dev.date + ') vom Entwickler. Sie ist weniger geprüft und kann Fehler haben. Mach vorher ein Backup. Die alte Datei bleibt in .sp-old liegen.', 'Entwickler-Build holen', 'stop')) return;
    try { await api('/api/games/plugin_update', { id: get().id, folder: u.folder, file: u.file, dev: true }); toast('Entwickler-Build geladen. Gilt nach dem Start. Die alte Datei liegt in .sp-old.', 'ok'); await check(); } catch (e) { fail(e); }
  }
  async function replaceFile(p, f, force) {
    if (!f) return;
    if (!/\.jar$/i.test(f.name)) return toast('Es muss eine .jar-Datei sein.', 'bad');
    try {
      const up = await gmUploadFile(f, () => { });
      try { await api('/api/games/plugin_replace', { id: get().id, folder: p.folder, file: p.file, upload: up, name: f.name, force: !!force }); }
      catch (e) {
        if (!force && /anderes Plugin/.test(e.message) && await confirmBox('Anderes Plugin?', e.message, 'Trotzdem ersetzen', 'stop')) { await api('/api/games/plugin_replace', { id: get().id, folder: p.folder, file: p.file, upload: up, name: f.name, force: true }); } else throw e;
      }
      toast('Ersetzt. Gilt nach dem Start. Die alte Datei liegt in .sp-old.', 'ok'); U = null; load();
    } catch (e) { if (e.message) fail(e); }
  }
  async function updAll() {
    if (!await confirmBox('Alles aktualisieren?', 'Der Server muss aus sein. Die alten Dateien bleiben im Ordner .sp-old erhalten. Prüfsummen und Plugin-Namen werden kontrolliert.', 'Aktualisieren', 'blue')) return;
    for (const u of (U || []).filter(x => x.status === 'update' && x.auto)) { try { await api('/api/games/plugin_update', { id: get().id, folder: u.folder, file: u.file }); } catch (e) { fail(e); break; } }
    await check();
  }
  async function load(body) {
    try {
      const d = await api('/api/games/plugins', Object.assign({ id: get().id }, body || {}));
      const folder = d.folders[0] || (d.kind === 'fabric' ? 'mods' : 'plugins'), isMods = folder === 'mods';
      const fi = h('input', { type: 'file', accept: '.jar' }), pr = h('div');
      const add = h('button', { class: 'btn blue sm', onclick: async () => {
        const f = fi.files[0]; if (!f) return toast('Bitte wähle eine .jar-Datei.', 'bad');
        if (!/\.jar$/i.test(f.name)) return toast('Es muss eine .jar-Datei sein.', 'bad');
        add.disabled = true; const bar = led(24, ''); pr.replaceChildren(bar);
        try { const up = await gmUploadFile(f, p => bar.set(p, { color: 'info' })); await api('/api/games/plugin_add', { id: get().id, upload: up, name: f.name, folder }); toast('Hinzugefügt. Gilt nach einem Neustart.', 'ok'); load(); } catch (e) { fail(e); }
        add.disabled = false; pr.replaceChildren();
      } }, 'Hinzufügen');
      const stOf = {}; (U || []).forEach(u => { stOf[u.folder + '/' + u.file] = u; });
      const nUpd = (U || []).filter(u => u.status === 'update' && u.auto).length;
      const card = (p, i) => {
        const u = stOf[p.folder + '/' + p.file];
        return h('div', { class: 'gmplug' + (p.enabled ? '' : ' off'), style: '--i:' + i },
          h('div', { class: 'row' }, h('div', { class: 'gmav', style: 'background:hsl(' + hue(p.name) + ' 50% 42%)' }, p.name.charAt(0).toUpperCase()), h('div', { class: 'grow', style: 'min-width:0' }, h('b', { style: 'word-break:break-word' }, p.name), h('div', { class: 'hint' }, (p.version ? 'Version ' + p.version + ' · ' : '') + fmtB(p.size))),
            rocker(p.enabled, async () => { await load({ op: 'toggle', folder: p.folder, name: p.file }); }, p.name)),
          p.state && p.state !== 'unknown' ? h('div', { class: 'row wrap', style: 'gap:6px' }, p.state === 'loaded' ? h('span', { class: 'chip ok' }, '● geladen') : p.state === 'incompat' ? h('span', { class: 'chip warn', title: p.why || '' }, '⚠ passt wahrscheinlich nicht zur Version') : p.state === 'untested' ? h('span', { class: 'chip warn', title: p.why || '' }, '⚠ Version laut Plugin nicht getestet') : p.state === 'off' ? h('span', { class: 'chip' }, '○ ausgeschaltet') : h('span', { class: 'chip bad', title: p.why || '' }, '● nicht geladen'), p.why && !['loaded', 'off', 'incompat', 'untested', 'failed'].includes(p.state) ? h('span', { class: 'hint', style: 'color:var(--bad);font-size:12.5px;overflow-wrap:anywhere;min-width:0' }, p.why) : null) : null,
          p.selfupd ? h('div', { class: 'row wrap', style: 'gap:6px' }, h('span', { class: 'chip warn', title: p.selfupd }, '⚠ Plugin meldet: Update da')) : null,
          (() => { const t = [['incompat', 'untested', 'failed'].includes(p.state) && p.why ? h('div', { class: 'hint', style: 'color:var(--bad);font-size:12.5px;overflow-wrap:anywhere' }, p.why) : null,
          p.state === 'incompat' || p.state === 'failed' ? h('div', { class: 'hint', style: 'color:var(--warn);font-size:12.5px' }, p.state === 'incompat' ? 'Das Protokoll zeigt einen Fehler, der zu diesem Plugin gehört. Es ist wahrscheinlich zu alt für diese Minecraft-Version. Hol die neueste Version, auch wenn „aktuell“ dasteht: Manche Entwickler bieten die passende nur als Entwickler-Build an.' : 'Das Plugin ließ sich nicht starten. Meist ist es zu alt oder zu neu für diese Minecraft-Version. Hol die passende Version und starte den Server neu.') : null,
          p.state === 'untested' ? h('div', { class: 'hint', style: 'color:var(--warn);font-size:12.5px' }, 'Das Plugin schreibt selbst ins Protokoll, dass es deine Minecraft-Version noch nicht kennt. Es kann trotzdem laufen. Schau, ob es ein Update gibt.') : null,
          p.selfupd ? h('div', { class: 'hint', style: 'color:var(--warn);font-size:12.5px;overflow-wrap:anywhere' }, h('span', null, 'Das Plugin meldet selbst im Protokoll, dass es ein Update gibt:'), ' ', p.selfupd) : null,
          u && u.status !== 'unknown' && u.compat === 'untested' ? h('div', { class: 'hint', style: 'color:var(--warn);font-size:12.5px' }, h('span', null, 'Der Entwickler nennt deine Minecraft-Version nicht als getestet.'), u.tested && u.tested.length ? h('span', null, ' Genannt:') : null, u.tested && u.tested.length ? ' ' + u.tested.join(', ') : null) : null,
          u && u.status !== 'unknown' && u.compat === 'unknown' ? h('div', { class: 'hint', style: 'font-size:12.5px' }, 'Diese Quelle sagt nichts dazu, ob es zu deiner Minecraft-Version passt.') : null,
          ].filter(Boolean); return t.length ? h('details', null, h('summary', { style: 'cursor:pointer;color:var(--info);font-weight:600;font-size:13px' }, 'Details anzeigen'), h('div', { class: 'stack', style: 'gap:6px;margin-top:6px' }, ...t)) : null; })(),
          u && u.dev ? h('div', { class: 'row wrap', style: 'gap:6px' }, h('span', { class: 'chip warn', title: 'Vorabversion des Entwicklers, weniger geprüft' }, h('span', null, 'Entwickler-Build'), ' ' + u.dev.version + ' · ' + u.dev.date),
            u.dev.auto ? h('button', { class: 'btn grey sm', onclick: () => updDev(u) }, 'Entwickler-Build holen …') : null,
            u.dev.page ? h('a', { class: 'btn grey sm', href: u.dev.page, target: '_blank', rel: 'noopener noreferrer' }, 'Seite öffnen') : null) : null,
          u ? h('div', { class: 'row wrap', style: 'gap:6px' }, u.status === 'update' ? h('span', { class: 'chip warn' }, 'Update ' + u.version) : u.status === 'ok' ? (p.state === 'incompat' || p.state === 'failed' ? h('span', { class: 'chip', title: 'Laut Quelle die neueste Version, aber der Server meldet ein Problem' }, 'aktuell laut Quelle') : h('span', { class: 'chip ok', title: 'Das ist die neueste Version bei dieser Quelle. Es sagt nicht, ob sie zu deiner Minecraft-Version passt.' }, 'aktuell')) : h('span', { class: 'chip', title: 'Auf Modrinth, Hangar, GitHub und SpigotMC nicht gefunden' }, 'Quelle unbekannt'),
            u.source_name ? h('span', { class: 'chip info' }, u.source_name) : null) : null,
          h('div', { class: 'row wrap', style: 'gap:6px' },
            u && u.status === 'update' && u.auto ? h('button', { class: 'btn go sm', onclick: () => updOne(u) }, 'Aktualisieren') : null,
            u && u.status === 'update' && !u.auto && u.page ? h('a', { class: 'btn blue sm', href: u.page, target: '_blank', rel: 'noopener noreferrer' }, 'Seite öffnen') : null,
            (() => { const inp = h('input', { type: 'file', accept: '.jar', style: 'display:none', onchange: () => { replaceFile(p, inp.files[0]); inp.value = ''; } });
              return h('span', null, inp, h('button', { class: 'btn ' + (u && u.status === 'update' && !u.auto ? 'go' : 'grey') + ' sm', title: 'Neue Version von deinem Rechner hochladen und die alte ersetzen', onclick: () => inp.click() }, 'Datei ersetzen')); })(),
            h('button', { class: 'btn grey sm', onclick: () => { GM_FOCUS = p.name; goTab('settings'); } }, 'Einstellungen'),
            h('div', { class: 'grow' }), h('button', { class: 'btn lnk', onclick: async () => { if (await confirmBox('Datei löschen?', p.file + ' wird gelöscht.', 'Löschen')) load({ op: 'delete', folder: p.folder, name: p.file }); } }, 'Löschen')));
      };
      box.replaceChildren(
        h('div', { class: 'row wrap' }, h('div', { class: 'grow' }, h('h3', { style: 'margin:0' }, (isMods ? 'Mods' : 'Plugins') + ' (' + d.items.length + ')'), h('div', { class: 'hint' }, 'Updates werden bei Modrinth, Hangar, GitHub und SpigotMC gesucht.')),
          h('button', { class: 'btn grey sm', disabled: checking, onclick: check }, checking ? 'Suche läuft …' : 'Nach Updates suchen'), nUpd ? h('button', { class: 'btn go sm', onclick: updAll }, 'Alle aktualisieren (' + nUpd + ')') : null),
        d.items.length ? h('div', { class: 'gmplugs' }, ...d.items.map((p, i) => card(p, i))) : gmEmpty('plugin', isMods ? 'Noch keine Mods' : 'Noch keine Plugins', 'Lade unten eine .jar-Datei hoch. Plugins bringen neue Funktionen, zum Beispiel Karten, Teleports oder Rechteverwaltung.'),
        h('div', { class: 'gmdrop' }, h('div', { class: 'grow', style: 'min-width:220px' }, h('b', null, isMods ? 'Mod hinzufügen' : 'Plugin hinzufügen'), h('div', { class: 'hint' }, 'Eine .jar-Datei von deinem Rechner. Nur aus vertrauenswürdigen Quellen: Ein Plugin kann alles, was der Server-Benutzer darf. Gilt nach einem Neustart.' + (d.running ? ' Der Server läuft gerade.' : ''))), fi, add), pr);
    } catch (e) { fail(e); }
  }
  load();
  return {};
}

function tFiles(root, get) {
  const id = get().id; let cwd = '', L = [], sortK = 'name', sortD = 1, q = '', sel = new Set(), running = false, trunc = false, free = null;
  const crumb = h('div', { class: 'gmcrumb' }), tbl = h('div', { class: 'gmfs' }), info = h('div', { class: 'hint' }), prog = h('div', { class: 'stack', style: 'gap:6px' });
  const fin = h('input', { type: 'file', multiple: true, style: 'display:none', onchange: () => { upload([...fin.files]); fin.value = ''; } });
  const search = h('input', { type: 'search', placeholder: 'In diesem Ordner suchen …', 'aria-label': 'Suchen', oninput: e => { q = e.target.value.toLowerCase(); draw(); } });
  const join = n => (cwd ? cwd + '/' : '') + n;
  const when = t => new Date(t * 1000).toLocaleString(LOC(), { dateStyle: 'short', timeStyle: 'short' });
  const TEXT = /\.(txt|yml|yaml|json|properties|toml|conf|cfg|ini|log|md|sh|xml|csv|mcmeta|lang|cfg|secret|env|html|js|py|bat|list)$/i;
  const fs = async (op, extra) => api('/api/games/fs', Object.assign({ id, op }, extra || {}));
  async function load(path) {
    try {
      const r = await fs('list', { path: path == null ? cwd : path });
      cwd = r.path; L = r.entries; running = r.running; trunc = r.truncated; free = r.free_gb; sel = new Set(); draw();
    } catch (e) { fail(e); if (path != null && path !== '') load(''); }
  }
  function draw() {
    const parts = cwd ? cwd.split('/') : [];
    crumb.replaceChildren(h('button', { onclick: () => load('') }, 'Server-Ordner'), ...parts.flatMap((p, i) => [h('i', null, '›'), h('button', { onclick: () => load(parts.slice(0, i + 1).join('/')) }, p)]));
    let rows = L.filter(e => !q || e.name.toLowerCase().includes(q));
    rows.sort((a, b) => (b.dir - a.dir) || (sortK === 'size' ? (a.size - b.size) * sortD : sortK === 'date' ? (a.mtime - b.mtime) * sortD : a.name.localeCompare(b.name, 'de', { numeric: true }) * sortD));
    const hd = (k, t) => h('span', { onclick: () => { if (sortK === k) sortD = -sortD; else { sortK = k; sortD = 1; } draw(); } }, t + (sortK === k ? (sortD > 0 ? ' ↑' : ' ↓') : ''));
    const all = h('input', { type: 'checkbox', 'aria-label': 'Alle auswählen', checked: rows.length > 0 && rows.every(e => sel.has(e.name)), onchange: e => { rows.forEach(x => e.target.checked ? sel.add(x.name) : sel.delete(x.name)); draw(); } });
    const out = [h('div', { class: 'gmfsr hd' }, all, hd('name', 'Name'), h('span', { class: 'sz' }, hd('size', 'Größe')), h('span', { class: 'dt' }, hd('date', 'Geändert')), h('span'))];
    if (cwd) out.push(h('div', { class: 'gmfsr' }, h('span'), h('button', { class: 'nm dir', onclick: () => load(cwd.split('/').slice(0, -1).join('/')) }, icon('back'), 'Eine Ebene höher'), h('span'), h('span'), h('span')));
    rows.forEach(e => {
      const nm = e.dir ? h('button', { class: 'nm dir', onclick: () => load(join(e.name)) }, icon('folder'), e.name) : h('button', { class: 'nm', onclick: () => (TEXT.test(e.name) || e.size < 200000) ? edit(e) : download(e) }, icon('file'), e.name, e.link ? h('span', { class: 'chip', style: 'margin-left:6px' }, 'Verknüpfung') : null);
      out.push(h('div', { class: 'gmfsr' }, h('input', { type: 'checkbox', 'aria-label': e.name + ' auswählen', checked: sel.has(e.name), onchange: ev => { ev.target.checked ? sel.add(e.name) : sel.delete(e.name); upd(); } }), nm,
        h('span', { class: 'sz hint' }, e.dir ? '' : fmtB(e.size)), h('span', { class: 'dt hint' }, when(e.mtime)),
        h('div', { class: 'ac' }, !e.dir && /\.zip$/i.test(e.name) ? h('button', { class: 'btn grey', onclick: () => unzip(e) }, 'Entpacken') : null, !e.dir ? h('button', { class: 'btn grey', onclick: () => edit(e) }, 'Bearbeiten') : null, !e.dir ? h('button', { class: 'btn grey', onclick: () => download(e) }, 'Laden') : null,
          h('button', { class: 'btn grey', onclick: () => rename(e) }, 'Umbenennen'), h('button', { class: 'btn lnk', onclick: () => del([e.name]) }, 'Löschen'))));
    });
    if (!rows.length) out.push(h('div', { class: 'gmfsr' }, h('span'), h('span', { class: 'hint' }, q ? 'Nichts gefunden.' : 'Dieser Ordner ist leer.')));
    tbl.replaceChildren(...out); upd();
  }
  const delBtn = h('button', { class: 'btn stop sm', style: 'display:none', onclick: () => del([...sel]) });
  function upd() {
    delBtn.style.display = sel.size ? '' : 'none'; delBtn.textContent = sel.size + ' löschen';
    info.textContent = L.length + ' Einträge' + (trunc ? ' (nur die ersten 3000 werden gezeigt)' : '') + (free != null ? ' · frei: ' + nf(free, 0) + ' GB' : '') + (running ? ' · Der Server läuft: Änderungen an Dateien, die er gerade benutzt, können überschrieben werden.' : '');
  }
  async function edit(e) {
    try {
      const p = join(e.name), r = await fs('read', { path: p });
      const area = h('textarea', { rows: 24, spellcheck: 'false', 'aria-label': 'Inhalt', style: 'font-family:var(--mono,monospace);font-size:13px;width:100%;resize:vertical;tab-size:2', value: r.text });
      const save = async () => { try { const x = await fs('write', { path: p, text: area.value }); toast(x.running ? 'Gespeichert. Gilt meist erst nach einem Neustart.' : 'Gespeichert.', 'ok'); d.close(); load(); } catch (er) { fail(er); } };
      area.addEventListener('keydown', ev => { if ((ev.ctrlKey || ev.metaKey) && ev.key === 's') { ev.preventDefault(); save(); } if (ev.key === 'Tab') { ev.preventDefault(); const s0 = area.selectionStart; area.setRangeText('  ', s0, area.selectionEnd, 'end'); } });
      const d = dialog(p, h('div', { class: 'stack' }, area, h('div', { class: 'hint' }, 'Strg+S speichert. Tab rückt ein.' + (r.running ? ' Der Server läuft gerade.' : ''))), [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: save }, 'Speichern')]);
    } catch (er) {
      if (/keine Textdatei|größer als 2 MB/.test(er.message)) { if (await confirmBox('Nicht bearbeitbar', er.message + ' Herunterladen?', 'Herunterladen', 'blue')) download(e); } else fail(er);
    }
  }
  async function download(e) {
    if (e.size > 300 * 1024 * 1024) return toast('Die Datei ist größer als 300 MB. Hol sie direkt vom Server (z. B. per SFTP).', 'bad');
    const note = h('div', { class: 'hint' }, e.name + ' wird geladen …'); prog.append(note);
    try {
      const parts = []; let off = 0;
      for (;;) {
        const r = await fs('read_chunk', { path: join(e.name), offset: off }), bin = atob(r.data), u = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
        parts.push(u); off += u.length; note.textContent = e.name + ': ' + fmtB(off) + ' von ' + fmtB(r.size);
        if (r.done) break;
      }
      const a = h('a', { href: URL.createObjectURL(new Blob(parts)), download: e.name }); document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
    } catch (er) { fail(er); }
    note.remove();
  }
  async function rename(e) {
    const n = await askText('Umbenennen', 'Neuer Name für „' + e.name + '“:', e.name);
    if (!n || n === e.name) return;
    try { await fs('rename', { path: join(e.name), name: n }); load(); } catch (er) { fail(er); }
  }
  async function del(names) {
    const txt = names.length === 1 ? '„' + names[0] + '“ wird gelöscht' + (L.find(x => x.name === names[0] && x.dir) ? ' (mit allem darin)' : '') + '. Das lässt sich nicht rückgängig machen.' : names.length + ' Einträge werden gelöscht (Ordner mit allem darin). Das lässt sich nicht rückgängig machen.';
    if (!await confirmBox('Wirklich löschen?', txt + (running ? ' Der Server läuft gerade.' : ''), 'Löschen')) return;
    try { await fs('delete', { paths: names.map(join) }); toast('Gelöscht.', 'ok'); load(); } catch (er) { fail(er); }
  }
  async function unzip(e) {
    if (!await confirmBox('ZIP entpacken?', '„' + e.name + '“ wird in einen neuen Ordner neben der Datei entpackt.', 'Entpacken', 'blue')) return;
    toast('Wird entpackt …', 'ok');
    try { const r = await fs('unzip', { path: join(e.name) }); toast('Entpackt nach „' + r.folder + '“.', 'ok'); load(); } catch (er) { fail(er); }
  }
  async function mkdir() { const n = await askText('Neuer Ordner', 'Name des Ordners:', 'neuer-ordner'); if (!n) return; try { await fs('mkdir', { path: cwd, name: n }); load(); } catch (er) { fail(er); } }
  async function newFile() {
    const n = await askText('Neue Datei', 'Name der Datei (zum Beispiel notizen.txt):', 'neue-datei.txt'); if (!n) return;
    try { await fs('write', { path: join(n), text: '' }); await load(); const e = L.find(x => x.name === n); if (e) edit(e); } catch (er) { fail(er); }
  }
  async function upload(files) {
    for (const f of files) {
      const bar = led(24, ''), line = h('div', null, h('div', { class: 'hint' }, f.name + ' (' + fmtB(f.size) + ')'), bar); prog.append(line);
      try {
        const up = await gmUploadFile(f, p => bar.set(p, { color: 'info' }), true);
        try { await fs('import_upload', { path: cwd, upload: up, name: f.name }); }
        catch (e) { if (/gibt es hier schon/.test(e.message) && await confirmBox('Datei ersetzen?', e.message + ' Soll die alte Datei überschrieben werden?', 'Überschreiben', 'stop')) await fs('import_upload', { path: cwd, upload: up, name: f.name, overwrite: true }); else throw e; }
        toast(f.name + ' hochgeladen.', 'ok');
      } catch (e) { fail(e); }
      line.remove();
    }
    load();
  }
  tbl.addEventListener('dragover', e => { e.preventDefault(); tbl.classList.add('drag'); });
  tbl.addEventListener('dragleave', () => tbl.classList.remove('drag'));
  tbl.addEventListener('drop', e => { e.preventDefault(); tbl.classList.remove('drag'); const fl = [...(e.dataTransfer.files || [])]; if (fl.length) upload(fl); });
  root.append(h('div', { class: 'stack' }, h('div', { class: 'row wrap' }, crumb, h('div', { class: 'grow' }), fin, h('button', { class: 'btn blue sm', onclick: () => fin.click() }, 'Hochladen'), h('button', { class: 'btn grey sm', onclick: mkdir }, 'Neuer Ordner'), h('button', { class: 'btn grey sm', title: 'Den ganzen Server als ZIP-Datei herunterladen', onclick: () => gmDownloadZip(id) }, 'Alles als ZIP'), h('button', { class: 'btn grey sm', onclick: newFile }, 'Neue Datei'), h('button', { class: 'btn grey sm', onclick: () => load() }, 'Aktualisieren'), delBtn),
    search, tbl, info, prog, h('div', { class: 'hint' }, 'Tipp: Dateien lassen sich auch auf die Liste ziehen. Nur Dateien im Ordner dieses Servers sind erreichbar. Gelöschtes ist weg: Mach vorher eine Sicherung.')));
  load('');
  return {};
}

function tBackups(root, get) {
  const box = h('div', { class: 'stack' }); let busy = false;
  root.append(h('div', { class: 'plate stack' }, box));
  const lblChip = l => !l ? null : /update/.test(l) ? h('span', { class: 'chip info' }, 'vor Update') : /wiederherstellung/.test(l) ? h('span', { class: 'chip warn' }, 'vor Zurückspielen') : l === 'auto' ? h('span', { class: 'chip ok' }, 'automatisch') : h('span', { class: 'chip' }, l);
  async function load(body) {
    try {
      const d = await api('/api/games/backup', Object.assign({ id: get().id }, body || { op: 'list' }));
      const mx = Math.max(1, ...d.items.map(b => b.size));
      box.replaceChildren(h('div', { class: 'row wrap' }, h('div', { class: 'pt grow' }, 'Sicherungen'), h('button', { class: 'btn grey sm', title: 'Den ganzen Server (nicht nur die Welten) als ZIP-Datei auf deinen Rechner laden', onclick: () => gmDownloadZip(get().id) }, 'Ganzen Server als ZIP laden'), h('button', { class: 'btn blue sm', onclick: () => load({ op: 'create' }) }, 'Welten jetzt sichern')),
        h('div', { class: 'gmstats', style: 'margin-top:0' }, gmStat('Server gesamt', fmtB(d.total_mb * 1048576)), gmStat('Welten', fmtB(d.worlds_mb * 1048576), null, null, 'so groß wird eine Sicherung etwa'), gmStat('Aufgehoben', d.items.length + ' von ' + d.keep, d.items.length / d.keep * 100, 'info', d.days ? 'älter als ' + d.days + ' Tage wird gelöscht' : 'nie nach Alter gelöscht'), gmStat('Automatisch', d.auto_hours ? 'alle ' + d.auto_hours + ' Std' : 'aus')),
        d.worlds.length ? h('div', { class: 'row wrap', style: 'gap:6px' }, ...d.worlds.map(w => h('span', { class: 'chip' }, w.name + ' ' + fmtB(w.mb * 1048576)))) : null,
        h('div', { class: 'hint' }, 'Gesichert werden nur die Minecraft-Welten, so wie ein Backup-Plugin es täte. Plugins, Einstellungen und der Rest stehen im zentralen Server-Backup. Einstellbar im Tab „Server“. Liegen in ' + d.dir + ' (nur für root lesbar) · frei: ' + nf(d.free_gb, 0) + ' GB. Läuft der Server, wird er kurz angehalten (Speichern aus/an), damit die Welt stimmt.'),
        d.items.length ? h('div', { class: 'stack gmbks', style: 'gap:8px' }, ...d.items.map((b, i) => h('div', { class: 'gmbk', style: '--i:' + i },
          h('div', { class: 'grow', style: 'min-width:0' }, h('div', { class: 'row wrap', style: 'gap:8px' }, h('b', null, b.t ? new Date(b.t * 1000).toLocaleString(LOC()) : b.file), lblChip(b.label)),
            h('div', { class: 'row', style: 'gap:10px;margin-top:6px' }, h('div', { class: 'gmbar', style: 'flex:1;max-width:260px;margin:0' }, h('i', { style: 'width:' + Math.max(3, b.size / mx * 100) + '%;background:var(--info)' })), h('span', { class: 'hint' }, fmtB(b.size)))),
          h('button', { class: 'btn grey sm', onclick: async () => { if (await confirmBox('Sicherung zurückspielen?', 'Der Server wird gestoppt. Vorher wird der jetzige Stand automatisch gesichert.', 'Zurückspielen', 'blue')) load({ op: 'restore', file: b.file }); } }, 'Zurückspielen'),
          h('button', { class: 'btn lnk', onclick: async () => { if (await confirmBox('Sicherung löschen?', b.file, 'Löschen')) load({ op: 'delete', file: b.file }); } }, 'Löschen')))) : gmEmpty('backup', 'Noch keine Sicherung', 'Drücke „Welten jetzt sichern“ oder stelle im Tab „Server“ die automatische Sicherung ein. Gesichert werden nur die Minecraft-Welten.'));
    } catch (e) { fail(e); }
  }
  load();
  return {};
}

function tServer(root, get) {
  const s0 = get(); const v = { standby_on: s0.standby_on, standby_min: s0.standby_min, spar_on: s0.spar_on, spar_min: s0.spar_min, spar_pct: s0.spar_pct, name: s0.name, ram_mb: s0.ram_mb, port: s0.port, autostart: s0.autostart, autorestart: s0.autorestart, backup_hours: s0.backup_hours, backup_keep: s0.backup_keep, backup_days: s0.backup_days, cpu_pct: s0.cpu_pct };
  const row = (title, hint, ctl, sw) => h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, title), hint ? h('div', { class: 'hint' }, hint) : null), h('div', { class: 'ct' + (sw ? ' sw' : '') }, ctl));
  const num = (k, title, hint, min, max) => row(title, hint, h('input', { type: 'number', min, max, value: v[k], 'aria-label': title, oninput: e => { v[k] = e.target.value === '' ? '' : +e.target.value; } }));
  const cores = s0.cores || 1, near = (opts, val) => opts.reduce((b, o) => Math.abs(o[1] - val) < Math.abs(b[1] - val) ? o : b, opts[0]);
  const LV = [['Unbegrenzt', 0, 'ohne Grenze'], ['Stark', Math.max(50, cores * 75), 'bis zu ¾ des Prozessors'], ['Mittel', Math.max(50, cores * 50), 'bis zur Hälfte'], ['Wenig', Math.max(50, cores * 25), 'bis zu ¼']];
  const SV = [['Etwas', Math.max(25, cores * 50), 'halber Prozessor'], ['Normal', Math.max(25, cores * 25), 'ein Viertel'], ['Stark', Math.max(25, cores * 10), 'ein Zehntel']];
  const seg = (k, title, hint, opts) => {                                   // einfache Auswahl statt Prozentzahl
    const box = h('div', { class: 'row wrap', style: 'gap:6px' }), info = h('div', { class: 'hint' });
    const draw = () => {
      const cur = v[k] ? near(opts.filter(o => o[1] > 0), v[k]) : opts[0];
      box.replaceChildren(...opts.map(o => h('button', { type: 'button', class: 'btn sm ' + (o === cur ? 'blue' : 'grey'), onclick: () => { v[k] = o[1]; draw(); } }, o[0])));
      info.textContent = cur[1] ? cur[2] + ' (' + (cur[1] >= 100 ? 'etwa ' + nf(cur[1] / 100, 1) + ' von ' + cores + ' Kernen' : 'weniger als ein Kern') + ')' : 'Der Server darf alles nutzen.';
    };
    draw();
    return h('div', { class: 'gmrow wide' }, h('div', { class: 'lb' }, h('b', null, title), hint ? h('div', { class: 'hint' }, hint) : null), h('div', { class: 'ct' }, box, info));
  };
  const sw = (k, title, hint) => row(title, hint, rocker(!!v[k], async on => { v[k] = on; }, title), true);
  const KINDN = { paper: 'Paper', purpur: 'Purpur', fabric: 'Fabric', vanilla: 'Vanilla' };
  const typeSel = h('select', { 'aria-label': 'Servertyp', onchange: () => loadVers() }, ...Object.entries(KINDN).map(([k, t]) => h('option', { value: k }, t)));
  const verSel = h('select', { 'aria-label': 'Version' }), verBtn = h('button', { class: 'btn blue sm' }, 'Ändern');
  const canUpd = ['paper', 'purpur', 'vanilla', 'fabric'].includes(s0.kind);
  typeSel.value = canUpd ? s0.kind : 'paper';
  async function loadVers() {
    verSel.replaceChildren(h('option', null, 'Lädt …'));
    try { const r = await api('/api/games/versions', { kind: typeSel.value }); verSel.replaceChildren(...r.versions.map(x => h('option', { value: x }, x + (typeSel.value === s0.kind && x === s0.version ? ' (jetzt)' : '')))); verSel.value = r.versions.includes(s0.version) ? s0.version : r.versions[0]; }
    catch (e) { verSel.replaceChildren(h('option', null, 'nicht ladbar')); }
  }
  if (canUpd) loadVers();
  verBtn.onclick = async () => {
    const kind = typeSel.value, sw = kind !== s0.kind, down = verSel.value && s0.version && !sw && verSel.value !== s0.version;
    const txt = sw ? 'Der Typ wechselt von ' + s0.kind_name + ' zu ' + KINDN[kind] + ' ' + verSel.value + '. Welten und Einstellungen bleiben, die Plugins bleiben auch (bei Paper und Purpur). Eigene Funktionen des alten Typs, zum Beispiel purpur.yml, gelten danach nicht mehr. Vorher werden die Welten gesichert. Der Server darf dabei nicht laufen.'
      : 'Vorher werden die Welten gesichert. Danach wird die Server-Datei ausgetauscht. Der Server darf dabei nicht laufen.';
    if (!await confirmBox(sw ? 'Servertyp wechseln?' : 'Version ändern?', txt, 'Ändern', 'blue')) return;
    const go = async extra => api('/api/games/update', Object.assign({ id: s0.id, kind, version: verSel.value, downgrade: !!down }, extra || {}));
    try { await go(); toast(sw ? 'Der Wechsel läuft.' : 'Die Aktualisierung läuft.', 'ok'); } catch (e) {
      if (/ältere Version/.test(e.message) && await confirmBox('Ältere Version?', e.message, 'Trotzdem', 'stop')) { try { await go({ downgrade: true }); toast('Die Aktualisierung läuft.', 'ok'); } catch (e2) { fail(e2); } }
      else if (/Fabric nutzt Mods/.test(e.message) && await confirmBox('Plugins und Mods passen nicht', e.message, 'Trotzdem wechseln', 'stop')) { try { await go({ ack_incompat: true, downgrade: true }); toast('Der Wechsel läuft.', 'ok'); } catch (e2) { fail(e2); } }
      else if (!/ältere Version|Fabric nutzt Mods/.test(e.message)) fail(e);
    }
  };
  const bkBox = h('div', { class: 'gmgroup' }); let bkOn = v.backup_hours > 0;
  function drawBk() {
    bkBox.replaceChildren(h('div', { class: 'gh' }, 'Sicherungen'),
      row('Welten automatisch sichern', 'Aus: Es wird nur gesichert, wenn du „Jetzt sichern“ drückst (und vor Updates). Gesichert werden nur die Minecraft-Welten; Plugins und Einstellungen sichert das zentrale Server-Backup.', rocker(bkOn, async on => { bkOn = on; v.backup_hours = on ? (v.backup_hours > 0 ? v.backup_hours : 24) : 0; drawBk(); }, 'Automatisch sichern'), true),
      bkOn ? num('backup_hours', 'Alle … Stunden', 'Wie oft gesichert wird.', 1, 720) : null, num('backup_keep', 'Höchstens so viele Sicherungen aufheben', 'Gesichert werden nur die Minecraft-Welten. Ältere Sicherungen werden gelöscht.', 1, 50),
      num('backup_days', 'Sicherungen löschen nach … Tagen', '0 = nie. Die neueste Sicherung bleibt immer.', 0, 3650));
  }
  drawBk();
  const nameIn = h('input', { type: 'text', maxlength: 40, value: v.name, 'aria-label': 'Name', oninput: e => { v.name = e.target.value; } });
  let base = JSON.stringify(v), savedAt = '';
  const stTxt = h('span', { class: 'grow hint' }, 'Keine Änderungen');
  const saveBtn = h('button', { class: 'btn go', disabled: true, onclick: async () => { try { await api('/api/games/edit', Object.assign({ id: s0.id }, v)); base = JSON.stringify(v); savedAt = gmStamp(); upd(); toast('Gespeichert.', 'ok'); } catch (e) { fail(e); } } }, 'Speichern');
  const upd = () => { const d = JSON.stringify(v) !== base; stTxt.textContent = d ? '● Ungespeicherte Änderungen' : (savedAt ? '✓ Gespeichert um ' + savedAt : 'Keine Änderungen'); stTxt.style.color = d ? 'var(--warn)' : (savedAt ? 'var(--ok)' : ''); saveBtn.disabled = !d; };
  const saveBar = h('div', { class: 'gmsave' }, stTxt, h('span', { class: 'hint' }, 'Name, Port und Speicher gelten ab dem nächsten Start.'), saveBtn);
  for (const ev of ['input', 'change']) root.addEventListener(ev, () => setTimeout(upd, 30));
  root.addEventListener('click', () => setTimeout(upd, 150));
  root.append(h('div', { class: 'stack', style: 'gap:14px' },
    saveBar,
    h('div', { class: 'gmset' },
      h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Allgemein'), row('Name', '', nameIn), row('Symbol', 'Das kleine Bild neben dem Namen in der Serverliste.', h('div', { class: 'row', style: 'gap:8px' }, gmIcon(s0, 30), h('a', { class: 'btn grey sm', href: '#/games/' + s0.id + '?tab=settings&icon=1' }, s0.icon ? 'Ändern …' : 'Festlegen …')), true), num('port', 'Port', 'Über diesen Port kommen die Spieler.', 1024, 65535)),
      h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Leistung'), num('ram_mb', 'Arbeitsspeicher (MB)', 'Ändern geht nur, wenn der Server aus ist.', 512), seg('cpu_pct', 'Wie viel Prozessor darf der Server nutzen?', 'Stärker = der Server darf mehr vom Prozessor beanspruchen (läuft flüssiger, braucht mehr Strom). Wenig = er wird gebremst.', LV)),
      h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Automatik'), sw('autostart', 'Mit dem ServerPanel starten', 'Der Server startet, sobald das ServerPanel (der Rechner) hochfährt.'), sw('autorestart', 'Nach Absturz neu starten', 'Höchstens 3 Mal in 10 Minuten, danach Meldung per Telegram.')),
      bkBox,
      h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Standby bei leerem Server', s0.state === 'standby' ? h('span', { class: 'chip info', style: 'margin-left:8px' }, 'schläft gerade') : null),
        row('Server ausschalten, wenn niemand online ist', 'Ist eine Weile niemand online, wird der Server sauber beendet (die Welt wird gespeichert). Das ServerPanel wartet dann auf demselben Anschluss. Verbindet sich jemand, startet der Server von selbst. Der Spieler sieht „Der Server wacht gerade auf“ und muss nach etwa einer Minute noch einmal auf Verbinden klicken. Nur für Minecraft Java.', rocker(!!v.standby_on, async on => { v.standby_on = on; }, 'Standby'), true),
        num('standby_min', 'Nach … Minuten ohne Spieler', 'Erst dann wird der Server ausgeschaltet.', 1, 1440)),
      h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Sparmodus bei leerem Server', s0.spar_active ? h('span', { class: 'chip ok', style: 'margin-left:8px' }, 'gerade aktiv') : null),
        row('Weniger Prozessor, wenn niemand online ist', s0.systemd ? 'Ist eine Weile niemand auf dem Server, bekommt er weniger Prozessorzeit. Das spart Strom, vor allem bei Plugins mit Hintergrundarbeit (z. B. Karten). Sobald jemand beitritt, gilt wieder alles normal.' : 'Dafür braucht das System systemd (systemd-run). Hier nicht vorhanden.', rocker(!!v.spar_on && s0.systemd, async on => { if (!s0.systemd) throw new Error('Dafür braucht das System systemd.'); v.spar_on = on; }, 'Sparmodus'), true),
        num('spar_min', 'Nach … Minuten ohne Spieler', 'Erst dann wird gebremst.', 1, 240), seg('spar_pct', 'Wie stark soll gebremst werden?', 'Je stärker, desto mehr Strom wird gespart. Sobald jemand beitritt, läuft der Server wieder normal.', SV)),
    canUpd ? h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Servertyp und Version'), h('div', { class: 'gmrow wide' }, h('div', { class: 'lb' }, h('b', null, 'Jetzt: ' + s0.kind_name + ' ' + s0.version), h('div', { class: 'hint' }, 'Du kannst die Version ändern oder den Typ wechseln, zum Beispiel von Purpur zu Paper. Vorher werden die Welten gesichert, Welten und Plugins bleiben.')), h('div', { class: 'ct' }, h('div', { class: 'row wrap', style: 'gap:8px' }, typeSel, verSel, verBtn)))) : null,
    h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Ort und Schutz'), row('Ordner', 'Hier liegen alle Dateien des Servers.', h('code', { style: 'word-break:break-all;font-size:13px' }, s0.dir)), row('Schutz', 'Der Server läuft ohne Administrator-Rechte, abgeschottet vom Rest des Systems, und kann nur seinen eigenen Ordner beschreiben.', h('span', { class: 'chip ok' }, 'aktiv'))),
    h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Gefahrenbereich'), row('Server entfernen', 'Du kannst wählen, ob Dateien und Sicherungen mitgelöscht werden.', h('button', { class: 'btn stop sm', onclick: () => deleteDialog(get()) }, 'Entfernen …'))))));
  return {};
}

function deleteDialog(s) {
  const v = { confirm: '', files: false, backups: false };
  const body = h('div', { class: 'stack' }, h('p', null, 'Tippe zur Sicherheit den Namen des Servers ein: ', h('b', null, s.name)), h('input', { type: 'text', 'aria-label': 'Name', autocomplete: 'off', oninput: e => { v.confirm = e.target.value; } }),
    s.owned ? h('label', { class: 'row' }, h('input', { type: 'checkbox', onchange: e => { v.files = e.target.checked; } }), h('span', null, 'Auch alle Dateien und Welten löschen (nicht rückgängig zu machen)')) : h('p', { class: 'hint' }, 'Der Ordner liegt am alten Ort und bleibt auf jeden Fall erhalten.'),
    h('label', { class: 'row' }, h('input', { type: 'checkbox', onchange: e => { v.backups = e.target.checked; } }), h('span', null, 'Auch die Sicherungen löschen')));
  const go = h('button', { class: 'btn stop', onclick: async () => { try { await api('/api/games/delete', { id: s.id, confirm: v.confirm, files: v.files, backups: v.backups }); d.close(); toast('Der Server wurde entfernt.', 'ok'); location.hash = '#/games'; } catch (e) { fail(e); } } }, 'Entfernen');
  const d = dialog('Server entfernen', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), go]);
}

function webUpload(file, onPct) {                              // schickt eine Datei in Stücken zum Server; liefert die Upload-Kennung
  const id = [...crypto.getRandomValues(new Uint8Array(8))].map(b => b.toString(16).padStart(2, '0')).join('');
  const CH = 600 * 1024;
  return (async () => {
    let off = 0;
    if (!file.size) throw new Error('Die Datei „' + file.name + '“ ist leer.');
    while (off < file.size) {
      const buf = new Uint8Array(await file.slice(off, off + CH).arrayBuffer());
      let bin = ''; for (let i = 0; i < buf.length; i += 8192) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 8192));
      await api('/api/web/upload', { upload: id, data: btoa(bin), offset: off, last: off + buf.length >= file.size });
      off += buf.length; if (onPct) onPct(Math.round(off / file.size * 100));
    }
    return id;
  })();
}

function ViewWeb(root) {
  const sub = (location.hash.match(/^#\/web\/([a-f0-9]{8})/) || [])[1];
  if (sub) return ViewWebSite(root, sub);
  const box = h('div', { class: 'stack' });
  root.append(head('Webseiten', 'Veröffentliche eigene Webseiten von deinem Server aus. Das ServerPanel richtet nginx ein und sichert es ab: keine Programme, nur fertige Seiten, mit Passwortschutz und kostenlosem HTTPS auf Wunsch.'), box);
  let D = null, sig = '';
  async function load() {
    try { D = await api('/api/web'); } catch (e) { if (!D) fail(e); return; }
    if (!D.enabled) { S.me.web = false; refreshNav(); location.hash = '#/overview'; return; }
    const sg = JSON.stringify(D); if (sg === sig) return; sig = sg; draw();
  }
  async function install(what) {
    try { await api('/api/web/install', { what }); toast(what + ' ist installiert.', 'ok'); sig = ''; load(); } catch (e) { fail(e); }
  }
  function newSite() {
    const v = { name: '', domains: S.me.host && !(D.sites || []).some(x => x.domains.includes(S.me.host.toLowerCase())) ? S.me.host : '', kind: 'static', proxy_port: '' };
    const port = h('label', { class: 'field' }, h('span', null, 'Port des Programms auf diesem Server'), h('input', { type: 'text', inputmode: 'numeric', placeholder: 'z. B. 8123', oninput: e => { v.proxy_port = e.target.value; } }));
    const kind = h('select', { 'aria-label': 'Art', onchange: e => { v.kind = e.target.value; port.style.display = v.kind === 'proxy' ? '' : 'none'; } }, h('option', { value: 'static' }, 'Eigene Webseite (du lädst die Dateien hoch)'), h('option', { value: 'proxy' }, 'Weiterleitung zu einem Programm auf diesem Server'));
    port.style.display = 'none';
    const body = h('div', { class: 'stack' }, h('label', { class: 'field' }, h('span', null, 'Name (nur für dich)'), h('input', { type: 'text', maxlength: 40, placeholder: 'z. B. Meine Webseite', oninput: e => { v.name = e.target.value; } })),
      h('label', { class: 'field' }, h('span', null, 'Adresse(n), unter der man die Seite aufruft'), h('input', { type: 'text', value: v.domains, placeholder: 'meine-seite.de, www.meine-seite.de', oninput: e => { v.domains = e.target.value; } }), h('span', { class: 'hint' }, 'Im Heimnetz reicht der Name oder die IP-Adresse des Servers (z. B. 192.168.1.50). Für das Internet brauchst du eine eigene Domain, die auf deinen Anschluss zeigt.')),
      h('label', { class: 'field' }, h('span', null, 'Art'), kind), port);
    const d = dialog('Neue Webseite', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: guardClick(async () => {
      try { const r = await api('/api/web/site_save', { name: v.name, domains: v.domains, kind: v.kind, proxy_port: v.proxy_port }); d.close(); toast('Die Webseite ist angelegt.', 'ok'); location.hash = '#/web/' + r.id; } catch (e) { fail(e); }
    }) }, 'Anlegen')]);
  }
  const tok = h('input', { type: 'password', autocomplete: 'off', spellcheck: 'false', placeholder: 'eyJhIjoi…', 'aria-label': 'Tunnel-Schlüssel' });
  let advOpen = false;                                          // „Erweitert“ bleibt beim Neuzeichnen offen
  function tunnelCard() {
    const T = D.tunnel, rows = [], adv = [];
    const reload = () => { sig = ''; load(); };
    rows.push(h('div', { style: 'padding:12px 16px 0' }, h('div', { class: 'hint' }, 'Hier verbindest du deine Webseiten mit dem Internet, und zwar mit mehreren Konten je Anbieter. Ein Tunnel braucht keine Router-Einstellungen (gut bei Mobilfunk oder DS-Lite). Bei einem Domain-Anbieter zeigt deine Domain auf den Server, dann müssen im Router Port 80 und 443 offen sein.')));
    if (T.konten.length) rows.push(...T.konten.map(k => kontoRow(D, k, reload)));
    else rows.push(h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Noch kein Konto verbunden'), h('div', { class: 'hint' }, 'Wähle einen Anbieter. Zu jedem gibt es eine Anleitung (!), wo du den Schlüssel bekommst.'))));
    rows.push(h('div', { style: 'padding:8px 16px 14px' }, h('button', { class: 'btn blue', disabled: !D.sites.length, onclick: () => kontoAdd(D, reload) }, '+ Konto hinzufügen'), !D.sites.length ? h('span', { class: 'hint', style: 'margin-left:10px' }, 'Lege zuerst eine Webseite an.') : null));
    adv.push(h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Eigener Tunnel (du kümmerst dich selbst)'), h('div', { class: 'hint' }, 'Für playit.gg, Tailscale Funnel, ngrok, Cloudflare auf einem anderen Gerät oder was du sonst benutzt. Das ServerPanel macht deine Seiten nur unter 127.0.0.1:' + T.port + ' bereit. Dein Tunnel muss dorthin zeigen (Dienst „HTTP“, Adresse 127.0.0.1:' + T.port + ') und den Namen der Seite weiterreichen. Der Name muss bei der Webseite unter „Adresse(n)“ stehen. Alternativ zeigt er auf Port 80.')),
      h('div', { class: 'ct sw' }, rocker(!!T.ext, async on => { try { await api('/api/web/tunnel_ext', { on }); toast(on ? 'Die Seiten sind unter 127.0.0.1:' + T.port + ' bereit.' : 'Aus.', 'ok'); reload(); } catch (e) { fail(e); load(); } }, 'Eigener Tunnel'))));
    adv.push(h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Cloudflare-Programm (cloudflared)'), h('div', { class: 'hint' }, T.installed ? 'Installiert und geprüft' + (T.version ? ' (Version ' + T.version + ')' : '') + '.' : 'Wird für Cloudflare-Tunnel gebraucht. Lädt cloudflared von Cloudflare herunter, prüft die Prüfsumme und startet es abgeschottet ohne Administratorrechte.')),
      T.installed ? null : h('button', { class: 'btn blue sm', onclick: guardClick(async () => { try { toast('Wird heruntergeladen …', 'info'); await api('/api/web/tunnel_install', {}); toast('Das Tunnel-Programm ist installiert.', 'ok'); reload(); } catch (e) { fail(e); } }) }, 'Installieren')));
    if (T.installed) adv.push(h('div', { style: 'padding:10px 16px 14px;display:flex;flex-direction:column;gap:10px' },
      h('details', null, h('summary', { style: 'cursor:pointer;font-weight:600' }, 'Cloudflare von Hand mit einem Tunnel-Schlüssel einrichten'), h('ol', { class: 'steps', style: 'margin-top:10px' },
        h('li', null, 'Lege bei Cloudflare ein kostenloses Konto an und füge deine Domain hinzu.'), h('li', null, 'Öffne dort „Zero Trust“, dann „Networks“ und „Tunnels“. Erstelle einen Tunnel vom Typ „Cloudflared“ und kopiere den langen Schlüssel (er beginnt mit „eyJ“; der ganze Installationsbefehl geht auch).'),
        h('li', null, 'Trage beim Tunnel unter „Public Hostname“ deine Adresse ein (zum Beispiel www.meine-seite.de) und als Dienst „HTTP“ mit der Adresse 127.0.0.1:' + T.port + '.'), h('li', null, 'Füge dieselbe Adresse bei deiner Webseite hier unter „Adresse(n)“ hinzu.'), h('li', null, 'Füge den Schlüssel unten ein. Es entsteht ein neues Konto.'))),
      h('div', { class: 'row wrap' }, h('div', { class: 'grow', style: 'min-width:240px' }, tok), h('button', { class: 'btn blue', onclick: guardClick(async () => { try { await api('/api/web/tunnel_token', { token: tok.value.trim() }); tok.value = ''; toast('Der Tunnel läuft.', 'ok'); reload(); } catch (e) { fail(e); } }) }, 'Konto anlegen')),
      h('div', { class: 'hint' }, 'Zum schnellen Ausprobieren ohne Konto gibt es bei jeder Webseite einen „Schnelltunnel“ mit zufälliger Adresse.')));
    rows.push(h('div', { style: 'padding:0 16px 14px' }, h('details', { open: advOpen, ontoggle: e => { advOpen = e.target.open; } }, h('summary', { style: 'cursor:pointer;font-weight:600' }, 'Erweitert: eigener Tunnel, Schlüssel von Hand'), ...adv)));
    return h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Verbindungen ins Internet', h('span', { style: 'margin-left:auto;font-weight:500;color:var(--ink3);font-size:13px' }, T.konten.length ? T.konten.length + (T.konten.length === 1 ? ' Konto' : ' Konten') : 'keine')), ...rows);
  }

  const stChip = st => h('span', { class: 'chip ' + (st === 'no' ? 'bad' : st === 'lan' || st === 'ip' ? 'info' : 'ok') }, st === 'no' ? 'blockiert' : st === 'lan' ? 'nur Heimnetz' : st === 'ip' ? 'nur bestimmte Adresse' : 'offen');
  function draw() {
    const n = [];
    if (!D.nginx.installed) {
      n.push(h('div', { class: 'notice warn' }, h('b', null, 'Der Webserver (nginx) fehlt. '), 'Installiere ihn mit einem Klick. Das ServerPanel richtet ihn selbst ein und lässt deine anderen Einstellungen in Ruhe.', h('div', { style: 'margin-top:10px' }, D.apt ? h('button', { class: 'btn blue', onclick: guardClick(() => install('nginx')) }, 'nginx installieren') : h('span', { class: 'hint' }, 'Dieses System hat kein apt-get. Installiere nginx von Hand.'))));
      box.replaceChildren(...n); return;
    }
    const viaTun = (D.tunnel.own.set || D.tunnel.ext) && !D.tunnel.konten.some(k => k.kind === 'dns' && k.hosts.length);                       // mit Tunnel kommen Besucher von innen heraus: keine Portfreigabe nötig
    const fwBad = !viaTun && (D.fw.http === 'no' || D.fw.https === 'no');
    n.push(h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Webserver'),
      h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'nginx ' + (D.nginx.version || '').replace(/^nginx\//, '')), h('div', { class: 'hint' }, D.nginx.active ? 'Läuft.' : D.sites.length ? 'Läuft gerade nicht.' : 'Startet, sobald du die erste Webseite anlegst.')), h('span', { class: 'chip ' + (D.nginx.active ? 'ok' : 'warn') }, D.nginx.active ? 'läuft' : 'aus')),
      h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Firewall'), h('div', { class: 'hint' }, viaTun ? 'Du benutzt einen Tunnel: Port 80 und 443 müssen nicht freigegeben sein. Nur wer direkt im Heimnetz aufruft, braucht Port 80.' : 'Port 80 (HTTP) und 443 (HTTPS) müssen offen sein, damit man deine Seiten erreicht.')), h('div', { class: 'row', style: 'gap:8px' }, viaTun ? h('span', { class: 'chip ok' }, 'nicht nötig') : [h('span', { class: 'chip ' + (D.fw.http === 'no' ? 'bad' : 'ok') }, '80 ' + (D.fw.http === 'no' ? 'blockiert' : 'offen')), h('span', { class: 'chip ' + (D.fw.https === 'no' ? 'bad' : 'ok') }, '443 ' + (D.fw.https === 'no' ? 'blockiert' : 'offen'))],
        fwBad ? h('button', { class: 'btn blue sm', onclick: guardClick(async () => { try { await api('/api/web/firewall', {}); toast('Port 80 und 443 sind jetzt offen.', 'ok'); sig = ''; load(); } catch (e) { fail(e); } }) }, 'Freigeben') : null))));
    Object.entries(D.busy || {}).forEach(([p, who]) => n.push(h('div', { class: 'notice warn' }, h('b', null, 'Port ' + p + ' ist belegt: '), who + ' benutzt ihn schon. Dann kann nginx dort nicht starten. Beende das Programm oder lege es auf einen anderen Port.')));
    n.push(h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Deine Webseiten', h('span', { style: 'margin-left:auto;font-weight:500;color:var(--ink3);font-size:13px' }, D.sites.length ? D.sites.length + (D.sites.length === 1 ? ' Webseite' : ' Webseiten') : '')),
      ...(D.sites.length ? D.sites.map(s => h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, s.name), h('div', { class: 'row wrap', style: 'gap:6px;margin-top:6px' }, ...s.urls.map(u => h('a', { class: 'chip info', href: u, target: '_blank', rel: 'noopener noreferrer' }, u.replace(/^https?:\/\//, ''))), h('span', { class: 'chip' }, s.kind === 'proxy' ? 'Weiterleitung → Port ' + s.proxy_port : 'Dateien ' + fmtB(s.size)), s.https ? h('span', { class: 'chip ok' }, 'HTTPS') : null, s.cf_hosts.length ? h('span', { class: 'chip ok' }, 'Tunnel ✓ HTTPS') : null, s.auth_user ? h('span', { class: 'chip warn' }, 'Passwortschutz') : null, !s.has_index ? h('span', { class: 'chip bad' }, 'Startseite fehlt') : null)),
        h('div', { class: 'row', style: 'gap:8px' }, s.kind === 'static' ? h('button', { class: 'btn blue sm', onclick: () => webUpdateSite(s.id, () => { sig = ''; load(); }) }, 'Aktualisieren') : null, h('a', { class: 'btn grey sm', href: '#/web/' + s.id }, 'Verwalten')))) : [h('div', { class: 'gmrow' }, h('div', { class: 'hint' }, 'Noch keine Webseite. Lege die erste an, sie bekommt gleich eine Startseite zum Ausprobieren.'))]),
      h('div', { style: 'padding:12px 16px' }, h('button', { class: 'btn blue sm', onclick: newSite }, icon('plus'), 'Neue Webseite'))));
    n.push(tunnelCard());
    box.replaceChildren(...n);
  }
  load();
  return { poll: () => { if (!anyDialogOpen()) load(); }, interval: 5000 };
}

const WEBMAP = {"cols":180,"rows":72,"step":2.0,"lat0":84.0,"mask":"AAAAAAAAf4AP/AAAAAAAAAAAAAAAAAAAAAAAAX/z///+AAAAAAAABAAAAAAAAAAAAAYd8P///wAA+AAAAAA8AAAAAAAAAAAwAnw////4AAIAAAAAAGAAAAAAAAAAADivwAf//wAAAAADAAf/wAHYAAAAAADoi3sAP//gAAAAAMAD///sAAAAgBgACfwz/AD/+gAAAwAEHf///+/8gBAP/7/nJdjwD/+AAAH/AA7f///////f4P//////h8H/gAAAf/6//f////////Mf/////9H4D8AeAA+ev///////////AP/////4A0B4AAAD5/////////////Af3////gHgA4AAAH5///////////LwAHgH///gHkAAAAAH4/////////+CIAABAB///4D+AAAAGCx/////////4A8AAIAAf///n/gAAAOCD/////////wA4AAAAAf///n/wAAAbP///////////AgAAAAAP/////wAAADf//////////9AAAAAAAF////0YAAAB///////////9AAAAAAAD////8EAAAB///////////5AAAAAAAD////2AAAAB/f5fP//////wAAAAAAAD////gAAAAfxnwPP//////jAAAAAAAD////AAAAAPCb3/n/////+CAAAAAAAD///8AAAAAfALf/n////+ECAAAAAAAB///8AAAAAGHQP/n/////mMAAAAAAAA///8AAAAAH+Ai///////E8AAAAAAAAf//wAAAAAP/AA///////BgAAAAAAAAP//gAAAAAf/73///////gAAAAAAAAAD/AQAAAAAf////f/////gAAAAAAAAAF+AQAAAAB///+/n/////AAAAAAAAAAC+AAAAAAB///+f0H////AAAAAAAAAAAeAwAAAAD////f/B///8gAAAAAAAAAAeGEAAAAH////v+B/z/AAAAAAAAAAAAPMAgAAAD////n+A/B+gAAAAAAAAAAAD8AAAAAD////n4AeB/AgAAAAAAAAAAAPAAAAAH////3gAcAfAgAAAAAAAAAAADAAAAAD////6AAcAfggAAAAAAAAAAABDwAAAD////8wAMATAIAAAAAAAAAAAAr/AAAB/////gAKASAAAAAAAAAAAAAAH/gAAA/////gACAAAIAAAAAAAAAAAAH/8AAAaH///AAAAsGAAAAAAAAAAAAAH/+AAAAB//+AAAAUOAAAAAAAAAAAAAP/+AAAAB//8AAAAYegAAAAAAAAAAAAP//gAAAD//4AAAAMeBgAAAAAAAAAAAP//8AAAB//wAAAAGdiuAAAAAAAAAAAf///AAAA//wAAAACAQHgAAAAAAAAAAP///gAAA//wAAAABwAHwgAAAAAAAAAH///AAAA//wAAAAACIDQIAAAAAAAAAH//+AAAAf/wAAAAAAAAAAAAAAAAAAAD//+AAAA//wgAAAAABxAAAAAAAAAAAD//+AAAA//wgAAAAAPxgBAAAAAAAAAA//8AAAA//jgAAAAAf5gAAAAAAAAAAAf/8AAAA//DgAAAAAf/gAAAAAAAAAAAf/8AAAAf/DAAAAAD//4CAAAAAAAAAAf/wAAAAf/DAAAAAH//4AAAAAAAAAAAf/AAAAAf+CAAAAAH//8AAAAAAAAAAAf/AAAAAP8AAAAAAH//+AAAAAAAAAAA/+AAAAAP8AAAAAAH//+AAAAAAAAAAA/+AAAAAH4AAAAAAD//+AAAAAAAAAAA/8AAAAAHwAAAAAADwf8AAAAAAAAAAA/gAAAAAAAAAAAAACAH4AIAAAAAAAAB/wAAAAAAAAAAAAAAAD4AEAAAAAAAAB+AAAAAAAAAAAAAAAAAAAGAAAAAAAAB6AAAAAAAAAAAAAAAAAwAMAAAAAAAAA8AAAAAAAAAAAAAAAAAQAYAAAAAAAAB4AAAAAAAAAAAAAAAAAAAwAAAAAAAAB4AAAAAAAAAAAAAAAAAAAAAAAAAAAADwAAAAAAAAAACAAAAAAAAAAAAAAAAADgAAAAAAAAAAAAAAAAAAAAAAAAAAAABwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA","c":{"FJ":[-17.8,178.0,"Fidschi"],"TZ":[-6.3,34.8,"Tansania"],"EH":[24.3,-12.1,"Westsahara"],"CA":[57.7,-101.6,"Kanada"],"US":[39.5,-98.5,"Vereinigte Staaten"],"KZ":[48.2,67.3,"Kasachstan"],"UZ":[41.7,63.2,"Usbekistan"],"PG":[-6.6,144.3,"Papua-Neuguinea"],"ID":[-0.3,114.0,"Indonesien"],"AR":[-35.2,-65.1,"Argentinien"],"CL":[-33.5,-70.7,"Chile"],"CD":[-2.9,23.6,"Demokratische Republik Kongo"],"SO":[4.8,45.7,"Somalia"],"KE":[0.6,37.8,"Kenia"],"SD":[16.0,29.9,"Sudan"],"TD":[15.3,18.6,"Tschad"],"HT":[18.9,-72.7,"Haiti"],"DO":[18.9,-70.5,"Dominikanische Republik"],"RU":[58.0,60.0,"Russland"],"BS":[24.5,-77.9,"Bahamas"],"FK":[-51.7,-59.4,"Falklandinseln"],"NO":[61.0,9.0,"Norwegen"],"GL":[74.8,-41.5,"Grönland"],"TF":[-49.3,69.5,"Französische Süd- und Antarktisgebiete"],"TL":[-8.8,126.0,"Osttimor"],"ZA":[-29.0,25.1,"Südafrika"],"LS":[-29.6,28.2,"Lesotho"],"MX":[23.9,-102.6,"Mexiko"],"UY":[-32.8,-56.0,"Uruguay"],"BR":[-10.8,-53.1,"Brasilien"],"BO":[-16.7,-64.6,"Bolivien"],"PE":[-9.2,-74.4,"Peru"],"CO":[3.9,-73.1,"Kolumbien"],"PA":[8.5,-80.1,"Panama"],"CR":[10.0,-84.2,"Costa Rica"],"NI":[12.8,-85.0,"Nicaragua"],"HN":[14.8,-86.6,"Honduras"],"SV":[13.7,-88.9,"El Salvador"],"GT":[15.7,-90.4,"Guatemala"],"BZ":[17.2,-88.7,"Belize"],"VE":[7.2,-66.2,"Venezuela"],"GY":[4.8,-59.0,"Guyana"],"SR":[4.1,-55.9,"Suriname"],"FR":[46.6,2.4,"Frankreich"],"EC":[-1.5,-78.4,"Ecuador"],"PR":[18.2,-66.5,"Puerto Rico"],"JM":[18.1,-77.3,"Jamaika"],"CU":[21.6,-79.0,"Kuba"],"ZW":[-18.9,29.8,"Simbabwe"],"BW":[-22.1,23.8,"Botswana"],"NA":[-22.1,17.2,"Namibia"],"SN":[14.4,-14.5,"Senegal"],"ML":[17.3,-3.5,"Mali"],"MR":[20.2,-10.3,"Mauretanien"],"BJ":[9.6,2.3,"Benin"],"NE":[17.3,9.3,"Niger"],"NG":[9.5,8.0,"Nigeria"],"CM":[5.7,12.6,"Kamerun"],"TG":[8.4,1.0,"Togo"],"GH":[7.9,-1.2,"Ghana"],"CI":[7.6,-5.6,"Elfenbeinküste"],"GN":[10.4,-11.1,"Guinea"],"GW":[12.0,-15.1,"Guinea-Bissau"],"LR":[6.4,-9.4,"Liberia"],"SL":[8.5,-11.8,"Sierra Leone"],"BF":[12.3,-1.8,"Burkina Faso"],"CF":[6.5,20.4,"Zentralafrikanische Republik"],"CG":[-0.8,15.1,"Republik Kongo"],"GA":[-0.6,11.7,"Gabun"],"GQ":[1.6,10.4,"Äquatorialguinea"],"ZM":[-13.4,27.7,"Sambia"],"MW":[-13.2,34.2,"Malawi"],"MZ":[-17.2,35.5,"Mosambik"],"SZ":[-26.5,31.4,"Eswatini"],"AO":[-12.3,17.5,"Angola"],"BI":[-3.4,29.9,"Burundi"],"IL":[31.5,35.0,"Israel"],"LB":[33.9,35.9,"Libanon"],"MG":[-19.4,46.7,"Madagaskar"],"PS":[31.9,35.3,"Palästina"],"GM":[13.5,-15.4,"Gambia"],"TN":[34.2,9.5,"Tunesien"],"DZ":[28.2,2.6,"Algerien"],"JO":[31.2,36.8,"Jordanien"],"AE":[23.9,54.2,"Vereinigte Arabische Emirate"],"QA":[25.3,51.2,"Katar"],"KW":[29.3,47.6,"Kuwait"],"IQ":[33.0,43.8,"Irak"],"OM":[20.6,56.1,"Oman"],"VU":[-15.2,166.9,"Vanuatu"],"KH":[12.7,104.9,"Kambodscha"],"TH":[15.0,101.0,"Thailand"],"LA":[18.4,103.8,"Laos"],"MM":[21.0,96.5,"Myanmar"],"VN":[16.7,106.3,"Vietnam"],"KP":[40.1,127.2,"Nordkorea"],"KR":[36.4,127.8,"Südkorea"],"MN":[46.8,102.9,"Mongolei"],"IN":[22.9,79.6,"Indien"],"BD":[23.8,90.3,"Bangladesch"],"BT":[27.4,90.5,"Bhutan"],"NP":[28.2,84.0,"Nepal"],"PK":[30.0,69.4,"Pakistan"],"AF":[33.9,66.1,"Afghanistan"],"TJ":[38.6,71.0,"Tadschikistan"],"KG":[41.5,74.6,"Kirgisistan"],"TM":[39.1,59.3,"Turkmenistan"],"IR":[32.5,54.3,"Iran"],"SY":[35.0,38.5,"Syrien"],"AM":[40.2,45.0,"Armenien"],"SE":[62.8,16.6,"Schweden"],"BY":[53.5,28.0,"Belarus"],"UA":[49.1,31.2,"Ukraine"],"PL":[52.1,19.3,"Polen"],"AT":[47.6,14.1,"Österreich"],"HU":[47.2,19.4,"Ungarn"],"MD":[47.2,28.4,"Republik Moldau"],"RO":[45.9,24.9,"Rumänien"],"LT":[55.3,23.9,"Litauen"],"LV":[56.8,24.8,"Lettland"],"EE":[58.6,25.8,"Estland"],"DE":[51.1,10.3,"Deutschland"],"BG":[42.8,25.2,"Bulgarien"],"GR":[39.3,22.6,"Griechenland"],"TR":[39.0,35.4,"Türkei"],"AL":[41.1,20.0,"Albanien"],"HR":[45.0,16.6,"Kroatien"],"CH":[46.8,8.1,"Schweiz"],"LU":[49.8,6.0,"Luxemburg"],"BE":[50.7,4.6,"Belgien"],"NL":[52.2,5.3,"Niederlande"],"PT":[39.6,-8.1,"Portugal"],"ES":[40.3,-3.6,"Spanien"],"IE":[53.2,-8.0,"Irland"],"NC":[-21.3,165.5,"Neukaledonien"],"SB":[-7.9,159.1,"Salomonen"],"NZ":[-41.5,172.5,"Neuseeland"],"AU":[-25.6,134.4,"Australien"],"LK":[7.7,80.7,"Sri Lanka"],"CN":[36.6,103.9,"Volksrepublik China"],"TW":[23.7,121.0,"Republik China"],"IT":[43.5,12.2,"Italien"],"DK":[56.2,9.3,"Dänemark"],"GB":[53.9,-2.7,"Vereinigtes Königreich"],"IS":[65.1,-18.8,"Island"],"AZ":[40.3,47.7,"Aserbaidschan"],"GE":[42.2,43.5,"Georgien"],"PH":[15.8,121.5,"Philippinen"],"MY":[3.5,114.7,"Malaysia"],"BN":[4.7,114.9,"Brunei"],"SI":[46.1,14.9,"Slowenien"],"FI":[64.5,26.2,"Finnland"],"SK":[48.7,19.5,"Slowakei"],"CZ":[49.8,15.3,"Tschechien"],"ER":[15.4,38.7,"Eritrea"],"JP":[36.0,136.9,"Japan"],"PY":[-23.2,-58.4,"Paraguay"],"YE":[15.9,47.5,"Jemen"],"SA":[24.1,44.5,"Saudi-Arabien"],"AQ":[-80.5,21.3,"Antarktika"],"CY":[34.9,33.0,"Republik Zypern"],"MA":[29.9,-8.4,"Marokko"],"EG":[26.5,29.8,"Ägypten"],"LY":[27.0,18.0,"Libyen"],"ET":[8.7,39.6,"Äthiopien"],"DJ":[11.8,42.5,"Dschibuti"],"UG":[1.3,32.4,"Uganda"],"RW":[-2.0,29.9,"Ruanda"],"BA":[44.2,17.8,"Bosnien und Herzegowina"],"MK":[41.6,21.7,"Nordmazedonien"],"RS":[44.2,20.8,"Serbien"],"ME":[42.8,19.3,"Montenegro"],"XK":[42.6,20.9,"Kosovo"],"TT":[10.4,-61.3,"Trinidad und Tobago"],"SS":[7.3,30.2,"Südsudan"]}};
function webMapDraw(canvas, countries) {                       // Punktkarte der Welt mit pulsierenden Markierungen je Land
  const M = WEBMAP, bin = atob(M.mask), cols = M.cols, rows = M.rows;
  const land = (r, c) => { const i = r * cols + c; return (bin.charCodeAt(i >> 3) >> (7 - (i & 7))) & 1; };
  const css = getComputedStyle(document.documentElement);
  const brand = (css.getPropertyValue('--brand') || '').trim() || '#f97316', ink = (css.getPropertyValue('--ink3') || '').trim() || '#8a94a6';
  const reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const pts = countries.filter(c => M.c[c.cc]).map(c => ({ x: (M.c[c.cc][1] + 180) / 360, y: (M.lat0 - M.c[c.cc][0]) / (rows * M.step), n: c.hits, name: M.c[c.cc][2], v: c.visitors }));
  const max = Math.max(1, ...pts.map(p => p.n));
  let layer = null, lw = 0, t0 = 0;
  canvas.addEventListener('mousemove', e => {
    const b = canvas.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top; let best = null, bd = 18;
    pts.forEach(p => { const d = Math.hypot(p.x * b.width - x, p.y * b.height - y); if (d < bd) { bd = d; best = p; } });
    canvas.title = best ? best.name + ': ' + best.n + ' Aufrufe von ' + best.v + (best.v === 1 ? ' Besucher' : ' Besuchern') : '';
  });
  function frame(now) {
    if (!canvas.isConnected) return;
    if (!t0) t0 = now;
    const W = canvas.clientWidth, H = Math.round(W * rows / cols), dpr = window.devicePixelRatio || 1;
    if (W > 0) {
      if (canvas.width !== Math.round(W * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); canvas.style.height = H + 'px'; }
      if (lw !== W) {
        layer = document.createElement('canvas'); layer.width = canvas.width; layer.height = canvas.height; lw = W;
        const g = layer.getContext('2d'); g.scale(dpr, dpr); const cell = W / cols; g.fillStyle = ink; g.globalAlpha = .38; g.beginPath();
        for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) if (land(r, c)) { const x = (c + .5) * cell, y = (r + .5) * cell, rad = cell * .3; g.moveTo(x + rad, y); g.arc(x, y, rad, 0, 6.2832); }
        g.fill();
      }
      const g = canvas.getContext('2d'); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, canvas.width, canvas.height); g.drawImage(layer, 0, 0); g.setTransform(dpr, 0, 0, dpr, 0, 0);
      const grow = reduce ? 1 : Math.min(1, (now - t0) / 700);
      pts.forEach((p, i) => {
        const r0 = (3 + 9 * Math.sqrt(p.n / max)) * (1 - Math.pow(1 - grow, 3)), x = p.x * W, y = p.y * H;
        if (!reduce) { for (let k = 0; k < 2; k++) { const ph = ((now / 2200) + i * .37 + k * .5) % 1; g.beginPath(); g.arc(x, y, r0 + ph * r0 * 2.4, 0, 6.2832); g.strokeStyle = brand; g.globalAlpha = (1 - ph) * .55; g.lineWidth = 1.5; g.stroke(); } }
        g.globalAlpha = .28; g.fillStyle = brand; g.beginPath(); g.arc(x, y, r0 * 1.7, 0, 6.2832); g.fill();
        g.globalAlpha = 1; g.beginPath(); g.arc(x, y, r0, 0, 6.2832); g.fill();
      });
      g.globalAlpha = 1;
    }
    if (!reduce || grow < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}
function webCount(el, to) {                                    // Zahl zählt hoch
  const from = +el.dataset.from || 0, t0 = performance.now(), reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduce || from === to) { el.textContent = nf(to, 0); return; }
  const step = now => { const k = Math.min(1, (now - t0) / 700), e = 1 - Math.pow(1 - k, 3); el.textContent = nf(Math.round(from + (to - from) * e), 0); if (k < 1 && el.isConnected) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
function cfSteps() {                                          // Anleitung: Cloudflare-Token mit genau den nötigen Rechten
  return h('ol', { class: 'steps', style: 'margin-top:10px' },
    h('li', null, 'Deine Domain muss bei Cloudflare „Aktiv“ sein (kostenloses Konto, Nameserver der Domain auf Cloudflare gestellt).'),
    h('li', null, 'Öffne dash.cloudflare.com, dann „API-Tokens“, „Token erstellen“ und „Benutzerdefiniertes Token“.'),
    h('li', null, 'Erste Richtlinie, links „Gesamtes Konto“: Suche „Tunnel“, wähle „Argo Tunnel (Legacy)“ (das ist der alte Name von „Cloudflare Tunnel“) und hake „Edit“ an.'),
    h('li', null, 'Klicke „+ Richtlinie hinzufügen“. Wähle links „Alle Domains“ (dann gilt der Token für alle deine Webseiten) oder „Bestimmte Domains“. Öffne „DNS & Zones“ und hake „DNS“ → Edit und „Zone“ → Read an.'),
    h('li', null, 'Klicke „Weiter zur Übersicht“, dann „Token erstellen“, und kopiere den Token (er wird nur einmal angezeigt, ist etwa 40 Zeichen lang und ist nicht die Konto-ID).'),
    h('li', null, 'Meldet das ServerPanel später „keine Berechtigung“, füge in der ersten Richtlinie zusätzlich „Cloudflare One Connectors“ → Edit hinzu.'));
}
function webUpdateSite(sid, cb) {                               // Knopf „Webseite aktualisieren“: ganzer Ordner, ZIP oder einzelne Datei
  const pick = (dir, fn) => {                                   // Auswahlfenster des Browsers öffnen
    const el = h('input', { type: 'file', style: 'display:none', multiple: dir });
    if (dir) el.setAttribute('webkitdirectory', '');
    document.body.append(el);
    el.addEventListener('change', () => { const list = [...el.files]; el.remove(); if (list.length) fn(list); });
    el.click();
  };
  const d = dialog('Webseite aktualisieren', h('div', { class: 'stack' }, h('p', null, 'Was möchtest du hochladen?'), h('div', { class: 'hint' }, 'Ein Ordner behält seine Unterordner. Am Handy lassen sich meist keine Ordner wählen, nimm dort ein ZIP.')),
    [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'),
      h('button', { class: 'btn grey', onclick: () => { d.close(); pick(false, l => webUpdateFile(sid, l[0], cb)); } }, 'ZIP oder Datei'),
      h('button', { class: 'btn go', onclick: () => { d.close(); pick(true, async l => { if (await webUploadFolder(sid, '', l.map(f => ({ path: f.webkitRelativePath || f.name, file: f }))) && cb) cb(); }); } }, 'Ganzer Ordner')]);
}
async function webUpdateFile(sid, f, cb) {
  let mode = 'merge';
  if (/\.zip$/i.test(f.name)) {
    mode = await new Promise(res => {
      let v = null;
      const d = dialog('Neue Version einspielen', h('div', { class: 'stack' }, h('p', null, '„' + f.name + '“ wird hochgeladen und ausgepackt.'),
        h('div', { class: 'hint' }, 'Ersetzen: Der Inhalt des ZIPs wird die neue Webseite. Was nicht im ZIP steht, verschwindet. Die bisherige Version bleibt als Sicherung und lässt sich zurückholen.'), h('div', { class: 'hint' }, 'Hinzufügen: Die Dateien kommen zu den vorhandenen dazu, gleiche Namen werden überschrieben.')),
        [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn grey', onclick: () => { v = 'merge'; d.close(); } }, 'Hinzufügen'), h('button', { class: 'btn go', onclick: () => { v = 'replace'; d.close(); } }, 'Ersetzen (empfohlen)')]);
      d.addEventListener('close', () => res(v));
    });
    if (!mode) return;
  }
  toast('Lade „' + f.name + '“ hoch …', 'info');
  try { const up = await webUpload(f, () => { }); const r = await api('/api/web/deploy', { id: sid, upload: up, name: f.name, folder: '', mode }); toast('Fertig: ' + r.msg + '.', 'ok'); if (cb) cb(); } catch (e) { fail(e); }
}

function ViewWebSite(root, sid) {
  const box = h('div', { class: 'stack' });
  root.append(h('a', { class: 'btn lnk', href: '#/web', style: 'align-self:flex-start' }, '← Alle Webseiten'), box);
  let D = null, S1 = null, edit = null, base = '', cwd = '', files = null, stats = null, range = '24', shown = {}, sig = '', tab = (location.hash.match(/\?tab=(\w+)/) || [])[1] || 'over';
  const key = () => JSON.stringify(edit), dirty = () => S1 && key() !== base;
  const date = t => new Date(t * 1000).toLocaleDateString(LOC());
  const sumTxt = t => h('span', { style: 'margin-left:auto;font-weight:500;color:var(--ink3);font-size:13px' }, t);
  async function load() {
    try { D = await api('/api/web'); } catch (e) { if (!D) fail(e); return; }
    if (!D.enabled) { S.me.web = false; refreshNav(); location.hash = '#/overview'; return; }
    S1 = D.sites.find(x => x.id === sid);
    if (!S1) { location.hash = '#/web'; return; }
    if (S1.kind !== 'static' && tab === 'files') tab = 'over';
    // ohne eigene Änderungen immer den Stand des Servers übernehmen (sonst überschreibt „Speichern“ neue Adressen)
    if (!edit || !dirty()) { edit = { name: S1.name, domains: S1.domains.join(', '), kind: S1.kind, proxy_port: S1.proxy_port || '', listing: S1.listing, auth_user: S1.auth_user, auth_pass: '', auth_off: false }; base = key(); }
    if (S1.kind === 'static' && !files) await loadFiles(cwd, true);
    const sg = JSON.stringify([D, edit, files, stats, range, tab]); if (sg === sig) return; sig = sg; draw();
  }
  async function loadFiles(p, quiet) {
    try { files = await api('/api/web/files', { id: sid, path: p }); cwd = p; sig = ''; if (!quiet) draw(); } catch (e) { if (p) return loadFiles('', quiet); fail(e); }
  }
  async function save() {
    try { await api('/api/web/site_save', Object.assign({ id: sid }, edit)); toast('Gespeichert.', 'ok'); edit = null; sig = ''; await load(true); } catch (e) { fail(e); }
  }
  function choose(title, text, opts) {
    return new Promise(res => {
      let val = null;
      const d = dialog(title, h('p', null, text), [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), ...opts.map(([v, t, c]) => h('button', { class: 'btn ' + (c || 'blue'), onclick: () => { val = v; d.close(); } }, t))]);
      d.addEventListener('close', () => res(val));
    });
  }
  async function upload(list) {
    for (const f of list) {
      let mode = 'merge';
      if (/\.zip$/i.test(f.name)) {
        mode = await choose('ZIP „' + f.name + '“ hochladen', 'Soll die ganze Webseite durch den Inhalt des ZIPs ersetzt werden (die bisherige Version bleibt als Sicherung), oder soll er zu den vorhandenen Dateien hinzugefügt werden (gleiche Namen werden überschrieben)?', [['merge', 'Hinzufügen', 'grey'], ['replace', 'Ersetzen', 'go']]);
        if (!mode) continue;
      }
      toast('Lade „' + f.name + '“ hoch …', 'info');
      try { const up = await webUpload(f, () => { }); const r = await api('/api/web/deploy', { id: sid, upload: up, name: f.name, folder: mode === 'replace' ? '' : cwd, mode }); toast(f.name + ': ' + r.msg + '.', 'ok'); if (mode === 'replace') cwd = ''; }
      catch (e) { fail(e); }
    }
    sig = ''; await loadFiles(cwd, true); await load(false);
  }
  let open = null;                                              // offener Editor: { ta, orig }
  const edChanged = () => !!(open && open.ta.value !== open.orig);
  async function editFile(name, draft) {
    const path = (cwd ? cwd + '/' : '') + name;
    let text = ''; try { text = (await api('/api/web/file_get', { id: sid, path })).text; } catch (e) { return fail(e); }
    const ta = h('textarea', { rows: 18, spellcheck: 'false', style: 'font-family:var(--mono,monospace);width:100%;min-height:320px', 'aria-label': 'Inhalt' }, draft === undefined ? text : draft);
    const d = dialog(name + ' bearbeiten', ta, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: guardClick(async () => { try { await api('/api/web/file_put', { id: sid, path, text: ta.value }); open = null; d.close(); toast('Gespeichert.', 'ok'); await loadFiles(cwd, true); load(false); } catch (e) { fail(e); } }) }, 'Speichern')]);
    const me = open = { ta, orig: ta.value };
    if (draft !== undefined) me.orig = text.replace(/\r\n?/g, '\n');
    d.addEventListener('close', async () => {                   // X, Esc oder Abbrechen: Getipptes nicht stillschweigend verlieren
      if (open !== me) return;
      const value = ta.value, changed = value !== me.orig; open = null;
      if (changed && box.isConnected && !await confirmBox('Änderungen verwerfen?', 'Du hast die Datei „' + name + '“ geändert und noch nicht gespeichert.', 'Verwerfen')) editFile(name, value);
    });
  }
  function newFile() {
    const nm = h('input', { type: 'text', placeholder: 'ueber-uns.html', 'aria-label': 'Dateiname' });
    const d = dialog('Neue Textdatei', h('label', { class: 'field' }, h('span', null, 'Dateiname (.html, .css, .js, .txt …)'), nm), [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: guardClick(async () => {
      try { const path = (cwd ? cwd + '/' : '') + nm.value.trim(); await api('/api/web/file_put', { id: sid, path, new: true, text: /\.html?$/i.test(path) ? '<!doctype html>\n<html lang="de">\n<head><meta charset="utf-8"><title>Neue Seite</title></head>\n<body>\n<h1>Neue Seite</h1>\n</body>\n</html>\n' : '' }); d.close(); await loadFiles(cwd, true); editFile(nm.value.trim()); } catch (e) { fail(e); }
    }) }, 'Anlegen')]);
    nm.focus();
  }
  function httpsDialog() {
    const v = { email: D.email || '', ok: false };
    const body = h('div', { class: 'stack' }, h('p', null, 'Mit HTTPS sehen Besucher das Schloss im Browser und alles wird verschlüsselt. Das Zertifikat ist kostenlos (Let\'s Encrypt) und erneuert sich von selbst. Das klappt nur, wenn:'),
      h('ol', { class: 'steps' }, h('li', null, 'deine Domain schon auf die öffentliche IP-Adresse deines Anschlusses zeigt,'), h('li', null, 'Port 80 und 443 im Router auf diesen Server weitergeleitet sind,'), h('li', null, 'Port 80 und 443 in der Firewall offen sind (siehe Übersicht).')),
      h('div', { class: 'hint' }, 'Benutzt du einen Tunnel, brauchst du das nicht: Die Verschlüsselung macht dann der Tunnel.'),
      h('label', { class: 'field' }, h('span', null, 'E-Mail-Adresse (optional, für Warnungen vor dem Ablauf)'), h('input', { type: 'text', value: v.email, placeholder: 'name@beispiel.de', oninput: e => { v.email = e.target.value; } })),
      h('label', { class: 'ck' }, h('input', { type: 'checkbox', onchange: e => { v.ok = e.target.checked; } }), h('span', null, 'Ich stimme den Nutzungsbedingungen von Let\'s Encrypt zu (letsencrypt.org/repository).')));
    const d = dialog('HTTPS einrichten', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: guardClick(async () => {
      if (!v.ok) return toast('Bitte stimme den Nutzungsbedingungen zu.', 'bad');
      try { toast('Zertifikat wird geholt, das dauert etwa eine halbe Minute …', 'info'); await api('/api/web/https', { id: sid, email: v.email.trim(), accept: true }); d.close(); toast('HTTPS ist eingerichtet.', 'ok'); sig = ''; load(true); } catch (e) { fail(e); }
    }) }, 'Zertifikat holen')]);
  }
  async function remove() {
    const ck = h('input', { type: 'checkbox' });
    if (!await new Promise(res => { const d = dialog('Webseite „' + S1.name + '“ entfernen?', h('div', { class: 'stack' }, h('p', null, 'Die Seite ist danach nicht mehr erreichbar.'), S1.kind === 'static' ? h('label', { class: 'ck' }, ck, h('span', null, 'Auch die Dateien löschen (nicht rückgängig zu machen)')) : null), [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn stop', onclick: () => { d.dataset.ok = '1'; d.close(); } }, 'Entfernen')]); d.addEventListener('close', () => res(d.dataset.ok === '1')); })) return;
    try { await api('/api/web/site_delete', { id: sid, files: ck.checked }); toast('Entfernt.', 'ok'); edit = JSON.parse(base); location.hash = '#/web'; } catch (e) { fail(e); }
  }
  async function loadStats() { try { const n = await api('/api/web/stats', { id: sid }); const same = stats && JSON.stringify(n) === JSON.stringify(stats); stats = n; if (tab === 'log' && !same) { calm = true; sig = ''; await load(false); calm = false; } } catch (e) { calm = false; if (!stats) fail(e); } }
  const inp = (label, k, attrs, hint) => h('label', { class: 'field' }, h('span', null, label), h('input', Object.assign({ type: 'text', value: edit[k], 'aria-label': label, oninput: e => { edit[k] = e.target.value; markDirty(); } }, attrs || {})), hint ? h('span', { class: 'hint' }, hint) : null);
  function markDirty() { const b = box.querySelector('.gmsave'); if (!b) return draw(); b.style.display = dirty() ? '' : 'none'; }
  const go = t => { tab = t; sig = ''; S.hash = '#/web/' + sid + '?tab=' + t; history.replaceState(null, '', S.hash); draw(); window.scrollTo(0, 0); if (t === 'log') loadStats(); };
  const tunnelOn = () => S1.quick.on || D.tunnel.own.set || D.tunnel.ext;

  function tabOver() {
    const viaTun = S1.cf_hosts.length > 0 || S1.quick.on || D.tunnel.own.set || D.tunnel.ext;
    const fwOk = D.fw.http !== 'no' && (!S1.https || D.fw.https !== 'no');
    const chk = (kind, title, text, act) => h('div', { class: 'gmrow' }, h('div', { class: 'row', style: 'gap:12px;align-items:flex-start;flex:1;min-width:0' }, lamp(kind), h('div', { class: 'lb' }, h('b', null, title), h('div', { class: 'hint' }, text))), act || null);
    const lnk = (t, to) => h('button', { class: 'btn grey sm', onclick: () => go(to) }, t);
    return [
      h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, S1.name, sumTxt(S1.kind === 'proxy' ? 'Weiterleitung → Port ' + S1.proxy_port : S1.files + (S1.files === 1 ? ' Datei · ' : ' Dateien · ') + fmtB(S1.size))),
        h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('div', { class: 'row wrap', style: 'gap:6px' }, ...S1.urls.map(u => h('a', { class: 'chip info', href: u, target: '_blank', rel: 'noopener noreferrer' }, u.replace(/^https?:\/\//, ''))), S1.quick.url ? h('a', { class: 'chip ok', href: S1.quick.url, target: '_blank', rel: 'noopener noreferrer' }, S1.quick.url.replace('https://', '')) : null))),
        h('div', { class: 'row wrap', style: 'padding:14px 16px;gap:10px' },
          S1.kind === 'static' ? h('button', { class: 'btn go', onclick: () => webUpdateSite(sid, () => { sig = ''; files = null; load(false); }) }, icon('up'), 'Webseite aktualisieren') : null,
          h('a', { class: 'btn grey', href: S1.quick.url || S1.urls[0], target: '_blank', rel: 'noopener noreferrer' }, 'Seite öffnen'),
          S1.has_prev ? h('button', { class: 'btn grey', onclick: guardClick(async () => { if (!await confirmBox('Frühere Version zurückholen?', 'Die jetzige Version wird zur Sicherung, die frühere ist wieder online.', 'Zurückholen', 'blue')) return; try { await api('/api/web/rollback', { id: sid }); toast('Die frühere Version ist wieder online.', 'ok'); sig = ''; files = null; load(false); } catch (e) { fail(e); } }) }, 'Frühere Version zurückholen') : null),
        S1.kind === 'static' ? h('div', { style: 'padding:0 16px 14px' }, h('div', { class: 'hint' }, 'Aktualisieren: den ganzen Ordner deiner Webseite oder eine ZIP-Datei wählen, oder beides einfach hier hineinziehen. Unterordner bleiben erhalten, die bisherige Version bleibt als Sicherung.')) : null),
      h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Zustand'),
        S1.kind === 'static' ? chk(S1.has_index ? 'ok' : 'bad', S1.has_index ? 'Startseite vorhanden' : 'Startseite fehlt', S1.has_index ? 'index.html liegt im Hauptordner.' : 'Lege eine Datei „index.html“ an oder aktualisiere mit einem ZIP, in dem sie liegt.', S1.has_index ? null : lnk('Dateien', 'files')) : null,
        chk(D.nginx.active ? 'ok' : 'bad', D.nginx.active ? 'Webserver läuft' : 'Webserver läuft nicht', D.nginx.active ? 'nginx liefert die Seite aus.' : 'Oft belegt ein anderes Programm Port 80 oder 443.'),
        viaTun ? chk('ok', 'Keine Portfreigabe nötig', 'Besucher kommen über den Tunnel. Port 80 und 443 müssen nicht offen sein.')
          : chk(fwOk ? 'ok' : 'warn', fwOk ? 'Firewall lässt Besucher durch' : 'Firewall blockiert Port 80 oder 443', fwOk ? 'Port 80' + (S1.https ? ' und 443' : '') + ' ist offen.' : 'Von außen kommt niemand auf die Seite. Du kannst die Ports auf der Seite „Webseiten“ freigeben.'),
        chk(S1.https || S1.cf_hosts.length || S1.quick.on ? 'ok' : 'off', S1.https ? 'HTTPS ist an' : S1.cf_hosts.length ? 'HTTPS über den Tunnel' : S1.quick.on ? 'HTTPS über den Schnelltunnel' : 'Nur unverschlüsselt (HTTP)', S1.https ? 'Zertifikat bis ' + date(S1.cert_end) + '.' : S1.cf_hosts.length || S1.quick.on ? 'Über die Tunnel-Adresse ist die Seite verschlüsselt. Der Anbieter kümmert sich um das Zertifikat.' : S1.https_possible ? 'Für Seiten im Internet solltest du HTTPS einschalten.' : 'HTTPS gibt es nur für Namen im Internet.', lnk('Sicherheit', 'sec')),
        chk(S1.auth_user ? 'ok' : 'off', S1.auth_user ? 'Passwortschutz an' : 'Öffentlich, ohne Passwort', S1.auth_user ? 'Benutzer „' + S1.auth_user + '“.' : 'Jeder, der die Adresse kennt, kann die Seite sehen.', lnk('Sicherheit', 'sec')),
        S1.cf_hosts.length ? chk(D.tunnel.own.active ? 'ok' : 'warn', 'Über einen Tunnel verbunden', S1.cf_hosts.join(', ') + (D.tunnel.own.active ? ': erreichbar mit HTTPS, ohne Router-Einstellungen.' : ': der Tunnel läuft gerade nicht.'), lnk('Verbindungen', 'tun'))
          : S1.verb.length ? chk('ok', 'Über ein Konto verbunden', S1.verb.map(x => x.host).join(', ') + ': Die Domain zeigt auf diesen Server. Im Router müssen Port 80 und 443 offen sein.', lnk('Verbindungen', 'tun'))
          : chk(tunnelOn() ? 'ok' : 'off', tunnelOn() ? 'Über einen Tunnel erreichbar' : 'Kein Tunnel', tunnelOn() ? (S1.quick.on ? 'Schnelltunnel an.' : 'Tunnel eingerichtet.') : 'Ohne Router-Einstellungen ins Internet: siehe Tunnel.', lnk('Verbindungen', 'tun'))),
    ];
  }
  function tabFiles() {
    const crumbs = [h('button', { class: 'btn lnk', onclick: () => loadFiles('') }, 'Hauptordner')];
    let acc = ''; (cwd ? cwd.split('/') : []).forEach(p => { acc += (acc ? '/' : '') + p; const a = acc; crumbs.push(h('span', { class: 'hint' }, '/'), h('button', { class: 'btn lnk', onclick: () => loadFiles(a) }, p)); });
    const fin = h('input', { type: 'file', multiple: true, style: 'display:none', onchange: () => { upload([...fin.files]); fin.value = ''; } });
    const fdir = h('input', { type: 'file', multiple: true, style: 'display:none', onchange: async () => {
      const list = [...fdir.files].map(f => ({ path: f.webkitRelativePath || f.name, file: f })); fdir.value = '';
      if (list.length && await webUploadFolder(sid, cwd, list)) { sig = ''; await loadFiles(cwd, true); await load(false); }
    } });
    fdir.setAttribute('webkitdirectory', '');
    return [h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Dateien'),
      !S1.has_index ? h('div', { style: 'padding:12px 16px 0' }, h('div', { class: 'notice warn' }, 'Es fehlt eine Startseite. Lege eine Datei „index.html“ an oder lade ein ZIP hoch, in dem sie liegt.')) : null,
      h('div', { class: 'row wrap', style: 'padding:12px 16px 0;gap:4px' }, ...crumbs),
      h('div', { class: 'row wrap', style: 'padding:10px 16px 12px;gap:8px' }, fin, fdir, h('button', { class: 'btn blue sm', onclick: () => fin.click() }, icon('plus'), 'Dateien hochladen'), h('button', { class: 'btn blue sm', onclick: () => fdir.click() }, icon('plus'), 'Ordner hochladen'), h('button', { class: 'btn grey sm', onclick: newFile }, 'Neue Textdatei'), h('button', { class: 'btn grey sm', onclick: () => webDownload(sid, cwd) }, cwd ? 'Diesen Ordner als ZIP laden' : 'Ganze Webseite als ZIP laden')),
      files && files.more ? h('div', { style: 'padding:0 16px 10px' }, h('div', { class: 'hint' }, 'Es werden nur 500 Einträge angezeigt, ' + files.more + ' weitere sind nicht aufgelistet.')) : null,
      ...(files && files.entries.length ? files.entries.map(e => h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, e.dir ? h('button', { class: 'btn lnk', style: 'font-weight:700', onclick: () => loadFiles((cwd ? cwd + '/' : '') + e.name) }, '📁 ' + e.name) : h('b', null, e.name), h('div', { class: 'hint' }, e.dir ? 'Ordner' : fmtB(e.size) + ' · ' + date(e.mtime))),
        h('div', { class: 'row', style: 'gap:6px' }, h('button', { class: 'btn grey sm', onclick: () => webDownload(sid, (cwd ? cwd + '/' : '') + e.name) }, e.dir ? 'Als ZIP' : 'Herunterladen'), e.text ? h('button', { class: 'btn grey sm', onclick: () => editFile(e.name) }, 'Bearbeiten') : null,
          h('button', { class: 'btn lnk', onclick: async () => { if (!await confirmBox('„' + e.name + '“ löschen?', e.dir ? 'Der Ordner mit allem darin wird gelöscht.' : 'Die Datei wird gelöscht.', 'Löschen')) return; try { await api('/api/web/file_delete', { id: sid, path: (cwd ? cwd + '/' : '') + e.name }); await loadFiles(cwd, true); load(false); } catch (er) { fail(er); } } }, 'Löschen')))) : [h('div', { class: 'gmrow' }, h('div', { class: 'hint' }, 'Dieser Ordner ist leer.'))]),
      h('div', { style: 'padding:10px 16px 14px' }, h('div', { class: 'hint' }, 'Hier gehören fertige Seiten hin: HTML, CSS, JavaScript, Bilder. PHP und andere Programme werden nicht ausgeführt und abgelehnt. Versteckte Dateien (wie .git oder .env) werden beim Hochladen von ZIPs und Ordnern entfernt. Ganze Ordner kannst du mit „Ordner hochladen“ wählen oder hier hineinziehen, Unterordner bleiben erhalten (am Handy geht das meist nicht, nimm dort ein ZIP). Jede Datei oder jeden Ordner (als ZIP) kannst du herunterladen. Eine ganze neue Version spielst du mit „Webseite aktualisieren“ in der Übersicht ein.')))];
  }
  function tabSet() {
    return [h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Einstellungen'),
      h('div', { style: 'padding:14px 16px;display:flex;flex-direction:column;gap:12px' }, inp('Name', 'name', { maxlength: 40 }), inp('Adresse(n)', 'domains', { placeholder: 'meine-seite.de, www.meine-seite.de' }, 'Mit Komma trennen. Ändert sich eine Adresse, muss HTTPS neu eingerichtet werden.'),
        edit.kind === 'proxy' ? inp('Port des Programms (auf diesem Server)', 'proxy_port', { inputmode: 'numeric' }) : null),
      edit.kind === 'static' ? h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Dateiliste anzeigen'), h('div', { class: 'hint' }, 'Wenn es keine Startseite gibt, zeigt der Browser alle Dateien des Ordners. Meist unerwünscht, deshalb aus.')), h('div', { class: 'ct sw' }, rocker(edit.listing, async on => { edit.listing = on; draw(); }, 'Dateiliste anzeigen'))) : null),
    h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Entfernen'), h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Webseite entfernen'), h('div', { class: 'hint' }, 'Die Seite ist danach nicht mehr erreichbar. Die Dateien kannst du behalten oder mitlöschen.')), h('button', { class: 'btn stop sm', onclick: remove }, 'Entfernen …')))];
  }
  function tabSec() {
    return [h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Passwortschutz'),
      h('div', { style: 'padding:14px 16px;display:flex;flex-direction:column;gap:12px' }, h('div', { class: 'hint' }, S1.auth_user ? 'Aktiv für „' + S1.auth_user + '“. Passwort leer lassen, um es zu behalten.' : 'Wer die Seite aufruft, muss Benutzername und Passwort eingeben. Ohne Eingabe ist die Seite öffentlich.'),
        h('div', { class: 'grid2', style: 'grid-template-columns:1fr 1fr' }, inp('Benutzername', 'auth_user', { autocomplete: 'off' }), h('label', { class: 'field' }, h('span', null, 'Passwort (mindestens 8 Zeichen)'), h('input', { type: 'password', autocomplete: 'new-password', value: edit.auth_pass, 'aria-label': 'Passwort', oninput: e => { edit.auth_pass = e.target.value; markDirty(); } }))),
        S1.auth_user ? h('div', null, h('button', { class: 'btn grey sm', onclick: () => { edit.auth_off = true; edit.auth_user = ''; edit.auth_pass = ''; save(); } }, 'Passwortschutz ausschalten')) : null)),
    h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'HTTPS (Verschlüsselung)'),
      h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, S1.https ? 'HTTPS ist an' : 'Nur unverschlüsselt (HTTP)'), h('div', { class: 'hint' }, S1.https ? 'Das Zertifikat gilt bis ' + date(S1.cert_end) + ' und erneuert sich von selbst. Aufrufe über HTTP werden umgeleitet.' : S1.https_possible ? 'Für Seiten im Internet solltest du HTTPS einschalten. Mit einem Tunnel brauchst du das nicht.' : 'HTTPS gibt es nur für Namen im Internet (zum Beispiel meine-seite.de), nicht für IP-Adressen oder .local-Namen.')),
        S1.https ? h('button', { class: 'btn grey sm', onclick: guardClick(async () => { if (!await confirmBox('HTTPS ausschalten?', 'Die Seite ist danach nur noch unverschlüsselt erreichbar und das Zertifikat wird gelöscht.', 'Ausschalten')) return; try { await api('/api/web/https_off', { id: sid }); toast('HTTPS ist aus.', 'ok'); sig = ''; load(true); } catch (e) { fail(e); } }) }, 'Ausschalten')
          : S1.https_possible ? (D.certbot ? h('button', { class: 'btn blue sm', onclick: httpsDialog }, 'HTTPS einrichten') : h('button', { class: 'btn blue sm', disabled: !D.apt, onclick: guardClick(async () => { try { toast('certbot wird installiert …', 'info'); await api('/api/web/install', { what: 'certbot' }); toast('certbot ist installiert.', 'ok'); sig = ''; load(true); } catch (e) { fail(e); } }) }, 'Zuerst certbot installieren')) : null))];
  }
  function tabTun() {
    const vb = S1.verb, tunUp = D.tunnel.konten.filter(k => k.kind === 'tunnel' && k.active).map(k => k.id);
    return [h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Verbindungen', h('span', { style: 'flex:1 1 100%;font-weight:500;color:var(--ink3);font-size:13px' }, 'Die Konten selbst verwaltest du unter „Webseiten“')),
      h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('div', { class: 'row', style: 'gap:8px;align-items:center' }, vb.length ? lamp(vb.every(x => x.kind === 'dns' || tunUp.includes(x.konto)) ? 'ok' : 'warn') : null, h('b', null, vb.length ? 'Adressen dieser Webseite über Konten' : 'Noch keine Adresse über ein Konto')),
        vb.length ? h('div', { class: 'row wrap', style: 'gap:6px;margin-top:8px' }, ...vb.map(x => h('a', { class: 'chip ' + (x.kind === 'dns' || tunUp.includes(x.konto) ? 'ok' : 'warn'), href: (x.kind === 'tunnel' ? 'https://' : 'http://') + x.host, target: '_blank', rel: 'noopener noreferrer' }, '✓ ' + x.host + '  ·  ' + x.label))) : null,
        h('div', { class: 'hint', style: 'margin-top:6px' }, vb.length ? 'Tunnel-Adressen sind mit HTTPS erreichbar, ohne Router-Einstellungen. Bei Domain-Anbietern müssen im Router Port 80 und 443 offen sein.' : 'Eine Adresse über Cloudflare, ngrok, Tailscale, IONOS, GoDaddy oder Strato mit dieser Webseite verbinden. Zu jedem Anbieter gibt es eine Anleitung (!).')),
        h('button', { class: vb.length ? 'btn grey sm' : 'btn go sm', onclick: () => kontoAdd(D, () => { sig = ''; load(false); }, sid) }, vb.length ? 'Weitere Adresse …' : 'Adresse verbinden …')),
      D.tunnel.ext ? h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Eigener Tunnel ist an'), h('div', { class: 'hint' }, 'Deine Seite ist unter 127.0.0.1:' + D.tunnel.port + ' bereit. Dein Tunnel muss dorthin zeigen und den Namen „' + S1.domains[0] + '“ weiterreichen.'))) : null,
      h('div', { class: 'gmrow' }, h('div', { class: 'lb' }, h('b', null, 'Schnelltunnel von Cloudflare'), h('div', { class: 'hint' }, 'Eine zufällige Adresse wie https://irgendwas.trycloudflare.com, ohne Konto und ohne Router-Einstellungen, mit HTTPS. Sie ändert sich nach jedem Neustart des Tunnels und gilt nur zum Ausprobieren oder Teilen.')),
        D.tunnel.installed ? h('div', { class: 'ct sw' }, rocker(S1.quick.on, async on => { try { await api('/api/web/quick', { id: sid, on }); toast(on ? 'Der Tunnel startet, die Adresse erscheint gleich.' : 'Tunnel aus.', 'ok'); sig = ''; load(false); } catch (e) { fail(e); load(false); } }, 'Schnelltunnel')) : h('button', { class: 'btn blue sm', onclick: guardClick(async () => { try { toast('Wird heruntergeladen …', 'info'); await api('/api/web/tunnel_install', {}); toast('Das Tunnel-Programm ist installiert.', 'ok'); sig = ''; load(false); } catch (e) { fail(e); } }) }, 'cloudflared installieren')),
      S1.quick.on ? h('div', { style: 'padding:0 16px 14px;display:flex;flex-direction:column;gap:10px' },
        S1.quick.url ? h('div', { class: 'row wrap', style: 'gap:8px' }, h('a', { class: 'chip ok', href: S1.quick.url, target: '_blank', rel: 'noopener noreferrer' }, S1.quick.url.replace('https://', '')), h('button', { class: 'btn grey sm', onclick: () => { try { navigator.clipboard.writeText(S1.quick.url); toast('Kopiert.', 'ok'); } catch (e) { toast('Bitte von Hand kopieren.', 'warn'); } } }, 'Kopieren')) : h('div', { class: 'row', style: 'gap:8px' }, h('span', { class: 'spin' }), h('span', { class: 'hint' }, S1.quick.active ? 'Die Adresse wird gerade vergeben …' : 'Der Tunnel startet …')),
        !S1.auth_user ? h('div', { class: 'notice warn' }, 'Jeder, der die Adresse kennt, kann die Seite sehen. Schalte bei „Sicherheit“ den Passwortschutz ein, wenn das nicht gewollt ist.') : null) : null)];
  }
  function tabLog() {
    if (!stats) return [h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Aufrufe'), h('div', { class: 'gmrow' }, h('span', { class: 'spin' }), h('span', { class: 'hint' }, 'Lade …')))];
    const st = stats, M = WEBMAP, nm = c => c === 'LAN' ? 'Heimnetz' : c === '??' ? 'unbekannt' : (M.c[c] ? M.c[c][2] : c);
    const tile = (k, label, val, tone) => h('div', { class: 'webtile' }, h('div', { class: 'hint' }, label), h('b', { class: 'webk', style: tone ? 'color:var(--' + tone + ')' : '', 'data-k': k, 'data-to': val }, nf(val, 0)));
    const tiles = h('div', { class: 'webtiles' }, tile('today', 'Aufrufe heute', st.today), tile('vis', 'Besucher heute', st.visitors), tile('err', 'Fehler heute', st.errors, st.errors ? 'warn' : ''), tile('tot', 'Aufrufe in 14 Tagen', st.total));
    const arr = range === '24' ? st.hours : st.days, mx = Math.max(1, ...arr);
    const lab = (i) => { if (range === '24') return i === 23 ? 'jetzt' : (23 - i) % 6 === 0 ? 'vor ' + (23 - i) + ' h' : ''; const d = new Date(Date.now() - (13 - i) * 864e5); return i === 13 ? 'heute' : (i % 2 === 1 ? '' : d.toLocaleDateString(LOC(), { weekday: 'short' })); };
    const bars = h('div', { class: 'webbars' }, ...arr.map((n, i) => h('i', { title: (range === '24' ? (i === 23 ? 'diese Stunde' : 'vor ' + (23 - i) + ' Stunden') : (i === 13 ? 'heute' : 'vor ' + (13 - i) + ' Tagen')) + ': ' + n + ' Aufrufe', style: 'height:0', 'data-h': Math.round(n / mx * 100) })));
    const labs = h('div', { class: 'weblabs' }, ...arr.map((n, i) => h('span', null, lab(i))));
    const cmax = Math.max(1, ...st.countries.map(c => c.hits)), top = st.countries.slice(0, 8), pmax = Math.max(1, ...st.paths.map(p => p.hits));
    const canvas = h('canvas', { class: 'webcv', 'aria-label': 'Weltkarte der Besucher' });
    n_after = () => { bars.querySelectorAll('i').forEach(b => { if (calm) { b.style.transition = 'none'; b.style.height = Math.max(2, +b.dataset.h) + '%'; } else requestAnimationFrame(() => { b.style.height = Math.max(2, +b.dataset.h) + '%'; }); }); box.querySelectorAll('.webk').forEach(el => { const k = el.dataset.k, to = +el.dataset.to; if (calm) { el.textContent = nf(to, 0); } else { el.dataset.from = shown[k] || 0; webCount(el, to); } shown[k] = to; }); webMapDraw(canvas, st.countries); };
    return [tiles,
      h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Verlauf', h('span', { style: 'margin-left:auto;display:flex;gap:6px' }, ...[['24', '24 Stunden'], ['14', '14 Tage']].map(([k, t]) => h('button', { class: 'btn sm ' + (range === k ? 'blue' : 'grey'), onclick: () => { range = k; sig = ''; draw(); } }, t)))),
        h('div', { style: 'padding:16px' }, st.total ? [bars, labs] : h('div', { class: 'hint' }, 'Noch keine Aufrufe in den letzten 14 Tagen.'))),
      h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Woher kommen die Besucher?', h('span', { style: 'margin-left:auto;font-weight:500;color:var(--ink3);font-size:13px' }, st.geo ? st.countries.filter(c => M.c[c.cc]).length + ' Länder' : '')),
        h('div', { style: 'padding:14px 16px;display:flex;flex-direction:column;gap:14px' }, h('div', { class: 'webmap' }, canvas),
          !st.geo ? h('div', { class: 'notice' }, h('div', { class: 'row wrap', style: 'gap:12px' }, h('div', { class: 'grow', style: 'min-width:220px' }, h('b', null, 'Länderkarte einschalten. '), 'Das ServerPanel lädt einmalig eine kleine Länder-Datenbank (etwa 4 MB, DB-IP.com). Die Zuordnung passiert nur auf diesem Server, keine Besucher-Adresse wird irgendwohin geschickt.'),
            h('button', { class: 'btn blue sm', onclick: guardClick(async () => { try { toast('Wird heruntergeladen …', 'info'); await api('/api/web/geo_install', {}); toast('Die Länderkarte ist an.', 'ok'); loadStats(); } catch (e) { fail(e); } }) }, 'Aktivieren'))) : null,
          top.length ? h('div', { class: 'webcl' }, ...top.map(c => h('div', { class: 'webcr' }, h('span', { class: 'chip' }, c.cc === 'LAN' ? 'LAN' : c.cc === '??' ? '?' : c.cc), h('span', { class: 'webcn' }, nm(c.cc)), h('span', { class: 'webcb' }, h('i', { style: 'width:0', 'data-w': Math.max(3, Math.round(c.hits / cmax * 100)) })), h('b', null, nf(c.hits, 0))))) : h('div', { class: 'hint' }, 'Noch keine Besucher.'),
          st.geo ? h('div', { class: 'hint' }, 'Länderdaten: DB-IP.com, Lizenz CC BY 4.0. Die Karte zeigt die Länder, nicht den genauen Ort.') : null)),
      st.paths.length ? h('div', { class: 'gmgroup' }, h('div', { class: 'gh' }, 'Beliebteste Seiten'), h('div', { style: 'padding:6px 16px 12px' }, ...st.paths.map(p => h('div', { class: 'webcr' }, h('span', { class: 'webcn', style: 'font-family:var(--mono,monospace);flex:1' }, p.path), h('span', { class: 'webcb' }, h('i', { style: 'width:0', 'data-w': Math.max(3, Math.round(p.hits / pmax * 100)) })), h('b', null, nf(p.hits, 0)))))) : null,
      h('details', { class: 'gmgroup weblog', open: logOpen, ontoggle: e => { logOpen = e.target.open; } }, h('summary', { class: 'gh', style: 'cursor:pointer' }, 'Protokoll (letzte Aufrufe)'), st.lines.length ? h('pre', { class: 'logbox well', style: 'margin:12px 16px;max-height:300px;white-space:pre-wrap;word-break:break-all' }, st.lines.join('\n')) : h('div', { class: 'gmrow' }, h('div', { class: 'hint' }, 'Noch keine Aufrufe.')))];
  }
  function draw() {
    const d0 = dirty();
    const sy = window.scrollY, pre0 = box.querySelector('.weblog pre'), preTop = pre0 ? pre0.scrollTop : 0, preEnd = pre0 ? pre0.scrollTop + pre0.clientHeight >= pre0.scrollHeight - 4 : false;
    const tabs = [['over', 'Übersicht'], ...(S1.kind === 'static' ? [['files', 'Dateien']] : []), ['set', 'Einstellungen'], ['sec', 'Sicherheit'], ['tun', 'Verbindungen'], ['log', 'Aufrufe']];
    n_after = null;
    const body = { over: tabOver, files: tabFiles, set: tabSet, sec: tabSec, tun: tabTun, log: tabLog }[tab]();
    box.replaceChildren(
      h('div', { class: 'gmsave', style: d0 ? '' : 'display:none' }, h('span', { class: 'grow hint', style: 'color:var(--warn)' }, '● Ungespeicherte Änderungen'), h('button', { class: 'btn grey sm', onclick: () => { edit = null; sig = ''; load(true); } }, 'Verwerfen'), h('button', { class: 'btn go sm', onclick: guardClick(save) }, 'Speichern')),
      h('div', { class: 'tabs' }, ...tabs.map(([k, t]) => h('button', { class: 'tab' + (tab === k ? ' on' : ''), type: 'button', onclick: () => go(k) }, t))),
      ...body);
    if (n_after) { const f = n_after; n_after = null; f(); box.querySelectorAll('.webcb i').forEach(el => { if (calm) { el.style.transition = 'none'; el.style.width = el.dataset.w + '%'; } else requestAnimationFrame(() => { el.style.width = el.dataset.w + '%'; }); }); }
    if (calm) {                                                           // stille Aktualisierung: Lesestelle und Scrollposition bleiben
      window.scrollTo(0, sy);
      const p = box.querySelector('.weblog pre'); if (p) p.scrollTop = preEnd && preTop > 0 ? p.scrollHeight : preTop;
    }
  }
  let n_after = null, calm = false, logOpen = false;
  const dragOk = e => S1 && S1.kind === 'static' && [...(e.dataTransfer.types || [])].includes('Files');
  const mark = on => { box.style.outline = on ? '3px dashed var(--brand)' : ''; };
  box.addEventListener('dragover', e => { if (dragOk(e)) { e.preventDefault(); mark(true); } });     // Ordner oder Dateien hineinziehen
  box.addEventListener('dragleave', e => { if (!box.contains(e.relatedTarget)) mark(false); });
  box.addEventListener('drop', async e => {
    if (!dragOk(e)) return;
    e.preventDefault(); mark(false);
    try {
      const got = await webDropRead(e.dataTransfer);
      if (tab !== 'files') cwd = '';
      if (got.files) { if (got.files.length) await upload(got.files); }
      else if (await webUploadFolder(sid, cwd, got.entries)) { sig = ''; await loadFiles(cwd, true); await load(); }
    } catch (er) { fail(er); }
  });
  load(true).then(() => { if (tab === 'log' && S1) loadStats(); });
  return { poll: () => { if (!anyDialogOpen() && !dirty()) { if (tab === 'log') loadStats(); else load(false); } }, interval: 8000, dirty: () => !!dirty() || edChanged() };
}

const PAGES = [
  ['overview', 'Übersicht', 'gauge', false, ViewOverview, 'Start'], ['backup', 'Backup', 'backup', true, ViewBackup], ['disks', 'Festplatten', 'disk', true, ViewDisks, 'Platten'], ['nas', 'NAS', 'nas', true, ViewNas], ['users', 'Benutzer', 'users', true, ViewUsers, 'Nutzer'],
  ['files', 'Dateien', 'folder', true, ViewFiles], ['services', 'Dienste', 'power', true, ViewServices], ['network', 'Netzwerk', 'net', true, ViewNetwork, 'Netz'], ['remote', 'Fernzugriff', 'shield', true, ViewRemote, 'Fern'], ['games', 'Spiele', 'game', true, ViewGames], ['web', 'Webseiten', 'web', true, ViewWeb, 'Web'], ['server', 'Server', 'server', true, ViewServer],
];
let pollT = null;
function stopView() {                                           // alte Seite ganz beenden: auch ihre eigenen Zeitgeber (Konsole, Countdown …)
  clearInterval(pollT); pollT = null;
  if (S.view && S.view.stop) S.view.stop();
  S.view = null;
}
function stopPoll() { stopView(); document.querySelectorAll('dialog[open]').forEach(d => d.close()); S.hash = null; }
async function logout() { try { await api('/api/logout', {}); } catch (e) { /* egal */ } S.me = null; showLogin(); }

const pageVisible = p => (!p[3] || S.me.admin) && !(p[0] === 'games' && !S.me.games) && !(p[0] === 'web' && !S.me.web) && !((S.me.hide || []).includes(p[0]));      // Spiele nur wenn eingeschaltet, NAS/Dateien/Netzwerk nur wenn nicht ausgeblendet
function navFill(nav) {
  const vis = PAGES.filter(pageVisible);
  let main4 = ['overview', 'files', 'games', 'web'].map(k => vis.find(p => p[0] === k)).filter(Boolean);
  for (const p of vis) if (main4.length < 4 && !main4.includes(p)) main4.push(p);
  if (vis.length <= 5) main4 = vis;                              // wenige Seiten: alle passen in die Leiste, kein „Mehr“
  const GRP = { backup: 'Speicher', users: 'Verwaltung', games: 'Apps', server: 'System' };
  nav.replaceChildren(...vis.flatMap(p => [GRP[p[0]] && vis.length > 5 ? h('div', { class: 'navgrp' }, GRP[p[0]]) : null, h('a', { class: 'nl' + (main4.includes(p) ? '' : ' sec'), href: '#/' + p[0], 'data-p': p[0], onclick: () => { if (location.hash === '#/' + p[0]) window.scrollTo({ top: 0, behavior: 'smooth' }); } }, icon(p[2]), h('span', { class: 'nt' }, h('span', { class: 'long' }, p[1]), h('span', { class: 'short' }, p[5] || p[1])))]).filter(Boolean),
    ...(vis.length > main4.length ? [h('button', { class: 'nl more', type: 'button', 'aria-label': 'Mehr Seiten', onclick: navMore }, icon('more'), h('span', { class: 'nt' }, h('span', { class: 'short' }, 'Mehr')))] : []));
}
function navMore() {                                            // Handy: alle Seiten, Benutzer und Abmelden auf einen Blick
  const cur = S.page;
  let d = null;
  const grid = h('div', { class: 'moregrid' }, ...PAGES.filter(pageVisible).map(p => h('a', { class: 'moreit' + (p[0] === cur ? ' on' : ''), href: '#/' + p[0], onclick: () => { d.close(); if (location.hash === '#/' + p[0]) window.scrollTo({ top: 0, behavior: 'smooth' }); } }, icon(p[2]), h('span', null, p[1]))));
  d = dialog('Alle Seiten', h('div', { class: 'stack' }, grid, h('div', { class: 'row moreme' }, h('span', { class: 'av' }, S.me.user[0].toUpperCase()), h('div', { class: 'grow' }, h('b', null, S.me.user), h('div', { class: 'hint' }, (S.me.admin ? 'Administrator' : 'Benutzer') + ' · Version ' + (S.me.version || ''))), h('button', { class: 'btn grey sm', onclick: () => { d.close(); logout(); } }, 'Abmelden'))), []);
}
function navMark(cur) {                                         // aktive Seite markieren; liegt sie im „Mehr“-Menü, leuchtet „Mehr“
  document.querySelectorAll('.nl[data-p]').forEach(a => { a.classList.toggle('on', a.dataset.p === cur); a.setAttribute('aria-current', a.dataset.p === cur ? 'page' : 'false'); });
  const m = document.querySelector('.nl.more'); if (m) m.classList.toggle('on', !!document.querySelector('.nl.sec[data-p="' + cur + '"]'));
}
function refreshNav() {                                         // Menü neu aufbauen, ohne die Seite neu zu laden
  const nav = document.querySelector('nav.nav'); if (!nav) return;
  navFill(nav);
  const cur = (location.hash.match(/^#\/(\w+)/) || [])[1] || 'overview';
  navMark(cur);
}
function showApp() {
  const app = document.getElementById('app');
  const nav = h('nav', { class: 'nav', 'aria-label': 'Hauptmenü' });
  const mainEl = h('main', { class: 'main', id: 'main' });
  navFill(nav);
  const me = h('div', { class: 'me' }, h('span', { class: 'av' }, S.me.user[0].toUpperCase()), h('div', { class: 'who' }, h('b', null, S.me.user), h('span', null, S.me.admin ? 'Administrator' : 'Benutzer')),
    h('button', { class: 'btn lnk', 'aria-label': 'Abmelden', title: 'Abmelden', onclick: logout }, icon('out')));
  app.replaceChildren(h('div', { class: 'shell' }, h('aside', { class: 'rail' }, h('div', { class: 'brand' }, h('span', { class: 'logo' }, h('i'), h('i'), h('i')), h('b', null, 'ServerPanel')), nav, h('div', { class: 'hint', style: 'padding:0 14px 10px', title: 'Versionscode (Anfang der SHA-256 der Datei)' }, 'Version ' + (S.me.version || '')), me), mainEl));
  route();
}
function route() {
  if (!S.me) return;
  let name = (location.hash.match(/^#\/(\w+)/) || [])[1] || 'overview';
  let p = PAGES.find(x => x[0] === name && pageVisible(x)) || PAGES[0];
  const main = document.getElementById('main'); if (!main) return;
  if (p[0] !== name) history.replaceState(null, '', '#/' + p[0]);               // unbekannte oder ausgeschaltete Seite: Adresse richtigstellen
  const hash = location.hash;
  if (S.view && S.hash !== hash && S.view.dirty && S.view.dirty()) {            // Ungespeichertes: erst fragen, sonst bleibt man auf der Seite
    history.replaceState(null, '', S.hash);
    if (!anyDialogOpen()) confirmBox('Änderungen verwerfen?', 'Du hast Änderungen, die noch nicht gespeichert sind.', 'Verwerfen').then(ok => { if (ok) { S.view.dirty = null; location.hash = hash; } });
    return;
  }
  document.querySelectorAll('dialog[open]').forEach(d => d.close());            // offene Fenster gehören zur alten Seite
  navMark(p[0]);
  if (S.view && S.page === p[0] && S.view.nav && main.firstChild) { S.hash = hash; S.view.nav(); return; }
  stopView(); S.hash = hash; showMotion(1200); main.replaceChildren(); window.scrollTo(0, 0);
  document.querySelectorAll('.navprog').forEach(x => x.remove()); { const np = h('div', { class: 'navprog' }); document.body.append(np); setTimeout(() => np.remove(), 900); }
  S.page = p[0]; document.title = p[1] + ' – ServerPanel';
  S.view = p[4](main);
  if (S.view && S.view.interval) pollT = setInterval(() => { if (!document.hidden && S.view) S.view.poll(); }, S.view.interval);
}
window.addEventListener('hashchange', route);
window.addEventListener('beforeunload', ev => { if (S.view && S.view.dirty && S.view.dirty()) { ev.preventDefault(); ev.returnValue = ''; } });
document.addEventListener('visibilitychange', () => { if (!document.hidden && S.view && S.view.interval) S.view.poll(); });

async function boot() {
  await initLang();
  try { const me = await api('/api/me'); if (me.user) { if (window.__ver && me.version && window.__ver !== me.version) { location.reload(); return; } window.__ver = me.version; S.me = me; showApp(); } else showLogin(); }
  catch (e) { if (!S.me) showLogin(); }
}
boot();


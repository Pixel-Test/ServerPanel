/* Datei: web/js/uebersicht.js – Oberfläche, Seite Übersicht: Startseite mit Kacheln, Diagrammen, Strom, Lüfter und Überwachung. */
/* ===================== Seite: Übersicht ===================== */
function ViewOverview(root) {
  const admin = S.me.admin;
  let m = null, bk = null, sortBy = 'cpu', busy = false;
  const items = [
    { id: 'cpu', name: 'Prozessor', go: 'p-cpu' }, { id: 'ram', name: 'Arbeitsspeicher', go: 'p-ram' },
    { id: 'disk', name: 'Festplatten', go: 'p-disk' }, { id: 'hl', name: 'Plattenzustand', page: 'disks' }, { id: 'temp', name: 'Temperatur', go: 'p-temp' },
    { id: 'svc', name: 'Dienste', page: 'services' }, { id: 'bk', name: 'Backup', page: 'backup' },
  ].filter(i => admin || !['svc', 'bk', 'hl'].includes(i.id));
  const lampRow = h('div', { class: 'plate lamps' + (S.lampTested ? '' : ' test'), style: `--n:${items.length}` });
  const lm = {};
  items.forEach((it, i) => {
    const l = lamp(''); l.style.setProperty('--d', (i * 0.16) + 's');
    const v = h('span', null, '…');
    const el = h('button', { class: 'lm', type: 'button', onclick: () => { if (it.page) location.hash = '#/' + it.page + (it.id === 'svc' && m && m.failed_services ? '/bad' : ''); else document.getElementById(it.go)?.scrollIntoView({ behavior: 'smooth', block: 'center' }); } }, l, h('b', null, it.name), v);
    lm[it.id] = { l, v }; lampRow.append(el);
  });
  S.lampTested = true;

  const headLamp = lamp('', 'xl'), title = h('h1', { class: 'h1' }, 'Einen Moment …'), sub = h('p', { class: 'sub' }, '');
  const uptimeChip = h('span', { class: 'chip' }, '');
  const hd = h('div', { class: 'head' }, h('div', { class: 'row', style: 'gap:18px;align-items:center' }, headLamp, h('div', null, title, sub)), uptimeChip);

  // Prozessor
  const cpuBig = h('span', { class: 'big' }, '0'), cpuLed = led(40), cores = h('div', { class: 'cores' }), loadT = h('div', { class: 'lbl' }), cpuModel = h('span', { class: 'hint', style: 'display:block;text-align:right;font-weight:500;line-height:1.25' }, '');
  const cpuMhzBig = h('span', { class: 'big', style: 'font-size:46px' }, ''), cpuMhzUnit = h('span', { class: 'unit', style: 'font-size:22px' }, ''), cpuMhzT = h('div', { class: 'lbl' });
  const cpuMhzBox = h('span', { class: 'row', style: 'gap:2px;align-items:baseline;margin-left:26px;flex-wrap:nowrap', title: 'Aktueller Takt des Prozessors' }, cpuMhzBig, cpuMhzUnit);
  cpuMhzBox.hidden = true;
  const cpuPlate = h('div', { class: 'plate s7', id: 'p-cpu' }, h('div', { class: 'pt' }, 'Prozessor', h('span', { class: 'r', style: 'flex:1 1 0;min-width:0' }, cpuModel)),
    h('div', { class: 'rd' }, cpuBig, h('span', { class: 'unit' }, '%'), cpuMhzBox), loadT, cpuMhzT, h('div', { class: 'sp' }), h('div', { class: 'well' }, cpuLed), cores);
  // Speicher
  const ramBig = h('span', { class: 'big' }, '0'), ramUnit = h('span', { class: 'unit' }, 'GB'), ramLed = led(30), ramOf = h('div', { class: 'lbl' }), swapT = h('div', { class: 'lbl' }), swapLed = led(30, 'sm');
  const ramPlate = h('div', { class: 'plate s5', id: 'p-ram' }, h('div', { class: 'pt' }, 'Arbeitsspeicher'),
    h('div', { class: 'rd' }, ramBig, ramUnit), ramOf, h('div', { class: 'sp' }), h('div', { class: 'well' }, ramLed), h('div', { class: 'sp' }), swapT, swapLed);
  // Verlauf
  const ch = chart([{ color: 'var(--info)' }, { color: 'var(--teal)', fill: false }]);
  const histPlate = h('div', { class: 'plate s8' }, h('div', { class: 'pt' }, 'Verlauf der letzten 10 Minuten'), ch,
    h('div', { class: 'key' }, h('span', null, h('i', { style: 'background:var(--info)' }), 'Prozessor'), h('span', null, h('i', { style: 'background:var(--teal)' }), 'Arbeitsspeicher')));
  // Netzwerk
  const rxT = h('span', { class: 'big sm' }, '0'), txT = h('span', { class: 'big sm' }, '0'), netCh = chart([{ color: 'var(--teal)' }, { color: 'var(--info)', fill: false }], 90), netIf = h('div', { class: 'lbl' }), pingBox = h('div', { class: 'row', style: 'gap:4px 8px;flex-wrap:wrap;align-items:center;margin-top:6px;font-size:13px', title: 'Antwortzeit ins Internet (Cloudflare und Google), alle 10 Sekunden gemessen' });
  const netPlate = h('div', { class: 'plate s4' }, h('div', { class: 'pt' }, 'Netzwerk'),
    h('div', { class: 'row', style: 'gap:22px;align-items:flex-start;flex-wrap:wrap' }, h('div', null, rxT, h('div', { class: 'lbl' }, 'Empfang')), h('div', null, txT, h('div', { class: 'lbl' }, 'Senden'))), h('div', { class: 'sp' }), netCh, netIf, pingBox);
  // Temperatur
  const tempBox = h('div', { class: 'stack' });
  let tempSig = '', diskSig = '';                              // nur neu zeichnen, wenn sich etwas Sichtbares ändert (sonst blinken die LED-Balken bei jeder Abfrage)
  let tempOpen = false;                                      // Aufgeklapptes merkt sich nur diese eine Ansicht: Neu laden oder wieder aufrufen klappt alles zu
  const tempPlate = h('div', { class: 'plate s5', id: 'p-temp' }, h('div', { class: 'pt' }, 'Temperatur'), tempBox);
  // Festplatten
  const diskBox = h('div');
  const diskPlate = h('div', { class: 'plate s7', id: 'p-disk' }, h('div', { class: 'pt' }, 'Festplatten'), diskBox);
  // Strom und Öko-Modus
  const pwBig = h('span', { class: 'big' }, '–'), pwSrc = h('div', { class: 'lbl' }), pwDay = h('div', { class: 'nm' }), pwMonth = h('div', { class: 'hint' }), pwNote = h('div', { class: 'hint' });
  const pwEcoTxt = h('div', { class: 'hint' }), pwSave = h('div', { class: 'stack', style: 'gap:6px' });
  const pwBadge = h('span', { class: 'chip', style: 'margin-left:14px;align-self:center' }, ''), pwDetect = h('div', { class: 'chips' });
  const ecoSw = admin ? rocker(false, async on => { await api('/api/eco', { on }); toast(on ? 'Öko-Modus ist an.' : 'Öko-Modus ist aus.', 'ok'); poll(); }, 'Öko-Modus') : null;
  const pwSet = admin ? h('button', { class: 'btn grey sm', onclick: () => openPower() }, 'Einstellungen') : null;
  const pwHist = h('button', { class: 'btn grey sm', onclick: () => openPowerHistory() }, icon('gauge'), 'Verlauf');
  const gridBanner = h('div');
  root.prepend(gridBanner);
  pwBig.style.cursor = 'pointer'; pwBig.title = 'Klicken: Verlauf anzeigen'; pwBig.onclick = () => openPowerHistory();
  const pwrPlate = h('div', { class: 'plate s12', id: 'p-pwr' }, h('div', { class: 'pt' }, 'Stromverbrauch und Öko-Modus', h('span', { class: 'r row', style: 'gap:8px' }, pwHist, pwSet)),
    h('div', { class: 'grid2', style: 'grid-template-columns:1fr 1fr;gap:26px' },
      h('div', { class: 'stack', style: 'gap:8px' }, h('div', { class: 'rd' }, pwBig, h('span', { class: 'unit' }, 'Watt'), pwBadge), pwSrc, pwDetect, pwDay, pwMonth, pwNote),
      h('div', { class: 'stack', style: 'gap:10px' }, h('div', { class: 'row' }, ecoSw, h('span', { class: 'nm' }, 'Öko-Modus')), pwEcoTxt, pwSave)));
  const fmtWh = wh => wh >= 1000 ? nf(wh / 1000, 2) + ' kWh' : Math.round(wh) + ' Wh';
  const fmtEur = (wh, price) => '≈ ' + nf(wh / 1000 * price, 2) + ' €';
  // Verlauf des Stromverbrauchs: Linie über die Zeit, Spitzen, Öko-Zeiten, Hochrechnung und „Wann verbrauchst du viel?“
  function openPowerHistory() {
    let rng = '24h', zoom = false, last = null;
    const body = h('div', { class: 'stack' });
    const dlg = dialog('Stromverbrauch im Verlauf', body, [h('button', { class: 'btn grey', onclick: () => dlg.close() }, 'Schließen')]);
    const S = (tag, a, ...k) => { const e = document.createElementNS(NS, tag); for (const [x, y] of Object.entries(a || {})) e.setAttribute(x, y); k.forEach(c => c && e.append(c)); return e; };
    const W1 = v => nf(v, v < 100 ? 1 : 0) + ' W';
    const stepNice = v => { const p = Math.pow(10, Math.floor(Math.log10(Math.max(v, 0.1)))); for (const m of [1, 2, 2.5, 5, 10]) if (v <= m * p) return m * p; return 10 * p; };
    const yTicks = (lo, hi) => { const st = stepNice((hi - lo) / 4), a = Math.floor(lo / st) * st, out = []; for (let v = a; v < hi + st * 0.999; v += st) out.push(Math.round(v * 100) / 100); return out; };
    const dfmt = (t, o) => new Date(t * 1000).toLocaleString('de-DE', o);
    const fmtFull = t => dfmt(t, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
    const dayLbl = t => dfmt(t, { weekday: 'short', day: '2-digit', month: '2-digit' }).replace(',', '');
    function xTicks(t0, t1) {                                       // Beschriftung an runden Zeitpunkten (volle Stunden, Mitternacht) statt gleichmäßig verteilt
      const span = t1 - t0, out = [], d = new Date(t0 * 1000);
      if (span <= 36 * 3600) { const stepH = span > 20 * 3600 ? 4 : span > 8 * 3600 ? 2 : 1; d.setMinutes(0, 0, 0); d.setHours(Math.ceil(d.getHours() / stepH) * stepH);
        for (let t = d.getTime() / 1000; t <= t1; t += stepH * 3600) { const dd = new Date(t * 1000); out.push([t, dd.getHours() === 0 ? dfmt(t, { day: '2-digit', month: '2-digit' }) : dfmt(t, { hour: '2-digit', minute: '2-digit' })]); } return out; }
      const stepD = span <= 10 * 86400 ? 1 : span <= 40 * 86400 ? 5 : 14; d.setHours(0, 0, 0, 0); if (d.getTime() / 1000 < t0) d.setDate(d.getDate() + 1);
      for (; d.getTime() / 1000 <= t1; d.setDate(d.getDate() + stepD)) out.push([d.getTime() / 1000, stepD === 1 ? dayLbl(d.getTime() / 1000) : dfmt(d.getTime() / 1000, { day: '2-digit', month: '2-digit' })]);
      return out;
    }
    async function load() {
      body.replaceChildren(h('div', { class: 'hint' }, 'Lade …'));
      try { last = await api('/api/power/history?range=' + rng); draw(last); } catch (e) { fail(e); }
    }
    function chart(d) {
      const pts = d.points, W = 660, H = 260, ml = 50, mr = 14, mt = 14, mb = 30;
      const t0 = pts[0][0], t1 = pts[pts.length - 1][0] + d.step, mx = Math.max(...pts.map(p => p[2])), mn = Math.min(...pts.map(p => p[1]));
      let lo = 0, hi = mx * 1.12;
      if (zoom) { lo = Math.max(0, mn - (mx - mn) * 0.35 - 1); hi = mx + (mx - mn) * 0.25 + 1; }
      const ticks = yTicks(lo, hi); lo = ticks[0]; hi = ticks[ticks.length - 1];
      const x = t => ml + (t - t0) / Math.max(1, t1 - t0) * (W - ml - mr), y = v => mt + (1 - (v - lo) / Math.max(0.1, hi - lo)) * (H - mt - mb);
      const svg = S('svg', { viewBox: `0 0 ${W} ${H}`, width: '100%', role: 'img', 'aria-label': 'Verlauf des Stromverbrauchs', style: 'max-width:100%;height:auto;display:block' });
      const id = 'pg' + Math.floor(Math.random() * 1e6);
      svg.append(S('defs', null, S('linearGradient', { id, x1: 0, y1: 0, x2: 0, y2: 1 }, S('stop', { offset: '0%', 'stop-color': 'var(--info)', 'stop-opacity': .38 }), S('stop', { offset: '100%', 'stop-color': 'var(--info)', 'stop-opacity': .02 }))));
      ticks.forEach(v => { svg.append(S('line', { x1: ml, x2: W - mr, y1: y(v), y2: y(v), stroke: 'var(--line2)', 'stroke-width': 1, 'stroke-dasharray': v === lo ? '0' : '2 4' })); const tx = S('text', { x: ml - 8, y: y(v) + 4, 'text-anchor': 'end', 'font-size': 12, fill: 'var(--ink3)' }); tx.textContent = nf(v, v % 1 ? 1 : 0) + ' W'; svg.append(tx); });
      let s = null;                                                  // Öko-Zeiten als farbige Streifen im Hintergrund
      pts.forEach((p, i) => { if (p[3] && s === null) s = p[0]; if ((!p[3] || i === pts.length - 1) && s !== null) { const e = p[3] ? p[0] + d.step : p[0]; svg.append(S('rect', { x: x(s), y: mt, width: Math.max(2, x(e) - x(s)), height: H - mt - mb, fill: 'var(--ok)', opacity: .12 })); s = null; } });
      xTicks(t0, t1).forEach(([t, l]) => { svg.append(S('line', { x1: x(t), x2: x(t), y1: H - mb, y2: H - mb + 4, stroke: 'var(--ink3)' })); const tx = S('text', { x: x(t), y: H - 10, 'text-anchor': 'middle', 'font-size': 12, fill: 'var(--ink3)' }); tx.textContent = l; svg.append(tx); });
      const xm = p => x(p[0] + d.step / 2);
      svg.append(S('path', { d: pts.map((p, i) => (i ? 'L' : 'M') + xm(p).toFixed(1) + ' ' + y(p[2]).toFixed(1)).join(' '), fill: 'none', stroke: 'var(--warn)', 'stroke-width': 1, opacity: .5 }));   // kurze Spitzen
      const line = pts.map((p, i) => (i ? 'L' : 'M') + xm(p).toFixed(1) + ' ' + y(p[1]).toFixed(1)).join(' ');
      svg.append(S('path', { d: line + ` L${xm(pts[pts.length - 1]).toFixed(1)} ${y(lo)} L${xm(pts[0]).toFixed(1)} ${y(lo)} Z`, fill: `url(#${id})` }), S('path', { d: line, fill: 'none', stroke: 'var(--info)', 'stroke-width': 2.2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
      if (d.summary) { const ya = y(d.summary.avg); svg.append(S('line', { x1: ml, x2: W - mr, y1: ya, y2: ya, stroke: 'var(--ink2)', 'stroke-width': 1, 'stroke-dasharray': '5 4', opacity: .8 })); const ta = S('text', { x: W - mr - 4, y: ya - 5, 'text-anchor': 'end', 'font-size': 12, fill: 'var(--ink2)' }); ta.textContent = 'Ø ' + W1(d.summary.avg); svg.append(ta); }
      const cur = S('line', { y1: mt, y2: H - mb, stroke: 'var(--ink2)', 'stroke-width': 1, 'stroke-dasharray': '3 3', visibility: 'hidden' }), dot = S('circle', { r: 4.5, fill: 'var(--info)', stroke: 'var(--panel)', 'stroke-width': 2, visibility: 'hidden' });
      const tip = h('div', { class: 'hint', style: 'min-height:22px' }, 'Fahre mit der Maus über das Bild oder tippe darauf, dann siehst du die Werte.');
      const over = S('rect', { x: ml, y: mt, width: W - ml - mr, height: H - mt - mb, fill: 'transparent', style: 'cursor:crosshair' });
      const move = ev => { const r = svg.getBoundingClientRect(), cx = ((ev.touches ? ev.touches[0].clientX : ev.clientX) - r.left) / r.width * W; const t = t0 + (cx - ml) / (W - ml - mr) * (t1 - t0); let b = pts[0]; for (const p of pts) if (Math.abs(p[0] + d.step / 2 - t) < Math.abs(b[0] + d.step / 2 - t)) b = p; const px = xm(b); cur.setAttribute('x1', px); cur.setAttribute('x2', px); cur.setAttribute('visibility', 'visible'); dot.setAttribute('cx', px); dot.setAttribute('cy', y(b[1])); dot.setAttribute('visibility', 'visible'); tip.textContent = fmtFull(b[0]) + ' Uhr: im Schnitt ' + W1(b[1]) + ', Spitze ' + W1(b[2]) + (b[3] ? ' · Öko-Modus war an' : '') + (b[4] ? ' · geschätzt' : ''); };
      ['mousemove', 'touchstart', 'touchmove'].forEach(n => over.addEventListener(n, move, { passive: true }));
      svg.append(cur, dot, over);
      return [svg, tip];
    }
    function hours(d) {
      const v = d.byhour, vals = v.filter(x => x != null);
      if (vals.length < 3) return null;
      const hi = Math.max(...vals), lo = Math.min(...vals), top = v.indexOf(hi), spread = hi > 0 ? (hi - lo) / hi : 0, W = 660, H = 96, bw = (W - 20) / 24;
      const svg = S('svg', { viewBox: `0 0 ${W} ${H + 20}`, width: '100%', role: 'img', 'aria-label': 'Durchschnittlicher Verbrauch nach Uhrzeit', style: 'max-width:100%;height:auto;display:block' });
      v.forEach((a, i) => {
        const bx = 10 + i * bw + 1.5;
        if (a == null) { svg.append(S('rect', { x: bx, y: H - 4, width: bw - 3, height: 4, rx: 2, fill: 'var(--line2)' })); return; }
        const bh = Math.max(3, a / hi * H), hot = spread >= 0.12 && i === top;
        const r = S('rect', { x: bx, y: H - bh, width: bw - 3, height: bh, rx: 2, fill: hot ? 'var(--warn)' : 'var(--info)', opacity: hot ? 1 : .6 }); r.append(S('title', null, i + ' Uhr: im Schnitt ' + W1(a))); svg.append(r);
      });
      [0, 6, 12, 18, 23].forEach(i => { const tx = S('text', { x: 10 + i * bw + bw / 2, y: H + 14, 'text-anchor': 'middle', 'font-size': 12, fill: 'var(--ink3)' }); tx.textContent = i + ' Uhr'; svg.append(tx); });
      const missing = v.filter(x => x == null).length;
      return h('div', { class: 'stack', style: 'gap:6px' }, h('div', { class: 'nm' }, 'Wann verbrauchst du am meisten?'), svg,
        h('div', { class: 'hint' }, (spread < 0.12 ? 'Dein Server verbraucht rund um die Uhr fast gleich viel (' + W1(lo) + ' bis ' + W1(hi) + ').' : 'Am meisten gegen ' + top + ' Uhr: im Schnitt ' + W1(hi) + ', am wenigsten ' + W1(lo) + '.') + (missing ? ' Für ' + missing + ' Uhrzeiten gibt es noch keine Werte (graue Striche).' : '') + ' Mit der Maus über einen Balken siehst du den Wert.'));
    }
    function source(d) {
      const s = d.source || {}, kids = [];
      if (s.kind === 'estimated') kids.push(h('div', { class: 'notice warn' }, h('b', null, 'Das sind Schätzwerte. '), 'Auf diesem Server wurde kein Strom-Sensor gefunden. Das Panel rechnet aus der Prozessor-Auslastung. Genau wird es mit einer smarten Steckdose (Shelly oder Tasmota, unter Einstellungen) oder wenn du unten den Wert von einem Strommessgerät einträgst.'));
      else if (!s.full) kids.push(h('div', { class: 'notice info' }, h('b', null, 'Wie genau ist das? '), 'Gemessen wird der Prozessor. Dazu kommt ein Zuschlag von ' + W1(s.base_w) + (s.base_auto ? ' (automatisch geschätzt)' : ' (dein Wert)') + ' für Mainboard, Arbeitsspeicher, Platten und Netzteil. Das kann um einige Watt danebenliegen. Zeigt dein Strommessgerät etwas anderes, gleiche es unten ab.'));
      else kids.push(h('div', { class: 'notice ok' }, h('b', null, 'Gemessen vom ganzen Server. '), 'Diese Werte kommen von der Steckdose oder einem Plattform-Sensor und sind genau.'));
      if (admin && !s.full) {
        const inp = h('input', { type: 'text', inputmode: 'decimal', placeholder: 'z. B. 42', 'aria-label': 'Wert vom Strommessgerät in Watt', style: 'max-width:110px' });
        kids.push(h('div', { class: 'row wrap', style: 'gap:8px;align-items:center' }, h('span', { class: 'hint' }, 'Mein Messgerät zeigt gerade:'), inp, h('span', { class: 'hint' }, 'Watt'),
          h('button', { class: 'btn blue sm', onclick: guardClick(async () => { try { await api('/api/eco', { calibrate_w: inp.value }); toast('Abgeglichen. Das Panel zeigt jetzt diesen Wert. Ab jetzt rechnet es damit.', 'ok'); poll(); load(); } catch (e) { fail(e); } }) }, 'Abgleichen'),
          h('span', { class: 'hint' }, 'Aktuell zeigt das Panel ' + (d.now_w != null ? W1(d.now_w) : '–') + '. Frühere Werte im Verlauf bleiben unverändert.')));
      }
      return kids;
    }
    function draw(d) {
      const tabs = h('div', { class: 'row wrap', style: 'gap:6px' }, ...[['24h', 'Letzte 24 Stunden'], ['7d', '7 Tage'], ['30d', '30 Tage'], ['90d', '90 Tage']].map(([k, t]) => h('button', { class: 'btn sm ' + (rng === k ? 'blue' : 'grey'), onclick: () => { rng = k; load(); } }, t)),
        h('label', { class: 'ck', style: 'margin-left:auto;font-size:14px' }, h('input', { type: 'checkbox', checked: zoom, onchange: e => { zoom = e.target.checked; draw(d); } }), h('span', null, 'Schwankung vergrößern')));
      const kids = [tabs];
      if (!d.points.length || d.points.length < 2) {
        kids.push(h('div', { class: 'notice info' }, 'Dafür gibt es noch zu wenige Werte. Das ServerPanel misst ab jetzt jede Minute mit und merkt sich den Verlauf. Schau in ein paar Stunden noch einmal hinein.'));
      } else {
        const s = d.summary, spanH = (Date.now() / 1000 - (d.points[0][0])) / 3600;
        kids.push(h('div', { class: 'chips' },
          d.now_w != null ? h('span', { class: 'chip info' }, 'Jetzt: ' + W1(d.now_w)) : null,
          h('span', { class: 'chip' }, 'Durchschnitt: ' + W1(s.avg)), h('span', { class: 'chip warn' }, 'Spitze: ' + W1(s.peak) + ' (' + fmtFull(s.peak_t) + ')'), h('span', { class: 'chip' }, 'Am wenigsten: ' + W1(s.min)),
          h('span', { class: 'chip info' }, 'Verbrauch in diesem Bild: ' + nf(s.kwh, 2) + ' kWh ≈ ' + nf(s.kwh * d.price, 2) + ' €'), s.eco_share > 0 ? h('span', { class: 'chip ok' }, 'Öko-Modus: ' + Math.round(s.eco_share * 100) + ' % der Zeit') : null));
        const wanted = { '24h': 24, '7d': 168, '30d': 720, '90d': 2160 }[rng];
        if (d.since && spanH < wanted * 0.9) kids.push(h('div', { class: 'hint' }, 'Hinweis: Das Panel misst erst seit ' + fmtFull(d.since) + ' Uhr (' + (spanH < 36 ? 'gut ' + Math.round(spanH) + ' Stunden' : Math.round(spanH / 24) + ' Tage') + '). Die Summe zählt nur diese Zeit, deshalb ist sie bei „30 Tage“ nicht größer als bei „24 Stunden“.'));
        kids.push(...chart(d));
        kids.push(h('div', { class: 'hint' }, 'Blaue Fläche: Durchschnitt. Orange dünne Linie: kurze Spitzen. Gestrichelt: Gesamt-Durchschnitt. Grüner Hintergrund: Der Öko-Modus war an.' + (d.est_share > 0.5 ? ' Achtung: überwiegend geschätzte Werte.' : '')));
        if (d.forecast) kids.push(h('div', { class: 'notice' }, h('b', null, 'Hochgerechnet: '), 'Bei etwa ' + W1(d.forecast.avg) + ' im Schnitt sind das ungefähr ' + nf(d.forecast.kwh_month, 0) + ' kWh ≈ ' + nf(d.forecast.kwh_month * d.price, 2) + ' € pro Monat und ' + nf(d.forecast.kwh_year, 0) + ' kWh ≈ ' + nf(d.forecast.kwh_year * d.price, 0) + ' € pro Jahr (Strompreis ' + nf(d.price, 2) + ' € pro kWh, Basis: letzte ' + (d.forecast.basis_h < 48 ? Math.round(d.forecast.basis_h) + ' Stunden' : Math.round(d.forecast.basis_h / 24) + ' Tage') + ').'));
        const hb = hours(d); if (hb) kids.push(hb);
      }
      const rs = d.reset;
      if (rs) {
        const dl = rs.after_w != null && rs.before_w != null ? rs.after_w - rs.before_w : null, eur = dl == null ? 0 : Math.abs(dl) * 720 / 1000 * d.price;
        kids.push(h('div', { class: 'notice info' }, h('b', null, 'Zurückgesetzt am ' + fmtFull(rs.t) + '. '),
          rs.before_w != null ? 'Vorher im Schnitt ' + W1(rs.before_w) + (rs.after_w != null ? ', seitdem ' + W1(rs.after_w) + '. ' : '. ') : '',
          dl == null ? (rs.after_w == null ? 'Für den Vergleich braucht das Panel mindestens eine Stunde neue Messwerte.' : 'Vor dem Zurücksetzen gab es zu wenige Werte für einen Vergleich.')
            : Math.abs(dl) < 0.3 ? 'Das ist praktisch gleich geblieben.'
            : dl < 0 ? 'Das sind ' + W1(-dl) + ' weniger, etwa ' + nf(eur, 2) + ' € im Monat gespart.' : 'Das sind ' + W1(dl) + ' mehr, etwa ' + nf(eur, 2) + ' € im Monat Mehrkosten.'));
      }
      kids.push(...source(d));
      if (admin) kids.push(h('div', { class: 'row', style: 'justify-content:flex-end' }, h('button', { class: 'btn grey sm', title: 'Löscht die gemerkten Werte, zum Beispiel nach einem Umbau. Den alten Durchschnitt merkt sich das Panel für den Vergleich.', onclick: guardClick(async () => {
        if (!await confirmBox('Verlauf zurücksetzen?', 'Alle bisher gemessenen Werte im Verlauf werden gelöscht, zum Beispiel nach einem Umbau. Den alten Durchschnitt merkt sich das ServerPanel, damit du danach siehst, wie viel besser es geworden ist. Die Summen bei „Heute bisher“ und „Gespart“ bleiben.', 'Zurücksetzen')) return;
        try { await api('/api/power/history/reset', {}); toast('Verlauf zurückgesetzt.', 'ok'); poll(); load(); } catch (e) { fail(e); }
      }) }, 'Verlauf zurücksetzen')));
      body.replaceChildren(...kids.filter(Boolean));
    }
    load();
  }  function openPower() {
    const pw = m && m.power; if (!pw || !pw.settings) return;
    const s = pw.settings, v = { price: pw.eco.price, hdd_w: s.hdd_w, base_w: s.base_w, idle_w: s.idle_w, max_w: s.max_w, plug_url: s.plug_url, plug_user: s.plug_user || '', plug_pass: '', extras: {} };
    s.extras.forEach(x => { v.extras[x.key] = x.on; });
    const inp = (label, key, hint, attrs) => h('label', { class: 'field' }, h('span', null, label), h('input', Object.assign({ type: 'text', inputmode: 'decimal', value: v[key] == null ? '' : v[key], 'aria-label': label, oninput: e => { v[key] = e.target.value; } }, attrs || {})), hint ? h('span', { class: 'hint' }, hint) : null);
    const au = s.base_auto || {};
    const noPlug = h('div', { class: 'stack' },
      inp('Zuschlag für den Rest des Servers (Watt)', 'base_w', 'Leer lassen = automatisch' + (au.w ? ' (aktuell ca. ' + nf(au.w, 0) + ' W: ' + au.text + ')' : '') + '. Gilt nur, wenn nur der Prozessor gemessen wird. Du kannst eine eigene Zahl eintragen.', { placeholder: au.w ? 'Automatisch: ca. ' + nf(au.w, 0) : 'Automatisch' }),
      h('div', { class: 'grid2', style: 'grid-template-columns:1fr 1fr' }, inp('Schätzung: Leerlauf (Watt)', 'idle_w'), inp('Schätzung: Volllast (Watt)', 'max_w')),
      h('div', { class: 'hint' }, 'Die beiden Schätzwerte gelten nur, wenn kein Sensor gefunden wurde.'));
    const plugAuth = h('div', { class: 'stack' },
      h('div', { class: 'grid2', style: 'grid-template-columns:1fr 1fr' },
        inp('Benutzername der Steckdose (nur wenn du dort ein Passwort gesetzt hast)', 'plug_user', null, { inputmode: 'text', placeholder: 'Bei Shelly meistens: admin', autocomplete: 'off' }),
        inp('Passwort der Steckdose', 'plug_pass', s.plug_pass_set ? 'Ein Passwort ist gespeichert. Feld leer lassen, dann bleibt es so.' : 'Wird nur auf dem Server gespeichert und nie wieder angezeigt.', { type: 'password', inputmode: 'text', autocomplete: 'new-password', placeholder: s.plug_pass_set ? '••••••••' : '' })));
    const body = h('div', { class: 'stack' },
      h('p', { class: 'hint' }, pw.sensors.length ? 'Gefundene Strom-Sensoren: ' + pw.sensors.join(', ') + '.' : 'Es wurde kein Strom-Sensor im Server gefunden (kein Intel-/AMD-Zähler, kein Akku). Mit einer smarten Steckdose (Shelly, Tasmota) misst du den ganzen Server genau.'),
      inp('Adresse der smarten Steckdose (Shelly oder Tasmota, optional)', 'plug_url', 'Zum Beispiel http://192.168.178.50 – misst den ganzen Server. Mit Steckdose brauchst du keine Schätzwerte, die Felder darunter verschwinden dann.', { inputmode: 'url', placeholder: 'http://192.168.178.50', oninput: e => { v.plug_url = e.target.value; syncPlug(); } }),
      plugAuth,
      h('div', { class: 'notice info' }, h('b', null, 'Stromnetz-Überwachung: '), 'Spannung, Frequenz und das sichere Herunterfahren bei Netzproblemen stellst du unter „Server“ ein. ', h('a', { href: '#/server', onclick: () => { document.querySelectorAll('dialog[open]').forEach(x => x.close()); } }, 'Dorthin wechseln')),
      h('div', { class: 'grid2', style: 'grid-template-columns:1fr 1fr' }, inp('Strompreis in € pro kWh', 'price'), inp('Ersparnis pro schlafender Festplatte (Watt)', 'hdd_w', 'Üblich sind 3 bis 6 Watt.')),
      noPlug,
      h('div', { class: 'hint', style: 'margin-top:4px' }, 'Zusätzliche Sparmaßnahmen im Öko-Modus (Prozessor-Energiesparen und Festplatten-Schlaf sind immer dabei):'),
      ...s.extras.map(x => h('label', { class: 'ck', title: x.avail ? '' : 'Gibt es auf diesem Server nicht.' }, h('input', { type: 'checkbox', checked: !!v.extras[x.key] && x.avail, disabled: !x.avail, onchange: e => { v.extras[x.key] = e.target.checked; } }),
        h('span', null, h('b', null, x.label), ' (Risiko: ' + x.risk + ') – ' + x.text + (x.avail ? '' : ' [auf diesem Server nicht möglich]')))),);
    function syncPlug() { noPlug.style.display = (v.plug_url || '').trim() ? 'none' : ''; }
    syncPlug();
    const d = dialog('Strom und Öko-Modus', body, [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), h('button', { class: 'btn go', onclick: async () => {
      const num = k => v[k] == null ? '' : String(v[k]).replace(',', '.');
      try { await api('/api/eco', { extras: v.extras, price: num('price'), hdd_w: num('hdd_w'), base_w: num('base_w'), idle_w: num('idle_w'), max_w: num('max_w'), plug_url: (v.plug_url || '').trim(), plug_user: v.plug_user, plug_pass: v.plug_pass }); d.close(); toast('Gespeichert.', 'ok'); poll(); } catch (e) { fail(e); }
    } }, 'Speichern')]);
  }
  // Netzstabilität: kurz und einfach. Oben der Zustand, darunter die Prognose und eine kleine Kurve. Alles Weitere steht unter „Details“.
  let gridOn = false;
  const gStat = h('div', { class: 'row wrap', style: 'gap:12px;align-items:center' }), gForecast = h('div', { class: 'stack', style: 'gap:3px' }), gChartBox = h('div'),
    gDet = h('div', { class: 'stack advb', style: 'gap:10px' }), gHowBody = h('div', { class: 'stack advb', style: 'gap:8px' });
  // Aufgeklappt oder zu: Der Wunsch des Nutzers wird gemerkt (auch über ein Neuladen der Seite) und bei jedem Aktualisieren wiederhergestellt, egal was die Seite zwischendurch tut.
  const gOpen = {};
  const gOpenSave = () => {};
  const gSum = (text, key, box) => h('summary', { onclick: () => { gOpen[key] = !box.open; gOpenSave(); } }, text);   // beim Klick: der neue Zustand ist das Gegenteil des jetzigen
  const gHow = h('details', { class: 'adv', open: !!gOpen.how });
  gHow.append(gSum('So funktioniert es', 'how', gHow), gHowBody);
  const gOuter = h('details', { class: 'adv', open: !!gOpen.det });
  gOuter.append(gSum('Details', 'det', gOuter), gDet);
  let gDetSig = '', gDetKv = {};
  const gridPlate = h('div', { class: 'plate s12', id: 'p-grid' }, h('div', { class: 'pt' }, 'Netzstabilität', admin ? h('span', { class: 'r' }, h('a', { class: 'btn grey sm', href: '#/server' }, 'Einstellungen')) : null),
    h('div', { class: 'stack', style: 'gap:14px' }, h('div', { class: 'grid2', style: 'grid-template-columns:1fr 1.5fr;gap:26px;align-items:center' }, h('div', { class: 'stack', style: 'gap:10px' }, gStat, gForecast), gChartBox),
      gOuter));
  const EVT = { einbruch: 'Spannungseinbruch', sprung: 'Spannungssprung', frequenz: 'Frequenz auffällig', 'frequenz-sinkt': 'Frequenz sinkt', absinken: 'Spannung sinkt', rauschen: 'Spannung unruhig', aussetzer: 'Steckdose war kurz weg', ueberspannung: 'Überspannung', ansteigen: 'Spannung steigt', 'frequenz-steigt': 'Frequenz steigt', abweichung: 'Abweichung vom Normalwert' };
  function gridSvg(gr) {
    const pts = (gr.series || []).filter(p => p[1] != null);
    if (pts.length < 3) return h('div', { class: 'hint' }, 'Die Kurve füllt sich gerade (alle 5 Sekunden kommt ein Punkt dazu).');
    const W = 600, H = 150, past = 600, fut = 120, T = past + fut, lim = gr.v_crit, vnow = pts[pts.length - 1][1], base = (gr.learn && gr.learn.ref) || gr.base || 230, vs = pts.map(p => p[1]);
    const vhi = gr.v_hi || 253, lo = Math.min(lim - 8, Math.min(...vs) - 4), hi = Math.max(base + 12, Math.max(...vs) + 4, Math.max(...vs) > base + 8 ? vhi + 4 : 0);
    const X = sec => (past + sec) / T * W, Y = v => H - 6 - (v - lo) / (hi - lo) * (H - 14);
    const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', role: 'img', 'aria-label': 'Spannung der letzten 10 Minuten mit Hochrechnung' });
    const ln = (x1, y1, x2, y2, col, dash, w) => { const l = svgEl('line', { x1, y1, x2, y2, 'vector-effect': 'non-scaling-stroke' }); l.style.stroke = col; l.style.strokeWidth = w || '1'; if (dash) l.style.strokeDasharray = dash; return l; };
    svg.append(ln(0, Y(base), W, Y(base), 'var(--line2)'), ln(X(0), 0, X(0), H, 'var(--line)', '3 3'), ln(0, Y(lim), W, Y(lim), 'var(--bad)', '6 4', '1.5'));
    if (vhi <= hi) svg.append(ln(0, Y(vhi), W, Y(vhi), 'var(--bad)', '6 4', '1.5'));
    const pl = svgEl('polyline', { points: pts.map(p => X(p[0]).toFixed(1) + ',' + Y(p[1]).toFixed(1)).join(' '), fill: 'none', 'vector-effect': 'non-scaling-stroke', 'stroke-linejoin': 'round' });
    pl.style.stroke = 'var(--info)'; pl.style.strokeWidth = '2.4'; svg.append(pl);
    const tr = gr.trend_v || 0, fcz = gr.forecast || {}, dots = [];
    if (fcz.eta != null && tr > 0.02 && vnow < vhi) {                   // Hochrechnung nach oben (nur bei einer echten Prognose)
      const secEnd = Math.min(fut, (hi - vnow) / tr);
      svg.append(ln(X(0), Y(vnow), X(secEnd), Y(vnow + tr * secEnd), 'var(--warn)', '2 4', '2.2'));
      const cross = (vhi - vnow) / tr;
      if (cross > 0 && cross <= fut && vhi <= hi) dots.push([X(cross), Y(vhi)]);
    }
    if (fcz.eta != null && tr < -0.02) {                                // Hochrechnung nach unten
      const secEnd = tr * fut + vnow < lo ? (lo - vnow) / tr : fut;
      svg.append(ln(X(0), Y(vnow), X(secEnd), Y(vnow + tr * secEnd), 'var(--warn)', '2 4', '2.2'));
      const cross = (lim - vnow) / tr;
      if (cross > 0 && cross <= fut) dots.push([X(cross), Y(lim)]);
    }
    // Beschriftung und Punkte als normale Elemente über der Kurve: im gestreckten SVG würden sie verzerrt aussehen
    const pct = (x, tot) => (x / tot * 100).toFixed(1) + '%';
    const lab = (t, st) => h('span', { class: 'ax', style: st }, t);
    return h('div', { class: 'chart', style: 'height:110px' }, svg,
      lab('Grenze ' + nf(lim, 0) + ' V', 'right:6px;top:calc(' + pct(Y(lim), H) + ' - 16px)'),
      vhi <= hi ? lab('Obergrenze ' + nf(vhi, 0) + ' V', 'right:6px;top:calc(' + pct(Y(vhi), H) + ' - 16px)') : lab(nf(hi, 0) + ' V', 'top:0;left:4px'),
      lab('vor 10 Min', 'bottom:0;left:4px'), lab('jetzt', 'bottom:0;left:calc(' + pct(X(0), W) + ' - 4px);transform:translateX(-100%)'), lab('Hochrechnung', 'bottom:0;right:6px'),
      ...dots.map(([x, y]) => h('span', { style: 'position:absolute;width:10px;height:10px;border-radius:50%;background:var(--bad);left:' + pct(x, W) + ';top:' + pct(y, H) + ';transform:translate(-50%,-50%)' })));
  }
  function drawGrid(gr) {
    if (!gr || gr.mode === 'off') return;
    const fc = gr.forecast || {}, st = gr.state, risk = fc.risk || 0;
    const kind = st === 'countdown' ? 'bad' : st === 'warn' || risk >= 35 ? 'warn' : 'ok';
    const sub = [gr.has_v ? nf(gr.v, 0) + ' V' + (gr.hz ? ' · ' + nf(gr.hz, 2) + ' Hz' : '') : null, gr.stability != null ? gr.stability + ' % ruhig' : null].filter(Boolean).join(' · ');
    gStat.replaceChildren(lamp(kind), h('b', { style: 'font-size:22px;line-height:1.1' }, st === 'countdown' ? 'Gefahr' : st === 'warn' ? 'Unruhig' : risk >= 35 ? 'Wird schwächer' : 'Stabil'), h('span', { class: 'hint' }, sub));
    const nodes = [], dur = sec => sec >= 90 ? Math.round(sec / 60) + ' Min' : sec + ' Sek', clock = t => new Date(t * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    const sure = fc.conf == null ? '' : ' · Sicherheit ' + (fc.conf >= 75 ? 'hoch' : fc.conf >= 40 ? 'mittel' : 'niedrig');
    if (fc.eta != null) {
      nodes.push(h('div', { class: 'nm' }, 'Prognose: Grenze in etwa ' + dur(fc.eta)));
      nodes.push(h('div', { class: 'hint' }, fc.what === 'Spannung'
        ? (fc.dir === 'up' ? 'Spannung steigt um ' + nf(gr.trend_v, 2) + ' V/s, Obergrenze ' + nf(gr.v_hi, 0) + ' V' : 'Spannung sinkt um ' + nf(-gr.trend_v, 2) + ' V/s, Grenze ' + nf(gr.v_crit, 0) + ' V') + ' · gegen ' + clock(gr.eta_at) + ' Uhr' + sure
        : 'Frequenz ' + (fc.dir === 'up' ? 'steigt' : 'sinkt') + ' um ' + nf(Math.abs(gr.hz_trend) * 60, 2) + ' Hz pro Minute · gegen ' + clock(gr.eta_at) + ' Uhr'));
    } else nodes.push(h('div', { class: 'nm' }, risk >= 35 ? 'Prognose: angespannt, kein klarer Trend' : 'Prognose: kein Ausfall in Sicht'));
    if (fc.pattern) nodes.push(h('div', { class: 'notice warn', style: 'padding:6px 10px' }, h('b', null, 'Muster erkannt: '), 'wie vor einer früheren Abschaltung'));
    gForecast.replaceChildren(...nodes);
    gChartBox.replaceChildren(gridSvg(gr));
    const dur2 = d => d >= 90 ? Math.round(d / 60) + ' Min' : Math.round(d) + ' s';
    const kvp = [];
    if (gr.stability != null) kvp.push(['Stabilität (24 Std)', gr.stability + ' % ruhig, ' + gr.bad_min + ' unruhige Minuten']);
    if (gr.learn && gr.learn.ready) kvp.push(['Normal bei dir', nf(gr.learn.ref, 0) + ' V ± ' + nf(gr.learn.sigma, 1)]);
    kvp.push(['Gelernt', (gr.learn ? gr.learn.hours : 0) + ' von 24 Stunden']);
    kvp.push(['Letzte Auffälligkeit', gr.last_event ? (EVT[gr.last_event[1]] || gr.last_event[1]) + ', ' + ago(gr.last_event[0]) : 'keine seit dem Start']);
    if (gr.ups) kvp.push(['USV', /OB|LB/.test(gr.ups) ? 'läuft auf Batterie' : 'Netzbetrieb']);
    const ddm = {};
    const det = [h('dl', { class: 'kv' }, ...kvp.flatMap(([k, v]) => { ddm[k] = h('dd', null, v); return [h('dt', null, k), ddm[k]]; }))];
    const pl = (gr.patterns || []).filter(p => p.n >= 2 || p.bad);
    if (pl.length) det.push(h('div', { class: 'nm' }, 'Erkannte Muster'), h('table', { class: 'tbl' }, h('thead', null, h('tr', null, h('th', null, 'Muster'), h('th', null, 'Stärke'), h('th', null, 'Wie oft'), h('th', null, 'Urteil'))),
      h('tbody', null, ...pl.map(p => h('tr', null,
        h('td', null, p.name.replace(/\s*\(.*?\)/g, '').replace(/, typisch:.*$/, '')),
        h('td', null, nf(p.A, 0) + ' V, ' + dur2(p.D)),
        h('td', null, p.n + '×' + (p.hours.length ? ', um ' + p.hours.join('/') + ' Uhr' : '') + (p.every ? ', alle ' + (p.every >= 5400 ? nf(p.every / 3600, 1) + ' Std' : Math.round(p.every / 60) + ' Min') : '') + (p.bad ? ', ' + p.bad + '× vor Abschaltung' : '')),
        h('td', null, h('span', { class: 'chip ' + (p.state === 'gefährlich' ? 'bad' : p.state === 'harmlos' ? 'ok' : 'warn'), style: 'font-size:12px;padding:1px 8px' }, p.state)))))));
    if (gOuter.open !== !!gOpen.det) gOuter.open = !!gOpen.det;       // so wie der Nutzer es zuletzt gewollt hat
    if (gHow.open !== !!gOpen.how) gHow.open = !!gOpen.how;
    gHowBody.replaceChildren(h('div', { class: 'hint' }, 'Eine Gerade und eine Kurve durch die letzten Sekunden zeigen, wann die Grenze erreicht wird. Das ist eine Hochrechnung, kein Versprechen. Ein plötzlicher Ausfall lässt sich nicht vorhersagen.'),
      ...(gr.training ? [h('div', { class: 'hint' }, 'Vortraining: ' + gr.training.text)] : []));
    det.push(gHow);
    const sig = JSON.stringify([kvp.map(x => x[0]), pl, !!gr.training]);   // nur neu aufbauen, wenn sich die Muster oder die Zeilen ändern. Die Werte werden an Ort und Stelle ausgetauscht: so bleibt der Text beim Lesen ruhig und markierbar
    if (sig !== gDetSig) { gDetSig = sig; gDetKv = ddm; gDet.replaceChildren(...det); }
    else kvp.forEach(([k, v]) => { const d = gDetKv[k]; if (d && d.textContent !== v) d.textContent = v; });
  }
  // NAS-Speicher: Platz insgesamt und wie viel jeder Benutzer belegt
  let nasOn = false;
  const nStat = h('div', { class: 'stack', style: 'gap:8px' }), nUsers = h('div', { class: 'stack', style: 'gap:10px' });
  const nasScan = admin ? h('button', { class: 'btn grey sm', onclick: guardClick(async () => { try { await api('/api/nas/usage/scan', {}); toast('Die Belegung wird berechnet. Bei vielen Dateien dauert das ein paar Minuten.', 'ok'); } catch (e) { fail(e); } }) }, 'Neu berechnen') : null;
  const nasPlate = h('div', { class: 'plate s12', id: 'p-nas' }, h('div', { class: 'pt' }, 'NAS-Speicher', h('span', { class: 'r row', style: 'gap:8px' }, nasScan, admin ? h('a', { class: 'btn grey sm', href: '#/nas' }, 'NAS') : null)),
    h('div', { class: 'grid2', style: 'grid-template-columns:1fr 1.6fr;gap:26px;align-items:start' }, nStat, nUsers));
  function drawNas(nb) {
    if (!nb) return;
    const used = Math.max(0, nb.total - nb.free), pct = nb.total ? used / nb.total * 100 : 0, ch = (cls, t) => h('span', { class: 'chip ' + cls }, t);
    const lv = nb.level === 'raid5' ? 'RAID 5' : nb.level === 'raid1' ? 'Spiegel' : 'NAS';
    nStat.replaceChildren(h('div', { class: 'rd' }, h('span', { class: 'big' }, nb.mounted ? fmtB(nb.free) : '–'), h('span', { class: 'unit' }, 'frei')),
      h('div', { class: 'hint' }, nb.mounted ? 'von ' + fmtB(nb.total) + ' · ' + fmtB(used) + ' belegt' : 'Der Speicher ist nicht eingebunden.'), healthBar(pct, pct > 90 ? 'bad' : pct > 75 ? 'warn' : 'ok'),
      h('div', { class: 'chips' }, ch('', lv), !nb.mounted ? ch('bad', 'nicht eingebunden') : nb.degraded ? ch('bad', 'Eine Platte fehlt') : nb.pct != null ? ch('info', (nb.growing ? 'wächst · ' : 'Abgleich ') + nf(nb.pct, 0) + ' %' + (nb.eta ? ' · noch ' + fmtDur(nb.eta) : '')) : ch('ok', 'gesund')));
    const us = nb.usage || {}, rows = (us.users || []), mx = nb.total || 1;
    const bar = (v, cls) => h('div', { class: 'hbar ' + (cls || 'ok') }, h('i', { style: 'width:' + (v > 0 ? Math.max(2, v / mx * 100) : 0) + '%' }));
    nUsers.replaceChildren(...(rows.length ? rows.map(u => h('div', null, h('div', { class: 'row', style: 'justify-content:space-between;gap:12px' }, h('b', null, u.name), h('span', null, fmtB(u.total) + (u.total ? ' ' : ''), u.total ? h('span', { class: 'hint' }, '(privat ' + fmtB(u.private) + ', Freigaben ' + fmtB(u.shared) + ')') : null)), bar(u.total))) : [h('div', { class: 'hint' }, 'Noch keine NAS-Benutzer.')]),
      ...(us.other > 0 ? [h('div', null, h('div', { class: 'row', style: 'justify-content:space-between;gap:12px' }, h('span', null, 'Sonstiges'), h('span', null, fmtB(us.other))), bar(us.other, '')), h('div', { class: 'hint' }, 'Sonstiges: Dateien, die keinem NAS-Benutzer gehören (zum Beispiel vom System oder von gelöschten Benutzern).')] : []),
      h('div', { class: 'hint' }, us.scanning ? 'Die Belegung wird gerade berechnet …' : us.t ? 'Belegung berechnet ' + ago(us.t) + '. Sie wird nur bei laufenden Platten aufgefrischt, damit sie nicht aufwachen. Mit „Neu berechnen“ geht es sofort.' : 'Noch nicht berechnet. Klicke auf „Neu berechnen“.'));
  }
  // Prozesse
  const procBody = h('tbody'), sortCpu = h('button', { class: 'btn sm blue', onclick: () => { sortBy = 'cpu'; draw(); } }, 'Nach Prozessor'), sortMem = h('button', { class: 'btn sm grey', onclick: () => { sortBy = 'mem'; draw(); } }, 'Nach Speicher');
  const procPlate = h('div', { class: 'plate s12' }, h('div', { class: 'pt' }, 'Was gerade am meisten arbeitet', h('span', { class: 'r row', style: 'gap:8px' }, sortCpu, sortMem)),
    h('table', { class: 'tbl' }, h('thead', null, h('tr', null, h('th', null, 'Programm'), h('th', { class: 'hide-s' }, 'Benutzer'), h('th', null, 'Prozessor'), h('th', { class: 'r' }, 'Speicher'))), procBody));

  // ---- Überwachung (eigene Wächter) und Anordnung der Startseite
  const TITLES = { watch: 'Überwachung', cpu: 'Prozessor', ram: 'Arbeitsspeicher', hist: 'Verlauf', net: 'Netzwerk', temp: 'Temperatur', disk: 'Festplatten (Platz)', health: 'Festplatten-Zustand', pwr: 'Strom', grid: 'Netzstabilität', nas: 'NAS-Speicher', proc: 'Prozesse' };
  const DEFAULT_SIZE = { watch: 12, cpu: 7, ram: 5, hist: 8, net: 4, temp: 5, disk: 7, health: 12, pwr: 12, grid: 12, nas: 12, proc: 12 };
  const SIZE_NAMES = [[0, 'Standard'], [4, 'Klein (⅓)'], [6, 'Mittel (½)'], [8, 'Groß (⅔)'], [12, 'Ganze Breite']];
  const PRESETS = [['Standard', {}], ['Kompakt: zwei nebeneinander', { watch: 12, cpu: 6, ram: 6, hist: 12, net: 6, temp: 6, disk: 6, health: 6, pwr: 6, grid: 6, nas: 6, proc: 12 }], ['Alles untereinander', { watch: 12, cpu: 12, ram: 12, hist: 12, net: 12, temp: 12, disk: 12, health: 12, pwr: 12, grid: 12, nas: 12, proc: 12 }]];
  const KINDS = [['port', 'Port eines Servers'], ['http', 'Webseite'], ['service', 'Dienst (systemd)'], ['process', 'Programm']];
  const kindsNow = () => KINDS.concat(S.me.games ? [['game', 'Spiele-Server']] : []);
  const KIND_TXT = { port: 'Server-Port', http: 'Webseite', service: 'Dienst', process: 'Programm', game: 'Spiele-Server' };
  const DEFAULT_ORDER = ['watch', 'cpu', 'ram', 'hist', 'net', 'temp', 'disk', 'health', 'pwr', 'grid', 'nas', 'proc'];
  let W = { items: [], now: 0, max: 40, layout: { order: DEFAULT_ORDER.slice(), hidden: [], sizes: {} } }, editMode = false, layoutSig = '';
  const strip = x => { const o = { id: x.id, name: x.name, kind: x.kind }; for (const k of ['host', 'port', 'url', 'target']) if (x[k] != null) o[k] = x[k]; o.notify = x.notify !== false; return o; };
  const sinceTxt = s => { const d = Math.max(0, (W.now || Math.floor(Date.now() / 1000)) - s); return d < 60 ? 'gerade eben' : fmtDur(d); };
  const wBox = h('div', { class: 'wgrid' });
  const addBtn = h('button', { class: 'btn blue sm', onclick: () => openWatch(null) }, icon('plus'), 'Hinzufügen');
  const watchPlate = h('div', { class: 'plate s12', id: 'p-watch' }, h('div', { class: 'pt' }, 'Überwachung', admin ? h('span', { class: 'r row', style: 'gap:8px' }, addBtn) : null), wBox);
  // Festplatten-Zustand (SMART)
  const hlBox = h('div', { class: 'stack', style: 'gap:14px' });
  const hlGo = h('a', { class: 'btn grey sm', href: '#/disks' }, 'Alle Details');
  const healthPlate = h('div', { class: 'plate s12', id: 'p-health' }, h('div', { class: 'pt' }, 'Festplatten-Zustand', h('span', { class: 'r' }, hlGo)), hlBox);
  const plates = { watch: watchPlate, cpu: cpuPlate, ram: ramPlate, hist: histPlate, net: netPlate, temp: tempPlate, disk: diskPlate, health: healthPlate, pwr: pwrPlate, grid: gridPlate, nas: nasPlate, proc: procPlate };
  Object.keys(plates).forEach(k => plates[k].dataset.lid = k);
  const gridEl = h('div', { class: 'grid' });
  const arrBtn = h('button', { class: 'btn grey sm', onclick: () => openArrange() }, icon('edit'), 'Startseite anpassen');
  if (admin) hd.append(h('div', { class: 'row', style: 'gap:8px' }, arrBtn));
  async function saveLayout() { try { const r = await api('/api/layout/save', W.layout); W.layout = r.layout; layoutSig = JSON.stringify(W.layout); } catch (e) { fail(e); } }
  function moveIn(arr, id, d) { const i = arr.indexOf(id), j = i + d; if (i < 0 || j < 0 || j >= arr.length) return false; arr.splice(i, 1); arr.splice(j, 0, id); return true; }
  function moveBefore(arr, id, target) { if (id === target) return false; const i = arr.indexOf(id); if (i < 0 || arr.indexOf(target) < 0) return false; arr.splice(i, 1); arr.splice(arr.indexOf(target), 0, id); return true; }
  const sizeOf = id => (W.layout.sizes || {})[id] || DEFAULT_SIZE[id];
  function arrange() {
    const { order, hidden } = W.layout; const nodes = [];
    order.forEach(id => {
      const p = plates[id]; if (!p) return;
      if (hidden.includes(id) || (id === 'watch' && !admin && !W.items.length) || (id === 'health' && !admin) || (id === 'grid' && !gridOn) || (id === 'nas' && !nasOn)) return;
      ['s4', 's5', 's6', 's7', 's8', 's12'].forEach(c => p.classList.remove(c)); p.classList.add('s' + sizeOf(id));
      nodes.push(p);
    });
    gridEl.replaceChildren(...nodes);
  }
  // Anpassen: Reihenfolge, Größe und Sichtbarkeit aller Bausteine in einer übersichtlichen Liste (wirkt sofort)
  function openArrange() {
    const list = h('div', { class: 'stack', style: 'gap:8px' });
    let dragId = null;
    const apply = async () => { await saveLayout(); arrange(); fill(); };
    function fill() {
      const { order, hidden } = W.layout, sizes = W.layout.sizes || {};
      list.replaceChildren(...order.map((id, idx) => {
        const hid = hidden.includes(id);
        const sel = h('select', { 'aria-label': 'Breite: ' + TITLES[id], onchange: async e => { const v = +e.target.value; const s = Object.assign({}, W.layout.sizes || {}); if (v) s[id] = v; else delete s[id]; W.layout.sizes = s; await apply(); } },
          ...SIZE_NAMES.map(([v, t]) => h('option', { value: v, selected: (sizes[id] || 0) === v }, v === 0 ? 'Standard (' + DEFAULT_SIZE[id] + '/12)' : t)));
        const row = h('div', { class: 'row arrrow', draggable: true, style: hid ? 'opacity:.55' : '' },
          h('span', { class: 'hint', title: 'Zum Verschieben ziehen' }, '⠿'), h('span', { class: 'nm grow' }, TITLES[id], id === 'grid' && !gridOn ? h('span', { class: 'hint' }, 'Erst unter „Server“ einrichten, dann erscheint sie') : null),
          h('span', { class: 'arrctl' }, sel,
          h('button', { class: 'btn grey sm ib', type: 'button', 'aria-label': 'Nach oben: ' + TITLES[id], disabled: idx === 0, onclick: async () => { if (moveIn(W.layout.order, id, -1)) await apply(); } }, icon('up')),
          h('button', { class: 'btn grey sm ib', type: 'button', 'aria-label': 'Nach unten: ' + TITLES[id], disabled: idx === order.length - 1, onclick: async () => { if (moveIn(W.layout.order, id, 1)) await apply(); } }, icon('down')),
          h('button', { class: 'btn grey sm ib', type: 'button', 'aria-label': (hid ? 'Einblenden: ' : 'Ausblenden: ') + TITLES[id], title: hid ? 'Einblenden' : 'Ausblenden', onclick: async () => { const s = new Set(W.layout.hidden); hid ? s.delete(id) : s.add(id); W.layout.hidden = [...s]; await apply(); } }, icon(hid ? 'eyeoff' : 'eye'))));
        row.addEventListener('dragstart', e => { dragId = id; e.dataTransfer.effectAllowed = 'move'; try { e.dataTransfer.setData('text/plain', id); } catch (x) { /* ok */ } });
        row.addEventListener('dragover', e => { if (dragId) e.preventDefault(); });
        row.addEventListener('drop', async e => { e.preventDefault(); const from = dragId; dragId = null; if (from && moveBefore(W.layout.order, from, id)) await apply(); });
        return row;
      }));
    }
    const presets = h('div', { class: 'chips' }, ...PRESETS.map(([t, s]) => h('button', { class: 'btn grey sm', type: 'button', onclick: async () => { W.layout.sizes = Object.assign({}, s); await apply(); } }, t)));
    const d = dialog('Startseite anpassen', h('div', { class: 'stack' },
      h('p', { class: 'hint' }, 'Hier bestimmst du, welche Karten auf der Startseite sind, in welcher Reihenfolge und wie breit. Alles wirkt sofort. Ziehe eine Zeile mit der Maus oder nimm die Pfeile.'),
      h('div', { class: 'hint' }, 'Vorlagen für die Breite:'), presets, list), [
      h('button', { class: 'btn grey', onclick: async () => { W.layout = { order: DEFAULT_ORDER.slice(), hidden: [], sizes: {} }; await apply(); } }, 'Alles zurücksetzen'),
      h('button', { class: 'btn go', onclick: () => d.close() }, 'Fertig')]);
    fill();
  }
  let dragW = null;
  gridEl.addEventListener('dragover', e => { if (dragW) e.preventDefault(); });
  gridEl.addEventListener('drop', async e => {
    e.preventDefault();
    if (!dragW) return;
    const c = e.target.closest('.wcard'); const from = dragW; dragW = null;
    if (!c) return; const ids = W.items.map(x => x.id);
    if (moveBefore(ids, from, c.dataset.wid)) { W.items = ids.map(i => W.items.find(x => x.id === i)); await persistItems(W.items); }
  });
  gridEl.addEventListener('dragend', () => { dragW = null; });

  async function persistItems(items) {
    try { await api('/api/watches/save', { items: items.map(strip) }); await loadW(); } catch (e) { fail(e); loadW(); }
  }
  async function loadW() {
    const r = await api('/api/watches'); W = r; const sig = JSON.stringify(r.layout);
    if (sig !== layoutSig && !editMode) { layoutSig = sig; arrange(); } else if (!layoutSig) layoutSig = sig;
    if (!editMode) renderWatch();
  }
  function card(it, i) {
    const ks = { ok: 'ok', warn: 'warn', bad: 'bad', wait: '' }[it.state] || '';
    const st = it.state === 'ok' ? (it.kind === 'game' && it.msg ? it.msg : 'online' + (it.ms ? ' · ' + it.ms + ' ms' : '')) : it.state === 'bad' ? 'offline' : it.state === 'warn' ? 'prüfe noch einmal …' : 'wird geprüft …';
    const since = (it.state === 'ok' || it.state === 'bad') && it.since ? 'seit ' + sinceTxt(it.since) : '';
    const tools = [];
    if (admin) {
      tools.push(h('button', { class: 'btn grey sm ib', type: 'button', 'aria-label': 'Nach vorn: ' + it.name, disabled: i === 0, onclick: async () => { const ids = W.items.map(x => x.id); moveIn(ids, it.id, -1); W.items = ids.map(k => W.items.find(x => x.id === k)); await persistItems(W.items); renderWatch(); } }, icon('up')),
        h('button', { class: 'btn grey sm ib', type: 'button', 'aria-label': 'Nach hinten: ' + it.name, disabled: i === W.items.length - 1, onclick: async () => { const ids = W.items.map(x => x.id); moveIn(ids, it.id, 1); W.items = ids.map(k => W.items.find(x => x.id === k)); await persistItems(W.items); renderWatch(); } }, icon('down')),
        h('button', { class: 'btn grey sm ib', type: 'button', 'aria-label': 'Bearbeiten: ' + it.name, title: 'Bearbeiten', onclick: () => openWatch(it) }, icon('edit')));
    }
    const c = h('div', { class: 'wcard ' + it.state, 'data-wid': it.id, draggable: admin },
      lamp(ks), h('div', { class: 'grow', style: 'min-width:0' }, h('div', { class: 'nm' }, it.name), h('div', { class: 'hint wt' }, it.target_text || KIND_TXT[it.kind]),
        h('div', { class: 'wstate ' + ks }, st), since ? h('div', { class: 'hint' }, since) : null, it.state === 'bad' && it.msg ? h('div', { class: 'hint' }, it.msg) : null, admin && it.notify === false ? h('div', { class: 'hint' }, 'keine Telegram-Meldung') : null),
      tools.length ? h('div', { class: 'wtools' }, tools) : null);
    c.addEventListener('dragstart', e => { if (!admin) return; e.stopPropagation(); dragW = it.id; e.dataTransfer.effectAllowed = 'move'; try { e.dataTransfer.setData('text/plain', it.id); } catch (x) { /* ok */ } });
    return c;
  }
  function renderWatch() {
    addBtn.disabled = W.items.length >= W.max;
    if (!W.items.length) { wBox.replaceChildren(admin ? h('div', { class: 'notice', style: 'grid-column:1/-1' }, h('b', null, 'Noch nichts überwacht. '), 'Lege einen Wächter an für den Port eines Servers, eine Webseite, einen Dienst oder ein Programm. Die Karte zeigt dann sofort, ob alles online ist.') : h('span', { class: 'hint' }, 'Keine Einträge.')); return; }
    wBox.replaceChildren(...W.items.map(card));
  }
  async function openWatch(it) {
    const isNew = !it, v = it ? Object.assign({}, it) : { name: '', kind: 'port', host: '', port: '', url: 'https://', target: '', notify: true };
    let ports = null, res = h('div');
    const name = h('input', { type: 'text', maxlength: 40, value: v.name, placeholder: 'z. B. Webserver', 'aria-label': 'Name', oninput: e => { v.name = e.target.value; } });
    const kindSel = h('select', { 'aria-label': 'Was soll überwacht werden?', onchange: () => { v.kind = kindSel.value; res.replaceChildren(); fields(); } }, ...kindsNow().map(([k, t]) => h('option', { value: k, selected: v.kind === k }, t)));
    const fbox = h('div', { class: 'stack' });
    const inp = (label, key, attrs) => h('label', { class: 'field' }, h('span', null, label), h('input', Object.assign({ type: 'text', value: v[key] == null ? '' : v[key], 'aria-label': label, oninput: e => { v[key] = e.target.value; } }, attrs || {})));
    function fields() {
      if (v.kind === 'port') {
        fbox.replaceChildren(h('div', { class: 'grid2' }, inp('Server (leer = dieser Server)', 'host', { placeholder: '192.168.1.20 oder meinserver.local' }), inp('Port', 'port', { type: 'number', min: 1, max: 65535, placeholder: '22' })),
          ports && ports.length ? h('div', null, h('div', { class: 'hint', style: 'margin-bottom:6px' }, 'Offene Ports auf diesem Server (zum Anklicken):'), h('div', { class: 'chips' }, ...ports.map(p => h('button', { class: 'chip info pbtn', type: 'button', onclick: () => { v.port = p.port; if (!v.host) v.host = ''; if (!name.value.trim()) { name.value = p.program || ('Port ' + p.port); v.name = name.value; } fields(); } }, p.port + (p.program ? ' · ' + p.program : ''))))) : null);
      } else if (v.kind === 'http') fbox.replaceChildren(inp('Adresse der Webseite', 'url', { placeholder: 'https://meinserver.local:8080' }), h('div', { class: 'hint' }, 'Online heißt: Die Seite antwortet mit einem Erfolgscode. Selbst ausgestellte Zertifikate sind erlaubt.'));
      else if (v.kind === 'service') fbox.replaceChildren(inp('Name des Dienstes', 'target', { placeholder: 'nginx', list: 'svc-list' }), h('datalist', { id: 'svc-list' }, ...(svcNames || []).map(n => h('option', { value: n }))), h('div', { class: 'hint' }, 'Wie in der Liste unter Dienste, zum Beispiel nginx oder ssh.'));
      else if (v.kind === 'game') fbox.replaceChildren(h('label', { class: 'field' }, h('span', null, 'Welcher Spiele-Server?'), (() => { const sel = h('select', { 'aria-label': 'Spiele-Server', onchange: () => { v.target = sel.value; const g = (gms || []).find(x => x.id === sel.value); if (g && !name.value.trim()) { name.value = v.name = g.name; } } }, ...(gms || []).map(g => h('option', { value: g.id }, g.name))); if (!v.target && gms && gms[0]) { v.target = gms[0].id; if (!name.value.trim()) { name.value = v.name = gms[0].name; } } sel.value = v.target || ''; return sel; })()),
        h('div', { class: 'hint' }, gms && !gms.length ? 'Es gibt noch keinen Spiele-Server.' : 'Die Karte zeigt live, was der Server gerade macht (startet, läuft mit Spielerzahl, Standby, aus). Ein ausgeschalteter oder abgestürzter Server zählt als offline.'));
      else fbox.replaceChildren(inp('Name des Programms', 'target', { placeholder: 'nginx' }), h('div', { class: 'hint' }, 'Online heißt: Das Programm läuft gerade. Der Name wie in der Prozessliste auf der Startseite.'));
    }
    let svcNames = null, gms = null;
    const collect = () => { const o = { id: it && it.id, name: (v.name || '').trim(), kind: v.kind, notify: v.notify !== false }; if (v.kind === 'port') { o.host = (v.host || '').trim() || '127.0.0.1'; o.port = v.port === '' ? '' : +v.port; } else if (v.kind === 'http') o.url = (v.url || '').trim(); else o.target = (v.target || '').trim(); return o; };
    const body = h('div', { class: 'stack' }, h('label', { class: 'field' }, h('span', null, 'Name auf der Karte'), name), h('label', { class: 'field' }, h('span', null, 'Was soll überwacht werden?'), kindSel), fbox,
      h('label', { class: 'ck' }, h('input', { type: 'checkbox', checked: v.notify !== false, onchange: e => { v.notify = e.target.checked; } }), h('span', null, 'Bei Ausfall per Telegram melden (wenn eingerichtet)')), res);
    const testBtn = h('button', { class: 'btn grey', onclick: async () => {
      res.replaceChildren(h('div', { class: 'row' }, h('span', { class: 'spin' }), 'Prüfe …'));
      try { const r = await api('/api/watches/test', { item: Object.assign(collect(), { name: collect().name || 'Test' }) }); res.replaceChildren(h('div', { class: 'notice ' + (r.ok ? 'ok' : 'bad') }, h('b', null, r.ok ? 'Online. ' : 'Offline. '), r.msg + (r.ms ? ' (' + r.ms + ' ms)' : ''))); } catch (e) { res.replaceChildren(h('div', { class: 'notice bad' }, e.message)); }
    } }, 'Jetzt testen');
    const delBtn = isNew ? null : h('button', { class: 'btn stop', style: 'margin-right:auto', onclick: async () => { if (await confirmBox('„' + it.name + '“ entfernen?', 'Die Karte verschwindet von der Startseite.', 'Entfernen')) { d.close(); await persistItems(W.items.filter(x => x.id !== it.id)); toast('Entfernt.', 'ok'); } } }, 'Entfernen');
    const saveBtn = h('button', { class: 'btn go', onclick: async () => {
      const item = collect();
      try { const list = isNew ? W.items.concat([item]) : W.items.map(x => x.id === it.id ? item : x); await api('/api/watches/save', { items: list.map(strip) }); d.close(); toast('Gespeichert.', 'ok'); await loadW(); } catch (e) { fail(e); }
    } }, 'Speichern');
    const d = dialog(isNew ? 'Neuen Wächter anlegen' : 'Wächter bearbeiten', body, [delBtn, h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), testBtn, saveBtn]);
    fields(); name.focus();
    api('/api/watches/listening').then(r => { ports = r.ports; if (v.kind === 'port') fields(); }).catch(() => {});
    if (S.me.games) api('/api/games').then(r => { gms = r.servers || []; if (v.kind === 'game') fields(); }).catch(() => {});
    api('/api/services').then(r => { svcNames = (r.services || []).map(s => s.name.replace(/\.service$/, '')); if (v.kind === 'service') fields(); }).catch(() => {});
  }
  arrange(); renderWatch();

  const alertsEl = h('div', { class: 'stack', style: 'gap:8px' });
  root.append(hd, lampRow, alertsEl, h('div', { class: 'sp' }), gridEl);

  function setLamp(id, kind, text) { const x = lm[id]; if (!x) return; x.l.className = 'lamp ' + (kind === 'off' ? '' : kind); x.v.textContent = text; }
  function draw() {
    if (!m || !m.mem) return;
    const lv = (v, w, b) => v >= b ? 'bad' : v >= w ? 'warn' : 'ok';
    const ramP = m.mem.total ? m.mem.used / m.mem.total * 100 : 0;
    const worst = m.disks.reduce((a, d) => Math.max(a, d.total ? d.used / d.total * 100 : 0), 0);
    const st = {
      cpu: [lv(m.cpu, 75, 92), Math.round(m.cpu) + ' %', 'Prozessor'],
      ram: [lv(ramP, 85, 95), Math.round(ramP) + ' %', 'Arbeitsspeicher'],
      disk: [lv(worst, 85, 95), Math.round(worst) + ' % voll', 'Festplatten'],
      temp: m.tmax == null ? ['off', 'kein Sensor', ''] : [lv(m.tmax, 72, 84), Math.round(m.tmax) + ' °C', 'Temperatur'],
    };
    if (admin && m.health) { const w = m.health.worst; st.hl = w === 'bad' ? ['bad', 'austauschen', 'Plattenzustand'] : w === 'warn' ? ['warn', 'beobachten', 'Plattenzustand'] : w === 'ok' ? ['ok', 'gut', 'Plattenzustand'] : ['off', 'unbekannt', '']; }
    if (admin) st.svc = [m.failed_services ? 'bad' : 'ok', m.failed_services ? m.failed_services + ' gestört' : 'alle ok', 'Dienste'];
    if (admin && bk) {
      const lb = bk.last.backup, sn = bk.snapshots[0];
      st.bk = !bk.config.target ? ['warn', 'einrichten', 'Backup'] : lb.ok === false ? ['bad', 'Fehler', 'Backup'] : lb.ok === true || sn ? [(sn && Date.now() / 1000 - snapTs(sn) > 3 * 86400) ? 'warn' : 'ok', sn ? ago(snapTs(sn)) : 'ok', 'Backup'] : ['warn', 'noch keins', 'Backup'];
    }
    let bad = [], warn = [];
    for (const k in st) { setLamp(k, st[k][0], st[k][1]); if (st[k][0] === 'bad') bad.push(st[k][2]); if (st[k][0] === 'warn') warn.push(st[k][2]); }
    (W.items || []).forEach(i => { if (i.state === 'bad') bad.push(i.name); });
    const items = [];                                                                      // alles, was der Server zu sagen hat, mit Erklärung
    const tileGo = { cpu: '#/overview', ram: '#/overview', disk: '#/disks', temp: '#/overview', hl: '#/disks', svc: '#/services', bk: '#/backup' };
    const tileTxt = { cpu: 'Der Prozessor ist stark ausgelastet.', ram: 'Der Arbeitsspeicher wird knapp.', disk: 'Eine Festplatte ist fast voll.', temp: 'Der Server wird heiß.', hl: 'Eine Festplatte wird schlechter. Mach ein Backup.', svc: 'Ein Dienst ist gestört. Siehe Dienste.', bk: 'Das Backup braucht Aufmerksamkeit.' };
    for (const k in st) if (st[k][0] === 'bad' || st[k][0] === 'warn') items.push({ level: st[k][0], title: st[k][2] + ': ' + st[k][1], text: tileTxt[k] || '', go: tileGo[k] || '' });
    (W.items || []).forEach(i => { if (i.state === 'bad') items.push({ level: 'bad', title: i.name + ' ist offline', text: i.kind === 'game' ? (i.msg || 'Der Server ist aus.') : 'Die Überwachungskarte meldet einen Ausfall.', go: i.kind === 'game' ? '#/games/' + i.target : '#watch' }); });
    (m.alerts || []).forEach(a => { items.push(a); if (a.level === 'bad') bad.push(a.title); else if (a.level === 'warn') warn.push(a.title); });
    items.sort((a, b) => (b.level === 'bad') - (a.level === 'bad') || (b.level === 'warn') - (a.level === 'warn'));
    alertsEl.replaceChildren(...items.map(a => h('div', { class: 'notice ' + (a.level === 'bad' ? 'bad' : a.level === 'warn' ? 'warn' : 'info') }, h('div', { class: 'row wrap' }, h('div', { class: 'grow', style: 'min-width:200px' }, h('b', null, a.title + '. '), a.text), a.go ? h('a', { class: 'btn grey sm', href: a.go === '#watch' ? '#/overview' : a.go, onclick: a.go === '#watch' ? (e => { e.preventDefault(); watchPlate.scrollIntoView({ behavior: 'smooth', block: 'center' }); watchPlate.classList.add('flash'); setTimeout(() => watchPlate.classList.remove('flash'), 1600); }) : null }, 'Ansehen') : null))));
    alertsEl.style.marginTop = items.length ? '14px' : '0';
    if (bad.length) { headLamp.className = 'lamp xl bad'; title.textContent = bad.length === 1 ? 'Eine Störung' : bad.length + ' Störungen'; sub.textContent = 'Sieh dir bitte an: ' + bad.join(', ') + '.'; }
    else if (warn.length) { headLamp.className = 'lamp xl warn'; title.textContent = 'Läuft, aber…'; sub.textContent = 'Achte auf: ' + warn.join(', ') + '.'; }
    else { headLamp.className = 'lamp xl ok'; title.textContent = 'Alles in Ordnung'; sub.textContent = m.info.host + ' läuft ohne Probleme. ' + m.nproc + ' Programme sind aktiv.'; }
    uptimeChip.textContent = 'läuft seit ' + fmtDur(m.uptime);

    cpuBig.textContent = Math.round(m.cpu); cpuLed.set(m.cpu, { warn: 70, bad: 90 });
    cpuModel.textContent = (m.info.cpu_model || m.info.arch) + ' mit ' + m.ncpu + (m.ncpu === 1 ? ' Kern' : ' Kernen');
    loadT.textContent = 'Auslastung der letzten 1, 5 und 15 Minuten: ' + m.load.map(x => nf(x, 2)).join('   ');
    const mh = m.mhz;
    if (mh && mh.cores.length) {
      const avg = mh.cores.reduce((a, b) => a + b, 0) / mh.cores.length, top = Math.max(...mh.cores), ghz = v => nf(v / 1000, 2) + ' GHz';
      cpuMhzBig.textContent = nf(avg / 1000, 2); cpuMhzUnit.textContent = 'GHz'; cpuMhzBox.hidden = false;
      cpuMhzT.textContent = 'Takt im Schnitt aller Kerne. Schnellster Kern: ' + ghz(top) + (mh.max ? ' von höchstens ' + ghz(mh.limit && mh.limit < mh.max ? mh.limit : mh.max) + (mh.limit && mh.limit < mh.max ? ' (Deckel gesetzt)' : '') : '') + '.';
    } else cpuMhzBox.hidden = true;
    if (cores.children.length !== m.cores.length) { cores.replaceChildren(...m.cores.map((_, i) => { const l = led(8, 'sm'); const c = h('div', { class: 'core' }, 'Kern ' + (i + 1), l); c.l = l; return c; })); }
    [...cores.children].forEach((c, i) => c.l.set(m.cores[i], { warn: 70, bad: 90 }));

    const gb = m.mem.used / 1073741824;
    ramBig.textContent = nf(gb, gb < 10 ? 1 : 0); ramOf.textContent = 'von ' + fmtB(m.mem.total) + ' belegt (' + Math.round(ramP) + ' %)';
    ramLed.set(ramP, { warn: 80, bad: 92 });
    if (m.mem.swap_total) { swapT.textContent = 'Auslagerung: ' + fmtB(m.mem.swap_used) + ' von ' + fmtB(m.mem.swap_total); swapLed.set(m.mem.swap_used / m.mem.swap_total * 100, { warn: 40, bad: 75 }); swapLed.hidden = false; }
    else { swapT.textContent = 'Keine Auslagerung eingerichtet.'; swapLed.hidden = true; }

    const hist = m.history || [];
    ch.update(hist, [r => r[1], r => r[2]], 100, v => v + ' %');
    rxT.textContent = fmtRate(m.net.rx); txT.textContent = fmtRate(m.net.tx);
    const nmax = Math.max(4096, ...hist.map(r => Math.max(r[3], r[4]))) * 1.15;
    netCh.update(hist, [r => r[3], r => r[4]], nmax, v => fmtRate(v));
    const pg = m.ping;
    if (pg && pg.on) {
      const sp = (pg.series || []).filter(x => x != null), mx = Math.max(60, ...sp), W = 60, H = 14;
      const spark = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, width: 60, height: 14, 'aria-hidden': 'true' });
      if (pg.series && pg.series.length > 1) { const n = pg.series.length; const pts = pg.series.map((x, i) => x == null ? null : [(i / (n - 1) * (W - 2) + 1).toFixed(1), (H - 1 - Math.min(x, mx) / mx * (H - 2)).toFixed(1)]);
        let seg = []; const flush = () => { if (seg.length > 1) { const l = svgEl('polyline', { points: seg.join(' '), fill: 'none' }); l.style.stroke = 'var(--teal)'; l.style.strokeWidth = '1.4'; spark.append(l); } seg = []; };
        pts.forEach((p, i) => { if (p) seg.push(p.join(',')); else { flush(); const c = svgEl('circle', { cx: (i / (n - 1) * (W - 2) + 1).toFixed(1), cy: H - 2, r: 1.6 }); c.style.fill = 'var(--bad)'; spark.append(c); } }); flush(); }
      pingBox.replaceChildren(lamp(pg.lvl === 'bad' ? 'bad' : pg.lvl === 'warn' ? 'warn' : 'ok'), h('span', { style: 'white-space:nowrap' }, 'Ping ' + (pg.ms != null ? nf(pg.ms, 0) + ' ms' : '–') + ' · ' + pg.q), h('span', { class: 'hint' }, pg.n > 3 ? (pg.loss_now ? pg.loss_now + ' % Verlust · ' : '') + (pg.note ? pg.note + ' · ' : '') + 'Schwankung ' + nf(pg.jitter, 0) + ' ms' + (pg.gw_ms != null && pg.ms == null ? ' · Router ok' : '') : 'wird gemessen …'), spark);
    } else pingBox.replaceChildren();
    netIf.textContent = m.net.ifs.length ? 'Netzwerkkarten: ' + m.net.ifs.map(i => i.name).join(', ') : '';

    const tSig = JSON.stringify([m.temps.map(t => [t.label, Math.round(t.c)]), (m.fans || []).map(f => [f.label, f.state, Math.round(f.rpm / 10)])]);
    if (tSig === tempSig) { /* unverändert: nichts neu zeichnen */ }
    else if (tempSig = tSig, !m.temps.length) tempBox.replaceChildren(h('div', { class: 'notice' }, h('b', null, 'Keine Temperatursensoren gefunden. '), 'Bei virtuellen Servern ist das normal. Auf echter Hardware erscheinen hier Prozessor, Platten und Mainboard.'));
    else {
      const cpuRe = /^(k10temp|coretemp|zenpower|cpu_thermal|x86_pkg_temp)$/;
      const cpuT = m.temps.filter(t => cpuRe.test(t.chip));
      const main = (cpuT.length ? cpuT : m.temps).reduce((a, b) => b.c > a.c ? b : a);
      const fans = (m.fans || []).filter(f => f.state !== 'unused'), run = fans.filter(f => f.rpm > 0), badF = fans.filter(f => f.state === 'bad');
      const lm = led(24, 'sm'); lm.set((main.c - 20) / 80 * 100, { warn: 62, bad: 80 });
      const fanTxt = !fans.length ? '' : badF.length ? badF.map(f => f.label).join(', ') + (badF.length > 1 ? ' stehen still!' : ' steht still!') : !run.length ? 'aus (kühl)' : run.length === 1 ? nf(run[0].rpm, 0) + ' U/min' : run.length + ' Lüfter · ' + nf(Math.min(...run.map(f => f.rpm)), 0) + '–' + nf(Math.max(...run.map(f => f.rpm)), 0) + ' U/min';
      const sensRow = t => { const l = led(24, 'sm'); l.set((t.c - 20) / 80 * 100, { warn: 62, bad: 80 }); return h('div', null, h('div', { class: 'row' }, h('span', { class: 'grow nm' }, t.label), h('span', { class: 'big md', style: 'font-size:24px' }, nf(t.c, 0) + ' °C')), l); };
      const fanRow = f => h('div', { class: 'row' }, h('span', { class: 'grow nm' }, f.label), f.state === 'bad' ? h('span', { class: 'chip bad', title: 'Der Lüfter steht oder dreht kaum, obwohl es warm ist.' }, 'steht still!') : f.state === 'idle' ? h('span', { class: 'chip', title: 'Bei kühlem Server schalten viele Lüfter sich ab. Das ist normal.' }, 'aus (kühl)') : null, h('span', { class: 'big md', style: 'font-size:20px' }, nf(f.rpm, 0) + ' U/min'));
      const det = h('details', { class: 'adv', open: tempOpen }, h('summary', null, 'Alle Sensoren' + (fans.length ? ' und Lüfter' : '') + ' (' + (m.temps.length + fans.length) + ')'), h('div', { class: 'advb stack' }, ...m.temps.slice(0, 10).map(sensRow), ...fans.slice(0, 8).map(fanRow)));
      det.addEventListener('toggle', () => { tempOpen = det.open; });
      tempBox.replaceChildren(h('div', null, h('div', { class: 'row' }, h('span', { class: 'grow nm' }, cpuT.length ? 'Prozessor' : main.label), h('span', { class: 'big md', style: 'font-size:28px' }, nf(main.c, 0) + ' °C')), lm),
        fanTxt ? h('div', { class: 'row' }, h('span', { class: 'grow nm' }, 'Lüfter'), badF.length ? h('span', { class: 'chip bad' }, 'Achtung') : null, h('span', { style: 'font-size:16px;font-weight:600;text-align:right' }, fanTxt)) : null, det);
    }

    const dSig = JSON.stringify(m.disks.map(d => [d.mount, Math.round((d.total ? d.used / d.total : 0) * 1000), Math.round(d.free / 1e8)]));
    if (dSig !== diskSig) diskBox.replaceChildren(...(diskSig = dSig, m.disks.length ? m.disks.map(d => { const p = d.total ? d.used / d.total * 100 : 0, l = led(40, 'sm'); l.set(p, { warn: 80, bad: 92 });
      return h('div', { style: 'margin-bottom:16px' }, h('div', { class: 'row' }, h('span', { class: 'nm grow' }, d.mount), h('span', { class: 'hint' }, fmtB(d.free) + ' frei von ' + fmtB(d.total))), l); }) : [h('div', { class: 'empty' }, 'Keine Festplatten gefunden.')]));

    if (m.version && S.me && S.me.version && m.version !== S.me.version && !window.__reloading && !(() => { try { return Date.now() - +(sessionStorage.getItem('sp_rl') || 0) < 60000; } catch (e) { return false; } })()) {      // das ServerPanel wurde aktualisiert: die offene Seite hat noch den alten Code
      window.__reloading = true; try { sessionStorage.setItem('sp_rl', String(Date.now())); } catch (e) { /* egal */ } toast('Das ServerPanel wurde aktualisiert. Die Seite lädt neu …', 'ok'); setTimeout(() => location.reload(), 1200); return;
    }
    const nbr = m.nas;
    if (!!nbr !== nasOn) { nasOn = !!nbr; arrange(); }
    drawNas(nbr);
    const pw = m.power;
    if (pw) {
      const eco = pw.eco, est = pw.kind === 'estimated';
      pwBig.textContent = pw.watts == null ? '–' : nf(pw.watts, pw.watts < 100 ? 1 : 0);
      pwSrc.textContent = pw.watts == null ? 'Wird gemessen …' : (est ? 'Gerade geschätzt – ' : 'Gerade gemessen – ') + pw.source;
      pwBadge.className = 'chip ' + (pw.watts == null ? '' : est ? 'warn' : 'ok');
      const viaPlug = pw.plug === 'ok';   // Wert kommt von der Steckdose: Sensor-Hinweise wären dann irreführend
      pwBadge.textContent = pw.watts == null ? 'wird ermittelt' : est ? 'Schätzung' : viaPlug ? 'Messwert von der Steckdose' : 'Messwert vom Sensor';
      const dt = pw.detect || {}, chip = (cls, txt) => h('span', { class: 'chip ' + cls }, txt);
      pwDetect.replaceChildren(...(viaPlug ? [chip('ok', '✓ Steckdose antwortet')] : [
        dt.cpu ? chip('ok', '✓ Prozessor-Sensor erkannt') : chip('warn', '✗ Kein Prozessor-Sensor erkannt'),
        ...(dt.psys ? [chip('ok', '✓ Plattform-Sensor (ganzer Server)')] : []),
        ...(dt.gpu ? [chip('ok', '✓ Grafikkarten-Sensor')] : []),
        ...(dt.battery ? [chip('ok', '✓ Akku-Sensor')] : []),
        ...(pw.plug === 'auth' ? [chip('bad', '✗ Steckdose: Passwort fehlt oder stimmt nicht')] : pw.plug === 'fail' ? [chip('bad', '✗ Steckdose antwortet nicht')] : [])]));
      const gr = pw.grid;
      const on = !!gr && gr.mode !== 'off';
      if (on !== gridOn) { gridOn = on; arrange(); }
      drawGrid(gr);
      gridBanner.replaceChildren(...(gr && gr.state === 'countdown' ? [h('div', { class: 'notice bad', style: 'margin-bottom:14px' }, h('div', { class: 'row wrap' }, h('div', { class: 'grow', style: 'min-width:220px' },
        h('b', null, gr.dry ? 'Test des Stromnetz-Wächters: ' : 'Stromnetz-Problem: '), (gr.reason || '') + '. ', gr.dry ? 'Der Server wird NICHT heruntergefahren.' : 'Der Server fährt in ' + gr.countdown + ' Sekunden sicher herunter. Alle Daten werden schon jetzt auf die Platten geschrieben.'),
        admin ? h('button', { class: 'btn stop', onclick: guardClick(async () => { try { await api('/api/grid/cancel', {}); toast('Abgebrochen.', 'ok'); poll(); } catch (e) { fail(e); } }) }, gr.dry ? 'Test beenden' : 'Abbrechen (pausiert 30 Minuten)') : null))] : []));
      pwDay.textContent = 'Heute bisher: ' + fmtWh(eco.today.wh) + ' (' + fmtEur(eco.today.wh, eco.price) + ')';
      const mo = eco.month || {}, mt = [];
      if (mo.forecast_wh) mt.push('Hochrechnung: ' + fmtEur(mo.forecast_wh, eco.price) + ' pro Monat');
      if (mo.trend) { const p = mo.trend.pct; mt.push(Math.abs(p) < 5 ? '→ gleichbleibend' : p > 0 ? '↗ ' + p + ' % mehr als letzte Woche' : '↘ ' + (-p) + ' % weniger als letzte Woche'); }
      pwMonth.textContent = mt.join(' · ');
      pwNote.textContent = pw.plug === 'auth' ? 'Die Steckdose verlangt ein Passwort. Trage es unter Einstellungen ein (Benutzername bei Shelly meistens „admin“). Solange nimmt das ServerPanel ersatzweise den Wert von oben.' : pw.plug === 'fail' ?'Die smarte Steckdose antwortet nicht (Adresse, WLAN oder Strom prüfen). Solange nimmt das ServerPanel ersatzweise den Wert von oben.' : est ?'Der Server hat keinen Strom-Sensor, den das ServerPanel auslesen kann. Genau wird es mit einer smarten Steckdose (Einstellungen).'
        : !pw.full ? 'Gemessen wird nur der Prozessor' + (pw.source.includes('Grafik') ? ' und die Grafikkarte' : '') + '. Mainboard, Arbeitsspeicher, Platten und Netzteil kommen als geschätzter Zuschlag dazu (änderbar in den Einstellungen). Genauer wird es mit einer smarten Steckdose.' : '';
      if (ecoSw) ecoSw.setOn(eco.on);
      const ecoWarn = !eco.on ? [] : [eco.failed.includes('cpu') ? 'Der Energiespar-Modus des Prozessors ließ sich auf diesem Server nicht setzen.' : '', eco.turbo === true || eco.failed.includes('turbo') ? 'Der Turbo-Takt ließ sich nicht abschalten (das Mainboard oder der Treiber erlaubt es nicht).' : '', eco.turbo === null ? 'Der Turbo-Takt lässt sich auf diesem Server nicht schalten.' : ''].filter(Boolean);
      pwEcoTxt.textContent = eco.on ? 'Ist an: Der Prozessor spart Energie, und drehende Festplatten schlafen im Smart-Modus, sobald nichts mehr auf sie zugreift.' + (ecoWarn.length ? ' ' + ecoWarn.join(' ') : ' Der Turbo-Takt ist aus.') + (eco.applied && eco.applied.length ? ' Zusätzlich aktiv: ' + eco.applied.join(', ') + '.' : '')
        : 'Ist aus. Beim Einschalten spart der Prozessor Energie (ohne Turbo-Takt) und drehende Festplatten schlafen im Smart-Modus (Backup-Platte nach 2, andere nach 10 Minuten ohne Zugriff). Weitere Sparmaßnahmen wählst du unter Einstellungen.';
      const sv = [h('div', { class: 'nm' }, 'Gespart: heute ' + fmtWh(eco.today.saved_wh) + ' (' + fmtEur(eco.today.saved_wh, eco.price) + '), insgesamt ' + fmtWh(eco.total.saved_wh) + ' (' + fmtEur(eco.total.saved_wh, eco.price) + ')'),
        h('div', { class: 'hint' }, 'Davon Festplatten-Schlaf: ' + fmtWh(eco.total.hdd_wh) + ' · Prozessor im Öko-Modus: ' + fmtWh(eco.total.cpu_wh) + ' · Öko-Modus lief ' + nf(eco.total.eco_h, 1) + ' Stunden')];
      if (est) sv.push(h('div', { class: 'hint' }, 'Mit geschätzten Werten kann die Ersparnis des Prozessors nicht berechnet werden, nur der Festplatten-Schlaf.'));
      else if (eco.on && !eco.baseline_ready) sv.push(h('div', { class: 'hint' }, 'Für die Prozessor-Ersparnis braucht das ServerPanel erst Vergleichswerte ohne Öko-Modus. Schalte ihn dafür ein paar Stunden aus. Die Zahlen sind Schätzungen.'));
      else sv.push(h('div', { class: 'hint' }, 'Die Zahlen sind Schätzungen: gemessen wird der Verbrauch mit und ohne Öko-Modus bei gleicher Auslastung.'));
      pwSave.replaceChildren(...sv);
    }

    if (admin && m.health) {
      const hh = m.health;
      if (!hh.smartctl) hlBox.replaceChildren(...smartSetupNodes(hh));
      else if (!hh.disks.length) hlBox.replaceChildren(h('div', { class: 'empty' }, 'Keine Festplatten gefunden.'));
      else hlBox.replaceChildren(...hh.disks.map(d => h('div', null,
        h('div', { class: 'row' }, h('span', { class: 'nm grow' }, (d.model || d.dev) + ' ', h('span', { class: 'hint' }, '(' + d.dev + (d.type ? ' · ' + d.type : '') + ')')),
          h('span', { class: 'chip ' + HEALTH_CLS[d.status] }, HEALTH_TXT[d.status] + (d.score == null ? '' : ' · ' + d.score + ' %'))),
        healthBar(d.score, d.status),
        h('div', { class: 'hint' }, (d.temp != null || d.asleep || (d.test && d.test.running) ? d.msg.replace(/\.$/, '') : d.msg) + (d.temp != null ? ' · ' + d.temp + ' °C' : '') + (d.asleep ? ' · schläft, Werte von der letzten Prüfung' : '') + (d.test && d.test.running ? ' · Selbsttest läuft (' + d.test.pct_done + ' %)' : '')))));
    }

    const procs = (sortBy === 'cpu' ? m.top_cpu : m.top_mem);
    sortCpu.className = 'btn sm ' + (sortBy === 'cpu' ? 'blue' : 'grey'); sortMem.className = 'btn sm ' + (sortBy === 'mem' ? 'blue' : 'grey');
    procBody.replaceChildren(...procs.map(p => { const l = led(14, 'sm'); l.set(p.cpu * 4, { warn: 60, bad: 90, color: 'info' });
      return h('tr', null, h('td', { class: 'nm' }, p.name), h('td', { class: 'hide-s muted' }, p.user), h('td', null, h('div', { class: 'row' }, h('span', { class: 'pcpu' }, nf(p.cpu, 1) + ' %'), h('div', { class: 'pbar' }, l))), h('td', { class: 'r' }, fmtB(p.mem))); }));
  }
  async function poll() {
    if (busy) return; busy = true;
    try {
      m = await api('/api/metrics' + (m ? '' : '?history=1'));
      if (m.history == null) { /* nur beim ersten Mal vollständig */ }
      if (!root._hist) root._hist = m.history || [];
      else if (m.t) { const last = root._hist[root._hist.length - 1]; if (!last || last[0] < m.t) root._hist.push([m.t, m.cpu, m.mem.total ? m.mem.used / m.mem.total * 100 : 0, m.net.rx, m.net.tx, m.tmax]); while (root._hist.length > 200) root._hist.shift(); }
      m.history = root._hist;
      try { await loadW(); } catch (e) { /* Wächter bleiben wie sie sind */ }
      if (admin) { try { bk = await api('/api/backup/status'); } catch (e) { /* Backup-Lampe bleibt wie sie ist */ } }
      draw();
    } catch (e) { if (!m) fail(e); }
    busy = false;
  }
  poll();
  return { poll, interval: 3000 };
}


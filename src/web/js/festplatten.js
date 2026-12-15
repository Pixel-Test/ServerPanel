/* Datei: web/js/festplatten.js – Oberfläche, Seite Festplatten: Zustand, Tests, neue Platte, Umzug. */
/* ===================== Seite: Festplatten ===================== */
function ViewDisks(root) {
  let data = null;
  const box = h('div', { class: 'grid' });
  const askInstall = () => confirmBox('Prüfprogramm herunterladen?', 'Zum Prüfen der Platten braucht der Server das kleine Programm „smartmontools“. Es wird aus den Paketquellen deines Systems heruntergeladen und installiert. Das dauert etwa eine Minute.', 'Herunterladen', 'blue');
  async function load(check, body) {                                  // -> false, wenn der Nutzer das Herunterladen abgelehnt hat
    let r = (check || body) ? await api('/api/disks/check', body || {}) : await api('/api/disks');
    if (r.need_install) {
      if (!await askInstall()) { data = r; draw(); return false; }
      toast('Das Prüfprogramm wird heruntergeladen und eingerichtet, das dauert etwa eine Minute …');
      r = await api('/api/disks/check', Object.assign({}, body || {}, { install: true }));
    }
    data = r;
    draw();
    return true;
  }
  async function startTest(dev, kind) {
    let r = await api('/api/disks/test', { dev, kind });
    if (r.need_install) {
      if (!await askInstall()) return;
      toast('Das Prüfprogramm wird heruntergeladen und eingerichtet, das dauert etwa eine Minute …');
      r = await api('/api/disks/test', { dev, kind, install: true });
    }
    toast(r.msg, 'ok'); await load(false);
  }
  const topBtn = h('button', { class: 'btn blue', onclick: guardClick(async () => { try { toast('Ich prüfe die Platten …'); if (await load(true)) toast('Fertig.', 'ok'); } catch (e) { fail(e); } }) }, icon('check'), 'Alle jetzt prüfen');
  root.append(head('Festplatten', 'Wie gesund sind deine Festplatten? Das ServerPanel liest ihre Gesundheitswerte (SMART) und warnt dich, bevor eine Platte kaputtgeht. Hier siehst du auch, wann sie schlafen und wer sie aufweckt, kannst Selbsttests starten und dein System auf eine neue Platte umziehen (Klonen).', topBtn), box);
  const facts = d => {
    const f = d.facts || {}, o = [];
    if (f.temp != null) o.push(['Temperatur', f.temp + ' °C']);
    if (f.hours != null) o.push(['Betriebszeit', nf(f.hours / 8766, 1) + ' Jahre (' + nf(f.hours, 0) + ' Stunden)']);
    if (f.realloc != null) o.push(['Ersetzte Sektoren', String(f.realloc)]);
    if (f.pending != null) o.push(['Wartende Sektoren', String(f.pending)]);
    if (f.uncorr != null) o.push(['Nicht lesbare Sektoren', String(f.uncorr)]);
    if (f.crc != null) o.push(['Kabelfehler (CRC)', String(f.crc)]);
    if (f.used_pct != null) o.push(['SSD abgenutzt', f.used_pct + ' %']);
    if (f.life_left != null) o.push(['SSD Restlebensdauer', f.life_left + ' %']);
    if (f.spare != null) o.push(['Reserve-Speicher', f.spare + ' %']);
    if (f.media_errors != null) o.push(['Datenfehler', String(f.media_errors)]);
    if (f.written_tb != null) o.push(['Insgesamt geschrieben', nf(f.written_tb, 1) + ' TB']);
    if (f.trend) o.push(['Entwicklung', (f.trend.d_realloc > 0 ? '+' + f.trend.d_realloc + ' defekte Sektoren' : 'keine neuen defekten Sektoren') + ' in ' + f.trend.days + ' Tagen']);
    return o;
  };
  async function saveSchedule(t) { try { data = await api('/api/disks/schedule', { time: t }); draw(); toast('Gespeichert.', 'ok'); } catch (e) { fail(e); load(false).catch(() => {}); } }
  // ---- Geklonte Platte automatisch reparieren (ein Knopf)
  async function openRepair() {
    const r = await api('/api/clone/help');
    const body = h('div', { class: 'stack' });
    const dlg = dialog('Neue Platte automatisch reparieren', body, [h('button', { class: 'btn grey', onclick: () => dlg.close() }, 'Schließen')]);
    if (!r.targets.length) { body.replaceChildren(h('div', { class: 'notice warn' }, 'Es ist keine zweite Platte angeschlossen. Schließe die geklonte Platte an und öffne das hier noch einmal. Das ServerPanel muss dafür von deiner alten, funktionierenden Platte laufen.')); return; }
    let pick = r.target;
    const sel = h('label', { class: 'field', style: 'max-width:420px' }, h('span', null, 'Welche Platte soll repariert werden?'),
      h('select', { 'aria-label': 'Platte', onchange: e => { pick = e.target.value; } }, ...r.targets.map(t => h('option', { value: t.name, selected: t.name === r.target }, (t.model || 'Platte') + ' (' + t.name + ', ' + fmtB(t.size) + ')'))));
    body.replaceChildren(
      h('p', { class: 'hint' }, 'Wenn die geklonte Platte nicht startet (zum Beispiel mit der Meldung „Notfallmodus“ oder „grub rescue“), macht das ServerPanel sie für dich wieder startfähig. Dafür muss dein Server von der alten, funktionierenden Platte laufen und die geklonte Platte angeschlossen sein.'),
      h('div', { class: 'notice info' }, h('b', null, 'Das passiert: '), 'Die Kennungen in der Datei fstab werden neu geschrieben (die alte bleibt als Sicherung liegen), das Startabbild und das Startmenü werden erneuert und das Startprogramm (GRUB) wird neu installiert. Deine Dateien auf der neuen Platte werden dabei nicht verändert.'),
      sel,
      h('div', { class: 'row wrap', style: 'gap:8px' }, h('button', { class: 'btn blue', onclick: guardClick(async () => { try { await api('/api/clone/repair', { target: pick }); dlg.close(); openClone(); } catch (e) { fail(e); } }) }, 'Automatisch reparieren')));
  }
  // ---- Hilfe, wenn die geklonte Platte nicht startet
  function copyText(text) {
    const ta = h('textarea', { style: 'position:fixed;left:-9999px' }, text); document.body.append(ta); ta.select();
    let ok = false; try { ok = document.execCommand('copy'); } catch (e) { /* egal */ } ta.remove();
    toast(ok ? 'Kopiert.' : 'Kopieren hat nicht geklappt. Markiere den Text und kopiere ihn von Hand.', ok ? 'ok' : 'warn');
  }
  async function openCloneHelp(pref) {
    const cmdBox = h('div', { class: 'stack' });
    const dlg = dialog('Die neue Platte startet nicht?', h('div', { class: 'stack' },
      h('div', { class: 'notice ok' }, h('b', null, 'Keine Sorge: '), 'Deine alte Platte wurde beim Klonen nie verändert. Steckst du sie wieder an, startet dein Server wie vorher. Probiere die Schritte in dieser Reihenfolge:'),
      h('div', { class: 'notice info' }, h('b', null, 'Am einfachsten: '), 'Starte deinen Server von der alten Platte und drücke hier auf „Automatisch reparieren“. Das ServerPanel macht die neue Platte dann selbst wieder startfähig, du musst keine Befehle eingeben.',
        h('div', { style: 'margin-top:10px' }, h('button', { class: 'btn blue', onclick: () => { dlg.close(); openRepair().catch(fail); } }, 'Automatisch reparieren'))),
      h('ol', { class: 'steps' },
        h('li', null, h('b', null, '1. Wird die neue Platte überhaupt gewählt? '), 'Schalte den Server ein und drücke sofort mehrmals die Taste für das Boot-Menü. Das ist meist F12, F11, F10, Esc oder Entf (steht kurz beim Start auf dem Bildschirm). Wähle dort die neue Platte aus.'),
        h('li', null, h('b', null, '2. Stimmt der Startmodus? '), 'Im BIOS/UEFI muss derselbe Modus eingestellt sein wie mit der alten Platte (UEFI oder Legacy/CSM). Schalte Secure Boot am besten aus.'),
        h('li', null, h('b', null, '3. Es erscheint „grub>“ oder „grub rescue>“, oder der Bildschirm bleibt schwarz? '), 'Dann muss das Startprogramm auf der neuen Platte repariert werden. Starte dafür mit der alten Platte (wieder anstecken) und gib auf dem Server diese Befehle ein. Sie sind schon für deine Platte ausgefüllt:', cmdBox),
        h('li', null, h('b', null, '4. Die alte Platte ist nicht mehr da? '), 'Lade das Debian-Installationsabbild von debian.org, schreibe es auf einen USB-Stick und starte davon. Wähle „Advanced options“, dann „Rescue mode“, und folge den Fragen bis zur Eingabe im Wurzel-Dateisystem. Dort helfen diese Befehle:', h('div', { id: 'rescue-cmds' })),
        h('li', null, h('b', null, '5. Nichts hilft? '), 'Starte den Klon-Assistenten noch einmal, er legt die neue Platte frisch an. Oder spiele ein Backup des ganzen Servers auf der neuen Platte ein (Seite Backup).'))), [h('button', { class: 'btn grey', onclick: () => dlg.close() }, 'Schließen')]);
    async function fill(target) {
      const r = await api('/api/clone/help' + (target ? '?target=' + encodeURIComponent(target) : ''));
      const sel = r.targets.length ? h('label', { class: 'field', style: 'max-width:420px' }, h('span', null, 'Welche Platte ist die neue?'), h('select', { 'aria-label': 'Neue Platte', onchange: e => fill(e.target.value) }, ...r.targets.map(t => h('option', { value: t.name, selected: t.name === r.target }, (t.model || 'Platte') + ' (' + t.name + ', ' + fmtB(t.size) + ')')))) : null;
      const block = (lines) => h('div', { class: 'stack', style: 'gap:6px' }, h('pre', { class: 'logbox well', style: 'user-select:all;max-height:none' }, lines.join('\n')), h('div', null, h('button', { class: 'btn sm grey', onclick: () => copyText(lines.join('\n')) }, 'Befehle kopieren')));
      cmdBox.replaceChildren(...(sel ? [sel] : []), r.problem ? h('div', { class: 'notice warn' }, r.problem) : block(r.commands));
      const rc = dlg.querySelector('#rescue-cmds'); if (rc) rc.replaceChildren(r.problem ? h('span', { class: 'hint' }, 'Wähle oben erst die neue Platte.') : block(r.rescue));
    }
    fill(pref || '').catch(fail);
  }
  // ---- System auf eine andere Platte klonen (Assistent)
  function openClone() {
    const body = h('div', { class: 'stack' });
    let timer = null, pick = '';
    const dlg = dialog('System auf eine andere Platte klonen', body, [h('button', { class: 'btn grey', onclick: () => dlg.close() }, 'Schließen')]);
    dlg.addEventListener('close', () => clearInterval(timer));
    const pbar = p => h('div', { class: 'hbar ok', role: 'progressbar', 'aria-valuenow': p }, h('i', { style: 'width:' + Math.max(2, p) + '%' }));
    const btn = (label, cls, fn) => h('button', { class: 'btn ' + cls, onclick: guardClick(async () => { try { await fn(); } catch (e) { fail(e); } }) }, label);
    const pre = lines => { const p = h('pre', { class: 'logbox well', style: 'max-height:200px' }, lines.join('\n')); setTimeout(() => { p.scrollTop = p.scrollHeight; }, 0); return p; };
    async function pickPhase() {
      body.replaceChildren(h('div', { class: 'hint' }, 'Ich schaue mir dein System und deine Platten an …'));
      const r = await api('/api/clone/targets');
      if (r.running) return runPhase();
      if (r.problems.length) { body.replaceChildren(h('div', { class: 'notice bad' }, h('b', null, 'Das geht bei diesem Server noch nicht. '), r.problems.join(' ')), h('p', { class: 'hint' }, 'Als Alternative kannst du ein Backup des ganzen Servers machen und es später auf einer neuen Platte wiederherstellen.')); return; }
      const used = r.source.mounts.reduce((a, m) => a + m.used, 0);
      const list = r.targets.map(t => h('label', { class: 'ck', style: 'padding:10px 12px;border:1px solid var(--line2);border-radius:8px;background:var(--well);' + (t.usable ? '' : 'opacity:.55;cursor:not-allowed') },
        h('input', { type: 'radio', name: 'clonetgt', value: t.name, disabled: !t.usable, onchange: () => { pick = t.name; nextBtn.disabled = false; testBtn.disabled = false; } }),
        h('span', null, h('b', null, (t.model || 'Festplatte') + ' (' + t.name + ')'), ' · ' + fmtB(t.size) + (t.rotational ? ' · drehende Platte' : ' · SSD') + (t.removable ? ' · USB' : ''), h('br'),
          h('span', { class: 'hint' }, t.usable ? (t.has_data ? 'Enthält Daten: ' + t.parts.filter(p => p.fstype).map(p => p.fstype + (p.label ? ' „' + p.label + '“' : '')).join(', ') + ' – wird gelöscht' : 'Leer') : t.reason))));
      const nextBtn = btn('Weiter', 'blue', async () => confirmPhase()), testBtn = btn('Testlauf (verändert nichts)', 'grey', async () => startRun(true));
      nextBtn.disabled = testBtn.disabled = true;
      body.replaceChildren(
        h('p', { class: 'hint' }, 'Dein System liegt auf ' + r.source.disk + ' (' + (r.source.uefi ? 'UEFI' : 'BIOS') + ', belegt etwa ' + fmtB(used) + '). Es wird Datei für Datei auf die neue Platte kopiert. Die alte Platte wird nur gelesen und nicht verändert. Du kannst den Server dabei ganz normal weiterlaufen lassen.'),
        h('div', { class: 'nm' }, 'Auf welche Platte soll dein System?'),
        ...(list.length ? list : [h('div', { class: 'empty' }, 'Es ist keine zweite Platte angeschlossen. Schließe die neue Platte an (auch per USB geht) und öffne das hier noch einmal.')]),
        h('div', { class: 'row wrap', style: 'gap:8px' }, nextBtn, testBtn));
    }
    async function confirmPhase() {
      const p = await api('/api/clone/plan', { target: pick });
      if (!p.ok) { body.replaceChildren(h('div', { class: 'notice bad' }, p.problems.join(' ')), btn('Zurück', 'grey', pickPhase)); return; }
      const ROLE = { efi: 'EFI-Startpartition', biosboot: 'Startbereich für GRUB', swap: 'Auslagerung (Swap)', root: 'Dein System' };
      const inp = h('input', { type: 'text', 'aria-label': 'Name der Platte zur Bestätigung', placeholder: pick, autocomplete: 'off', style: 'max-width:200px', oninput: () => { go.disabled = inp.value.trim() !== pick; } });
      const go = btn('Jetzt klonen', 'stop', async () => startRun(false)); go.disabled = true;
      const cp = p.src.mounts.filter(m => m.mp !== '/boot/efi'), stay = p.src.elsewhere || [];
      body.replaceChildren(
        h('div', { class: 'notice bad' }, h('b', null, 'Alles auf ' + pick + ' wird gelöscht. '), 'Das kann nicht rückgängig gemacht werden. Prüfe, dass das wirklich die neue, leere Platte ist.'),
        h('div', { class: 'notice ok' }, h('b', null, 'Das wird kopiert: alles auf deiner System-Platte. '), 'Also Linux selbst, alle Programme, alle Einstellungen, alle Benutzer mit ihren Dateien und auch das ServerPanel mit seinen Einstellungen. Es sind: ' + cp.map(m => m.mp + ' (' + fmtB(m.used) + ')').join(', ') + '.'),
        ...(stay.length ? [h('div', { class: 'notice info' }, h('b', null, 'Das bleibt, wo es ist: '), 'Daten auf anderen Platten, nämlich ' + stay.map(m => m.mp).join(', ') + '. Diese Platten bleiben angeschlossen und werden vom neuen System genauso wieder eingebunden.')] : []),
        ...p.warnings.map(w => h('div', { class: 'notice warn' }, w)),
        h('div', { class: 'nm' }, 'So wird ' + pick + ' aufgeteilt:'),
        h('div', { class: 'stack', style: 'gap:4px' }, ...p.layout.map(l => h('div', { class: 'hint' }, '• ' + l.name + ': ' + ROLE[l.role] + ' (' + fmtB(l.size) + ')'))),
        h('p', { class: 'hint' }, 'Danach bekommt die neue Platte ein eigenes Startprogramm (GRUB), damit sie allein starten kann. Die Dauer hängt von der Datenmenge ab, oft 10 bis 60 Minuten. Tipp: Beende vorher Programme, die ständig schreiben (Datenbanken, Minecraft-Server), dann ist die Kopie am saubersten.'),
        h('label', { class: 'field' }, h('span', null, 'Zur Sicherheit: Tippe den Namen der Platte ab (' + pick + ')'), inp),
        h('div', { class: 'row wrap', style: 'gap:8px' }, btn('Zurück', 'grey', pickPhase), btn('Testlauf (verändert nichts)', 'grey', async () => startRun(true)), go));
    }
    async function startRun(dry) { await api('/api/clone/start', { target: pick, dry, confirm: pick }); runPhase(); }
    async function runPhase() {
      clearInterval(timer);
      const draw = s => {
        const ic = { wait: '○', run: '⏳', ok: '✓', fail: '✕' };
        const kids = [h('div', { class: 'nm' }, (s.kind === 'repair' ? 'Reparatur' : s.dry ? 'Testlauf' : 'Klonen') + ' auf ' + s.target + (s.running ? ' läuft …' : s.result && s.result.ok ? ' ist fertig' : ' ist beendet')),
          pbar(s.pct), h('div', { class: 'hint' }, s.pct + ' %'),
          h('div', { class: 'stack', style: 'gap:4px' }, ...s.steps.map(x => h('div', { class: x.state === 'run' ? 'nm' : 'hint' }, ic[x.state] + ' ' + x.name)))];
        if (s.running) kids.push(h('div', { class: 'hint' }, 'Du kannst dieses Fenster schließen. Das Klonen läuft im Hintergrund weiter, den Stand siehst du dann oben auf der Seite Festplatten.'), pre(s.log.slice(-8)), btn('Abbrechen', 'stop', async () => { if (await confirmBox('Klonen abbrechen?', 'Die neue Platte ist dann nur halb beschrieben und startet nicht. Deine alte Platte ist nicht betroffen.', 'Abbrechen')) await api('/api/clone/cancel', {}); }));
        else if (s.result) {
          const r = s.result;
          kids.push(h('div', { class: 'notice ' + (r.ok ? 'ok' : 'bad') }, h('b', null, r.msg)));
          if (r.checks.length) kids.push(h('div', { class: 'stack', style: 'gap:4px' }, ...r.checks.map(c => h('div', { class: c.ok ? 'hint' : 'nm' }, (c.ok ? '✓ ' : '✕ ') + c.text))));
          if (r.ok && !r.dry) kids.push(h('div', { class: 'notice info' }, h('b', null, 'So geht es weiter: '), '1. Fahre den Server herunter (Seite Server). 2. Ziehe die alte Platte ab, oder stelle im BIOS die neue als Startplatte ein. 3. Schalte ihn wieder ein. Läuft alles, ist der Umzug geschafft. Behalte die alte Platte erst mal als Reserve.'));
          if (r.ok && r.dry) kids.push(h('div', { class: 'hint' }, 'So würde der echte Lauf ablaufen. Unten steht, was dabei ausgeführt würde.'));
          kids.push(pre(s.log.slice(-60)), h('div', { class: 'row wrap', style: 'gap:8px' }, btn('Neu anfangen', 'grey', pickPhase), s.dry || r.ok ? null : h('button', { class: 'btn blue', onclick: () => { dlg.close(); openRepair().catch(fail); } }, 'Automatisch reparieren'), s.dry ? null : h('button', { class: 'btn grey', onclick: () => openCloneHelp(s.target) }, 'Falls die neue Platte nicht startet …')));
        }
        body.replaceChildren(...kids);
      };
      const tick = async () => { try { const s = await api('/api/clone/status'); draw(s); if (!s.running) { clearInterval(timer); load(false).catch(() => {}); } } catch (e) { /* weiter */ } };
      await tick(); timer = setInterval(tick, 2000);
    }
    pickPhase().catch(e => { fail(e); dlg.close(); });
  }
  const SYM = { ok: '✓ ', info: 'ℹ ', warn: '⚠ ', bad: '✕ ' };
  const act = (label, cls, fn) => h('button', { class: 'btn sm ' + cls, onclick: guardClick(async () => { try { await fn(); } catch (e) { fail(e); } }) }, label);
  function testBox(d) {
    const t = d.test && d.test.running ? d.test : null, lt = d.last_test;
    const name = t ? (t.kind === 'long' ? 'Langtest' : t.kind === 'short' ? 'Kurztest' : 'Selbsttest') : '';
    if (t) {
      const left = t.kind && d.poll_min && d.poll_min[t.kind] ? Math.max(1, Math.round(d.poll_min[t.kind] * (100 - t.pct_done) / 100)) : null;
      return h('div', { class: 'well', style: 'margin-top:10px;display:flex;flex-direction:column;gap:8px' },
        h('div', { class: 'nm' }, '⏳ ' + name + ' läuft: ' + t.pct_done + ' % erledigt' + (left ? ' (noch etwa ' + (left >= 90 ? nf(left / 60, 1) + ' Std' : left + ' Min') + ')' : '')),
        h('div', { class: 'hbar ok', role: 'progressbar', 'aria-valuenow': t.pct_done, 'aria-valuemin': 0, 'aria-valuemax': 100 }, h('i', { style: 'width:' + Math.max(3, t.pct_done) + '%' })),
        h('div', { class: 'hint' }, 'Die Platte arbeitet im Hintergrund weiter und bleibt benutzbar. Das Ergebnis erscheint hier, sobald der Test fertig ist.'));
    }
    if (!lt) return null;
    const ok = lt.ok === true, bad = lt.ok === false;
    return h('div', { class: 'hint', style: 'margin-top:10px' }, (ok ? '✓ ' : bad ? '✕ ' : '') + 'Letzter Selbsttest der Platte' + (lt.type ? ' (' + lt.type + ')' : '') + ': ' + (lt.text || (ok ? 'bestanden' : bad ? 'fehlgeschlagen' : 'unbekannt'))
      + (lt.hours != null && d.facts && d.facts.hours != null ? ', vor etwa ' + nf(Math.max(0, d.facts.hours - lt.hours), 0) + ' Betriebsstunden' : ''));
  }
  const WHO = { 'updatedb.mlocate': 'Dateisuche des Systems (updatedb)', 'updatedb.plocate': 'Dateisuche des Systems (updatedb)', updatedb: 'Dateisuche des Systems (updatedb)', plocate: 'Dateisuche des Systems', mlocate: 'Dateisuche des Systems',
    java: 'Java-Programm (zum Beispiel ein Minecraft-Server)', 'miniserv.pl': 'Webmin', udev: 'udev (Geräte-Verwaltung)', smartctl: 'Gesundheitsprüfung (smartctl)', smartd: 'smartd (Dauerprüfung der Platte)', rsync: 'Datei-Kopie (rsync, zum Beispiel ein Backup)', python3: 'ein Python-Programm (meist das ServerPanel selbst)', hdparm: 'hdparm',
    parted: 'parted (Partitions-Werkzeug, liest die Partitionstabelle)', '(udev-worker)': 'udev prüft die Platte (reagiert meist auf ein anderes Programm)', 'udev-worker': 'udev prüft die Platte (reagiert meist auf ein anderes Programm)', blkid: 'blkid (liest die Plattenkennung)', lsblk: 'lsblk (zeigt Platten)',
    fstrim: 'fstrim', apt: 'Paketverwaltung (apt)', dpkg: 'Paketverwaltung (dpkg)', find: 'find (Dateisuche)', du: 'du (Platzberechnung)', baloo_file: 'Baloo-Suchindex', tracker: 'Tracker-Suchindex', 'systemd-udevd': 'udev', udisksd: 'udisks', cron: 'Cron (Zeitplan)', 'jbd2/sdb1-8': 'Dateisystem-Protokoll', kworker: 'Systemarbeiter (Kernel)' };
  const foldOpen = {};                                               // aufgeklappt bleibt aufgeklappt, auch wenn sich die Seite neu zeichnet
  const fold = (key, title, ...kids) => h('details', { class: 'fold', open: !!foldOpen[key], ontoggle: e => { foldOpen[key] = e.target.open; } }, h('summary', null, title), h('div', { class: 'stack', style: 'gap:8px;padding:8px 0 4px' }, ...kids));
  const SHORT = { java: 'Java', 'miniserv.pl': 'Webmin', udev: 'udev', 'systemd-udevd': 'udev', smartctl: 'smartctl', rsync: 'rsync', python3: 'Python', updatedb: 'Dateisuche', 'updatedb.mlocate': 'Dateisuche', 'updatedb.plocate': 'Dateisuche', hdparm: 'hdparm' };
  const shortName = p => SHORT[p.name] || (p.name.startsWith('jbd2/') ? 'Journal' : p.name);
  const longName = p => (WHO[p.name] || (p.name.startsWith('jbd2/') ? 'Dateisystem-Protokoll (schreibt, wenn irgendein Programm schreibt)' : p.name)) + (p.kb ? ' (' + (p.kb >= 1024 ? nf(p.kb / 1024, 1) + ' MB' : p.kb + ' KB') + ')' : '') + (p.on && p.path ? ' – Datei: ' + p.path : '');
  const hddBox = d => {
    if (!d.hdd) return null;
    const hd = d.hdd, wakes = hd.wakes, kids = [];
    const chip = (t, cls, title) => h('span', { class: 'chip ' + (cls || ''), title: title || null }, t);
    kids.push(h('div', { class: 'chips' }, chip(hd.minutes ? 'Schlaf nach ' + hd.minutes + ' Min ohne Zugriff' : 'schläft nie von selbst'), hd.minutes ? chip(hd.asleep ? 'schläft wohl gerade' : 'gerade aktiv' + (hd.idle_s != null ? ' (letzter Zugriff vor ' + fmtDur(hd.idle_s) + ')' : ''), hd.asleep ? 'info' : 'ok') : null));
    if (d.backup && data.protect && data.protect.supported) kids.push(h('label', { class: 'ck' }, h('input', { type: 'checkbox', checked: data.protect.on, onchange: async e => { try { data = await api('/api/disks/protect', { on: e.target.checked }); draw(); toast('Gespeichert.', 'ok'); } catch (er) { fail(er); load(false).catch(() => {}); } } }),
      h('span', null, 'Aus der nächtlichen Dateisuche des Systems (updatedb) ausnehmen. Empfohlen: Sonst durchsucht das System jede Nacht die ganze Platte und weckt sie dafür auf.')));
    if (wakes.some(w => w.procs.some(p => /updatedb|plocate|mlocate/.test(p.name))) && !(data.protect && data.protect.on)) kids.push(h('div', { class: 'notice warn' }, h('b', null, 'Das war die nächtliche Dateisuche des Systems. '), 'Setze den Haken oben bei der Backup-Platte, dann lässt sie die Platte in Ruhe.'));
    // Genaue Messung (blktrace): Wer stellt Anfragen an genau diese Platte?
    const tr = data.trace || {}, mine = tr.dev === d.dev, cnt = p => chip(((WHO[p.name] && SHORT[p.name]) || shortName(p)) + ' ×' + p.count, p.write ? 'warn' : '', longName({ name: p.name }) + ': ' + p.read + ' lesend, ' + p.write + ' schreibend' + (p.parent ? ' · gestartet von: ' + p.parent : ''));
    if (mine && tr.running) kids.push(h('div', { class: 'notice info' }, h('div', { class: 'row', style: 'gap:10px' }, h('b', { class: 'grow' }, 'Messung läuft: ' + Math.floor(tr.elapsed / 60) + ' von ' + Math.round(tr.secs / 60) + ' Minuten'), h('button', { class: 'btn sm grey', onclick: async () => { try { await api('/api/disks/trace', { stop: true }); } catch (er) { fail(er); } } }, 'Beenden')),
      h('div', { class: 'hbar ok', style: 'margin:8px 0', role: 'progressbar', 'aria-valuenow': Math.round(tr.elapsed / tr.secs * 100) }, h('i', { style: 'width:' + Math.max(2, Math.min(100, tr.elapsed / tr.secs * 100)) + '%' })),
      h('div', { class: 'chips' }, ...(tr.procs.length ? tr.procs.map(cnt) : [h('span', { class: 'hint' }, 'Bis jetzt hat niemand die Platte angefasst.')]))));
    else if (mine && tr.done) kids.push(tr.error ? h('div', { class: 'notice bad' }, tr.error)
      : h('div', { class: 'notice ' + (tr.procs.length ? 'warn' : 'ok') }, h('b', null, 'Ergebnis der ' + Math.round(tr.secs / 60) + '-Minuten-Messung: '), tr.procs.length ? 'Diese Programme haben Anfragen an diese Platte gestellt.' : 'Niemand hat die Platte angefasst. Sie kann in dieser Zeit schlafen.',
        tr.procs.length ? h('div', { class: 'chips', style: 'margin-top:8px' }, ...tr.procs.map(cnt)) : null, tr.procs.length ? h('div', { class: 'stack', style: 'gap:4px;margin-top:8px' }, h('div', { class: 'hint' }, 'Die Zahl hinter dem Namen ist, wie oft das Programm die Platte angefragt hat. Orange: auch schreibend.'),
          ...tr.procs.filter(p => p.parent).map(p => h('div', { class: 'hint' }, '• ' + (WHO[p.name] || p.name) + ' wurde gestartet von: ' + p.parent))) : null));
    if (!(mine && tr.running)) kids.push(h('div', { class: 'row wrap', style: 'gap:8px;align-items:center' }, h('span', { class: 'hint' }, 'Messung: Wer greift auf diese Platte zu?'),
      h('span', { class: 'row', style: 'gap:8px' }, ...[5, 10, 30].map(mn => h('button', { class: 'btn sm grey', onclick: guardClick(async () => { try { await api('/api/disks/trace', { dev: d.dev, minutes: mn }); toast('Die Messung läuft. Sie dauert ' + mn + ' Minuten.', 'ok'); await load(false); } catch (er) { fail(er); } }) }, mn + ' Min')))));
    // Aufwecker-Protokoll: zusammengefasst und aufklappbar
    if (wakes.length) {
      let sum = '';
      if (wakes.length >= 3) {
        const ts = wakes.map(w => w.t).sort((a, b) => a - b), gaps = ts.slice(1).map((t, i) => t - ts[i]).sort((a, b) => a - b), med = gaps[Math.floor(gaps.length / 2)];
        const c = {}; wakes.forEach(w => new Set(w.procs.map(shortName)).forEach(n => { c[n] = (c[n] || 0) + 1; }));
        const common = Object.entries(c).filter(([, k]) => k >= wakes.length * 0.6).sort((a, b) => b[1] - a[1]).map(([n]) => n);
        sum = 'Wird etwa alle ' + Math.max(1, Math.round(med / 60)) + ' Minuten angefasst' + (common.length ? ', dabei gleichzeitig aktiv: ' + common.join(', ') : '') + '.';
      }
      const tfmt = t => new Date(t * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
      kids.push(fold('wake-' + d.dev, 'Aufwecker-Protokoll (' + wakes.length + ' Einträge)' + (sum ? ' – ' + sum : ''),
        h('div', { class: 'hint' }, 'Orange = nachweislich Zugriff auf diese Platte, grau = nur gleichzeitig aktiv (nicht sicher, auf welcher Platte). Für eine sichere Antwort nimm die Messung oben.'),
        ...wakes.map(w => h('div', { class: 'wrow' }, h('span', { class: 'nm' }, tfmt(w.t)), h('span', { class: 'hint' }, 'nach ' + fmtDur(w.idle) + ' Ruhe'),
          h('span', { class: 'chips' }, ...(w.procs.length ? w.procs.map(p => chip(shortName(p), p.on ? 'warn' : '', longName(p))) : [h('span', { class: 'hint' }, 'nicht erkannt (zu kurz)')]))))));
    } else kids.push(h('div', { class: 'hint' }, 'Aufwecker: Bisher wurde die Platte nach einer Ruhepause noch nicht angefasst. Wird sie aufgeweckt, steht hier, wer es war.'));
    return h('div', { class: 'stack', style: 'gap:10px;margin-top:12px' }, ...kids);
  };  function card(d) {
    const f = facts(d), testing = !!(d.test && d.test.running);
    return h('div', { class: 'plate s12' },
      h('div', { class: 'pt' }, d.model || d.dev, d.system ? h('span', { class: 'chip info' }, 'System-Platte') : null, d.backup ? h('span', { class: 'chip' }, 'Backup-Platte') : null, d.clone ? h('span', { class: 'chip ' + (d.clone.ok ? 'ok' : 'warn') }, 'Klon') : null, d.cloned_to ? h('span', { class: 'chip' }, 'Original') : null, h('span', { class: 'hint', style: 'font-weight:500' }, d.dev + (d.type ? ' · ' + d.type : '') + (d.size ? ' · ' + fmtB(d.size) : '')),
        h('span', { class: 'r' }, h('span', { class: 'chip ' + HEALTH_CLS[d.status] }, HEALTH_TXT[d.status] + (d.score == null ? '' : ' · ' + d.score + ' %')))),
      healthBar(d.score, d.status),
      h('div', { class: 'stack', style: 'gap:6px;margin:12px 0' }, ...d.reasons.map(([lv, t]) => h('div', { class: lv === 'bad' || lv === 'warn' ? 'nm' : 'hint' }, (SYM[lv] || '') + t))),
      f.length ? h('div', { class: 'kvg' }, ...f.map(([k, v]) => h('div', { class: 'kvi' }, h('span', null, k), h('b', null, v)))) : null,
      d.clone ? h('div', { class: 'notice ' + (d.clone.ok ? 'ok' : 'warn'), style: 'margin-top:10px' }, h('b', null, 'Das ist die geklonte Platte. '),
        'Am ' + fmtShort(d.clone.time) + ' aus ' + ((d.clone.source && d.clone.source.model) || 'deiner alten Platte') + ' kopiert. '
        + (d.clone.ok ? 'Die Prüfung am Ende war in Ordnung, sie sollte allein starten.' : 'Bei der Prüfung am Ende war etwas nicht in Ordnung.')
        + (d.clone.repaired ? ' Repariert am ' + fmtShort(d.clone.repaired) + '.' : '') + (d.system ? ' Dein Server läuft gerade von dieser Platte.' : ''),
        d.clone.ok ? null : h('div', { style: 'margin-top:10px' }, h('button', { class: 'btn blue sm', onclick: () => openRepair().catch(fail) }, 'Automatisch reparieren'))) : null,
      d.cloned_to ? h('div', { class: 'hint', style: 'margin-top:10px' }, 'Von dieser Platte wurde am ' + fmtShort(d.cloned_to.time) + ' ein Klon' + (d.cloned_to.target && d.cloned_to.target.model ? ' auf ' + d.cloned_to.target.model : '') + ' gemacht. Sie bleibt als Original unverändert.') : null,
      d.system && (d.status === 'bad' || d.status === 'warn') && !d.clone ? h('div', { class: 'notice ' + (d.status === 'bad' ? 'bad' : 'warn'), style: 'margin-top:10px' }, h('b', null, 'Auf dieser Platte läuft dein Linux, und sie wird schlechter. '), 'Zieh dein System am besten bald auf eine andere Platte um.',
        h('div', { style: 'margin-top:10px' }, h('button', { class: 'btn blue', onclick: () => openClone() }, 'Auf neue Platte klonen …'))) : null,
      testBox(d),
      hddBox(d),
      h('div', { class: 'row wrap', style: 'margin-top:14px;gap:8px' },
        act('Jetzt prüfen', 'grey', async () => { if (await load(false, { dev: d.dev })) toast('Geprüft.', 'ok'); }),
        d.system && !(d.status === 'bad' || d.status === 'warn') ? h('button', { class: 'btn sm grey', onclick: () => openClone() }, 'System klonen …') : null,
        d.asleep ? act('Platte wecken und prüfen', 'grey', async () => { if (await load(false, { dev: d.dev, wake: true })) toast('Geprüft.', 'ok'); }) : null,
        testing ? null : act('Kurztest starten', 'grey', () => startTest(d.dev, 'short')),
        testing ? null : act('Langtest starten', 'grey', async () => { if (await confirmBox('Langen Test starten?', 'Der Test dauert je nach Platte ein bis mehrere Stunden und läuft im Hintergrund der Platte. Sie kann dabei etwas langsamer sein. Du siehst den Fortschritt hier.', 'Starten')) await startTest(d.dev, 'long'); }),
        h('span', { class: 'hint', style: 'margin-left:auto' }, d.checked ? 'Zuletzt geprüft ' + ago(d.checked) + (d.asleep ? ' (die Platte schläft)' : '') : 'Noch nicht geprüft')));
  }
  function draw() {
    if (!data) return;
    const out = [];
    if (!data.smartctl) out.push(h('div', { class: 'plate s12' }, h('div', { class: 'pt' }, 'Prüfprogramm wird eingerichtet'), h('div', { class: 'stack' }, ...smartSetupNodes(data))));
    const pl = data.plan;
    const timeIn = h('input', { type: 'time', value: pl.time || '03:30', disabled: !pl.time, 'aria-label': 'Uhrzeit der Prüfung', style: 'max-width:150px', onchange: e => { if (e.target.value) saveSchedule(e.target.value); } });
    const modeSel = h('select', { 'aria-label': 'Wann werden die Platten geprüft?', style: 'max-width:340px', onchange: e => saveSchedule(e.target.value === 'auto' ? '' : (timeIn.value || '03:30')) },
      h('option', { value: 'auto', selected: !pl.time }, 'Automatisch und schonend (empfohlen)'), h('option', { value: 'fixed', selected: !!pl.time }, 'Jeden Tag zu einer festen Uhrzeit'));
    out.push(h('div', { class: 'plate s12' }, h('div', { class: 'pt' }, 'Wann werden die Platten geprüft?'),
      h('div', { class: 'row wrap', style: 'gap:12px' }, modeSel, pl.time ? h('span', { class: 'row', style: 'gap:8px' }, h('span', { class: 'hint' }, 'um'), timeIn, h('span', { class: 'hint' }, 'Uhr')) : null),
      h('p', { class: 'hint', style: 'margin-top:10px' }, pl.time
        ? 'Zu dieser Uhrzeit prüft das ServerPanel alle Platten (jeden Tag, im Öko-Modus nur jeden 4. Tag). Eine schlafende Platte wird dafür nicht geweckt, sie wird erst geprüft, wenn sie sowieso wach ist, zum Beispiel nach einem Backup. Nur wenn sie ' + nf(pl.wake_days, 0) + ' Tage lang nie wach war, weckt das ServerPanel sie einmal.'
        : 'Das ServerPanel entscheidet selbst: Es prüft, wenn eine Platte sowieso wach ist (zum Beispiel nach einem Backup), und weckt schlafende Platten nur ganz selten. Das spart Strom und schont die Platten.')));
    if (!data.disks.length) out.push(h('div', { class: 'plate s12' }, h('div', { class: 'empty' }, 'Keine Festplatten gefunden.')));
    data.disks.forEach(d => out.push(card(d)));
    const cl = data.clone || {};
    out.push(h('div', { class: 'plate s12' }, h('div', { class: 'pt' }, 'Umzug auf eine neue Platte (Klonen)'),
      cl.running ? h('div', { class: 'notice info', style: 'margin-bottom:12px' }, h('b', null, (cl.dry ? 'Testlauf' : 'Klonen') + ' auf ' + cl.target + ' läuft: ' + cl.pct + ' %. '), h('button', { class: 'btn sm blue', onclick: () => openClone() }, 'Fortschritt anzeigen')) : null,
      h('p', { class: 'hint', style: 'margin-bottom:12px' }, 'Wird deine System-Platte alt oder schlecht, kannst du dein ganzes Linux hier auf eine andere Platte kopieren, so ähnlich wie mit Clonezilla, nur bei laufendem Server. Danach ziehst du die alte Platte ab und startest von der neuen. Mit dem Testlauf siehst du vorher, was passieren würde, ohne etwas zu verändern.'),
      h('div', { class: 'row wrap', style: 'gap:8px' }, h('button', { class: 'btn grey', onclick: () => openClone() }, 'System klonen …'), h('button', { class: 'btn grey', onclick: () => openRepair().catch(fail) }, 'Neue Platte automatisch reparieren'), h('button', { class: 'btn grey', onclick: () => openCloneHelp('') }, 'Hilfe: Die neue Platte startet nicht'))));
    out.push(h('div', { class: 'plate s12' }, h('div', { class: 'pt' }, 'So bewertet das ServerPanel'),
      h('div', { class: 'stack', style: 'gap:6px' },
        h('div', { class: 'hint' }, '✓ Gut (90 bis 100 %): keine Auffälligkeiten.'), h('div', { class: 'hint' }, '⚠ Beobachten (60 bis 89 %): erste Warnzeichen, zum Beispiel ersetzte Sektoren oder eine stark abgenutzte SSD. Halte ein aktuelles Backup bereit.'),
        h('div', { class: 'hint' }, '✕ Austauschen (unter 60 %): die Platte hat Fehler, die sich meist verschlimmern. Sichere deine Daten und tausche sie bald aus.'),
        h('div', { class: 'hint' }, (data.plan.time ? 'Das ServerPanel prüft zur festen Uhrzeit im Hintergrund' + (data.plan.eco ? ' (im Öko-Modus nur jeden 4. Tag)' : '') + ' und merkt sich die Werte, damit es sieht, ob es schlechter wird.'
          : 'Das ServerPanel prüft ganz von allein im Hintergrund, etwa alle ' + nf(data.plan.every_h, 0) + ' Stunden' + (data.plan.eco ? ' (im Öko-Modus seltener)' : '') + ', und merkt sich die Werte, damit es sieht, ob es schlechter wird. Eine schlafende Platte wird dafür nicht geweckt: Sie wird geprüft, sobald sie sowieso wach ist, zum Beispiel nach einem Backup. Nur wenn sie ' + nf(data.plan.wake_days, 0) + ' Tage lang nicht wach war, weckt das ServerPanel sie einmal.')
          + ' Eine Wertung ist keine Garantie: Platten können auch ohne Vorwarnung ausfallen. Backups bleiben wichtig.'))));
    box.replaceChildren(...out);
  }
  load(false).catch(fail);
  return { poll: () => { const ae = document.activeElement; if (!anyDialogOpen() && !(ae && box.contains(ae) && /INPUT|SELECT/.test(ae.tagName))) load(false).catch(() => {}); }, interval: 10000 };
}


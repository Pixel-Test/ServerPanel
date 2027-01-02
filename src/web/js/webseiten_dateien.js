/* Datei: web/js/webseiten_dateien.js – Oberfläche, Webseiten: Ordner hochladen (als ZIP gepackt) sowie Dateien und Ordner herunterladen. */
/* ===================== Webseiten: Ordner hochladen, Dateien und Ordner herunterladen ===================== */
// Ein Ordner wird im Browser zu einer ZIP-Datei (ohne Komprimierung) gepackt, in Stücken hochgeladen und vom Server
// mit denselben Schutzregeln ausgepackt wie jedes andere ZIP (keine versteckten Dateien, keine Programme, keine Verknüpfungen).
const WEB_CRC_TABLE = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
function webCrc(buf) { let c = 0xFFFFFFFF; for (let i = 0; i < buf.length; i++) c = WEB_CRC_TABLE[(c ^ buf[i]) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }

async function webMakeZip(list, onStep) {                       // list: [{ path, file }] -> Blob (ZIP, nur gespeichert)
  const enc = new TextEncoder(), parts = [], central = []; let off = 0;
  const u16 = v => [v & 255, (v >> 8) & 255], u32 = v => [v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255];
  for (let i = 0; i < list.length; i++) {
    const { path, file } = list[i];
    const data = new Uint8Array(await file.arrayBuffer());
    const name = enc.encode(path), crc = webCrc(data), d = new Date(file.lastModified || Date.now());
    const time = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1);
    const day = ((Math.max(d.getFullYear(), 1980) - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
    const head = new Uint8Array([0x50, 0x4b, 3, 4, ...u16(20), ...u16(0x0800), ...u16(0), ...u16(time), ...u16(day), ...u32(crc), ...u32(data.length), ...u32(data.length), ...u16(name.length), ...u16(0)]);
    parts.push(head, name, data);
    central.push(new Uint8Array([0x50, 0x4b, 1, 2, ...u16(20), ...u16(20), ...u16(0x0800), ...u16(0), ...u16(time), ...u16(day), ...u32(crc), ...u32(data.length), ...u32(data.length), ...u16(name.length), ...u16(0), ...u16(0), ...u16(0), ...u16(0), ...u32(0), ...u32(off)]), name);
    off += head.length + name.length + data.length;
    if (onStep) onStep(i + 1, list.length);
  }
  const cd = central.reduce((a, p) => a + p.length, 0);
  const end = new Uint8Array([0x50, 0x4b, 5, 6, 0, 0, 0, 0, ...u16(list.length), ...u16(list.length), ...u32(cd), ...u32(off), 0, 0]);
  return new Blob([...parts, ...central, end], { type: 'application/zip' });
}

// Wo liegt in einer Dateiliste die Startseite? Liefert den Ordner davor ('' = ganz oben) oder null. Gleiche Suche wie auf dem Server (ZIP).
function webSiteRoot(list) {
  const parts = list.map(e => e.path.split('/'));
  for (let n = 0; n <= 3; n++) {
    if (parts.some(p => p.length === n + 1 && (p[n] === 'index.html' || p[n] === 'index.htm'))) return parts[0].slice(0, n).join('/');
    if (!parts.every(p => p.length > n + 1 && p[n] === parts[0][n])) break;
  }
  return null;
}

function webAsk(title, text, opts) {                            // Dialog mit mehreren Antworten; liefert den Wert oder null
  return new Promise(res => {
    let val = null;
    const d = dialog(title, h('p', null, text), [h('button', { class: 'btn grey', onclick: () => d.close() }, 'Abbrechen'), ...opts.map(([v, t, c]) => h('button', { class: 'btn ' + c, onclick: () => { val = v; d.close(); } }, t))]);
    d.addEventListener('close', () => res(val));
  });
}

// Lädt einen Ordner in den Ordner `folder` der Webseite `sid`. entries: [{ path: 'ordner/unter/datei.html', file }].
// Liegt eine Startseite darin und ist das Ziel der Hauptordner, wird der Inhalt des Ordners zur Webseite (sonst kommt er als Unterordner dazu).
// Liefert true, wenn etwas hochgeladen wurde. Gleiche Dateinamen werden überschrieben.
async function webUploadFolder(sid, folder, entries) {
  const okName = /^(?!\.)[^\x00-\x1f\x7f\/\\<>:"|?*]{1,200}$/, blocked = /\.(php\d?|phtml|phps|cgi|asp|aspx|jsp)$/i;
  const use = [], skip = [];
  for (const e of entries) {
    const parts = e.path.split('/');
    if (parts.some(p => p.startsWith('.'))) skip.push(e.path + ' (versteckt)');
    else if (blocked.test(e.path)) skip.push(e.path + ' (Programmdatei)');
    else if (parts.length > 30 || parts.some(p => !okName.test(p))) skip.push(e.path + ' (Name nicht erlaubt)');
    else use.push(e);
  }
  const total = use.reduce((a, e) => a + e.file.size, 0);
  if (!use.length) { toast('In diesem Ordner gibt es nichts, was hochgeladen werden darf.', 'bad'); return false; }
  if (use.length > 20000 || total > 500 * 1024 * 1024) { toast('Der Ordner ist zu groß für den direkten Upload (höchstens 20.000 Dateien und 500 MB). Packe ihn als ZIP und lade das ZIP hoch.', 'bad'); return false; }
  const first = use[0].path.split('/')[0];
  const top = use.every(e => e.path.startsWith(first + '/')) ? first : '';
  const what = top ? 'Ordner „' + top + '“' : 'Auswahl';
  const skipNote = skip.length ? ' Nicht hochgeladen (' + skip.length + '): ' + skip.slice(0, 5).join(', ') + (skip.length > 5 ? ' …' : '') : '';
  const count = use.length + ' Dateien (' + fmtB(total) + ').';
  let how = 'sub';
  if (!folder && webSiteRoot(use) !== null) {
    how = await webAsk(what + ' hochladen', count + ' Darin liegt eine Startseite. „Als Webseite übernehmen“ ersetzt die jetzige Seite, die bisherige Version bleibt als Sicherung.' + skipNote,
      [...(top ? [['sub', 'Nur als Unterordner', 'grey']] : []), ['merge', 'Dazulegen', 'grey'], ['replace', 'Als Webseite übernehmen', 'go']]);
    if (!how) return false;
  } else if (!await confirmBox(what + ' hochladen?', count + ' Ziel: „' + (folder || 'Hauptordner') + '“. Gleiche Dateinamen werden überschrieben.' + skipNote, 'Hochladen', 'blue')) return false;
  try {
    toast('Ordner wird gepackt …', 'info');
    const blob = await webMakeZip(use);
    toast('Wird hochgeladen …', 'info');
    const up = await webUpload(new File([blob], 'ordner.zip'), () => { });
    await api('/api/web/deploy', { id: sid, upload: up, name: 'ordner.zip', folder, mode: how === 'replace' ? 'replace' : 'merge', keep: how === 'sub' });
    toast('Fertig: ' + use.length + ' Dateien hochgeladen.', 'ok');
    return true;
  } catch (e) { fail(e); return false; }
}

// Hineingezogenes lesen: sind Ordner dabei, alle Dateien samt Pfad einsammeln, sonst nur die Dateien.
async function webDropRead(dt) {
  const roots = [...(dt.items || [])].map(i => i.kind === 'file' && i.webkitGetAsEntry ? i.webkitGetAsEntry() : null).filter(Boolean);
  const files = [...dt.files];                                  // sofort holen: nach dem ersten „await“ ist die Liste leer
  if (!roots.some(r => r.isDirectory)) return { files };
  const entries = [];
  const walk = async (e, pre) => {
    if (entries.length > 20000) return;
    if (e.isFile) entries.push({ path: pre + e.name, file: await new Promise((res, rej) => e.file(res, rej)) });
    else {
      const rd = e.createReader();
      for (;;) {                                                // der Browser liefert höchstens 100 Einträge auf einmal
        const part = await new Promise((res, rej) => rd.readEntries(res, rej));
        if (!part.length || entries.length > 20000) break;
        for (const c of part) await walk(c, pre + e.name + '/');
      }
    }
  };
  for (const r of roots) await walk(r, '');
  return { entries };
}

async function webDownload(sid, path) {                         // path '' = die ganze Webseite als ZIP
  try {
    const r = await api('/api/web/dl_token', { id: sid, path });
    toast(r.dir ? 'Der ZIP-Download beginnt. Bei großen Ordnern dauert es, bis der Browser die Datei zeigt.' : 'Der Download beginnt.', 'ok');
    const a = h('a', { href: '/api/web/download?t=' + encodeURIComponent(r.token), download: '' }); document.body.append(a); a.click(); a.remove();
  } catch (e) { fail(e); }
}


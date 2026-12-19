/* Datei: web/js/anmeldung_rahmen.js – Oberfläche: Anmeldeseite und Rahmen (Menü) um alle Seiten. */
/* ===================== Anmeldung & Rahmen ===================== */
function showLogin(msg) {
  stopPoll(); S.me = null;
  const app = document.getElementById('app');
  const user = h('input', { type: 'text', autocomplete: 'username', autocapitalize: 'none', spellcheck: 'false', required: true, 'aria-label': 'Benutzername' });
  const pw = h('input', { type: 'password', autocomplete: 'current-password', required: true, 'aria-label': 'Passwort' });
  const err = h('div', { class: 'notice bad', role: 'alert', hidden: !msg }, msg || '');
  const btn = h('button', { class: 'btn blue', type: 'submit' }, 'Anmelden');
  const form = h('form', { onsubmit: async ev => {
    ev.preventDefault(); btn.disabled = true; err.hidden = true;
    try { await api('/api/login', { user: user.value.trim(), password: pw.value }); await boot(); }
    catch (e) { err.textContent = e.message; err.hidden = false; pw.value = ''; pw.focus(); }
    btn.disabled = false;
  } }, h('h2', null, 'Anmelden'), h('p', { class: 'hint' }, 'Nimm deinen normalen Benutzernamen und dein Passwort vom Server.'), err,
    h('label', { class: 'field' }, h('span', null, 'Benutzername'), user), h('label', { class: 'field' }, h('span', null, 'Passwort'), pw), btn);
  const lamps = h('div', { class: 'lamps test' }, ...['ok', 'ok', 'ok', 'warn', 'ok', 'info'].map((k, i) => { const l = lamp(k); l.style.setProperty('--d', (i * .18) + 's'); return l; }));
  app.replaceChildren(h('div', { class: 'login' },
    h('div', { class: 'art' }, h('div', { class: 'brand', style: 'padding:0' }, h('span', { class: 'logo' }, h('i'), h('i'), h('i')), h('b', { style: 'font-size:22px' }, 'ServerPanel')),
      h('div', null, h('h1', null, 'Dein Server.', h('br'), 'Ein Bildschirm.'), h('div', { class: 'sp' }), h('p', null, 'Auslastung, Strom, Festplatten, Backup, Dienste und Benutzer an einem Ort.')), lamps),
    h('div', { class: 'form' }, form, h('div', { class: 'row', style: 'margin-top:18px;justify-content:center' }, langSwitch(l => setLang(l, true))))));
  user.focus();
}


// Prüft das erzeugte Shelly-Skript mit einer nachgebauten Shelly-Umgebung (Zeit wird simuliert).
const fs = require("fs");
const code = fs.readFileSync(process.argv[2], "utf8");
let now = 0;
const timers = [];            // {at, every, fn}
const sends = [];             // {t, body}
let handler = null;
const state = { voltage: 230.0, freq: 50.0 };
let latency = 40;             // wie lange eine Übertragung dauert (ms)
const Shelly = {
  getComponentStatus: (n, i) => ({ voltage: state.voltage, freq: state.freq }),
  addStatusHandler: fn => { handler = fn; },
  call: (m, opts, cb) => { sends.push({ t: now, body: JSON.parse(opts.body) }); timers.push({ at: now + latency, every: 0, fn: () => cb({}, 0, "") }); },
};
const Timer = { set: (ms, repeat, fn) => { timers.push({ at: now + ms, every: repeat ? ms : 0, fn }); } };
new Function("Shelly", "Timer", code)(Shelly, Timer);
function run(untilMs, events) {
  events = events.slice().sort((a, b) => a[0] - b[0]);
  while (true) {
    timers.sort((a, b) => a.at - b.at);
    const nextT = timers.length ? timers[0].at : Infinity, nextE = events.length ? events[0][0] : Infinity;
    const nxt = Math.min(nextT, nextE);
    if (nxt > untilMs) { now = untilMs; return; }
    now = nxt;
    if (nextE <= nextT) { const [, fn] = events.shift(); fn(); continue; }
    const t = timers.shift(); if (t.every) timers.push({ at: now + t.every, every: t.every, fn: t.fn }); t.fn();
  }
}
const notify = (v, f) => () => { if (v !== undefined) state.voltage = v; if (f !== undefined) state.freq = f; const d = {}; if (v !== undefined) d.voltage = v; if (f !== undefined) d.freq = f; handler({ component: "switch:0", delta: d }); };
let bad = 0;
const ok = (c, m) => { console.log((c ? "OK   " : "FAIL ") + m); if (!c) bad++; };

// 1) 10 Sekunden ohne Änderung: nur der Start und Lebenszeichen alle 2 s
run(10000, []);
ok(sends.length >= 5 && sends.length <= 7, "10 s ohne Änderung: " + sends.length + " Sendungen (Start + Lebenszeichen alle 2 s)");
ok(sends.every(s => s.body.voltage === 230.0 && s.body.frequency === 50.0), "Inhalt: Spannung und Frequenz");
// 2) Änderung per Ereignis: sofort (im selben Millisekunden-Schritt) gesendet
let n0 = sends.length, t0 = now + 500;
run(t0 + 3, [[t0, notify(228.4)]]);
ok(sends.length === n0 + 1 && sends[sends.length - 1].t === t0 && sends[sends.length - 1].body.voltage === 228.4, "Änderung 228,4 V: sofort gesendet (nach " + (sends[sends.length - 1].t - t0) + " ms)");
// 3) Änderung OHNE Ereignis (verpasst): das Sicherheitsnetz findet sie spätestens nach 50 ms
n0 = sends.length; t0 = now + 300;
run(t0, []); state.voltage = 227.0;
run(t0 + 120, []);
const late = sends.slice(n0).find(s => s.body.voltage === 227.0);
ok(late && late.t - t0 <= 60, "verpasstes Ereignis: nach spätestens 50 ms gefunden und gesendet (" + (late ? late.t - t0 : "nie") + " ms)");
// 4) viele schnelle Änderungen während einer Übertragung: nichts geht verloren, nur der neueste Wert wird nachgeschickt
n0 = sends.length; t0 = now + 400;
run(t0 + 200, [[t0, notify(225.0)], [t0 + 5, notify(224.0)], [t0 + 10, notify(223.0)], [t0 + 15, notify(222.0)]]);
const burst = sends.slice(n0);
ok(burst.length === 2 && burst[0].body.voltage === 225.0 && burst[1].body.voltage === 222.0, "vier Änderungen in 15 ms bei laufender Übertragung: " + burst.map(b => b.body.voltage).join(" dann ") + " (kein Stau, der neueste Wert zuletzt)");
// 5) gleicher Wert nochmal gemeldet: nichts senden
n0 = sends.length; t0 = now + 100;
run(t0 + 100, [[t0, notify(222.0)], [t0 + 20, notify(222.0, 50.0)]]);
ok(sends.length === n0, "derselbe Wert noch einmal gemeldet: keine Sendung");
// 6) nur die Frequenz ändert sich
n0 = sends.length; t0 = now + 100;
run(t0 + 100, [[t0, notify(undefined, 49.9)]]);
ok(sends.length === n0 + 1 && sends[sends.length - 1].body.frequency === 49.9, "nur die Frequenz ändert sich: gesendet");
// 7) Pakete pro Sekunde bei ruhigem Netz
const ts = sends.length; const start = now;
run(start + 20000, []);
const per = (sends.length - ts) / 20;
ok(per <= 0.6, "ruhiges Netz, 20 s: " + (sends.length - ts) + " Sendungen (" + per.toFixed(2) + " pro Sekunde) statt 3,3 mit festem Takt");
// 8) Übertragung dauert lange (400 ms), schnelle Änderungen
latency = 400;
n0 = sends.length; t0 = now + 100;
run(t0 + 900, [[t0, notify(215.0)], [t0 + 50, notify(210.0)], [t0 + 100, notify(205.0)]]);
const slow = sends.slice(n0);
ok(slow.length === 2 && slow[0].body.voltage === 215.0 && slow[1].body.voltage === 205.0, "langsame Verbindung (400 ms): " + slow.map(b => b.body.voltage).join(" dann ") + ", neuester Wert kommt direkt danach");
console.log("\nFERTIG:", bad ? "FEHLER" : "alles ok");
process.exit(bad ? 1 : 0);

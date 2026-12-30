// Klangschere, Copyright © 2026 herraleco
// SPDX-License-Identifier: GPL-3.0-or-later

// Tonansichten, Klang-Einstellungen und Pausenerkennung. Aufbau: Spektrogramm · Überblick · Live-Anzeigen · Klang · Pausen

// ---- Spektrogramm je Stück (Bänder von 90 Hz bis 12 kHz), Farben von dunkel über Grün nach Hellgelb ----
// Kurze Namen in den Funktionen: x = Satz, f = gewählter Versuch (Fassung), S = Zeitplan, t = Zeit in Sekunden,
// g = Zeichenfläche, L = Liste, W und H = Breite und Höhe.

let ansicht = localStorage.ansicht || 'welle';
let stille = null;
const spektren = new Map();
const FARBEN = (() => {
  const S = [
    [0, 12, 18, 18],
    [70, 12, 52, 56],
    [130, 15, 118, 110],
    [185, 79, 196, 150],
    [225, 233, 214, 96],
    [255, 255, 250, 225]
  ];
  const T = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    const k = S.findIndex(s => s[0] >= i);
    const b = S[Math.max(k, 1)];
    const a = S[Math.max(k, 1) - 1];
    const q = (i - a[0]) / (b[0] - a[0]);
    const c = n => Math.round(a[n] + (b[n] - a[n]) * q);
    T[i] = 255 << 24 | c(3) << 16 | c(2) << 8 | c(1);
  }
  return T;
})();

/** Spektrum einer Datei, wird beim ersten Mal geladen */

function spektrum(f) {
  const k = f.datei + (satzprojekt.klang === 'aus'
    ? ''
    : satzprojekt.fein ? satzprojekt.fein.rausch : satzprojekt.klang);
  const v = spektren.get(k);
  if (v) return v === 1 ? null : v;
  if (spektren.size > 300) {
    spektren.clear();
  }
  spektren.set(k, 1);
  fetch(`/api/spektrum/${satzprojekt.id}/${f.datei}`).then(r => r.ok ? r.arrayBuffer() : Promise.reject()).then(b => {
    const d = new Uint8Array(b);
    const N = d.length / 96;
    const k_ = Math.ceil(N / 30000);
    const n = Math.floor(N / k_);
    const B = new ImageData(n, 96);
    const p = new Uint32Array(B.data.buffer);
    for (let t = 0; t < n; t++) {
      for (let y = 0; y < 96; y++) {
        p[(95 - y) * n + t] = FARBEN[d[t * k_ * 96 + y]];
      }
    }
    const c = new OffscreenCanvas(n, 96);
    c.schritt = k_;
    c.getContext('2d').putImageData(B, 0, 0);
    spektren.set(k, c);
    male();
  }).catch(() => spektren.delete(k));
  return null;
}
for (const b of document.querySelectorAll('[data-a]')) {
  b.onclick = () => {
    ansicht = localStorage.ansicht = b.dataset.a;
    zeigeAnsicht();
    male();
  };
}

/** Knöpfe für die Ansicht markieren */

function zeigeAnsicht() {
  for (const b of document.querySelectorAll('[data-a]')) {
    b.setAttribute('aria-pressed', b.dataset.a === ansicht);
  }
}
zeigeAnsicht();

// ---- Überblick: der ganze Ton auf einen Blick, der Rahmen ist der sichtbare Teil der Zeitleiste ----
/** Kleine Übersicht über die ganze Aufnahme */

function maleUeber() {
  const c = $('ueber');
  const W = c.clientWidth;
  if (!W) return;
  const g = flaeche(c, W, 40);
  c.style.width = '';
  const S = plan();
  const D_ = Math.max(S.dauer, .1);
  const q = W / D_;
  const ak = farbe('--akzent');
  const le = farbe('--leise');
  const R = $('rolle');
  for (const s of S) {
    const w = welle(s.f);
    const a = s.t0 * q;
    const b = s.t1 * q;
    g.fillStyle = s.x.id === aktiv ? ak : le;
    g.globalAlpha = s.x.id === aktiv ? 1 : .6;
    if (!w) {
      g.fillRect(a, 19, b - a, 2);
      continue;
    }
    for (let x = Math.floor(a); x < b; x++) {
      const i = Math.floor((s.von + (x - a) / q * s.q) * 100);
      const n = Math.max(1, Math.ceil(100 / q * s.q));
      let p = 0;
      for (let j = Math.max(0, i); j < i + n; j += Math.max(1, n >> 4)) {
        p = Math.max(p, w.welle[j] || 0);
      }
      const h = Math.max(.5, p * .18);
      g.fillRect(x, 20 - h, 1, h * 2);
    }
  }
  g.globalAlpha = 1;
  if (stille) {
    g.fillStyle = farbe('--warn');
    for (const [a, b] of stille.pausen) {
      g.fillRect(a * q, 36, Math.max(1.5, (b - a) * q), 4);
    }
  }
  g.strokeStyle = ak;
  g.lineWidth = 1.5;
  g.strokeRect(R.scrollLeft / zoom * q + .75, .75, Math.min(W - 1.5, R.clientWidth / zoom * q), 38.5);
  g.fillStyle = farbe('--rot');
  g.fillRect(zeiger * q - 1, 0, 2, 40);
}
{
  const c = $('ueber');
  let z = false;
  const hin = e => {
    const r = c.getBoundingClientRect();
    const t = klemme((e.clientX - r.left) / r.width, 0, 1) * plan().dauer;
    setzeZeiger(t, false);
    $('rolle').scrollLeft = t * zoom - $('rolle').clientWidth / 2;
    male();
  };
  c.onpointerdown = e => {
    if (e.button || !satzprojekt) return;
    halt();
    c.setPointerCapture(e.pointerId);
    z = true;
    hin(e);
  };
  c.onpointermove = e => z && hin(e);
  c.onpointerup = c.onpointercancel = () => {
    z = false;
  };
}

// ---- Live beim Abspielen: Frequenzen und Pegel ----
let messgeraet = null;

/** Messgerät an die Wiedergabe hängen */

function hoereMit() {
  if (!messgeraet) {
    try {
      const c = new AudioContext();
      const q = c.createMediaElementSource(hauptton);
      const n = c.createAnalyser();
      n.fftSize = 2048;
      n.smoothingTimeConstant = .72;
      q.connect(n);
      n.connect(c.destination);
      messgeraet = { c, n, F: new Uint8Array(1024), T: new Float32Array(2048), spitze: -60, halt: 0, laut: -60 };
    } catch (e) {
      console.error(e);
      return;
    }
  }
  messgeraet.c.resume();
  if (!messgeraet.an) {
    messgeraet.an = true;
    requestAnimationFrame(maleLive);
  }
}

/** Pegel und Frequenzen beim Abspielen zeichnen */

function maleLive() {
  const h = messgeraet;
  const W = $('live').clientWidth;
  const X = $('pegel').clientWidth;
  const ak = farbe('--akzent');
  const le = farbe('--leise');
  const li = farbe('--linie');
  h.n.getByteFrequencyData(h.F);
  h.n.getFloatTimeDomainData(h.T);
  let m = 0;
  let s = 0;
  for (const x of h.T) {
    m = Math.max(m, Math.abs(x));
    s += x * x;
  }
  const db = x => Math.max(-60, 20 * Math.log10(x + 1e-9));
  const spitze = db(m);
  const r = db(Math.sqrt(s / h.T.length));
  h.laut = Math.max(r, h.laut - 1.2);
  if (spitze >= h.spitze || performance.now() - h.halt > 1200) {
    if (spitze >= h.spitze) {
      h.halt = performance.now();
    }
    h.spitze = Math.max(spitze, h.spitze - .8);
  }
  if (W) {
    const g = flaeche($('live'), W, 40);
    $('live').style.width = '';
    const n = Math.floor(W / 5);
    const hz = h.c.sampleRate / 2048;
    let summe = 0;
    for (let i = 0; i < n; i++) {
      const a = 80 * Math.pow(150, i / n) / hz;
      const b = 80 * Math.pow(150, (i + 1) / n) / hz;
      let v = 0;
      for (let k = Math.floor(a); k <= Math.floor(b); k++) {
        v = Math.max(v, h.F[k] || 0);
      }
      const y = Math.max(1, (v / 255) ** 1.4 * 38);
      summe += v;
      g.fillStyle = ak;
      g.globalAlpha = .35 + .65 * v / 255;
      g.fillRect(i * 5 + 1, 39 - y, 4, y);
    }
    g.globalAlpha = 1;
    h.ruhig = summe < n * 2;
  }
  if (X) {
    const g = flaeche($('pegel'), X, 40);
    $('pegel').style.width = '';
    const x = d => 8 + (d + 60) / 60 * (X - 16);
    g.fillStyle = li;
    g.fillRect(8, 8, X - 16, 12);
    const v = g.createLinearGradient(8, 0, X - 8, 0);
    v.addColorStop(0, ak);
    v.addColorStop(.72, ak);
    v.addColorStop(.86, '#e0a13a');
    v.addColorStop(1, '#d2493a');
    g.fillStyle = v;
    g.fillRect(8, 8, Math.max(0, x(h.laut) - 8), 12);
    g.globalAlpha = .45;
    g.fillRect(8, 8, Math.max(0, x(spitze) - 8), 12);
    g.globalAlpha = 1;
    g.fillStyle = farbe('--text');
    g.fillRect(x(h.spitze) - 1, 6, 2, 16);
    g.font = '10px "Segoe UI",sans-serif';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillStyle = le;
    for (const d of [-48, -36, -24, -12, -6, 0]) {
      g.fillText(d, klemme(x(d), 12, X - 10), 31);
    }
  }
  if (hauptton.paused && h.ruhig && h.laut <= -59) {
    h.an = false;
    return;
  }
  requestAnimationFrame(maleLive);
}

// ---- Klang einstellen ----
const KLANGREGLER = [
  ['rausch', 'Rauschunterdrückung', 0, 30, 1, v => v ? '−' + v + ' dB' : 'aus'],
  ['eq', 'Klarheit', 0, 1, .05, v => Math.round(v * 100) + ' %'],
  ['weich', 'Weicher, weniger Höhen', 0, 1, .05, v => v ? Math.round(v * 100) + ' %' : 'aus'],
  ['zisch', 'Zischlaute zähmen', 0, 2, .1, v => Math.round(v * 100) + ' %'],
  ['komp', 'Gleichmäßige Lautstärke', 1, 4, .1, v => v > 1 ? komma(v) + ' : 1' : 'aus'],
  ['atem', 'Atmer leiser', 0, 20, 1, v => v ? '−' + v + ' dB' : 'aus'],
  ['laut', 'Lautstärke am Ende', -24, -12, 1, v => mitVorzeichen(v, 0) + ' LUFS']
];
const KLANGSTUFEN = {
  weich: { rausch: 18, eq: .35, zisch: 1.5, komp: 1.5, atem: 8, laut: -16, weich: 1 },
  klar: { rausch: 18, eq: .7, zisch: 1, komp: 2, atem: 9, laut: -16 },
  stark: { rausch: 26, eq: 1, zisch: 1, komp: 3, atem: 15, laut: -16 }
};
let messung = null;
let messungNr = 0;
for (const [k, name, min, max, step] of KLANGREGLER) {
  const r = el('input', { type: 'range', id: 'kl-' + k, min, max, step });
  const w = el('span', { id: 'klw-' + k });
  $('kl-regler').append(el('div', {}, el('label', { htmlFor: 'kl-' + k }, name + ' ', w), r));
  r.oninput = () => zeigeWert(k);
  r.onchange = () => {
    $('kl-bericht').textContent = '';
    klangNeu({ fein: Object.fromEntries(KLANGREGLER.map(([k]) => [k, +$('kl-' + k).value])) });
  };
}

/** Wert neben dem Klangregler zeigen */

function zeigeWert(k) {
  $('klw-' + k).textContent = KLANGREGLER.find(x => x[0] === k)[5](+$('kl-' + k).value);
}

/** Nach jeder Änderung am Projekt aufrufen */

function nachSetzen(neu) {
  if (neu) {
    stille = null;
    messung = null;
    $('stillefeld').hidden = true;
    $('klangfeld').hidden = $('wandlerfeld').hidden = true;
    $('kl-bericht').textContent = '';
    $('kl-pausen').checked = !!satzprojekt.frei && !satzprojekt.offen;
    spektren.clear();
  }
  const an = !!satzprojekt.fein && satzprojekt.klang !== 'aus';
  const W = satzprojekt.fein || KLANGSTUFEN[satzprojekt.klang] || KLANGSTUFEN.klar;
  zeigeWandler();
  const offen = !$('klangfeld').hidden;
  $('k-klang').setAttribute('aria-pressed', an);
  $('k-klang').setAttribute('aria-expanded', offen);
  $('k-klang').textContent = an ? 'Eigener …' : 'Einstellen …';
  for (const [k] of KLANGREGLER) {
    if (document.activeElement !== $('kl-' + k) || neu) {
      $('kl-' + k).value = W[k] ?? 0;
      zeigeWert(k);
    }
  }
  if (offen && messung?.v !== satzprojekt.v) {
    messeBald();
  }
  if (stille && stille.v !== satzprojekt.v) {
    sucheStille();
  }
}
let messungUhr;

/** Lautheit messen, sobald kurz nichts mehr geändert wird */

function messeBald() {
  clearTimeout(messungUhr);
  messungUhr = setTimeout(async () => {
    const n = ++messungNr;
    if (!satzprojekt?.saetze.some(fassung)) return;
    try {
      await auftragskette;
      const m = await api('/api/messung/' + satzprojekt.id);
      if (n === messungNr) {
        messung = m;
        zeigeMessung();
      }
    } catch (e) {
      console.error(e);
    }
  }, 350);
}

/** Klang vorher und nachher zeichnen */

function zeigeMessung() {
  const m = messung;
  if (!m) return;
  const c = $('kl-bild');
  const W = c.clientWidth;
  if (!W) return;
  const g = flaeche(c, W, 120);
  c.style.width = '';
  const le = farbe('--leise');
  const ak = farbe('--akzent');
  const L = m.hz.map(Math.log2);
  const X = i => 10 + (L[i] - L[0]) / (L.at(-1) - L[0]) * (W - 20);
  const mitte = k => k.slice(3, 17).reduce((a, b) => a + b) / 14;
  const [a, b] = m.kurve.map(k => k.map(v => v - mitte(k)));
  g.font = '11px "Segoe UI",sans-serif';
  g.fillStyle = le;
  for (const [hz, t] of [[125, 'tief'], [1000, '1 kHz'], [4000, '4 kHz'], [10000, 'hoch']]) {
    const x = X(m.hz.indexOf(hz));
    g.globalAlpha = .3;
    g.fillRect(x, 0, 1, 102);
    g.globalAlpha = 1;
    g.textAlign = x < 40 ? 'left' : x > W - 40 ? 'right' : 'center';
    g.fillText(t, x, 115);
  }
  const Y = v => klemme(48 - v * 1.9, 4, 102);
  const linie = (k, f, strich, br) => {
    g.strokeStyle = f;
    g.setLineDash(strich);
    g.lineWidth = br;
    g.beginPath();
    k.forEach((v, i) => i ? g.lineTo(X(i), Y(v)) : g.moveTo(X(i), Y(v)));
    g.stroke();
    g.setLineDash([]);
  };
  linie(a, le, [4, 4], 1.5);
  linie(b, ak, [], 3);
  g.textAlign = 'left';
  g.fillStyle = le;
  g.fillText('- - vorher', W - 128, 12);
  g.fillStyle = ak;
  g.fillText('━ nachher', W - 68, 12);
  const Z = [
    ['Lautheit', 'lautheit', ' LUFS'],
    ['Stimme über Rauschen', 'abstand', ' dB'],
    ['Spitze', 'spitze', ' dB']
  ];
  $('kl-werte').replaceChildren(...Z.map(([t, k, e]) => el('span', { innerHTML: '' }, el('span', {
    className: 'leise',
    textContent: t + ' '
  }), `${mitVorzeichen(m.vorher[k], 0)} → `, el('b', { textContent: mitVorzeichen(m.nachher[k], 0) + e }))));
}

/** Klangfeld öffnen oder schließen */

const klangAuf = an => {
  $('klangfeld').hidden = !an;
  $('k-klang').setAttribute('aria-expanded', an);
  if (an) {
    if (messung?.v !== satzprojekt.v) {
      messeBald();
    } else {
      zeigeMessung();
    }
  }
};
$('k-klang').onclick = () => klangAuf($('klangfeld').hidden);
$('kl-zu').onclick = () => klangAuf(false);
addEventListener('resize', () => {
  if (satzprojekt && !$('klangfeld').hidden) {
    zeigeMessung();
  }
});
$('kl-auto').onclick = () => mitGesperrtemKnopf($('kl-auto'), async () => {
  $('kl-bericht').textContent = 'Der Ton wird gemessen …';
  const r = await klangNeu({ pausen: $('kl-pausen').checked }, '/api/auto/');
  $('kl-bericht').textContent = r?.bericht ? r.bericht.join(' ') + ' Mit Strg+Z nimmst du es zurück.' : '';
});

// ---- Pausen finden ----
let stilleUhr;

/** Eingestellte Werte für die Pausensuche */
const stilleWerte = () => ({
  ab: +$('st-ab').value || .6,
  auf: Math.max(0, +$('st-auf').value || 0),
  fein: +$('st-fein').value
});

/** Pausen suchen */

function sucheStille() {
  clearTimeout(stilleUhr);
  stilleUhr = setTimeout(async () => {
    if (!satzprojekt || $('stillefeld').hidden) return;
    try {
      await auftragskette;
      const v = satzprojekt.v;
      const r = await api('/api/stille/' + satzprojekt.id, stilleWerte());
      stille = { ...r, v };
      const n = r.pausen.length;
      $('st-info').textContent = n
        ? `${n} ${n === 1 ? 'Pause' : 'Pausen'}, spart ${komma(r.spart)} s`
        : 'Keine passende Pause gefunden.';
      $('st-tun').disabled = !n;
      $('st-tun').textContent = n > 1 ? `Alle ${n} kürzen` : 'Kürzen';
      male();
    } catch (e) {
      melde(e.message, true);
    }
  }, 120);
}

/** Pausenfeld öffnen oder schließen */

const stilleAuf = an => {
  $('stillefeld').hidden = !an;
  $('k-stille').setAttribute('aria-expanded', an);
  if (an) {
    sucheStille();
  } else {
    stille = null;
    male();
  }
};
$('k-stille').onclick = () => stilleAuf($('stillefeld').hidden);
$('st-zu').onclick = () => stilleAuf(false);
for (const i of ['st-ab', 'st-auf', 'st-fein']) {
  $(i).oninput = sucheStille;
}
$('st-tun').onclick = () => {
  halt();
  const n = stille?.pausen.length;
  nacheinander(async () => {
    setze(await api('/api/stille/' + satzprojekt.id, { ...stilleWerte(), tun: true }));
    melde(`${n} ${n === 1 ? 'Pause' : 'Pausen'} gekürzt. Mit Strg+Z nimmst du es zurück.`);
  });
};

// Klangschere, Copyright © 2026 herraleco
// SPDX-License-Identifier: GPL-3.0-or-later

// Oberfläche der Klangschere. Aufbau: Verbindung zum Rechenteil · Zeitplan · Zeitleiste · Tonkurve · Ganze Aufnahme · Satz · Abspielen · Projekt · Knöpfe · Mikrofon
// Kurze Namen in den Funktionen: x = Satz, f = gewählter Versuch (Fassung), S = Zeitplan, t = Zeit in Sekunden,
// g = Zeichenfläche, L = Liste, W und H = Breite und Höhe.

const $ = i => document.getElementById(i);

/** Neues Element bauen: Name, Eigenschaften, Inhalt */
const el = (t, o = {}, ...k) => {
  const e = Object.assign(document.createElement(t), o);
  e.append(...k);
  return e;
};

/** x auf den Bereich a bis b begrenzen */
const klemme = (x, a, b) => Math.min(b, Math.max(a, x));
let uebersicht = {};
let satzprojekt = null;
let bau = {};
let letzterFehler = 0;
let auftragskette = Promise.resolve();
let wellen = new Map();
let aktiv = null;
let wahl = null;
let zeiger = 0;
let zoom = 110;
let gesamtdatei = null;
let bisZeit = null;
let zug = null;
const hauptton = new Audio();
const videoanzeige = $('video');

/** Zahl mit deutschem Komma */
const komma = (x, n = 1) => x.toFixed(n).replace('.', ',');

/** Sekunden als 1:05 */
const uhr = s => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');

/** Zahl mit + oder − */
const mitVorzeichen = (x, n = 1) => (x > 0 ? '+' : '') + komma(x, n).replace('-', '−');
let meldungUhr;

/** Kurze Meldung unten einblenden */

function melde(t, fehler) {
  const m = $('meldung');
  m.textContent = t;
  m.className = fehler ? 'fehler' : '';
  m.hidden = false;
  clearTimeout(meldungUhr);
  meldungUhr = setTimeout(() => {
    return m.hidden = true;
  }, fehler ? 9000 : 4500);
}

/** Anfrage an den Rechenteil (Python). Sie bleibt im Programm, es gibt keinen Server */

async function api(pfad, daten, art) {
  let r;
  try {
    r = await fetch(pfad, daten === undefined && !art
      ? {}
      : {
        method: art || 'POST',
        body: daten instanceof Blob ? daten : JSON.stringify(daten || {}),
        headers: { 'Content-Type': daten instanceof Blob ? 'application/octet-stream' : 'application/json' }
      });
  } catch {
    throw Error('Die App antwortet nicht. Bitte schließen und neu starten.');
  }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(typeof j.detail === 'string' ? j.detail : 'Das hat nicht geklappt.');
  return j;
}

// Änderungen laufen nacheinander, damit nichts überholt wird

const nacheinander = f => {
  return auftragskette = auftragskette.then(f).catch(e => {
    melde(e.message, true);
    if (satzprojekt) {
      return api('/api/projekt/' + satzprojekt.id).then(p => setze(p, true)).catch(() => {});
    }
  });
};

/** Einen Satz ändern und den neuen Stand anzeigen */
const aendere = (id, d) => nacheinander(async () => setze(await api(`/api/satz/${satzprojekt.id}/${id}`, d)));

/** Gewählter Versuch eines Satzes */
const fassung = x => x && x.fassungen[x.wahl];

/** Der gerade gewählte Satz */
const satz = () => satzprojekt && satzprojekt.saetze.find(x => x.id === aktiv);

/** Wellenform einer Datei, wird beim ersten Mal geladen */

function welle(f) {
  const w = wellen.get(f.datei);
  if (!w) {
    wellen.set(f.datei, { laedt: true });
    api(`/api/welle/${satzprojekt.id}/${f.datei}`).then(a => {
      wellen.set(f.datei, a);
      male();
      if (satzprojekt && f === fassung(satz())) {
        zeigeRegler();
      }
    }).catch(() => wellen.delete(f.datei));
  }
  return w && !w.laedt ? w : null;
}

// ---- Zeitplan: Stücke und Pausen in Sekunden der fertigen Tonspur ----
/** Ausschnitte eines Satzes, beim Ziehen schon mit dem neuen Rand */
const teile = x => zug?.teile?.[x.id] ?? fassung(x).teile;

/** Pause nach einem Satz in Sekunden */
const pauseNach = x => zug?.pausen?.[x.id] ?? x.pause;

/** Stille vor dem ersten Satz */
const anfangszeit = () => zug?.start ?? satzprojekt.start;

/** Zeitplan: alle Stücke mit Anfang (t0) und Ende (t1) auf der Zeitleiste */

function plan() {
  const S = [];
  let t = anfangszeit();
  for (const x of satzprojekt.saetze) {
    const f = fassung(x);
    if (!f) continue;
    const q = f.regler.tempo || 1;
    const T = teile(x);
    T.forEach(([v, b, p], i) => {
      const l = i === T.length - 1;
      const d = (b - v) / q;
      const g = l ? pauseNach(x) : p;
      S.push({ x, f, i, letzt: l, von: v, bis: b, q, t0: t, t1: t + d, pause: g });
      t += d + g;
    });
  }
  S.dauer = S.length ? S.at(-1).t1 : 0;
  return S;
}

// Entwurf einer Änderung: Kopie aller Stücke, die man frei bearbeiten kann; ab() schickt nur, was anders ist

function entwurf() {
  const S = plan();
  const e = {
    start: anfangszeit(),
    S: S.map(s => ({ ...s })),
    vor: k => k ? e.S[k - 1].pause : e.start,
    setzVor(k, p) {
      p = Math.max(0, p);
      if (k) {
        e.S[k - 1].pause = p;
      } else {
        e.start = p;
      }
    },
    form() {
      const teile = {};
      const pausen = {};
      for (const x of satzprojekt.saetze) {
        if (fassung(x)) {
          teile[x.id] = [];
        }
      }
      for (const s of e.S) {
        teile[s.x.id].push([s.von, s.bis, s.pause]);
        pausen[s.x.id] = s.pause;
      }
      return { teile, pausen, start: e.start };
    },
    zeig() {
      zug = e.form();
      male();
    },
    ab() {
      const n = e.form();
      const s = {};
      for (const x of satzprojekt.saetze) {
        if (!fassung(x)) continue;
        const T = n.teile[x.id].map((y, i, L) => i === L.length - 1 ? [y[0], y[1], 0] : y);
        const alt = fassung(x).teile.map((y, i, L) => i === L.length - 1 ? [y[0], y[1], 0] : y);
        const d = {};
        if (JSON.stringify(T) !== JSON.stringify(alt)) {
          d.teile = T;
        }
        if (T.length && Math.abs(n.pausen[x.id] - x.pause) > 1e-6) {
          d.pause = n.pausen[x.id];
        }
        if (Object.keys(d).length) {
          s[x.id] = d;
        }
      }
      if (!Object.keys(s).length && n.start === satzprojekt.start) {
        zug = null;
        male();
        return;
      }
      zug = n;
      male();
      return nacheinander(async () => {
        try {
          setze(await api('/api/schnitt/' + satzprojekt.id, { saetze: s, start: n.start }));
        } finally {
          zug = null;
          male();
        }
      });
    }
  };
  return e;
}

/** Nummer des gewählten Stücks im Zeitplan, sonst -1 */
const findeStueck = (S, w) => w && w.art !== 'bereich' ? S.findIndex(s => s.x.id === w.id && s.i === w.i) : -1;

/** Stück am Zeiger teilen */

function schneide() {
  const S = plan();
  const k = S.findIndex(s => zeiger > s.t0 + .03 && zeiger < s.t1 - .03);
  if (k < 0) {
    melde('Der Zeiger steht in keinem Stück. Klick erst an die Stelle, an der du schneiden willst.');
    return;
  }
  const e = entwurf();
  const s = e.S[k];
  const m = Math.round((s.von + (zeiger - s.t0) * s.q) * 1000) / 1000;
  e.S.splice(k, 1, { ...s, bis: m, pause: 0 }, { ...s, von: m });
  waehle({ art: 'teil', id: s.x.id, i: s.i + 1 });
  e.ab();
}

/** Zeitbereich a bis b entfernen */

function schneideRaus(a, b) {
  const e = entwurf();
  const N = [];
  for (const s of e.S) {
    const l = Math.max(0, Math.min(b, s.t1 + s.pause) - Math.max(a, s.t1));
    const p = Math.round((s.pause - l) * 1000) / 1000;
    if (b <= s.t0 + .001 || a >= s.t1 - .001) {
      N.push({ ...s, pause: p });
      continue;
    }
    const li = a > s.t0 + .02;
    const re = b < s.t1 - .02;
    if (li) {
      N.push({ ...s, bis: s.von + (a - s.t0) * s.q, pause: re ? 0 : p });
    }
    if (re) {
      N.push({ ...s, von: s.von + (b - s.t0) * s.q, pause: p });
    }
    if (!li && !re && N.length && N.at(-1).x === s.x) {
      N.at(-1).pause = s.letzt ? p : N.at(-1).pause + p;
    }
  }
  e.S = N;
  const st = Math.max(0, Math.min(b, e.start) - a);
  if (a < e.start) {
    e.start -= st;
  }
  wahl = null;
  setzeZeiger(a);
  return e.ab();
}

/** Auswahl löschen: Stück, Pause oder Bereich */

function entferne() {
  if (!wahl) {
    melde('Wähle zuerst ein Stück, eine Pause oder einen Bereich aus.');
    return;
  }
  if (wahl.art === 'bereich') {
    schneideRaus(wahl.a, wahl.b);
    return;
  }
  const S = plan();
  const k = findeStueck(S, wahl);
  if (wahl.art === 'anfang') {
    const e = entwurf();
    e.start = 0;
    e.ab();
    return;
  }
  if (k < 0) return;
  const s = S[k];
  if (wahl.art === 'pause') {
    const e = entwurf();
    e.S[k].pause = 0;
    e.ab();
    return;
  }
  if ($('mit').checked) {
    schneideRaus(s.letzt && k && S[k - 1].x === s.x ? S[k - 1].t1 : s.t0, s.letzt ? s.t1 : s.t1 + s.pause);
  } else {
    const e = entwurf();
    const v = e.vor(k) + (s.t1 - s.t0) + s.pause;
    e.S.splice(k, 1);
    if (k && e.S[k - 1]) {
      e.S[k - 1].pause = v;
    } else {
      e.start = v;
    }
    wahl = null;
    e.ab();
  }
}

/** Stück k um d Sekunden schieben */

function verschiebe(e, k, d, mit) {
  const v = e.vor(k);
  d = Math.max(-v, d);
  if (!mit && k < e.S.length - 1) {
    d = Math.min(d, e.S[k].pause);
  }
  if (Math.abs(v + d) < .03) {
    d = -v;
  }
  e.setzVor(k, Math.round((v + d) * 1000) / 1000);
  if (!mit && k < e.S.length - 1) {
    e.S[k].pause = Math.round((e.S[k].pause - d) * 1000) / 1000;
  }
}

// ---- Zeichnen ----
/** Farbe aus dem Stylesheet lesen */
const farbe = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

/** Zeichenfläche scharf auf die Bildschirmauflösung einstellen */

function flaeche(c, b, h) {
  const r = devicePixelRatio || 1;
  if (c.width !== Math.round(b * r) || c.height !== Math.round(h * r)) {
    c.width = Math.round(b * r);
    c.height = Math.round(h * r);
  }
  c.style.width = b + 'px';
  const g = c.getContext('2d');
  g.setTransform(r, 0, 0, r, 0, 0);
  g.clearRect(0, 0, b, h);
  return g;
}
let zeichnenWartet = false;

/** Alles neu zeichnen, höchstens einmal je 12 ms */

function male() {
  if (zeichnenWartet) return;
  zeichnenWartet = true;
  setTimeout(() => {
    zeichnenWartet = false;
    if (satzprojekt && !$('arbeit').hidden) {
      maleLeiste();
      maleKurve();
      maleRoh();
      maleUeber();
    }
  }, 12);
}
const LINEAL_H = 20;
const STUECK_OBEN = 40;
const STUECK_UNTEN = 138; // Lineal, Oberkante und Unterkante der Stücke

function maleLeiste() {
  const R = $('rolle');
  const S = plan();
  const B = R.clientWidth;
  const ende = Math.max(S.dauer, satzprojekt.video?.dauer || 0, zeiger) + 3;
  $('innen').style.width = Math.max(B, ende * zoom) + 'px';
  const g = flaeche($('leiste-bild'), B, 150);
  const x0 = R.scrollLeft;
  const X = t => t * zoom - x0;
  if (document.activeElement !== $('pause') && !wahl) {
    $('pause').value = '';
  }
  const F = {
    text: farbe('--text'),
    leise: farbe('--leise'),
    linie: farbe('--linie'),
    ak: farbe('--akzent'),
    zart: farbe('--zart'),
    rot: farbe('--rot'),
    grund: farbe('--grund'),
    warn: farbe('--warn'),
    warnf: farbe('--warn-f')
  };
  g.font = '12px "Segoe UI",sans-serif';
  g.textBaseline = 'middle';
  g.fillStyle = F.grund;
  g.fillRect(0, 0, B, LINEAL_H);
  const st = [.1, .2, .5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800].find(s => s * zoom >= 62) || 1800;
  g.fillStyle = F.leise;
  g.strokeStyle = F.linie;
  for (let t = Math.floor(x0 / zoom / st) * st; X(t) < B; t += st) {
    const x = X(t);
    g.beginPath();
    g.moveTo(x, LINEAL_H - 6);
    g.lineTo(x, LINEAL_H);
    g.stroke();
    g.fillText(st < 1 ? komma(t) : uhr(t), x + 3, 9);
  }
  if (satzprojekt.video) {
    const x = X(satzprojekt.video.dauer);
    g.fillStyle = F.warn;
    g.fillRect(x, LINEAL_H, 2, 130);
    g.fillText('Videoende', x + 5, LINEAL_H + 10);
  }
  const pause = (t0, t1, an) => {
    const a = X(t0);
    const b = X(t1);
    if (b < 0 || a > B || t1 - t0 < .001) return;
    g.fillStyle = an ? F.zart : F.grund;
    g.fillRect(a, STUECK_OBEN, b - a, STUECK_UNTEN - STUECK_OBEN);
    if (an) {
      g.strokeStyle = F.ak;
      g.lineWidth = 2;
      g.strokeRect(a + 1, STUECK_OBEN + 1, Math.max(1, b - a - 2), STUECK_UNTEN - STUECK_OBEN - 2);
      g.lineWidth = 1;
    }
    if (b - a > 30) {
      g.fillStyle = F.leise;
      g.textAlign = 'center';
      g.fillText(komma(t1 - t0, 2) + (b - a > 44 ? ' s' : ''), (a + b) / 2, (STUECK_OBEN + STUECK_UNTEN) / 2);
      g.textAlign = 'left';
    }
  };
  pause(0, anfangszeit(), wahl?.art === 'anfang');
  S.forEach((s, k) => {
    const a = X(s.t0);
    const b = X(s.t1);
    const an = wahl?.art === 'teil' && wahl.id === s.x.id && wahl.i === s.i;
    const mein = s.x.id === aktiv;
    if (k < S.length - 1) {
      pause(s.t1, s.t1 + s.pause, wahl?.art === 'pause' && wahl.id === s.x.id && wahl.i === s.i);
    }
    if (b < 0 || a > B) return;
    g.fillStyle = F.zart;
    g.beginPath();
    g.roundRect(a, STUECK_OBEN, Math.max(2, b - a), STUECK_UNTEN - STUECK_OBEN, 5);
    g.fill();
    const w = welle(s.f);
    const sp = ansicht !== 'welle' && spektrum(s.f);
    g.save();
    g.clip();
    if (sp) {
      g.imageSmoothingEnabled = true;
      const j = 100 / sp.schritt;
      g.drawImage(sp, s.von * j, 0, Math.max(.5, (s.bis - s.von) * j), 96, a, STUECK_OBEN, b - a, STUECK_UNTEN - STUECK_OBEN);
      if (!mein) {
        g.fillStyle = F.grund;
        g.globalAlpha = .25;
        g.fillRect(a, STUECK_OBEN, b - a, STUECK_UNTEN - STUECK_OBEN);
        g.globalAlpha = 1;
      }
    }
    if (w && ansicht !== 'spektrum') {
      const m = (STUECK_OBEN + STUECK_UNTEN) / 2 + 6;
      const h = (STUECK_UNTEN - STUECK_OBEN) / 2 - 10;
      g.fillStyle = sp ? '#fff' : mein ? F.ak : F.leise;
      g.globalAlpha = sp ? .5 : mein ? .75 : .55;
      for (let x = Math.max(0, Math.floor(a)); x < Math.min(B, b); x++) {
        const u = s.von + (x - a) / zoom * s.q;
        const i = Math.floor(u * 100);
        const n = Math.max(1, Math.round(s.q / zoom * 100));
        let p = 0;
        for (let j = i; j < i + n; j++) {
          p = Math.max(p, w.welle[j] || 0);
        }
        const y = Math.max(.6, p / 100 * h);
        g.fillRect(x, m - y, 1, y * 2);
      }
      g.globalAlpha = 1;
      if (w.mitte) {
        const d = bogenwerte(w, s.f.regler);
        g.strokeStyle = sp ? '#fff' : F.text;
        g.lineWidth = 1.5;
        g.beginPath();
        let auf = false;
        for (let i = Math.floor(s.von * 100); i < s.bis * 100; i++) {
          if (w.hz[i] == null) {
            auf = false;
            continue;
          }
          const y = klemme((STUECK_OBEN + STUECK_UNTEN) / 2 + 6 - (halbtonwert(w, i) + d[i]) * 3, STUECK_OBEN + 4, STUECK_UNTEN - 4);
          const x = a + (i / 100 - s.von) / s.q * zoom;
          if (auf) {
            g.lineTo(x, y);
          } else {
            g.moveTo(x, y);
          }
          auf = true;
        }
        g.stroke();
        g.lineWidth = 1;
      }
    }
    g.restore();
    g.strokeStyle = an ? F.ak : F.linie;
    g.lineWidth = an ? 2.5 : 1;
    g.beginPath();
    g.roundRect(a, STUECK_OBEN, Math.max(2, b - a), STUECK_UNTEN - STUECK_OBEN, 5);
    g.stroke();
    g.lineWidth = 1;
  });
  satzprojekt.saetze.forEach((x, n) => {
    const M = S.filter(s => s.x === x);
    if (!M.length) return;
    const a = X(M[0].t0);
    const b = X(M.at(-1).t1);
    if (b < 0 || a > B) return;
    g.fillStyle = x.id === aktiv ? F.ak : status(x) ? F.warnf : F.linie;
    g.beginPath();
    g.roundRect(a, LINEAL_H + 3, Math.max(3, b - a - 1), 14, 4);
    g.fill();
    g.save();
    g.clip();
    g.fillStyle = x.id === aktiv ? farbe('--akzent-text') : F.text;
    g.fillText(`${n + 1}${status(x) ? ' ?' : ''}  ${x.text}`, Math.max(a, 0) + 5, LINEAL_H + 10.5);
    g.restore();
  });
  if (stille) {
    for (const [a, b, c] of stille.pausen) {
      const x = X(a);
      const y = X(b);
      if (y < 0 || x > B) continue;
      g.fillStyle = F.warn;
      g.globalAlpha = .3;
      g.fillRect(x, LINEAL_H, y - x, 130);
      g.globalAlpha = 1;
      g.fillRect(x, STUECK_UNTEN + 2, y - x, 4);
      g.fillStyle = F.zart;
      g.fillRect(x + (y - x - c * zoom) / 2, STUECK_UNTEN + 2, c * zoom, 4);
    }
  }
  if (wahl?.art === 'bereich') {
    g.fillStyle = F.rot;
    g.globalAlpha = .22;
    g.fillRect(X(wahl.a), LINEAL_H, (wahl.b - wahl.a) * zoom, 130);
    g.globalAlpha = 1;
  }
  const x = X(zeiger);
  g.fillStyle = F.rot;
  g.fillRect(x - 1, 0, 2, 150);
  g.beginPath();
  g.moveTo(x - 6, 0);
  g.lineTo(x + 6, 0);
  g.lineTo(x, 9);
  g.fill();
  $('zeit').textContent = `${uhr(zeiger)},${Math.floor(zeiger * 10 % 10)} / ${uhr(S.dauer)}`;
  const k = wahl?.art === 'anfang' ? -1 : findeStueck(S, wahl);
  const pf = $('pause');
  pf.disabled = !(wahl?.art === 'anfang' || k >= 0 && k < S.length - 1);
  if (document.activeElement !== pf && (k >= 0 || wahl?.art === 'anfang')) {
    pf.value = Math.round((k < 0 ? anfangszeit() : S[k].pause) * 100) / 100;
  }
}

/** Zeiger setzen und bei Bedarf mitscrollen */

function setzeZeiger(t, folge = true) {
  zeiger = Math.max(0, t);
  if (folge) {
    const R = $('rolle');
    const x = zeiger * zoom;
    if (x < R.scrollLeft + 10 || x > R.scrollLeft + R.clientWidth - 40) {
      R.scrollLeft = x - R.clientWidth * .25;
    }
  }
  if (satzprojekt?.video && hauptton.paused && videoanzeige.readyState && zeiger < videoanzeige.duration) {
    videoanzeige.currentTime = zeiger;
  }
  male();
}

/** Etwas auf der Zeitleiste auswählen */

function waehle(w, zeig = true) {
  wahl = w;
  if (w?.id && w.id !== aktiv) {
    aktiv = w.id;
    zeigeSatz();
  }
  male();
}

// ---- Zeitleiste mit der Maus ----
{
  const R = $('rolle');
  const C = $('leiste-bild');
  const ort = e => {
    const r = C.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top, t: (e.clientX - r.left + R.scrollLeft) / zoom };
  };
  const treffer = o => {
    const S = plan();
    if (o.y < LINEAL_H) return { art: 'lineal' };
    for (let k = 0; k < S.length; k++) {
      const s = S[k];
      const a = s.t0 * zoom;
      const b = s.t1 * zoom;
      const x = o.t * zoom;
      const r = Math.min(7, (b - a) / 4);
      if (o.y >= STUECK_OBEN && x >= a - 2 && x <= a + r) return { art: 'links', k, s };
      if (o.y >= STUECK_OBEN && x >= b - r && x <= b + 2) return { art: 'rechts', k, s };
      if (x >= a && x <= b) return { art: 'teil', k, s };
      if (k < S.length - 1 && x > b && x < b + s.pause * zoom) return { art: 'pause', k, s };
    }
    return o.t < satzprojekt.start ? { art: 'anfang' } : { art: 'leer' };
  };
  let z = null;
  C.onpointerdown = e => {
    if (e.button) return;
    const o = ort(e);
    const h = treffer(o);
    C.setPointerCapture(e.pointerId);
    R.focus({ preventScroll: true });
    z = { o, h, bewegt: false, basis: zug }; // basis: Stand beim Anfassen. Jede Bewegung rechnet von dort, sonst summiert sich der Weg
    if (e.shiftKey) {
      z.h = { art: 'bereich' };
      return;
    }
    if (h.art === 'lineal' || h.art === 'leer') {
      halt();
      setzeZeiger(o.t, false);
      z.h = { art: 'lineal' };
    } else if (h.art === 'pause') {
      waehle({ art: 'pause', id: h.s.x.id, i: h.s.i });
    } else if (h.art === 'anfang') {
      waehle({ art: 'anfang' });
    } else {
      waehle({ art: 'teil', id: h.s.x.id, i: h.s.i });
    }
  };
  C.onpointermove = e => {
    const o = ort(e);
    if (!z) {
      const h = treffer(o).art;
      C.style.cursor = e.shiftKey
        ? 'crosshair'
        : h === 'links' || h === 'rechts' ? 'ew-resize' : h === 'teil' ? 'grab' : 'default';
      return;
    }
    if (!z.bewegt && Math.abs(o.x - z.o.x) < 4 && z.h.art !== 'lineal') return;
    z.bewegt = true;
    const { art, k, s } = z.h;
    const d = o.t - z.o.t;
    if (art === 'lineal') {
      setzeZeiger(o.t, false);
      return;
    }
    if (art === 'bereich') {
      wahl = { art, a: Math.max(0, Math.min(z.o.t, o.t)), b: Math.max(z.o.t, o.t) };
      male();
      return;
    }
    if (art === 'pause' || art === 'anfang') return;
    halt();
    zug = z.basis;
    z.e = entwurf();
    const n = z.e.S[k];
    const r = x => Math.round(x * 1000) / 1000;
    const mit = $('mit').checked;
    if (art === 'teil') {
      C.style.cursor = 'grabbing';
      verschiebe(z.e, k, d, mit);
    }
    if (art === 'links') {
      const v = klemme(s.von + d * s.q, 0, s.bis - .05);
      const u = (v - s.von) / s.q;
      n.von = r(v);
      z.e.setzVor(k, r(z.e.vor(k) + u));
    }
    if (art === 'rechts') {
      const b = klemme(s.bis + d * s.q, s.von + .05, s.f.dauer);
      const u = (b - s.bis) / s.q;
      n.bis = r(b);
      if (!mit) {
        n.pause = r(Math.max(0, n.pause - u));
      }
    }
    z.e.zeig();
  };
  C.onpointerup = e => {
    const y = z;
    z = null;
    if (!y) return;
    C.style.cursor = '';
    if (y.e) {
      y.e.ab();
      return;
    }
    if (!y.bewegt && ['teil', 'links', 'rechts'].includes(y.h.art)) {
      halt();
      setzeZeiger(y.o.t, false);
    }
  };
  C.onpointercancel = () => {
    z = null;
    zug = null;
    male();
  };
  C.ondblclick = e => {
    const h = treffer(ort(e));
    if (h.s) {
      spieleSatz(h.s.x.id);
    }
  };
  R.onscroll = male;
  R.addEventListener('wheel', e => {
    if (e.ctrlKey) {
      e.preventDefault();
      const o = ort(e);
      $('zoom').value = +$('zoom').value - Math.sign(e.deltaY) * 4;
      setzeZoom(o.t, o.x);
    } else if (!e.shiftKey && Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
      e.preventDefault();
      R.scrollLeft += e.deltaY;
    }
  }, { passive: false });
}

/** Kleinster Maßstab: die ganze Aufnahme passt ins Bild */
const weit = () => Math.min(20, ($('rolle').clientWidth - 10) / Math.max(1, satzprojekt ? plan().dauer : 1)); // ganz links am Regler ist auch eine lange Datei ganz zu sehen

function passend() {
  const W = $('rolle').clientWidth - 10;
  const lo = weit();
  $('zoom').value = klemme(Math.log(W / Math.max(.5, plan().dauer) / lo) / Math.log(800 / lo) * 100, 0, 100);
  setzeZoom(0, 0);
}

/** Maßstab nach dem Schieberegler setzen */

function setzeZoom(t = zeiger, x) {
  const R = $('rolle');
  x ??= klemme(zeiger * zoom - R.scrollLeft, 0, R.clientWidth);
  const lo = weit();
  zoom = lo * Math.pow(800 / lo, $('zoom').value / 100);
  maleLeiste();
  R.scrollLeft = t * zoom - x;
  male();
}

// ---- Tonkurve (dieselbe Rechnung wie verlauf() in stimmen_kurve.py) ----
/** Geglättete Tonhöhe an der Stelle i in Halbtönen */

function halbtonwert(w, i) {
  if (!w.st) {
    const n = w.hz.length;
    const v = [];
    w.hz.forEach((h, i) => h != null && v.push(i));
    const s = new Float32Array(n);
    if (v.length && w.mitte) {
      let j = 0;
      for (let i = 0; i < n; i++) {
        while (j < v.length - 1 && v[j + 1] <= i) {
          j++;
        }
        const a = v[j];
        const b = v[Math.min(j + 1, v.length - 1)];
        const h = k => 12 * Math.log2(w.hz[k] / w.mitte);
        s[i] = i <= a || a === b ? h(a) : h(a) + (h(b) - h(a)) * (i - a) / (b - a);
      }
      const g = [...Array(9)].map((_, k) => .5 - .5 * Math.cos(2 * Math.PI * k / 8));
      const q = g.reduce((a, b) => a + b);
      const z = s.slice();
      for (let i = 0; i < n; i++) {
        let m = 0;
        for (let k = 0; k < 9; k++) {
          m += g[k] * z[klemme(i + k - 4, 0, n - 1)];
        }
        s[i] = m / q;
      }
    }
    w.st = s;
    w.v = v;
  }
  return w.st[i] || 0;
}

/** Tonkurve mit den Reglern verrechnet, in Halbtönen */

function bogenwerte(w, k) {
  halbtonwert(w, 0);
  const n = w.hz.length;
  const d = new Float32Array(n);
  const P = k.punkte || [];
  const e = (w.v.at(-1) ?? n) * .01;
  const l = Math.min(.45, Math.max(.18, e * .35));
  let j = 0;
  for (let i = 0; i < n; i++) {
    const t = i * .01;
    let y = k.lage || 0;
    if (w.v.length) {
      y += ((k.melodie ?? 1) - 1) * klemme(w.st[i], -9, 9);
      const x = klemme((t - (e - l)) / (l * .75), 0, 1);
      y += (k.ende || 0) * x * x * (3 - 2 * x);
    }
    if (P.length) {
      while (j < P.length - 1 && P[j + 1][0] <= t) {
        j++;
      }
      const a = P[j];
      const b = P[Math.min(j + 1, P.length - 1)];
      y += t <= a[0] || a === b ? a[1] : a[1] + (b[1] - a[1]) * (t - a[0]) / (b[0] - a[0]);
    }
    d[i] = klemme(y, -14, 14);
  }
  return d;
}
let kurvenzug = null;
let reglerEntwurf = null; // Zug an einem Punkt, noch nicht gespeicherte Regler
const regler = () => reglerEntwurf || fassung(satz())?.regler || {};

/** Ziehpunkte der Tonkurve */

function punkte(w, k) {
  if (k.punkte?.length) return k.punkte.map(p => [...p]);
  halbtonwert(w, 0);
  const v = w.v.length > 12 ? w.v : w.hz.map((_, i) => i);
  return [0, .2, .4, .6, .8, 1].map(q => [v[Math.round((v.length - 1) * q)] / 100, 0]);
}
const KURVE_HOEHE = 225;
const PIXEL_JE_HALBTON = 8.5;

/** Umrechnung zwischen Zeit, Tonhöhe und Pixeln der Tonkurve */

function kurvenMassstab(f, B) {
  return {
    X: t => 12 + t / f.dauer * (B - 24),
    T: x => (x - 12) / (B - 24) * f.dauer,
    Y: s => KURVE_HOEHE / 2 - s * PIXEL_JE_HALBTON
  };
}

/** Tonkurve des Satzes zeichnen */

function maleKurve() {
  const c = $('kurve');
  const f = fassung(satz());
  const B = c.parentElement.clientWidth;
  $('bogen').style.visibility = f ? '' : 'hidden';
  if (!f || !B) return;
  const g = flaeche(c, B, KURVE_HOEHE);
  const w = welle(f);
  if (!w) return;
  const { X, Y } = kurvenMassstab(f, B);
  const k = regler();
  const d = bogenwerte(w, k);
  const ak = farbe('--akzent');
  const le = farbe('--leise');
  const li = farbe('--linie');
  g.font = '12px "Segoe UI",sans-serif';
  g.fillStyle = li;
  for (const s of [-10, -5, 5, 10]) {
    g.fillRect(0, Y(s), B, 1);
  }
  g.fillStyle = le;
  g.fillRect(0, Y(0), B, 1);
  g.fillText('hoch', 6, 14);
  g.fillText('tief', 6, KURVE_HOEHE - 7);
  g.globalAlpha = .28;
  for (let x = 12; x < B - 12; x++) {
    const a = Math.floor((x - 12) / (B - 24) * w.welle.length);
    const b = Math.max(a + 1, Math.ceil((x - 11) / (B - 24) * w.welle.length));
    let p = 0;
    for (let i = a; i < b; i++) {
      p = Math.max(p, w.welle[i] || 0);
    }
    g.fillRect(x, KURVE_HOEHE / 2 - p * .9, 1, p * 1.8);
  }
  g.globalAlpha = 1;
  let v = 0;
  g.fillStyle = farbe('--grund');
  g.globalAlpha = .75;
  for (const [a, b] of [...teile(satz()), [f.dauer, f.dauer]]) {
    if (a > v + .005) {
      g.fillRect(X(v), 0, X(a) - X(v), KURVE_HOEHE);
    }
    v = b;
  }
  g.globalAlpha = 1;
  const linie = (um, farb, br, strich) => {
    g.strokeStyle = farb;
    g.lineWidth = br;
    g.setLineDash(strich);
    g.beginPath();
    let auf = false;
    for (let i = 0; i < w.hz.length; i++) {
      if (w.hz[i] == null) {
        auf = false;
        continue;
      }
      const x = X(i * .01);
      const y = klemme(Y(w.st[i] + (um ? um[i] : 0)), 3, KURVE_HOEHE - 3);
      if (auf) {
        g.lineTo(x, y);
      } else {
        g.moveTo(x, y);
      }
      auf = true;
    }
    g.stroke();
    g.setLineDash([]);
    g.lineWidth = 1;
  };
  if (d.some(x => Math.abs(x) > .05)) {
    linie(null, le, 1.5, [4, 4]);
  }
  linie(d, ak, 3.5, []);
  const Q = punkte(w, k);
  g.strokeStyle = ak;
  g.globalAlpha = .5;
  g.beginPath();
  Q.forEach(([t], n) => {
    const i = klemme(Math.round(t * 100), 0, d.length - 1);
    const y = klemme(Y(w.st[i] + d[i]), 8, KURVE_HOEHE - 8);
    if (n) {
      g.lineTo(X(t), y);
    } else {
      g.moveTo(X(t), y);
    }
  });
  g.globalAlpha = 1;
  Q.forEach(([t], n) => {
    const i = klemme(Math.round(t * 100), 0, d.length - 1);
    const y = klemme(Y(w.st[i] + d[i]), 8, KURVE_HOEHE - 8);
    g.fillStyle = farbe('--flaeche');
    g.strokeStyle = ak;
    g.lineWidth = kurvenzug?.n === n ? 5 : 3;
    g.beginPath();
    g.arc(X(t), y, 8, 0, 7);
    g.fill();
    g.stroke();
  });
  g.lineWidth = 1;
  const S = plan().find(s => s.x.id === aktiv && zeiger >= s.t0 && zeiger <= s.t1);
  if (S) {
    g.fillStyle = farbe('--rot');
    g.fillRect(X(S.von + (zeiger - S.t0) * S.q) - 1, 0, 2, KURVE_HOEHE);
  }
}
{
  const c = $('kurve');
  const ort = e => {
    const r = c.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  };
  const lage = e => {
    const f = fassung(satz());
    const w = f && welle(f);
    if (!w) return null;
    const [x, y] = ort(e);
    const k = kurvenMassstab(f, c.clientWidth);
    const d = bogenwerte(w, regler());
    const Q = punkte(w, regler());
    let n = -1;
    let m = 18;
    Q.forEach(([t], j) => {
      const i = klemme(Math.round(t * 100), 0, d.length - 1);
      const a = Math.hypot(k.X(t) - x, klemme(k.Y(w.st[i] + d[i]), 8, KURVE_HOEHE - 8) - y);
      if (a < m) {
        m = a;
        n = j;
      }
    });
    return { x, y, k, Q, n, f, w };
  };
  c.onpointerdown = e => {
    if (e.button) return;
    const o = lage(e);
    if (!o) return;
    halt();
    let { Q, n } = o;
    if (n < 0) {
      const t = klemme(Math.round(o.k.T(o.x) * 100) / 100, 0, o.f.dauer);
      const a = Q.findLast(p => p[0] <= t);
      const b = Q.find(p => p[0] > t);
      const y = !a ? b[1] : !b ? a[1] : a[1] + (b[1] - a[1]) * (t - a[0]) / (b[0] - a[0]);
      Q.push([t, y]);
      Q.sort((a, b) => a[0] - b[0]);
      n = Q.findIndex(p => p[0] === t);
    }
    c.setPointerCapture(e.pointerId);
    kurvenzug = { n, Q, y: o.y, alt: Q[n][1], neu: o.n < 0, bewegt: false };
    reglerEntwurf = { ...regler(), punkte: Q };
    maleKurve();
  };
  c.onpointermove = e => {
    if (!kurvenzug) {
      const o = lage(e);
      c.style.cursor = o && o.n >= 0 ? 'ns-resize' : 'pointer';
      return;
    }
    const y = ort(e)[1];
    if (Math.abs(y - kurvenzug.y) > 2) {
      kurvenzug.bewegt = true;
    }
    if (!kurvenzug.bewegt) return;
    kurvenzug.Q[kurvenzug.n][1] = klemme(Math.round((kurvenzug.alt + (kurvenzug.y - y) / PIXEL_JE_HALBTON) * 10) / 10, -14, 14);
    zeigeRegler();
    male();
  };
  c.onpointerup = () => {
    const z = kurvenzug;
    kurvenzug = null;
    if (!z) return;
    if (z.bewegt || z.neu) {
      speichereRegler(z.bewegt);
    } else {
      reglerEntwurf = null;
      male();
    }
  };
  c.onpointercancel = () => {
    kurvenzug = reglerEntwurf = null;
    male();
  };
  c.ondblclick = e => {
    const o = lage(e);
    if (!o || o.n < 0 || o.Q.length < 2) return;
    o.Q.splice(o.n, 1);
    reglerEntwurf = { ...regler(), punkte: o.Q };
    speichereRegler(true);
  };
}

/** Gezogene Regler übernehmen, auf Wunsch gleich anhören */

function speichereRegler(hoeren) {
  const id = aktiv;
  const r = reglerEntwurf;
  if (!r) return;
  male();
  aendere(id, { regler: r }).then(() => {
    if (reglerEntwurf === r) {
      reglerEntwurf = null;
    }
    zeigeRegler();
    male();
    if (hoeren && $('vorspielen').checked && aktiv === id) {
      spieleSatz(id);
    }
  });
}

// Satzende ohne den Regler „Satzende“, aber mit Punkten und Melodie: So zeigt der Regler immer, was man hört

const endwert = () => {
  const f = fassung(satz());
  const w = f && welle(f);
  if (!w) return f?.hoehe ?? 0;
  const d = bogenwerte(w, { ...regler(), ende: 0, lage: 0 });
  const v = w.v.slice(-12);
  return (w.ende ?? 0) + (v.length ? v.reduce((s, i) => s + d[i], 0) / v.length : 0);
};

/** Regler auf die Werte des Satzes stellen */

function zeigeRegler() {
  const k = regler();
  const e = endwert() + (k.ende || 0);
  $('r-ende').value = e;
  $('w-ende').textContent = mitVorzeichen(+e);
  $('r-lage').value = k.lage || 0;
  $('w-lage').textContent = mitVorzeichen(k.lage || 0);
  $('r-melodie').value = k.melodie ?? 1;
  $('w-melodie').textContent = Math.round((k.melodie ?? 1) * 100) + ' %';
  $('r-tempo').value = k.tempo || 1;
  $('w-tempo').textContent = Math.round((k.tempo || 1) * 100) + ' %';
  $('r-weg').disabled = !Object.keys(k).length;
}
for (const n of ['ende', 'lage', 'melodie', 'tempo']) {
  const r = $('r-' + n);
  r.oninput = () => {
    reglerEntwurf = { ...regler(), [n]: n === 'ende' ? klemme(+r.value - endwert(), -14, 14) : +r.value };
    zeigeRegler();
    male();
  };
  r.onchange = () => {
    if (!reglerEntwurf) {
      r.oninput();
    }
    speichereRegler(true);
  };
}
for (const b of document.querySelectorAll('[data-e]')) {
  b.onclick = () => {
    const z = +b.dataset.e;
    reglerEntwurf = { ...regler(), ende: klemme(z - endwert(), -14, 14) };
    zeigeRegler();
    speichereRegler(true);
  };
}
$('r-weg').onclick = () => {
  reglerEntwurf = {};
  speichereRegler(true);
};

// ---- Ganze Aufnahme: welche Stelle gehört zu welchem Satz? ----
const ROH_MASSSTAB = 18;
const rohWellen = new Map();
const rohton = new Audio();
let rohDatei = null;
let rohAuswahl = null;
let rohBisZeit = 0; // Pixel je Sekunde, Lautstärken, gewählte Aufnahme, markierte Stelle

function rohdaten() {
  if (!rohDatei) return null;
  const k = satzprojekt.id + rohDatei;
  const w = rohWellen.get(k);
  if (!w) {
    rohWellen.set(k, {});
    api(`/api/rohwelle/${satzprojekt.id}/${rohDatei}`).then(a => {
      rohWellen.set(k, a);
      male();
    }).catch(() => rohWellen.delete(k));
  }
  return w?.welle ? w : null;
}

/** Alle Stellen der ganzen Aufnahme, die zu Sätzen gehören */

const rohstellen = () => {
  const L = [];
  satzprojekt.saetze.forEach((x, n) => x.fassungen.forEach((f, i) => {
    if (f.aufnahme === rohDatei) {
      f.stellen.forEach(([v, b]) => L.push({ v, b, x, n, i, an: i === x.wahl }));
    }
  }));
  for (const [v, b] of satzprojekt.aufnahmen.find(a => a.datei === rohDatei)?.rest || []) {
    L.push({ v, b, x: null, an: false });
  }
  return L.sort((a, b) => a.an - b.an);
};

/** Ganze Aufnahme zeichnen */

function maleRoh() {
  const a = satzprojekt.aufnahmen.find(a => a.datei === rohDatei);
  $('roh').hidden = !a;
  if (!a || !$('roh').open) return;
  const R = $('rohrolle');
  const W = R.clientWidth;
  $('rohinnen').style.width = Math.max(W, a.dauer * ROH_MASSSTAB + 20) + 'px';
  const g = flaeche($('rohbild'), W, 62);
  const x0 = R.scrollLeft;
  const X = t => t * ROH_MASSSTAB - x0;
  const w = rohdaten();
  const ak = farbe('--akzent');
  const le = farbe('--leise');
  g.font = '11px "Segoe UI",sans-serif';
  g.textBaseline = 'middle';
  const S = rohstellen();
  for (const s of S) {
    const x = X(s.v);
    const b = X(s.b);
    if (b < 0 || x > W) continue;
    g.fillStyle = s.an ? farbe('--zart') : farbe('--grund');
    g.fillRect(x, 14, b - x, 46);
    if (s.an && s.x.id === aktiv) {
      g.strokeStyle = ak;
      g.lineWidth = 2;
      g.strokeRect(x + 1, 15, Math.max(1, b - x - 2), 44);
      g.lineWidth = 1;
    }
  }
  if (w) {
    let i0 = Math.max(0, Math.floor(x0 / ROH_MASSSTAB * 20));
    for (let i = i0; i < w.welle.length && X(i / 20) < W; i++) {
      const t = i / 20;
      const s = S.findLast(s => t >= s.v - .03 && t < s.b);
      const h = Math.max(.5, w.welle[i] * .2);
      g.fillStyle = s?.an ? ak : le;
      g.globalAlpha = s?.an ? .85 : .45;
      g.fillRect(X(t), 37 - h, Math.max(.8, ROH_MASSSTAB / 20), h * 2);
    }
    g.globalAlpha = 1;
  }
  let letzt = -99;
  for (const s of [...S].sort((a, b) => a.v - b.v)) {
    if (!s.x) continue;
    const x = X(s.v);
    const k = s.n + 1 + '';
    if (x - letzt < 14 || x < -20 || x > W) continue;
    g.fillStyle = s.an ? s.x.id === aktiv ? ak : farbe('--text') : le;
    g.fillText(s.an ? k : `(${k})`, x + 1, 7);
    letzt = x + (s.an ? 0 : 8);
  }
  if (rohAuswahl) {
    g.fillStyle = farbe('--rot');
    g.globalAlpha = .25;
    g.fillRect(X(rohAuswahl[0]), 0, Math.max(2, (rohAuswahl[1] - rohAuswahl[0]) * ROH_MASSSTAB), 62);
    g.globalAlpha = 1;
  }
  if (!rohton.paused) {
    g.fillStyle = farbe('--rot');
    g.fillRect(X(rohton.currentTime) - 1, 0, 2, 62);
  }
  $('roh-spiel').disabled = !rohAuswahl;
  $('roh-nimm').disabled = !rohAuswahl || !satz();
  $('roh-nimm').textContent = satz()
    ? `Für ${satzOderStueck()} ${satzprojekt.saetze.indexOf(satz()) + 1} nehmen`
    : 'Für diesen Satz nehmen';
}
{
  const c = $('rohbild');
  const R = $('rohrolle');
  const T = e => Math.max(0, (e.clientX - c.getBoundingClientRect().left + R.scrollLeft) / ROH_MASSSTAB);
  let z = null;
  c.onpointerdown = e => {
    if (e.button) return;
    c.setPointerCapture(e.pointerId);
    z = { t: T(e), x: e.clientX, bewegt: false };
  };
  c.onpointermove = e => {
    if (!z) return;
    if (Math.abs(e.clientX - z.x) > 4) {
      z.bewegt = true;
    }
    if (z.bewegt) {
      const t = Math.min(T(e), satzprojekt.aufnahmen.find(a => a.datei === rohDatei).dauer);
      rohAuswahl = [Math.min(z.t, t), Math.max(z.t, t)];
      male();
    }
  };
  c.onpointerup = e => {
    const y = z;
    z = null;
    if (!y) return;
    if (!y.bewegt) {
      const s = rohstellen().findLast(s => y.t >= s.v - .05 && y.t <= s.b + .05);
      rohAuswahl = s ? [s.v, s.b] : null;
      if (s?.x && s.an) {
        geheZu(s.x.id, false);
      }
      male();
    }
    if (rohAuswahl) {
      rohSpiel();
    }
  };
  c.onpointercancel = () => {
    z = null;
  };
  R.onscroll = male;
  R.addEventListener('wheel', e => {
    if (!e.shiftKey && Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
      e.preventDefault();
      R.scrollLeft += e.deltaY;
    }
  }, { passive: false });
  $('roh').ontoggle = male;
}
let rohlaufUhr;

/** Zeiger beim Anhören der ganzen Aufnahme bewegen */

function rohlauf() {
  clearTimeout(rohlaufUhr);
  if (rohton.paused) return;
  if (rohton.currentTime >= rohBisZeit) {
    rohton.pause();
    return;
  }
  male();
  rohlaufUhr = setTimeout(rohlauf, 30);
}

/** Markierte Stelle der ganzen Aufnahme abspielen */

async function rohSpiel() {
  if (!rohAuswahl) return;
  halt();
  const q = `/ton/${satzprojekt.id}/${rohDatei}`;
  if (rohton.getAttribute('src') !== q) {
    rohton.src = q;
  }
  rohBisZeit = rohAuswahl[1];
  rohton.currentTime = rohAuswahl[0];
  try {
    await rohton.play();
  } catch (e) {
    if (e.name !== 'AbortError') {
      melde('Die Aufnahme lässt sich nicht abspielen.', true);
    }
  }
}
rohton.onplay = () => {
  $('roh-spiel').textContent = '❚❚ Pause';
  rohlauf();
};
rohton.onpause = rohton.onended = () => {
  $('roh-spiel').textContent = '▶ Stelle anhören';
  male();
};
$('roh-spiel').onclick = () => rohton.paused ? rohSpiel() : rohton.pause();
$('roh-nimm').onclick = () => {
  const [von, bis] = rohAuswahl;
  const id = aktiv;
  const n = satzprojekt.saetze.indexOf(satz()) + 1;
  rohAuswahl = null;
  rohton.pause();
  nacheinander(async () => {
    setze(await api(`/api/stelle/${satzprojekt.id}/${id}`, { aufnahme: rohDatei, von, bis }));
    melde(`Die Stelle gehört jetzt zu ${satzOderStueck()} ${n}. Die Ränder kannst du auf der Zeitleiste ziehen.`);
    geheZu(id);
  });
};
$('rohwahl').onchange = () => {
  rohDatei = $('rohwahl').value;
  rohAuswahl = null;
  male();
};

/** Stelle eines Satzes in der ganzen Aufnahme zeigen */

function zeigeRoh(id) {
  const f = fassung(satzprojekt.saetze.find(x => x.id === id));
  if (!f?.stellen) return;
  if (rohDatei !== f.aufnahme) {
    rohDatei = f.aufnahme;
    $('rohwahl').value = rohDatei;
    rohAuswahl = null;
  }
  const R = $('rohrolle');
  const x = f.stellen[0][0] * ROH_MASSSTAB;
  if (x < R.scrollLeft + 20 || x > R.scrollLeft + R.clientWidth - 120) {
    R.scrollLeft = x - R.clientWidth * .3;
  }
}

// ---- Satz ----

// Was ist mit dem Satz? '' = in Ordnung, sonst ein Hinweis zum Prüfen

function status(x) {
  const f = fassung(x);
  if (satzprojekt.frei) return '';
  if (!f) return satzprojekt.geklont ? '' : 'fehlt';
  if (x.geprueft) return '';
  return f.fehlt?.length ? 'woerter' : f.unsicher ? 'unsicher' : '';
}

/** Text dazu, was an einem Satz zu prüfen ist */
const hinweis = x => ({
  fehlt: 'Diesen Satz habe ich in der Aufnahme nicht gefunden. Sprich ihn neu ein, such die Stelle unten in der ganzen Aufnahme oder lass ihn weg.',
  woerter: `Hör bitte kurz rein. Vielleicht fehlt: „${(fassung(x)?.fehlt || []).slice(0, 9).join(' ')}${fassung(x)?.fehlt?.length > 9
    ? ' …'
    : ''}“`,
  unsicher: 'Hör bitte kurz rein, ob Anfang und Ende stimmen.'
})[status(x)] || '';

/** In freien Projekten heißt es Stück, sonst Satz */
const satzOderStueck = () => satzprojekt?.frei ? 'Stück' : 'Satz';

/** Textfeld so hoch machen wie sein Inhalt */

const passeTexthoehe = () => {
  const t = $('s-text');
  t.style.height = 'auto';
  t.style.height = t.scrollHeight + 2 + 'px';
};

/** Seitenfeld zum gewählten Satz füllen */

function zeigeSatz() {
  const x = satz();
  reglerEntwurf = kurvenzug ? reglerEntwurf : null;
  $('satzfeld').hidden = !x;
  if (!x) return;
  const n = satzprojekt.saetze.indexOf(x);
  const f = fassung(x);
  $('s-nr').textContent = `${satzOderStueck()} ${n + 1} von ${satzprojekt.saetze.length}`;
  $('s-nr').title = x.titel || '';
  $('s-vor').disabled = !n;
  $('s-nach').disabled = n === satzprojekt.saetze.length - 1;
  const t = $('s-text');
  if (document.activeElement !== t || t.dataset.id != x.id) {
    t.value = x.text;
  }
  t.dataset.id = x.id;
  passeTexthoehe();
  $('s-spiel').disabled = !f;
  $('s-neu').classList.toggle('haupt', !f && !aufnahmegeraet);
  const F = x.fassungen.length > 1 ? x.fassungen : [];
  $('s-fass').replaceChildren(...(F.length ? [el('small', { textContent: 'Versuch ' })] : []), ...F.map((y, i) => {
    const b = el('button', {
      textContent: `${i + 1}${y.voll === false ? ' (Teil)' : ''}`,
      title: `${komma(y.dauer)} s, ${y.art}`,
      onclick: () => {
        if (i !== x.wahl) {
          aendere(x.id, { wahl: i });
        }
        auftragskette.then(() => {
          zeigeRoh(x.id);
          spieleSatz(x.id);
        });
      }
    });
    b.setAttribute('aria-pressed', i === x.wahl);
    return b;
  }));
  const h = hinweis(x);
  $('s-hinweis').firstElementChild.textContent = h;
  $('s-hinweis').hidden = !h;
  $('s-ok').hidden = !f;
  const lang = !!f && f.dauer > 60 && !Object.keys(f.regler).length;
  $('s-lang').hidden = !lang;
  $('bogen').hidden = !f || lang;
  zeigeRegler();
}

/** Zu einem Satz springen */

function geheZu(id, rolle = true) {
  const S = plan();
  const s = S.find(s => s.x.id === id);
  aktiv = id;
  wahl = s ? { art: 'teil', id, i: 0 } : null;
  halt();
  if (s) {
    setzeZeiger(s.t0);
  }
  zeigeSatz();
  if (rolle) {
    zeigeRoh(id);
  }
  male();
}
$('s-vor').onclick = () => geheZu(satzprojekt.saetze[satzprojekt.saetze.indexOf(satz()) - 1].id);
$('s-nach').onclick = () => geheZu(satzprojekt.saetze[satzprojekt.saetze.indexOf(satz()) + 1].id);
$('s-text').oninput = passeTexthoehe;
$('s-text').onchange = () => aendere(+$('s-text').dataset.id, { text: $('s-text').value });
$('s-text').onkeydown = e => {
  if (e.key === 'Enter') {
    e.preventDefault();
    $('s-text').blur();
  }
};
$('s-spiel').onclick = () => hauptton.paused ? spieleSatz(aktiv) : halt();
$('s-weg').onclick = () => {
  const i = satzprojekt.saetze.indexOf(satz());
  const n = satzprojekt.saetze[i + 1] || satzprojekt.saetze[i - 1];
  const id = aktiv;
  aktiv = n?.id;
  wahl = null;
  aendere(id, { weg: true });
  melde(satzprojekt.frei
    ? 'Das Stück ist entfernt. Mit Strg+Z holst du es zurück.'
    : 'Der Satz kommt nicht ins Video. Mit Strg+Z holst du ihn zurück.');
};

/** Sätze, die noch zu prüfen sind */
const offene = () => satzprojekt.saetze.filter(status);

/** Zum nächsten Satz springen, der zu prüfen ist */

function naechste() {
  const L = offene();
  if (!L.length) return;
  const i = satzprojekt.saetze.indexOf(satz());
  const n = L.find(x => satzprojekt.saetze.indexOf(x) > i) || L[0];
  geheZu(n.id);
  if (fassung(n)) {
    spieleSatz(n.id);
  }
}
$('k-pruefen').onclick = naechste;
$('s-ok').onclick = () => {
  aendere(aktiv, { geprueft: true });
  auftragskette.then(naechste);
};

// ---- Abspielen: immer die ganze Tonspur, bei einem Satz nur der Ausschnitt ----
let holKette = Promise.resolve();
let spielnr = 0;
let merkstelle = null; // Töne nacheinander holen, damit beim schnellen Umschalten nie ein alter Ton den neuen überholt

const holeGesamtton = () => {
  return holKette = holKette.catch(() => {}).then(async () => {
    await auftragskette;
    if (gesamtdatei && gesamtdatei.v === satzprojekt.v && gesamtdatei.p === satzprojekt.id) {
      return gesamtdatei;
    }
    const u = setTimeout(() => melde('Der Ton wird berechnet …'), 600);
    try {
      gesamtdatei = { ...(await api('/api/gesamt/' + satzprojekt.id, {})), p: satzprojekt.id };
      hauptton.src = gesamtdatei.url;
    } finally {
      clearTimeout(u);
      if ($('meldung').textContent === 'Der Ton wird berechnet …') {
        $('meldung').hidden = true;
      }
    }
    return gesamtdatei;
  });
};

/** Von einer Stelle an abspielen */

async function spiele(von, bis = null) {
  const n = ++spielnr;
  try {
    halt();
    await holeGesamtton();
    if (n !== spielnr) return;
    merkstelle = null;
    bisZeit = bis;
    hauptton.currentTime = von;
    await hauptton.play();
  } catch (e) {
    if (e.name !== 'AbortError') {
      melde(e.message, true);
    }
  }
}

/** Nur einen Satz abspielen */

function spieleSatz(id) {
  const S = plan().filter(s => s.x.id === id);
  if (S.length) {
    spiele(S[0].t0, S.at(-1).t1);
  }
}

/** Alles anhalten */

function halt() {
  if (!hauptton.paused) {
    hauptton.pause();
  }
  if (!rohton.paused) {
    rohton.pause();
  }
}

/** Abspielen oder anhalten */

function umschalten() {
  if (!hauptton.paused) {
    halt();
    return;
  }
  const S = plan();
  if (wahl?.art === 'bereich') {
    spiele(wahl.a, wahl.b);
  } else {
    spiele(zeiger >= S.dauer - .05 ? 0 : zeiger);
  }
}
let laufUhr;

/** Zeiger beim Abspielen bewegen */

function lauf() {
  clearTimeout(laufUhr);
  if (!satzprojekt) return;
  const t = hauptton.currentTime;
  if (bisZeit != null && t >= bisZeit) {
    hauptton.pause();
    setzeZeiger(bisZeit, false);
    return;
  }
  if (hauptton.paused) return;
  zeiger = t;
  const R = $('rolle');
  const x = t * zoom;
  if (x > R.scrollLeft + R.clientWidth - 60 || x < R.scrollLeft) {
    R.scrollLeft = x - 60;
  }
  const s = plan().find(s => t >= s.t0 && t <= s.t1);
  if (s && s.x.id !== aktiv && bisZeit == null && !$('satzfeld').contains(document.activeElement)) {
    aktiv = s.x.id;
    zeigeSatz();
  }
  male();
  if (satzprojekt.video && videoanzeige.readyState) {
    if (t < videoanzeige.duration) {
      if (Math.abs(videoanzeige.currentTime - t) > .18) {
        videoanzeige.currentTime = t;
      }
      if (videoanzeige.paused) {
        videoanzeige.play().catch(() => {});
      }
    } else {
      videoanzeige.pause();
    }
  }
  laufUhr = setTimeout(lauf, 30);
}
hauptton.onplay = () => {
  hoereMit();
  $('k-spiel').textContent = $('s-spiel').textContent = '❚❚ Pause';
  lauf();
};
hauptton.onpause = hauptton.onended = () => {
  $('k-spiel').textContent = '▶ Abspielen';
  $('s-spiel').textContent = '▶ ' + satzOderStueck();
  videoanzeige.pause();
  male();
};

// ---- Projekt ----
const KNOPFTEXTE = [['s-spiel', '▶ Satz', '▶ Stück'], ['s-weg', 'Weglassen', 'Entfernen']];
const TEXTFELD_HINWEIS = $('s-text').title;
let projektart = 'frei';

/** Drehbücher der Lehrvideos einlesen */

async function drehbuecher() {
  const L = await api('/api/drehbuecher');
  const F = {};
  for (const { nr, m } of L) {
    try {
      const f = (await import(`/lehr/szenen/${nr}.js?${m}`)).default;
      F[nr] = { t: f.titel, p: f.poster, s: f.szenen.map(s => [s[0], s[1]]) };
    } catch (e) {
      console.error(nr, e);
    }
  }
  await api('/api/drehbuecher', F);
}

/** Startseite mit dem aktuellen Stand füllen */

async function start() {
  uebersicht = await api('/api/start');
  $('fassung').textContent = 'Fassung ' + uebersicht.version + (uebersicht.tragbar ? ', läuft vom Ordner der App aus' : '');
  $('stick').hidden = uebersicht.tragbar;
  filmwahl();
  const v = $('film').value;
  zeigeOrdner();
  $('w-ordner').textContent = uebersicht.ordner
    ? ''
    : `Deine Projekte und fertigen Dateien kommen in den Ordner ${uebersicht.vorschlag}. Oben unter „Speicherort“ kannst du einen anderen wählen.`;
  document.querySelector('[data-art=film]').hidden = !uebersicht.filme.length;
  if (projektart === 'film' && !uebersicht.filme.length) {
    projektart = 'frei';
  }
  $('film').replaceChildren(...uebersicht.filme.map(f => el('option', {
    value: f.nr,
    textContent: `${f.nr}  ${f.titel}${uebersicht.projekte.some(p => p.film === f.nr) ? ' (schon begonnen)' : ''}`
  })));
  if (v) {
    $('film').value = v;
  }
  $('filmwahl').hidden = !uebersicht.filme.length;
  $('lehr-info').textContent = `Drehbücher aus ${uebersicht.lehr}`;
  waehleArt(projektart);
  $('alte').hidden = !uebersicht.projekte.length;
  projektkarten();
}

/** Art des neuen Projekts wählen */

function waehleArt(a) {
  projektart = a;
  for (const b of document.querySelectorAll('[data-art]')) {
    b.setAttribute('aria-pressed', b.dataset.art === a);
  }
  for (const x of ['frei', 'text', 'film']) {
    $('a-' + x).hidden = x !== a;
  }
  $('los').disabled = a === 'film' && !uebersicht.filme.length;
}
for (const b of document.querySelectorAll('[data-art]')) {
  b.onclick = () => {
    waehleArt(b.dataset.art);
    if (projektart === 'text') {
      $('text').focus();
    }
  };
}

/** Arbeitsordner wählen lassen */
const ordnerwahl = d => async () => {
  try {
    await api('/api/ordner/waehlen', d);
    if (satzprojekt) {
      zurueck();
    } else {
      await start();
    }
  } catch (e) {
    melde(e.message, true);
  }
};
$('or-wahl').onclick = ordnerwahl({});

/** Fenster „Wo liegt was?“ füllen */
function zeigeOrdner() {
  $('h-ordner').textContent = uebersicht.ordner || uebersicht.vorschlag + ' (wird beim ersten Projekt angelegt)';
  $('or-auf').disabled = !uebersicht.ordner;
  $('or-lehrpfad').textContent = uebersicht.lehr || 'Kein Ordner gewählt.';
  $('or-lehrweg').hidden = !uebersicht.lehr;
}
$('k-ordnerwahl').onclick = () => {
  $('or-lehr').open = $('stick').open = false;
  $('d-ordner').showModal();
};
$('or-zu').onclick = () => $('d-ordner').close();
$('or-auf').onclick = () => api('/api/ordner/oeffnen', {}).catch(e => melde(e.message, true));
$('or-lehrweg').onclick = async () => {
  try {
    await api('/api/lehr/waehlen', { weg: true });
    await drehbuecher();
    await start();
  } catch (e) {
    melde(e.message, true);
  }
};
$('k-lehr').onclick = async () => {
  try {
    await api('/api/lehr/waehlen', {});
    await drehbuecher();
    await start();
  } catch (e) {
    melde(e.message, true);
  }
};

/** Projekt öffnen, je nach Art im passenden Editor */

async function oeffne(id) {
  try {
    if (id.endsWith('_spuren')) {
      await MehrspurEditor.oeffne(id);
      return;
    }
    if (MehrspurEditor.offen) {
      await MehrspurEditor.schliesse();
    }
    setze(await api('/api/projekt/' + id));
    location.hash = id;
    if (!satzprojekt.aufnahmen.length && !satzprojekt.geklont && !satzprojekt.saetze.some(fassung)) {
      aufnahmefenster();
    }
  } catch (e) {
    melde(e.message, true);
  }
}

/** Zurück zur Startseite */

async function zurueck() {
  halt();
  await MehrspurEditor.schliesse();
  probeWeg();
  $('klonen').hidden = true;
  $('st-ton').pause();
  spielnr++;
  satzprojekt = null;
  gesamtdatei = null;
  wahl = aktiv = null;
  location.hash = '';
  $('arbeit').hidden = $('k-start').hidden = $('k-oeffnen').hidden = true;
  $('start').hidden = $('k-ordnerwahl').hidden = false;
  $('meldung').hidden = true;
  videoanzeige.removeAttribute('src');
  rohton.removeAttribute('src');
  start().catch(e => melde(e.message, true));
}

/** Neuen Stand des Projekts übernehmen und anzeigen */

function setze(p, immer) {
  const neu = !satzprojekt || satzprojekt.id !== p.id;
  if (!neu && !immer && p.v < satzprojekt.v) return;
  if (neu) {
    halt();
    gesamtdatei = null;
    wellen.clear();
    wahl = null;
    aktiv = null;
    zeiger = 0;
    zug = null;
    rohDatei = rohAuswahl = null;
    $('rolle').scrollLeft = 0;
    $('rohrolle').scrollLeft = 0;
  }
  satzprojekt = p;
  for (const [i, a, b] of KNOPFTEXTE) {
    $(i).textContent = p.frei ? b : a;
  }
  $('s-text').title = p.frei ? 'Name des Stücks, nur für dich' : TEXTFELD_HINWEIS;
  if ($('d-neu').open) {
    $('d-neu').close();
  }
  $('start').hidden = $('klonen').hidden = $('k-ordnerwahl').hidden = true;
  $('arbeit').hidden = $('k-start').hidden = $('k-oeffnen').hidden = false;
  $('k-teilen').hidden = !p.frei;
  if (neu) {
    $('roh').open = !p.offen;
  }
  if (!p.saetze.some(x => x.id === aktiv)) {
    aktiv = p.saetze[0]?.id;
    wahl = null;
  }
  if (document.activeElement !== $('name')) {
    $('name').value = p.name;
  }
  for (const b of document.querySelectorAll('[data-k]')) {
    b.setAttribute('aria-pressed', b.dataset.k === p.klang && !(p.fein && p.klang !== 'aus'));
  }
  $('k-z').disabled = !p.zurueck;
  $('k-v').disabled = !p.vor;
  if (!p.aufnahmen.some(a => a.datei === rohDatei)) {
    rohDatei = p.aufnahmen.find(a => !a.satz)?.datei || p.aufnahmen[0]?.datei || null;
  }
  const w = $('rohwahl');
  w.hidden = p.aufnahmen.length < 2;
  w.replaceChildren(...p.aufnahmen.map((a, i) => el('option', {
    value: a.datei,
    textContent: `${i + 1}. Aufnahme${a.satz
      ? ', nur Satz ' + (p.saetze.findIndex(x => x.id === a.satz) + 1 || '(weggelassen)')
      : ''} (${uhr(a.dauer)})`
  })));
  w.value = rohDatei || '';
  const v = p.video;
  $('videokasten').hidden = !v;
  $('oben').classList.toggle('mitvideo', !!v);
  $('k-video').hidden = !!p.film;
  $('k-bau').hidden = !p.film;
  $('k-video').textContent = v ? 'Anderes Video' : 'Video dazu öffnen';
  $('k-vertonen').hidden = !!v?.gebaut;
  $('v-info').textContent = v?.gebaut
    ? p.veraltet
      ? 'Du hast seitdem etwas geändert. Bau das Video noch einmal, wenn du fertig bist.'
      : 'Fertig gebaut, mit deinem Ton. Es liegt in deinem Ordner.'
    : 'Das Video folgt dem Zeiger auf der Zeitleiste. Der alte Ton wird ersetzt, dein Original bleibt unverändert.';
  $('v-info').style.color = p.veraltet ? 'var(--warn)' : '';
  if (v) {
    const q = '/video/' + p.id + '?' + encodeURIComponent(v.name + v.dauer + (v.gebaut || ''));
    if (videoanzeige.getAttribute('src') !== q) {
      videoanzeige.src = q;
    }
    $('v-name').textContent = `${v.name} · ${uhr(v.dauer)}`;
  } else if (videoanzeige.getAttribute('src')) {
    videoanzeige.removeAttribute('src');
    videoanzeige.load();
  }
  zeigeSatz();
  zustand();
  nachSetzen(neu);
  if (neu && p.offen) {
    passend();
  }
  male();
}

/** Knöpfe und Fortschritt an den Zustand anpassen */

function zustand() {
  if (!satzprojekt) return;
  const b = bau.laeuft && bau.projekt === satzprojekt.id;
  const k = spricht.laeuft && spricht.projekt === satzprojekt.id;
  const q = $('f-balken');
  $('fortschritt').hidden = !b && !k;
  $('k-stopp').hidden = !k;
  $('f-text').textContent = k
    ? (spricht.text || 'Gleich geht es los') + ' …'
    : 'Das Video wird gebaut, das dauert meist unter einer Minute. Du kannst weiterarbeiten.';
  if (k && spricht.von) {
    q.max = spricht.von;
    q.value = Math.min(spricht.schritt, spricht.von);
  } else {
    q.removeAttribute('value');
  }
  const alt = kiBereit() && !k
    ? satzprojekt.saetze.filter(x => kiAlt(x) || satzprojekt.geklont && !fassung(x)).length
    : 0;
  $('kialt').hidden = !alt;
  $('kialt').firstElementChild.textContent = alt === 1
    ? 'Ein Satz ist geändert oder neu und noch nicht gesprochen.'
    : alt + ' Sätze sind geändert oder neu und noch nicht gesprochen.';
  zeigeKiSatz();
  const L = offene();
  const f = L.filter(x => !fassung(x)).length;
  const u = L.length - f;
  const w = $('warnung');
  const T = [];
  if (u) {
    T.push(`${u === 1 ? '1 Satz' : u + ' Sätze'} bitte kurz prüfen`);
  }
  if (f) {
    T.push(`${f === 1 ? '1 Satz fehlt' : f + ' Sätze fehlen'} noch`);
  }
  w.hidden = !L.length || !satzprojekt.aufnahmen.length;
  w.firstElementChild.textContent = T.join(', ') + '.';
  const da = satzprojekt.saetze.some(fassung);
  for (const i of ['k-teilen', 'k-spiel', 'k-speichern', 'k-m4a', 'k-vertonen', 'k-stille', 'kl-auto']) {
    $(i).disabled = !da;
  }
  $('k-bau').disabled = !da || bau.laeuft;
}

/** Nachfragen, was im Hintergrund läuft */

async function stand() {
  try {
    const s = await api('/api/stand' + (satzprojekt ? '?p=' + satzprojekt.id : ''));
    bau = s.bau;
    kiStand(s.spricht);
    if (bau.nr > letzterFehler) {
      letzterFehler = bau.nr;
      melde(bau.fehler, true);
    }
    if (satzprojekt && s.v > satzprojekt.v && !zug && !kurvenzug && !reglerEntwurf) {
      const alt = satzprojekt.video?.gebaut;
      await nacheinander(async () => setze(await api('/api/projekt/' + satzprojekt.id)));
      if (satzprojekt?.video?.gebaut && satzprojekt.video.gebaut !== alt) {
        melde('Das Video ist fertig: ' + satzprojekt.video.name);
      }
    } else {
      zustand();
    }
  } catch (e) {
    if (satzprojekt) {
      melde(e.message, true);
    }
  }
}

/** Regelmäßig nachfragen */

async function standTakt() {
  if (satzprojekt) {
    await stand();
  }
  setTimeout(standTakt, bau.laeuft || spricht.laeuft ? 1000 : 4000);
}

// ---- Knöpfe und Tasten ----
/** Aufgabe ausführen, solange ist der Knopf gesperrt */

const mitGesperrtemKnopf = async (k, f) => {
  k.disabled = true;
  try {
    await f();
  } catch (e) {
    melde(e.message, true);
  } finally {
    k.disabled = false;
    zustand();
  }
};
$('los').onclick = () => mitGesperrtemKnopf($('los'), async () => {
  const f = projektart === 'film' ? $('film').value : '';
  const alt = f && uebersicht.projekte.find(p => p.film === f);
  if (alt && !confirm(`Für ${alt.name} gibt es schon ein Projekt. Trotzdem ganz neu anfangen? Das alte bleibt erhalten. („Nein“ öffnet das alte.)`)) {
    oeffne(alt.id);
    return;
  }
  if (projektart === 'text' && !$('text').value.trim()) {
    melde('Bitte zuerst einen Text eingeben.', true);
    $('text').focus();
    return;
  }
  if (!uebersicht.ordner) {
    await api('/api/ordner/waehlen', { vorschlag: true });
    uebersicht = await api('/api/start');
  }
  const p = await api('/api/projekt', { film: f, text: $('text').value, frei: projektart === 'frei' });
  $('text').value = '';
  location.hash = p.id;
  setze(p);
  aufnahmefenster();
});
for (const b of document.querySelectorAll('[data-k]')) {
  b.onclick = () => {
    // Klang umschalten und an derselben Stelle weiterhören, damit man vergleichen kann
    if (b.dataset.k === satzprojekt.klang && !satzprojekt.fein && !hauptton.paused) return;
    klangNeu({ stufe: b.dataset.k });
  };
}

/** Klang ändern und an derselben Stelle weiterspielen */

function klangNeu(d, weg = '/api/klang/', hoeren = true) {
  if (!hauptton.paused) {
    merkstelle = [hauptton.currentTime, bisZeit];
  }
  const id = aktiv;
  spielnr++;
  halt();
  return nacheinander(async () => {
    const r = await api(weg + satzprojekt.id, d);
    setze(r);
    if (merkstelle) {
      spiele(...merkstelle);
    } else if (hoeren) {
      spieleSatz(id);
    }
    return r;
  });
}
$('k-start').onclick = zurueck;
$('k-stick').onclick = async () => {
  if (!confirm('Neben der App entsteht der Ordner „Klangschere-Daten“. Ab dem nächsten Start liegen dort Einstellungen und neue Projekte. Bisherige Projekte bleiben, wo sie sind. Ordner anlegen?')) return;
  try {
    const r = await api('/api/tragbar', {});
    melde(`Fertig: ${r.ordner}. Schließ die App und starte sie neu. Exe und Ordner müssen zusammenbleiben.`);
  } catch (e) {
    melde(e.message, true);
  }
};
/** Changelog zeigen: Überschriften, Aufzählungen und Absätze, Fettes ohne Sternchen */
$('k-neues').onclick = async () => {
  try {
    const { text } = await api('/api/neu');
    let liste = null;
    const teile = [];
    for (const zeile of text.split(/\r?\n/)) {
      const t = zeile.replace(/^(#+|-) /, '').replaceAll('**', '');
      if (zeile.startsWith('- ')) {
        if (!liste) {
          teile.push(liste = el('ul'));
        }
        liste.append(el('li', { textContent: t }));
      } else if (t.trim()) {
        liste = null;
        teile.push(el(zeile.startsWith('# ') ? 'h2' : zeile.startsWith('## ') ? 'h3' : 'p', { textContent: t }));
      }
    }
    $('neues').replaceChildren(...teile);
    $('d-neues').showModal();
    $('d-neues').scrollTop = 0;
  } catch (e) {
    melde(e.message, true);
  }
};
$('neues-zu').onclick = () => $('d-neues').close();
$('k-lizenzen').onclick = () => api('/api/lizenzen', {}).catch(e => melde(e.message, true));
$('name').onchange = () => nacheinander(async () => setze(await api('/api/projekt/' + satzprojekt.id, {
  name: $('name').value
})));
$('k-weitere').onclick = () => aufnahmefenster();
$('k-bau').onclick = () => {
  const L = offene();
  const f = L.filter(x => !fassung(x)).length;
  if (f && !confirm(`${f === 1 ? 'Ein Satz fehlt' : f + ' Sätze fehlen'} noch. Das Video trotzdem ohne ${f === 1
    ? 'ihn'
    : 'sie'} bauen?`)) {
    return;
  }
  nacheinander(async () => {
    await api('/api/bau/' + satzprojekt.id, {});
    bau = { ...bau, laeuft: true, projekt: satzprojekt.id };
    zustand();
    stand();
  });
};
for (const [k, format] of [['k-speichern', 'wav'], ['k-m4a', 'm4a']]) {
  $(k).onclick = () => mitGesperrtemKnopf($(k), async () => {
    await auftragskette;
    melde('Der Ton wird gespeichert …');
    melde('Gespeichert: ' + (await api('/api/speichern/' + satzprojekt.id, { format })).datei);
  });
}
$('k-ordner').onclick = () => api('/api/ordner/oeffnen', {});
$('k-video').onclick = () => mitGesperrtemKnopf($('k-video'), async () => setze(await api('/api/datei/video/' + satzprojekt.id, {}), true));
$('k-videoweg').onclick = () => nacheinander(async () => setze(await api('/api/video/' + satzprojekt.id, {}, 'DELETE')));
$('k-vertonen').onclick = () => mitGesperrtemKnopf($('k-vertonen'), async () => {
  await auftragskette;
  melde('Video wird gespeichert …');
  const r = await api('/api/vertonen/' + satzprojekt.id, {});
  melde('Gespeichert: ' + r.datei + (r.hinweis ? ' ' + r.hinweis : ''));
});

/** Rückgängig oder wiederholen */

const zurueckVor = vor => {
  halt();
  nacheinander(async () => setze(await api('/api/zurueck/' + satzprojekt.id, { vor }), true));
};
$('k-spiel').onclick = umschalten;
$('k-schnitt').onclick = schneide;
$('k-weg').onclick = entferne;
$('k-z').onclick = () => zurueckVor(false);
$('k-v').onclick = () => zurueckVor(true);
$('zoom').oninput = () => setzeZoom();
$('k-hierher').onclick = () => {
  const e = entwurf();
  const k = wahl?.art === 'teil' ? findeStueck(e.S, wahl) : e.S.findIndex(s => s.x.id === aktiv);
  if (k < 0) return;
  const d = zeiger - e.S[k].t0;
  if (d < -e.vor(k) - .01) {
    melde('So weit nach vorn geht es nicht, dort liegt noch das Stück davor.', true);
    return;
  }
  verschiebe(e, k, d, $('mit').checked);
  e.ab();
};
$('pause').onchange = () => {
  const e = entwurf();
  const p = Math.max(0, +$('pause').value || 0);
  const k = findeStueck(e.S, wahl);
  if (wahl?.art === 'anfang') {
    e.start = p;
  } else if (k >= 0) {
    e.S[k].pause = p;
  }
  e.ab();
};
for (const b of document.querySelectorAll('[data-p]')) {
  b.onclick = () => nacheinander(async () => setze(await api('/api/pausen/' + satzprojekt.id, b.dataset.p
    ? { mal: +b.dataset.p }
    : {})));
}
addEventListener('keydown', e => {
  if (!satzprojekt || $('d-auf').open) return;
  const a = document.activeElement;
  const t = a.matches('textarea,input[type=text],input[type=number]');
  if (t) return;
  const s = e.ctrlKey || e.metaKey;
  const k = e.key.toLowerCase();
  const F = s && k === 'z'
    ? () => zurueckVor(e.shiftKey)
    : s && k === 'y'
      ? () => zurueckVor(true)
      : s || e.altKey
        ? null
        : e.code === 'Space' && !a.matches('button,select,summary,input[type=checkbox]')
          ? umschalten
          : k === 's' && !a.matches('select')
            ? schneide
            : k === 'delete' || k === 'backspace'
              ? entferne
              : (k === 'arrowleft' || k === 'arrowright') && a === $('rolle')
                ? () => {
                  halt();
                  setzeZeiger(zeiger + (k === 'arrowleft' ? -1 : 1) * (e.shiftKey ? .5 : .05));
                }
                : null;
  if (F) {
    e.preventDefault();
    F();
  }
});

// ---- Datei öffnen: Knopf, Strg+O, ins Fenster ziehen, auf die Exe ziehen ----
let oeffnet = false;

/** Beliebige Datei öffnen */

async function oeffneDatei(pfad) {
  if (oeffnet) return;
  if (aufnahmegeraet || $('d-auf').open || MehrspurEditor.t.nimmt) {
    melde('Bitte zuerst die Aufnahme beenden.', true);
    return;
  }
  oeffnet = true;
  halt();
  const L = pfad ? pfad.split('\n') : null;
  try {
    await auftragskette;
    if (satzprojekt) {
      await zurueck();
    }
    $('klonen').hidden = true;
    $('st-ton').pause();
    document.querySelectorAll('dialog[open]').forEach(x => x.close());
    if (L) {
      await MehrspurEditor.abgelegt(L);
    } else {
      await MehrspurEditor.waehle();
    }
  } catch (e) {
    melde(e.message, true);
  } finally {
    oeffnet = false;
  }
}
$('ablage').onclick = $('k-oeffnen').onclick = () => oeffneDatei();
addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'o') {
    e.preventDefault();
    oeffneDatei();
  }
});
{
  const mit = e => e.dataTransfer?.types.includes('Files');
  let weg;
  addEventListener('dragover', e => {
    if (!mit(e)) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
    $('zieh').hidden = false;
    clearTimeout(weg);
    weg = setTimeout(() => {
      return $('zieh').hidden = true;
    }, 400);
  });
  addEventListener('drop', e => {
    if (!mit(e)) return;
    e.preventDefault();
    $('zieh').hidden = true;
    const f = [...e.dataTransfer.files];
    if (f.length) {
      chrome.webview.postMessageWithAdditionalObjects('ablage', f);
    }
  });
  window.chrome?.webview?.addEventListener('message', e => {
    if (typeof e.data === 'string') {
      oeffneDatei(e.data);
    }
  });
}
$('k-teilen').onclick = () => {
  halt();
  nacheinander(async () => {
    const r = await api('/api/teilen/' + satzprojekt.id, {});
    setze(r);
    melde(r.gefunden
      ? `In ${r.gefunden} Stücke geteilt. Mit Strg+Z nimmst du es zurück.`
      : 'Keine längeren Pausen gefunden, an denen sich etwas teilen lässt.', !r.gefunden);
  });
};
addEventListener('resize', () => {
  male();
  if (satzprojekt) {
    passeTexthoehe();
  }
});
matchMedia('(prefers-color-scheme:dark)').onchange = () => {
  male();
  MehrspurEditor.male();
};

// ---- Mikrofon ----
let aufnahmegeraet = null;
let ungesicherteAufnahme = null;

/** Aufgenommene Blöcke in eine WAV-Datei packen */

function alsWav(k, r) {
  const n = k.reduce((s, x) => s + x.length, 0);
  const b = new DataView(new ArrayBuffer(44 + n * 2));
  const w = (p, t) => [...t].forEach((c, i) => b.setUint8(p + i, c.charCodeAt()));
  w(0, 'RIFF');
  b.setUint32(4, 36 + n * 2, true);
  w(8, 'WAVEfmt ');
  b.setUint32(16, 16, true);
  b.setUint16(20, 1, true);
  b.setUint16(22, 1, true);
  b.setUint32(24, r, true);
  b.setUint32(28, r * 2, true);
  b.setUint16(32, 2, true);
  b.setUint16(34, 16, true);
  w(36, 'data');
  b.setUint32(40, n * 2, true);
  let o = 44;
  for (const x of k) {
    for (const s of x) {
      b.setInt16(o, Math.max(-1, Math.min(1, s)) * 32767, true);
      o += 2;
    }
  }
  return new Blob([b], { type: 'audio/wav' });
}

/** Aufnahme mit dem Mikrofon beginnen */

async function mikrofonAufnehmen(balken, zeit) {
  let s;
  try {
    s = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false }
    });
  } catch {
    throw Error('Kein Zugriff auf das Mikrofon. Bitte in den Windows-Einstellungen unter „Datenschutz, Mikrofon“ Desktop-Apps den Zugriff erlauben oder eine Datei wählen.');
  }
  const c = new AudioContext();
  const q = c.createMediaStreamSource(s);
  const K = [];
  await c.audioWorklet.addModule(URL.createObjectURL(new Blob([`registerProcessor('mit',class extends AudioWorkletProcessor{process(e){if(e[0][0])this.port.postMessage(e[0][0].slice());return true}})`], {
    type: 'text/javascript'
  })));
  const n = new AudioWorkletNode(c, 'mit', { channelCount: 1, channelCountMode: 'explicit' });
  let l = 0;
  let b = 0;
  const r = aufnahmegeraet = {
    K,
    horcht: null, // bekommt jeden Tonblock, der Teleprompter hört damit zu
    get pegel() {
      return b / 110;
    },
    hz: c.sampleRate,
    ende() {
      aufnahmegeraet = null;
      meldeAufnahmelage();
      clearInterval(u);
      s.getTracks().forEach(t => t.stop());
      q.disconnect();
      c.close();
      balken.style.width = 0;
      return alsWav(K, r.hz);
    }
  };
  n.port.onmessage = e => {
    if (aufnahmegeraet !== r) return;
    K.push(e.data);
    r.horcht?.([e.data], r.hz);
    l += e.data.length;
    let m = 0;
    for (const x of e.data) {
      m = Math.max(m, Math.abs(x));
    }
    b = Math.max(m * 110, b * .96);
  };
  q.connect(n);
  const u = setInterval(() => {
    balken.style.width = Math.min(100, b) + '%';
    if (zeit) {
      zeit.textContent = uhr(l / r.hz);
    }
  }, 60);
  meldeAufnahmelage();
  s.getTracks()[0].onended = () => melde('Das Mikrofon wurde getrennt. Beende die Aufnahme, das Bisherige bleibt erhalten.', true);
  return r;
}

/** Dem Fenster sagen, ob gerade aufgenommen wird */
const meldeAufnahmelage = () => api('/api/zustand', { nimmt: !!aufnahmegeraet, offen: !!ungesicherteAufnahme }).catch(() => {}); // damit das Fenster beim Schließen nachfragen kann

function aufnahmefenster() {
  halt();
  $('d-info').hidden = $('d-text').hidden = $('d-prompt').hidden = !!satzprojekt.frei;
  $('dt').textContent = (satzprojekt.aufnahmen.length ? 'Weitere Aufnahme: ' : 'Einsprechen: ') + satzprojekt.name;
  const T = $('d-text');
  T.replaceChildren();
  let k = null;
  satzprojekt.saetze.forEach((x, n) => {
    if (!k || x.absatz) {
      k = el('div', { className: 'szene' }, ...(x.titel ? [el('b', { textContent: x.titel })] : []));
      T.append(k);
    }
    k.append(el('p', { textContent: x.sag }));
    if (x.denk) {
      k.append(el('i', { textContent: '(kurze Denkpause)' }));
    }
  });
  $('d-meld').textContent = satzprojekt.frei
    ? satzprojekt.aufnahmen.length
      ? 'Was du aufnimmst oder auswählst, wird hinten angehängt.'
      : 'Nimm etwas auf oder wähle eine Tondatei.'
    : satzprojekt.aufnahmen.length
      ? 'Du kannst den ganzen Text oder nur einzelne Sätze sprechen. Was schon da ist, bleibt als anderer Versuch erhalten.'
      : '';
  $('d-zeit').textContent = '';
  if (!$('d-auf').open) {
    $('d-auf').showModal();
  }
  T.scrollTop = 0;
  $('d-rec').focus();
}

/** Aufnahme an den Rechenteil geben */

async function sendeAufnahme(blob, pfad) {
  const m = $('d-meld');
  const k = [$('d-rec'), $('d-datei'), $('d-prompt')];
  ungesicherteAufnahme = blob;
  meldeAufnahmelage();
  k.forEach(b => {
    return b.disabled = true;
  });
  m.textContent = satzprojekt.frei
    ? 'Die Aufnahme wird geladen und an den Pausen geteilt …'
    : 'Die Aufnahme wird abgehört und zugeordnet …';
  try {
    const r = pfad
      ? await api('/api/laden/' + satzprojekt.id, { pfad })
      : await api('/api/aufnahme/' + satzprojekt.id, blob);
    ungesicherteAufnahme = null;
    meldeAufnahmelage();
    $('d-sicher').hidden = true;
    $('d-auf').close();
    setze(r);
    const L = offene();
    const fremd = !r.frei && r.aufnahmen.length === 1 && r.gefunden < r.saetze.length / 3;
    melde(`${r.frei
      ? r.gefunden + (r.gefunden === 1 ? ' Stück' : ' Stücke')
      : r.gefunden + ' von ' + r.saetze.length + ' Sätzen'} gefunden. ${fremd
      ? 'Das ist wenig: Gehört die Aufnahme wirklich zu diesem Text? '
      : ''}${r.hinweise.join(' ')}`, fremd || r.hinweise.length > 0);
    geheZu((L[0] || satzprojekt.saetze[0]).id);
  } catch (e) {
    m.textContent = e.message;
    $('d-sicher').hidden = !blob;
  } finally {
    k.forEach(b => {
      return b.disabled = false;
    });
  }
}
$('d-rec').onclick = async () => {
  const b = $('d-rec');
  if (aufnahmegeraet) {
    const w = aufnahmegeraet.ende();
    b.textContent = '● Aufnehmen';
    b.classList.remove('nimmt');
    $('d-datei').hidden = false;
    $('d-prompt').disabled = false;
    sendeAufnahme(w);
    return;
  }
  try {
    await mikrofonAufnehmen($('d-pegel').firstElementChild, $('d-zeit'));
    b.textContent = '■ Fertig';
    b.classList.add('nimmt');
    $('d-datei').hidden = true;
    $('d-prompt').disabled = true;
    $('d-meld').textContent = 'Aufnahme läuft.';
    $('d-text').focus();
  } catch (e) {
    $('d-meld').textContent = e.message;
  }
};
$('d-prompt').onclick = () => Teleprompter.oeffne({
  saetze: satzprojekt.saetze,
  start: () => $('d-rec').onclick(),
  ende: () => $('d-rec').onclick(),
  nimmt: () => !!aufnahmegeraet,
  pegel: () => aufnahmegeraet?.pegel || 0,
  horche: f => {
    if (aufnahmegeraet) {
      aufnahmegeraet.horcht = f;
    }
  }
});
$('d-sicher').onclick = () => mitGesperrtemKnopf($('d-sicher'), async () => {
  const r = await api('/api/sichern/' + satzprojekt.id, ungesicherteAufnahme);
  ungesicherteAufnahme = null;
  meldeAufnahmelage();
  $('d-meld').textContent = 'Gesichert: ' + r.datei;
});
$('d-datei').onclick = () => mitGesperrtemKnopf($('d-datei'), async () => {
  const { pfad } = await api('/api/datei/ton', {});
  if (pfad) {
    await sendeAufnahme(null, pfad);
  }
});
$('d-zu').onclick = () => {
  if (aufnahmegeraet && !confirm('Die laufende Aufnahme verwerfen?')) return;
  $('d-auf').close();
};
$('d-auf').oncancel = e => {
  if (aufnahmegeraet) {
    e.preventDefault();
  }
};
$('d-auf').onclose = () => {
  if (aufnahmegeraet) {
    aufnahmegeraet.ende();
    $('d-rec').textContent = '● Aufnehmen';
    $('d-rec').classList.remove('nimmt');
    $('d-datei').hidden = false;
    $('d-prompt').disabled = false;
  }
  ungesicherteAufnahme = null;
  meldeAufnahmelage();
};
$('s-neu').onclick = async () => {
  const b = $('s-neu');
  if (aufnahmegeraet) {
    const id = aufnahmegeraet.satz;
    const w = aufnahmegeraet.ende();
    b.textContent = '● Neu einsprechen';
    b.classList.remove('nimmt');
    $('s-pegel').hidden = true;
    await mitGesperrtemKnopf(b, () => nacheinander(async () => {
      const r = await api(`/api/nach/${satzprojekt.id}/${id}`, w);
      setze(r);
      if (r.hinweise.length) {
        melde(r.hinweise.join(' '), true);
      }
      geheZu(id);
      spieleSatz(id);
    }));
    return;
  }
  halt();
  try {
    const r = await mikrofonAufnehmen($('s-pegel').firstElementChild);
    r.satz = aktiv;
    b.classList.remove('haupt');
    b.classList.add('nimmt');
    b.textContent = '■ Fertig';
    $('s-pegel').hidden = false;
  } catch (e) {
    melde(e.message, true);
  }
};

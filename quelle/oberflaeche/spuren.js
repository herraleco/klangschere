// Klangschere, Copyright © 2026 herraleco
// SPDX-License-Identifier: GPL-3.0-or-later

// Mehrspur-Editor. Aufbau: Zustand und Rückgängig · Speichern · Schneiden · Wellen · Zeichnen · Maus · Abspielen · Video · Aufnehmen · Spurköpfe · Seitenfeld · Dateien · Export · Tasten

// Der Bauplan „projekt“ (Spuren mit Clips) gehört der Oberfläche, der Rechenteil (spuren.py) mischt danach. Zeiten in Sekunden.
// Kurze Namen in den Funktionen: c = Clip, s = Spur, t = Zeit in Sekunden, a und b = Anfang und Ende, x und y = Pixel,
// g = Zeichenfläche, L = Liste, e = Ereignis oder Ende, W und H = Breite und Höhe.

const ZEICHEN = {
  schere: 'M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM20 4 8.1 15.9M14.5 14.5 20 20M8.1 8.1 12 12',
  weg: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5',
  zurueck: 'M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3',
  vor: 'M15 14l5-5-5-5M20 9H10a6 6 0 0 0 0 12h3',
  behalten: 'M6 2v16h16M2 6h16v16',
  pause: 'M3 12h3l2-6 3 12M21 12h-3l-2-6-3 12',
  zauber: 'M5 19 16 8M14 6l4 4M19 3v3M20.5 4.5h-3M7 4v4M9 6H5M19 14v4M21 16h-4',
  kurve: 'M3 18c5 0 5-12 10-12s4 6 8 6M3 18h.01M13 6h.01M21 12h.01',
  marke: 'M6 21V4h12l-3 4 3 4H6',
  mikro: 'M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zM6 11v1a6 6 0 0 0 12 0v-1M12 18v3',
  datei: 'M14 3H6v18h12V7zM14 3v4h4M12 11v6M9 14h6',
  film: 'M3 5h18v14H3zM8 5v14M16 5v14M3 10h5M3 14h5M16 10h5M16 14h5',
  raus: 'M12 15V3M8 7l4-4 4 4M4 14v6h16v-6',
  schleife: 'M17 2l4 4-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 0 1-3 3H3',
  anfang: 'M6 5v14M19 5 9 12l10 7z',
  ton: 'M4 10v4h4l5 4V6L8 10zM16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11',
  podcast: 'M12 13a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM12 13v8M8 15a6 6 0 1 1 8 0M5.5 18a10 10 0 1 1 13 0',
  text: 'M4 6h16M4 11h16M4 16h9M18 15v6M15 18h6',
  klonen: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21v-2a5 5 0 0 1 5-5h4M16 12v8M13 14v4M19 14v4M22 15v2',
  lehr: 'M3 4h18v12H3zM12 16v4M8 21h8M10 8l4 2-4 2z',
  raster: 'M5 4v6a7 7 0 0 0 14 0V4h-4v6a3 3 0 0 1-6 0V4zM5 7h4M15 7h4',
  ripple: 'M3 5v14M21 5v14M7 12h10M10 9l-3 3 3 3M14 9l3 3-3 3',
  kette: 'M9 15l6-6M11 6l1-1a4 4 0 0 1 6 6l-1 1M13 18l-1 1a4 4 0 0 1-6-6l1-1',
  spektrum: 'M4 20V10M8 20V4M12 20v-8M16 20V7M20 20v-5',
  mehr: 'M5 12h.01M12 12h.01M19 12h.01',
  plus: 'M12 5v14M5 12h14',
  tasten: 'M3 6h18v12H3zM7 10h.01M11 10h.01M15 10h.01M8 14h8',
  mond: 'M20 14A8 8 0 1 1 10 4a7 7 0 0 0 10 10z'
};

/** Symbol als SVG */

const zeichen = n => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('class', 'zch');
  s.setAttribute('aria-hidden', 'true');
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  p.setAttribute('d', ZEICHEN[n]);
  s.append(p);
  return s;
};
for (const x of document.querySelectorAll('[data-z]')) {
  x.prepend(zeichen(x.dataset.z));
}
const MehrspurEditor = (() => {
  const HZ = 44100;
  const LINEAL_HOEHE = 30;
  const TITEL_HOEHE = 19;
  const VIDEO_HOEHE = 62;
  const SPURFARBEN = ['#0d9488', '#3b82f6', '#8b5cf6', '#d97706', '#e11d62', '#5b8c1a'];

  /** Eindeutige Kennung, zum Beispiel c… für Clips */
  const neueKennung = v => v + Date.now().toString(36) + Math.floor(Math.random() * 1e6).toString(36);
  const rolle = $('sp-rolle');
  const bild = $('sp-bild');
  const drauf = $('sp-drauf');
  let projekt = null;
  let massstab = 80;
  let auswahl = new Set();
  let aktiveSpurId = null;
  let bereich = null;
  let spielkopf = 0;
  let verlaufZurueck = [];
  let verlaufVor = [];
  let ablage = null;
  let pausen = null;
  let dateien = {};
  let stand = { nr: -1 };
  let hoehe = +localStorage.hoehe || 104;
  let zugriff = null;
  let schwebt = null;
  let tempo = 1;
  let loop = false;
  const schalter = { ripple: true, alle: true, raster: true, kurve: false, spektrum: false };

  /** Sekunden als 1:05,3 */
  const zeit = (t, n = 1) => {
    t = Math.max(0, t);
    const h = Math.floor(t / 3600);
    const m = Math.floor(t / 60) % 60;
    const s = t % 60;
    return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + (n
      ? s.toFixed(n).padStart(3 + n, '0').replace('.', ',')
      : String(Math.floor(s)).padStart(2, '0'));
  };
  const clipEnde = c => c.start + c.lang;

  /** Clips aller Spuren */
  const alleClips = () => projekt.spuren.flatMap(s => s.clips);

  /** Ende des letzten Clips */
  const projektEnde = () => Math.max(0, ...projekt.spuren.map(s => Math.max(0, ...s.clips.map(clipEnde))), ...(projekt.video?.clips || []).map(clipEnde));
  const spurMitId = id => projekt.spuren.find(s => s.id === id);

  /** Angeklickte Spur, sonst die erste */
  const aktiveSpur = () => spurMitId(aktiveSpurId) || projekt.spuren[0];

  /** Clip mit seiner Spur suchen */
  const finde = id => {
    for (const s of projekt.spuren) {
      const c = s.clips.find(c => c.id === id);
      if (c) return { s, c };
    }
    return null;
  };

  /** Gewählte Clips mit ihren Spuren */
  const gewaehlt = () => [...auswahl].map(finde).filter(Boolean); // ---- Rückgängig und Speichern ----
  /** Stand für Rückgängig */
  const schnappschuss = () => JSON.stringify({
    spuren: projekt.spuren,
    marken: projekt.marken,
    video: projekt.video,
    master: projekt.master,
    name: projekt.name,
    skript: projekt.skript || ''
  });

  /** Jede Änderung am Projekt läuft hier durch: merken, ändern, speichern, neu zeichnen */
  function aendere(text, f) {
    const alt = schnappschuss();
    const r = f();
    fertig(alt, text);
    return r;
  }

  /** Nach einer Änderung: alten Stand für Rückgängig merken */
  function fertig(alt, text) {
    if (schnappschuss() === alt) return false;
    verlaufZurueck.push({ alt, text });
    if (verlaufZurueck.length > 200) {
      verlaufZurueck.shift();
    }
    verlaufVor = [];
    nachAenderung();
    return true;
  }

  /** Gemeinsamer Teil von Rückgängig und Wiederholen */
  function springeImVerlauf(von, zu, w) {
    if (!von.length || zugriff || laufendeAufnahme) return;
    const x = von.pop();
    zu.push({ alt: schnappschuss(), text: x.text });
    Object.assign(projekt, JSON.parse(x.alt));
    auswahl = new Set([...auswahl].filter(finde));
    nachAenderung();
    zeigeHinweis(`${w}: ${x.text}`);
  }
  const rueckgaengig = () => springeImVerlauf(verlaufZurueck, verlaufVor, 'Zurückgenommen');
  const wiederholen = () => springeImVerlauf(verlaufVor, verlaufZurueck, 'Wiederholt');

  /** Alles auf den neuen Stand bringen */
  function nachAenderung() {
    for (const s of projekt.spuren) {
      s.clips.sort((a, b) => a.start - b.start);
    }
    projekt.marken.sort((a, b) => a.t - b.t);
    if (!spurMitId(aktiveSpurId)) {
      aktiveSpurId = projekt.spuren[0]?.id || null;
    }
    zeichneSpurkoepfe();
    zeichneSeitenfeld();
    neuZeichnen();
    speichere();
    knoepfe();
    if (pausen) {
      pausenNeu();
    }
  }
  let speicherUhr = 0;
  let speicherKette = Promise.resolve();
  let ungespeichert = false;

  /** Bald speichern */
  function speichere() {
    ungespeichert = true;
    $('sp-gesp').textContent = 'Speichert …';
    clearTimeout(speicherUhr);
    speicherUhr = setTimeout(sichern, 220);
  }

  /** Jetzt speichern, eins nach dem anderen */
  function sichern() {
    clearTimeout(speicherUhr);
    return speicherKette = speicherKette.then(async () => {
      if (!ungespeichert || !projekt) return;
      ungespeichert = false;
      const x = projekt;
      try {
        x.v = (await api('/api/spur/bau/' + x.id, x)).v;
        if (!ungespeichert) {
          $('sp-gesp').textContent = '✓ Gespeichert';
        }
        if (wiedergabe) {
          umplanen();
        }
        planeStandabfrage(200);
      } catch (e) {
        ungespeichert = true;
        $('sp-gesp').textContent = 'Nicht gespeichert';
        melde(e.message, true);
      }
    });
  }

  /** Hinweis in der Fußzeile */
  const zeigeHinweis = t => {
    $('sp-tipp').textContent = t;
    hinweisZeit = Date.now();
  };
  let hinweisZeit = 0;
  let abfrageUhr = 0;

  /** In ms Millisekunden nach dem Stand fragen */
  const planeStandabfrage = ms => {
    clearTimeout(abfrageUhr);
    abfrageUhr = setTimeout(holeStand, ms);
  };

  /** Fragen, was der Rechenteil gerade rechnet */
  async function holeStand() {
    if (!projekt) return;
    const id = projekt.id;
    try {
      const s = await api('/api/spur/stand/' + id);
      if (!projekt || projekt.id !== id) return;
      const neu = stand.nr >= 0 && s.nr !== stand.nr;
      if (stand.fnr != null && s.fnr > stand.fnr) {
        melde(s.fehler, true);
      }
      dateien = s.dateien;
      const a = stand.export?.nr;
      stand = s;
      $('sp-rechnet').hidden = !s.rechnet;
      $('sp-rechnet').textContent = `Klang wird verbessert … ${Math.round(s.anteil * 100)} %`;
      if (neu && wiedergabe) {
        umplanen();
      }
      neuZeichnen();
      exportStand(s.export, a);
      planeStandabfrage(s.rechnet || s.export.laeuft ? 500 : 6000);
    } catch {
      planeStandabfrage(4000);
    }
  }

  // ---- Schneiden ----
  /** Spuren, für die Schnitte gelten */
  const spurenZumSchneiden = () => projekt.spuren.filter(s => schalter.alle
    ? !s.fest
    : s.id === aktiveSpur()?.id);

  /** Wird das Video mitgeschnitten? */
  const mitBild = () => schalter.alle && projekt.video;

  /** Kopie eines Clips mit neuer Kennung */
  const neuerClip = (c, o) => ({ ...c, punkte: (c.punkte || []).map(p => [...p]), ...o, id: neueKennung('c') });

  /** Zeitbereiche aus Clips herausnehmen. R sortiert ohne Überlappung. ripple: Späteres rückt auf */
  function clipsOhneBereiche(L, R, ripple) {
    const A = [];
    for (const c of L) {
      let t = c.start;
      const e = clipEnde(c);
      const T = [];
      for (const [a, b] of R) {
        if (b <= c.start) continue;
        if (a >= e) break;
        if (a > t) {
          T.push([t, a]);
        }
        t = Math.max(t, Math.min(b, e));
      }
      if (t < e - 1e-6) {
        T.push([t, e]);
      }
      T.forEach(([a, b]) => {
        if (b - a < .005) return;
        const ganz = T.length === 1 && a === c.start && b === e;
        A.push({
          ...(ganz ? c : neuerClip(c, {})),
          start: a - (ripple ? entfernteZeitVor(R, a) : 0),
          ab: c.ab + a - c.start,
          lang: b - a,
          ...('ein' in c
            ? { ein: a === c.start ? Math.min(c.ein, b - a) : 0, aus: b === e ? Math.min(c.aus, b - a) : 0 }
            : {})
        });
      });
    }
    return A;
  }

  /** Wie viel entfernte Zeit liegt vor t? */
  const entfernteZeitVor = (R, t) => R.reduce((s, [a, b]) => s + Math.max(0, Math.min(b, t) - a), 0);

  /** Zeitbereiche löschen, auf Wunsch rückt Späteres nach */
  function bereicheEntfernen(R, ripple, spuren = spurenZumSchneiden(), bild_ = mitBild()) {
    if (!R.length) return;
    for (const s of spuren) {
      s.clips = clipsOhneBereiche(s.clips, R, ripple);
    }
    if (bild_ && ripple) {
      projekt.video.clips = clipsOhneBereiche(projekt.video.clips, R, true);
    }
    if (ripple && spuren.length === projekt.spuren.filter(s => !s.fest).length) {
      projekt.marken = projekt.marken.map(m => ({ ...m, t: m.t - entfernteZeitVor(R, m.t) }));
    }
    if (ripple) {
      spielkopf -= entfernteZeitVor(R, spielkopf);
    }
  }

  /** Spuren, über die der markierte Bereich geht */
  const spurenImBereich = () => bereich && bereich.spuren
    ? projekt.spuren.filter(s => bereich.spuren.has(s.id))
    : spurenZumSchneiden();

  /** Alle Clips der Spuren an der Zeit t teilen */
  function teileClips(L, t) {
    let n = 0;
    for (const s of L) {
      s.clips = s.clips.flatMap(c => t > c.start + .005 && t < clipEnde(c) - .005
        ? (n++, [
          { ...c, lang: t - c.start, aus: 0, ein: Math.min(c.ein || 0, t - c.start) },
          neuerClip(c, {
            start: t,
            ab: c.ab + t - c.start,
            lang: clipEnde(c) - t,
            ein: 0,
            aus: Math.min(c.aus || 0, clipEnde(c) - t)
          })
        ])
        : [c]);
    }
    return n;
  }

  /** Teilen (Taste S) */
  function teileAmZeiger() {
    if (laufendeAufnahme) return;
    const T = bereich ? [bereich.a, bereich.b] : [spielkopf];
    const G = auswahl.size && !bereich
      ? gewaehlt().filter(x => spielkopf > x.c.start && spielkopf < clipEnde(x.c)).map(x => x.s)
      : [];
    const L = bereich ? spurenImBereich() : G.length ? [...new Set(G)] : spurenZumSchneiden();
    let n = 0;
    aendere('Teilen', () => {
      for (const t of T) {
        n += teileClips(L, t);
      }
      if (mitBild() && !G.length) {
        for (const t of T) {
          teileClips([projekt.video], t);
        }
      }
    });
    if (!n) {
      zeigeHinweis('Am Zeiger liegt kein Clip. Klick zuerst in die Welle.');
    } else {
      bereich = null;
      neuZeichnen();
    }
  }

  /** Löschen (Entf). luecke dreht „Lücken schließen“ um */
  function loescheAuswahl(luecke) {
    if (laufendeAufnahme) return;
    const rip = schalter.ripple !== !!luecke;
    if (bereich) {
      const R = [[bereich.a, bereich.b]];
      const L = rip ? spurenZumSchneiden() : spurenImBereich();
      aendere('Bereich löschen', () => bereicheEntfernen(R, rip, L));
      spielkopf = Math.min(spielkopf, projektEnde());
      setzeSpielkopf(bereich.a);
      bereich = null;
      neuZeichnen();
      knoepfe();
      return;
    }
    const G = gewaehlt();
    if (!G.length) {
      zeigeHinweis('Nichts gewählt. Klick einen Clip an oder zieh in der Welle einen Bereich auf.');
      return;
    }
    aendere(G.length > 1 ? `${G.length} Clips löschen` : 'Clip löschen', () => {
      G.sort((a, b) => b.c.start - a.c.start);
      for (const { s, c } of G) {
        s.clips = s.clips.filter(x => x !== c);
        if (!rip || s.fest) continue;
        let R = [[c.start, clipEnde(c)]];
        const L = schalter.alle ? projekt.spuren.filter(x => !x.fest) : [s];
        for (const y of L.flatMap(x => x.clips)) {
          R = R.flatMap(([a, b]) => clipEnde(y) <= a + .001 || y.start >= b - .001
            ? [[a, b]]
            : [[a, y.start], [clipEnde(y), b]].filter(([p, q]) => q - p > .01));
        }
        bereicheEntfernen(R, true, L);
      }
      auswahl.clear();
    });
  }

  /** Alles außer dem markierten Bereich löschen */
  function nurBereichBehalten() {
    if (!bereich) {
      zeigeHinweis('Zieh zuerst in der Welle den Bereich auf, der übrig bleiben soll.');
      return;
    }
    const { a, b } = bereich;
    const E = projektEnde();
    aendere('Nur Bereich behalten', () => {
      bereicheEntfernen([[b, E + 1]], true, projekt.spuren, !!projekt.video);
      if (a > 0) {
        bereicheEntfernen([[0, a]], true, projekt.spuren, !!projekt.video);
      }
    });
    bereich = null;
    setzeSpielkopf(0);
    passend();
  }

  /** Clip vorn oder hinten bis zum Zeiger kürzen (Q und W) */
  function kuerzeBisZeiger(vorn) {
    const L = auswahl.size
      ? gewaehlt().map(x => x.c).filter(c => spielkopf > c.start && spielkopf < clipEnde(c))
      : spurenZumSchneiden().flatMap(s => s.clips.filter(c => spielkopf > c.start && spielkopf < clipEnde(c)));
    if (!L.length) {
      zeigeHinweis('Am Zeiger liegt kein Clip.');
      return;
    }
    const a = vorn ? Math.min(...L.map(c => c.start)) : spielkopf;
    const b = vorn ? spielkopf : Math.max(...L.map(clipEnde));
    aendere(vorn ? 'Anfang abschneiden' : 'Ende abschneiden', () => bereicheEntfernen([[a, b]], schalter.ripple));
    setzeSpielkopf(vorn && schalter.ripple ? a : spielkopf);
  }

  /** Kopieren oder ausschneiden */
  function kopiere(schnitt) {
    let L;
    if (bereich) {
      const { a, b } = bereich;
      L = spurenImBereich().map(s => ({
        i: projekt.spuren.indexOf(s),
        C: clipsOhneBereiche(s.clips, [[-1, a], [b, 1e9]], false).map(c => ({ ...c, start: c.start - a }))
      }));
      ablage = { L, lang: b - a };
    } else {
      const G = gewaehlt();
      if (!G.length) {
        zeigeHinweis('Nichts gewählt.');
        return;
      }
      const a = Math.min(...G.map(x => x.c.start));
      L = [];
      for (const { s, c } of G) {
        const i = projekt.spuren.indexOf(s);
        let x = L.find(x => x.i === i);
        if (!x) {
          L.push(x = { i, C: [] });
        }
        x.C.push({ ...c, start: c.start - a });
      }
      ablage = { L, lang: Math.max(...G.map(x => clipEnde(x.c))) - a };
    }
    ablage.L = ablage.L.filter(x => x.C.length);
    ablage.pid = projekt.id;
    ablage.spur = aktiveSpurId;
    if (!ablage.L.length) {
      ablage = null;
      zeigeHinweis('Im Bereich liegt kein Ton.');
      return;
    }
    if (schnitt) {
      loescheAuswahl();
    } else {
      zeigeHinweis('Kopiert. Strg+V fügt es am Zeiger ein.');
    }
  }

  /** Platz schaffen: ab t rückt alles um l nach hinten */
  function schaffePlatz(t, l, L) {
    teileClips(L, t);
    for (const s of L) {
      for (const c of s.clips) {
        if (c.start >= t - 1e-6) {
          c.start += l;
        }
      }
    }
    projekt.marken.forEach(m => {
      if (m.t > t) {
        m.t += l;
      }
    });
  }

  /** Kopiertes am Zeiger einfügen */
  function einfuegen() {
    if (!ablage || ablage.pid !== projekt.id) {
      zeigeHinweis('Es ist nichts kopiert.');
      return;
    }
    aendere('Einfügen', () => {
      const u = Math.min(...ablage.L.map(x => x.i));
      const b = ablage.spur === aktiveSpurId ? u : Math.max(0, projekt.spuren.indexOf(aktiveSpur()));
      const t = spielkopf;
      if (schalter.ripple && !projekt.video) {
        schaffePlatz(t, ablage.lang, spurenZumSchneiden());
      }
      auswahl.clear();
      for (const x of ablage.L) {
        const i = b + x.i - u;
        while (projekt.spuren.length <= i) {
          neueSpur();
        }
        const s = projekt.spuren[i];
        for (const c of x.C) {
          const n = neuerClip(c, { start: t + c.start });
          s.clips.push(n);
          auswahl.add(n.id);
          raeumeVerdecktes(s, n);
        }
      }
      setzeSpielkopf(t + ablage.lang);
    });
  }

  /** Gewählte Clips dahinter noch einmal einsetzen */
  function verdopple() {
    const G = gewaehlt();
    if (!G.length) {
      zeigeHinweis('Wähle zuerst einen Clip.');
      return;
    }
    aendere('Verdoppeln', () => {
      const l = Math.max(...G.map(x => clipEnde(x.c))) - Math.min(...G.map(x => x.c.start));
      auswahl.clear();
      for (const { s, c } of G) {
        let zi = s;
        let t = c.start + l;
        if (s.clips.some(y => y.start < t + c.lang - .001 && clipEnde(y) > t + .001)) {
          const i = projekt.spuren.indexOf(s);
          zi = projekt.spuren[i + 1];
          if (!zi || zi.clips.some(y => y.start < t + c.lang && clipEnde(y) > t)) {
            zi = neueSpur(s.name, i + 1);
          }
        }
        const n = neuerClip(c, { start: t });
        zi.clips.push(n);
        auswahl.add(n.id);
      }
    });
  }

  /** Clip n liegt frei: ganz verdeckte Clips verschwinden, größere werden geteilt, Ränder überblenden */
  function raeumeVerdecktes(s, n) {
    s.clips = s.clips.flatMap(c => c === n
      ? [c]
      : c.start >= n.start - 1e-4 && clipEnde(c) <= clipEnde(n) + 1e-4
        ? []
        : c.start < n.start - 1e-4 && clipEnde(c) > clipEnde(n) + 1e-4
          ? clipsOhneBereiche([c], [[n.start, clipEnde(n)]], false)
          : [c]);
  }

  /** Spur anlegen */
  function neueSpur(name, i = projekt.spuren.length, o = {}) {
    const s = {
      id: neueKennung('t'),
      name: name || 'Spur ' + (projekt.spuren.length + 1),
      farbe: [0, 1, 2, 3, 4, 5].sort((a, b) => projekt.spuren.filter(s => s.farbe === a).length - projekt.spuren.filter(s => s.farbe === b).length)[0],
      laut: 0,
      pan: 0,
      stumm: false,
      solo: false,
      fest: false,
      ducken: 0,
      fx: { an: false, rausch: 0, eq: 0, zisch: 0, komp: 1, atem: 0, laut: null, tief: 0, mitte: 0, hoch: 0 },
      clips: [],
      ...o
    };
    projekt.spuren.splice(i, 0, s);
    return s;
  }

  /** Marke an der Zeit t setzen */
  function setzeMarke(t = spielkopf) {
    aendere('Marke setzen', () => projekt.marken.push({
      id: neueKennung('m'),
      t,
      name: 'Marke ' + (projekt.marken.length + 1)
    }));
    zeigeFeld('marken');
  }

  /** Zeiger setzen, beim Abspielen dort weiterspielen */
  const setzeSpielkopf = t => {
    spielkopf = Math.max(0, t);
    if (wiedergabe) {
      abspielen(spielkopf);
    } else {
      zeichneZeiger();
    }
  };

  // ---- Wellen ----
  const wellen = new Map();
  const feineWellen = new Map();
  const spektrumBilder = new Map();

  /** Tondatei eines Clips, mit „Stimme verbessern“ die verbesserte */
  const dateiVon = (s, c) => dateien[s.id]?.[c.q] || projekt.quellen[c.q]?.datei;

  /** Grobe Wellenform, wird beim ersten Mal geladen */
  function welle(f, kan) {
    let w = wellen.get(f);
    if (w) return w === 1 ? null : w;
    wellen.set(f, 1);
    const id = projekt.id;
    fetch(`/api/spur/welle/${id}/${f}`).then(r => r.ok ? r.arrayBuffer() : Promise.reject()).then(b => {
      const a = new Int8Array(b);
      const T = [{ a, n: a.length / 3 / kan, f: 100 }];
      while (T.at(-1).n > 400) {
        const u = T.at(-1);
        const n = Math.ceil(u.n / 4);
        const x = new Int8Array(n * 3 * kan);
        for (let i = 0; i < n; i++) {
          for (let k = 0; k < kan; k++) {
            let lo = 127;
            let hi = -127;
            let q = 0;
            let m = 0;
            for (let j = i * 4; j < Math.min(u.n, i * 4 + 4); j++) {
              const o = (j * kan + k) * 3;
              if (u.a[o] < lo) {
                lo = u.a[o];
              }
              if (u.a[o + 1] > hi) {
                hi = u.a[o + 1];
              }
              q += u.a[o + 2] ** 2;
              m++;
            }
            const o = (i * kan + k) * 3;
            x[o] = lo;
            x[o + 1] = hi;
            x[o + 2] = Math.sqrt(q / m);
          }
        }
        T.push({ a: x, n, f: u.f / 4 });
      }
      wellen.set(f, { T, kan });
      neuZeichnen();
    }).catch(() => setTimeout(() => wellen.delete(f), 2000));
    return null;
  }

  /** Feine Wellenform für starkes Vergrößern */
  function feineWelle(f, kan, s, i) {
    const k = f + '|' + s + '|' + i;
    const v = feineWellen.get(k);
    if (v) return v === 1 ? null : v;
    if (feineWellen.size > 400) {
      feineWellen.clear();
    }
    feineWellen.set(k, 1);
    fetch(`/api/spur/fein/${projekt.id}/${f}?a=${i * 2000 * s}&k=2000&s=${s}`).then(r => r.ok
      ? r.arrayBuffer()
      : Promise.reject()).then(b => {
      feineWellen.set(k, new Int8Array(b));
      neuZeichnen();
    }).catch(() => feineWellen.delete(k));
    return null;
  }

  /** Spektrum für 20 Sekunden */
  function spektrum(f, i) {
    const k = f + '|' + i;
    const v = spektrumBilder.get(k);
    if (v) return v === 1 ? null : v;
    if (spektrumBilder.size > 200) {
      spektrumBilder.clear();
    }
    spektrumBilder.set(k, 1);
    fetch(`/api/spur/spektrum/${projekt.id}/${f}?a=${i * 20}&s=20`).then(r => r.ok
      ? r.arrayBuffer()
      : Promise.reject()).then(b => {
      const a = new Uint8Array(b);
      const n = a.length / 96;
      const B = new ImageData(n, 96);
      const p = new Uint32Array(B.data.buffer);
      for (let t = 0; t < n; t++) {
        for (let y = 0; y < 96; y++) {
          p[(95 - y) * n + t] = FARBEN[a[t * 96 + y]];
        }
      }
      const c = new OffscreenCanvas(n, 96);
      c.getContext('2d').putImageData(B, 0, 0);
      spektrumBilder.set(k, c);
      neuZeichnen();
    }).catch(() => spektrumBilder.delete(k));
    return null;
  }

  /** Verstärkung eines Clips an der Stelle r (Sekunden ab Clipanfang) */
  function staerke(c, r) {
    let g = c.stumm ? 0 : 10 ** (c.laut / 20);
    if (c.ein && r < c.ein) {
      g *= Math.sin(r / c.ein * Math.PI / 2);
    }
    const e = c.lang - r;
    if (c.aus && e < c.aus) {
      g *= Math.sin(Math.max(0, e) / c.aus * Math.PI / 2);
    }
    if (c.punkte?.length) {
      g *= 10 ** (punktwert(c, c.ab + r) / 20);
    }
    return g;
  }

  /** Wert der Lautstärkekurve in dB */
  function punktwert(c, t) {
    const p = c.punkte;
    if (!p?.length) return 0;
    if (t <= p[0][0]) return p[0][1];
    for (let i = 1; i < p.length; i++) {
      if (t <= p[i][0]) {
        const [a, b] = [p[i - 1], p[i]];
        return a[1] + (b[1] - a[1]) * (t - a[0]) / Math.max(1e-6, b[0] - a[0]);
      }
    }
    return p.at(-1)[1];
  }

  // ---- Zeichnen ----
  /** Zeit in Pixel */
  const zuPixel = t => t * massstab - rolle.scrollLeft;

  /** Pixel in Zeit */
  const zuZeit = x => (x + rolle.scrollLeft) / massstab;

  /** Lage der Zeilen im Bild: Video und Spuren */
  function zeilenLage() {
    let y = LINEAL_HOEHE - rolle.scrollTop;
    const L = [];
    if (projekt.video) {
      L.push({ video: true, y, h: VIDEO_HOEHE });
      y += VIDEO_HOEHE + 4;
    }
    for (const s of projekt.spuren) {
      L.push({ s, y, h: hoehe });
      y += hoehe + 4;
    }
    L.ende = y;
    return L;
  }
  const farbwerte = {};

  /** Farben aus dem Stylesheet holen */
  function farben() {
    for (const n of ['grund', 'flaeche', 'text', 'leise', 'linie', 'akzent', 'zart', 'rot', 'warn', 'spur']) {
      farbwerte[n] = farbe('--' + n);
    }
  }
  let zeichnenGeplant = 0;

  /** Beim nächsten Bild neu zeichnen */
  function neuZeichnen() {
    if (!zeichnenGeplant && projekt) {
      zeichnenGeplant = requestAnimationFrame(() => {
        zeichnenGeplant = 0;
        zeichne();
      });
    }
  }

  /** Zeichenfläche scharf einstellen */
  function leinwand(c, w, h) {
    const r = devicePixelRatio || 1;
    if (c.width !== Math.round(w * r) || c.height !== Math.round(h * r)) {
      c.width = Math.round(w * r);
      c.height = Math.round(h * r);
      c.style.width = w + 'px';
      c.style.height = h + 'px';
    }
    const g = c.getContext('2d');
    g.setTransform(r, 0, 0, r, 0, 0);
    g.clearRect(0, 0, w, h);
    return g;
  }

  /** Abstand der Striche im Lineal in Sekunden */
  function linealSchritt() {
    for (const s of [.01, .02, .05, .1, .2, .5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1200, 1800, 3600]) {
      if (s * massstab >= 74) return s;
    }
    return 7200;
  }

  /** Zeitleiste zeichnen */
  function zeichne() {
    if (!projekt) return;
    farben();
    const W = rolle.clientWidth;
    const H = rolle.clientHeight;
    const E = projektEnde();
    const Z = zeilenLage();
    $('sp-innen').style.width = Math.max(W, (Math.max(E, laufendeAufnahme ? spielkopf : 0) + Math.max(6, W / massstab * .35)) * massstab) + 'px';
    $('sp-innen').style.height = Math.max(H, Z.ende + rolle.scrollTop + 70) + 'px';
    const g = leinwand(bild, W, H);
    g.font = '600 11.5px "Segoe UI",sans-serif';
    g.textBaseline = 'middle';
    $('sp-kopfinnen').style.transform = `translateY(${-rolle.scrollTop}px)`;
    const s = linealSchritt();
    const t0 = zuZeit(0);
    const t1 = zuZeit(W);
    g.strokeStyle = farbwerte.linie;
    g.globalAlpha = .55;
    g.beginPath();
    for (let t = Math.floor(t0 / s) * s; t <= t1; t += s) {
      const x = Math.round(zuPixel(t)) + .5;
      g.moveTo(x, LINEAL_HOEHE);
      g.lineTo(x, H);
    }
    g.stroke();
    g.globalAlpha = 1;
    for (const r of Z) {
      if (r.y > H || r.y + r.h < LINEAL_HOEHE) continue;
      if (r.video) {
        maleBild(g, r, W);
        continue;
      }
      const an = r.s.id === aktiveSpur()?.id;
      g.fillStyle = farbwerte.spur;
      g.globalAlpha = an ? 1 : .55;
      g.fillRect(0, r.y, W, r.h);
      g.globalAlpha = 1;
      for (const c of r.s.clips) {
        if (clipEnde(c) > t0 && c.start < t1) {
          maleClip(g, r, c, W);
        }
      }
      maleUeberblendung(g, r);
      if (laufendeAufnahme?.s === r.s.id) {
        maleAufnahme(g, r);
      }
    }
    if (pausen?.liste) {
      g.fillStyle = farbwerte.warn;
      g.globalAlpha = .28;
      for (const [a, b] of pausen.liste) {
        if (b > t0 && a < t1) {
          g.fillRect(zuPixel(a), LINEAL_HOEHE, Math.max(1.5, (b - a) * massstab), Z.ende - LINEAL_HOEHE);
        }
      }
      g.globalAlpha = 1;
    }
    if (bereich) {
      const x = zuPixel(bereich.a);
      const w = (bereich.b - bereich.a) * massstab;
      for (const r of Z) {
        if (r.video ? mitBild() : !bereich.spuren || bereich.spuren.has(r.s.id)) {
          g.fillStyle = farbwerte.akzent;
          g.globalAlpha = .2;
          g.fillRect(x, r.y, w, r.h);
        }
      }
      g.globalAlpha = .9;
      g.fillRect(x - .5, LINEAL_HOEHE, 1, Z.ende - LINEAL_HOEHE);
      g.fillRect(x + w - .5, LINEAL_HOEHE, 1, Z.ende - LINEAL_HOEHE);
      g.globalAlpha = 1;
    }
    // Lineal
    g.fillStyle = farbwerte.flaeche;
    g.fillRect(0, 0, W, LINEAL_HOEHE);
    if (bereich) {
      g.fillStyle = farbwerte.akzent;
      g.globalAlpha = loop ? .55 : .25;
      g.fillRect(zuPixel(bereich.a), 0, (bereich.b - bereich.a) * massstab, LINEAL_HOEHE);
      g.globalAlpha = 1;
    }
    g.fillStyle = farbwerte.linie;
    g.fillRect(0, LINEAL_HOEHE - 1, W, 1);
    g.fillStyle = farbwerte.leise;
    g.font = '11px "Segoe UI",sans-serif';
    for (let i = Math.floor(t0 / s); i * s <= t1; i++) {
      const t = i * s;
      const x = zuPixel(t);
      g.fillRect(Math.round(x), LINEAL_HOEHE - 9, 1, 8);
      g.fillText(zeit(t, s < .1 ? 2 : s < 1 ? 1 : 0), x + 4, LINEAL_HOEHE - 14);
      for (let k = 1; k < 5; k++) {
        g.fillRect(Math.round(x + k * s * massstab / 5), LINEAL_HOEHE - 4, 1, 3);
      }
    }
    for (const m of projekt.marken) {
      const x = zuPixel(m.t);
      if (x < -150 || x > W + 10) continue;
      g.fillStyle = farbwerte.warn;
      g.fillRect(x - .5, LINEAL_HOEHE - 12, 1, H);
      g.beginPath();
      g.moveTo(x - 5, 3);
      g.lineTo(x + 5, 3);
      g.lineTo(x + 5, 11);
      g.lineTo(x, 17);
      g.lineTo(x - 5, 11);
      g.fill();
      if (massstab * 3 > 40) {
        g.font = '600 11px "Segoe UI",sans-serif';
        const w = Math.min(140, g.measureText(m.name).width);
        g.globalAlpha = .92;
        g.fillStyle = farbwerte.flaeche;
        g.fillRect(x + 6, 1, w + 6, 16);
        g.globalAlpha = 1;
        g.fillStyle = farbwerte.warn;
        g.fillText(m.name, x + 8, 10, 140);
      }
    }
    $('sp-leer').hidden = !!alleClips().length || !!projekt.video || !!laufendeAufnahme;
    zeichneZeiger();
  }

  /** Einen Clip zeichnen */
  function maleClip(g, r, c, W) {
    const x = zuPixel(c.start);
    const w = c.lang * massstab;
    const f = SPURFARBEN[r.s.farbe];
    const an = auswahl.has(c.id);
    const y = r.y + 2;
    const h = r.h - 4;
    const a = Math.max(-4, x);
    const b = Math.min(W + 4, x + w);
    const q = projekt.quellen[c.q];
    const solo = projekt.spuren.some(s => s.solo);
    const leise = r.s.stumm || solo && !r.s.solo || c.stumm;
    g.save();
    if (leise) {
      g.globalAlpha = .4;
    }
    g.beginPath();
    g.roundRect(x + .5, y, Math.max(2, w - 1), h, 6);
    g.fillStyle = farbwerte.flaeche;
    g.fill();
    g.save();
    g.clip();
    g.fillStyle = f;
    g.globalAlpha *= an ? .26 : .14;
    g.fillRect(a, y, b - a, h);
    g.globalAlpha = leise ? .4 : 1;
    const oy = y + TITEL_HOEHE;
    const oh = h - TITEL_HOEHE;
    if (q) {
      const n = dateiVon(r.s, c);
      if (schalter.spektrum) {
        if (!maleSpektrum(g, c, n, a, b, oy, oh)) {
          maleWelle(g, c, n, q, a, b, oy, oh, f);
        }
      } else {
        maleWelle(g, c, n, q, a, b, oy, oh, f);
      }
    }
    g.fillStyle = f;
    g.globalAlpha = leise ? .4 : an ? 1 : .82;
    g.fillRect(a, y, b - a, TITEL_HOEHE - 2);
    g.globalAlpha = 1;
    if (w > 26) {
      g.fillStyle = '#fff';
      g.font = '600 11px "Segoe UI",sans-serif';
      const tx = Math.max(x + 7, 4);
      const z_ = [c.stumm && 'stumm', c.laut && mitVorzeichen(c.laut) + ' dB'].filter(Boolean).join(' · ');
      g.save();
      g.beginPath();
      g.rect(a, y, Math.max(0, b - tx - 4 + tx - a), TITEL_HOEHE);
      g.clip();
      g.fillText((c.name || q?.name || '') + (z_ ? '   ' + z_ : ''), tx, y + TITEL_HOEHE / 2 - .5);
      g.restore();
    }
    // Blenden
    g.fillStyle = farbwerte.text;
    for (const [l, vo] of [[c.ein, 1], [c.aus, -1]]) {
      if (l > 0) {
        const u = vo > 0 ? x : x + w;
        const v = u + vo * l * massstab;
        g.globalAlpha = .13;
        g.beginPath();
        g.moveTo(u, oy);
        for (let i = 0; i <= 16; i++) {
          g.lineTo(u + (v - u) * i / 16, oy + oh * (1 - Math.sin(i / 16 * Math.PI / 2)));
        }
        g.closePath();
        g.fill();
        g.globalAlpha = 1;
      }
    }
    g.restore();
    g.strokeStyle = an ? farbwerte.text : f;
    g.lineWidth = an ? 2 : 1;
    g.globalAlpha = an ? 1 : .7;
    g.beginPath();
    g.roundRect(x + .5, y + (an ? .5 : 0), Math.max(2, w - 1), h - (an ? 1 : 0), 6);
    g.stroke();
    g.globalAlpha = 1;
    if (w > 44 && (an || schwebt === c.id)) {
      for (const u of [x + c.ein * massstab, x + w - c.aus * massstab]) {
        const p = klemme(u, x + 8, x + w - 8);
        g.fillStyle = '#fff';
        g.strokeStyle = f;
        g.lineWidth = 2;
        g.beginPath();
        g.arc(p, oy + 6, 5, 0, 7);
        g.fill();
        g.stroke();
      }
    }
    if (schalter.kurve || c.punkte?.length) {
      const Y = v => oy + oh * (1 - klemme((v + 36) / 48, 0, 1));
      const P_ = c.punkte || [];
      g.strokeStyle = schalter.kurve ? farbwerte.warn : farbwerte.leise;
      g.lineWidth = schalter.kurve ? 2 : 1.2;
      g.beginPath();
      g.moveTo(x, Y(punktwert(c, c.ab)));
      for (const [t, v] of P_) {
        if (t > c.ab && t < c.ab + c.lang) {
          g.lineTo(x + (t - c.ab) * massstab, Y(v));
        }
      }
      g.lineTo(x + w, Y(punktwert(c, c.ab + c.lang)));
      g.stroke();
      if (schalter.kurve) {
        for (const [t, v] of P_) {
          if (t >= c.ab && t <= c.ab + c.lang) {
            g.fillStyle = farbwerte.warn;
            g.beginPath();
            g.arc(x + (t - c.ab) * massstab, Y(v), 4.5, 0, 7);
            g.fill();
          }
        }
      }
    }
    g.restore();
  }

  /** Welle eines Clips zeichnen */
  function maleWelle(g, c, n, q, a, b, y, h, f) {
    if (!n) return;
    const kan = q.kanaele;
    const B = kan === 2 && h >= 62 ? 2 : 1;
    const x0 = zuPixel(c.start);
    const pf = [new Path2D(), new Path2D()];
    let hol;
    let fz;
    if (massstab > 100) {
      const s = [147, 22, 4].find(s => HZ / s >= massstab) || 4;
      fz = HZ / s;
      const w = welle(n, kan);
      hol = (i, k) => {
        const t = Math.floor(i / 2000);
        const F = feineWelle(n, kan, s, t);
        if (!F) {
          if (!w) return null;
          const j = Math.floor(i * 100 / fz);
          const o = (j * kan + k) * 3;
          const A_ = w.T[0].a;
          return j < w.T[0].n ? [A_[o], A_[o + 1], A_[o + 2]] : null;
        }
        const o = ((i - t * 2000) * kan + k) * 2;
        return [F[o], F[o + 1], 0];
      };
    } else {
      const w = welle(n, kan);
      if (!w) return;
      let u = w.T[0];
      for (const v of w.T) {
        if (v.f >= massstab * .9) {
          u = v;
        }
      }
      fz = u.f;
      hol = (i, k) => {
        if (i >= u.n || i < 0) return null;
        const o = (i * kan + k) * 3;
        return [u.a[o], u.a[o + 1], u.a[o + 2]];
      };
    }
    const bh = h / B;
    for (let k = 0; k < B; k++) {
      const m = y + bh * (k + .5);
      const H = bh / 2 - 3;
      for (let x = Math.max(a, x0); x < Math.min(b, x0 + c.lang * massstab); x++) {
        const r = (x - x0) / massstab;
        const i0 = Math.floor((c.ab + r) * fz);
        const i1 = Math.max(i0 + 1, Math.floor((c.ab + r + 1 / massstab) * fz));
        let lo = 127;
        let hi = -127;
        let e = 0;
        for (let i = i0; i < i1; i++) {
          for (let l = B === 2 ? k : 0; l < (B === 2 ? k + 1 : kan); l++) {
            const v = hol(i, l);
            if (!v) continue;
            if (v[0] < lo) {
              lo = v[0];
            }
            if (v[1] > hi) {
              hi = v[1];
            }
            if (v[2] > e) {
              e = v[2];
            }
          }
        }
        if (hi < lo) continue;
        const s = staerke(c, r) / 127 * H;
        const o = klemme(hi * s, -H, H);
        const u = klemme(lo * s, -H, H);
        pf[0].rect(x, m - o, 1, Math.max(1, o - u));
        if (e) {
          const w = Math.min(H, e * s);
          pf[1].rect(x, m - w, 1, w * 2);
        }
      }
    }
    g.fillStyle = f;
    const ga = g.globalAlpha;
    g.globalAlpha = ga * .6;
    g.fill(pf[0]);
    g.globalAlpha = ga * .85;
    g.fill(pf[1]);
    g.globalAlpha = ga;
  }

  /** Spektrum eines Clips zeichnen */
  function maleSpektrum(g, c, n, a, b, y, h) {
    const t0 = c.ab + Math.max(0, zuZeit(a) - c.start);
    const t1 = c.ab + Math.min(c.lang, zuZeit(b) - c.start);
    if (!n || (t1 - t0) / 20 > 30) return false;
    g.fillStyle = 'rgb(12,18,18)';
    g.fillRect(a, y, b - a, h);
    for (let i = Math.floor(t0 / 20); i * 20 < t1; i++) {
      const s = spektrum(n, i);
      if (s) {
        g.drawImage(s, zuPixel(c.start + i * 20 - c.ab), y, s.width / 100 * massstab, h);
      }
    }
    return true;
  }

  /** Überblendungen zwischen überlappenden Clips */
  function maleUeberblendung(g, r) {
    const L = r.s.clips;
    for (let i = 1; i < L.length; i++) {
      const a = L[i].start;
      const b = Math.min(clipEnde(L[i - 1]), clipEnde(L[i]));
      if (b - a < .004) continue;
      const x = zuPixel(a);
      const w = (b - a) * massstab;
      const y = r.y + TITEL_HOEHE + 2;
      const h = r.h - TITEL_HOEHE - 6;
      if (x > rolle.clientWidth || x + w < 0) continue;
      g.fillStyle = farbwerte.flaeche;
      g.globalAlpha = .5;
      g.fillRect(x, y, w, h);
      g.globalAlpha = 1;
      g.strokeStyle = farbwerte.text;
      g.lineWidth = 1.5;
      g.beginPath();
      for (const v of [0, 1]) {
        for (let k = 0; k <= 12; k++) {
          const q = Math.sin((v ? 1 - k / 12 : k / 12) * Math.PI / 2);
          g[k ? 'lineTo' : 'moveTo'](x + w * k / 12, y + h * (1 - q));
        }
      }
      g.stroke();
    }
  }

  /** Videospur mit kleinen Bildern */
  function maleBild(g, r, W) {
    const E = [];
    for (const c of projekt.video.clips) {
      const x = zuPixel(c.start);
      const w = c.lang * massstab;
      if (x > W || x + w < 0) continue;
      g.save();
      g.beginPath();
      g.roundRect(x + .5, r.y + 2, Math.max(2, w - 1), r.h - 4, 6);
      g.clip();
      g.fillStyle = '#10201e';
      g.fillRect(x, r.y, w, r.h);
      const bb = (r.h - 4) * seitenverhaeltnis;
      for (let k = Math.max(0, Math.floor(-x / bb)); k * bb < Math.min(w, W - x); k++) {
        const t = c.ab + (k + .5) * bb / massstab;
        const b = naechstesVorschaubild(t);
        if (b) {
          g.drawImage(b, x + k * bb, r.y + 2, bb, r.h - 4);
        }
      }
      g.restore();
      g.strokeStyle = farbwerte.leise;
      g.lineWidth = 1;
      g.beginPath();
      g.roundRect(x + .5, r.y + 2, Math.max(2, w - 1), r.h - 4, 6);
      g.stroke();
    }
  }

  /** Zeiger und Einrastlinie, liegt über dem Rest */
  function zeichneZeiger() {
    if (!projekt) return;
    const W = rolle.clientWidth;
    const H = rolle.clientHeight;
    const g = leinwand(drauf, W, H);
    const x = zuPixel(spielkopf);
    if (x > -8 && x < W + 8) {
      g.fillStyle = laufendeAufnahme ? farbwerte.rot : farbwerte.text;
      g.fillRect(x - .75, LINEAL_HOEHE - 12, 1.5, H);
      g.beginPath();
      g.moveTo(x - 6, LINEAL_HOEHE - 13);
      g.lineTo(x + 6, LINEAL_HOEHE - 13);
      g.lineTo(x + 6, LINEAL_HOEHE - 7);
      g.lineTo(x, LINEAL_HOEHE);
      g.lineTo(x - 6, LINEAL_HOEHE - 7);
      g.fill();
    }
    if (zugriff?.fang != null) {
      g.strokeStyle = farbwerte.akzent;
      g.setLineDash([4, 3]);
      g.beginPath();
      g.moveTo(zuPixel(zugriff.fang), 0);
      g.lineTo(zuPixel(zugriff.fang), H);
      g.stroke();
    }
    $('sp-zeit').textContent = zeit(spielkopf, 1);
    $('sp-dauer').textContent = '/ ' + zeit(projektEnde(), 1);
    $('sp-bereich').textContent = bereich
      ? `Bereich ${zeit(bereich.a, 2)} bis ${zeit(bereich.b, 2)}, ${komma(bereich.b - bereich.a, 2)} s`
      : '';
    bildlauf();
  }

  /** Maßstab ändern, die Stelle x bleibt stehen */
  function zoome(n, x = rolle.clientWidth / 2) {
    const t = zuZeit(x);
    const W = rolle.clientWidth;
    const E = Math.max(1, projektEnde());
    massstab = klemme(n, Math.min(W / E * .5, 20), Math.min(8000, 3e7 / E));
    zeichne();
    rolle.scrollLeft = t * massstab - x;
    $('sp-zoom').value = Math.log(massstab);
    neuZeichnen();
  }

  /** Bereich oder ganzes Projekt ins Bild holen */
  function passend() {
    const a = bereich;
    const W = rolle.clientWidth;
    if (a) {
      massstab = klemme(W * .8 / (a.b - a.a), .05, 8000);
      zeichne();
      rolle.scrollLeft = a.a * massstab - W * .1;
    } else {
      massstab = klemme((W - 30) / Math.max(5, projektEnde()), .05, 400);
      zeichne();
      rolle.scrollLeft = 0;
    }
    $('sp-zoom').value = Math.log(massstab);
    neuZeichnen();
  }

  // ---- Maus ----
  /** Was liegt unter der Maus? */
  function trefferUnterMaus(e) {
    const R = rolle.getBoundingClientRect();
    const x = e.clientX - R.left;
    const y = e.clientY - R.top;
    const t = Math.max(0, zuZeit(x));
    const B = { x, y, t, zone: 'leer' };
    if (x > rolle.clientWidth || y > rolle.clientHeight) return { ...B, zone: 'aussen' };
    if (y < LINEAL_HOEHE) {
      const m = projekt.marken.find(m => Math.abs(zuPixel(m.t) - x) < 7);
      return { ...B, zone: m ? 'marke' : 'lineal', m };
    }
    const r = zeilenLage().find(r => y >= r.y && y < r.y + r.h + 4);
    if (!r) return { ...B, zone: 'unten' };
    if (r.video) return { ...B, zone: 'video' };
    B.s = r.s;
    B.r = r;
    for (const c of [...r.s.clips].reverse()) {
      const a = zuPixel(c.start);
      const b = a + c.lang * massstab;
      if (x < a - 4 || x > b + 4) continue;
      B.c = c;
      const oy = r.y + 2 + TITEL_HOEHE;
      const oh = r.h - 4 - TITEL_HOEHE;
      if (schalter.kurve && y > oy) {
        B.db = klemme((1 - (y - oy) / oh) * 48 - 36, -36, 12);
        B.pi = (c.punkte || []).findIndex(p => Math.hypot(a + (p[0] - c.ab) * massstab - x, oy + oh * (1 - klemme((p[1] + 36) / 48, 0, 1)) - y) < 9);
        return { ...B, zone: 'kurve' };
      }
      if (b - a > 44 && Math.abs(y - oy - 6) < 8) {
        if (Math.abs(klemme(a + c.ein * massstab, a + 8, b - 8) - x) < 8) return { ...B, zone: 'ein' };
        if (Math.abs(klemme(b - c.aus * massstab, a + 8, b - 8) - x) < 8) return { ...B, zone: 'aus' };
      }
      const rand = Math.min(7, (b - a) / 4);
      if (x < a + rand) return { ...B, zone: 'links' };
      if (x > b - rand) return { ...B, zone: 'rechts' };
      return { ...B, zone: y < oy ? 'titel' : 'koerper' };
    }
    return B;
  }
  const MAUSHINWEISE = {
    lineal: 'Klick setzt den Zeiger. Ziehen mit Umschalt markiert einen Bereich.',
    marke: 'Marke ziehen verschiebt sie. Rechtsklick zeigt mehr.',
    titel: 'Am Titel ziehen verschiebt den Clip, auch auf eine andere Spur. Umschalt + Klick wählt mehrere.',
    koerper: 'Klick setzt den Zeiger, Ziehen markiert einen Bereich. S teilt, Entf löscht, Doppelklick markiert den ganzen Clip.',
    links: 'Rand ziehen kürzt den Clip oder holt Weggeschnittenes zurück.',
    rechts: 'Rand ziehen kürzt den Clip oder holt Weggeschnittenes zurück.',
    ein: 'Punkt ziehen blendet den Clip ein.',
    aus: 'Punkt ziehen blendet den Clip aus.',
    kurve: 'Klick setzt einen Punkt, Ziehen macht lauter oder leiser, Doppelklick entfernt ihn.',
    video: 'Das Bild wird zusammen mit dem Ton geschnitten.',
    leer: 'Doppelklick auf eine Lücke markiert sie, Entf schließt sie dann.',
    unten: 'Zieh Dateien hierher, um sie auf eine neue Spur zu legen.',
    aussen: ''
  };
  const MAUSFORMEN = {
    titel: 'grab',
    links: 'ew-resize',
    rechts: 'ew-resize',
    ein: 'ew-resize',
    aus: 'ew-resize',
    marke: 'ew-resize',
    koerper: 'text',
    leer: 'text',
    kurve: 'crosshair'
  };

  /** Zeit an Clipränder, Marken und Zeiger ziehen */
  function einrasten(t, ohneC = new Set()) {
    if (!schalter.raster || zugriff?.frei) return [t, null];
    let b = 9 / massstab;
    let g = null;
    const K = [0, spielkopf, ...projekt.marken.map(m => m.t)];
    for (const c of alleClips()) {
      if (!ohneC.has(c.id)) {
        K.push(c.start, clipEnde(c));
      }
    }
    for (const k of K) {
      if (Math.abs(k - t) < b) {
        b = Math.abs(k - t);
        g = k;
      }
    }
    return g === null ? [t, null] : [g, g];
  }
  drauf.style.pointerEvents = 'none';
  bild.onpointermove = e => {
    if (zugriff || !projekt) return;
    const w = trefferUnterMaus(e);
    const c = w.c?.id || null;
    bild.style.cursor = MAUSFORMEN[w.zone] || 'default';
    if (Date.now() - hinweisZeit > 3500) {
      $('sp-tipp').textContent = MAUSHINWEISE[w.zone];
    }
    if (schwebt !== c) {
      schwebt = c;
      neuZeichnen();
    }
  };
  bild.onpointerleave = () => {
    if (schwebt) {
      schwebt = null;
      neuZeichnen();
    }
  };
  bild.onpointerdown = e => {
    if (!projekt || e.button || laufendeAufnahme) return;
    menueSchliessen();
    document.activeElement?.blur?.();
    const w = trefferUnterMaus(e);
    const alt = schnappschuss();
    const um = e.shiftKey || e.ctrlKey;
    if (w.zone === 'aussen') return;
    bild.setPointerCapture(e.pointerId);
    if (w.s && aktiveSpurId !== w.s.id) {
      aktiveSpurId = w.s.id;
      zeichneSpurkoepfe();
    }
    const G = { x0: e.clientX, y0: e.clientY, alt, bewegt: false, fang: null };
    zugriff = G;
    if (w.zone === 'marke') {
      G.tu = t => {
        const m = projekt.marken.find(m => m.id === w.m.id);
        [m.t, G.fang] = einrasten(t);
        m.t = Math.max(0, m.t);
      };
      G.text = 'Marke verschieben';
      G.klick = () => setzeSpielkopf(w.m.t);
    } else if (w.zone === 'titel') {
      if (um) {
        if (auswahl.has(w.c.id)) {
          auswahl.delete(w.c.id);
        } else {
          auswahl.add(w.c.id);
        }
      } else if (!auswahl.has(w.c.id)) {
        auswahl = new Set([w.c.id]);
      }
      bereich = null;
      const V_ = JSON.parse(alt).spuren;
      const B = [...auswahl].flatMap(id => V_.flatMap((s, i) => s.clips.filter(c => c.id === id).map(c => ({
        c,
        i
      }))));
      const min = Math.min(...B.map(b => b.c.start));
      const i0 = projekt.spuren.indexOf(w.s);
      G.text = 'Verschieben';
      G.tu = (t, e) => {
        let dt = Math.max(-min, t - w.t);
        let best = null;
        for (const b of B) {
          for (const k of [b.c.start, clipEnde(b.c)]) {
            const [f, x] = einrasten(k + dt, auswahl);
            if (x !== null && (best === null || Math.abs(f - k - dt) < Math.abs(best))) {
              best = f - k - dt;
              G.fang = x;
            }
          }
        }
        if (best === null) {
          G.fang = null;
        } else {
          dt = Math.max(-min, dt + best);
        }
        const u = trefferUnterMaus(e);
        const j = u.s ? projekt.spuren.findIndex(s => s.id === u.s.id) : i0;
        const di = klemme(j - i0, -Math.min(...B.map(b => b.i)), projekt.spuren.length - 1 - Math.max(...B.map(b => b.i)));
        for (const s of projekt.spuren) {
          s.clips = s.clips.filter(c => !auswahl.has(c.id));
        }
        for (const b of B) {
          projekt.spuren[b.i + di].clips.push({ ...b.c, start: b.c.start + dt });
        }
        aktiveSpurId = projekt.spuren[klemme(i0 + di, 0, projekt.spuren.length - 1)].id;
      };
      G.ende = () => {
        for (const id of auswahl) {
          const x = finde(id);
          if (x) {
            raeumeVerdecktes(x.s, x.c);
          }
        }
      };
      G.klick = () => {
        if (!um) {
          auswahl = new Set([w.c.id]);
        }
        setzeSpielkopf(w.t);
      };
    } else if (w.zone === 'links' || w.zone === 'rechts') {
      const li = w.zone === 'links';
      const c0 = { ...w.c };
      const q = projekt.quellen[c0.q];
      auswahl = new Set([c0.id]);
      bereich = null;
      G.text = 'Rand ziehen';
      G.tu = t => {
        const c = finde(c0.id).c;
        let k;
        [k, G.fang] = einrasten(t, new Set([c0.id]));
        if (li) {
          const v = klemme(k, Math.max(0, c0.start - c0.ab), clipEnde(c0) - .02);
          c.start = v;
          c.ab = c0.ab + v - c0.start;
          c.lang = clipEnde(c0) - v;
        } else {
          c.lang = klemme(k - c0.start, .02, q.dauer - c0.ab);
        }
        c.ein = Math.min(c0.ein, c.lang);
        c.aus = Math.min(c0.aus, c.lang);
      };
      G.ende = () => {
        const x = finde(c0.id);
        raeumeVerdecktes(x.s, x.c);
      };
    } else if (w.zone === 'ein' || w.zone === 'aus') {
      auswahl = new Set([w.c.id]);
      const k = w.zone;
      G.text = k === 'ein' ? 'Einblenden' : 'Ausblenden';
      G.tu = t => {
        const c = finde(w.c.id).c;
        const o = k === 'ein' ? 'aus' : 'ein';
        c[k] = klemme(k === 'ein' ? t - c.start : clipEnde(c) - t, 0, c.lang - c[o]);
        if (c[k] < .02) {
          c[k] = 0;
        }
        zeigeHinweis(`${G.text}: ${komma(c[k], 2)} s`);
      };
    } else if (w.zone === 'kurve') {
      const c = w.c;
      c.punkte ??= [];
      let p;
      if (w.pi >= 0) {
        p = c.punkte[w.pi];
      } else {
        p = [
          c.ab + w.t - c.start,
          c.punkte.length ? Math.round(punktwert(c, c.ab + w.t - c.start) * 10) / 10 : 0
        ];
        if (!c.punkte.length && Math.abs(w.db) > 6) {
          p[1] = Math.round(w.db);
        }
        c.punkte.push(p);
        c.punkte.sort((a, b) => a[0] - b[0]);
      }
      auswahl = new Set([c.id]);
      G.immer = true;
      G.text = 'Lautstärkekurve';
      G.tu = (t, e) => {
        const u = trefferUnterMaus(e);
        const oy = w.r.y + 2 + TITEL_HOEHE;
        const oh = w.r.h - 4 - TITEL_HOEHE;
        p[0] = klemme(c.ab + t - c.start, c.ab, c.ab + c.lang);
        p[1] = Math.round(klemme((1 - (u.y - oy) / oh) * 48 - 36, -36, 12) * 2) / 2;
        if (Math.abs(p[1]) < 1) {
          p[1] = 0;
        }
        c.punkte.sort((a, b) => a[0] - b[0]);
        zeigeHinweis(`Lautstärke hier: ${mitVorzeichen(p[1])} dB`);
      };
    } else {
      const L = w.zone === 'lineal';
      if (L && !e.shiftKey) {
        G.sofort = true;
        G.tu = t => {
          spielkopf = Math.max(0, t);
          zeichneZeiger();
        };
        G.tu(w.t);
        G.nurZeiger = true;
        G.klick = () => setzeSpielkopf(w.t);
      } else {
        const a0 = um && bereich
          ? Math.abs(w.t - bereich.a) < Math.abs(w.t - bereich.b) ? bereich.b : bereich.a
          : um ? spielkopf : w.t;
        G.bereich = true;
        G.tu = (t, e) => {
          let k;
          [k, G.fang] = einrasten(t);
          const [a] = um ? [a0] : einrasten(a0);
          const u = trefferUnterMaus(e);
          const Z = zeilenLage().filter(r => r.s);
          const i = Z.findIndex(r => r.s === w.s);
          const j = u.s ? Z.findIndex(r => r.s === u.s) : i;
          bereich = {
            a: Math.max(0, Math.min(a, k)),
            b: Math.max(a, k),
            spuren: L || schalter.alle && i === j || i < 0
              ? null
              : new Set(Z.slice(Math.min(i, j), Math.max(i, j) + 1).map(r => r.s.id))
          };
          if (bereich.b - bereich.a < .003) {
            bereich = null;
          }
          auswahl.clear();
        };
        G.klick = () => {
          if (um && G.tu) {
            G.tu(w.t, e);
          } else {
            bereich = null;
            auswahl = w.c ? new Set([w.c.id]) : new Set();
          }
          setzeSpielkopf(w.t);
        };
      }
    }
    zeichneSeitenfeld();
    knoepfe();
    neuZeichnen();
  };
  bild.onpointermove_ = bild.onpointermove;
  bild.addEventListener('pointermove', e => {
    const G = zugriff;
    if (!G) return;
    if (!G.bewegt && !G.sofort && Math.hypot(e.clientX - G.x0, e.clientY - G.y0) < 4) return;
    G.bewegt = true;
    G.frei = e.altKey;
    const R = rolle.getBoundingClientRect();
    const x = e.clientX - R.left;
    if (x < 20) {
      rolle.scrollLeft -= 18;
    } else if (x > rolle.clientWidth - 20) {
      rolle.scrollLeft += 18;
    }
    G.tu?.(Math.max(0, zuZeit(x)), e);
    if (G.nurZeiger) {
      zeichneZeiger();
    } else {
      neuZeichnen();
    }
  });

  /** Maus losgelassen: Änderung übernehmen */
  const zugBeenden = e => {
    const G = zugriff;
    if (!G) return;
    zugriff = null;
    if (e.type === 'pointercancel' && G.bewegt) {
      Object.assign(projekt, JSON.parse(G.alt));
      nachAenderung();
      return;
    }
    if (!G.bewegt && G.klick) {
      G.klick();
    } else if (G.nurZeiger) {
      setzeSpielkopf(spielkopf);
    } else if (G.bereich && bereich && !wiedergabe) {
      setzeSpielkopf(bereich.a);
    }
    if (G.bewegt || G.immer) {
      G.ende?.();
      if (!G.bereich && !G.nurZeiger) {
        fertig(G.alt, G.text);
      }
    }
    zeichneSeitenfeld();
    knoepfe();
    neuZeichnen();
  };
  bild.addEventListener('pointerup', zugBeenden);
  bild.addEventListener('pointercancel', zugBeenden);
  bild.ondblclick = e => {
    const w = trefferUnterMaus(e);
    if (w.zone === 'kurve' && w.pi >= 0) {
      aendere('Punkt entfernen', () => w.c.punkte.splice(w.pi, 1));
    } else if (w.zone === 'titel') {
      zeigeFeld('auswahl');
      $('sp-feld').querySelector('input[type=text]')?.select();
    } else if (w.zone === 'marke') {
      zeigeFeld('marken');
    } else if (w.c && w.zone === 'koerper') {
      bereich = { a: w.c.start, b: clipEnde(w.c), spuren: null };
      auswahl.clear();
      zeichneSeitenfeld();
      knoepfe();
      neuZeichnen();
    } else if (w.zone === 'leer' && w.s) {
      const L = schalter.alle ? spurenZumSchneiden().flatMap(s => s.clips) : w.s.clips;
      const a = Math.max(0, ...L.filter(c => clipEnde(c) <= w.t).map(clipEnde));
      const b = Math.min(...L.filter(c => c.start >= w.t).map(c => c.start));
      if (b < Infinity && b - a > .01 && !L.some(c => c.start < w.t && clipEnde(c) > w.t)) {
        bereich = { a, b, spuren: null };
        zeichneSeitenfeld();
        knoepfe();
        neuZeichnen();
      }
    }
  };
  rolle.addEventListener('scroll', () => zeichne());
  rolle.addEventListener('wheel', e => {
    if (e.ctrlKey) {
      e.preventDefault();
      zoome(massstab * Math.exp(-e.deltaY * .002), e.clientX - rolle.getBoundingClientRect().left);
    } else if (e.altKey) {
      e.preventDefault();
      hoehe = klemme(hoehe - Math.sign(e.deltaY) * 12, 56, 260);
      localStorage.hoehe = hoehe;
      zeichneSpurkoepfe();
      neuZeichnen();
    } else if (!e.shiftKey && !e.deltaX && rolle.scrollHeight <= rolle.clientHeight + 2) {
      e.preventDefault();
      rolle.scrollLeft += e.deltaY;
    }
  }, { passive: false });
  $('sp-koepfe').addEventListener('wheel', e => {
    rolle.scrollTop += e.deltaY;
  }, { passive: true });
  new ResizeObserver(() => {
    if (projekt) {
      zeichne();
    }
  }).observe(rolle);
  // Rechtsklick
  const menueSchliessen = () => {
    $('sp-menue').hidden = true;
  };
  addEventListener('pointerdown', e => {
    if (!$('sp-menue').contains(e.target)) {
      menueSchliessen();
    }
  }, true);

  /** Menü an der Maus. Eintrag: [Text, Aktion, Taste, gesperrt] */
  function menueOeffnen(e, L) {
    e.preventDefault();
    const m = $('sp-menue');
    m.replaceChildren(...L.filter(x => x !== undefined).map(x => x
      ? el('button', { disabled: !!x[3], onclick: () => { menueSchliessen(); x[1](); } }, el('span', {
        textContent: x[0]
      }), el('small', { textContent: x[2] || '' }))
      : el('hr')));
    m.hidden = false;
    const b = m.getBoundingClientRect();
    m.style.left = Math.min(e.clientX, innerWidth - b.width - 8) + 'px';
    m.style.top = Math.max(8, Math.min(e.clientY, innerHeight - b.height - 8)) + 'px';
  }
  bild.oncontextmenu = e => {
    e.preventDefault();
    if (!projekt || laufendeAufnahme) return;
    const w = trefferUnterMaus(e);
    if (w.zone === 'marke') {
      menueOeffnen(e, [
        ['Umbenennen', () => zeigeFeld('marken')],
        [
          'Marke löschen',
          () => aendere('Marke löschen', () => {
            projekt.marken = projekt.marken.filter(m => m.id !== w.m.id);
          })
        ]
      ]);
      return;
    }
    if (w.s) {
      aktiveSpurId = w.s.id;
      zeichneSpurkoepfe();
    }
    const inB = bereich && w.t >= bereich.a && w.t <= bereich.b;
    if (!inB) {
      bereich = null;
      if (w.c && !auswahl.has(w.c.id)) {
        auswahl = new Set([w.c.id]);
      }
      if (!w.c) {
        auswahl.clear();
      }
      if (!wiedergabe) {
        setzeSpielkopf(w.t);
      }
    }
    zeichneSeitenfeld();
    knoepfe();
    neuZeichnen();
    const c = w.c;
    menueOeffnen(e, inB
      ? [
        ['Bereich löschen', () => loescheAuswahl(), 'Entf'],
        [
          'Löschen, Lücke lassen',
          () => {
            if (bereich) {
              aendere('Bereich löschen', () => bereicheEntfernen([[bereich.a, bereich.b]], false, spurenImBereich()));
            }
            bereich = null;
            neuZeichnen();
          }
        ],
        ['Nur diesen Bereich behalten', nurBereichBehalten, 'Strg+T'],
        null,
        ['Mit Piepton überdecken', pieptonEinsetzen],
        ['Lauter (+3 dB)', () => bereichLaut(3)],
        ['Leiser (−3 dB)', () => bereichLaut(-3)],
        ['Hier einblenden', () => bereichBlende('ein')],
        ['Hier ausblenden', () => bereichBlende('aus')],
        null,
        ['Kopieren', () => kopiere(), 'Strg+C'],
        ['Ausschneiden', () => kopiere(true), 'Strg+X'],
        ['Diesen Bereich exportieren …', () => exportOeffnen(true)]
      ]
      : [
        ...(c
          ? [
            ['Hier teilen', teileAmZeiger, 'S'],
            ['Löschen', () => loescheAuswahl(), 'Entf'],
            ['Anfang bis hierher weg', () => kuerzeBisZeiger(true), 'Q'],
            ['Ab hier bis Ende weg', () => kuerzeBisZeiger(false), 'W'],
            null,
            [
              c.stumm ? 'Wieder hören' : 'Stumm schalten',
              () => aendere('Stumm', () => {
                for (const x of gewaehlt()) {
                  x.c.stumm = !c.stumm;
                }
              })
            ],
            ['Verdoppeln', verdopple, 'Strg+D'],
            ['Kopieren', () => kopiere(), 'Strg+C'],
            ['Ausschneiden', () => kopiere(true), 'Strg+X']
          ]
          : []),
        ['Einfügen', einfuegen, 'Strg+V', !ablage],
        [
          'Stille einfügen (1 s)',
          () => aendere('Stille einfügen', () => {
            schaffePlatz(spielkopf, 1, spurenZumSchneiden());
            if (mitBild()) {
              teileClips([projekt.video], spielkopf);
              for (const v of projekt.video.clips) {
                if (v.start >= spielkopf - 1e-6) {
                  v.start += 1;
                }
              }
            }
          })
        ],
        ['Marke setzen', () => setzeMarke(), 'M'],
        ['Datei hier einfügen …', () => dateienWaehlen()]
      ]);
  };

  /** Clips genau auf den markierten Bereich zuschneiden */
  function bereichClips() {
    const L = spurenImBereich();
    for (const t of [bereich.a, bereich.b]) {
      teileClips(L, t);
    }
    return L.flatMap(s => s.clips).filter(c => c.start >= bereich.a - .004 && clipEnde(c) <= bereich.b + .004);
  }

  /** Bereich lauter oder leiser machen */
  const bereichLaut = x => aendere(x > 0 ? 'Lauter' : 'Leiser', () => {
    for (const c of bereichClips()) {
      c.laut = klemme(c.laut + x, -60, 24);
    }
  });

  /** Bereich ein- oder ausblenden */
  const bereichBlende = k => aendere(k === 'ein' ? 'Einblenden' : 'Ausblenden', () => {
    for (const c of bereichClips()) {
      c[k] = c.lang;
    }
  });

  /** Bereich mit einem Piepton überdecken */
  async function pieptonEinsetzen() {
    const { a, b } = bereich;
    const L = spurenImBereich();
    try {
      const r = await api('/api/spur/piep/' + projekt.id, { lang: b - a });
      projekt.quellen[r.q] = r.quelle;
      aendere('Piepton', () => {
        bereicheEntfernen([[a, b]], false, L);
        (L.find(s => s.id === aktiveSpurId) || L[0]).clips.push(clipAusQuelle(r, a));
      });
      bereich = null;
      neuZeichnen();
    } catch (e) {
      melde(e.message, true);
    }
  }

  /** Neuer Clip aus einer eingelesenen Datei */
  const clipAusQuelle = (r, start) => ({
    id: neueKennung('c'),
    q: r.q,
    start,
    ab: 0,
    lang: r.quelle.dauer,
    laut: 0,
    ein: 0,
    aus: 0,
    name: r.quelle.name,
    stumm: false,
    punkte: []
  });

  // ---- Abspielen ----
  let audio = null;
  let ausgang = null;
  let messer = [];
  let wiedergabe = null;

  /** Tonausgabe beim ersten Mal einrichten */
  function audioStarten() {
    if (!audio) {
      audio = new AudioContext({ sampleRate: HZ, latencyHint: 'interactive' });
      ausgang = audio.createGain();
      const t = audio.createChannelSplitter(2);
      ausgang.connect(audio.destination);
      ausgang.connect(t);
      messer = [0, 1].map(i => {
        const a = audio.createAnalyser();
        a.fftSize = 1024;
        t.connect(a, i);
        return a;
      });
    }
    if (audio.state !== 'running') {
      audio.resume();
    }
    return audio;
  }

  /** Welche Stelle des Projekts ist zur Zeit t zu hören? */
  const hoerStelle = (s, t) => {
    let g = s.seg[0];
    for (const x of s.seg) {
      if (x.t <= t) {
        g = x;
      }
    }
    return g ? g.p + klemme(t - g.t, 0, g.dauer) * g.tempo : s.a;
  };

  /** Ab a abspielen, auf Wunsch nur bis b */
  async function abspielen(a = spielkopf, bis = null) {
    anhalten();
    spielkopf = a;
    const s = wiedergabe = {
      a,
      bis,
      p: a,
      seg: [],
      q: new Set(),
      tempo,
      g: neueKennung('g'),
      gen: 0,
      endlos: !!laufendeAufnahme
    };
    knoepfe();
    await sichern();
    if (wiedergabe !== s) return;
    const E = projektEnde();
    if (!s.endlos && bis === null && a >= E - .02) {
      s.p = s.a = spielkopf = 0;
    }
    audioStarten();
    s.t = audio.currentTime + .1;
    fuelleNach(s);
    taktgeber();
  }

  /** Wiedergabe anhalten */
  function anhalten() {
    const s = wiedergabe;
    if (!s) return;
    wiedergabe = null;
    for (const q of s.q) {
      try {
        q.stop();
      } catch {}
    }
    if (!$('sp-video').paused) {
      $('sp-video').pause();
    }
    knoepfe();
    zeichneZeiger();
    pegel();
  }

  /** Ton stückweise vom Rechenteil holen und lückenlos einreihen */
  async function fuelleNach(s) {
    while (wiedergabe === s && !s.fertig) {
      if (s.t - audio.currentTime > 1.1) {
        await new Promise(r => setTimeout(r, 70));
        continue;
      }
      const gen = s.gen;
      const kreis = loop && s.bis === null && !s.endlos;
      const [la, lb] = bereich && kreis ? [bereich.a, bereich.b] : [0, projektEnde()];
      const E = s.endlos ? Infinity : s.bis ?? (kreis ? lb : Math.max(projektEnde(), s.p));
      if (s.p >= E - .002) {
        if (kreis && lb - la > .05) {
          s.p = la;
          s.g = neueKennung('g');
          continue;
        }
        s.fertig = true;
        break;
      }
      const n = Math.max(64, Math.min(s.seg.length ? 22528 : 9216, Math.ceil((E - s.p) * HZ / s.tempo)));
      let b;
      try {
        const r = await fetch(`/api/spur/ton/${projekt.id}?a=${Math.round(s.p * HZ)}&n=${n}&tempo=${s.tempo}&g=${s.g}`);
        if (!r.ok) throw 0;
        b = new Int16Array(await r.arrayBuffer());
      } catch {
        if (wiedergabe === s) {
          anhalten();
          melde('Der Ton ließ sich nicht abspielen.', true);
        }
        return;
      }
      if (wiedergabe !== s) return;
      if (gen !== s.gen) continue;
      const l = b.length / 2;
      const B = audio.createBuffer(2, l, HZ);
      for (let k = 0; k < 2; k++) {
        const x = B.getChannelData(k);
        for (let i = 0; i < l; i++) {
          x[i] = b[i * 2 + k] / 32768;
        }
      }
      const q = audio.createBufferSource();
      q.buffer = B;
      q.connect(ausgang);
      if (s.t < audio.currentTime + .01) {
        s.t = audio.currentTime + .03;
      }
      q.start(s.t);
      q.beginn = s.t;
      s.q.add(q);
      q.onended = () => s.q.delete(q);
      s.seg.push({ t: s.t, p: s.p, dauer: l / HZ, tempo: s.tempo });
      if (s.seg.length > 60) {
        s.seg.shift();
      }
      s.t += l / HZ;
      s.p += l / HZ * s.tempo;
    }
  }

  /** Änderungen beim Hören: ab gleich mit dem neuen Stand weiterspielen */
  function umplanen() {
    const s = wiedergabe;
    if (!s || !s.seg.length) return;
    const c = Math.min(s.t, audio.currentTime + .22);
    const p = hoerStelle(s, c);
    s.gen++;
    for (const q of s.q) {
      if (q.beginn >= c - .001) {
        q.stop();
        s.q.delete(q);
      } else {
        try {
          q.stop(c);
        } catch {}
      }
    }
    s.seg = s.seg.filter(x => x.t < c - .001);
    if (s.seg.length) {
      const g = s.seg.at(-1);
      g.dauer = Math.min(g.dauer, c - g.t);
    }
    const war = s.fertig;
    s.fertig = false;
    s.t = c;
    s.p = p;
    s.tempo = tempo;
    s.g = neueKennung('g');
    if (war) {
      fuelleNach(s);
    }
  }

  /** Bei jedem Bild Zeiger, Pegel und Video nachführen */
  function taktgeber() {
    const s = wiedergabe;
    if (!s && !laufendeAufnahme) return;
    requestAnimationFrame(taktgeberStarten);
  }
  let taktgeberLaeuft = 0;

  /** Taktgeber starten, falls er nicht läuft */
  function taktgeberStarten() {
    if (taktgeberLaeuft) return;
    taktgeberLaeuft = 1;
    const lauf = () => {
      const s = wiedergabe;
      if (!projekt || !s && !laufendeAufnahme) {
        taktgeberLaeuft = 0;
        pegel();
        return;
      }
      if (s && s.seg.length && !zugriff?.nurZeiger) {
        const t = audio.currentTime - (audio.outputLatency || 0);
        spielkopf = hoerStelle(s, t);
        if (s.fertig && t >= s.t) {
          const a = s.bis === null ? s.a : s.bis;
          anhalten();
          spielkopf = s.bis === null ? s.a : a;
        }
      } else if (laufendeAufnahme && !s) {
        spielkopf = laufendeAufnahme.start + laufendeAufnahme.n / HZ;
      }
      const x = zuPixel(spielkopf);
      const W = rolle.clientWidth;
      if (!zugriff && (x > W * .92 || x < 0)) {
        rolle.scrollLeft = spielkopf * massstab - W * .08;
      }
      if (laufendeAufnahme) {
        neuZeichnen();
      }
      zeichneZeiger();
      pegel();
      requestAnimationFrame(lauf);
    };
    lauf();
  }

  /** Leertaste: abspielen, anhalten oder Aufnahme beenden */
  const umschalten = () => {
    if (laufendeAufnahme) {
      aufnahmeEnde();
      return;
    }
    if (wiedergabe) {
      anhalten();
    } else {
      abspielen();
    }
  };
  const puffer = new Float32Array(1024);
  const pegelHoch = [0, 0];

  /** Pegelanzeige zeichnen */
  function pegel() {
    const c = $('sp-pegel');
    const w = c.clientWidth;
    const h = c.clientHeight;
    if (!w) return;
    const g = leinwand(c, w, h);
    for (let k = 0; k < 2; k++) {
      let m = 0;
      if (wiedergabe && messer[k]) {
        messer[k].getFloatTimeDomainData(puffer);
        for (const x of puffer) {
          m = Math.max(m, Math.abs(x));
        }
      }
      pegelHoch[k] = Math.max(m, pegelHoch[k] * .94);
      const q = v => klemme((20 * Math.log10(v + 1e-5) + 54) / 54, 0, 1) * w;
      const y = k * (h / 2) + 1;
      const H = h / 2 - 2;
      g.fillStyle = farbwerte.linie || '#888';
      g.globalAlpha = .6;
      g.fillRect(0, y, w, H);
      g.globalAlpha = 1;
      const v = g.createLinearGradient(0, 0, w, 0);
      v.addColorStop(0, '#14b8a6');
      v.addColorStop(.72, '#84cc16');
      v.addColorStop(.88, '#f59e0b');
      v.addColorStop(1, '#ef4444');
      g.fillStyle = v;
      g.fillRect(0, y, q(m), H);
      g.fillRect(q(pegelHoch[k]) - 1, y, 2, H);
    }
    for (const s of projekt?.spuren || []) {
      const e = kopfPegel.get(s.id);
      if (!e) continue;
      let v = 0;
      if (wiedergabe) {
        for (const c of s.clips) {
          if (spielkopf >= c.start && spielkopf < clipEnde(c)) {
            const w = wellen.get(dateiVon(s, c));
            const r = spielkopf - c.start;
            if (w && w !== 1) {
              const i = Math.floor((c.ab + r) * 100);
              const u = w.T[0];
              for (let k = 0; k < w.kan; k++) {
                v = Math.max(v, (u.a[(i * w.kan + k) * 3 + 1] || 0) / 127 * staerke(c, r) * 10 ** (s.laut / 20));
              }
            }
          }
        }
      }
      if (s.stumm || projekt.spuren.some(x => x.solo) && !s.solo) {
        v = 0;
      }
      e.style.width = klemme((20 * Math.log10(v + 1e-5) + 54) / 54, 0, 1) * 100 + '%';
    }
  }

  // ---- Video ----
  const videobild = $('sp-video');
  let seitenverhaeltnis = 16 / 9;
  let vorschau = new Map();
  let vorschauNr = 0;

  /** Videobild passend zum Zeiger zeigen */
  function bildlauf() {
    const v = projekt?.video;
    if (!v || videobild.readyState < 1) return;
    const c = v.clips.find(c => spielkopf >= c.start - .001 && spielkopf < clipEnde(c));
    videobild.style.visibility = c ? '' : 'hidden';
    if (!c) {
      if (!videobild.paused) {
        videobild.pause();
      }
      return;
    }
    const t = c.ab + spielkopf - c.start;
    if (wiedergabe?.seg.length) {
      if (videobild.playbackRate !== wiedergabe.tempo) {
        videobild.playbackRate = wiedergabe.tempo;
      }
      if (Math.abs(videobild.currentTime - t) > .18 && !videobild.seeking) {
        videobild.currentTime = t;
      }
      if (videobild.paused) {
        videobild.play().catch(() => {});
      }
    } else {
      if (!videobild.paused) {
        videobild.pause();
      }
      if (!videobild.seeking && Math.abs(videobild.currentTime - t) > .015) {
        videobild.currentTime = Math.min(t, v.dauer - .01);
      }
    }
  }
  videobild.onseeked = () => {
    if (!wiedergabe) {
      bildlauf();
    }
  };
  videobild.onloadedmetadata = () => {
    if (videobild.videoWidth) {
      seitenverhaeltnis = videobild.videoWidth / videobild.videoHeight;
    }
    bildlauf();
    neuZeichnen();
  };

  /** Neues oder entferntes Video anzeigen */
  function videoNeu() {
    const v = projekt?.video;
    const u = v ? `/api/spur/video/${projekt.id}/${v.datei}` : '';
    $('sp-videofeld').hidden = !v;
    if ((videobild.getAttribute('src') || '') === u) return;
    vorschau = new Map();
    const n = ++vorschauNr;
    if (!u) {
      videobild.removeAttribute('src');
      videobild.load();
      return;
    }
    videobild.src = u;
    vorschauBilder(u, v.dauer, n);
  }

  /** Kleine Bilder für die Videospur holen */
  async function vorschauBilder(u, dauer, n) {
    const v = document.createElement('video');
    v.muted = true;
    v.preload = 'auto';
    v.src = u;
    try {
      await new Promise((r, x) => {
        v.onloadeddata = r;
        v.onerror = x;
      });
      const k = Math.min(80, Math.max(6, Math.ceil(dauer / 3)));
      for (let i = 0; i < k && n === vorschauNr; i++) {
        const t = (i + .5) * dauer / k;
        await new Promise(r => {
          v.onseeked = r;
          v.currentTime = t;
          setTimeout(r, 3000);
        });
        const c = new OffscreenCanvas(Math.round(116 * v.videoWidth / v.videoHeight) || 206, 116);
        c.getContext('2d').drawImage(v, 0, 0, c.width, c.height);
        vorschau.set(t, c);
        if (i % 4 === 3 || i === k - 1) {
          neuZeichnen();
        }
      }
    } catch {}
    v.removeAttribute('src');
    v.load();
  }

  /** Vorschaubild, das am nächsten an t liegt */
  function naechstesVorschaubild(t) {
    let b = null;
    let m = 1e9;
    for (const [k, c] of vorschau) {
      if (Math.abs(k - t) < m) {
        m = Math.abs(k - t);
        b = c;
      }
    }
    return b;
  }

  // ---- Aufnehmen ----
  let laufendeAufnahme = null;
  let mikrofonprobe = null;

  /** Mikrofon öffnen, ohne dass Windows den Ton verändert */
  async function mikrofonOeffnen() {
    const id = localStorage.mikro;
    const o = { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 };
    let s;
    try {
      s = await navigator.mediaDevices.getUserMedia({ audio: id ? { ...o, deviceId: { exact: id } } : o }).catch(e => {
        if (!id) throw e;
        localStorage.removeItem('mikro');
        return navigator.mediaDevices.getUserMedia({ audio: o });
      });
    } catch {
      throw Error('Kein Zugriff auf das Mikrofon. Bitte in den Windows-Einstellungen unter „Datenschutz, Mikrofon“ Desktop-Apps den Zugriff erlauben.');
    }
    const c = audioStarten();
    if (!c.mit) {
      c.mit = c.audioWorklet.addModule(URL.createObjectURL(new Blob([`registerProcessor('mit2',class extends AudioWorkletProcessor{constructor(){super();this.b=[];this.n=0}process(e){const x=e[0][0];if(x){if(!this.n)this.t=currentTime;this.b.push(x.slice());this.n+=x.length;if(this.n>=1024){this.port.postMessage({t:this.t,b:this.b});this.b=[];this.n=0}}return true}})`], {
        type: 'text/javascript'
      })));
    }
    await c.mit;
    const q = c.createMediaStreamSource(s);
    const n = new AudioWorkletNode(c, 'mit2', { channelCount: 1, channelCountMode: 'explicit' });
    const still = c.createGain();
    still.gain.value = 0;
    q.connect(n);
    n.connect(still);
    still.connect(c.destination);
    return {
      s,
      n,
      spaet: (s.getAudioTracks()[0].getSettings().latency || .01) + (c.outputLatency || c.baseLatency || 0),
      zu() {
        n.port.onmessage = null;
        q.disconnect();
        n.disconnect();
        still.disconnect();
        s.getTracks().forEach(t => t.stop());
      }
    };
  }
  let pegelSpitze = 0;

  /** Mikrofonpegel anzeigen */
  function mikPegel(b) {
    let m = 0;
    for (const x of b) {
      for (const v of x) {
        m = Math.max(m, Math.abs(v));
      }
    }
    pegelSpitze = Math.max(m, pegelSpitze * .9);
    const e = $('sp-mikpegel');
    if (e) {
      e.firstElementChild.style.width = klemme((20 * Math.log10(pegelSpitze + 1e-5) + 54) / 54, 0, 1) * 100 + '%';
      e.nextElementSibling.textContent = m > .98
        ? 'Zu laut, geh etwas weg vom Mikrofon.'
        : pegelSpitze < .02
          ? 'Ich höre fast nichts.'
          : pegelSpitze < .08 ? 'Etwas leise, geh näher heran.' : 'Der Pegel passt.';
    }
    return m;
  }

  /** Mikrofon nur zum Prüfen öffnen */
  async function probeAn() {
    if (mikrofonprobe || laufendeAufnahme) return;
    try {
      mikrofonprobe = await mikrofonOeffnen();
      if ($('sp-feld').dataset.art !== 'aufnahme') {
        probeAus();
        return;
      }
      mikrofonprobe.n.port.onmessage = e => mikPegel(e.data.b);
      const L = (await navigator.mediaDevices.enumerateDevices()).filter(x => x.kind === 'audioinput' && x.deviceId !== 'communications');
      const w = $('sp-mik');
      if (w) {
        w.replaceChildren(...L.map(x => el('option', {
          value: x.deviceId === 'default' ? '' : x.deviceId,
          textContent: x.label || 'Mikrofon'
        })));
        w.value = localStorage.mikro || '';
        if (w.selectedIndex < 0) {
          w.selectedIndex = 0;
        }
      }
    } catch (e) {
      melde(e.message, true);
    }
  }

  /** Mikrofonprobe beenden */
  function probeAus() {
    mikrofonprobe?.zu();
    mikrofonprobe = null;
  }

  /** Auf eine neue Spur aufnehmen */
  async function aufnahmeStarten() {
    if (laufendeAufnahme) {
      aufnahmeEnde();
      return;
    }
    if (!projekt) return;
    anhalten();
    try {
      const m = mikrofonprobe || (await mikrofonOeffnen());
      mikrofonprobe = null;
      const alt = schnappschuss();
      const r = await api('/api/spur/aufnahme/' + projekt.id, {}).catch(e => {
        m.zu();
        throw e;
      });
      let s = aktiveSpur();
      if (!s || s.clips.some(c => clipEnde(c) > spielkopf + .01)) {
        s = projekt.spuren.find(x => !x.clips.length && !x.fest) || neueSpur('Aufnahme ' + (projekt.spuren.length + 1));
      }
      aktiveSpurId = s.id;
      bereich = null;
      auswahl.clear();
      const N = laufendeAufnahme = {
        m,
        alt,
        s: s.id,
        start: spielkopf,
        n: 0,
        W: [],
        sende: [],
        sn: 0,
        kette: Promise.resolve(),
        q: r.q,
        erst: null,
        horcht: null // bekommt jeden Tonblock, der Teleprompter hört damit zu
      };
      zeichneSpurkoepfe();
      zeichneSeitenfeld();
      knoepfe();
      neuZeichnen();
      const mitspielen = localStorage.mitspielen !== '0' && alleClips().length > 0;
      m.n.port.onmessage = e => {
        const { t, b } = e.data;
        mikPegel(b);
        N.horcht?.(b, HZ);
        if (mitspielen) {
          if (!wiedergabe?.seg.length) return;
          const p = hoerStelle(wiedergabe, t - m.spaet);
          const g = wiedergabe.seg[0];
          if (t - m.spaet < g.t) return;
          N.erst ??= p;
        } else {
          N.erst ??= N.start;
        }
        for (const x of b) {
          for (let i = 0; i < x.length; i += 128) {
            let lo = 1;
            let hi = -1;
            for (let j = i; j < i + 128 && j < x.length; j++) {
              if (x[j] < lo) {
                lo = x[j];
              }
              if (x[j] > hi) {
                hi = x[j];
              }
            }
            N.W.push(lo, hi);
          }
          const k = new Int16Array(x.length);
          for (let i = 0; i < x.length; i++) {
            k[i] = klemme(x[i], -1, 1) * 32767;
          }
          N.sende.push(k);
          N.sn += k.length;
          N.n += k.length;
        }
        if (N.sn >= HZ) {
          sendeAufnahmeteil(N);
        }
      };
      m.s.getTracks()[0].onended = () => {
        if (laufendeAufnahme === N) {
          melde('Das Mikrofon wurde getrennt. Das Bisherige ist gespeichert.', true);
          aufnahmeEnde();
        }
      };
      if (mitspielen) {
        await abspielen(spielkopf);
      }
      taktgeber();
      zeigeHinweis('Aufnahme läuft. Leertaste oder R beendet sie.');
    } catch (e) {
      melde(e.message, true);
      laufendeAufnahme = null;
      knoepfe();
    }
  }

  /** Neuesten Teil sofort speichern, damit bei einem Absturz fast nichts fehlt */
  function sendeAufnahmeteil(N) {
    const b = new Blob(N.sende);
    N.sende = [];
    N.sn = 0;
    N.kette = N.kette.then(() => api(`/api/spur/aufnahme/${projekt.id}/weiter`, b)).catch(e => {
      melde('Die Aufnahme lässt sich gerade nicht speichern: ' + e.message, true);
    });
  }

  /** Aufnahme beenden und als Clip einsetzen */
  async function aufnahmeEnde(verwerfen) {
    const N = laufendeAufnahme;
    let rauschenWeg = null;
    if (!N || N.zu) return;
    N.zu = true;
    N.m.zu();
    anhalten();
    if (N.sn) {
      sendeAufnahmeteil(N);
    }
    await N.kette;
    try {
      const r = await api(`/api/spur/aufnahme/${projekt.id}/ende`, {
        weg: !!verwerfen,
        name: 'Aufnahme ' + new Date().toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })
      });
      laufendeAufnahme = null;
      if (r.q) {
        projekt.quellen[r.q] = r.quelle;
        const c = clipAusQuelle(r, Math.max(0, N.erst ?? N.start));
        if ((N.erst ?? 0) < 0) {
          c.ab = -N.erst;
          c.lang -= c.ab;
        }
        spurMitId(N.s).clips.push(c);
        auswahl = new Set([c.id]);
        fertig(N.alt, 'Aufnahme');
        spielkopf = N.start;
        if (r.hinweise.length) {
          melde(r.hinweise.join(' '), true);
        } else {
          zeigeHinweis('Aufgenommen. Leertaste spielt sie ab, Strg+Z nimmt sie zurück.');
          rauschenWeg = r.quelle.dauer > 3 && N.s;
        }
      } else {
        Object.assign(projekt, JSON.parse(N.alt));
      }
    } catch (e) {
      laufendeAufnahme = null;
      melde(e.message, true);
    }
    nachAenderung();
    if ($('sp-feld').dataset.art === 'aufnahme') {
      probeAn();
    }
    if (rauschenWeg) {
      await entrauscheNeue(rauschenWeg);
    }
  }

  /** Nach der ersten Aufnahme einer Spur das Rauschen leiser machen. Wer am Klang schon etwas eingestellt hat, behält das */
  async function entrauscheNeue(id) {
    const s = spurMitId(id);
    if (!s || s.fx.an || s.fx.rausch) return;
    try {
      await sichern();
      const r = await api('/api/spur/vorschlag/' + projekt.id, { spur: id });
      const t = spurMitId(id);
      if (!t || t.fx.an || laufendeAufnahme || r.fx.rausch < 3) return;
      aendere('Rauschen leiser', () => {
        spurMitId(id).fx = { ...spurMitId(id).fx, an: true, rausch: r.fx.rausch };
      });
      zeigeHinweis('Aufgenommen, das Rauschen wird leiser gemacht. Ändern kannst du das links bei „Klang“.');
    } catch (e) {
      console.error(e);
    }
  }

  /** Laufende Aufnahme zeichnen */
  function maleAufnahme(g, r) {
    const N = laufendeAufnahme;
    const x = zuPixel(N.erst ?? N.start);
    const W = N.W;
    const n = W.length / 2;
    const p = HZ / 128 / massstab;
    const y = r.y + 2;
    const h = r.h - 4;
    const w = N.n / HZ * massstab;
    g.fillStyle = farbwerte.rot;
    g.globalAlpha = .14;
    g.beginPath();
    g.roundRect(x, y, Math.max(3, w), h, 6);
    g.fill();
    g.globalAlpha = .9;
    const m = y + h / 2;
    const H = h / 2 - 4;
    const a = Math.max(0, Math.floor(-x));
    for (let k = a; k < w && x + k < rolle.clientWidth; k++) {
      let lo = 1;
      let hi = -1;
      for (let i = Math.floor(k * p); i < Math.max(Math.floor(k * p) + 1, (k + 1) * p) && i < n; i++) {
        if (W[i * 2] < lo) {
          lo = W[i * 2];
        }
        if (W[i * 2 + 1] > hi) {
          hi = W[i * 2 + 1];
        }
      }
      if (hi >= lo) {
        g.fillRect(x + k, m - hi * H, 1, Math.max(1, (hi - lo) * H));
      }
    }
    g.globalAlpha = 1;
  }

  // ---- Spurköpfe ----
  const kopfPegel = new Map();

  /** Knopf mit Text und Aktion */
  const knopf = (t, f, o = {}) => el('button', { textContent: t, onclick: f, ...o });

  /** Umschaltknopf an oder aus */
  const setzeGedrueckt = (b, an) => {
    b.setAttribute('aria-pressed', !!an);
    return b;
  };

  /** Regler mit Name und Wert. Doppelklick setzt ihn zurück */
  function schieber(o) {
    let alt = null;
    const w = el('output', { textContent: o.zeig(o.wert) });
    const r = el('input', {
      type: 'range',
      min: o.von,
      max: o.bis,
      step: o.schritt,
      value: o.wert,
      title: o.titel || 'Doppelklick setzt zurück'
    });
    r.setAttribute('aria-label', o.name);
    r.oninput = () => {
      alt ??= schnappschuss();
      o.setze(+r.value);
      w.textContent = o.zeig(+r.value);
      neuZeichnen();
      if (o.gleich !== false) {
        speichere();
      }
    };
    r.onchange = () => {
      if (alt !== null) {
        const a = alt;
        alt = null;
        fertig(a, o.name);
      }
    };
    r.ondblclick = () => {
      alt ??= schnappschuss();
      r.value = o.null ?? 0;
      r.oninput();
      r.onchange();
    };
    return o.nur ? r : el('label', { className: 'sreg' }, el('span', { textContent: o.name }), w, r);
  }

  /** Spurköpfe links: Name, stumm, solo, Lautstärke */
  function zeichneSpurkoepfe() {
    kopfPegel.clear();
    const L = projekt.spuren.map(s => {
      const k = el('div', { className: 'sp-kopf' + (s.id === aktiveSpurId ? ' an' : '') });
      k.style.height = hoehe + 'px';
      k.style.setProperty('--f', SPURFARBEN[s.farbe]);
      const n = el('input', { type: 'text', value: s.name, maxLength: 40 });
      n.setAttribute('aria-label', 'Name der Spur');
      n.onchange = () => aendere('Umbenennen', () => {
        s.name = n.value.trim() || s.name;
      });
      n.onkeydown = e => {
        if (e.key === 'Enter') {
          n.blur();
        }
      };
      const p = el('i');
      const fx = setzeGedrueckt(knopf('Klang', () => {
        aktiveSpurId = s.id;
        zeichneSpurkoepfe();
        zeigeFeld('spur');
      }, { title: 'Stimme verbessern, Klang und Lautstärke dieser Spur', className: 'fx' }), s.fx.an);
      kopfPegel.set(s.id, p);
      k.append(el('div', { className: 'z1' }, n, knopf('⋯', e => spurMenue(e, s), {
        title: 'Mehr',
        className: 'still'
      })), el('div', { className: 'z2' }, setzeGedrueckt(knopf('M', () => aendere('Stumm', () => {
        s.stumm = !s.stumm;
      }), { title: 'Stumm: diese Spur nicht hören' }), s.stumm), setzeGedrueckt(knopf('S', () => aendere('Solo', () => {
        s.solo = !s.solo;
      }), { title: 'Solo: nur diese Spur hören' }), s.solo), fx, ...(s.fest
        ? [el('span', {
          className: 'schloss',
          textContent: 'fest',
          title: 'Diese Spur wird nicht mitgeschnitten'
        })]
        : []), ...(s.ducken
        ? [el('span', {
          className: 'schloss',
          textContent: 'leiser',
          title: 'Wird leiser, sobald jemand spricht'
        })]
        : [])));
      if (hoehe >= 76) {
        k.append(el('div', { className: 'z3' }, schieber({
          name: 'Lautstärke ' + s.name,
          nur: true,
          von: -36,
          bis: 12,
          schritt: .5,
          wert: s.laut,
          zeig: x => x,
          titel: 'Lautstärke. Doppelklick: 0 dB',
          setze: x => {
            spurMitId(s.id).laut = x;
            w.textContent = mitVorzeichen(x) + ' dB';
          }
        }), el('small')));
      }
      const w = k.querySelector('.z3 small');
      if (w) {
        w.textContent = mitVorzeichen(s.laut) + ' dB';
      }
      k.append(el('div', { className: 'sp-mini' }, p));
      k.onpointerdown = e => {
        if (aktiveSpurId !== s.id && !e.target.closest('button,input')) {
          aktiveSpurId = s.id;
          auswahl.clear();
          zeichneSpurkoepfe();
          zeichneSeitenfeld();
          neuZeichnen();
        }
      };
      k.oncontextmenu = e => spurMenue(e, s);
      return k;
    });
    const v = projekt.video
      ? [el('div', { className: 'sp-kopf bild', style: `height:${VIDEO_HOEHE}px` }, el('b', {
        textContent: 'Video'
      }), el('small', { textContent: projekt.video.name }), knopf('Entfernen', () => aendere('Video entfernen', () => {
        projekt.video = null;
      }), { className: 'still' }))]
      : [];
    $('sp-kopfinnen').replaceChildren(...v, ...L, el('div', { className: 'sp-dazu' }, knopf('+ Spur', () => aendere('Neue Spur', () => {
      aktiveSpurId = neueSpur().id;
    }))));
    videoNeu();
  }

  /** Menü einer Spur */
  function spurMenue(e, s) {
    const i = projekt.spuren.indexOf(s);
    aktiveSpurId = s.id;
    menueOeffnen(e, [
      ['Klang und Lautstärke', () => { zeichneSpurkoepfe(); zeigeFeld('spur'); }],
      [
        s.fest ? 'Wieder mitschneiden' : 'Nicht mitschneiden (z. B. Musik)',
        () => aendere('Spur festhalten', () => {
          s.fest = !s.fest;
        })
      ],
      ['Farbe wechseln', () => aendere('Farbe', () => { s.farbe = (s.farbe + 1) % 6; })],
      null,
      [
        'Nach oben',
        () => aendere('Spur verschieben', () => {
          projekt.spuren.splice(i, 1);
          projekt.spuren.splice(i - 1, 0, s);
        }),
        '',
        !i
      ],
      [
        'Nach unten',
        () => aendere('Spur verschieben', () => {
          projekt.spuren.splice(i, 1);
          projekt.spuren.splice(i + 1, 0, s);
        }),
        '',
        i === projekt.spuren.length - 1
      ],
      [
        'Alle Clips dieser Spur wählen',
        () => {
          auswahl = new Set(s.clips.map(c => c.id));
          bereich = null;
          zeichneSeitenfeld();
          knoepfe();
          neuZeichnen();
        }
      ],
      [
        'Lücken auf dieser Spur schließen',
        () => aendere('Lücken schließen', () => {
          let t = s.clips[0]?.start || 0;
          for (const c of s.clips) {
            c.start = Math.min(c.start, t);
            t = Math.max(t, clipEnde(c));
          }
        })
      ],
      [
        'Spur verdoppeln',
        () => aendere('Spur verdoppeln', () => {
          const n = neueSpur(s.name + ' 2', i + 1, {
            ...JSON.parse(JSON.stringify(s)),
            id: neueKennung('t'),
            name: s.name + ' 2'
          });
          n.clips.forEach(c => {
            return c.id = neueKennung('c');
          });
        })
      ],
      null,
      ['Spur löschen', () => aendere('Spur löschen', () => { projekt.spuren = projekt.spuren.filter(x => x !== s); })]
    ]);
  }

  // ---- Seitenfeld ----
  let offenesFeld = 'auswahl';

  /** Seitenfeld wechseln */
  function zeigeFeld(a) {
    if (offenesFeld === 'aufnahme' && a !== 'aufnahme') {
      probeAus();
    }
    if (a !== 'pausen' && pausen) {
      pausen = null;
      neuZeichnen();
    }
    offenesFeld = a;
    zeichneSeitenfeld(true);
  }

  /** Überschrift eines Seitenfelds */
  const titelzeile = (t, zu) => el('div', { className: 'ftitel' }, el('h3', { textContent: t }), ...(zu
    ? [knopf('✕', () => zeigeFeld('auswahl'), { className: 'still', title: 'Schließen' })]
    : []));

  /** Wert mit dB */
  const alsDezibel = x => mitVorzeichen(x) + ' dB';

  /** Taste darstellen */
  const taste = t => el('kbd', { textContent: t });

  /** Seitenfeld neu aufbauen */
  function zeichneSeitenfeld() {
    if (!projekt) return;
    const F = $('sp-feld');
    const K = [];
    F.dataset.art = offenesFeld;
    const G = gewaehlt();
    const s = aktiveSpur();
    if (offenesFeld === 'spur' && s) {
      K.push(...feldSpur(s));
    } else if (offenesFeld === 'pausen') {
      K.push(...feldPausen());
    } else if (offenesFeld === 'marken') {
      K.push(...feldMarken());
    } else if (offenesFeld === 'aufnahme') {
      K.push(...feldAufnahme());
    } else if (bereich) {
      K.push(...feldBereich());
    } else if (G.length) {
      K.push(...feldClip(G));
    } else {
      K.push(...feldNichts());
    }
    F.replaceChildren(...K);
  }

  /** Seitenfeld, wenn nichts gewählt ist */
  function feldNichts() {
    const T = [
      ['Klick', 'setzt den Zeiger'],
      ['Ziehen', 'markiert einen Bereich'],
      ['S', 'teilt am Zeiger'],
      ['Entf', 'löscht und schließt die Lücke'],
      ['Q / W', 'Anfang oder Ende bis zum Zeiger weg'],
      ['Leertaste', 'Abspielen und Anhalten'],
      ['Strg + Mausrad', 'Vergrößern'],
      ['Strg+Z', 'Rückgängig']
    ];
    return [
      titelzeile('So geht es'),
      el('p', {
        className: 'leise',
        textContent: 'Klick einen Clip an oder zieh in der Welle einen Bereich auf. Hier steht dann, was du damit machen kannst.'
      }),
      el('dl', { className: 'tasten' }, ...T.flatMap(([a, b]) => [
        el('dt', {}, taste(a)),
        el('dd', { textContent: b })
      ])),
      knopf('Alle Tasten zeigen', () => $('sp-tasten').showModal(), { className: 'still' })
    ];
  }

  /** Seitenfeld zum markierten Bereich */
  function feldBereich() {
    const g = (...L) => el('div', { className: 'knoepfe' }, ...L);
    return [
      titelzeile('Markierter Bereich'),
      el('p', { className: 'gross', textContent: komma(bereich.b - bereich.a, 2) + ' s' }),
      g(knopf('▶ Anhören', () => abspielen(bereich.a, bereich.b)), knopf('Löschen', () => loescheAuswahl(), {
        className: 'haupt'
      })),
      g(knopf('Nur das behalten', nurBereichBehalten), knopf('Piepton drüber', pieptonEinsetzen)),
      g(knopf('Leiser', () => bereichLaut(-3)), knopf('Lauter', () => bereichLaut(3))),
      g(knopf('Einblenden', () => bereichBlende('ein')), knopf('Ausblenden', () => bereichBlende('aus'))),
      g(knopf('Exportieren …', () => exportOeffnen(true)), knopf('Aufheben', () => {
        bereich = null;
        zeichneSeitenfeld();
        knoepfe();
        neuZeichnen();
      }, { className: 'still' })),
      el('p', {
        className: 'leise',
        textContent: schalter.alle && projekt.spuren.length > 1
          ? 'Gelöscht wird auf allen Spuren gleichzeitig, damit alles zusammenpasst. Feste Spuren bleiben.'
          : ''
      })
    ];
  }

  let wandlerOffen = false;
  let wandlerNr = 0;
  let wandlerKette = Promise.resolve();

  /** Seitenfeld zu gewählten Clips */
  function feldClip(G) {
    const c = G[0].c;
    const V = G.length > 1;
    const q = projekt.quellen[c.q];
    const je = f => {
      for (const x of G) {
        f(finde(x.c.id).c);
      }
    };
    const n = el('input', { type: 'text', value: c.name || q?.name || '', maxLength: 200 });
    n.setAttribute('aria-label', 'Name');
    n.onchange = () => aendere('Umbenennen', () => {
      finde(c.id).c.name = n.value;
    });
    let T_ = 1;
    let H_ = 0;
    const bl = Math.min(10, c.lang);
    return [
      titelzeile(V ? G.length + ' Clips' : 'Clip'),
      ...(V ? [] : [n]),
      el('p', {
        className: 'leise',
        textContent: V
          ? `Zusammen ${zeit(G.reduce((s, x) => s + x.c.lang, 0))}`
          : `${zeit(c.lang, 2)} lang · ${q?.kanaele === 2 ? 'Stereo' : 'Mono'}`
      }),
      schieber({
        name: 'Lautstärke',
        von: -30,
        bis: 18,
        schritt: .5,
        wert: c.laut,
        zeig: alsDezibel,
        setze: x => je(y => {
          return y.laut = x;
        })
      }),
      schieber({
        name: 'Einblenden',
        von: 0,
        bis: bl,
        schritt: .05,
        wert: Math.min(bl, c.ein),
        zeig: x => komma(x, 2) + ' s',
        setze: x => je(y => {
          return y.ein = Math.min(x, y.lang - y.aus);
        })
      }),
      schieber({
        name: 'Ausblenden',
        von: 0,
        bis: bl,
        schritt: .05,
        wert: Math.min(bl, c.aus),
        zeig: x => komma(x, 2) + ' s',
        setze: x => je(y => {
          return y.aus = Math.min(x, y.lang - y.ein);
        })
      }),
      el('div', { className: 'knoepfe' }, knopf(c.stumm ? 'Wieder hören' : 'Stumm schalten', () => aendere('Stumm', () => {
        const v = !c.stumm;
        je(y => {
          return y.stumm = v;
        });
      })), knopf('Verdoppeln', verdopple)),
      wandlerteil(G),
      ...(V
        ? []
        : [el('details', { className: 'mehr' }, el('summary', { textContent: 'Tempo, Tonhöhe, rückwärts' }), el('label', {
          className: 'sreg'
        }, el('span', { textContent: 'Tempo' }), el('output', { textContent: '1,00-fach' }), el('input', {
          type: 'range',
          min: .5,
          max: 2,
          step: .05,
          value: 1,
          oninput() {
            T_ = +this.value;
            this.previousElementSibling.textContent = komma(T_, 2) + '-fach';
          }
        })), el('label', { className: 'sreg' }, el('span', { textContent: 'Tonhöhe' }), el('output', {
          textContent: '0 Halbtöne'
        }), el('input', {
          type: 'range',
          min: -12,
          max: 12,
          step: 1,
          value: 0,
          oninput() {
            H_ = +this.value;
            this.previousElementSibling.textContent = mitVorzeichen(H_, 0) + ' Halbtöne';
          }
        })), el('div', { className: 'knoepfe' }, knopf('Anwenden', async e => {
          e.target.disabled = true;
          if (T_ !== 1) {
            await effekt(c.id, 'tempo', T_);
          }
          if (H_) {
            await effekt(c.id, 'hoehe', H_);
          }
          zeichneSeitenfeld();
        }, { className: 'haupt' }), knopf('Rückwärts', () => effekt(c.id, 'rueck', 1))))]),
      el('div', { className: 'knoepfe' }, knopf('Klang der ganzen Spur …', () => zeigeFeld('spur'), {
        className: 'still'
      }))
    ];
  }

  /** Aufklappfeld „Stimme verändern“. Gilt für alle Stücke derselben Aufnahme, damit eine Figur überall gleich klingt */
  function wandlerteil(G) {
    const D = el('details', { className: 'mehr', open: wandlerOffen }, el('summary', { textContent: 'Stimme verändern' }));
    const id = G[0].c.id;
    const Q = [...new Set(G.map(x => x.c.q))];
    const baue = async () => {
      if (!D.open || D.children.length > 1) return;
      const f = await wandlerfeld(projekt.quellen[Q[0]]?.wandel?.w, w => {
        const auftrag = ++wandlerNr;
        wandlerKette = wandlerKette.then(() => auftrag === wandlerNr && wandle(id, w));
      });
      D.append(f, el('p', { className: 'leise', textContent: 'Gilt für alle Stücke dieser Aufnahme. Betonung und Länge bleiben, das Original auch.' }));
    };
    D.ontoggle = () => {
      wandlerOffen = D.open;
      baue().catch(e => melde(e.message, true));
    };
    if (wandlerOffen) {
      baue().catch(e => melde(e.message, true));
    }
    return D;
  }

  /** Stimme der Aufnahme ändern, zu der dieser Clip gehört, und kurz vorspielen */
  async function wandle(id, w) {
    const x = finde(id);
    if (!x) return;
    const alt = x.c.q;
    zeigeHinweis('Die Stimme wird verändert …');
    anhalten();
    try {
      const r = await api('/api/spur/wandel/' + projekt.id, { q: alt, w });
      projekt.quellen[r.q] = r.quelle;
      aendere('Stimme verändern', () => {
        for (const s of projekt.spuren) {
          for (const c of s.clips) {
            if (c.q === alt) {
              c.q = r.q;
            }
          }
        }
      });
      zeichneSeitenfeld();
      zeigeHinweis(w ? 'Fertig. Leertaste spielt ab, Strg+Z nimmt es zurück.' : 'Wieder deine eigene Stimme.');
    } catch (e) {
      melde(e.message, true);
    }
  }

  /** Tempo, Tonhöhe oder rückwärts auf einen Clip anwenden */
  async function effekt(id, art, wert) {
    const x = finde(id);
    if (!x) return;
    const c = x.c;
    zeigeHinweis('Wird gerechnet …');
    try {
      const r = await api('/api/spur/effekt/' + projekt.id, { q: c.q, ab: c.ab, lang: c.lang, art, wert });
      projekt.quellen[r.q] = r.quelle;
      const y = finde(id);
      if (!y) return;
      aendere({ tempo: 'Tempo', hoehe: 'Tonhöhe', rueck: 'Rückwärts' }[art], () => {
        const dl = r.quelle.dauer - c.lang;
        const e = clipEnde(c);
        Object.assign(y.c, {
          q: r.q,
          ab: 0,
          lang: r.quelle.dauer,
          punkte: [],
          ein: Math.min(c.ein, r.quelle.dauer / 2),
          aus: Math.min(c.aus, r.quelle.dauer / 2)
        });
        if (Math.abs(dl) > .002) {
          for (const o of y.s.clips) {
            if (o !== y.c && o.start >= e - .002) {
              o.start = Math.max(0, o.start + dl);
            }
          }
        }
      });
      if (art === 'tempo' && projekt.video) {
        melde('Das Tempo gilt nur für den Ton. Das Bild läuft normal weiter.');
      }
    } catch (e) {
      melde(e.message, true);
    }
  }

  /** Seitenfeld „Klang der Spur“ */
  function feldSpur(s) {
    const f = s.fx;
    const x = (k, name, von, bis, sch, zeig, nul = 0) => schieber({
      name,
      von,
      bis,
      schritt: sch,
      wert: f[k] ?? nul,
      zeig,
      null: nul,
      gleich: false,
      setze: v => {
        const y = spurMitId(s.id).fx;
        y[k] = v;
        y.an = true;
      }
    });
    const b = el('p', { className: 'leise', textContent: s.bericht || '' });
    const auto = knopf('Stimme verbessern', async e => {
      e.target.disabled = true;
      b.textContent = 'Ich höre mir die Spur an …';
      try {
        await sichern();
        const r = await api('/api/spur/vorschlag/' + projekt.id, { spur: s.id });
        aendere('Stimme verbessern', () => {
          const y = spurMitId(s.id);
          y.fx = r.fx;
        });
        spurMitId(s.id).bericht = r.bericht.join(' ');
        zeichneSeitenfeld();
        planeStandabfrage(50);
      } catch (er) {
        melde(er.message, true);
        zeichneSeitenfeld();
      }
    }, {
      className: 'haupt breit',
      title: 'Misst die Aufnahme und stellt alles passend ein, nach festen Regeln und ohne KI'
    });
    auto.prepend(zeichen('zauber'));
    const an = el('input', { type: 'checkbox', checked: f.an });
    an.onchange = () => aendere(an.checked ? 'Klang an' : 'Klang aus', () => {
      spurMitId(s.id).fx.an = an.checked;
    });
    const la = el('select', {}, ...[
      ['', 'so lassen'],
      [-19, '−19 LUFS, ruhig'],
      [-16, '−16 LUFS, Podcast'],
      [-14, '−14 LUFS, YouTube']
    ].map(([v, t]) => el('option', { value: v, textContent: t })));
    la.value = f.laut ?? '';
    if (la.selectedIndex < 0) {
      la.value = '';
    }
    la.onchange = () => aendere('Lautheit', () => {
      const y = spurMitId(s.id).fx;
      y.laut = la.value === '' ? null : +la.value;
      y.an = true;
    });
    const fe = el('input', { type: 'checkbox', checked: s.fest });
    fe.onchange = () => aendere('Spur festhalten', () => {
      spurMitId(s.id).fest = fe.checked;
    });
    return [
      titelzeile('Spur: ' + s.name, true),
      auto,
      b,
      el('label', { className: 'haken' }, an, ' Klang bearbeiten (aus zum Vergleichen)'),
      x('rausch', 'Rauschen entfernen', 0, 30, 1, v => v ? v + ' dB' : 'aus'),
      x('zisch', 'Zischlaute zähmen', 0, 2, .1, v => v ? Math.round(v * 50) + ' %' : 'aus'),
      x('komp', 'Laut und leise angleichen', 1, 4, .1, v => v > 1 ? komma(v) + ' : 1' : 'aus', 1),
      x('atem', 'Atmer leiser', 0, 20, 1, v => v ? v + ' dB' : 'aus'),
      x('eq', 'Stimme ausgewogener', 0, 1, .05, v => v ? Math.round(v * 100) + ' %' : 'aus'),
      x('tief', 'Tiefen', -12, 12, .5, alsDezibel),
      x('mitte', 'Mitten', -12, 12, .5, alsDezibel),
      x('hoch', 'Höhen', -12, 12, .5, alsDezibel),
      el('label', { className: 'sreg' }, el('span', { textContent: 'Lautheit' }), el('span'), la),
      el('hr'),
      schieber({
        name: 'Links / rechts',
        von: -1,
        bis: 1,
        schritt: .05,
        wert: s.pan,
        zeig: v => v ? Math.round(Math.abs(v) * 100) + ' % ' + (v < 0 ? 'links' : 'rechts') : 'Mitte',
        setze: v => {
          spurMitId(s.id).pan = v;
        }
      }),
      schieber({
        name: 'Leiser, wenn jemand spricht',
        von: 0,
        bis: 30,
        schritt: 1,
        wert: s.ducken,
        zeig: v => v ? '−' + v + ' dB' : 'aus',
        setze: v => {
          spurMitId(s.id).ducken = v;
        }
      }),
      el('label', { className: 'haken' }, fe, ' Nicht mitschneiden (z. B. Musik)')
    ];
  }

  /** Seitenfeld „Pausen kürzen“ */
  function feldPausen() {
    const p = pausen ??= { ab: .8, auf: .4, fein: 0, liste: null, spart: 0, alle: true };
    if (!p.liste && !p.laeuft) {
      pausenNeu();
    }
    const zahl = (k, name, von, bis, sch, zeig) => {
      const w = el('output', { textContent: zeig(p[k]) });
      const r = el('input', { type: 'range', min: von, max: bis, step: sch, value: p[k] });
      r.oninput = () => {
        p[k] = +r.value;
        w.textContent = zeig(p[k]);
        pausenNeu(true);
      };
      return el('label', { className: 'sreg' }, el('span', { textContent: name }), w, r);
    };
    const los_ = knopf('Kürzen', () => {
      const L = p.liste;
      if (!L?.length) return;
      const R = p.nur ? [p.nur] : L;
      aendere(`${L.length} Pausen kürzen`, () => bereicheEntfernen(R, true, projekt.spuren.filter(s => !s.fest), !!projekt.video));
      melde(`${L.length === 1 ? 'Eine Pause' : L.length + ' Pausen'} gekürzt. Strg+Z nimmt es zurück.`);
    }, { className: 'haupt breit', id: 'sp-kuerzen', disabled: !p.liste?.length });
    return [
      titelzeile('Pausen kürzen', true),
      el('p', {
        className: 'leise',
        textContent: 'Lange Sprechpausen sind orange markiert. Gesucht wird dort, wo auf allen Sprechspuren Ruhe ist.'
      }),
      zahl('ab', 'Pausen ab', .2, 5, .1, x => komma(x) + ' s'),
      zahl('auf', 'Übrig lassen', 0, 2, .05, x => komma(x, 2) + ' s'),
      zahl('fein', 'Empfindlichkeit', -1, 1, .1, x => x ? mitVorzeichen(x) : 'normal'),
      el('p', { id: 'sp-pinfo', className: 'gross klein', textContent: pausenText() }),
      los_,
      el('div', { className: 'knoepfe' }, knopf('‹ vorige', () => springeZuPause(-1)), knopf('nächste ›', () => springeZuPause(1)))
    ];
  }

  /** Ergebnis der Pausensuche in Worten */
  const pausenText = () => {
    const p = pausen;
    return !p.liste
      ? 'Ich suche …'
      : p.fehler || (p.liste.length
        ? `${p.liste.length} ${p.liste.length === 1 ? 'Pause' : 'Pausen'}, das spart ${zeit(p.spart)}`
        : 'Keine so langen Pausen gefunden.');
  };
  let pausenUhr = 0;

  /** Pausen neu suchen */
  function pausenNeu() {
    const p = pausen;
    p.laeuft = true;
    clearTimeout(pausenUhr);
    pausenUhr = setTimeout(async () => {
      try {
        await sichern();
        const r = await api('/api/spur/stille/' + projekt.id, p);
        if (pausen !== p) return;
        p.liste = r.pausen;
        p.spart = r.spart;
        p.fehler = '';
      } catch (e) {
        p.liste = [];
        p.fehler = e.message;
      }
      p.laeuft = false;
      const i = $('sp-pinfo');
      if (i) {
        i.textContent = pausenText();
        $('sp-kuerzen').disabled = !p.liste.length;
      }
      neuZeichnen();
    }, 160);
  }

  /** Zur nächsten oder vorigen Pause */
  function springeZuPause(r) {
    const L = pausen?.liste || [];
    const x = r > 0 ? L.find(p => p[0] > spielkopf + .6) : [...L].reverse().find(p => p[0] < spielkopf + .4);
    if (!x) return;
    setzeSpielkopf(Math.max(0, x[0] - .5));
    scrolleZu(spielkopf);
  }

  /** Zeit t ins Bild holen */
  const scrolleZu = t => {
    const x = zuPixel(t);
    const W = rolle.clientWidth;
    if (x < 20 || x > W - 20) {
      rolle.scrollLeft = t * massstab - W * .3;
    }
  };

  /** Seitenfeld mit den Marken */
  function feldMarken() {
    const L = projekt.marken.map(m => {
      const n = el('input', { type: 'text', value: m.name, maxLength: 80 });
      n.setAttribute('aria-label', 'Name der Marke');
      n.onchange = () => aendere('Marke umbenennen', () => {
        projekt.marken.find(x => x.id === m.id).name = n.value;
      });
      return el('div', { className: 'mzeile' }, knopf(zeit(m.t, 0), () => {
        setzeSpielkopf(m.t);
        scrolleZu(m.t);
      }, { title: 'Dorthin springen' }), n, knopf('✕', () => aendere('Marke löschen', () => {
        projekt.marken = projekt.marken.filter(x => x.id !== m.id);
      }), { className: 'still', title: 'Löschen' }));
    });
    return [
      titelzeile('Marken und Kapitel', true),
      ...(L.length
        ? L
        : [el('p', {
          className: 'leise',
          textContent: 'Setz mit M Marken an wichtigen Stellen. Du kannst sie als Kapitel für YouTube oder deinen Podcast kopieren.'
        })]),
      el('div', { className: 'knoepfe' }, knopf('Marke am Zeiger', () => setzeMarke()), knopf('Als Kapitel kopieren', async () => {
        const T_ = [...(projekt.marken[0]?.t > 0.5 ? [{ t: 0, name: 'Start' }] : []), ...projekt.marken].map(m => {
          const t = zeit(m.t, 0);
          return (t.length < 5 ? '0' + t : t) + ' ' + m.name;
        }).join('\n');
        try {
          await navigator.clipboard.writeText(T_);
        } catch {
          const a = el('textarea', { value: T_ });
          document.body.append(a);
          a.select();
          document.execCommand('copy');
          a.remove();
        }
        melde('Kapitel kopiert, zum Beispiel für die Videobeschreibung.');
      }, { disabled: !projekt.marken.length }))
    ];
  }

  /** Teleprompter mit dem Text dieses Projekts öffnen */
  function teleprompter() {
    anhalten();
    Teleprompter.oeffne({
      text: projekt.skript || '',
      merkeText: t => aendere('Text für den Teleprompter', () => {
        projekt.skript = t;
      }),
      start: aufnahmeStarten,
      ende: () => aufnahmeEnde(),
      nimmt: () => !!laufendeAufnahme,
      pegel: () => pegelSpitze,
      horche: f => {
        if (laufendeAufnahme) {
          laufendeAufnahme.horcht = f;
        }
      }
    });
  }

  /** Seitenfeld für die Aufnahme */
  function feldAufnahme() {
    const w = el('select', { id: 'sp-mik' });
    w.setAttribute('aria-label', 'Mikrofon');
    w.onchange = () => {
      localStorage.mikro = w.value;
      if (!w.value) {
        localStorage.removeItem('mikro');
      }
      probeAus();
      probeAn();
    };
    const m = el('input', { type: 'checkbox', checked: localStorage.mitspielen !== '0' });
    m.onchange = () => {
      return localStorage.mitspielen = m.checked ? '1' : '0';
    };
    if (!laufendeAufnahme) {
      setTimeout(probeAn);
    }
    const b = knopf(laufendeAufnahme ? '■ Aufnahme beenden' : '● Aufnahme starten', aufnahmeStarten, {
      className: 'nimmt breit'
    });
    return [
      titelzeile('Aufnehmen', !laufendeAufnahme),
      ...(laufendeAufnahme ? [] : [el('label', { textContent: 'Mikrofon' }), w]),
      el('div', { className: 'pegel lang', id: 'sp-mikpegel' }, el('i')),
      el('p', { className: 'leise', textContent: 'Sprich zur Probe etwas.' }),
      b,
      ...(laufendeAufnahme
        ? [knopf('Verwerfen', () => aufnahmeEnde(true), { className: 'still' })]
        : [
          knopf('Mit Teleprompter …', teleprompter, {
            className: 'breit',
            title: 'Dein Text läuft beim Aufnehmen groß durchs Bild'
          }),
          el('label', { className: 'haken' }, m, ' Andere Spuren dabei abspielen'),
          el('p', {
            className: 'leise',
            textContent: 'Mit Kopfhörern landet das Abgespielte nicht im Mikrofon. Die Aufnahme beginnt am Zeiger, auf der gewählten Spur oder auf einer neuen, wenn dort schon etwas liegt.'
          })
        ])
    ];
  }

  // ---- Knöpfe ----
  /** Knöpfe passend sperren und beschriften */
  function knoepfe() {
    if (!projekt) return;
    $('sp-undo').disabled = !verlaufZurueck.length;
    $('sp-undo').title = verlaufZurueck.length
      ? `Rückgängig: ${verlaufZurueck.at(-1).text} (Strg+Z)`
      : 'Rückgängig (Strg+Z)';
    $('sp-redo').disabled = !verlaufVor.length;
    const b = $('sp-spiel');
    b.textContent = wiedergabe || laufendeAufnahme ? '❚❚' : '▶';
    b.title = wiedergabe ? 'Anhalten (Leertaste)' : 'Abspielen (Leertaste)';
    b.setAttribute('aria-label', wiedergabe ? 'Anhalten' : 'Abspielen');
    const r = $('sp-rec');
    r.classList.toggle('laeuft', !!laufendeAufnahme);
    r.title = laufendeAufnahme ? 'Aufnahme beenden (R)' : 'Aufnehmen (R)';
    $('sp-behalten').disabled = !bereich;
    $('sp-weg').disabled = !bereich && !auswahl.size;
    setzeGedrueckt($('sp-loop'), loop);
    for (const k of ['ripple', 'alle', 'raster', 'kurve', 'spektrum']) {
      setzeGedrueckt($('sp-' + k), schalter[k]);
    }
    const leer = !alleClips().length;
    $('sp-export').disabled = leer && !projekt.video;
    $('sp-pausen').disabled = $('sp-besser').disabled = leer;
  }
  const AKTIONEN = {
    undo: rueckgaengig,
    redo: wiederholen,
    schere: teileAmZeiger,
    weg: () => loescheAuswahl(),
    behalten: nurBereichBehalten,
    pausen: () => zeigeFeld(offenesFeld === 'pausen' ? 'auswahl' : 'pausen'),
    besser: () => {
      const s = aktiveSpur();
      if (!s?.clips.length || s.fest) {
        aktiveSpurId = projekt.spuren.find(s => s.clips.length && !s.fest)?.id || aktiveSpurId;
      }
      zeichneSpurkoepfe();
      zeigeFeld('spur');
    },
    marke: () => setzeMarke(),
    spiel: umschalten,
    anfang: () => {
      setzeSpielkopf(0);
      rolle.scrollLeft = 0;
    },
    rec: () => {
      if (laufendeAufnahme) {
        aufnahmeEnde();
      } else if (offenesFeld === 'aufnahme') {
        aufnahmeStarten();
      } else {
        zeigeFeld('aufnahme');
      }
    },
    loop: () => {
      loop = !loop;
      knoepfe();
      neuZeichnen();
      if (wiedergabe) {
        umplanen();
      }
    },
    dazu: () => dateienWaehlen(),
    export: () => exportOeffnen(),
    passend: () => passend(),
    plus: () => zoome(massstab * 1.5),
    minus: () => zoome(massstab / 1.5),
    hilfe: () => $('sp-tasten').showModal(),
    leerdatei: () => dateienWaehlen(),
    leerrec: () => zeigeFeld('aufnahme')
  };
  for (const [k, f] of Object.entries(AKTIONEN)) {
    $('sp-' + k).onclick = e => {
      f();
      if (e.detail) {
        e.currentTarget.blur();
      }
    };
  }
  const SCHALTER_TEXTE = {
    ripple: ['Lücken werden beim Löschen geschlossen.', 'Beim Löschen bleiben Lücken stehen.'],
    alle: [
      'Schnitte gelten für alle Spuren zusammen, außer für feste.',
      'Schnitte gelten nur für die gewählte Spur.'
    ],
    raster: ['Clips rasten an Kanten, Marken und am Zeiger ein.', 'Clips rasten nicht mehr ein.'],
    kurve: ['Klick in die Welle setzt Punkte, mit denen du lauter und leiser machst.', ''],
    spektrum: ['Farben zeigen, welche Tonhöhen wie laut sind.', '']
  };
  for (const k in schalter) {
    $('sp-' + k).onclick = e => {
      schalter[k] = !schalter[k];
      knoepfe();
      neuZeichnen();
      zeichneSeitenfeld();
      zeigeHinweis(SCHALTER_TEXTE[k][schalter[k] ? 0 : 1]);
      if (e.detail) {
        e.currentTarget.blur();
      }
    };
  }
  $('sp-zoom').oninput = () => zoome(Math.exp(+$('sp-zoom').value), klemme(zuPixel(spielkopf), 0, rolle.clientWidth));
  $('sp-tempo').onchange = () => {
    tempo = +$('sp-tempo').value;
    if (wiedergabe) {
      umplanen();
    }
    $('sp-tempo').blur();
  };
  $('sp-name').onchange = () => aendere('Umbenennen', () => {
    projekt.name = $('sp-name').value.trim() || projekt.name;
    $('sp-name').value = projekt.name;
  });
  $('sp-name').onkeydown = e => {
    if (e.key === 'Enter') {
      $('sp-name').blur();
    }
  };
  {
    let alt = null;
    const m = $('sp-master');
    m.oninput = () => {
      alt ??= schnappschuss();
      projekt.master.laut = +m.value;
      $('sp-masterw').textContent = alsDezibel(+m.value);
      speichere();
    };
    m.onchange = () => {
      const a = alt;
      alt = null;
      if (a) {
        fertig(a, 'Gesamtlautstärke');
      }
      m.blur();
    };
    m.ondblclick = () => {
      alt ??= schnappschuss();
      m.value = 0;
      m.oninput();
      m.onchange();
    };
  }
  $('sp-heim').onclick = () => zurueck();
  $('sp-tastenzu').onclick = () => $('sp-tasten').close();

  // ---- Öffnen, Dateien ----
  /** Projekt öffnen */
  async function oeffne(id, neu) {
    anhalten();
    halt();
    if (satzprojekt) {
      satzprojekt = null;
    }
    const x = await api('/api/spur/bau/' + id);
    projekt = x;
    verlaufZurueck = [];
    verlaufVor = [];
    auswahl.clear();
    bereich = null;
    spielkopf = 0;
    pausen = null;
    offenesFeld = 'auswahl';
    dateien = {};
    stand = { nr: -1 };
    schalter.spektrum = schalter.kurve = false;
    loop = false;
    tempo = 1;
    $('sp-tempo').value = '1';
    for (const m of [wellen, feineWellen, spektrumBilder]) {
      m.clear();
    }
    aktiveSpurId = projekt.spuren[0]?.id || null;
    hoehe = klemme(+localStorage.hoehe || (projekt.spuren.length > 4 ? 84 : 112), 56, 260);
    location.hash = id;
    document.body.classList.add('editor');
    for (const i of ['start', 'arbeit', 'klonen']) {
      $(i).hidden = true;
    }
    $('spuren').hidden = false;
    $('sp-name').value = projekt.name;
    $('sp-master').value = projekt.master.laut;
    $('sp-masterw').textContent = alsDezibel(projekt.master.laut);
    $('sp-gesp').textContent = '✓ Gespeichert';
    $('sp-tipp').textContent = '';
    zeichneSpurkoepfe();
    zeichneSeitenfeld();
    knoepfe();
    passend();
    pegel();
    planeStandabfrage(0);
  }

  /** Projekt speichern und schließen */
  async function schliesse() {
    if (!projekt) return;
    if (laufendeAufnahme) {
      await aufnahmeEnde();
    }
    anhalten();
    probeAus();
    await sichern();
    menueSchliessen();
    projekt = null;
    vorschauNr++;
    videobild.removeAttribute('src');
    videobild.load();
    clearTimeout(abfrageUhr);
    $('spuren').hidden = true;
    document.body.classList.remove('editor');
    if (audio) {
      audio.suspend();
    }
  }

  /** Leeres Projekt anlegen und öffnen */
  const neu = async (art, name) => {
    const x = await api('/api/spur/neu', { art, name });
    await oeffne(x.id);
    return x;
  };
  let dateienWerdenGelesen = false;

  /** Dateien einlesen. ort: {t, s} bei Ablage mit der Maus */
  async function dateienDazu(L, ort) {
    if (dateienWerdenGelesen) {
      melde('Bitte kurz warten, es wird noch eine Datei gelesen.');
      return;
    }
    if (!L.length) return;
    dateienWerdenGelesen = true;
    const fr = !projekt;
    const leer = !projekt || !alleClips().length;
    try {
      if (fr) {
        melde('Die Datei wird geladen …');
        await neu('datei', L[0].split(/[\\/]/).pop().replace(/\.[^.]+$/, ''));
      }
      const alt = schnappschuss();
      const H = [];
      let t = ort?.t ?? (leer ? 0 : spielkopf);
      let n = 0;
      for (const f of L) {
        melde(L.length > 1 ? `Datei ${++n} von ${L.length} wird geladen …` : 'Die Datei wird geladen …');
        let r;
        try {
          r = await api('/api/spur/einlesen/' + projekt.id, { pfad: f });
        } catch (e) {
          H.push(e.message);
          continue;
        }
        if (r.hinweis) {
          H.push(r.hinweis);
        }
        if (r.video) {
          if (!leer || t > 0) {
            r.video.clips[0].start = t;
          }
          projekt.video = r.video;
        }
        if (!r.q) continue;
        projekt.quellen[r.q] = r.quelle;
        const frei = s => s && !s.clips.some(c => c.start < t + r.quelle.dauer && clipEnde(c) > t);
        let s = ort?.s && frei(spurMitId(ort.s))
          ? spurMitId(ort.s)
          : !ort && aktiveSpur() && !aktiveSpur().clips.length
            ? aktiveSpur()
            : projekt.spuren.find(s => !s.clips.length);
        s ??= neueSpur(r.quelle.name.slice(0, 40));
        const c = clipAusQuelle(r, t);
        s.clips.push(c);
        auswahl = new Set([c.id]);
        aktiveSpurId = s.id;
      }
      $('meldung').hidden = true;
      fertig(alt, L.length > 1 ? 'Dateien einfügen' : 'Datei einfügen');
      if (fr) {
        verlaufZurueck = [];
      }
      if (leer) {
        passend();
      }
      knoepfe();
      if (fr && !alleClips().length && !projekt.video) {
        const id = projekt.id;
        await schliesse();
        await api('/api/projekt/papierkorb/' + id, {}).catch(() => {});
        await zurueck();
      } else if (!H.length) {
        zeigeHinweis('Drück die Leertaste zum Anhören. S teilt am Zeiger, Entf löscht.');
      }
      if (H.length) {
        melde(H.join(' '), true);
      }
    } catch (e) {
      melde(e.message, true);
    } finally {
      dateienWerdenGelesen = false;
    }
  }

  /** Dateien über das Windows-Fenster wählen */
  async function dateienWaehlen() {
    try {
      const { pfade } = await api('/api/spur/dateien', {});
      await dateienDazu(pfade);
    } catch (e) {
      melde(e.message, true);
    }
  }
  let abwurfOrt = null;
  addEventListener('drop', e => {
    abwurfOrt = projekt && e.target === bild
      ? (w => w.zone === 'aussen' ? null : { t: w.zone === 'lineal' ? 0 : einrasten(w.t)[0], s: w.s?.id })(trefferUnterMaus(e))
      : null;
  }, true);

  /** Dateien wurden ins Fenster gezogen */
  const abgelegt = L => {
    const o = projekt && alleClips().length ? abwurfOrt : null;
    abwurfOrt = null;
    return dateienDazu(L, o);
  };

  /** Kopie eines Satz-Projekts als Mehrspur-Projekt öffnen */
  async function ausSatzprojekt() {
    const id = satzprojekt.id;
    try {
      await auftragskette;
      const x = await api('/api/spur/aus/' + id, {});
      await oeffne(x.id);
      melde('Übernommen. Das Satz-Projekt bleibt unverändert erhalten.');
    } catch (e) {
      melde(e.message, true);
    }
  }

  // ---- Export ----
  let exportFormat = 'mp3';
  const EXPORTFORMATE = {
    mp3: ['MP3', 'Für Podcast und Verschicken'],
    wav: ['WAV', 'Beste Qualität, große Datei'],
    m4a: ['M4A', 'Klein, für Apple und Handy'],
    flac: ['FLAC', 'Verlustfrei, kleiner als WAV'],
    ogg: ['OGG', 'Offenes Format'],
    mp4: ['Video', 'MP4 mit Bild und Ton']
  };

  /** Exportfenster öffnen */
  function exportOeffnen(nurBereich) {
    if (!projekt) return;
    anhalten();
    if (projekt.video && !nurBereich) {
      exportFormat = 'mp4';
    } else if (exportFormat === 'mp4') {
      exportFormat = 'mp3';
    }
    $('x-bereich').value = nurBereich && bereich ? 'b' : 'g';
    $('x-bereich').options[1].disabled = !bereich;
    $('x-titel').value = projekt.name;
    exportZeigen();
    $('x-status').textContent = '';
    $('x-zeigen').hidden = true;
    $('sp-exp').showModal();
  }

  /** Exportfenster zum gewählten Format */
  function exportZeigen() {
    $('x-formate').replaceChildren(...Object.entries(EXPORTFORMATE).filter(([k]) => k !== 'mp4' || projekt.video).map(([k, [a, b]]) => setzeGedrueckt(el('button', {
      onclick: () => {
        exportFormat = k;
        exportZeigen();
      }
    }, el('b', { textContent: a }), el('small', { textContent: b })), exportFormat === k)));
    $('x-ratez').hidden = exportFormat !== 'mp3';
    $('x-bereichz').hidden = $('x-einzelnz').hidden = exportFormat === 'mp4';
  }
  $('x-los').onclick = async () => {
    try {
      await sichern();
      const g = $('x-bereich').value === 'b' && bereich;
      const r = await api('/api/spur/export/' + projekt.id, {
        format: exportFormat,
        rate: +$('x-rate').value,
        laut: $('x-laut').value === '' ? null : +$('x-laut').value,
        titel: $('x-titel').value,
        person: $('x-person').value,
        einzeln: $('x-einzeln').checked && exportFormat !== 'mp4',
        ...(g && exportFormat !== 'mp4' ? { von: bereich.a, bis: bereich.b } : {})
      });
      localStorage.person = $('x-person').value;
      if (r.ziel) {
        $('x-zeigen').hidden = true;
        $('x-status').textContent = 'Es geht los …';
        $('x-los').disabled = true;
        planeStandabfrage(150);
      }
    } catch (e) {
      $('x-status').textContent = e.message;
    }
  };
  $('x-person').value = localStorage.person || '';
  $('x-zu').onclick = () => $('sp-exp').close();
  $('x-stopp').onclick = () => api('/api/spur/export/' + projekt.id + '/anhalten', {});
  $('x-zeigen').onclick = () => api('/api/spur/zeigen', {});
  $('x-messen').onclick = async e => {
    e.target.disabled = true;
    try {
      await sichern();
      const m = await api('/api/spur/messung/' + projekt.id);
      $('x-status').textContent = `Jetzt: ${komma(m.lautheit)} LUFS, lauteste Stelle ${komma(m.spitze)} dB.`;
    } catch (x) {
      $('x-status').textContent = x.message;
    } finally {
      e.target.disabled = false;
    }
  };

  /** Fortschritt des Exports zeigen */
  function exportStand(x, alt) {
    const l = x.laeuft && x.projekt === projekt.id;
    $('x-balken').hidden = $('x-stopp').hidden = !l;
    $('x-balken').value = x.anteil;
    $('x-los').disabled = x.laeuft;
    if (l) {
      $('x-status').textContent = x.text + ' …';
    } else if (alt != null && x.nr > alt && x.projekt === projekt.id) {
      $('x-status').textContent = x.fehler || (x.datei ? 'Fertig: ' + x.datei : 'Abgebrochen.');
      $('x-zeigen').hidden = !x.datei;
      if (!$('sp-exp').open) {
        melde($('x-status').textContent, !!x.fehler);
      }
    }
  }

  // ---- Tasten ----
  addEventListener('keydown', e => {
    if (!projekt || document.querySelector('dialog[open]')) return;
    const a = document.activeElement;
    const s = e.ctrlKey || e.metaKey;
    const k = e.key.toLowerCase();
    if (a.matches('textarea,input[type=text],input[type=number]')) return;
    if (a.matches('select') && !s && k !== 'escape') return;
    if (a.matches('input[type=range]') && k.startsWith('arrow')) return;
    const kante = r => {
      const K = [...new Set([
        0,
        ...alleClips().flatMap(c => [c.start, clipEnde(c)]),
        ...projekt.marken.map(m => m.t)
      ])].sort((a, b) => a - b);
      setzeSpielkopf((r > 0
        ? K.find(x => x > spielkopf + .005)
        : [...K].reverse().find(x => x < spielkopf - .005)) ?? spielkopf);
      scrolleZu(spielkopf);
    };
    const rueck = t => () => {
      setzeSpielkopf(spielkopf + t);
      scrolleZu(spielkopf);
    };
    const F = s
      ? {
        z: e.shiftKey ? wiederholen : rueckgaengig,
        y: wiederholen,
        c: () => kopiere(),
        x: () => kopiere(true),
        v: einfuegen,
        d: verdopple,
        t: nurBereichBehalten,
        e: () => exportOeffnen(),
        a: () => {
          auswahl = new Set(alleClips().map(c => c.id));
          bereich = null;
          zeichneSeitenfeld();
          knoepfe();
          neuZeichnen();
        },
        arrowleft: () => kante(-1),
        arrowright: () => kante(1),
        '+': () => zoome(massstab * 1.5),
        '-': () => zoome(massstab / 1.5),
        s: () => sichern()
      }[k]
      : e.altKey
        ? null
        : {
          ' ': a.matches('button,summary,input[type=checkbox]') && a.matches(':focus-visible')
            ? null
            : umschalten,
          s: teileAmZeiger,
          delete: () => loescheAuswahl(e.shiftKey),
          backspace: () => loescheAuswahl(e.shiftKey),
          q: () => kuerzeBisZeiger(true),
          w: () => kuerzeBisZeiger(false),
          m: () => setzeMarke(),
          r: () => laufendeAufnahme ? aufnahmeEnde() : aufnahmeStarten(),
          l: AKTIONEN.loop,
          f: passend,
          k: () => $('sp-kurve').click(),
          home: AKTIONEN.anfang,
          end: () => {
            setzeSpielkopf(projektEnde());
            scrolleZu(spielkopf);
          },
          arrowleft: rueck(e.shiftKey ? -1 : -.1),
          arrowright: rueck(e.shiftKey ? 1 : .1),
          arrowup: () => spurWechsel(-1),
          arrowdown: () => spurWechsel(1),
          '+': () => zoome(massstab * 1.5),
          '-': () => zoome(massstab / 1.5),
          escape: () => {
            if (!$('sp-menue').hidden) {
              menueSchliessen();
            } else if (offenesFeld !== 'auswahl') {
              zeigeFeld('auswahl');
            } else {
              bereich = null;
              auswahl.clear();
              zeichneSeitenfeld();
              knoepfe();
              neuZeichnen();
            }
          },
          f1: AKTIONEN.hilfe,
          '?': AKTIONEN.hilfe
        }[k];
    if (F) {
      e.preventDefault();
      F();
    }
  });

  /** Spur darüber oder darunter wählen */
  function spurWechsel(r) {
    const i = klemme(projekt.spuren.indexOf(aktiveSpur()) + r, 0, projekt.spuren.length - 1);
    aktiveSpurId = projekt.spuren[i]?.id;
    zeichneSpurkoepfe();
    zeichneSeitenfeld();
    neuZeichnen();
  }
  $('k-spuren').onclick = ausSatzprojekt;
  return {
    oeffne,
    schliesse,
    neu,
    abgelegt,
    waehle: dateienWaehlen,
    dateienDazu,
    male: neuZeichnen,
    get offen() {
      return !!projekt;
    },
    t: {
      get d() {
        return projekt;
      },
      get pos() {
        return spielkopf;
      },
      get spielt() {
        return wiedergabe;
      },
      get nimmt() {
        return laufendeAufnahme;
      },
      get ber() {
        return bereich;
      },
      set ber(x) {
        bereich = x;
        zeichneSeitenfeld();
        knoepfe();
        neuZeichnen();
      },
      get wahl() {
        return auswahl;
      },
      get pausen() {
        return pausen;
      },
      get stand() {
        return stand;
      },
      get liest() {
        return dateienWerdenGelesen;
      },
      get AC() {
        return audio;
      },
      get vorschau() {
        return vorschau;
      },
      O: schalter,
      setze: setzeSpielkopf,
      schneide: teileAmZeiger,
      loesche: loescheAuswahl,
      sichern,
      spiele: abspielen,
      stoppe: anhalten,
      zeigeFeld,
      aufnahme: aufnahmeStarten,
      aufnahmeEnde,
      effekt,
      passend,
      zoome,
      X: zuPixel,
      zeilen: zeilenLage,
      ende: projektEnde,
      undo: rueckgaengig,
      redo: wiederholen,
      einfuegen,
      kopiere,
      doppelt: verdopple,
      behalte: nurBereichBehalten,
      marke: setzeMarke,
      bisZeiger: kuerzeBisZeiger,
      aendere,
      piep: pieptonEinsetzen,
      bereichLaut,
      wahl_: x => {
        auswahl = new Set(x);
        bereich = null;
        zeichneSeitenfeld();
        knoepfe();
        neuZeichnen();
      }
    }
  };
})();

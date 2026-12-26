// Klangschere, Copyright © 2026 herraleco
// SPDX-License-Identifier: GPL-3.0-or-later

// Teleprompter: Der Text läuft beim Sprechen groß durchs Bild. Wird von „Text einsprechen“, „Lehrvideo vertonen“ und dem
// Mehrspur-Editor benutzt. Er steuert die Aufnahme nur über die mitgegebenen Funktionen und kommt ohne KI aus.
// Drei Arten, den Text laufen zu lassen: festes Tempo, festes Tempo mit Warten bei Stille, oder er folgt den gesprochenen
// Worten. Dafür hört die Spracherkennung von Windows mit (siehe mithoeren.py).

const Teleprompter = (() => {
  const fenster = $('d-prompter');
  const flaeche = $('tp-flaeche');
  const LESELINIE = .34; // so weit unten im Bild wird gelesen (Anteil der Höhe)
  const DENKPAUSE = 2; // Sekunden
  const SPRECHPAUSE = 600; // Millisekunden Stille, bis der Text wartet

  const NACHZIEHEN = 5; // je größer, desto schneller rückt der Text zum gesprochenen Wort

  /** Gemerkte Einstellungen: Wörter pro Minute, Schriftgröße in Pixel, art = tempo, warten oder folgen */
  const werte = { tempo: 130, schrift: 54, art: lies().warten ? 'warten' : 'tempo', spiegeln: false, ...lies() };
  let hoertMit = null; // laufendes Mithören: siehe mithoeren()
  let kannMithoeren = null; // hat Windows eine deutsche Spracherkennung? null = noch nicht gefragt
  let ausgefallen = false; // Mithören ist in dieser Aufnahme abgebrochen, es geht mit festem Tempo weiter
  let wortliste = []; // alle Wörter: { e: Element, zeile: Nummer des Satzes, oben, hoehe, anteil: Lage in der Bildschirmzeile von 0 bis 1 }
  let gesprochen = 0; // Nummer des nächsten Wortes beim Mithören
  let gast = null; // wer den Teleprompter geöffnet hat: siehe oeffne()
  let zeilen = []; // je Satz: { erstes: Nummer des ersten Wortes, e: Element, woerter, extra: Zusatzsekunden, oben, hoehe }
  let stelle = 0; // Punkt im Text, der auf der Leselinie steht, in Pixeln
  let laeuft = false;
  let zaehler = 0; // Nummer des laufenden Countdowns, 0 = keiner
  let letztesBild = 0;
  let zuletztLaut = 0;
  let grundpegel = .01;
  let aktuell = null;

  function lies() {
    try {
      return JSON.parse(localStorage.prompter || '{}');
    } catch {
      return {};
    }
  }
  const merke = () => {
    localStorage.prompter = JSON.stringify(werte);
  };

  /** Freien Text in Absätze und Sätze zerlegen */
  function saetzeAus(text) {
    const teiler = new Intl.Segmenter('de', { granularity: 'sentence' });
    return text.split(/\n+/).map(a => a.trim()).filter(Boolean).flatMap(a =>
      [...teiler.segment(a)].map((s, i) => ({ sag: s.segment.trim(), absatz: i === 0 }))
    );
  }

  /** Text ins Bild setzen. L: [{ sag, absatz, titel, denk }] */
  function setzeText(L) {
    flaeche.replaceChildren();
    zeilen = [];
    wortliste = [];
    gesprochen = 0;
    for (const x of L) {
      if (x.titel) {
        flaeche.append(el('b', { textContent: x.titel }));
      }
      const e = el('p', { className: x.absatz ? 'absatz' : '' });
      const erstes = wortliste.length;
      for (const w of x.sag.split(/\s+/).filter(Boolean)) {
        const s = el('span', { textContent: w });
        e.append(s, ' ');
        wortliste.push({ e: s, zeile: zeilen.length });
      }
      e.onclick = () => springe(zeilen.findIndex(z => z.e === e));
      flaeche.append(e);
      if (x.denk) {
        flaeche.append(el('i', { textContent: '(kurze Denkpause)' }));
      }
      zeilen.push({ e, erstes, woerter: Math.max(1, wortliste.length - erstes), extra: x.denk ? DENKPAUSE : 0 });
    }
    $('tp-leer').hidden = zeilen.length > 0;
    messe();
    stelle = 0;
    zeige();
  }

  /** Lage der Sätze messen, nach jeder Änderung von Schrift oder Fenster */
  function messe() {
    const i = satzAn(stelle);
    const alt = zeilen[i];
    const anteil = alt?.hoehe ? (stelle - alt.oben) / alt.hoehe : 0;
    const ende = flaeche.scrollHeight;
    zeilen.forEach(z => {
      z.oben = z.e.offsetTop;
    });
    zeilen.forEach((z, k) => {
      z.hoehe = (zeilen[k + 1]?.oben ?? ende) - z.oben;
    });
    if (alt) {
      stelle = alt.oben + anteil * alt.hoehe;
    }
    messeWoerter();
  }

  /** Lage der einzelnen Wörter, damit der Text beim Mithören Wort für Wort weiterrücken kann */
  function messeWoerter() {
    let von = 0;
    wortliste.forEach(w => {
      w.oben = w.e.offsetTop;
      w.hoehe = w.e.offsetHeight;
    });
    for (let i = 1; i <= wortliste.length; i++) {
      if (i === wortliste.length || wortliste[i].oben !== wortliste[von].oben) {
        for (let k = von; k < i; k++) {
          wortliste[k].anteil = (k - von) / (i - von);
        }
        von = i;
      }
    }
  }

  /** Wo der Text stehen soll, wenn als Nächstes das Wort mit der Nummer i kommt */
  function lageVon(i) {
    const w = wortliste[Math.min(i, wortliste.length - 1)];
    const anteil = i < wortliste.length ? w.anteil : 1;
    return w.oben + anteil * w.hoehe;
  }

  /** Nummer des Satzes, der an der Stelle y steht */
  function satzAn(y) {
    let i = 0;
    while (i + 1 < zeilen.length && zeilen[i + 1].oben <= y + .5) {
      i++;
    }
    return i;
  }
  const dauer = z => z.woerter / werte.tempo * 60 + z.extra;

  /** Sekunden, die der Text ab hier noch braucht */
  function rest() {
    const i = satzAn(stelle);
    return zeilen.reduce((s, z, k) => {
      if (k < i) return s;
      return s + dauer(z) * (k > i ? 1 : klemme(1 - (stelle - z.oben) / (z.hoehe || 1), 0, 1));
    }, 0);
  }

  /** Text an die richtige Stelle schieben, den aktuellen Satz hervorheben */
  function zeige() {
    flaeche.style.transform = `translateY(${-stelle}px)`;
    const e = zeilen[satzAn(stelle)]?.e;
    if (e !== aktuell) {
      aktuell?.classList.remove('dran');
      e?.classList.add('dran');
      aktuell = e;
    }
    $('tp-rest').textContent = zeilen.length ? 'noch etwa ' + uhr(Math.ceil(rest())) : '';
  }

  /** Spricht gerade jemand? Vergleicht den Pegel mit dem Grundrauschen im Raum */
  function sprichtJemand(jetzt) {
    const p = gast.pegel();
    grundpegel = p < grundpegel ? p : Math.min(.05, grundpegel * 1.002 + 1e-6);
    if (p > Math.max(.02, grundpegel * 3)) {
      zuletztLaut = jetzt;
    }
    return jetzt - zuletztLaut < SPRECHPAUSE;
  }

  /** Ein Bild weiter */
  function bild(jetzt) {
    if (!gast) return;
    const vergangen = Math.min(.1, (jetzt - letztesBild) / 1000);
    letztesBild = jetzt;
    const nimmt = gast.nimmt();
    const folgt = nimmt && folgen();
    const wartet = nimmt && werte.art === 'warten' && !sprichtJemand(jetzt);
    if (folgt && laeuft && zeilen.length) {
      const ziel = lageVon(gesprochen);
      stelle += (ziel - stelle) * (1 - Math.exp(-vergangen * NACHZIEHEN));
      zeige();
    } else if (laeuft && !wartet && zeilen.length) {
      const z = zeilen[satzAn(stelle)];
      const ende = zeilen.at(-1);
      stelle += z.hoehe / dauer(z) * vergangen;
      if (stelle >= ende.oben + ende.hoehe) {
        stelle = ende.oben + ende.hoehe;
        laeuft = false;
      }
      zeige();
    }
    $('tp-pegel').firstElementChild.style.width = nimmt ? Math.min(100, Math.sqrt(gast.pegel()) * 100) + '%' : 0;
    knoepfe(nimmt, laeuft && wartet, folgt && laeuft);
    requestAnimationFrame(bild);
  }

  let gezeigt = '';

  /** Knöpfe beschriften, nur wenn sich etwas geändert hat */
  function knoepfe(nimmt, wartet, folgt) {
    const neu = [nimmt, wartet, folgt, ausgefallen, laeuft, zaehler].join();
    if (neu === gezeigt) return;
    gezeigt = neu;
    $('tp-rec').textContent = nimmt ? '■ Fertig' : zaehler ? 'Abbrechen' : '● Aufnehmen';
    $('tp-rec').classList.toggle('nimmt', nimmt);
    $('tp-lauf').textContent = laeuft ? '❚❚ Text anhalten' : nimmt ? '▶ Text weiter' : '▶ Nur Text';
    $('tp-text').disabled = nimmt || !!zaehler;
    $('tp-stand').textContent = !nimmt
      ? ''
      : ausgefallen
        ? 'Aufnahme läuft. Das Mithören klappt gerade nicht, der Text läuft in festem Tempo.'
        : folgt
          ? 'Aufnahme läuft, der Text folgt dir.'
          : wartet ? 'Aufnahme läuft, der Text wartet auf dich.' : 'Aufnahme läuft.';
  }

  /** Zum Satz mit der Nummer i springen */
  function springe(i) {
    if (!zeilen.length) return;
    stelle = zeilen[klemme(i, 0, zeilen.length - 1)].oben;
    zeige();
    meldeStelle();
  }

  /** Einen Satz vor oder zurück. Zurück geht mitten im Satz erst an seinen Anfang */
  function blaettere(r) {
    const i = satzAn(stelle);
    const mitten = zeilen[i] && stelle - zeilen[i].oben > zeilen[i].hoehe * .3;
    springe(r > 0 ? i + 1 : mitten ? i : i - 1);
  }

  /** Text laufen lassen oder anhalten */
  function umschalten() {
    if (zaehler || !zeilen.length) return;
    if (!laeuft && stelle >= zeilen.at(-1).oben + zeilen.at(-1).hoehe - 1) {
      springe(0);
    }
    laeuft = !laeuft;
    if (laeuft) {
      meldeStelle();
    }
  }

  // ---- Mithören ----
  const folgen = () => werte.art === 'folgen' && !ausgefallen && kannMithoeren !== false;

  /** Mithören beginnen. Der Ton kommt danach über hoereTon() */
  async function mithoeren() {
    if (!folgen() || !zeilen.length || hoertMit) return;
    gesprochen = zeilen[satzAn(stelle)].erstes;
    const m = hoertMit = { bereit: false, unterwegs: false, bloecke: [], sprung: 0 };
    try {
      await api('/api/mithoeren/start', {
        woerter: wortliste.map(w => w.e.textContent),
        saetze: zeilen.filter(z => z.erstes < wortliste.length).map(z => z.erstes),
        stelle: gesprochen
      });
      m.bereit = true;
    } catch (e) {
      faelltAus(m);
    }
    if (hoertMit !== m && !hoertMit) {
      api('/api/mithoeren/ende', {}).catch(() => {});
    }
  }

  /** Mithören klappt nicht: Aufnahme läuft weiter, der Text ab jetzt in festem Tempo */
  function faelltAus(m) {
    if (hoertMit !== m) return;
    hoertMit = null;
    ausgefallen = true;
    zeigeGesprochen(0);
  }

  function beendeMithoeren() {
    if (!hoertMit) return;
    const { bereit } = hoertMit;
    hoertMit = null;
    zeigeGesprochen(0);
    if (bereit) {
      api('/api/mithoeren/ende', {}).catch(() => {});
    }
  }

  /** Tonblöcke sammeln und alle Zehntelsekunde abgeben. Die Antwort sagt, wo im Text wir sind */
  async function hoereTon(bloecke, rate) {
    const m = hoertMit;
    if (!m) return;
    for (const b of bloecke) {
      m.bloecke.push(Int16Array.from(b, v => klemme(v, -1, 1) * 32767));
    }
    const lang = m.bloecke.reduce((s, b) => s + b.length, 0);
    if (!m.bereit || m.unterwegs || lang < rate / 10) return;
    m.unterwegs = true;
    const ton = new Blob(m.bloecke);
    m.bloecke = [];
    const sprung = m.sprung;
    try {
      const r = await api('/api/mithoeren/ton/' + rate, ton);
      if (hoertMit === m && laeuft && sprung === m.sprung) {
        zeigeGesprochen(r.stelle);
      }
    } catch {
      faelltAus(m);
    }
    m.unterwegs = false;
  }

  /** Gesprochene Wörter einfärben */
  function zeigeGesprochen(n) {
    for (let i = Math.min(n, gesprochen); i < Math.max(n, gesprochen); i++) {
      wortliste[i].e.classList.toggle('gesagt', i < n);
    }
    gesprochen = n;
  }

  /** Nach dem Blättern oder Anhalten dort weiterhören, wo der Text jetzt steht */
  function meldeStelle() {
    const m = hoertMit;
    if (!m) return;
    m.sprung++;
    const i = satzAn(stelle);
    if (wortliste[gesprochen]?.zeile !== i) {
      zeigeGesprochen(zeilen[i].erstes);
    }
    api('/api/mithoeren/stelle', { stelle: gesprochen }).catch(() => {});
  }

  /** 3, 2, 1 zeigen. Ergibt false, wenn abgebrochen wurde */
  async function countdown() {
    const ich = zaehler = Date.now();
    const z = $('tp-zahl');
    z.hidden = false;
    for (let n = 3; n && zaehler === ich; n--) {
      z.textContent = n;
      await new Promise(f => setTimeout(f, 800));
    }
    const weiter = zaehler === ich;
    if (weiter || !zaehler) {
      z.hidden = true;
      zaehler = 0;
    }
    return weiter;
  }

  /** Aufnahme beginnen oder beenden */
  async function aufnahme() {
    if (gast.nimmt()) {
      const g = gast;
      schliesse();
      g.ende();
      return;
    }
    if (zaehler) {
      zaehler = 0;
      $('tp-zahl').hidden = true;
      return;
    }
    laeuft = false;
    ausgefallen = false;
    beendeMithoeren();
    if (werte.art === 'folgen') {
      mithoeren(); // startet, während der Countdown läuft
    }
    if (!(await countdown()) || !gast) {
      beendeMithoeren();
      return;
    }
    try {
      await gast.start();
    } catch (e) {
      melde(e.message, true);
    }
    if (!gast?.nimmt()) {
      beendeMithoeren();
      $('tp-stand').textContent = 'Die Aufnahme konnte nicht beginnen. Ist ein Mikrofon angeschlossen und erlaubt?';
      return;
    }
    zuletztLaut = 0;
    gast.horche(hoereTon);
    laeuft = zeilen.length > 0;
  }

  function schliesse() {
    zaehler = 0;
    laeuft = false;
    beendeMithoeren();
    gast = null;
    $('tp-zahl').hidden = true;
    if (fenster.open) {
      fenster.close();
    }
  }

  /** Zwischen Lesen und Schreiben wechseln */
  function schreibe(an) {
    laeuft = false;
    $('tp-eingabe').hidden = !an;
    $('tp-buehne').hidden = an;
    $('tp-text').textContent = an ? 'Text übernehmen' : 'Text ändern';
    $('tp-rec').hidden = $('tp-lauf').hidden = an;
    if (an) {
      $('tp-eingabe').value = gast.text || '';
      $('tp-eingabe').focus();
    } else {
      $('tp-rec').focus();
    }
  }

  /** Geschriebenen Text speichern und ins Bild setzen */
  function uebernimmText() {
    gast.text = $('tp-eingabe').value;
    gast.merkeText(gast.text);
    schreibe(false);
    setzeText(saetzeAus(gast.text));
  }

  /** Einstellungen auf den Bildschirm bringen */
  function wendeAn() {
    fenster.style.setProperty('--schrift', werte.schrift + 'px');
    $('tp-buehne').classList.toggle('spiegel', werte.spiegeln);
    $('tp-tempo').value = werte.tempo;
    $('tp-tempow').textContent = werte.tempo + ' Wörter pro Minute';
    $('tp-schrift').value = werte.schrift;
    const kann = kannMithoeren !== false;
    $('tp-art').querySelector('[value=folgen]').disabled = !kann;
    $('tp-art').value = kann || werte.art !== 'folgen' ? werte.art : 'tempo';
    $('tp-art').title = kann ? '' : 'Mitgehen geht nur mit der deutschen Spracherkennung von Windows. Sie fehlt auf diesem Rechner.';
    $('tp-tempofeld').style.opacity = $('tp-art').value === 'folgen' ? .5 : 1;
    $('tp-spiegeln').checked = werte.spiegeln;
    if (gast) {
      messe();
      zeige();
    }
  }
  const stelleEin = (name, wert) => {
    werte[name] = wert;
    merke();
    wendeAn();
  };

  /**
   * Teleprompter öffnen. g enthält:
   *   saetze      fertige Sätze, oder stattdessen
   *   text        freier Text mit merkeText(text) zum Speichern
   *   start(), ende()  Aufnahme beginnen und beenden
   *   nimmt()     läuft gerade eine Aufnahme?
   *   pegel()     Lautstärke am Mikrofon von 0 bis 1
   *   horche(f)   f(Tonblöcke, Abtastrate) während der laufenden Aufnahme aufrufen
   */
  function oeffne(g) {
    gast = g;
    laeuft = false;
    gezeigt = '';
    fenster.showModal();
    $('tp-text').hidden = !!g.saetze;
    $('tp-stand').textContent = '';
    wendeAn();
    if (g.saetze) {
      $('tp-eingabe').hidden = true;
      $('tp-buehne').hidden = false;
      $('tp-rec').hidden = $('tp-lauf').hidden = false;
      setzeText(g.saetze);
    } else {
      schreibe(!g.text?.trim());
      setzeText(saetzeAus(g.text || ''));
    }
    if (kannMithoeren === null) {
      api('/api/mithoeren').then(r => {
        kannMithoeren = r.geht;
        wendeAn();
      }).catch(() => {});
    }
    // Die Schrift kann nachladen, danach stimmen die Höhen erst
    document.fonts.ready.then(() => gast && wendeAn());
    letztesBild = performance.now();
    requestAnimationFrame(bild);
  }

  // ---- Bedienung ----
  $('tp-rec').onclick = aufnahme;
  $('tp-lauf').onclick = umschalten;
  $('tp-vor').onclick = () => blaettere(1);
  $('tp-zurueck').onclick = () => blaettere(-1);
  $('tp-anfang').onclick = () => springe(0);
  $('tp-text').onclick = () => $('tp-eingabe').hidden ? schreibe(true) : uebernimmText();
  $('tp-tempo').oninput = e => stelleEin('tempo', +e.target.value);
  $('tp-schrift').oninput = e => stelleEin('schrift', +e.target.value);
  $('tp-art').onchange = e => {
    stelleEin('art', e.target.value);
    ausgefallen = false;
    if (werte.art !== 'folgen') {
      beendeMithoeren();
    } else if (gast.nimmt()) {
      mithoeren();
    }
    e.target.blur(); // sonst landen Leertaste und Pfeile in der Auswahl
  };
  $('tp-spiegeln').onchange = e => stelleEin('spiegeln', e.target.checked);
  $('tp-zu').onclick = () => {
    if (gast.nimmt()) {
      $('tp-stand').textContent = 'Die Aufnahme läuft noch. Beende sie zuerst mit „Fertig“.';
      return;
    }
    if (!$('tp-eingabe').hidden) {
      uebernimmText();
    }
    schliesse();
  };
  fenster.oncancel = e => {
    e.preventDefault();
    $('tp-zu').click();
  };
  $('tp-buehne').onwheel = e => {
    if (!zeilen.length) return;
    if (hoertMit) { // beim Mithören satzweise, damit klar ist, wo es weitergeht
      blaettere(Math.sign(e.deltaY));
      return;
    }
    const ende = zeilen.at(-1);
    stelle = klemme(stelle + e.deltaY, 0, ende.oben + ende.hoehe);
    zeige();
  };
  // Bild auf und Bild ab senden auch die kleinen Fernbedienungen für Präsentationen
  const TASTEN = {
    ' ': umschalten,
    arrowdown: () => blaettere(1),
    pagedown: () => blaettere(1),
    arrowup: () => blaettere(-1),
    pageup: () => blaettere(-1),
    arrowright: () => stelleEin('tempo', Math.min(220, werte.tempo + 5)),
    arrowleft: () => stelleEin('tempo', Math.max(60, werte.tempo - 5)),
    home: () => springe(0),
    r: () => aufnahme()
  };
  fenster.onkeydown = e => {
    if (e.target.matches('textarea') || e.ctrlKey || e.altKey) return;
    if (e.target.matches('input[type=range]') && e.key.startsWith('Arrow')) return;
    const f = TASTEN[e.key.toLowerCase()];
    if (f) {
      e.preventDefault();
      f();
    }
  };
  addEventListener('resize', () => gast && wendeAn());
  return {
    oeffne,
    /** Nur für Tests */
    stand: () => ({ offen: !!gast, stelle, laeuft, satz: satzAn(stelle), gesprochen, mit: !!hoertMit?.bereit, ausgefallen, saetze: zeilen.length, rest: gast ? rest() : 0 }),
    LESELINIE
  };
})();

// Klangschere, Copyright © 2026 herraleco
// SPDX-License-Identifier: GPL-3.0-or-later

// Zusatz „Stimme klonen“. Aufbau: Modelle · Stimmen und Sprechproben · Sprechen lassen · Sätze im Projekt sprechen lassen
let kiStatus = null;
let spricht = {};
let ladeFehler = 0;
let sprichFehler = 0;
let probe = null;
let tonNr = 0;
const STUFEN = ['modelle', 'stimmen', 'text'];

/** Gibt es ein Sprachmodell und eine Stimme? */
const kiBereit = () => !!kiStatus?.modelle.some(m => m.gewaehlt) && kiStatus.stimmen.length > 0;

/** Anteil in Prozent */
const prozent = (a, b) => b ? Math.round(a / b * 100) : 0;

/** Stand des Zusatzes holen und anzeigen */

async function ladeKi() {
  kiStatus = await api('/api/ki');
  zeigeKi();
  return kiStatus;
}

/** Seite „Stimme klonen“ öffnen */

async function oeffneKlonen() {
  halt();
  try {
    await ladeKi();
  } catch (e) {
    melde(e.message, true);
    return;
  }
  $('start').hidden = $('arbeit').hidden = true;
  $('klonen').hidden = $('k-start').hidden = false;
  const da = kiStatus.modelle.some(m => m.gewaehlt);
  $('kb-modelle').open = !da;
  $('kb-stimmen').open = da && !kiStatus.stimmen.length;
  $('kb-text').open = da && kiStatus.stimmen.length > 0;
  scrollTo(0, 0);
  kiTakt();
}
$('k-klonen').onclick = async () => {
  try {
    if (!uebersicht.ordner) {
      await api('/api/ordner/waehlen', { vorschlag: true });
      await start();
    }
    await oeffneKlonen();
  } catch (e) {
    melde(e.message, true);
  }
};

// ---- Modelle ----
/** Modelle, Download und Stimmen anzeigen */

function zeigeKi() {
  const g = kiStatus.grafik;
  const l = kiStatus.lade;
  $('ki-karte').textContent = g.name
    ? `Deine Grafikkarte: ${g.name} mit ${g.gb} GB Speicher.`
    : 'Ich finde keine Grafikkarte von NVIDIA. Das Klonen läuft dann auf dem Prozessor und dauert viele Male länger.';
  $('ki-ort').textContent = `Neue Modelle kommen nach ${kiStatus.basis} (${kiStatus.frei} GB frei).`;
  $('ki-modelle').replaceChildren(...kiStatus.modelle.map(m => {
    const laedt = l.laeuft && l.modell === m.id;
    const eng = g.name && g.gb < m.karte;
    const kn = (t, f, c = '') => el('button', {
      textContent: t,
      className: c,
      onclick: e => mitGesperrtemKnopf(e.target, f)
    });
    const k = [];
    if (laedt) {
      k.push(kn('Anhalten', async () => {
        kiStatus = { ...kiStatus, ...(await api('/api/ki/anhalten', {})) };
        zeigeKi();
      }));
    } else if (m.da) {
      if (!m.gewaehlt) {
        k.push(kn('Dieses benutzen', async () => {
          kiStatus = await api('/api/ki/waehlen', { id: m.id });
          zeigeKi();
        }, 'haupt'));
      }
      k.push(kn(m.eigen ? 'Löschen' : 'Nicht mehr benutzen', async () => {
        if (m.eigen && !confirm(`${m.name} von der Festplatte löschen? Das gibt etwa ${komma(m.platz, 0)} GB frei. Deine Stimmen und Projekte bleiben.`)) {
          return;
        }
        kiStatus = await api('/api/ki/entfernen', { id: m.id });
        zeigeKi();
      }, 'still'));
    } else {
      const b = kn(m.begonnen ? 'Weiter herunterladen' : `Herunterladen (etwa ${komma(m.laden)} GB)`, async () => {
        if (!confirm(`${m.name} von Hugging Face herunterladen?\n\nDazu kommen ein eigenes Python und PyTorch, zusammen etwa ${komma(m.laden)} GB. Auf der Festplatte braucht das etwa ${komma(m.platz, 0)} GB.\nZiel: ${kiStatus.basis}`)) {
          return;
        }
        kiStatus = { ...kiStatus, ...(await api('/api/ki/laden', { id: m.id })) };
        zeigeKi();
        kiTakt();
      }, 'haupt');
      b.disabled = l.laeuft;
      k.push(b);
      if (m.begonnen && !l.laeuft) {
        k.push(kn('Reste löschen', async () => {
          kiStatus = await api('/api/ki/entfernen', { id: m.id });
          zeigeKi();
        }, 'still'));
      }
    }
    return el('div', { className: 'modell' + (m.gewaehlt ? ' an' : '') }, el('div', { className: 'zeile' }, el('b', {
      textContent: m.name
    }), el('small', { textContent: 'von ' + m.von }), ...(m.gewaehlt
      ? [el('span', { className: 'marke', textContent: '✓ wird benutzt' })]
      : m.da ? [el('span', { className: 'marke', textContent: 'eingerichtet' })] : [])), el('p', {
      textContent: m.text
    }), el('p', { className: 'leise' }, `${m.deutsch} Lizenz: ${m.lizenz}. Grafikkarte: etwa ${m.karte} GB Speicher. `, el('a', {
      href: 'https://huggingface.co/' + m.repo,
      target: '_blank',
      textContent: 'Seite bei Hugging Face'
    })), ...(eng
      ? [el('p', {
        className: 'hinweis',
        textContent: `Deine Grafikkarte hat nur ${g.gb} GB, das reicht wahrscheinlich nicht.`
      })]
      : []), ...(laedt
      ? [
        el('p', {
          role: 'status',
          textContent: l.von
            ? `${l.text}: ${komma(l.ist / 1e9)} von ${komma(l.von / 1e9)} GB (${prozent(l.ist, l.von)} %)`
            : l.text + ' …'
        }),
        el('progress', l.von ? { max: l.von, value: l.ist } : {})
      ]
      : l.modell === m.id && !m.da && l.text ? [el('p', { className: 'leise', textContent: l.text })] : []), el('div', {
      className: 'zeile'
    }, ...k));
  }));
  $('ki-ordner').disabled = l.laeuft;
  $('ki-aus').hidden = !kiStatus.laeuft;
  const N = kiStatus.stimmen;
  for (const i of ['sp-stimme', 's-kistimme', 'st-liste']) {
    const v = $(i).value;
    $(i).replaceChildren(...(i === 'st-liste' ? [el('option', { value: '', textContent: 'Neue Stimme …' })] : []), ...N.map(n => el('option', {
      value: n,
      textContent: n
    })));
    if (N.includes(v)) {
      $(i).value = v;
    }
  }
  if (!$('sp-ton').options.length) {
    const o = () => [
      el('option', { value: '', textContent: 'Wie in Sprechprobe 1' }),
      ...kiStatus.toene.map(t => el('option', { value: t.id, textContent: t.name }))
    ];
    $('sp-ton').append(...o());
    $('s-kiton').append(...o());
    $('p1-text').textContent = kiStatus.fluss;
    $('ton-alle').append(...kiStatus.toene.map(t => el('p', {}, el('b', { textContent: t.name + ': ' }), t.text)));
    $('aussprache').value = kiStatus.aussprache;
    $('sp-cfg').value = kiStatus.cfg;
    $('sp-stufen').value = kiStatus.stufen;
    feinText();
  }
  const m = kiStatus.modelle.find(m => m.gewaehlt);
  $('ks-modelle').textContent = m ? m.name : 'noch keins eingerichtet';
  $('ks-stimmen').textContent = N.length ? N.join(', ') : 'noch keine';
  $('st-erfinden').hidden = !m?.stil;
  $('sp-los').disabled = !kiBereit();
  $('sp-fehlt').hidden = kiBereit();
  $('sp-fehlt').textContent = !m
    ? 'Richte zuerst oben ein Sprachmodell ein.'
    : 'Lege zuerst oben eine Stimme an.';
}
let kiUhr;

/** Nachfragen, solange die Seite offen ist */

async function kiTakt() {
  clearTimeout(kiUhr);
  if ($('klonen').hidden) return;
  try {
    const war = kiStatus?.lade.laeuft;
    const sicht = JSON.stringify([kiStatus?.lade, kiStatus?.modelle, kiStatus?.laeuft]);
    const n = await api('/api/ki');
    if (JSON.stringify([n.lade, n.modelle, n.laeuft]) !== sicht) {
      kiStatus = n;
      zeigeKi();
    }
    if (n.lade.nr > ladeFehler) {
      ladeFehler = n.lade.nr;
      melde(n.lade.fehler, true);
    } else if (war && !n.lade.laeuft && n.modelle.some(m => m.id === n.lade.modell && m.da)) {
      melde('Das Modell ist eingerichtet. Als Nächstes brauchst du eine Stimme.');
      $('kb-stimmen').open = true;
    }
  } catch (e) {
    console.error(e);
  }
  kiUhr = setTimeout(kiTakt, kiStatus?.lade.laeuft ? 700 : 4000);
}

/** Knopf mit einer Anfrage verbinden */

const kiKnopf = (id, weg) => {
  return $(id).onclick = () => mitGesperrtemKnopf($(id), async () => {
    kiStatus = { ...kiStatus, ...(await api(weg, {})) };
    zeigeKi();
  });
};
kiKnopf('ki-ordner', '/api/ki/ordner');
kiKnopf('ki-vorhanden', '/api/ki/vorhanden');
{
  const f = $('ki-vorhanden').onclick;
  $('ki-vorhanden').onclick = async () => {
    await f();
    if (kiStatus.modelle.some(m => m.gewaehlt)) {
      $('kb-modelle').open = false;
      $(kiStatus.stimmen.length ? 'kb-text' : 'kb-stimmen').open = true;
    }
  };
}
kiKnopf('ki-aus', '/api/ki/entladen');

// ---- Stimmen und Sprechproben ----
/** Eingegebener oder gewählter Name der Stimme */
const stName = () => ($('st-liste').value || $('st-name').value).trim();

/** Werte an eine Adresse hängen */
const frage = o => '?' + new URLSearchParams(o);

/** Gewählte Stimme anzeigen */

async function zeigeStimme() {
  const n = $('st-liste').value;
  const t = $('st-ton');
  const W = $('st-werte');
  $('st-neuname').hidden = !!n;
  t.hidden = $('st-weg').hidden = !n;
  $('p2').hidden = !n;
  W.replaceChildren();
  $('p1-meld').textContent = $('p2-meld').textContent = '';
  $('p1').open = !n;
  if (!n) {
    t.removeAttribute('src');
    return;
  }
  t.src = '/stimme/' + encodeURIComponent(n) + '?' + Date.now();
  const p = await api('/api/profil/' + encodeURIComponent(n));
  if ($('st-liste').value !== n) return;
  $('p2').open = !p.probe2;
  const f = p.fluss;
  const w = (a, b) => el('div', {}, el('small', { textContent: a }), el('b', { textContent: b }));
  W.append(el('div', { className: 'werte' }, w('Tempo', `${Math.round(f.tempo * 60 / 6.6)} Wörter/min`), w('Pause zwischen Sätzen', komma(f.satz, 2) + ' s'), w('Pause am Komma', komma(f.komma, 2) + ' s'), ...(f.umfang
    ? [w('Stimmumfang', komma(f.umfang) + ' Halbtöne')]
    : []), ...kiStatus.toene.filter(t => p.toene[t.id]).map(t => w(t.name, p.toene[t.id].ende == null
    ? 'nicht messbar'
    : `Satzende ${p.toene[t.id].ende > 1 ? '↗' : p.toene[t.id].ende < -1 ? '↘' : '→'} ${mitVorzeichen(p.toene[t.id].ende)}`))), ...p.hinweise.map(h => el('p', {
    className: 'hinweis',
    textContent: h
  })));
}
$('st-liste').onchange = () => zeigeStimme().catch(e => melde(e.message, true));

/** Neue Stimme in die Listen aufnehmen */

async function neueStimme(r, m) {
  await ladeKi();
  if (r.name) {
    $('st-liste').value = $('sp-stimme').value = r.name;
    await zeigeStimme();
    $('kb-stimmen').open = true;
  }
  if (m) {
    $(m).textContent = 'Gespeichert. ' + ((r.hinweise || []).join(' ') || 'Die Aufnahme sieht gut aus.');
  }
}

/** Sprechprobe auswerten lassen */

async function sendeProbe(n, blob, mehr = {}) {
  const m = $(`p${n}-meld`);
  m.textContent = 'Wird ausgewertet …';
  try {
    const r = await api((n === 1 ? '/api/stimme' : '/api/toene') + frage({
      name: stName(),
      ...(n === 1 && $('st-liste').value ? { ersetzen: 1 } : {}),
      ...mehr
    }), blob || new Blob());
    await neueStimme(r, `p${n}-meld`);
  } catch (e) {
    m.textContent = e.message;
  }
}

/** Ist ein Name da, und darf eine alte Probe ersetzt werden? */

const darf = () => {
  if (!stName()) {
    melde('Bitte zuerst einen Namen für die Stimme eingeben.', true);
    $('st-name').focus();
    return false;
  }
  return !$('st-liste').value || confirm(`„${stName()}“ hat schon eine Sprechprobe 1. Ersetzen? Die alte wird als Sicherung aufgehoben.`);
};
$('p1-rec').onclick = async () => {
  const b = $('p1-rec');
  if (probe?.nr === 1) {
    const w = probe.r.ende();
    probe = null;
    b.textContent = '● Aufnehmen';
    b.classList.remove('nimmt');
    sendeProbe(1, w);
    return;
  }
  if (aufnahmegeraet || !darf()) return;
  try {
    probe = { nr: 1, r: await mikrofonAufnehmen($('p1-pegel').firstElementChild, $('p1-zeit')) };
    b.textContent = '■ Fertig';
    b.classList.add('nimmt');
    $('p1-meld').textContent = 'Aufnahme läuft.';
  } catch (e) {
    $('p1-meld').textContent = e.message;
  }
};
for (const n of [1, 2]) {
  $(`p${n}-datei`).onclick = () => {
    if (aufnahmegeraet || n === 1 && !darf()) return;
    mitGesperrtemKnopf($(`p${n}-datei`), async () => {
      const { pfad } = await api('/api/datei/ton', {});
      if (pfad) {
        await sendeProbe(n, null, { pfad });
      }
    });
  };
}

/** Anzahl der aufgenommenen Tonwerte */
const probeLaenge = () => probe.r.K.reduce((a, x) => a + x.length, 0);

/** Nächsten Satz der zweiten Sprechprobe zeigen */

function zeigeTon() {
  const an = probe?.nr === 2;
  const t = kiStatus.toene[tonNr];
  $('ton-karte').hidden = !an;
  $('p2-nochmal').hidden = $('p2-ab').hidden = !an;
  $('p2-datei').hidden = an;
  $('p2-rec').textContent = !an ? '● Aufnehmen' : tonNr < kiStatus.toene.length - 1 ? 'Weiter' : '■ Fertig';
  if (an) {
    $('ton-name').textContent = `${tonNr + 1} von ${kiStatus.toene.length}: ${t.name}`;
    $('ton-text').textContent = t.text;
    $('ton-hinweis').textContent = t.hinweis;
  }
}
$('p2-rec').onclick = async () => {
  if (probe?.nr !== 2) {
    if (aufnahmegeraet) return;
    tonNr = 0;
    try {
      probe = { nr: 2, marken: [], r: await mikrofonAufnehmen($('p2-pegel').firstElementChild, $('p2-zeit')) };
      $('p2-meld').textContent = '';
      zeigeTon();
      $('p2-rec').focus();
    } catch (e) {
      $('p2-meld').textContent = e.message;
    }
    return;
  }
  const l = probeLaenge();
  if (l - (probe.marken.at(-1) || 0) < probe.r.hz * .8) return; // versehentlicher Doppelklick
  if (tonNr < kiStatus.toene.length - 1) {
    probe.marken.push(l);
    tonNr++;
    zeigeTon();
    return;
  }
  const { r, marken } = probe;
  const w = r.ende();
  probe = null;
  zeigeTon();
  sendeProbe(2, w, { marken: marken.map(x => (x / r.hz).toFixed(2)).join(',') });
};
$('p2-nochmal').onclick = () => {
  const bis = probe.marken.at(-1) || 0;
  let n = probeLaenge();
  while (probe.r.K.length && n > bis) {
    n -= probe.r.K.pop().length;
  }
  $('p2-rec').focus();
};
$('p2-ab').onclick = () => {
  probe?.r.ende();
  probe = null;
  zeigeTon();
};

/** Laufende Sprechprobe abbrechen */

function probeWeg() {
  if (!probe) return;
  probe.r.ende();
  probe = null;
  $('p1-rec').textContent = '● Aufnehmen';
  $('p1-rec').classList.remove('nimmt');
  zeigeTon();
}
$('st-weg').onclick = () => {
  const n = $('st-liste').value;
  if (!confirm(`Die Stimme „${n}“ in den Papierkorb legen? Fertige Projekte bleiben.`)) return;
  mitGesperrtemKnopf($('st-weg'), async () => {
    $('st-ton').removeAttribute('src');
    $('st-ton').load();
    await api('/api/stimme/weg', { name: n });
    await ladeKi();
    $('st-liste').value = '';
    await zeigeStimme();
  });
};
$('st-ordner').onclick = () => mitGesperrtemKnopf($('st-ordner'), async () => {
  const r = await api('/api/stimme/ordner', {});
  if (r.name) {
    await neueStimme(r);
    melde(`„${r.name}“ ist übernommen.`);
  }
});
$('st-projekt').onclick = () => {
  const L = uebersicht.projekte.filter(p => !p.frei && p.fertig);
  if (!L.length) {
    melde('Es gibt noch kein Projekt mit Text und Aufnahme.', true);
    return;
  }
  $('pw').replaceChildren(...L.map(p => el('option', { value: p.id, textContent: p.name })));
  $('pw-zeile').hidden = !$('pw-zeile').hidden;
};
$('pw-los').onclick = () => mitGesperrtemKnopf($('pw-los'), async () => {
  if ($('st-liste').value) {
    $('st-liste').value = '';
    await zeigeStimme();
  }
  if (!stName()) {
    melde('Bitte zuerst einen Namen für die Stimme eingeben.', true);
    $('st-name').focus();
    return;
  }
  const r = await api('/api/stimme/projekt', { projekt: $('pw').value, name: stName() });
  $('pw-zeile').hidden = true;
  await neueStimme(r);
  melde(`„${r.name}“ ist angelegt. Hör kurz rein, ob die Aufnahme sauber klingt.`);
});
$('e-los').onclick = () => mitGesperrtemKnopf($('e-los'), async () => {
  const m = $('e-meld');
  m.textContent = 'Die Stimme wird erfunden, das dauert bis zu einer Minute …';
  try {
    const r = await api('/api/stimme/erfinden', { name: $('e-name').value, beschreibung: $('e-b').value });
    await neueStimme(r);
    m.textContent = `„${r.name}“ ist gespeichert.`;
  } catch (e) {
    m.textContent = e.message;
  }
});

// ---- Sprechen lassen ----
/** Werte der Feineinstellung zeigen */

function feinText() {
  $('sp-cfgw').textContent = komma(+$('sp-cfg').value);
  $('sp-stufenw').textContent = $('sp-stufen').value;
}
for (const i of ['sp-cfg', 'sp-stufen']) {
  $(i).oninput = feinText;
  $(i).onchange = () => api('/api/ki/fein', { cfg: +$('sp-cfg').value, stufen: +$('sp-stufen').value }).catch(e => melde(e.message, true));
}
$('aussprache').onchange = () => api('/api/aussprache', { text: $('aussprache').value }).catch(e => melde(e.message, true));

/** Liste der Lehrvideos füllen */

function filmwahl() {
  $('sp-film').replaceChildren(el('option', { value: '', textContent: 'Eigener Text' }), ...uebersicht.filme.map(f => el('option', {
    value: f.nr,
    textContent: `Lehrvideo ${f.nr}  ${f.titel}`
  })));
  $('sp-filmz').hidden = !uebersicht.filme.length;
  $('sp-text').hidden = false;
}
$('sp-film').onchange = () => {
  return $('sp-text').hidden = !!$('sp-film').value;
};
$('sp-los').onclick = () => mitGesperrtemKnopf($('sp-los'), async () => {
  const film = $('sp-film').value;
  if (!film && !$('sp-text').value.trim()) {
    melde('Bitte zuerst einen Text eingeben.', true);
    $('sp-text').focus();
    return;
  }
  const p = await api('/api/klonen', {
    film,
    text: $('sp-text').value,
    stimme: $('sp-stimme').value,
    ton: $('sp-ton').value
  });
  $('sp-text').value = '';
  location.hash = p.id;
  setze(p);
  stand();
});

// ---- Im Projekt: einzelne Sätze von der geklonten Stimme sprechen lassen ----
/** Wurde der Satz seit dem Sprechen geändert? */

const kiAlt = x => {
  const k = fassung(x)?.ki;
  return !!k && (k.text !== x.sag || k.ton !== x.ton || k.eigen !== x.eigen);
};

/** Knöpfe zum Sprechen beim gewählten Satz */

function zeigeKiSatz() {
  const x = satz();
  $('s-ki').hidden = !kiBereit() || !x;
  if (!x || $('s-ki').hidden) return;
  if (satzprojekt.stimme && kiStatus.stimmen.includes(satzprojekt.stimme) && $('s-kistimme').dataset.p !== satzprojekt.id) {
    $('s-kistimme').value = satzprojekt.stimme;
  }
  $('s-kistimme').dataset.p = satzprojekt.id;
  $('s-kiton').value = x.ton || '';
  const stil = kiStatus.modelle.find(m => m.gewaehlt)?.stil;
  $('s-kieigen').hidden = !stil;
  if (document.activeElement !== $('s-kieigen')) {
    $('s-kieigen').value = x.eigen || '';
  }
  $('s-ein').hidden = !!satzprojekt.film || !!satzprojekt.frei;
  $('s-kilos').disabled = $('s-ein').disabled = !!spricht.laeuft;
}
$('s-kiton').onchange = () => aendere(aktiv, { ton: $('s-kiton').value });
$('s-kieigen').onchange = () => aendere(aktiv, { eigen: $('s-kieigen').value });

/** Sätze vom Sprachmodell sprechen lassen */

const lassSprechen = (ids, zahl = 3) => {
  halt();
  return nacheinander(async () => {
    setze(await api('/api/sprechen/' + satzprojekt.id, { ids, zahl, stimme: $('s-kistimme').value }));
    spricht = { ...spricht, laeuft: true, projekt: satzprojekt.id };
    zustand();
    stand();
  });
};
$('s-kilos').onclick = () => lassSprechen([aktiv]);
$('k-kialt').onclick = () => lassSprechen(satzprojekt.saetze.filter(x => kiAlt(x) || satzprojekt.geklont && !fassung(x)).map(x => x.id), 2);
$('s-ein').onclick = () => {
  $('s-einz').hidden = !$('s-einz').hidden;
  if (!$('s-einz').hidden) {
    $('s-eint').focus();
  }
};
$('s-eint').onkeydown = e => {
  if (e.key === 'Escape') {
    $('s-einz').hidden = true;
  }
  if (e.key === 'Enter' && e.target.value.trim()) {
    const text = e.target.value;
    const nach = aktiv;
    e.target.value = '';
    $('s-einz').hidden = true;
    nacheinander(async () => {
      const alt = new Set(satzprojekt.saetze.map(x => x.id));
      const p = await api(`/api/einfuegen/${satzprojekt.id}/${nach}`, { text, stimme: $('s-kistimme').value });
      setze(p);
      geheZu(p.saetze.find(x => !alt.has(x.id)).id);
      stand();
    });
  }
};
$('k-stopp').onclick = () => api('/api/stopp', {}).then(() => melde('Wird nach dem laufenden Satz angehalten.'));

/** Fortschritt des Sprechens übernehmen */

function kiStand(s) {
  const lief = spricht.laeuft;
  spricht = s;
  if (s.nr > sprichFehler) {
    sprichFehler = s.nr;
    melde(s.fehler, true);
  }
  if (lief && !s.laeuft && satzprojekt) {
    ladeKi().then(zeigeKiSatz).catch(() => {});
  }
}
ladeKi().then(() => {
  ladeFehler = kiStatus.lade.nr;
  zeigeKiSatz();
}).catch(() => {});

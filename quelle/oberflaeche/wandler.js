// Klangschere, Copyright © 2026 herraleco
// SPDX-License-Identifier: GPL-3.0-or-later

// Stimme verändern: Figur wählen, Regler, eigene Figuren merken. Wird im Satz-Editor und im Mehrspur-Editor benutzt

const WANDELREGLER = [
  ['hoehe', 'Tiefer oder höher', -12, 12, .5, v => v ? mitVorzeichen(v) + ' Halbtöne' : 'unverändert'],
  ['groesse', 'Kleiner oder größer', -30, 40, 1, v => v ? mitVorzeichen(v, 0) + ' %' : 'unverändert'],
  ['melodie', 'Betonung', 0, 2, .05, v => v === 1 ? 'unverändert' : Math.round(v * 100) + ' %'],
  ['rau', 'Rau und kratzig', 0, 1, .05, v => v ? Math.round(v * 100) + ' %' : 'aus'],
  ['kipp', 'Stimmbruch', 0, 1, .05, v => v ? Math.round(v * 100) + ' %' : 'aus'],
  ['hauch', 'Gehaucht', 0, 1, .05, v => v ? Math.round(v * 100) + ' %' : 'aus']
];
const UNVERAENDERT = { hoehe: 0, groesse: 0, melodie: 1, rau: 0, kipp: 0, hauch: 0 };
let figuren = null;
const gleicheFigur = (a, b) => WANDELREGLER.every(([k]) => Math.abs((a[k] ?? UNVERAENDERT[k]) - (b[k] ?? UNVERAENDERT[k])) < .001);

/** Bedienfeld bauen. w: Werte oder null, setze(w): wird nach jeder Änderung aufgerufen */
async function wandlerfeld(w, setze) {
  figuren ??= await api('/api/figuren');
  let jetzt = { ...UNVERAENDERT, ...w };
  const wahl_ = el('select');
  wahl_.setAttribute('aria-label', 'Figur');
  const regler = {};
  const name = el('input', { type: 'text', maxLength: 40, placeholder: 'Name, zum Beispiel Albert' });
  name.setAttribute('aria-label', 'Name der eigenen Figur');
  const loeschen = el('button', { className: 'still', textContent: 'Figur löschen' });

  const alle = () => [...figuren.eigen, ...figuren.fertig];
  const zeige = () => {
    const o = f => el('option', { value: f.name, textContent: f.name });
    wahl_.replaceChildren(
      el('option', { value: '', textContent: 'Meine Stimme, unverändert' }),
      ...(figuren.eigen.length ? [el('optgroup', { label: 'Deine Figuren' }, ...figuren.eigen.map(o))] : []),
      el('optgroup', { label: 'Zum Ausprobieren' }, ...figuren.fertig.map(o)),
      el('option', { value: '*', textContent: 'Selbst eingestellt', hidden: true })
    );
    const f = alle().find(f => gleicheFigur({ ...UNVERAENDERT, ...f.w }, jetzt));
    wahl_.value = f ? f.name : gleicheFigur(UNVERAENDERT, jetzt) ? '' : '*';
    loeschen.hidden = !figuren.eigen.some(x => x.name === wahl_.value);
    for (const [k, , , , , text] of WANDELREGLER) {
      regler[k].r.value = jetzt[k];
      regler[k].o.textContent = text(jetzt[k]);
    }
  };
  const melden = () => {
    zeige();
    setze(gleicheFigur(UNVERAENDERT, jetzt) ? null : { ...jetzt });
  };
  const L = WANDELREGLER.map(([k, titel, min, max, step, text]) => {
    const r = el('input', { type: 'range', min, max, step, title: 'Doppelklick setzt zurück' });
    const o = el('output');
    regler[k] = { r, o };
    r.setAttribute('aria-label', titel);
    r.oninput = () => {
      o.textContent = text(+r.value);
    };
    r.onchange = () => {
      jetzt[k] = +r.value;
      melden();
    };
    r.ondblclick = () => {
      jetzt[k] = UNVERAENDERT[k];
      melden();
    };
    return el('label', { className: 'sreg' }, el('span', { textContent: titel }), o, r);
  });
  wahl_.onchange = () => {
    const f = alle().find(f => f.name === wahl_.value);
    jetzt = { ...UNVERAENDERT, ...f?.w };
    melden();
  };
  const merken = async weg => {
    try {
      figuren = await api('/api/figuren', { name: weg ? wahl_.value : name.value, w: jetzt, weg });
      melde(weg ? 'Die Figur ist gelöscht. Dein Ton bleibt, wie er ist.' : `Gemerkt: ${name.value.trim()}. Du findest die Figur jetzt in jedem Projekt in der Liste.`);
      name.value = '';
      zeige();
    } catch (e) {
      melde(e.message, true);
    }
  };
  loeschen.onclick = () => confirm(`Die Figur „${wahl_.value}“ löschen?`) && merken(true);
  const F = el('div', { className: 'wandler' },
    el('div', { className: 'reihe' }, wahl_, loeschen),
    el('div', { className: 'wandelregler' }, ...L),
    el('div', { className: 'reihe' }, name, el('button', { textContent: 'Figur merken', onclick: () => merken(false) })));
  zeige();
  return F;
}

// ---- Satz-Editor: gilt für das ganze Projekt ----
let wandlerStand = '';

/** Feld an das Projekt anpassen */
function zeigeWandler() {
  const w = satzprojekt.wandel;
  $('k-wandler').setAttribute('aria-pressed', !!w);
  $('k-wandler').setAttribute('aria-expanded', !$('wandlerfeld').hidden);
  $('k-wandler').textContent = w ? 'Stimme verändert …' : 'Stimme verändern …';
  const stand = satzprojekt.id + JSON.stringify(w);
  if ($('wandlerfeld').hidden || stand === wandlerStand) return;
  wandlerStand = stand;
  wandlerfeld(w, x => {
    wandlerStand = satzprojekt.id + JSON.stringify(x);
    klangNeu({ w: x }, '/api/wandel/').catch(e => melde(e.message, true));
  }).then(f => $('wa-inhalt').replaceChildren(f)).catch(e => melde(e.message, true));
}
$('k-wandler').onclick = () => {
  $('wandlerfeld').hidden = !$('wandlerfeld').hidden;
  wandlerStand = '';
  zeigeWandler();
};
$('wa-zu').onclick = $('k-wandler').onclick;

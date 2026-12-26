// Klangschere, Copyright © 2026 herraleco
// SPDX-License-Identifier: GPL-3.0-or-later

// Startseite: Aufgaben, letzte Projekte, Farben. Läuft als Letztes und startet die App

function projektkarten() {
  $('t-lehr').hidden = !uebersicht.filme.length;
  const F = ['#0d9488', '#3b82f6', '#8b5cf6', '#d97706', '#e11d62', '#5b8c1a'];
  const NS = 'http://www.w3.org/2000/svg';
  $('liste-projekte').replaceChildren(...uebersicht.projekte.slice(0, 60).map(p => {
    const s = document.createElementNS(NS, 'svg');
    const w = p.welle?.length ? p.welle : null;
    s.setAttribute('class', 'w');
    s.setAttribute('viewBox', '0 0 256 58');
    s.setAttribute('preserveAspectRatio', 'none');
    s.setAttribute('aria-hidden', 'true');
    for (let i = 0; i < 64; i++) {
      const h = Math.max(2, (w ? w[i] || 0 : .12) * 46);
      const r = document.createElementNS(NS, 'rect');
      for (const [k, v] of Object.entries({
        x: i * 4 + .7,
        y: 29 - h / 2,
        width: 2.6,
        height: h,
        rx: 1.2,
        fill: 'currentColor',
        opacity: w ? .85 : .35
      })) {
        r.setAttribute(k, v);
      }
      s.append(r);
    }
    const art = p.art === 'spuren'
      ? `${uhr(p.dauer)} min${p.spuren > 1 ? ` · ${p.spuren} Spuren` : ''}${p.video ? ' · Video' : ''}`
      : p.frei
        ? `${p.saetze} ${p.saetze === 1 ? 'Stück' : 'Stücke'}`
        : `${p.fertig === p.saetze ? p.saetze : p.fertig + ' von ' + p.saetze} Sätze`;
    const k = el('div', { className: 'pk' }, el('button', { onclick: () => oeffne(p.id), title: p.name }, s, el('span', {
      className: 't'
    }, el('b', { textContent: p.name }), el('small', {
      textContent: `${art} · ${new Date(p.geaendert * 1000).toLocaleDateString('de-DE')}`
    }))), el('button', {
      className: 'weg',
      title: 'In den Papierkorb legen',
      onclick: async () => {
        if (!confirm(`„${p.name}“ in den Papierkorb legen?`)) return;
        try {
          await api('/api/projekt/papierkorb/' + p.id, {});
          await start();
        } catch (e) {
          melde(e.message, true);
        }
      }
    }, zeichen('weg')));
    k.lastChild.setAttribute('aria-label', 'Löschen');
    k.style.setProperty('--f', F[[...p.id].reduce((a, c) => a + c.charCodeAt(), 0) % 6]);
    return k;
  }));
}

/** Fenster für ein neues Projekt dieser Art öffnen */
const neuFenster = (a, t) => () => {
  waehleArt(a);
  $('neu-t').textContent = t;
  $('d-neu').showModal();
};
$('t-text').onclick = neuFenster('text', 'Text einsprechen');
$('t-lehr').onclick = neuFenster('film', 'Lehrvideo vertonen');
$('neu-zu').onclick = () => $('d-neu').close();
$('t-video').onclick = () => oeffneDatei();
$('t-podcast').onclick = () => MehrspurEditor.neu('podcast').catch(e => melde(e.message, true));
$('t-aufnahme').onclick = () => MehrspurEditor.neu('aufnahme').then(() => MehrspurEditor.t.zeigeFeld('aufnahme')).catch(e => melde(e.message, true));
$('k-farben').onclick = () => {
  const r = document.documentElement;
  const dunkel = r.dataset.farben
    ? r.dataset.farben === 'dunkel'
    : matchMedia('(prefers-color-scheme:dark)').matches;
  r.dataset.farben = localStorage.farben = dunkel ? 'hell' : 'dunkel';
  if (satzprojekt) {
    male();
  }
};
{
  const c = $('st-welle');
  const ruhig = matchMedia('(prefers-reduced-motion:reduce)').matches;
  let z = 0;
  const lauf = t => {
    if (!c.offsetParent || document.hidden) {
      setTimeout(() => requestAnimationFrame(lauf), 500);
      return;
    }
    if (t - z > 33) {
      z = t;
      const r = devicePixelRatio || 1;
      const W = c.clientWidth;
      const H = c.clientHeight;
      if (c.width !== Math.round(W * r)) {
        c.width = Math.round(W * r);
        c.height = Math.round(H * r);
      }
      const g = c.getContext('2d');
      g.setTransform(r, 0, 0, r, 0, 0);
      g.clearRect(0, 0, W, H);
      for (let i = 0; i < W / 7; i++) {
        const u = i * .09;
        const s = t / 1500;
        const h = (.5 + .5 * Math.sin(u * 1.7 + s)) * (.5 + .5 * Math.sin(u * .43 - s * .7)) * (.6 + .4 * Math.sin(u * 5.1 + s * 2.2)) * H * .8 + 3;
        g.fillStyle = `hsla(${165 + i / (W / 7) * 60},75%,72%,.42)`;
        g.beginPath();
        g.roundRect(i * 7, H * .5 - h / 2, 3.6, h, 2);
        g.fill();
      }
    }
    if (!ruhig) {
      requestAnimationFrame(lauf);
    }
  };
  requestAnimationFrame(lauf);
}
drehbuecher().then(start).then(async () => {
  {
    const s = await api('/api/stand');
    letzterFehler = s.bau.nr;
    sprichFehler = s.spricht.nr;
  }
  if (location.hash.length > 1) {
    await oeffne(decodeURIComponent(location.hash.slice(1)));
  }
  standTakt();
  const { pfad } = await api('/api/startdatei', {});
  if (pfad) {
    await oeffneDatei(pfad);
  }
}).catch(e => melde(e.message, true));

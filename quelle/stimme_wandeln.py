# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stimme verändern, zum Beispiel für eine Zeichentrickfigur. Reine Rechnung, ohne Sprachmodell.
Betonung, Tempo und Länge bleiben genau erhalten, der Ton passt also weiter zum Bild. Verändert werden Tonhöhe, Klangfarbe („Größe der Figur“), Satzmelodie, Rauheit, Stimmbruch und Hauch."""

import numpy as np
import stimmen_klang as kl, stimmen_kurve as kurve
from filter import POOL, gaussian_filter1d, uniform_filter1d
import umgebung as um
from weiche import Meldung, weg

HZ = 44100
# hoehe: Halbtöne · groesse: Prozent, größer klingt voller · melodie: 1 = wie gesprochen, 0 = eintönig · rau, kipp, hauch: 0 bis 1 · kipp: Stimmbruch, die Stimme springt ab und zu nach oben
GRENZEN = {'hoehe': (-12, 12), 'groesse': (-30, 40), 'melodie': (0, 2), 'rau': (0, 1), 'kipp': (0, 1), 'hauch': (0, 1)}
NEUTRAL = {'hoehe': 0, 'groesse': 0, 'melodie': 1, 'rau': 0, 'kipp': 0, 'hauch': 0}
FIGUREN = [
    ('Esel im Stimmbruch', dict(hoehe=0, groesse=6, melodie=1.5, rau=0.3, kipp=0.6)),
    ('Esel, jung und quirlig', dict(hoehe=4, groesse=-8, melodie=1.7, rau=0.3, kipp=0.25)),
    ('Esel, gemütlich', dict(hoehe=-3, groesse=14, melodie=1.15, rau=0.2, hauch=0.1)),
    ('Esel, alt und müde', dict(hoehe=-2, groesse=8, melodie=0.7, rau=0.55, hauch=0.35)),
    ('Kleines Tier', dict(hoehe=9, groesse=-24, melodie=1.3, rau=0, hauch=0)),
    ('Riese', dict(hoehe=-6, groesse=28, melodie=0.9, rau=0.35, hauch=0)),
    ('Geheimnisvoll', dict(hoehe=-1, groesse=5, melodie=0.8, rau=0.1, hauch=0.8)),
    ('Roboter', dict(hoehe=-1, groesse=0, melodie=0, rau=0.15, hauch=0)),
]


def pruefe(w):
    """Werte aus der Oberfläche in die erlaubten Grenzen bringen. None, wenn sich nichts ändern soll"""
    if not isinstance(w, dict):
        return None
    aus = {}
    for k, (lo, hi) in GRENZEN.items():
        try:
            v = float(w.get(k, NEUTRAL[k]))
        except (TypeError, ValueError):
            v = NEUTRAL[k]
        aus[k] = round(min(hi, max(lo, v)), 3) if v == v else NEUTRAL[k]
    return None if aus == NEUTRAL else aus


def _schnitte(a, lang=25):
    """Lange Aufnahmen an leisen Stellen teilen, höchstens lang Sekunden je Teil"""
    n = len(a)
    e = uniform_filter1d(a * a, 2205)[::441]
    S = [0]
    while n - S[-1] > lang * HZ:
        u, o = S[-1] // 441 + int(lang * 60), S[-1] // 441 + lang * 100  # im letzten Teil suchen
        S.append((u + int(np.argmin(e[u:o]))) * 441)
    return [*S, n]


def _kippstellen(A, s, zufall):
    """Stimmbruch: Punkte [[Sekunde, Halbtöne]], an denen die Stimme kurz nach oben springt. Sie kippt dort, wo sie ohnehin gerade hoch ist, so wie in echt"""
    hz = np.array([np.nan if x is None else x for x in A['hz']], float)
    n = len(hz)
    P = []
    abstand = 4.2 - 3.0 * s  # Sekunden zwischen zwei Kippern, im Schnitt
    t = zufall.uniform(0.4, 1.0) * abstand / 2
    while t * 100 < n:
        u, o = int(t * 100), min(n, int((t + abstand * 0.6) * 100))
        l = int(zufall.uniform(7, 15 + 7 * s))  # 70 bis 220 ms
        K = [i for i in range(u, o - l) if not np.isnan(hz[i : i + l]).any()]
        if K:
            i = max(K, key=lambda i: hz[i : i + 4].mean())
            h = zufall.uniform(6, 8 + 3 * s)
            v, b = i / 100, (i + l) / 100
            P += [[v - 0.012, 0], [v, h], [b - 0.02, h * 0.9], [b, -1.5], [b + 0.07, 0]]
            t = b
        t += abstand * zufall.uniform(0.6, 1.2)
    return P


def _hauch(y, h):
    """Behauchte Stimme: Rauschen, das der Lautstärke und Klangfarbe der Stimme folgt"""
    X = kl._stft(y)
    f = np.fft.rfftfreq(kl.FENSTERLAENGE, 1 / HZ)
    B = gaussian_filter1d(np.abs(X), 6, axis=1)
    p = np.random.default_rng(1).uniform(0, 2 * np.pi, X.shape)
    hoch = 1 / (1 + (1200 / np.maximum(f, 1)) ** 2)
    return kl._istft(X * (1 - 0.45 * h * hoch) + B * np.exp(1j * p) * hoch * h * 0.9, len(y))


def wandle(a, w):
    """Stimme verändern. a: Mono, 44100 Hz. Die Länge bleibt gleich"""
    a = np.asarray(a, np.float32)
    w = pruefe(w)
    if not w or len(a) < HZ // 5 or np.abs(a).max() < 1e-4:
        return a
    k = {'lage': w['hoehe'], 'melodie': w['melodie'], 'form': 1 / (1 + w['groesse'] / 100), 'rau': w['rau']}
    if any(w[x] != NEUTRAL[x] for x in ('hoehe', 'melodie', 'groesse', 'rau', 'kipp')):
        S = _schnitte(a)

        def teil(v, b):
            A = kurve.analyse(a[v:b], HZ)
            P = _kippstellen(A, w['kipp'], np.random.default_rng(b - v)) if w['kipp'] else []
            return kurve.biege(a[v:b], HZ, A, {**k, 'punkte': P})

        T = [teil(0, len(a))] if len(S) == 2 else list(POOL.map(teil, S[:-1], S[1:]))
        for x in T[1:]:  # Naht an der leisen Stelle glätten
            x[:220] *= np.linspace(0, 1, 220, dtype=np.float32)
        for x in T[:-1]:
            x[-220:] *= np.linspace(1, 0, 220, dtype=np.float32)
        y = np.concatenate(T)
    else:
        y = a
    if w['hauch']:
        y = _hauch(y, w['hauch'])
    laut = np.sqrt((a.astype(float) ** 2).mean() / max(1e-12, (y.astype(float) ** 2).mean()))
    y = y * laut  # so laut wie vorher
    s = np.abs(y).max()
    return (y * min(1, 0.97 / max(s, 1e-9))).astype(np.float32)


# ---- Figuren: fertige und selbst gemerkte Einstellungen ----
def eigene():
    """Selbst gemerkte Figuren: [{name, w}]"""
    return [x for x in um.einstellungen().get('figuren') or [] if x.get('name') and pruefe(x.get('w'))]


@weg('GET', '/api/figuren')
def api_figuren():
    """Alle Figuren"""
    return {'fertig': [{'name': n, 'w': w} for n, w in FIGUREN], 'eigen': eigene()}


@weg('POST', '/api/figuren')
def api_figuren_merken(d):
    """Eigene Figur merken oder löschen"""
    n = ' '.join(str(d.get('name') or '').split())[:40]
    if not n:
        raise Meldung(400, 'Bitte gib der Figur einen Namen.')
    L = [x for x in eigene() if x['name'] != n]
    if not d.get('weg'):
        if n in [x for x, _ in FIGUREN]:
            raise Meldung(400, 'Diesen Namen gibt es schon bei den fertigen Figuren. Bitte nimm einen anderen.')
        w = pruefe(d.get('w'))
        if not w:
            raise Meldung(400, 'Die Regler stehen alle auf „unverändert“. Stell zuerst etwas ein.')
        L.append({'name': n, 'w': w})
    um.merke(figuren=L)
    return api_figuren()

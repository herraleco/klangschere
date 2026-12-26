# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Eine Aufnahme den Sätzen eines Textes zuordnen: Sprechstücke zwischen den Pausen suchen, mit der Windows-Erkennung abhören (zuordnen.ps1) und die
wahrscheinlichste Reihenfolge bestimmen. Wiederholte Sätze werden zu mehreren Versuchen, der letzte vollständige gilt. Läuft ohne Internet und ohne Sprachmodell."""

import os, re, json, shutil, tempfile
from xml.sax.saxutils import escape
import numpy as np
from umgebung import powershell

SCHRITT = 0.01  # Raster 10 ms


class KeineErkennung(Exception):
    """Windows hat auf diesem Rechner keine deutsche Spracherkennung"""


# ---- Text in Wörter ----
EINER = 'null ein zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn'.split()
ZEHNER = '0 0 zwanzig dreißig vierzig fünfzig sechzig siebzig achtzig neunzig'.split()


def zahlwort(n):
    """Zahl als deutsches Wort"""
    if n < 20:
        return 'eins' if n == 1 else EINER[n]
    if n < 100:
        return (EINER[n % 10] + 'und' if n % 10 else '') + ZEHNER[n // 10]
    if n < 1000:
        return EINER[n // 100] + 'hundert' + (zahlwort(n % 100) if n % 100 else '')
    if n < 10**6:
        return ('ein' if n // 1000 == 1 else zahlwort(n // 1000)) + 'tausend' + (zahlwort(n % 1000) if n % 1000 else '')
    return str(n)


def woerter(t):
    """Text in gesprochene Wörter zerlegen"""
    t = re.sub(r'(\d+),(\d+)', lambda m: zahlwort(int(m[1])) + ' Komma ' + ' '.join(zahlwort(int(c)) for c in m[2]), t)
    t = re.sub(r'\d+', lambda m: ' ' + zahlwort(int(m[0])) + ' ', t)
    return re.findall(r'[^\W_]+', t.replace('%', ' Prozent ').replace('°C', ' Grad Celsius'))


# ---- Aufnahme in Sprechstücke ----
def pegel(a, r):
    """Lautstärke je Hundertstelsekunde"""
    f = int(r * SCHRITT)
    n = len(a) // f
    return np.sqrt((a[: n * f].reshape(n, f) ** 2).mean(1) + 1e-12)


def inseln(p, luecke=0.2):
    """[(von, bis)] in 10 ms: Stellen mit Sprache, getrennt durch mindestens luecke Sekunden Stille"""
    laut = np.percentile(p, 92)
    s = max(laut * 0.06, min(np.percentile(p, 8) * 2.5, laut * 0.2))
    an = np.where(p > s)[0]
    I = []
    for i in an:
        if I and i - I[-1][1] < luecke / SCHRITT:
            I[-1][1] = i + 1
        else:
            I.append([i, i + 1])
    return [(v, b) for v, b in I if b - v >= 4]


# ---- Abhören ----
def hoere(a, r, I, W):
    """Je Sprechstück die erkannten Wörter als [(Wort, Sicherheit, von, bis)], Zeiten nur untereinander vergleichbar"""
    import soundfile as sf, soxr

    a = soxr.resample(a, r, 16000)
    r = 16000  # nur bei 16 kHz stimmen die Wortzeiten der Erkennung
    d = tempfile.mkdtemp(prefix='zuordnen')
    n = len(W)
    try:
        R = ''.join(
            f'<rule id="s{i}"><item>{escape(w)}</item>'
            + (f'<item repeat="0-1"><ruleref uri="#s{i + 1}"/></item>' if i < n - 1 else '')
            + '</rule>'
            for i, w in enumerate(W)
        )
        g = os.path.join(d, 'g.grxml')
        open(g, 'w', encoding='utf8').write(
            '<?xml version="1.0" encoding="utf-8"?><grammar version="1.0" xml:lang="de-DE" root="R" xmlns="http://www.w3.org/2001/06/grammar"><rule id="R" scope="public"><one-of>'
            + ''.join(f'<item><ruleref uri="#s{i}"/></item>' for i in range(n))
            + '</one-of></rule>'
            + R
            + '</grammar>'
        )
        P = []
        for j, (v, b) in enumerate(I):
            y = a[int(max(0, v - 8) * SCHRITT * r) : int((b + 8) * SCHRITT * r)]
            y = np.pad(y * min(8, 0.5 / max(1e-4, np.abs(y).max())), (r // 4, r // 4))
            P.append(os.path.join(d, f'{j}.wav'))
            sf.write(P[-1], y, r, subtype='PCM_16')
        json.dump({'grxml': g, 'stuecke': P}, open(os.path.join(d, 'e.json'), 'w', encoding='utf8'))
        o = os.path.join(d, 'a.json')
        q = powershell('zuordnen.ps1', os.path.join(d, 'e.json'), o)
        if not os.path.exists(o):
            raise KeineErkennung((q.stderr or q.stdout).decode('cp850', 'ignore')[:300])
        return [[(w['w'], w['s'], w['v'], w['b']) for w in z['t']] for z in json.load(open(o, encoding='utf8'))]
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---- Zuordnen ----
def ordne(a, r, saetze):
    """saetze: gesprochene Texte. Rückgabe: (Versuche je Satz, ungenutzte Stellen [(von, bis)] in Sekunden).
    Versuch: {'teile': [[von, bis]] in Sekunden der Aufnahme, 'voll': bool, 'fehlt': [Wörter], 'unsicher': bool}"""
    WS = [woerter(s) for s in saetze]
    W = [w for s in WS for w in s]
    SA = np.cumsum([0] + [len(s) for s in WS])
    N = len(W)
    p = pegel(a, r)
    I = inseln(p)
    if not I or not N:
        return [[] for _ in saetze], []
    satz = np.repeat(np.arange(len(WS)), [len(s) for s in WS])
    g = np.concatenate([[0], np.cumsum([len(w) + 1.5 for w in W])])
    L = [(b - v) * SCHRITT for v, b in I]
    H_ = hoere(a, r, I, W)
    w = [x.lower() for x in W]
    wo = {}
    for i, x in enumerate(w):
        wo.setdefault(x, []).append(i)
    K = []  # mögliche Stellen je Stück: (a, b, Sicherheit)
    for h in H_:
        t = [x[0].lower() for x in h]
        q = float(np.mean([x[1] for x in h])) if h else 0
        K.append([(i, i + len(t), q) for i in wo.get(t[0], []) if w[i : i + len(t)] == t][:12] if t else [])
    v = [(g[k[0][1]] - g[k[0][0]]) / l for k, l in zip(K, L) if len(k) == 1 and l > 0.8 and k[0][2] > 0.2]
    tempo = float(np.median(v)) if len(v) > 3 else 17.0  # Zeichen je Sekunde
    passt = lambda x, y, l: abs(np.log(max(l, 0.08) * tempo / max(1.0, g[y] - g[x])))

    def sprung(b, x):
        if x == b:
            return 0.0
        if x > b:
            return min(9.0, 1.5 + 0.25 * (x - b))
        z = satz[min(b, N) - 1] - satz[x]
        return (
            (0.8 + 0.35 * z if x == SA[satz[x]] else 2.2 + 0.4 * z) if z < 4 else 4 + 0.2 * z
        )  # noch einmal angesetzt

    Q = {0: (0.0, None)}
    V = []  # Ende der letzten Stelle -> (Kosten, Weg)
    for k, l in zip(K, L):
        N_ = {b: (c + 0.8 + 1.3 * l, (b, None)) for b, (c, _) in Q.items()}
        for x, y, q in k:
            e = 1.2 * (1 - q) + 2.5 * max(0, passt(x, y, l) - 0.25)
            b0, c0 = min(((b, c + sprung(b, x)) for b, (c, _) in Q.items()), key=lambda z: z[1])
            if y not in N_ or c0 + e < N_[y][0]:
                N_[y] = (c0 + e, (b0, (x, y, q)))
        V.append(N_)
        Q = N_
    b = min(Q, key=lambda z: Q[z][0] + min(4, 0.1 * (N - z)))
    weg = []
    for N_ in reversed(V):
        _, (b0, k) = N_[b]
        weg.append(k)
        b = b0
    weg.reverse()
    S = [None if k is None else [k[0], k[1], k[2], False] for k in weg]
    # Lücken: nicht erkannte Wörter den Stücken geben, deren Länge dafür spricht
    fest = [i for i, s in enumerate(S) if s]
    paare = list(zip([None] + fest, fest + [None]))
    for i, j in paare:
        lo = S[i][1] if i is not None else 0
        hi = S[j][0] if j is not None else N
        P = i
        if j is not None and hi < lo:
            lo = SA[satz[hi]] if hi < N else lo
            P = None
        if j is None:
            hi = min(N, int(SA[satz[lo - 1] + 1])) if lo else N
        if hi <= lo or hi - lo > 60:
            continue
        leer = [x for x in range((i if i is not None else -1) + 1, j if j is not None else len(S)) if L[x] > 0.12]
        ln = sum(L[x] for x in leer)
        f = lambda x, y, l: 3 * max(0, passt(x, y, l) - 0.12) ** 1.5
        pe = min(hi, int(SA[satz[lo - 1] + 1])) if P is not None else lo
        qa = max(lo, int(SA[satz[hi]])) if j is not None else hi
        rand = {int(x) for x in SA}  # nur Wörter aus demselben Satz anhängen
        fehlt = lambda n: min(2.5, 0.12 * n)
        best = (fehlt(hi - lo) + (0.8 + 0.8 * ln if leer else 0), None)
        cP = (
            [f(S[P][0], u, L[P]) - f(S[P][0], lo, L[P]) + 0.3 * (u > lo) for u in range(lo, pe + 1)]
            if P is not None
            else [0.0]
        )
        cQ = (
            {z: f(z, S[j][1], L[j]) - f(hi, S[j][1], L[j]) + 0.3 * (z < hi) for z in range(qa, hi + 1)}
            if j is not None
            else {hi: 0.0}
        )
        for n, cp in enumerate(cP):
            u = lo + n
            for z, cq in cQ.items():
                if z < u:
                    continue
                M = [(fehlt(z - u) + (0.8 + 0.8 * ln if leer else 0), None)]
                if leer:
                    G = [x for x in range(u, z + 1) if x in rand or x in (u, z)]
                    M += [(f(x, y, ln) + 0.5 + fehlt(x - u) + fehlt(z - y), (x, y)) for x in G for y in G if y > x]
                c, m = min(M, key=lambda x: x[0])
                c += cp + cq
                if c < best[0]:
                    best = (c, (u, z, m))
        if best[1]:
            u, z, m = best[1]
            if P is not None and u > lo:
                S[P][1] = u
            if j is not None and z < hi:
                S[j][0] = z
            u, z = m or (0, 0)
            if z > u:
                x = u
                s = 0.0
                for k in leer:
                    s += L[k]
                    y = (
                        z
                        if k == leer[-1]
                        else min(z, max(x, int(np.argmin(np.abs(g[u : z + 1] - g[u] - (g[z] - g[u]) * s / ln))) + u))
                    )
                    if y > x:
                        S[k] = [x, y, 0.0, True]
                    x = y
    # An Satzgrenzen teilen
    glatt = np.convolve(p, np.ones(3) / 3, 'same')
    T = []
    zeit = {}  # Wort -> (Beginn, Ende) aus der Erkennung, je Stück
    for n, (k, h) in enumerate(zip(weg, H_)):
        if (
            k and min(x[2] for x in h) >= 0 and all(x[2] <= y[2] for x, y in zip(h, h[1:])) and h[-1][3] > h[0][2]
        ):  # Zeiten auf das hörbare Stück aufspannen
            m = (I[n][1] - I[n][0]) / (h[-1][3] - h[0][2])
            zeit[n] = {
                k[0] + i: (I[n][0] + (x[2] - h[0][2]) * m, I[n][0] + (x[3] - h[0][2]) * m) for i, x in enumerate(h)
            }

    def grenze(n, v, b, x, y, m):
        z = zeit.get(n, {})
        weit = 22
        c = v + (b - v) * (g[m] - g[x]) / (g[y] - g[x])
        if m in z and m - 1 in z:
            c = (z[m - 1][1] + z[m][0]) / 2
            weit = 12
        lo = int(max(v + 3, c - weit))
        hi = int(min(b - 3, c + weit))
        if hi <= lo:
            return int(c), False
        k = lo + int(np.argmin(glatt[lo:hi] * (1 + 0.02 * np.abs(np.arange(lo, hi) - c))))
        return k, bool(glatt[k] < np.percentile(p, 92) * 0.25)

    for n, ((v, b), s) in enumerate(zip(I, S)):
        if not s:
            T.append(dict(v=v, b=b, s=None))
            continue
        x, y, q, u = s
        while x < y:
            e = min(y, int(SA[satz[x] + 1]))
            if e < y:
                k, gut = grenze(n, v, b, x, y, e)
            else:
                k, gut = b, True
            if e < y and b - k < 8:
                k, e = b, y  # nur ein Hauch vom nächsten Satz: gehört noch hierher
            if k - v < 8 and e < y:
                x = e
                continue  # Rest eines Satzes ohne hörbare Länge
            T.append(dict(v=v, b=k, s=int(satz[x]), n=n, x=x, y=min(e, int(SA[satz[x] + 1])), u=u or not gut, q=q))
            v = k
            x = e
            u = u or not gut
    # Versuche bilden
    R = [[] for _ in saetze]
    jetzt = None
    for t in T:
        if t['s'] is None:
            continue
        if jetzt and jetzt[0]['s'] == t['s'] and t['x'] >= jetzt[-1]['y']:
            jetzt.append(t)
        elif (
            jetzt and jetzt[0]['s'] == t['s'] and t['x'] > SA[t['s']]
        ):  # mitten im Satz neu angesetzt: Anfang vom letzten Versuch behalten
            n = []
            for z in jetzt:
                if z['y'] <= t['x']:
                    n.append(z)
                elif z['x'] < t['x']:
                    k, _ = grenze(z['n'], z['v'], z['b'], z['x'], z['y'], t['x'])
                    n.append({**z, 'b': k, 'y': t['x'], 'u': True})
            jetzt = n + [t]
            R[t['s']].append(jetzt)
        else:
            jetzt = [t]
            R[t['s']].append(jetzt)
    aus = []
    genutzt = set()
    vor = {v: (v - (I[i - 1][1] if i else 0)) for i, (v, _) in enumerate(I)}
    nach = {b: ((I[i + 1][0] if i + 1 < len(I) else len(p)) - b) for i, (_, b) in enumerate(I)}
    luft = lambda v, b: [
        round(float(v - min(6, vor.get(v, 0) // 2)) * SCHRITT, 2),
        round(float(b + min(11, nach.get(b, 0) // 2)) * SCHRITT, 2),
    ]  # etwas Stille vor und nach dem Stück mitnehmen
    for s, X in enumerate(R):
        V = []
        for X_ in X:
            X_ = [
                t
                for i, t in enumerate(X_)
                if t['b'] - t['v'] >= 10
                or not ((i == 0 or t['v'] - X_[i - 1]['b'] > 50) and (i == len(X_) - 1 or X_[i + 1]['v'] - t['b'] > 50))
            ] or X_  # einzelne Knackser weit weg vom Satz
            da = np.zeros(N, bool)
            for t in X_:
                da[t['x'] : t['y']] = True
            fe = [i for i in range(SA[s], SA[s + 1]) if not da[i]]
            an = sum(g[i + 1] - g[i] for i in fe) / max(1, g[SA[s + 1]] - g[SA[s]])
            if an > 0.75 and len(X) > 1:
                continue
            genutzt |= {(t['v'], t['b']) for t in X_}
            V.append(
                {
                    'teile': [luft(t['v'], t['b']) for t in X_],
                    'voll': bool(an < 0.12),
                    'anteil': round(float(1 - an), 2),
                    'fehlt': [W[i] for i in fe] if an >= 0.06 or any(len(W[i]) > 3 for i in fe) else [],
                    'unsicher': bool(any(t['u'] for t in X_)),
                    'sicher': round(
                        float(sum(t['q'] * (t['b'] - t['v']) for t in X_) / max(1, sum(t['b'] - t['v'] for t in X_))), 2
                    ),
                }
            )
            # Viel zu lang für das Sprechtempo, aber ohne den Anfang genau richtig: Der Anfang war wohl ein abgebrochener Versuch
            n = lambda Y: sum(t['b'] - t['v'] for t in Y) * SCHRITT
            x, y = SA[s], SA[s + 1]
            if n(X_) * tempo > 1.35 * (g[y] - g[x]):
                c = [
                    k for k in range(1, len(X_)) if X_[k]['v'] - X_[k - 1]['b'] >= 40 and passt(x, y, n(X_[k:])) < 0.18
                ]
                if c:
                    k = min(c, key=lambda k: passt(x, y, n(X_[k:])))
                    V.append({**V[-1], 'teile': [luft(t['v'], t['b']) for t in X_[k:]], 'unsicher': True})
        for v in V:
            v['unsicher'] = (
                v['unsicher'] or v['sicher'] < 0.2
            )  # Die Erkennung findet immer irgendetwas: Fremder Text liegt bei höchstens 0,1, richtiger ab 0,3
        aus.append(V)
    return aus, [luft(t['v'], t['b']) for t in T if (t['v'], t['b']) not in genutzt and t['b'] - t['v'] >= 20]


def bester(V):
    """Nummer des Versuchs, der gelten soll: der letzte vollständige, sonst der vollständigste"""
    voll = [i for i, v in enumerate(V) if v['voll']]
    return voll[-1] if voll else max(range(len(V)), key=lambda i: (round(V[i]['anteil'], 1), i)) if V else -1


def ordne_nach_laenge(a, r, saetze):
    """Ersatz ohne Spracherkennung: Die Aufnahme wird an den Sprechpausen so geteilt, dass die Längen zu den Sätzen passen. Alles gilt als unsicher. Rückgabe wie ordne()"""
    p = pegel(a, r)
    I = inseln(p, 0.12)
    n = len(saetze)
    if not I:
        return [[] for _ in saetze], []
    g = np.array([len(''.join(woerter(s))) + 1.5 * len(woerter(s)) + 4 for s in saetze], float)
    l = np.concatenate([[0], np.cumsum([b - v for v, b in I])]) * SCHRITT
    g *= l[-1] / g.sum()
    m = len(I)
    k = min(n, m)
    C = np.full((k + 1, m + 1), 1e18)
    B = np.zeros((k + 1, m + 1), int)
    C[0, 0] = 0
    for s in range(1, k + 1):
        for y in range(s, m + 1):
            x = np.arange(s - 1, y)
            c = (
                C[s - 1, x]
                + (l[y] - l[x] - g[s - 1]) ** 2 / g[s - 1]
                - (0.6 * min(0.8, (I[y][0] - I[y - 1][1]) * SCHRITT) if y < m else 0)
            )
            j = int(np.argmin(c))
            C[s, y] = c[j]
            B[s, y] = x[j]
    aus = [[] for _ in saetze]
    y = m
    for s in range(k, 0, -1):
        x = B[s, y]
        aus[s - 1] = [
            {
                'teile': [
                    [round(max(0, v * SCHRITT - 0.06), 2), round(b * SCHRITT + 0.1, 2)]
                    for v, b in [(I[x][0], I[y - 1][1])]
                ],
                'voll': True,
                'anteil': 1.0,
                'fehlt': [],
                'unsicher': True,
                'sicher': 0.0,
            }
        ]
        y = x
    return aus, []


def stuecke(a, r, luecke=0.6):
    """Freies Schneiden ohne Text: [(von, bis)] der Sprechstücke in Sekunden, mit etwas Luft an den Rändern"""
    p = pegel(a, r)
    I = inseln(p, luecke)
    aus = []
    for i, (v, b) in enumerate(I):
        l = (v - I[i - 1][1]) // 2 if i else v
        k = ((I[i + 1][0] if i + 1 < len(I) else len(p)) - b) // 2
        aus.append((round((v - min(8, l)) * SCHRITT, 2), round((b + min(14, k)) * SCHRITT, 2)))
    return aus

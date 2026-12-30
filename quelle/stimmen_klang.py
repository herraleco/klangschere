# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Klang verbessern: Rauschen leiser machen, Stimme klarer, Lautstärke gleichmäßig. Reine Rechnung mit numpy, ohne Sprachmodell und ohne Internet.
entrausche() läuft je Versuch mit dem Rauschbild seiner Aufnahme, veredle() am Ende über den ganzen Ton. Beide lassen Länge und Zeitpunkte unverändert, der Ton passt also weiter zum Bild."""

import numpy as np
from filter import (
    antwort,
    exp_halbes_e1,
    falte,
    gaussian_filter1d,
    hochpass,
    maximum_filter1d,
    uniform_filter1d,
    verteile,
)

FENSTERLAENGE = 1024
SCHRITT = 256
FENSTER = np.sqrt(np.hanning(FENSTERLAENGE + 1)[:FENSTERLAENGE]).astype(np.float32)
STUFEN = {
    'aus': None,
    'weich': dict(rausch=18, ueber=1.65, eq=0.35, eqmax=5.7, zisch=1.5, komp=1.5, atem=8, weich=1.0),
    'klar': dict(rausch=18, ueber=1.65, eq=0.7, eqmax=5, komp=2.0, atem=9),
    'stark': dict(rausch=26, ueber=2.0, eq=1.0, eqmax=7, komp=3.0, atem=15),
}  # rausch: dB leiser, eq: Anteil des Ausgleichs, komp: Verhältnis, weich: Höhen zurücknehmen, atem: Atmer und Pausen höchstens so viel dB leiser


def stufe(name, fein=None):
    """Einstellwerte einer Stufe oder die selbst eingestellten. None: Ton unverändert lassen"""
    if name == 'aus':
        return None
    return {
        **STUFEN[name],
        **(
            {**fein, 'ueber': 1.3 + max(0, min(0.7, (fein['rausch'] - 12) * 0.06)), 'eqmax': 5 + 2 * fein['eq']}
            if fein
            else {}
        ),
    }


GRENZEN = {
    'rausch': (0, 30),
    'eq': (0, 1),
    'zisch': (0, 2),
    'komp': (1, 4),
    'atem': (0, 20),
    'laut': (-24, -12),
    'weich': (0, 1),
}  # was sich von Hand einstellen lässt
# „Weich“: unten etwas Wärme, zwischen 2 und 6 kHz zurück, dort sitzt die Härte (Hz, dB)
WEICH = [
    (80, 0),
    (150, 1.2),
    (300, 1),
    (700, 0),
    (1500, -1),
    (2500, -3),
    (3500, -3.5),
    (5000, -3),
    (8000, -2.5),
    (14000, -3),
]
LAUT = -16.0  # Ziel-Lautheit in LUFS, üblich für Sprache im Netz
# Mittleres Sprachspektrum in Terzen (gerundete Richtwerte nach Byrne u. a. 1994), nur als grobes Ziel für den Klangausgleich
TERZ = np.array(
    [
        100,
        125,
        160,
        200,
        250,
        315,
        400,
        500,
        630,
        800,
        1000,
        1250,
        1600,
        2000,
        2500,
        3150,
        4000,
        5000,
        6300,
        8000,
        10000.0,
    ]
)
ZIEL = np.array([54, 57, 57, 60, 60, 59, 62, 62, 60.5, 57, 54, 53, 52, 49, 48.5, 47.5, 46.5, 45, 44.5, 44, 43.0])


def _frequenzen(f, fenster, laenge):
    """Frequenzen je Zeile, auf mehrere Prozessorkerne verteilt"""
    X = np.empty((len(f), laenge // 2 + 1), np.complex64)

    def teil(v, b):
        X[v:b] = np.fft.rfft((f[v:b] * fenster).astype(np.float32), laenge, axis=1)

    verteile(teil, len(f))
    return X


def _stft(a):
    """Ton in überlappende kurze Fenster und deren Frequenzen zerlegen"""
    b = np.concatenate([np.zeros(FENSTERLAENGE), a, np.zeros(FENSTERLAENGE + (-len(a)) % SCHRITT)]).astype(np.float32)
    return _frequenzen(np.lib.stride_tricks.sliding_window_view(b, FENSTERLAENGE)[::SCHRITT], FENSTER, FENSTERLAENGE)


def _istft(X, n):
    """Aus den Fenstern wieder Ton machen"""
    y = np.empty((len(X), FENSTERLAENGE), X.real.dtype)

    def teil(v, b):
        y[v:b] = np.fft.irfft(X[v:b], FENSTERLAENGE, axis=1) * FENSTER

    verteile(teil, len(X))
    aus = np.zeros((len(X) - 1) * SCHRITT + FENSTERLAENGE, y.dtype)
    for k in range(FENSTERLAENGE // SCHRITT):
        z = y[k::4]
        aus[k * SCHRITT : k * SCHRITT + len(z) * FENSTERLAENGE] += z.reshape(-1)
    return (aus / (FENSTERLAENGE / SCHRITT / 2))[FENSTERLAENGE : FENSTERLAENGE + n].astype(np.float32)


def rauschbild(a, I=None):
    """Mittlere Leistung des Rauschens je Frequenz. I: Sprechstücke in Schritten von 10 ms; ohne sie zählen die leisesten Stellen"""
    P = np.abs(_stft(a)) ** 2
    t = (np.arange(len(P)) * SCHRITT - FENSTERLAENGE / 2) / 441
    m = (t > 4) & (t < len(a) / 441 - 4)
    if I is not None:
        for v, b in I:
            m &= (t < v - 10) | (t > b + 20)
    if I is None or m.sum() < 40:
        l = P.sum(1)
        m = (l > 0) & (l <= np.percentile(l[l > 0], 8)) if (l > 0).any() else np.ones(len(P), bool)
    l = P[m].sum(1)
    return (
        uniform_filter1d(P[m][l <= np.percentile(l, 70)].mean(0), 3) + 1e-12
    )  # Atmer und Klicks zählen nicht zum Rauschen


def entrausche(a, R, s):
    """Rauschen leiser machen. R ist das gemessene Rauschen, s die Einstellung"""
    if not s or not s['rausch'] or len(a) < FENSTERLAENGE:
        return a
    X = _stft(a)
    g = np.clip(np.abs(X) ** 2 / (R * s['ueber']), 1e-3, 1e4)
    unten = 10 ** (-s['rausch'] / 20)
    G = np.empty_like(g)
    alt = np.ones(g.shape[1])
    for i in range(len(g)):  # Log-MMSE nach Ephraim und Malah: folgt der Stimme, ohne zu zwitschern
        xi = np.maximum(0.97 * alt + 0.03 * np.maximum(g[i] - 1, 0), 10**-2.5)
        v = xi / (1 + xi) * g[i]
        h = np.minimum(1, xi / (1 + xi) * exp_halbes_e1(np.maximum(v, 1e-6)))
        alt = h * h * g[i]
        G[i] = h
    G = np.maximum(
        gaussian_filter1d(gaussian_filter1d(np.log(np.maximum(G, 1e-4)), 1.2, axis=1), 1.0, axis=0), np.log(unten)
    )
    return _istft(X * np.exp(G), len(a))


def brummtoene(a):
    """Dauertöne finden, zum Beispiel von einem Lüfter oder Netzbrummen: [Hz]. Sie stehen in den stillen Stellen als schmale Spitzen immer an derselben Stelle"""
    n = len(a) // 8192
    B = np.asarray(a[: n * 8192], np.float32).reshape(-1, 8192)
    e = (B**2).mean(1)
    if (e > 1e-10).sum() < 20:
        return []
    B = B[(e > 1e-10) & (e <= np.percentile(e[e > 1e-10], 12))][:200]
    if len(B) < 4:
        return []
    P = np.abs(np.fft.rfft(B * np.hanning(8192), axis=1)) ** 2
    m = P.mean(0)
    T = []
    for i in range(8, 200):  # 43 bis 1070 Hz
        u = np.median(m[max(0, i - 25) : i + 26])
        if m[i] < u * 30 or m[i] < m[i - 1] or m[i] < m[i + 1]:
            continue
        if (P[:, i - 1 : i + 2].max(1) > 8 * np.median(P[:, max(0, i - 25) : i + 26], axis=1)).mean() < 0.8:
            continue  # nur manchmal da: eher Stimme als Brummen
        x, y, z = np.log(m[i - 1 : i + 2])
        T.append((i + 0.5 * (x - z) / (x - 2 * y + z)) * 44100 / 8192)
    return T[:12]


def ohne_brummen(a, T):
    """Dauertöne schmal herausfiltern. Der Rest der Stimme bleibt"""
    if not T or len(a) < 2048:
        return a
    n = len(a) + 44100
    f = np.fft.rfftfreq(n, 1 / 44100)
    g = np.ones(len(f))
    for t in T:
        g *= 1 - 0.99 * np.exp(-(((f - t) / 2.2) ** 2))
    return np.fft.irfft(np.fft.rfft(a, n) * g, n)[: len(a)].astype(np.float32)


def daempfung(s):
    """Wie weit Rauschen abgesenkt wird, als Faktor"""
    return 10 ** (-s['rausch'] / 20) if s else 1.0


def _k(a, r=44100):
    """K-Bewertung nach ITU-R BS.1770"""
    K = np.tan(np.pi * 1681.974450955533 / r)
    Q = 0.7071752369554196
    V = 10 ** (3.999843853973347 / 20)
    W = V**0.4996667741545416
    n = 1 + K / Q + K * K
    hoehen = (
        ((V + W * K / Q + K * K) / n, 2 * (K * K - V) / n, (V - W * K / Q + K * K) / n),
        (1.0, 2 * (K * K - 1) / n, (1 - K / Q + K * K) / n),
    )
    K = np.tan(np.pi * 38.13547087602444 / r)
    Q = 0.5003270373238773
    n = 1 + K / Q + K * K
    tiefen = ((1.0, -2.0, 1.0), (1.0, 2 * (K * K - 1) / n, (1 - K / Q + K * K) / n))
    return falte(a, antwort((hoehen, tiefen)))


def lautheit(a):
    """Lautheit in LUFS nach ITU-R BS.1770"""
    y = _k(np.asarray(a, float))
    b, h = 17640, 4410
    if len(y) < b:
        return -70.0
    c = np.concatenate([[0], np.cumsum(y * y)])
    z = (c[b::h] - c[:-b:h][: len(c[b::h])]) / b
    L = lambda z: -0.691 + 10 * np.log10(z + 1e-12)
    z = z[L(z) > -70]
    if not len(z):
        return -70.0
    z = z[L(z) > L(z.mean()) - 10]
    return float(L(z.mean()))


def ausgleich(a, s):
    """Verstärkung in dB je Terz: Wo die Stimme dumpf oder scharf ist, ein Stück in Richtung üblicher Sprache"""
    P = np.abs(_stft(a)) ** 2
    l = P.sum(1)
    P = P[l > np.percentile(l, 95) * 0.02].mean(0)
    f = np.fft.rfftfreq(FENSTERLAENGE, 1 / 44100)
    T = np.array(
        [10 * np.log10(np.interp(np.linspace(t / 1.122, t * 1.122, 9), f, P).mean() * t + 1e-15) for t in TERZ]
    )
    k = (TERZ >= 200) & (TERZ <= 5000)
    d = (ZIEL - ZIEL[k].mean()) - (T - T[k].mean())
    d = gaussian_filter1d(d, 1.3, mode='nearest') * s['eq']
    d += 1.5 * np.exp(-((np.log2(TERZ / 3200) / 0.8) ** 2))
    return np.clip(d, -s['eqmax'], np.where(TERZ > 6000, 2, s['eqmax']))


def veredle(a, s):
    """Klarheit, Zischlaute, Atmer und Lautstärke einer Stimme"""
    if not s or len(a) < 44100 or np.abs(a).max() < 1e-3:
        return a
    n = len(a)
    y = hochpass(a, 75, 44100)
    d = ausgleich(y, s)
    f = np.fft.rfftfreq(FENSTERLAENGE, 1 / 44100)
    g = 10 ** (np.interp(np.log2(np.maximum(f, 20)), np.log2(TERZ), d) / 20)
    if s.get('weich'):
        d = np.interp(np.log2(np.maximum(f, 20)), np.log2([k for k, _ in WEICH]), [v for _, v in WEICH])
        g = g * 10 ** (d * s['weich'] / 20)
    X = _stft(y) * g
    # Zischlaute: Höhen nur dort zurücknehmen, wo sie gerade herausstechen
    P = np.abs(X) ** 2
    h = (f >= 4800) & (f <= 11000)
    m = (f >= 300) & (f < 4000)
    eh = 10 * np.log10(P[:, h].sum(1) + 1e-9)
    ges = 10 * np.log10(P[:, m | h].sum(1) + 1e-9)
    laut = ges > np.percentile(ges, 95) - 30
    ref = np.percentile(ges[laut], 70) if laut.any() else 0
    zu = np.clip((eh - (ref - 9)) * 0.6, 0, 8) * s.get('zisch', 1)
    zu = gaussian_filter1d(maximum_filter1d(zu, 3), 1.2)
    X *= 10 ** (-zu[:, None] * np.clip((f - 3800) / 1200, 0, 1) / 20)
    y = _istft(X, n).astype(float)
    # Lautstärke ausgleichen: laute Silben etwas leiser, Atmer und Pausen auch
    q = np.sqrt(uniform_filter1d(y * y, 1323) + 1e-12)[::220]
    p = 20 * np.log10(q)
    ref = np.percentile(p[p > np.percentile(p, 95) - 25], 60)
    zu = np.clip((p - ref + 4) * (1 - 1 / s['komp']), 0, 9)
    zu = gaussian_filter1d(maximum_filter1d(zu, 3), 4)
    lang = maximum_filter1d(p, 25)
    zu += gaussian_filter1d(np.clip((ref - 27 - lang) * 0.8, 0, s['atem']), 6)
    y *= 10 ** (
        -np.interp(np.arange(n), np.arange(len(zu)) * 220, zu) / 20
    )  # lang: 60 ms Vorlauf und Nachlauf, damit Wortenden bleiben
    for _ in range(2):
        y *= 10 ** ((s.get('laut', LAUT) - lautheit(y)) / 20)
        y = _grenze(y)
    return y.astype(np.float32)


def _grenze(y, oben=10 ** (-1.5 / 20)):
    """Spitzen abfangen, bevor es übersteuert"""
    z = np.maximum(1, maximum_filter1d(np.abs(y), 441) / oben)
    return y if z.max() <= 1 else y / uniform_filter1d(maximum_filter1d(z, 221), 221)


# ---- Messen und selbst einstellen ----
def messe(a):
    """Zahlen, an denen man den Klang ablesen kann: Lautheit, Spitze, Abstand der Stimme zum Rauschen, Schwankung der Lautstärke"""
    n = len(a) // 441
    p = 20 * np.log10(np.sqrt((a[: n * 441].reshape(n, 441) ** 2).mean(1)) + 1e-6)
    hoch = np.percentile(p, 95)
    st = p[p > hoch - 25]
    ruhe = p[p < hoch - 20]
    return {
        'lautheit': round(lautheit(a), 1),
        'spitze': round(float(20 * np.log10(max(1e-6, float(np.abs(a).max())))), 1),
        'abstand': round(float(hoch - (np.median(ruhe) if len(ruhe) > 20 else np.percentile(p, 3))), 1),
        'schwankung': round(float(np.percentile(st, 90) - np.percentile(st, 25)), 1),
    }


def verlauf(a):
    """Mittleres Klangbild je Terz in dB, für die Kurven vorher und nachher"""
    P = np.abs(_stft(a)) ** 2
    l = P.sum(1)
    P = P[l > np.percentile(l, 95) * 0.02].mean(0)
    f = np.fft.rfftfreq(FENSTERLAENGE, 1 / 44100)
    return [
        round(float(10 * np.log10(np.interp(np.linspace(t / 1.122, t * 1.122, 9), f, P).mean() * t + 1e-12)), 1)
        for t in TERZ
    ]


def vorschlag(a):
    """Passende Einstellwerte aus dem unbearbeiteten Ton ablesen, nach festen Regeln: ({Werte}, [Begründungen])"""
    m = messe(a)
    T = np.array(verlauf(a))
    k = (TERZ >= 200) & (TERZ <= 5000)
    d = (ZIEL - ZIEL[k].mean()) - (T - T[k].mean())
    ab = float(np.sqrt((d[k] ** 2).mean()))
    z = float(-d[(TERZ >= 5000) & (TERZ <= 10000)].mean())
    L = []
    r = int(round(min(26, max(0, (68 - m['abstand']) * 0.9))))  # 68 dB Abstand: auch mit Kopfhörern kaum noch zu hören
    e = round(min(1, max(0.25, ab / 7)), 2)
    c = round(1.4 + min(1, max(0, (m['schwankung'] - 10) / 10)) * 1.6, 1)
    zi = round(min(1.8, max(0.4, 1 + z / 8)), 1)
    L.append(
        'Es rauscht kaum, die Rauschunterdrückung bleibt aus.'
        if r < 3
        else f'Rauschen {"deutlich" if r > 22 else "etwas"} leiser gemacht ({r} dB).'
    )
    L.append(
        'Der Klang war schon ausgewogen, nur leicht angepasst.'
        if ab < 2.5
        else (
            'Dumpfen Klang aufgehellt.'
            if d[(TERZ >= 2000) & (TERZ <= 5000)].mean() > 0
            else 'Scharfen Klang abgemildert.'
        )
    )
    if zi > 1.2:
        L.append('Scharfe Zischlaute gezähmt.')
    if c > 1.9:
        L.append('Laute und leise Stellen angeglichen.')
    L.append(f'Lautstärke von {m["lautheit"]:.0f} auf {LAUT:.0f} LUFS gebracht, das ist bei Sprache im Netz üblich.')
    return {'rausch': r, 'eq': e, 'zisch': zi, 'komp': c, 'atem': 12 if r > 14 else 9, 'laut': LAUT}, L


_B = np.geomspace(90, 12000, 97)


def spektrum(a):
    """Spektrogramm für die Zeitleiste: 96 Tonhöhen-Bänder je 10 ms als Bytes (0 = still, 255 = laut)"""
    n = max(1, len(a) // 441)
    b = np.pad(np.asarray(a, np.float32), (FENSTERLAENGE // 2, FENSTERLAENGE))
    f = np.lib.stride_tricks.sliding_window_view(b, FENSTERLAENGE)[::441][:n]
    X = np.abs(_frequenzen(f, np.hanning(FENSTERLAENGE), 2048)) ** 2
    c = np.concatenate([np.zeros((len(X), 1)), np.cumsum(X, 1, dtype=np.float64)], 1)
    q = _B / 44100 * 2048
    i = np.floor(q).astype(int)
    r = q - i
    C = c[:, i] * (1 - r) + c[:, i + 1] * r
    d = 10 * np.log10(np.maximum(C[:, 1:] - C[:, :-1], 0) / np.diff(q) + 1e-9)
    return np.clip((d + 32) * 255 / 62, 0, 255).astype(np.uint8).tobytes()

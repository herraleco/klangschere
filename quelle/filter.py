# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Die Filter für die Tonbearbeitung, nur mit numpy. Sie rechnen wie die gleichnamigen Funktionen aus SciPy.
Ohne SciPy ist die Exe nicht einmal halb so groß."""

import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np

KERNE = max(1, min(4, (os.cpu_count() or 2) // 2))
POOL = ThreadPoolExecutor(KERNE)


def verteile(f, n):
    """f(von, bis) für n Zeilen auf mehrere Prozessorkerne verteilen"""
    g = np.linspace(0, n, min(KERNE, max(1, n // 64)) + 1).astype(int)
    if len(g) == 2:
        f(0, n)
    else:
        list(POOL.map(f, g[:-1], g[1:]))


# ---- Gleitende Fenster. Am Rand wird das Signal gespiegelt ----
def _bloecke(x, breite):
    """Signal mit gespiegelten Rändern, in Zeilen der Länge breite und mit der Zahl der aufgefüllten Werte am Ende"""
    p = np.pad(x, (breite // 2, breite - 1 - breite // 2), 'symmetric')
    return p, -len(p) % breite


def maximum_filter1d(x, breite):
    """Größter Wert im Fenster (van Herk): je Block von vorn und von hinten, das Fenster liegt immer über höchstens zwei Blöcken"""
    p, rest = _bloecke(np.asarray(x), breite)
    b = np.pad(p, (0, rest), 'edge').reshape(-1, breite)
    vorn = np.maximum.accumulate(b, 1).reshape(-1)
    hinten = np.maximum.accumulate(b[:, ::-1], 1)[:, ::-1].reshape(-1)
    return np.maximum(hinten[: len(x)], vorn[breite - 1 : breite - 1 + len(x)])


def uniform_filter1d(x, breite):
    """Mittelwert im Fenster. Gleiche Einteilung wie beim Maximum, damit sich bei langen Aufnahmen keine Rundungsfehler aufsummieren"""
    x = np.asarray(x)
    p, rest = _bloecke(x, breite)
    b = np.pad(p, (0, rest)).reshape(-1, breite).astype(np.float64)
    vorn = np.cumsum(b, 1)
    vorn[:, -1] = 0  # hier deckt der Block das ganze Fenster ab, er steckt schon in hinten
    hinten = np.cumsum(b[:, ::-1], 1)[:, ::-1].reshape(-1)
    y = (hinten[: len(x)] + vorn.reshape(-1)[breite - 1 : breite - 1 + len(x)]) / breite
    return y.astype(x.dtype) if x.dtype == np.float32 else y


def gaussian_filter1d(x, sigma, axis=-1, mode='reflect'):
    """Glätten mit einer Glockenkurve"""
    x = np.moveaxis(np.asarray(x), axis, 0)
    r = int(4 * sigma + 0.5)
    w = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    w /= w.sum()
    p = np.pad(x, [(r, r)] + [(0, 0)] * (x.ndim - 1), 'edge' if mode == 'nearest' else 'symmetric')
    n = len(x)
    y = w[r] * p[r : r + n].astype(np.float64)
    for k in range(r):
        y += w[k] * (p[k : k + n] + p[2 * r - k : 2 * r - k + n])
    return np.moveaxis(y.astype(x.dtype) if x.dtype == np.float32 else y, 0, axis)


# ---- Hochpass und Lautheitsfilter ----
def falte(x, h):
    """x mit h filtern, stückweise über die schnelle Fourier-Transformation. Rückgabe so lang wie x"""
    x = np.asarray(x, np.float64)
    g = 1 << max(15, (2 * len(h)).bit_length())
    s = g - len(h) + 1
    H = np.fft.rfft(h, g)
    aus = np.zeros(len(x) + g)
    for a in range(0, len(x), s * 16):
        n = min(16, -(-(len(x) - a) // s))
        b = np.zeros((n, s))
        t = x[a : a + n * s]
        b.reshape(-1)[: len(t)] = t
        for i, y in enumerate(np.fft.irfft(np.fft.rfft(b, g, axis=1) * H, g, axis=1)):
            aus[a + i * s : a + i * s + g] += y
    return aus[: len(x)]


@lru_cache(16)
def antwort(stufen, n=16384):
    """Was hintereinandergeschaltete Filter aus einem einzelnen Klick machen. Nach n Werten ist davon nichts mehr übrig.
    stufen: ((b0, b1, b2), (1, a1, a2)), …"""
    x = [1.0] + [0.0] * (n - 1)
    for (b0, b1, b2), (_, a1, a2) in stufen:
        z1 = z2 = 0.0
        y = []
        for v in x:
            w = b0 * v + z1
            z1 = b1 * v - a1 * w + z2
            z2 = b2 * v - a2 * w
            y.append(w)
        x = y
    return np.array(x)


def hochpass(x, frequenz, rate):
    """Tiefes Rumpeln entfernen, ohne den Ton zu verschieben: Butterworth 2. Ordnung, einmal vorwärts und einmal rückwärts"""
    x = np.asarray(x, np.float64)
    k = np.tan(np.pi * frequenz / rate)
    n = 1 + k * np.sqrt(2) + k * k
    h = antwort((((1 / n, -2 / n, 1 / n), (1.0, 2 * (k * k - 1) / n, (1 - k * np.sqrt(2) + k * k) / n)),))
    r = 9
    y = np.concatenate([2 * x[0] - x[r:0:-1], x, 2 * x[-1] - x[-2 : -r - 2 : -1]])
    for _ in range(2):  # der erste Wert gilt als schon immer dagewesen, dann knackt es am Anfang nicht
        y = falte(y - y[0], h)[::-1]
    return y[r:-r]


# ---- Rauschunterdrückung ----
@lru_cache(1)
def _expint_tafel():
    """exp(E1(v) / 2) als Tafel über ln v. E1 ist das Exponentialintegral"""
    l = np.linspace(np.log(1e-6), np.log(1e4), 40001)
    v = np.exp(l)
    e = np.zeros_like(v)
    k = v <= 2
    t = np.ones(k.sum())
    s = np.zeros(k.sum())
    for i in range(1, 40):  # Reihe für kleine v
        t = t * -v[k] / i
        s -= t / i
    e[k] = -np.euler_gamma - l[k] + s
    g = v[~k]
    b = np.zeros_like(g)
    for i in range(120, 0, -1):  # Kettenbruch für große v
        b = i / (1 + i / (g + b))
    e[~k] = np.exp(-g) / (g + b)
    return l, np.exp(0.5 * e)


def exp_halbes_e1(v):
    """exp(E1(v) / 2) für v von 1e-6 bis 1e4"""
    return np.interp(np.log(v), *_expint_tafel())

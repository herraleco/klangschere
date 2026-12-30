# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tonkurve eines Satzes messen und verbiegen (TD-PSOLA): Der Ton wird in einzelne Stimmschwingungen zerlegt und enger oder weiter
wieder zusammengesetzt. Klangfarbe und Wörter bleiben, nur Tonhöhe und Tempo ändern sich. Ohne Änderung kommt genau das Original heraus."""

import numpy as np

HOP = 0.01
LANG = 60
MESSUNG = 2  # Nummer erhöhen, wenn sich die Messung ändert: gespeicherte Kurven werden dann neu berechnet


def analyse(a, r):
    """{'hz': [Tonhöhe je 10 ms oder None], 'mitte': Hz, 'ende': Halbtöne am Satzende gegenüber der Mitte, 'welle': [0..100 je 10 ms]}"""
    import soxr, tonhoehe

    a = np.asarray(a, np.float32)
    n = int(np.ceil(len(a) / r / HOP))
    f = np.full(n, np.nan)
    if (
        r * 0.2 < len(a) <= r * LANG
    ):  # bei sehr langen Stücken lohnt sich die Tonkurve nicht, die Oberfläche blendet sie dort aus
        y = soxr.resample(a, r, 16000)
        g = tonhoehe.pyin(y)
        m = min(n, len(g))
        f[:m] = g[:m]
    s = int(r * HOP)
    w = np.abs(np.pad(a, (0, n * s - len(a)) if n * s > len(a) else (0, 0))[: n * s]).reshape(n, s).max(1)
    f[w < max(0.004, np.percentile(w, 90) * 0.04)] = np.nan  # Stille hat keine Tonhöhe
    f = glatt(f)
    v = f[~np.isnan(f)]
    mitte = float(np.median(v)) if len(v) >= 10 else None
    ende = round(float(np.median(12 * np.log2(v[-12:] / mitte))), 1) if len(v) >= 25 else None
    return {
        'messung': MESSUNG,
        'hz': [None if np.isnan(x) else round(float(x), 1) for x in f],
        'mitte': mitte and round(mitte, 1),
        'ende': ende,
        'welle': [int(x) for x in np.minimum(100, w * 110)],
    }


def glatt(f):
    """Einzelne Oktavsprünge und winzige stimmhafte Inseln der Messung entfernen"""
    f = f.copy()
    v = ~np.isnan(f)
    if v.sum() < 10:
        return f
    m = np.median(f[v])
    i = 0
    n = len(f)
    while i < n:
        if not v[i]:
            i += 1
            continue
        j = i + 1
        while j < n and v[j] and abs(12 * np.log2(f[j] / f[j - 1])) < 5:
            j += 1
        if j - i < 4 or (j - i < 8 and abs(12 * np.log2(np.median(f[i:j]) / m)) > 9):
            f[i:j] = np.nan
        i = j
    return f


def verlauf(A, k):
    """Verschiebung in Halbtönen je 10 ms aus den Reglern k: lage, melodie (1 = wie gesprochen), ende (Halbtöne dazu), punkte [[Sekunde, Halbtöne]]"""
    n = len(A['hz'])
    t = np.arange(n) * HOP
    d = np.full(n, float(k.get('lage', 0)))
    hz = np.array([np.nan if x is None else x for x in A['hz']], float)
    v = np.where(~np.isnan(hz))[0]
    if len(v) and A['mitte']:
        st = np.interp(np.arange(n), v, 12 * np.log2(hz[v] / A['mitte']))
        w = np.hanning(9)
        w /= w.sum()
        st = np.convolve(np.pad(st, 4, 'edge'), w, 'valid')
        d += (float(k.get('melodie', 1)) - 1) * np.clip(st, -9, 9)
        e = v[-1] * HOP
        l = min(0.45, max(0.18, e * 0.35))
        x = np.clip((t - (e - l)) / (l * 0.75), 0, 1)
        d += float(k.get('ende', 0)) * x * x * (3 - 2 * x)
    P = sorted(k.get('punkte') or [])
    if P:
        d += np.interp(t, [p[0] for p in P], [p[1] for p in P])
    return np.clip(d, -14, 14)


def neutral(k):
    """Verändern die Regler überhaupt etwas?"""
    return not k or (
        not k.get('lage')
        and k.get('melodie', 1) == 1
        and not k.get('ende')
        and k.get('tempo', 1) == 1
        and k.get('form', 1) == 1
        and not k.get('rau')
        and not any(p[1] for p in k.get('punkte') or [])
    )


def marken(a, r, hz):
    """Stimmschwingungen finden: (Stellen, stimmhaft?)"""
    n = len(a)
    M = [0]
    S = [False]
    u = int(r * 0.005)
    H = lambda i: hz[min(len(hz) - 1, int(i / r / HOP))]
    i = 0
    while True:
        f = H(i)
        if f is None:
            j = i + u
            s = False
        else:
            p = int(r / f)
            s = True
            if not S[-1]:
                q = a[i : i + int(p * 1.2)]
                j = i + (int(np.argmax(np.abs(q))) if len(q) else p)
                j = max(j, i + u // 2)
            else:  # nächste Schwingung dort, wo die Welle der letzten am ähnlichsten sieht
                h = p // 2
                lo = i + int(p * 0.8)
                hi = i + int(p * 1.25)
                if i - h < 0 or hi + h >= n:
                    j = i + p
                else:
                    q = np.lib.stride_tricks.sliding_window_view(a[lo - h : hi + h], 2 * h)
                    z = a[i - h : i + h]
                    c = q @ z / np.sqrt((q * q).sum(1) * (z * z).sum() + 1e-9)
                    j = lo + int(np.argmax(c - 0.15 * np.abs(np.arange(len(c)) + lo - i - p) / p))
        if j >= n - 1:
            break
        M.append(j)
        S.append(s)
        i = j
    M.append(n - 1)
    S.append(False)
    return np.array(M), np.array(S)


def biege(a, r, A, k):
    """Tonhöhe und Tempo nach den Reglern verändern. form: Klangfarbe (über 1 heller und kleiner, unter 1 dunkler und größer), rau: 0 bis 1"""
    if neutral(k):
        return np.asarray(a, np.float32)
    a = np.asarray(a, np.float32)
    M, S = marken(a, r, A['hz'])
    d = verlauf(A, k)
    tempo = min(1.6, max(0.6, float(k.get('tempo', 1))))
    form = float(k.get('form', 1))
    rau = float(k.get('rau', 0))
    zufall = np.random.default_rng(1)
    if form > 1:  # was beim Stauchen über die höchste Frequenz rutschen würde, vorher wegnehmen
        F = np.fft.rfft(a, len(a) + 4096)
        f = np.fft.rfftfreq(len(a) + 4096, 1 / r)
        a = np.fft.irfft(F * np.clip((r / 2 / form - f) / 600, 0, 1), len(a) + 4096)[: len(a)].astype(np.float32)
    zahl = 0
    n = int(len(a) / tempo)
    aus = np.zeros(n + r // 5, np.float32)
    D = np.diff(M)
    t = 0.0
    j = 0
    while t < n:
        x = t * tempo
        while j < len(M) - 2 and abs(M[j + 1] - x) <= abs(M[j] - x):
            j += 1
        l = D[j - 1] if j else D[0]
        e = D[min(j, len(D) - 1)]
        m = M[j]
        q = 2 ** (d[min(len(d) - 1, int(m / r / HOP))] / 12) if S[j] else 1.0
        L = min(l, m)
        R = min(e, len(a) - m)
        g = a[m - L : m + R] * np.concatenate(
            [0.5 - 0.5 * np.cos(np.pi * np.arange(l - L, l) / l), 0.5 + 0.5 * np.cos(np.pi * np.arange(R) / e)]
        ).astype(np.float32)
        if form != 1:  # Schwingung strecken oder stauchen: Die Resonanzen wandern, die Tonhöhe bleibt
            v = int(L / form)
            p = np.arange(-v, int(max(1, R) / form)) * form + L
            i = np.clip(p.astype(int), 1, max(1, len(g) - 3))
            if len(g) > 4:  # kubisch zwischen den Werten lesen, sonst klingt es dumpf
                x = (p - i).astype(np.float32)
                w, y, z, u = g[i - 1], g[i], g[i + 1], g[i + 2]
                g = y + 0.5 * x * (z - w + x * (2 * w - 5 * y + 4 * z - u + x * (3 * (y - z) + u - w)))
                g *= form**0.5
                L = v
        o = int(round(t)) - L
        if rau and S[j]:  # jede zweite Schwingung leiser und etwas verschoben, das klingt rau
            zahl += 1
            g = g * (1 - 0.6 * rau * (zahl % 2))
            o += int(zufall.normal() * 0.02 * rau * l)
        v = max(0, -o)
        g = g[v:]
        o += v
        b = min(len(g), len(aus) - o)
        if b > 0:
            aus[o : o + b] += g[:b] * (q**-0.5)
        u = e / q
        if form != 1 and not S[j]:
            u *= zufall.uniform(0.7, 1.3)  # sonst summen Zischlaute
        t += max(16, u)
    return aus[:n]

# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tonhöhe messen (pYIN nach Mauch und Dixon 2014), nur mit numpy. Rechnet wie librosa.pyin (ISC-Lizenz, Copyright librosa-Entwickler),
kommt aber ohne librosa und numba aus: Die App wird dadurch viel kleiner und startet schneller."""

import numpy as np
from numpy.fft import rfft, irfft


def _band(n, h):
    """Übergänge zwischen Tonhöhen: log-Wahrscheinlichkeit von Zeile j+d nach j, je Abstand d = -h..h"""
    w = 1 - np.abs(np.arange(-h, h + 1)) / (h + 1)
    i = np.arange(n)[:, None] + np.arange(-h, h + 1)
    ok = (i >= 0) & (i < n)
    summe = np.array([w[(np.arange(-h, h + 1) + k >= 0) & (np.arange(-h, h + 1) + k < n)].sum() for k in range(n)])
    with np.errstate(divide='ignore'):
        return np.clip(i, 0, n - 1), np.where(ok, np.log(w / summe[np.clip(i, 0, n - 1)]), -1e9)


def pyin(y, fmin=60.0, fmax=420.0, sr=16000, rahmen=1600, hop=160, ohne=0.05):
    """Tonhöhe je Schritt in Hz, NaN wo keine Stimme schwingt"""
    y = np.pad(np.asarray(y, np.float32), rahmen // 2)
    X = np.lib.stride_tricks.sliding_window_view(y, rahmen)[::hop]
    lo = int(sr // fmax)
    hi = min(int(np.ceil(sr / fmin)), rahmen - 1)
    L = len(X)
    NF = 1 << (2 * rahmen - 2).bit_length()
    d = np.empty((L, hi - lo + 1), np.float64)
    for a in range(0, L, 2000):  # in Blöcken, damit lange Aufnahmen nicht den Speicher füllen
        x = X[a : a + 2000]
        ac = irfft(np.abs(rfft(x.astype(np.float64), NF, axis=1)) ** 2, NF, axis=1)[:, : hi + 1]
        e = np.cumsum(x.astype(np.float64) ** 2, axis=1)[:, :hi]
        q = np.maximum(2 * (ac[:, :1] - ac[:, 1:]) - e, 0)
        m = np.cumsum(q, axis=1) / np.arange(1, hi + 1)
        d[a : a + 2000] = q[:, lo - 1 :] / (m[:, lo - 1 :] + 1.2e-38)
    sh = np.zeros_like(d)
    A = d[:, 2:] + d[:, :-2] - 2 * d[:, 1:-1]
    B = (d[:, 2:] - d[:, :-2]) / 2
    g = np.abs(B) < np.abs(A)
    sh[:, 1:-1][g] = -B[g] / A[g]
    T = np.linspace(0, 1, 101)
    bp = np.diff(1 - (1 - T) ** 19 - 19 * T * (1 - T) ** 18)  # Betaverteilung mit a = 2, b = 18
    hs = 10
    n = int(np.floor(12 * hs * np.log2(fmax / fmin))) + 1
    O = np.zeros((L, n + 1))
    tal = np.zeros(d.shape, bool)
    tal[:, 1:-1] = (d[:, 1:-1] < d[:, :-2]) & (d[:, 1:-1] <= d[:, 2:])
    tal[:, -1] = d[:, -1] < d[:, -2]
    tal[:, 0] = d[:, 0] < d[:, 1]
    for t in range(L):
        k = np.nonzero(tal[t])[0]
        if not len(k):
            continue
        h = d[t, k]
        u = h[:, None] < T[1:]
        p = np.cumsum(u, 0) - 1
        N = u.sum(0)
        pr = np.where(u, (1 - np.exp(-2)) * np.exp(-2.0 * p) / (1 - np.exp(-2.0 * np.maximum(N, 1))), 0) @ bp
        m = int(np.argmin(h))
        pr[m] += ohne * bp[: int((~u[m]).sum())].sum()
        v = pr > 0
        O[t, np.clip(np.round(12 * hs * np.log2(sr / (lo + k[v] + sh[t, k[v]]) / fmin)), 0, n).astype(int)] = pr[v]
    O = O[:, :n]
    da = np.clip(O.sum(1), 0, 1)
    V = np.log(O + 2.3e-308)
    U = np.log((1 - da) / n + 2.3e-308)
    I, W = _band(n, round(35.92 * 12 * hop / sr) * hs // 2)
    r = np.arange(n)
    bl, we = np.log(0.99), np.log(0.01)
    v = V[0] - np.log(2 * n)
    s = np.full(n, U[0] - np.log(2 * n))
    Z = np.zeros((L, 2 * n), np.int32)
    for t in range(1, L):  # Viterbi: der wahrscheinlichste zusammenhängende Verlauf
        a = v[I] + W
        b = s[I] + W
        ka = a.argmax(1)
        kb = b.argmax(1)
        ma = a[r, ka]
        mb = b[r, kb]
        ia = I[r, ka]
        ib = I[r, kb] + n
        x, z = ma + bl, mb + we
        Z[t, :n] = np.where(x >= z, ia, ib)
        v = np.maximum(x, z) + V[t]
        x, z = ma + we, mb + bl
        Z[t, n:] = np.where(x >= z, ia, ib)
        s = np.maximum(x, z) + U[t]
    w = np.zeros(L, int)
    w[-1] = int(np.argmax(np.concatenate([v, s])))
    for t in range(L - 2, -1, -1):
        w[t] = Z[t + 1, w[t + 1]]
    return np.where(w < n, fmin * 2 ** ((w % n) / (12 * hs)), np.nan)

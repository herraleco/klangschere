# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ton-Helfer für die Klangschere: Tondateien lesen, Text in Sätze teilen, Stücke mit Pausen zusammensetzen, MP4 vertonen.
Beim Vertonen bleibt das Bild unverändert (kein neues Kodieren): Die Datei wird kopiert und bekommt eine neue Tonspur."""

import os, re, struct, shutil, time, wave
import numpy as np
from umgebung import powershell
from weiche import Meldung

HZ = 44100


def Fehler(t):
    """Meldung für die Oberfläche"""
    return Meldung(400, t)


# ---- Text ----
KURZ = r'(?:\b(?:z|d|u|o|s|v|i|n|a)|\b(?:Dr|Nr|Abb|bzw|ca|evtl|ggf|inkl|max|min|Mio|Mrd|Prof|St|Std|Str|Tel|usw|vgl|Kap|Aufg|sog|Fr|Hr|Bsp)|\b[B-Z]|\b\d{1,2})\.$'


def saetze(t):
    """[(Satz, beginnt einen Absatz)]; trennt nicht nach Abkürzungen und Ordnungszahlen"""
    aus = []
    for ab in re.split(r'\n\s*\n', (t or '').strip()):
        teile = re.split(r'(?<=[.!?…])(["“”»«\')]*)\s+', re.sub(r'\s+', ' ', ab.strip()))
        S = []
        neu = True
        for i in range(0, len(teile), 2):
            x = teile[i] + (teile[i + 1] if i + 1 < len(teile) else '')
            if not x:
                continue
            if neu:
                S.append(x)
            else:
                S[-1] += ' ' + x
            neu = not re.search(KURZ, x)
        aus += [(x, i == 0) for i, x in enumerate(S) if re.search(r'\w', x)]
    return aus


# ---- Ton ----
def lies(p):
    """WAV-Datei als Zahlen von -1 bis 1"""
    with wave.open(p, 'rb') as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


MAX = 3 * 3600  # längere Dateien passen nicht sicher in den Speicher


def lade(p):
    """Beliebige Tondatei als Mono-Ton mit 44100 Hz. Was Python nicht kennt (m4a, webm), wandelt Windows um"""
    import soundfile as sf, soxr, tempfile

    try:
        lang = sf.info(p).duration
    except Exception:
        lang = 0
    if lang > MAX:
        raise Fehler('Diese Datei ist länger als 3 Stunden. Das ist zu viel auf einmal, bitte vorher teilen.')
    try:
        a, r = sf.read(p, dtype='float32', always_2d=True)
    except Exception:
        d = tempfile.mkdtemp(prefix='ton')
        w = os.path.join(d, 'um.wav')
        try:
            powershell('wav.ps1', '-Quelle', os.path.abspath(p), '-Wav', w).check_returncode()
            a, r = sf.read(w, dtype='float32', always_2d=True)
        except Exception:
            raise Fehler(
                'In dieser Datei finde ich keinen Ton, den ich lesen kann. Gut gehen WAV, MP3, M4A, FLAC, OGG und MP4.'
            )
        finally:
            shutil.rmtree(d, ignore_errors=True)
    a = a.mean(1)
    return a if r == HZ else soxr.resample(a, r, HZ)


def schreibe(p, a):
    """Ton als WAV-Datei schreiben"""
    with wave.open(p, 'wb') as w:
        w.setparams((1, 2, HZ, 0, 'NONE', ''))
        w.writeframes((np.asarray(a, np.float32).clip(-1, 1) * 32767).astype(np.int16).tobytes())


def pegel(a):
    """Lautstärke je Hundertstelsekunde"""
    f = HZ // 100
    n = len(a) // f
    return np.sqrt((a[: n * f].reshape(n, f) ** 2).mean(1) + 1e-12)


def gleichlaut(a):
    """Gleiche Lautstärke für alle Aufnahmen: gemessen wird nur, wo gesprochen wird"""
    p = pegel(a)
    l = np.sqrt((p[p > np.percentile(p, 95) * 0.25] ** 2).mean())
    return a * min(0.09 / max(1e-4, l), 0.97 / max(1e-4, np.abs(a).max()))


def raumton(a, I, p, sek=20):
    """Rauschen, das wie der stille Raum der Aufnahme klingt. Es füllt die Pausen, sonst wären sie plötzlich totenstill"""
    from filter import falte

    f = HZ // 100
    L = list(zip([0] + [b for _, b in I], [v for v, _ in I] + [len(p)]))
    L = [(v + 12, b - 12) for v, b in L if b - v >= 44]
    if not L:
        return np.zeros(HZ, np.float32)
    v, b = min(L, key=lambda x: np.median(p[x[0] : x[1]]))
    s = a[v * f : b * f]
    n = 1024
    X = np.lib.stride_tricks.sliding_window_view(s, n)[:: n // 2] * np.hanning(n)
    m = np.sqrt((np.abs(np.fft.rfft(X)) ** 2).mean(0))
    k = np.roll(np.fft.irfft(m), n // 2) * np.hanning(n)
    z = falte(np.append(np.random.default_rng(1).normal(size=sek * HZ), np.zeros(n)), k)[(n - 1) // 2 :][: sek * HZ]
    return (z / max(1e-9, z.std()) * min(s.std(), 0.01)).astype(np.float32)


def setze(teile, start=0.0, raum=None):
    """teile: [(Ton, Pause danach)] oder [(Ton, Pause, nahtlos)]: nahtlos heißt, das nächste Stück geht genau hier weiter, also ohne Ein- und Ausblenden. Rückgabe: (Ton, [(Beginn, Ende)] in Sekunden). Zwischen den Stücken liegt Raumton"""
    n = int(start * HZ)
    P = []
    N = [len(x) > 2 and x[2] for x in teile]
    for i, (a, p) in enumerate(x[:2] for x in teile):
        P.append((n, a))
        n += len(a) + (int(max(0, p) * HZ) if i < len(teile) - 1 else 0)
    aus = np.zeros(n, np.float32)
    leer = np.ones(n, np.float32)
    for i, (o, a) in enumerate(P):
        m = min(len(a) // 2, HZ // 100)
        h = np.ones(len(a), np.float32)
        if m and not (i and N[i - 1]):
            h[:m] = np.linspace(0, 1, m)
        if m and not N[i]:
            h[-m:] = np.linspace(1, 0, m)
        aus[o : o + len(a)] += a * h
        leer[o : o + len(a)] = 1 - h
    if raum is not None and len(raum):
        aus += np.resize(raum, n) * leer
    return aus, [(o / HZ, (o + len(a)) / HZ) for o, a in P]


# ---- MP4 ----
u16 = lambda x: struct.pack('>H', x)
u32 = lambda x: struct.pack('>I', x)
u64 = lambda x: struct.pack('>Q', x)


def box(n, *t):
    """Baustein einer MP4-Datei: Länge, Name, Inhalt"""
    b = b''.join(t)
    return u32(8 + len(b)) + n.encode('latin1') + b


def voll(n, *t, v=0, fl=0):
    """MP4-Baustein mit Fassung und Kennzeichen"""
    return box(n, u32(v << 24 | fl), *t)


MATRIX = b''.join(u32(x) for x in (0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000))


def kinder(b, a=0, e=None):
    """Bausteine einer MP4-Datei der Reihe nach"""
    e = len(b) if e is None else e
    while a + 8 <= e:
        n = struct.unpack('>I', b[a : a + 4])[0]
        k = 8
        if n == 1:
            n = struct.unpack('>Q', b[a + 8 : a + 16])[0]
            k = 16
        if n == 0:
            n = e - a
        if n < k:
            break
        yield b[a + 4 : a + 8].decode('latin1'), a + k, min(e, a + n), a
        a += n


def suche(b, pfad, a=0, e=None):
    """Baustein über seinen Weg finden, zum Beispiel moov, trak"""
    for n, x, y, _ in kinder(b, a, e):
        if n == pfad[0]:
            if len(pfad) == 1:
                return x, y
            r = suche(b, pfad[1:], x, y)
            if r:
                return r


def oberste(p):
    """[(Name, Beginn, Länge)] der obersten Ebene, ohne die ganze Datei zu lesen"""
    g = os.path.getsize(p)
    aus = []
    a = 0
    with open(p, 'rb') as f:
        while a + 8 <= g:
            f.seek(a)
            k = f.read(16)
            n = struct.unpack('>I', k[:4])[0]
            if n == 1 and len(k) == 16:
                n = struct.unpack('>Q', k[8:])[0]
            if n == 0:
                n = g - a
            if n < 8:
                break
            aus.append((k[4:8].decode('latin1'), a, n))
            a += n
    return aus


def kopf(p):
    """(moov-Inhalt, Beginn, Bildspuren); Fehler mit verständlichem Text, wenn die Datei nicht passt"""
    B = oberste(p)
    m = [x for x in B if x[0] == 'moov']
    if not m:
        raise Fehler('Das ist keine lesbare MP4- oder MOV-Datei. Bitte das Video als MP4 speichern.')
    if any(x[0] == 'moof' for x in B):
        raise Fehler(
            'Dieses MP4 ist in Stücken gespeichert (fragmentiert). Bitte in einem Videoprogramm noch einmal als normales MP4 speichern.'
        )
    _, a, n = m[0]
    with open(p, 'rb') as f:
        f.seek(a)
        b = f.read(n)
    b = b[16:] if struct.unpack('>I', b[:4])[0] == 1 else b[8:]
    S = []
    for t, x, y, _ in kinder(b):
        if t == 'trak':
            h = suche(b, ['mdia', 'hdlr'], x, y)
            if h and b[h[0] + 8 : h[0] + 12] == b'vide':
                S.append((x, y))
    if not S:
        raise Fehler('In dieser Datei ist kein Bild.')
    return b, a, S


def dauer(p):
    """Länge einer MP4-Datei in Sekunden"""
    b, _, _ = kopf(p)
    x, _ = suche(b, ['mvhd'])
    s, d = struct.unpack('>IQ', b[x + 20 : x + 32]) if b[x] == 1 else struct.unpack('>II', b[x + 12 : x + 20])
    return d / s


def aac(wav, m4a, kan=1, rate=96000):
    """WAV mit dem eingebauten Windows-Umwandler in AAC, dann die Tonspur auslesen"""
    for _ in range(3):  # bricht selten ab, wenn die alte Datei noch gesperrt ist
        if os.path.exists(m4a):
            os.remove(m4a)
        r = powershell('aac.ps1', '-Wav', wav, '-M4a', m4a, '-Kanaele', str(kan), '-Rate', str(rate))
        if not r.returncode and os.path.exists(m4a) and os.path.getsize(m4a):
            break
        time.sleep(1)
    else:
        raise Fehler('Der Ton ließ sich nicht umwandeln: ' + (r.stdout + r.stderr).decode('cp850', 'ignore')[-300:])
    b = open(m4a, 'rb').read()
    st = ['moov', 'trak', 'mdia', 'minf', 'stbl']
    I = lambda p, k: struct.unpack('>%dI' % k, b[p : p + 4 * k])
    x, y = suche(b, st + ['stsd'])
    entry = b[x + 8 : y]
    hz = I(suche(b, ['moov', 'trak', 'mdia', 'mdhd'])[0] + 12, 1)[0]
    x, _ = suche(b, st + ['stsz'])
    fest, n = I(x + 4, 2)
    gr = [fest] * n if fest else list(I(x + 12, n))
    q = suche(b, st + ['stco'])
    if q:
        co = I(q[0] + 8, I(q[0] + 4, 1)[0])
    else:
        q = suche(b, st + ['co64'])
        k = I(q[0] + 4, 1)[0]
        co = struct.unpack('>%dQ' % k, b[q[0] + 8 : q[0] + 8 + 8 * k])
    x, _ = suche(b, st + ['stsc'])
    m = I(x + 4, 1)[0]
    T = I(x + 8, 3 * m)
    teile = []
    i = 0
    for c, o in enumerate(co, 1):
        for _ in range([T[3 * j + 1] for j in range(m) if T[3 * j] <= c][-1]):
            if i < n:
                teile.append(b[o : o + gr[i]])
                o += gr[i]
                i += 1
    return hz, entry, gr, b''.join(teile)


def vertone(video, wav, ziel, rate=0):
    """Kopiert das Video und ersetzt seine Tonspur durch die WAV-Datei"""
    b, wo, S = kopf(video)
    tmp = ziel + '.teil'
    m4a = os.path.splitext(wav)[0] + '.m4a'
    hz, entry, gr, daten = aac(wav, m4a, 2, rate) if rate else aac(wav, m4a)
    os.remove(m4a)
    mx, my = suche(b, ['mvhd'])
    mv = bytearray(b[mx:my])
    v1 = mv[0] == 1
    skala, lang = struct.unpack('>IQ', mv[20:32]) if v1 else struct.unpack('>II', mv[12:20])
    nr = 1 + max(
        struct.unpack('>I', b[k[0] + (20 if b[k[0]] == 1 else 12) :][:4])[0]
        for k in (suche(b, ['tkhd'], x, y) for x, y in S)
    )
    n = len(gr)
    d = round(n * 1024 * skala / hz)
    lang = max(lang, d)
    if v1:
        mv[24:32] = u64(lang)
    else:
        mv[16:20] = u32(lang)
    mv[-4:] = u32(nr + 1)
    try:
        shutil.copyfile(video, tmp)
        with open(tmp, 'r+b') as f:
            f.seek(wo + 4)
            f.write(b'free')  # altes Inhaltsverzeichnis stilllegen, die Bilddaten bleiben an ihrem Platz
            f.seek(0, 2)
            f.write(u32(8 + len(daten)) + b'mdat')
            o = f.tell()
            f.write(daten)
            je = 43
            C = []
            p = 0
            for i in range(0, n, je):
                C.append(o + p)
                p += sum(gr[i : i + je])
            rest = n % je
            sc = [(1, je)] if n >= je else []
            if rest:
                sc.append((len(C), rest))
            stbl = box(
                'stbl',
                voll('stsd', u32(1), entry),
                voll('stts', u32(1), u32(n), u32(1024)),
                voll('stsc', u32(len(sc)), *[u32(a) + u32(c) + u32(1) for a, c in sc]),
                voll('stsz', u32(0), u32(n), *map(u32, gr)),
                voll('co64', u32(len(C)), *map(u64, C)),
            )
            ton = box(
                'trak',
                voll(
                    'tkhd',
                    u32(0),
                    u32(0),
                    u32(nr),
                    u32(0),
                    u32(d),
                    u32(0),
                    u32(0),
                    u16(0),
                    u16(0),
                    u16(0x100),
                    u16(0),
                    MATRIX,
                    u32(0),
                    u32(0),
                    fl=3,
                ),
                box(
                    'mdia',
                    voll('mdhd', u32(0), u32(0), u32(hz), u32(n * 1024), u16(0x10A5), u16(0)),
                    voll('hdlr', u32(0), b'soun', bytes(12), b'Ton\0'),
                    box('minf', voll('smhd', u32(0)), box('dinf', voll('dref', u32(1), voll('url ', fl=1))), stbl),
                ),
            )
            bild = [
                box('trak', *[b[a:e] for t, _, e, a in kinder(b, x, y) if t != 'tref']) for x, y in S
            ]  # Verweise auf entfernte Spuren fallen weg
            f.write(box('moov', box('mvhd', bytes(mv)), *bild, ton))
        os.replace(tmp, ziel)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

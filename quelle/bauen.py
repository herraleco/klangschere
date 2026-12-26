# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lehrvideo zu einer geschnittenen Aufnahme bauen. Die Bilder zeichnet und kodiert ein unsichtbares Fenster (H.264), den Ton wandelt Windows in AAC, hier wird beides zu einer MP4 zusammengesetzt."""

import json, os, shutil, struct, threading
from urllib.parse import unquote, urlsplit
import fenster, weiche, stimmen_ton as ton


def sprich(s):
    """Text eines Drehbuchs so, wie er gesprochen wird"""
    k = s.split('|')
    s = (k[1] if len(k) > 1 and k[1] else k[0]).replace(' // ', ' ')  # // trennt nur die Untertitel
    for a, b in (
        ('−', 'minus '),
        ('g/cm³', 'Gramm pro Kubikzentimeter'),
        ('g/l', 'Gramm pro Liter'),
        ('cm³', 'Kubikzentimeter'),
        ('1 cm ', 'einem Zentimeter '),
        (' °C', ' Grad Celsius'),
        (' ml', ' Milliliter'),
        (' g ', ' Gramm '),
        (' g.', ' Gramm.'),
        (' g,', ' Gramm,'),
    ):
        s = s.replace(a, b)
    return s


# ---------- MP4 selbst zusammensetzen (eine Bildspur, wahlweise eine Tonspur) ----------
u32 = lambda x: struct.pack('>I', x)
u16 = lambda x: struct.pack('>H', x)


def box(n, *t):
    """Baustein einer MP4-Datei: Länge, Name, Inhalt"""
    b = b''.join(t)
    return u32(8 + len(b)) + n.encode() + b


def voll(n, *t, v=0, fl=0):
    """MP4-Baustein mit Fassung und Kennzeichen"""
    return box(n, u32(v << 24 | fl), *t)


MATRIX = b''.join(u32(x) for x in (0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000))


def spur(nr, ton, skala, delta, n, groessen, offsets, entry, b=0, h=0, keys=None):
    """Beschreibung einer Bild- oder Tonspur für die MP4"""
    D = n * delta
    ms = round(D * 1000 / skala)
    stbl = box(
        'stbl',
        voll('stsd', u32(1), entry),
        voll('stts', u32(1), u32(n), u32(delta)),
        *([voll('stss', u32(len(keys)), *[u32(k) for k in keys])] if keys else []),
        voll('stsc', u32(1), u32(1), u32(1), u32(1)),
        voll('stsz', u32(0), u32(n), *[u32(g) for g in groessen]),
        voll('stco', u32(n), *[u32(o) for o in offsets]),
    )
    kopf = voll('smhd', u32(0)) if ton else voll('vmhd', u32(0), u32(0), fl=1)
    return box(
        'trak',
        voll(
            'tkhd',
            u32(0),
            u32(0),
            u32(nr),
            u32(0),
            u32(ms),
            u32(0),
            u32(0),
            u16(0),
            u16(0),
            u16(0x100 if ton else 0),
            u16(0),
            MATRIX,
            u32(b << 16),
            u32(h << 16),
            fl=3,
        ),
        box(
            'mdia',
            voll('mdhd', u32(0), u32(0), u32(skala), u32(D), u16(0x10A5), u16(0)),
            voll('hdlr', u32(0), b'soun' if ton else b'vide', bytes(12), b'Klangschere\0'),
            box('minf', kopf, box('dinf', voll('dref', u32(1), voll('url ', fl=1))), stbl),
        ),
    ), ms


def mp4(ziel, V, vd, A=None):
    """MP4-Datei aus fertig kodierten Bildern und Ton schreiben"""
    ve = box(
        'avc1',
        bytes(6),
        u16(1),
        bytes(16),
        u16(V['b']),
        u16(V['h']),
        u32(0x480000),
        u32(0x480000),
        u32(0),
        u16(1),
        bytes(32),
        u16(24),
        b'\xff\xff',
        box('avcC', bytes(V['avcc'])),
        box('colr', b'nclx', u16(1), u16(1), u16(1), b'\0'),
    )
    nv = len(V['groessen'])
    fps = V['fps']
    folge = []
    iv = ia = 0
    na = len(A['groessen']) if A else 0
    pv = pa = 0
    while iv < nv or ia < na:  # Bild und Ton verschränkt, damit das Streamen klappt
        if ia >= na or (iv < nv and iv / fps <= ia * 1024 / A['hz']):
            folge.append(('v', pv, V['groessen'][iv]))
            pv += V['groessen'][iv]
            iv += 1
        else:
            folge.append(('a', pa, A['groessen'][ia]))
            pa += A['groessen'][ia]
            ia += 1
    ftyp = box('ftyp', b'isom', u32(512), b'isomiso2avc1mp41')

    def moov(basis):
        o = basis
        ov = []
        oa = []
        for art, _, g in folge:
            (ov if art == 'v' else oa).append(o)
            o += g
        sp, ms = spur(1, False, fps * 512, 512, nv, V['groessen'], ov, ve, V['b'], V['h'], V['keys'])
        S = [sp]
        if A:
            s2, _ = spur(2, True, A['hz'], 1024, na, A['groessen'], oa, A['entry'])
            S.append(s2)
        return box(
            'moov',
            voll(
                'mvhd',
                u32(0),
                u32(0),
                u32(1000),
                u32(ms),
                u32(0x10000),
                u16(0x100),
                bytes(10),
                MATRIX,
                bytes(24),
                u32(len(S) + 1),
            ),
            *S,
        )

    m = moov(0)
    m = moov(len(ftyp) + len(m) + 8)
    daten = b''.join((vd if a == 'v' else A['daten'])[p : p + g] for a, p, g in folge)
    open(ziel, 'wb').write(ftyp + m + u32(8 + len(daten)) + b'mdat' + daten)


def edge(seite, ziel, zeit, lehrdatei):
    """film.html aus dem Drehbuch-Ordner laufen lassen. Lesen darf sie nur dort und unter zeiten/, schreiben nur nach ziel"""
    fertig = threading.Event()
    meld = []

    def rufe(art, u, koerper, bereich):
        n = unquote(urlsplit(u).path).lstrip('/')
        if art == 'POST':
            n = os.path.basename(n)
            if n == 'log':
                meld.append(koerper.decode('utf8'))
            elif n == 'fertig':
                fertig.set()
            else:
                with open(os.path.join(ziel, n), 'wb') as f:
                    f.write(koerper)
            return 200, {}, b''
        try:
            return weiche._antwort(
                weiche.Datei(os.path.join(ziel, 'zeiten.json') if n == 'zeiten/zeiten.json' else lehrdatei(n)), bereich
            )
        except weiche.Meldung as e:
            return e.status, {}, b''

    ok = fenster.rendere(seite, rufe, fertig, zeit)
    return meld + ([] if ok else ['Zeit abgelaufen'])


def aufnahme(pfad, ziel, poster, lehrdatei):
    """Video zu einer geschnittenen Aufnahme. Den Takt gibt die Aufnahme vor: Bilder und Untertitel beginnen dort, wo der Satz auf der Zeitleiste liegt"""
    u = json.load(open(pfad, encoding='utf8'))
    f = u['film']
    d = os.path.join(os.path.dirname(ziel), 'bilder')
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    dauer = u['dauer'] + 0.8
    sz = [None] * len(u['saetze'])
    ende = dauer
    vor = [max([t for T in u['saetze'][:k] for t in T if t is not None], default=0) for k in range(len(sz))]
    for k in range(
        len(sz) - 1, -1, -1
    ):  # von hinten, damit fehlende Sätze und Abschnitte die Zeit des nächsten bekommen
        T = u['saetze'][k]
        da = [t for t in T if t is not None]
        start = ende if not da else 0.0 if not vor[k] else max(da[0] - 0.45, (da[0] + vor[k]) / 2)
        start = 0.0 if k == 0 and da else start
        n = ende + 1
        Z = []
        for t in reversed(T):
            n = t if t is not None else n
            Z.insert(0, n)
        sz[k] = {
            'start': round(start, 3),
            'saetze': Z,
            'ende': round(ende, 3),
            'texte': u['texte'][k],
            'wechsel': u['wechsel'][k],
        }
        ende = start
    if sz[0]['start'] > 0:
        sz[0]['start'] = 0.0
    z = {'dauer': round(dauer, 3), 'szenen': sz}
    p = poster
    z['poster'] = min(dauer - 0.2, sz[p[0]]['start'] + p[1]) if p else min(3, dauer / 2)
    json.dump(z, open(os.path.join(d, 'zeiten.json'), 'w', encoding='utf8'), ensure_ascii=False)
    m = edge(f'film.html?film={f}&zeiten=zeiten/zeiten.json', d, 1500, lehrdatei)
    if m:
        raise RuntimeError('; '.join(m)[:900])
    with open(os.path.join(d, f + '.json')) as h:
        V = json.load(h)
    with open(os.path.join(d, f + '.h264'), 'rb') as h:
        bild = h.read()
    hz, entry, gr, daten = ton.aac(u['ton'], os.path.join(d, 'ton.m4a'))
    mp4(ziel, V, bild, {'hz': hz, 'entry': entry, 'groessen': gr, 'daten': daten})
    shutil.rmtree(d, ignore_errors=True)

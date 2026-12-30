# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mehrspur-Editor, Rechenteil: Spuren mit Clips in Stereo, ohne die Aufnahmen je zu verändern. Der Bauplan (doc) kommt von der Oberfläche (spuren.js),
hier werden Dateien eingelesen, gemischt (abschnittsweise, deshalb sind auch Stunden kein Problem), verbessert und exportiert. Vorhören und Export rechnen mit derselben Funktion mische()."""

import ctypes, gc, os, re, json, time, threading, traceback, random, shutil, hashlib, tempfile, copy, wave
import numpy as np
from filter import gaussian_filter1d, hochpass, maximum_filter1d, uniform_filter1d
import umgebung as um, fenster, werkzeug as wz, stimmen_ton as ton, stimmen_klang as kl, stimme_wandeln as wandeln
from weiche import Meldung, Datei, Roh, weg

HZ = ton.HZ
fehl = wz.fehl
OFFENE_PROJEKTE = {}
SCHLOSS = threading.RLock()
FARBEN = 6
FX = {
    'an': False,
    'rausch': 0,
    'eq': 0,
    'zisch': 0,
    'komp': 1,
    'atem': 0,
    'laut': None,
    'tief': 0,
    'mitte': 0,
    'hoch': 0,
}
GRENZEN = {
    **{k: g for k, g in kl.GRENZEN.items() if k != 'weich'},
    'tief': (-12, 12),
    'mitte': (-12, 12),
    'hoch': (-12, 12),
}


def pfad(pid, *n):
    """Datei im Projektordner"""
    return os.path.join(wz.ordner(pid), *n)


def kennung(v):
    """Eindeutige Kennung mit einem Buchstaben davor"""
    return f'{v}{time.time_ns() // 1000000 % 10**9:x}{random.randrange(4096):03x}'


# ---- Projekt ----
def lies(pid):
    """Projekt laden, danach bleibt es im Speicher"""
    with SCHLOSS:
        if pid not in OFFENE_PROJEKTE:
            f = pfad(pid, 'spuren.json')
            if not os.path.exists(f):
                raise Meldung(404, 'Projekt nicht gefunden.')
            OFFENE_PROJEKTE[pid] = json.load(open(f, encoding='utf8'))
            rette(OFFENE_PROJEKTE[pid])
        return OFFENE_PROJEKTE[pid]


def sichere(d):
    """Projekt speichern: erst in eine neue Datei, dann tauschen, damit nie eine halbe Datei übrig bleibt"""
    with SCHLOSS:
        d['v'] += 1
        d['geaendert'] = time.time()
        f = pfad(d['id'], 'spuren.json')
        with open(f + '.neu', 'w', encoding='utf8') as h:
            json.dump(d, h, ensure_ascii=False)
        um.ersetze(f + '.neu', f)


def spur(name, farbe, **k):
    """Neue leere Spur"""
    return {
        'id': kennung('t'),
        'name': name,
        'farbe': farbe % FARBEN,
        'laut': 0,
        'pan': 0,
        'stumm': False,
        'solo': False,
        'fest': False,
        'ducken': 0,
        'fx': dict(FX),
        'clips': [],
        **k,
    }


def lege_an(name, spuren=()):
    """Neues Projekt mit Ordner anlegen"""
    if not wz.PROJEKTE:
        wz.api_ordner_waehlen({'vorschlag': True})
    name = (name or '').strip()[:60] or 'Projekt ' + time.strftime('%d.%m.%Y %H.%M')
    pid = time.strftime('%Y-%m-%d_%H%M%S_') + f'{random.randrange(1000):03}_spuren'
    os.makedirs(wz.ordner(pid))
    d = {
        'id': pid,
        'art': 'spuren',
        'name': name,
        'v': 0,
        'geaendert': 0,
        'spuren': list(spuren),
        'video': None,
        'quellen': {},
        'marken': [],
        'master': {'laut': 0},
        'skript': '',
    }
    OFFENE_PROJEKTE[pid] = d
    sichere(d)
    return d


def zahl(x, lo, hi, sonst=0.0):
    """Zahl im erlaubten Bereich, bei Unsinn der Ersatzwert"""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return sonst
    return sonst if x != x else min(hi, max(lo, x))


def uebernimm(d, n):
    """Bauplan der Oberfläche prüfen und übernehmen"""
    T = []
    Q = d['quellen']
    text = lambda x, l=80: re.sub(r'\s+', ' ', str(x or '')).strip()[:l]
    for s in n.get('spuren', [])[:64]:
        C = []
        for c in s.get('clips', [])[:20000]:
            q = Q.get(c.get('q'))
            ab = zahl(c.get('ab'), 0, 1e6)
            if not q or ab >= q['dauer']:
                continue
            l = zahl(c.get('lang'), 0, q['dauer'] - ab)
            if l < 0.005:
                continue
            C.append(
                {
                    'id': text(c.get('id'), 40) or kennung('c'),
                    'q': c['q'],
                    'start': round(zahl(c.get('start'), 0, 1e6), 6),
                    'ab': round(ab, 6),
                    'lang': round(l, 6),
                    'laut': zahl(c.get('laut'), -60, 24),
                    'ein': zahl(c.get('ein'), 0, l),
                    'aus': zahl(c.get('aus'), 0, l),
                    'name': text(c.get('name'), 200),
                    'stumm': bool(c.get('stumm')),
                    'punkte': sorted(
                        [round(zahl(t, -1, 1e6), 4), round(zahl(g, -60, 24), 2)]
                        for t, g in (c.get('punkte') or [])[:500]
                    ),
                }
            )
        f = s.get('fx') or {}
        fx = {'an': bool(f.get('an')), **{k: zahl(f.get(k), *g, FX[k] or 0) for k, g in GRENZEN.items()}}
        fx['laut'] = None if f.get('laut') is None else zahl(f['laut'], -24, -12, -16)
        T.append(
            {
                'id': text(s.get('id'), 40) or kennung('t'),
                'name': text(s.get('name'), 40) or 'Spur',
                'farbe': int(zahl(s.get('farbe'), 0, FARBEN - 1)),
                'laut': zahl(s.get('laut'), -60, 12),
                'pan': zahl(s.get('pan'), -1, 1),
                'stumm': bool(s.get('stumm')),
                'solo': bool(s.get('solo')),
                'fest': bool(s.get('fest')),
                'ducken': zahl(s.get('ducken'), 0, 30),
                'fx': fx,
                'clips': sorted(C, key=lambda c: c['start']),
            }
        )
    d['spuren'] = T
    d['marken'] = sorted(
        (
            {'id': text(m.get('id'), 40), 't': zahl(m.get('t'), 0, 1e6), 'name': text(m.get('name'))}
            for m in n.get('marken', [])[:500]
        ),
        key=lambda m: m['t'],
    )
    d['master'] = {'laut': zahl((n.get('master') or {}).get('laut'), -24, 12)}
    d['name'] = text(n.get('name'), 60) or d['name']
    d['skript'] = str(n.get('skript') or '')[:200000]  # Text für den Teleprompter
    v = n.get('video')
    if v is None:
        d['video'] = None
    elif os.path.exists(pfad(d['id'], os.path.basename(str(v.get('datei'))))):
        d['video'] = {
            'datei': os.path.basename(str(v['datei'])),
            'name': text(v.get('name'), 120),
            'dauer': zahl(v.get('dauer'), 0, 1e6),
            'clips': sorted(
                [
                    {
                        'id': text(c.get('id'), 40),
                        'start': zahl(c.get('start'), 0, 1e6),
                        'ab': zahl(c.get('ab'), 0, 1e6),
                        'lang': zahl(c.get('lang'), 0, 1e6),
                    }
                    for c in v.get('clips', [])[:5000]
                    if zahl(c.get('lang'), 0, 1e6) >= 0.02
                ],
                key=lambda c: c['start'],
            ),
        }


@weg('POST', '/api/spur/neu')
def api_neu(d):
    """Neues Projekt, je nach Aufgabe mit passenden Spuren"""
    A = {
        'podcast': [spur('Stimme 1', 0), spur('Stimme 2', 1), spur('Musik', 3, fest=True, ducken=12, laut=-8)],
        'aufnahme': [spur('Aufnahme', 0)],
    }.get(d.get('art'), [])
    return lege_an(
        d.get('name')
        or {
            'podcast': 'Podcast ' + time.strftime('%d.%m.%Y'),
            'aufnahme': 'Aufnahme ' + time.strftime('%d.%m.%Y %H.%M'),
        }.get(d.get('art')),
        A,
    )


@weg('GET', '/api/spur/bau/{pid}')
def api_lies(pid):
    """Projekt öffnen"""
    d = lies(pid)
    fx_pruefen(d)
    return d


@weg('POST', '/api/spur/bau/{pid}')
def api_sichere(pid, d):
    """Änderungen der Oberfläche übernehmen"""
    p = lies(pid)
    with SCHLOSS:
        uebernimm(p, d)
        sichere(p)
    fx_pruefen(p)
    return {'v': p['v']}


def uebersicht(pid, d):
    """Kurzfassung für die Startseite, mit kleiner Welle"""
    P = Plan(d) if d.get('spuren') else None
    W = []
    if P and P.dauer:
        e = np.zeros(int(P.dauer * 100) + 2, np.float32)
        for t in P.spuren:
            h = huelle(P, t)
            e[: len(h)] = np.maximum(e[: len(h)], h)
        W = [round(float(x.max()), 2) for x in np.array_split(e, 64) if len(x)]
        m = max(W + [1e-3])
        W = [round(x / m, 2) for x in W]
    return {
        'id': pid,
        'art': 'spuren',
        'name': d['name'],
        'geaendert': d['geaendert'],
        'dauer': P.dauer if P else 0,
        'spuren': len(d['spuren']),
        'video': bool(d['video']),
        'welle': W,
        'film': None,
        'frei': True,
        'saetze': 0,
        'fertig': 0,
    }


KURZ = {}


def liste():
    """Mehrspur-Projekte für die Startseite"""
    L = []
    for x in os.listdir(wz.PROJEKTE) if wz.PROJEKTE else []:
        f = os.path.join(wz.PROJEKTE, x, 'spuren.json')
        try:
            m = os.path.getmtime(f)
            if KURZ.get(x, (0,))[0] != m:
                KURZ[x] = (m, uebersicht(x, OFFENE_PROJEKTE.get(x) or json.load(open(f, encoding='utf8'))))
            L.append(KURZ[x][1])
        except OSError:
            pass
        except Exception:
            traceback.print_exc()
    return L


def mini(f):
    """Kleine Welle einer WAV-Datei aus 64 kurzen Stichproben, ohne sie ganz zu lesen"""
    try:
        k = (f, os.path.getmtime(f))
        if k not in KURZ:
            with wave.open(f, 'rb') as w:
                n = w.getnframes()
                L = []
                if w.getsampwidth() != 2 or n < 64 * 4096:
                    return []
                for i in range(64):
                    w.setpos(i * n // 64)
                    L.append(float(np.abs(np.frombuffer(w.readframes(4096), np.int16).astype(float)).max()))
            KURZ[k] = [round(x / max(L + [1]), 2) for x in L]
        return KURZ[k]
    except Exception:
        return []


wz.MINI = mini
wz.WEITERE = liste
wz.WEITERES = lambda: 'Es läuft gerade ein Export.' if EXPORT['laeuft'] else ''


def papierkorb(p):
    """Ordner in den Papierkorb von Windows legen"""

    class Op(ctypes.Structure):
        _fields_ = [
            ('h', ctypes.c_void_p),
            ('was', ctypes.c_uint),
            ('von', ctypes.c_wchar_p),
            ('nach', ctypes.c_wchar_p),
            ('art', ctypes.c_ushort),
            ('ab', ctypes.c_int),
            ('zu', ctypes.c_void_p),
            ('titel', ctypes.c_wchar_p),
        ]

    o = Op(
        None, 3, os.path.abspath(p) + '\0', '', 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, 0, None, None
    )  # rückholbar, ohne Rückfrage und Fehlerfenster; warnt aber, wenn der Papierkorb zu klein ist
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(o)) == 0 and not o.ab and not os.path.exists(p)


@weg('POST', '/api/projekt/papierkorb/{pid}')
def api_weg(pid):
    """Projekt in den Papierkorb von Windows legen"""
    q = wz.ordner(pid)
    if not (os.path.exists(os.path.join(q, 'spuren.json')) or os.path.exists(os.path.join(q, 'projekt.json'))):
        raise Meldung(404, 'Projekt nicht gefunden.')
    if (
        (wz.BAU['laeuft'] and wz.BAU['projekt'] == pid)
        or (wz.SPRICHT['laeuft'] and wz.SPRICHT['projekt'] == pid)
        or any(j['projekt'] == pid for j in list(JOBS.values()))
        or REC.get('projekt') == pid
    ):
        fehl('An diesem Projekt wird gerade gerechnet. Bitte kurz warten.')
    wz.OFFENE_PROJEKTE.pop(pid, None)
    for i in range(10):  # Übersicht, Virenscanner oder Suche halten Dateien manchmal noch kurz fest
        with SCHLOSS:
            OFFENE_PROJEKTE.pop(pid, None)
            PLAN.pop(pid, None)
            [KARTEN.pop(k) for k in list(KARTEN) if k[0] == pid]
        STROM.clear()
        gc.collect()
        if papierkorb(q):
            break
        time.sleep(0.25)
    else:
        fehl('Das Projekt ließ sich nicht löschen. Vielleicht ist eine Datei daraus noch geöffnet.')
    return {}


# ---- Quellen: jede Datei als WAV mit 44100 Hz, ein oder zwei Kanäle ----
KARTEN = {}
NULL = np.zeros((0, 1), np.int16)


def karte(pid, datei):
    """Tondatei als Feld (Bilder, Kanäle), ohne sie in den Speicher zu laden"""
    k = (pid, datei)
    if k not in KARTEN:
        f = pfad(pid, datei)
        with wave.open(f, 'rb') as w:
            c = w.getnchannels()
        n = (os.path.getsize(f) - 44) // 2 // c
        KARTEN[k] = np.memmap(f, np.int16, 'r', 44, (n, c)) if n else NULL
    return KARTEN[k]


def kopfzeile(f, kan, hz=HZ):
    """WAV-Kopf von genau 44 Byte passend zur Dateigröße"""
    import struct

    n = min(os.path.getsize(f) - 44, 2**32 - 1 - 36)
    with open(f, 'r+b') as h:
        h.write(
            b'RIFF'
            + struct.pack('<I', 36 + n)
            + b'WAVEfmt '
            + struct.pack('<IHHIIHH', 16, 1, kan, hz, hz * 2 * kan, 2 * kan, 16)
            + b'data'
            + struct.pack('<I', n)
        )


i16 = lambda x: (np.clip(x, -1, 1) * 32767).round().astype('<i2').tobytes()


def lade(quelle, ziel):
    """Beliebige Ton- oder Videodatei Stück für Stück nach ziel. Rückgabe: Zahl der Kanäle"""
    import soundfile as sf, soxr

    d = None
    try:
        try:
            h = sf.SoundFile(quelle)
        except Exception:
            d = tempfile.mkdtemp(prefix='ton')
            w = os.path.join(d, 'um.wav')
            try:
                um.powershell(
                    'wav.ps1', '-Quelle', os.path.abspath(quelle), '-Wav', w, '-Kanaele', '2'
                ).check_returncode()
                h = sf.SoundFile(w)
            except Exception:
                raise ton.Fehler(
                    'In dieser Datei finde ich keinen Ton, den ich lesen kann. Gut gehen WAV, MP3, M4A, FLAC, OGG und MP4.'
                )
        with h, open(ziel, 'wb') as z:
            z.write(bytes(44))
            k = min(2, h.channels)
            r = soxr.ResampleStream(h.samplerate, HZ, k, dtype='float32') if h.samplerate != HZ else None
            gleich = k == 2
            n = 0
            while True:
                b = h.read(1 << 18, dtype='float32', always_2d=True)
                ende = len(b) < 1 << 18
                if b.shape[1] > 2:
                    b = np.stack(
                        [
                            b[:, [0, 2, *range(3, b.shape[1], 2)]].mean(1),
                            b[:, [1, 2, *range(4, b.shape[1], 2)]].mean(1),
                        ],
                        1,
                    )  # Surround: vorn links und rechts mit Mitte
                if gleich and len(b) and np.abs(b[:, 0] - b[:, 1]).max() > 1e-4:
                    gleich = False
                x = r.resample_chunk(b, last=ende) if r else b
                z.write(i16(x))
                n += len(x)
                if ende:
                    break
        if n < HZ // 50:
            raise ton.Fehler('In dieser Datei ist kein Ton.')
        if gleich:  # zweimal dasselbe: eine Spur genügt
            m = np.memmap(ziel, np.int16, 'r', 44, (n, 2))
            with open(ziel + '.mono', 'wb') as z:
                z.write(bytes(44))
                for i in range(0, n, 1 << 20):
                    z.write(m[i : i + (1 << 20), 0].tobytes())
            del m
            um.ersetze(ziel + '.mono', ziel)
            k = 1
        kopfzeile(ziel, k)
        return k
    except BaseException:
        for x in (ziel, ziel + '.mono'):
            if os.path.exists(x):
                try:
                    os.remove(x)
                except OSError:
                    pass
        raise
    finally:
        d and shutil.rmtree(d, ignore_errors=True)


def quelle(d, datei, name, **k):
    """Tondatei im Projekt eintragen"""
    m = karte(d['id'], datei)
    q = os.path.splitext(datei)[0]
    d['quellen'][q] = {'datei': datei, 'name': name[:120], 'dauer': round(len(m) / HZ, 6), 'kanaele': m.shape[1], **k}
    return q


@weg('POST', '/api/spur/dateien')
def api_dateien(d):
    """Dateien auswählen lassen"""
    return {'pfade': fenster.waehle_dateien('Dateien öffnen', wz.DATEIEN)}


@weg('POST', '/api/spur/einlesen/{pid}')
def api_einlesen(pid, d):
    """Eine Datei einlesen. Die Oberfläche legt den Clip selbst auf eine Spur"""
    p = lies(pid)
    f = str(d.get('pfad', ''))
    if not os.path.isfile(f):
        fehl('Diese Datei gibt es nicht.')
    n = kennung('q') + '.wav'
    name = os.path.splitext(os.path.basename(f))[0]
    aus = {'hinweis': ''}
    bild = os.path.splitext(f)[1].lower() in ('.mp4', '.mov', '.m4v')
    video = None
    if bild and not p['video']:
        try:
            lang = ton.dauer(f)
            video = 'video_' + kennung('') + os.path.splitext(f)[1].lower()
            shutil.copyfile(f, pfad(pid, video))
            video = {
                'datei': video,
                'name': os.path.basename(f)[:120],
                'dauer': round(lang, 3),
                'clips': [{'id': kennung('v'), 'start': 0, 'ab': 0, 'lang': round(lang, 3)}],
            }
        except Meldung as e:
            aus['hinweis'] = '' if 'kein Bild' in e.text else 'Nur der Ton ist geöffnet, das Bild nicht. ' + e.text
    elif bild:
        aus['hinweis'] = 'Es ist schon ein Video da, deshalb ist nur der Ton dazugekommen.'
    try:
        lade(f, pfad(pid, n))
    except Meldung:
        if not video:
            raise
        return {
            **aus,
            'video': video,
            'hinweis': 'Dieses Video hat keinen Ton. Nimm einen auf oder leg eine Tondatei dazu.',
        }
    with SCHLOSS:
        q = quelle(p, n, name)
        sichere(p)
    return {**aus, 'q': q, 'quelle': p['quellen'][q], 'video': video}


@weg('GET', '/api/spur/video/{pid}/{n}')
def api_video(pid, n):
    """Video für die Anzeige"""
    return Datei(pfad(pid, os.path.basename(n)), 'video/mp4')


@weg('POST', '/api/spur/aus/{pid}')
def api_aus(pid):
    """Ein Satz-Projekt als Mehrspur-Projekt weiterbearbeiten: jeder Satz wird ein Clip mit seinem Text"""
    p = wz.bild(wz.hole(pid))
    d = lege_an(p['name'])
    n = kennung('q') + '.wav'
    a, Z = wz.gesamt(p, pfad(d['id'], n))
    with SCHLOSS:
        q = quelle(d, n, p['name'])
        s = spur('Stimme', 0)
        L = [(x, Z[x['id']]) for x in wz.da(p) if x['id'] in Z]
        v = 0.0
        for i, (x, z) in enumerate(L):
            b = len(a) / HZ if i == len(L) - 1 else (z[-1][1] + L[i + 1][1][0][0]) / 2
            s['clips'].append(
                {
                    'id': kennung('c'),
                    'q': q,
                    'start': round(v, 6),
                    'ab': round(v, 6),
                    'lang': round(b - v, 6),
                    'laut': 0,
                    'ein': 0,
                    'aus': 0,
                    'name': x['text'][:200],
                    'stumm': False,
                    'punkte': [],
                }
            )
            v = b
        d['spuren'].append(s)
        if p['video']:
            alt = (
                os.path.join(wz.AUSGABE, p['video']['datei'])
                if p['video'].get('gebaut')
                else os.path.join(wz.ordner(pid), p['video']['datei'])
            )
            if os.path.exists(alt):
                v = 'video_' + kennung('') + '.mp4'
                shutil.copyfile(alt, pfad(d['id'], v))
                l = p['video']['dauer']
                d['video'] = {
                    'datei': v,
                    'name': p['video']['name'],
                    'dauer': l,
                    'clips': [{'id': kennung('v'), 'start': 0, 'ab': 0, 'lang': l}],
                }
        sichere(d)
    return d


# ---- Wellenbild ----
def spitzen(pid, datei):
    """Je 10 ms und Kanal: Minimum, Maximum, Mittelwert der Lautstärke (−127 bis 127), neben der Tondatei gespeichert"""
    f = pfad(pid, datei + '.welle')
    m = karte(pid, datei)
    c = m.shape[1]
    if not os.path.exists(f):
        n = len(m) // 441
        T = []
        for i in range(0, n, 30000):
            x = np.asarray(m[i * 441 : min(n, i + 30000) * 441], np.float32).reshape(-1, 441, c) / 32768
            T.append(np.stack([x.min(1), x.max(1), np.sqrt((x * x).mean(1))], 2))
        b = np.concatenate(T) if T else np.zeros((1, c, 3))
        b = (np.clip(b, -1, 1) * 127).round().astype(np.int8)
        with open(f + f'.{threading.get_ident()}', 'wb') as h:
            h.write(b.tobytes())
        um.ersetze(h.name, f)
    return np.fromfile(f, np.int8).reshape(-1, c, 3)


def finde_datei(d, q, sid=None):
    """Welche Datei klingt, wenn Spur sid die Quelle q spielt?"""
    s = next((s for s in d['spuren'] if s['id'] == sid), None)
    x = d['quellen'].get(q)
    if not x:
        raise Meldung(404, 'Quelle nicht gefunden.')
    return fertig(d, s, q) if s else x['datei']


@weg('GET', '/api/spur/welle/{pid}/{n}')
def api_welle(pid, n):
    """Grobe Wellenform"""
    lies(pid)
    return Roh(spitzen(pid, os.path.basename(n)).tobytes())


@weg('GET', '/api/spur/fein/{pid}/{n}')
def api_fein(pid, n, a: int = 0, k: int = 2000, s: int = 22):
    """Für starkes Vergrößern: k Werte (Minimum, Maximum je Kanal) zu je s Abtastwerten ab a"""
    lies(pid)
    m = karte(pid, os.path.basename(n))
    k = min(k, 20000)
    s = max(1, min(441, s))
    x = np.zeros((k * s, m.shape[1]), np.float32)
    y = m[a : a + k * s]
    x[: len(y)] = y
    x = x.reshape(k, s, -1)
    return Roh((np.stack([x.min(1), x.max(1)], 2) / 258).round().astype(np.int8).tobytes())


@weg('GET', '/api/spur/spektrum/{pid}/{n}')
def api_spektrum(pid, n, a: int = 0, s: int = 20):
    """Spektrum für einen kurzen Abschnitt"""
    lies(pid)
    m = karte(pid, os.path.basename(n))
    x = np.asarray(m[a * HZ : (a + min(60, s)) * HZ], np.float32).mean(1) / 32768
    return Roh(kl.spektrum(x) if len(x) >= 441 else bytes(96))


# ---- Mischen ----
class Plan:
    """Aus dem Bauplan ausgerechnet: welche Datei wann mit welchen Blenden klingt"""

    def __init__(self, d):
        self.d = d
        self.pid = d['id']
        self.spuren = []
        solo = any(t['solo'] for t in d['spuren'])
        self.dauer = 0.0
        for t in d['spuren']:
            C = []
            for c in t['clips']:
                q = d['quellen'].get(c['q'])
                if not q:
                    continue
                a = round(c['start'] * HZ)
                C.append(
                    {
                        'datei': fertig(d, t, c['q']),
                        'a': a,
                        'b': a + round(c['lang'] * HZ),
                        'o': round(c['ab'] * HZ),
                        'g': 0.0 if c.get('stumm') else 10 ** (c['laut'] / 20),
                        'ein': round(c['ein'] * HZ),
                        'aus': round(c['aus'] * HZ),
                        'p': c.get('punkte') or [],
                        'q': c['q'],
                        'v': 0,
                        'n': 0,
                    }
                )
                self.dauer = max(self.dauer, c['start'] + c['lang'])
            C.sort(key=lambda c: c['a'])
            for x, y in zip(C, C[1:]):  # Überlappung wird zur Überblendung, ein bloßer Schnitt bleibt unhörbar
                if y['a'] < x['b']:
                    l = min(x['b'], y['b']) - y['a']
                    x['n'] = max(x['n'], l)
                    y['v'] = max(y['v'], l)
                elif y['a'] - x['b'] <= 1 and y['q'] == x['q'] and abs(y['o'] - (x['o'] + x['b'] - x['a'])) <= 1:
                    x['n'] = y['v'] = -1
                    y['gv'] = x['g']
            self.spuren.append({'t': t, 'clips': C, 'an': not t['stumm'] and (not solo or t['solo'])})
        self.leiser = {}
        for t in self.spuren:
            if t['t']['ducken'] and t['clips']:
                e = np.zeros(int(self.dauer * 100) + 2, bool)
                for u in self.spuren:
                    if u is not t and u['an'] and not u['t']['ducken']:
                        h = huelle(self, u)
                        e[: len(h)] |= h > max(0.006, np.percentile(h[h > 0], 90) * 0.12 if (h > 0).any() else 1)
                k = gaussian_filter1d(maximum_filter1d(e.astype(np.float32), 110), 14)
                self.leiser[t['t']['id']] = -t['t']['ducken'] * k
        self.gross = 10 ** (d['master']['laut'] / 20)


def huelle(P, u):
    """Lautstärke einer Spur je 10 ms"""
    e = np.zeros(int(P.dauer * 100) + 2, np.float32)
    g = 10 ** (u['t']['laut'] / 20)
    for c in u['clips']:
        w = spitzen(P.pid, c['datei'])[:, :, 2].max(1) / 127.0
        v = c['a'] // 441
        o = c['o'] // 441
        n = min((c['b'] - c['a']) // 441, len(w) - o, len(e) - v)
        if n > 0:
            e[v : v + n] = np.maximum(e[v : v + n], w[o : o + n] * c['g'] * g)
    return e


PLAN = {}


def plan(pid):
    """Fertiger Plan, wird nur nach Änderungen neu berechnet"""
    d = lies(pid)
    k = (d['v'], STAND['nr'])
    with SCHLOSS:
        if PLAN.get(pid, (None,))[0] != k:
            PLAN[pid] = (k, Plan(copy.deepcopy(d)))
        return PLAN[pid][1]


def blende(i, n):
    """Verlauf einer Blende. Die Sinusform hält beim Überblenden die Lautstärke gleich"""
    return np.sin(np.clip(i / max(1, n), 0, 1) * np.pi / 2)


def mische(P, a, n, nur=None, gross=True):
    """Der fertige Klang von Abtastwert a an, n Werte lang: Feld (n,2)"""
    aus = np.zeros((n, 2), np.float32)
    RAND = 88
    for u in P.spuren:
        t = u['t']
        if nur is not None and t['id'] != nur or nur is None and not u['an']:
            continue
        y = None
        for c in u['clips']:
            v, b = max(a, c['a']), min(a + n, c['b'])
            if b <= v or not c['g'] and not c.get('gv'):
                continue
            m = karte(P.pid, c['datei'])
            i = c['o'] + v - c['a']
            x = np.asarray(m[i : i + b - v], np.float32) / 32768
            if not len(x):
                continue
            r = np.arange(v - c['a'], v - c['a'] + len(x))
            l = c['b'] - c['a']
            h = np.full(len(x), c['g'], np.float32)
            if c.get('gv', c['g']) != c['g'] and r[0] < 441:
                h += (c['gv'] - c['g']) * np.clip(1 - r / 441, 0, 1)  # Lautstärkesprung am Schnitt ohne Knacken
            if c['v'] >= 0 or c['ein']:
                e = max(c['ein'], c['v'], RAND if c['v'] >= 0 else 0)
                h *= blende(r, e) if r[0] < e else 1
            if c['n'] >= 0 or c['aus']:
                e = max(c['aus'], c['n'], RAND if c['n'] >= 0 else 0)
                h *= blende(l - r, e) if l - r[-1] <= e else 1
            if c['p']:
                h *= 10 ** (
                    np.interp((c['o'] + r) / HZ, [p[0] for p in c['p']], [p[1] for p in c['p']]) / 20
                )  # Punkte hängen an der Aufnahme, nicht am Clip: Sie bleiben beim Schneiden an ihrer Stelle
            if y is None:
                y = np.zeros((n, 2), np.float32)
            y[v - a : v - a + len(x)] += x * h[:, None]
        if y is None:
            continue
        g = 10 ** (t['laut'] / 20)
        if t['id'] in P.leiser:
            k = P.leiser[t['id']]
            y *= 10 ** (np.interp(np.arange(a, a + n) / 441, np.arange(len(k)), k, right=0) / 20)[:, None]
        aus += y * np.array([min(1, 1 - t['pan']), min(1, 1 + t['pan'])], np.float32) * g
    return weich(aus * P.gross) if gross else aus


def weich(x, k=0.89):
    """Spitzen über −1 dB sanft abrunden statt hart abschneiden"""
    y = np.abs(x)
    m = y > k
    if m.any():
        x = x.copy()
        x[m] = np.sign(x[m]) * (k + (1 - k) * np.tanh((y[m] - k) / (1 - k)))
    return x


class Strecker:
    """Schneller oder langsamer ohne andere Tonhöhe (WSOLA): kurze Stücke werden dort aneinandergesetzt, wo die Wellen am besten passen"""

    W = 2048
    H = 1024
    U = 512

    def __init__(self, hole, pos, tempo):
        self.hole = hole
        self.pos = float(pos)
        self.tempo = tempo
        self.f = np.hanning(self.W + 1)[: self.W].astype(np.float32)[:, None]
        self.rest = None
        self.vor = None

    def gib(self, n):
        """n Werte (aufgerundet auf ganze Schritte)"""
        L = []
        for _ in range(-(-n // self.H)):
            i = int(self.pos)
            if self.vor is None:
                x = self.hole(i, self.W)
                d = 0
                self.rest = x[: self.H] * (1 - self.f[: self.H])
            else:
                u = min(self.U, i)
                z = self.hole(i - u, self.W + u + self.U)
                m = z.mean(1)
                v = self.vor.mean(1)
                q = np.correlate(m[: u + self.U + self.H], v, 'valid')[: u + self.U]
                c = np.concatenate([[0], np.cumsum(m * m)])
                e = c[self.H : self.H + len(q)] - c[: len(q)]
                d = int(np.argmax(q / np.sqrt(e + 1e-6))) - u
                x = z[u + d : u + d + self.W]
            y = x * self.f
            L.append(self.rest + y[: self.H])
            self.rest = y[self.H :]
            self.vor = x[self.H :]
            self.pos += self.H * self.tempo
        return np.concatenate(L)


STROM = {}


@weg('GET', '/api/spur/ton/{pid}')
def api_ton(pid, a: int = 0, n: int = 22050, tempo: float = 1.0, g=''):
    """Ein Stück des fertigen Klangs zum Vorhören, als 16-Bit-Stereo"""
    n = min(n, HZ * 10)
    P = plan(pid)
    if tempo == 1:
        return Roh(i16(mische(P, a, n)))
    k = STROM.get(g)
    if not k:
        STROM.clear()
        k = STROM[g] = Strecker(lambda i, m: mische(plan(pid), i, m), a, min(3, max(0.5, tempo)))
    return Roh(i16(k.gib(n)))


# ---- Klang je Spur: fertig bearbeitete Fassung jeder Quelle, im Hintergrund gerechnet ----
JOBS = {}
STAND = {'nr': 0, 'fehler': '', 'fnr': 0}
ARBEIT = threading.Lock()


def schluessel(fx):
    """Kurze Kennung für eine Klangeinstellung, steckt im Dateinamen"""
    return hashlib.sha1(json.dumps([fx[k] for k in sorted(FX) if k != 'an'] + [2]).encode()).hexdigest()[:10]


def wirkt(fx):
    """Ist „Stimme verbessern“ an und verändert etwas?"""
    return fx['an'] and any(fx[k] != FX[k] for k in FX if k != 'an')


def fertig(d, t, q):
    """Verbesserte Datei, wenn sie schon berechnet ist, sonst None"""
    x = d['quellen'][q]['datei']
    if t and wirkt(t['fx']):
        f = x[:-4] + '_' + schluessel(t['fx']) + '.wav'
        if os.path.exists(pfad(d['id'], f)):
            return f
    return x


def fx_pruefen(d):
    """Fehlende verbesserte Dateien berechnen lassen, unnötige Aufträge abbrechen"""
    L = [(q, dict(t['fx'])) for t in d['spuren'] if wirkt(t['fx']) for q in {c['q'] for c in t['clips']}]
    will = set()
    for q, fx in L:
        k = (d['id'], q, schluessel(fx))
        will.add(k)
        if k not in JOBS and not os.path.exists(pfad(d['id'], f'{q}_{k[2]}.wav')):
            JOBS[k] = {'projekt': d['id'], 'q': q, 'fx': fx, 'anteil': 0.0, 'weg': False}
            threading.Thread(target=rechne, args=(k,), daemon=True).start()
    for k, j in list(JOBS.items()):
        if k[0] == d['id'] and k not in will:
            j['weg'] = True
        elif k in will:
            j['weg'] = False


def rechne(k):
    """Eine Klangverbesserung im Hintergrund rechnen"""
    j = JOBS[k]
    try:
        with ARBEIT:
            if not j['weg']:
                verbessere(k[0], lies(k[0])['quellen'][k[1]]['datei'], f'{k[1]}_{k[2]}.wav', j)
    except Exception as e:
        traceback.print_exc()
        STAND.update(fehler='Der Klang ließ sich nicht verbessern: ' + str(e)[:200], fnr=STAND['fnr'] + 1)
    finally:
        JOBS.pop(k, None)
        STAND['nr'] += 1


@weg('GET', '/api/spur/stand/{pid}')
def api_stand(pid):
    """Was gerade gerechnet oder exportiert wird"""
    L = [j for j in list(JOBS.values()) if j['projekt'] == pid and not j['weg']]
    d = lies(pid)
    return {
        **STAND,
        'rechnet': len(L),
        'anteil': sum(j['anteil'] for j in L) / max(1, len(L)),
        'dateien': {t['id']: {q: fertig(d, t, q) for q in {c['q'] for c in t['clips']}} for t in d['spuren']},
        'export': EXPORT,
    }


def probe(m, sek=240):
    """Bis zu vier Minuten Mono, gleichmäßig über die Aufnahme verteilt, aus Stellen mit Ton"""
    n = len(m)
    k = 20 * HZ
    if n <= sek * HZ:
        return np.asarray(m, np.float32).mean(1) / 32768
    T = [np.asarray(m[i : i + k], np.float32).mean(1) / 32768 for i in np.linspace(0, n - k, sek // 20).astype(int)]
    l = max(np.abs(x).max() for x in T)
    return np.concatenate([x for x in T if np.abs(x).max() > l * 0.05])


def verbessere(pid, datei, ziel, j):
    """Klang einer ganzen Datei verbessern, in Blöcken, damit der Speicher reicht"""
    m = karte(pid, datei)
    fx = j['fx']
    n, kan = m.shape
    roh = pfad(pid, ziel + '.roh')
    B = 60 * HZ // 256 * 256
    V = HZ // 256 * 256
    R = [None] * kan
    p = probe(m)
    T = kl.brummtoene(p) if fx['rausch'] else []
    p = kl.ohne_brummen(p, T)
    still = np.abs(p).max() < 1e-3
    f = np.fft.rfftfreq(kl.FENSTERLAENGE, 1 / HZ)
    s = {
        **kl.stufe('klar'),
        'rausch': fx['rausch'],
        'ueber': 1.3 + max(0, min(0.7, (fx['rausch'] - 12) * 0.06)),
        'eq': fx['eq'],
        'eqmax': 5 + 2 * fx['eq'],
    }
    if fx['rausch'] and not still:
        R = [kl.rauschbild(p)] * kan
    d = np.zeros(len(f))
    lo = np.log2(np.maximum(f, 20))
    if fx['eq'] and not still:
        d += np.interp(lo, np.log2(kl.TERZ), kl.ausgleich(p, s))
    d += (
        fx['tief'] / (1 + np.exp((lo - np.log2(220)) * 4))
        + fx['hoch'] / (1 + np.exp((np.log2(3500) - lo) * 4))
        + fx['mitte'] * np.exp(-(((lo - np.log2(1000)) / 0.9) ** 2))
    )
    g = 10 ** (d / 20)
    h = (f >= 4800) & (f <= 11000)
    mi = (f >= 300) & (f < 4000)
    X = np.abs(kl._stft(p) * g) ** 2
    ges = 10 * np.log10(X[:, mi | h].sum(1) + 1e-9)
    la = ges > np.percentile(ges, 95) - 30
    ref = np.percentile(ges[la], 70) if la.any() else 0
    q = np.fft.irfft(np.zeros(2))
    y = kl._istft(kl._stft(p) * g, len(p))
    q = 20 * np.log10(np.sqrt(uniform_filter1d(y * y, 1323) + 1e-12)[::220])
    refk = np.percentile(q[q > np.percentile(q, 95) - 25], 60)
    del X, y

    def block(a, b):
        x = np.asarray(m[a:b], np.float32).T / 32768
        Y = []
        for c in range(kan):
            y = x[c]
            if (fx['eq'] or fx['rausch']) and len(y) > 2000:
                y = hochpass(y, 75, HZ).astype(np.float32)
            if R[c] is not None:
                y = kl.entrausche(kl.ohne_brummen(y, T), R[c], s)
            Y.append(kl._stft(y) * g)
        M = np.abs(sum(Y) / kan) ** 2
        if fx['zisch']:
            eh = 10 * np.log10(M[:, h].sum(1) + 1e-9)
            zu = gaussian_filter1d(maximum_filter1d(np.clip((eh - (ref - 9)) * 0.6, 0, 8) * fx['zisch'], 3), 1.2)
            k = 10 ** (-zu[:, None] * np.clip((f - 3800) / 1200, 0, 1) / 20)
            Y = [z * k for z in Y]
        Y = np.stack([kl._istft(z, b - a) for z in Y], 1)
        w = Y.mean(1)
        if fx['komp'] > 1 or fx['atem']:  # beide Kanäle gleich stark, damit nichts im Stereobild wandert
            e = 20 * np.log10(np.sqrt(uniform_filter1d(w * w, 1323) + 1e-12)[::220])
            zu = gaussian_filter1d(
                maximum_filter1d(np.clip((e - refk + 4) * (1 - 1 / fx['komp']), 0, 9), 3), 4
            ) + gaussian_filter1d(np.clip((refk - 27 - maximum_filter1d(e, 25)) * 0.8, 0, fx['atem']), 6)
            Y *= (10 ** (-np.interp(np.arange(len(Y)), np.arange(len(zu)) * 220, zu) / 20)).astype(np.float32)[:, None]
        return Y

    alles = pfad(pid, ziel + '.teil')
    try:
        with open(roh, 'wb') as z:
            for a in range(0, n, B):
                if j['weg']:
                    return
                v = max(0, a - V)
                b = min(n, a + B)
                y = block(v, min(n, b + V))[a - v : b - v]
                z.write(y.astype(np.float32).tobytes())
                j['anteil'] = b / n * 0.9
        r = np.memmap(roh, np.float32, 'r', 0, (n, kan))
        gain = 1.0
        if fx['laut'] is not None and not still:
            l = lautheit(lambda a, k: r[a : a + k], n)
            gain = 10 ** (min(30, fx['laut'] - l) / 20) if l > -69 else 1.0
        with open(alles, 'wb') as z:
            z.write(bytes(44))
            for a in range(0, n, B):
                z.write(i16(begrenze(lambda i, k: r[i : i + k], a, min(B, n - a), n, gain)))
        del r
        kopfzeile(alles, kan)
        um.ersetze(alles, pfad(pid, ziel))
    finally:
        for x in (roh, alles):
            try:
                os.path.exists(x) and os.remove(x)
            except OSError:
                pass


def begrenze(hole, a, n, ende, gain, V=4410):
    """Abschnitt lauter machen und Spitzen bei −1,5 dB weich abfangen, mit etwas Vor- und Nachlauf ohne Naht"""
    v = max(0, a - V)
    x = np.asarray(hole(v, min(ende, a + n + V) - v), np.float32) * gain
    z = np.maximum(1, maximum_filter1d(np.abs(x).max(1), 441) / 10 ** (-1.5 / 20))
    if z.max() > 1:
        x = x / uniform_filter1d(maximum_filter1d(z, 221), 221)[:, None]
    return x[a - v : a - v + n]


def lautheit(hole, n, melde=None):
    """Lautheit in LUFS nach ITU-R BS.1770, abschnittsweise"""
    Z = []
    B = 30 * HZ
    for a in range(0, n, B):
        v = max(0, a - HZ // 2)
        x = np.asarray(hole(v, min(n, a + B + 13230) - v), float)
        y = sum(kl._k(x[:, c]) ** 2 for c in range(x.shape[1])) * (2 / x.shape[1] if x.shape[1] == 1 else 1)
        c = np.concatenate([[0], np.cumsum(y)])
        i = np.arange(a - v, len(y) - 17640 + 1, 4410)
        i = i[i < a - v + B]
        Z.append((c[i + 17640] - c[i]) / 17640)
        melde and melde(min(1, (a + B) / n))
    z = np.concatenate(Z) if Z else np.zeros(0)
    L = lambda z: -0.691 + 10 * np.log10(z + 1e-12)
    z = z[L(z) > -70]
    if not len(z):
        return -70.0
    return float(L(z[L(z) > L(z.mean()) - 10].mean()))


@weg('POST', '/api/spur/vorschlag/{pid}')
def api_vorschlag(pid, d):
    """Stimme verbessern: Einstellungen aus den Aufnahmen dieser Spur ablesen, nach festen Regeln"""
    p = lies(pid)
    t = next((t for t in p['spuren'] if t['id'] == d.get('spur')), None)
    if not t or not t['clips']:
        fehl('Auf dieser Spur ist noch kein Ton.')
    lang = {}
    for c in t['clips']:
        lang[c['q']] = lang.get(c['q'], 0) + c['lang']
    f, L = kl.vorschlag(probe(karte(pid, p['quellen'][max(lang, key=lang.get)]['datei']), 60))
    return {'fx': {**FX, **f, 'an': True}, 'bericht': L}


# ---- Pausen ----
@weg('POST', '/api/spur/stille/{pid}')
def api_stille(pid, d):
    """Stellen, an denen alle Sprechspuren still sind: [(von, bis)] so, dass nach dem Entfernen `auf` Sekunden Pause bleiben"""
    P = plan(pid)
    ab = zahl(d.get('ab'), 0.1, 20, 0.8)
    auf = zahl(d.get('auf'), 0, 10, 0.4)
    fein = zahl(d.get('fein'), -1, 1)
    nur = d.get('spuren')
    U = [u for u in P.spuren if u['clips'] and (u['t']['id'] in nur if nur else u['an'] and not u['t']['fest'])]
    if not U:
        fehl('Es gibt noch keine Spur mit Sprache.')
    n = int(P.dauer * 100) + 2
    still = np.ones(n, bool)
    for u in U:
        q = 20 * np.log10(huelle(P, u) + 1e-6)
        q = np.convolve(np.pad(q, 2, 'edge'), np.ones(5) / 5, 'valid')
        w = q[q > -90]
        if not len(w):
            continue
        oben = np.percentile(w, 92)
        unten = min(np.percentile(w, 4), oben - 18)
        still[: len(q)] &= q < unten + (oben - unten) * (0.38 + 0.2 * fein)
    e = int(P.dauer * 100)
    still = still[:e]
    k = np.flatnonzero(np.diff(np.concatenate([[0], still.astype(np.int8), [0]])))
    L = []
    for v, b in zip(k[::2], k[1::2]):
        l = (b - v) / 100
        if l < ab or v == 0 and b == e:
            continue
        weg_ = l - auf
        if weg_ > 0.03:
            r = min(auf * 0.55, l)
            L.append([round(v / 100 + r, 3), round(v / 100 + r + weg_, 3)])
    return {'pausen': L, 'spart': round(sum(b - a for a, b in L), 2)}


# ---- Effekte, die eine neue Quelle erzeugen ----
@weg('POST', '/api/spur/effekt/{pid}')
def api_effekt(pid, d):
    """Tempo, Tonhöhe oder rückwärts: ergibt eine neue Datei"""
    import soxr

    p = lies(pid)
    q = p['quellen'].get(d.get('q'))
    art = d.get('art')
    w = zahl(d.get('wert'), -12, 12, 1)
    if not q:
        fehl('Dieser Clip hat keinen Ton.')
    m = karte(pid, q['datei'])
    a = round(zahl(d.get('ab'), 0, 1e6) * HZ)
    x = np.asarray(m[a : a + round(zahl(d.get('lang'), 0, 1e6) * HZ)], np.float32) / 32768
    if len(x) < HZ // 20:
        fehl('Der Clip ist dafür zu kurz.')
    if len(x) > HZ * 1800:
        fehl('Der Clip ist länger als 30 Minuten. Bitte vorher teilen.')

    def strecke(x, tempo):
        n = int(len(x) / tempo)
        y = np.concatenate([x, np.zeros((8192, x.shape[1]), np.float32)])
        hole = lambda i, k: (
            y[i : i + k]
            if i + k <= len(y)
            else np.concatenate([y[i:], np.zeros((k - max(0, len(y) - i), x.shape[1]), np.float32)])
        )
        return Strecker(hole, 0, tempo).gib(n)[:n]

    if art == 'tempo':
        y = strecke(x, min(3, max(0.4, w)))
        name = 'Tempo'
    elif art == 'hoehe':
        f = 2 ** (w / 12)
        y = strecke(x, 1 / f)
        y = np.stack([soxr.resample(y[:, c], HZ * f, HZ) for c in range(y.shape[1])], 1)
        name = 'Tonhöhe'
    elif art == 'rueck':
        y = x[::-1]
        name = 'rückwärts'
    else:
        fehl('Diesen Effekt gibt es nicht.')
    n = kennung('q') + '.wav'
    f = pfad(pid, n)
    with open(f, 'wb') as z:
        z.write(bytes(44))
        z.write(i16(y))
    kopfzeile(f, y.shape[1])
    with SCHLOSS:
        k = quelle(p, n, f'{q["name"]} ({name})')
        sichere(p)
    return {'q': k, 'quelle': p['quellen'][k]}


@weg('POST', '/api/spur/wandel/{pid}')
def api_wandel(pid, d):
    """Stimme verändern: ergibt eine neue, gleich lange Datei. Gerechnet wird immer von der unveränderten Aufnahme aus"""
    p = lies(pid)
    q = d.get('q')
    if q not in p['quellen']:
        fehl('Dieser Clip hat keinen Ton.')
    von = (p['quellen'][q].get('wandel') or {}).get('von', q)
    if von not in p['quellen']:
        fehl('Die ursprüngliche Aufnahme fehlt.')
    w = wandeln.pruefe(d.get('w'))
    if not w:
        return {'q': von, 'quelle': p['quellen'][von]}
    o = p['quellen'][von]
    if o['dauer'] > 3600:
        fehl('Die Aufnahme ist länger als eine Stunde. Bitte vorher kürzen und exportieren.')
    m = karte(pid, o['datei'])
    y = wandeln.wandle(np.asarray(m, np.float32).mean(1) / 32768, w)
    n = kennung('q') + '.wav'
    with open(pfad(pid, n), 'wb') as z:
        z.write(bytes(44))
        z.write(i16(np.repeat(y[:, None], m.shape[1], 1)))
    kopfzeile(pfad(pid, n), m.shape[1])
    with SCHLOSS:
        k = quelle(p, n, o['name'])
        p['quellen'][k]['wandel'] = {'von': von, 'w': w}
        sichere(p)
    return {'q': k, 'quelle': p['quellen'][k]}


@weg('POST', '/api/spur/piep/{pid}')
def api_piep(pid, d):
    """Piepton erzeugen"""
    p = lies(pid)
    l = zahl(d.get('lang'), 0.05, 30, 1)
    n = kennung('q') + '.wav'
    f = pfad(pid, n)
    with open(f, 'wb') as z:
        z.write(bytes(44))
        z.write(i16(0.16 * np.sin(2 * np.pi * 1000 * np.arange(int(l * HZ)) / HZ)))
    kopfzeile(f, 1)
    with SCHLOSS:
        k = quelle(p, n, 'Piepton')
        sichere(p)
    return {'q': k, 'quelle': p['quellen'][k]}


# ---- Aufnehmen: Der Ton wird laufend auf die Platte geschrieben, damit auch bei einem Absturz fast nichts verloren geht ----
REC = {}


@weg('POST', '/api/spur/aufnahme/{pid}')
def api_auf(pid, d):
    """Aufnahme beginnen"""
    lies(pid)
    if REC:
        fehl('Es läuft schon eine Aufnahme.')
    n = kennung('q')
    REC.update(projekt=pid, q=n, n=0)
    open(pfad(pid, n + '.auf'), 'wb').write(bytes(44))
    wz.ZUSTAND['nimmt'] = True
    return {'q': n}


@weg('POST', '/api/spur/aufnahme/{pid}/weiter')
def api_auf_weiter(pid, koerper):
    """Nächstes Stück der Aufnahme sofort auf die Platte schreiben"""
    if REC.get('projekt') != pid:
        fehl('Es läuft keine Aufnahme.')
    with open(pfad(pid, REC['q'] + '.auf'), 'ab') as h:
        h.write(koerper)
    REC['n'] += len(koerper) // 2
    return {'dauer': REC['n'] / HZ}


@weg('POST', '/api/spur/aufnahme/{pid}/ende')
def api_auf_ende(pid, d):
    """Aufnahme abschließen und als Quelle eintragen"""
    if REC.get('projekt') != pid:
        fehl('Es läuft keine Aufnahme.')
    n = REC['q']
    l = REC['n']
    REC.clear()
    wz.ZUSTAND['nimmt'] = False
    p = lies(pid)
    f = pfad(pid, n + '.auf')
    if l < HZ // 10 or d.get('weg'):
        os.remove(f)
        return {}
    kopfzeile(f, 1)
    um.ersetze(f, pfad(pid, n + '.wav'))
    h = []
    x = np.asarray(karte(pid, n + '.wav')[:, 0], np.float32) / 32768
    if len(x) >= HZ * 0.4:
        try:
            h = wz.pruefe(x)
        except Meldung as e:
            h = [e.text]
    with SCHLOSS:
        quelle(p, n + '.wav', str(d.get('name') or 'Aufnahme'))
        sichere(p)
    return {'q': n, 'quelle': p['quellen'][n], 'hinweise': h}


def rette(p):
    """Aufnahmen, die beim letzten Mal nicht zu Ende kamen, als eigene Spur zurückholen"""
    for x in os.listdir(wz.ordner(p['id'])):
        if x.endswith('.auf') and REC.get('q') != x[:-4]:
            f = pfad(p['id'], x)
            if os.path.getsize(f) < 44 + HZ:
                os.remove(f)
                continue
            if os.path.getsize(f) % 2:
                open(f, 'ab').write(b'\0')
            kopfzeile(f, 1)
            n = x[:-4] + '.wav'
            um.ersetze(f, pfad(p['id'], n))
            q = quelle(p, n, 'Gerettete Aufnahme')
            p['spuren'].append(
                spur(
                    'Gerettet',
                    4,
                    clips=[
                        {
                            'id': kennung('c'),
                            'q': q,
                            'start': 0,
                            'ab': 0,
                            'lang': p['quellen'][q]['dauer'],
                            'laut': 0,
                            'ein': 0,
                            'aus': 0,
                            'name': 'Gerettete Aufnahme',
                            'stumm': False,
                            'punkte': [],
                        }
                    ],
                )
            )
            sichere(p)


# ---- Export ----
EXPORT = {
    'laeuft': False,
    'projekt': None,
    'text': '',
    'anteil': 0.0,
    'fehler': '',
    'datei': '',
    'hinweis': '',
    'nr': 0,
    'weg': False,
}
FORMATE = {
    'mp3': ('MP3', '*.mp3'),
    'wav': ('WAV', '*.wav'),
    'm4a': ('M4A', '*.m4a'),
    'flac': ('FLAC', '*.flac'),
    'ogg': ('OGG', '*.ogg'),
    'mp4': ('MP4-Video', '*.mp4'),
    'mov': ('MOV-Video', '*.mov'),
}


class Abbruch(Exception):
    pass


def schreibe(P, ziel, f, a, b, laut, rate=192, titel='', person='', nur=None, von=0.0, bis=1.0):
    """Mischung von a bis b in eine Datei. laut: Ziel in LUFS oder None"""
    import soundfile as sf

    n = b - a
    B = 10 * HZ
    hole = lambda i, k: mische(P, a + i, k, nur, False) * P.gross
    gain = None

    def melde(x):
        EXPORT['anteil'] = von + (bis - von) * x
        if EXPORT['weg']:
            raise Abbruch

    if laut is not None:
        l = lautheit(hole, n, lambda x: melde(x * 0.5))
        gain = 10 ** (min(30, laut - l) / 20) if l > -69 else 1.0
    k = {
        'mp3': dict(
            format='MP3',
            subtype='MPEG_LAYER_III',
            bitrate_mode='CONSTANT',
            compression_level=min(1, max(0, (320 - rate) / 288)),
        ),
        'wav': dict(format='WAV', subtype='PCM_24'),
        'wav16': dict(format='WAV', subtype='PCM_16'),
        'flac': dict(format='FLAC', subtype='PCM_24'),
        'ogg': dict(format='OGG', subtype='VORBIS', compression_level=0.4),
    }[f]
    with sf.SoundFile(ziel, 'w', HZ, 2, **k) as h:
        if titel and f != 'wav16':
            try:
                h.title = titel
                person and setattr(h, 'artist', person)
            except Exception:
                pass
        for i in range(0, n, B):
            m = min(B, n - i)
            h.write(weich(hole(i, m)) if gain is None else begrenze(hole, i, m, n, gain))
            melde((0.5 if gain is not None else 0) + (0.5 if gain is not None else 1) * (i + m) / n)


def film(P, ziel, d, pid, laut):
    """Video mit neuem Ton. Ist das Bild ungeschnitten, wird es unverändert übernommen, sonst schneidet Windows es neu"""
    v = P.d['video']
    q = pfad(pid, v['datei'])
    C = [c for c in v['clips'] if c['lang'] >= 0.02]
    if not C:
        fehl('Vom Video ist nichts mehr übrig.')
    ende = max(c['start'] + c['lang'] for c in C)
    w = os.path.join(d, 'ton.wav')
    ganz = len(C) == 1 and C[0]['start'] < 0.001 and C[0]['ab'] < 0.001 and abs(C[0]['lang'] - v['dauer']) < 0.05
    schreibe(P, w, 'wav16', 0, max(HZ, round((max(P.dauer, ende) if ganz else ende) * HZ)), laut, bis=0.3)
    if not ganz:
        EXPORT.update(text='Das Bild wird geschnitten, das dauert etwas')
        T = []
        t = 0.0
        for c in C:
            if c['start'] - t > 0.02:
                T.append(f'S {c["start"] - t:.4f} 0')
            s = max(t, c['start'])
            T.append(f'C {c["ab"] + s - c["start"]:.4f} {c["lang"] - (s - c["start"]):.4f}')
            t = c['start'] + c['lang']
        l = os.path.join(d, 'schnitt.txt')
        open(l, 'w').write('\n'.join(T))
        n = os.path.join(d, 'bild.mp4')
        r = um.powershell('film.ps1', '-Quelle', q, '-Ziel', n, '-Liste', l, zeit=4 * 3600)
        if r.returncode or not os.path.exists(n) or os.path.getsize(n) < 1000:
            print((r.stdout + r.stderr).decode('cp850', 'ignore'))
            raise RuntimeError('Windows konnte das Bild nicht schneiden. Als MP4 mit H.264 klappt es am besten.')
        q = n
    if EXPORT['weg']:
        raise Abbruch
    EXPORT.update(text='Bild und Ton werden verbunden', anteil=0.95)
    ton.vertone(q, w, ziel, 192000)


def exportiere(pid, P, ziel, o):
    """Export im Hintergrund"""
    f = o['format']
    d = tempfile.mkdtemp(prefix='export', dir=wz.ordner_zwischen())
    laut = o.get('laut')
    laut = None if laut is None else zahl(laut, -30, -9, -16)
    a, b = 0, round(P.dauer * HZ)
    z = ''
    if o.get('von') is not None and f not in ('mp4', 'mov'):
        a = round(zahl(o['von'], 0, P.dauer) * HZ)
        b = round(zahl(o.get('bis'), 0, P.dauer) * HZ)
    try:
        if f in ('mp4', 'mov'):
            z = os.path.join(d, 'fertig.' + f)
            film(P, z, d, pid, laut)
        else:
            if b - a < HZ // 20:
                fehl('Der Bereich ist zu kurz.')
            L = [(ziel, None)]
            if o.get('einzeln'):
                r, e = os.path.splitext(ziel)
                L = [
                    (f'{r} - {wz.dateiname({"name": u["t"]["name"]})} {i}{e}', u['t']['id'])
                    for i, u in enumerate(P.spuren, 1)
                    if u['clips']
                ]
            for i, (zi, nur) in enumerate(L):
                z = os.path.join(d, 'fertig.' + f)
                arg = dict(
                    titel=str(o.get('titel') or '')[:200],
                    person=str(o.get('person') or '')[:200],
                    nur=nur,
                    von=i / len(L),
                    bis=(i + (0.9 if f == 'm4a' else 1)) / len(L),
                )
                if f == 'm4a':
                    w = os.path.join(d, 'ton.wav')
                    schreibe(P, w, 'wav16', a, b, laut, **arg)
                    ton.aac(w, z, 2, 192000)
                else:
                    schreibe(P, z, f, a, b, laut, int(zahl(o.get('rate'), 64, 320, 192)), **arg)
                if i < len(L) - 1:
                    ablegen(z, zi)
            ziel = L[-1][0]
        ablegen(z, ziel)
        EXPORT.update(datei=ziel, hinweis='')
    except Abbruch:
        EXPORT.update(datei='')
    except Exception as e:
        traceback.print_exc()
        EXPORT.update(fehler='Der Export hat nicht geklappt: ' + str(getattr(e, 'text', e))[:300])
    finally:
        shutil.rmtree(d, ignore_errors=True)
        EXPORT.update(laeuft=False, nr=EXPORT['nr'] + 1)


def ablegen(q, z):
    """Fertige Datei an ihren Platz kopieren"""
    try:
        shutil.copyfile(q, z + '.teil')
        um.ersetze(z + '.teil', z)
    except PermissionError:
        raise RuntimeError(
            f'„{os.path.basename(z)}“ ist noch in einem anderen Programm geöffnet oder der Ordner ist geschützt.'
        )
    finally:
        os.path.exists(z + '.teil') and os.remove(z + '.teil')


@weg('POST', '/api/spur/export/{pid}')
def api_export(pid, d):
    """Speicherort wählen und Export beginnen"""
    P = plan(pid)
    f = d.get('format')
    if f not in FORMATE:
        fehl('Dieses Format gibt es nicht.')
    if f in ('mp4', 'mov') and not P.d['video']:
        fehl('In diesem Projekt ist kein Video.')
    if f in ('mp4', 'mov'):
        f = d['format'] = 'mov' if P.d['video']['datei'].endswith('.mov') and len(P.d['video']['clips']) == 1 else 'mp4'
    if f not in ('mp4', 'mov') and not P.dauer:
        fehl('Es gibt noch keinen Ton.')
    if any(j['projekt'] == pid for j in list(JOBS.values())):
        fehl('Der Klang wird noch verbessert. Bitte kurz warten.')
    if EXPORT['laeuft']:
        fehl('Es läuft schon ein Export.')
    e = um.einstellungen()
    o = e.get('export') if os.path.isdir(e.get('export') or '') else wz.AUSGABE
    z = fenster.speichern_unter(
        'Exportieren', FORMATE[f][0] + '|' + FORMATE[f][1], wz.dateiname({'name': P.d['name']}), '.' + f, o
    )
    if not z:
        return {}
    um.merke(export=os.path.dirname(z))
    EXPORT.update(
        laeuft=True, projekt=pid, text='Der Ton wird gemischt', anteil=0.0, fehler='', datei='', hinweis='', weg=False
    )
    threading.Thread(target=exportiere, args=(pid, P, z, d), daemon=True).start()
    return {'ziel': z}


@weg('POST', '/api/spur/export/{pid}/anhalten')
def api_export_weg(pid):
    """Export abbrechen"""
    EXPORT['weg'] = True
    return {}


@weg('POST', '/api/spur/zeigen')
def api_zeigen(d):
    """Exportierte Datei im Explorer zeigen"""
    import subprocess

    if EXPORT['datei'] and os.path.exists(EXPORT['datei']):
        subprocess.Popen(f'explorer /select,"{EXPORT["datei"]}"')
    return {}


@weg('GET', '/api/spur/messung/{pid}')
def api_messung(pid):
    """Lautheit und Spitze des ganzen Projekts"""
    P = plan(pid)
    n = round(P.dauer * HZ)
    if not n:
        fehl('Es gibt noch keinen Ton.')
    s = [0.0]

    def hole(a, k):
        x = mische(P, a, k, None, False) * P.gross
        s[0] = max(s[0], float(np.abs(x).max()) if len(x) else 0)
        return x

    l = lautheit(hole, n)
    return {'lautheit': round(l, 1), 'spitze': round(20 * np.log10(max(1e-6, s[0])), 1), 'dauer': P.dauer}

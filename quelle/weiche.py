# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verbindet Oberfläche und Rechenteil ohne Server: Das Fenster fängt die Anfragen der Seite ab und ruft hier direkt die passende Funktion auf. Es wird kein Port geöffnet."""

import inspect, json, mimetypes, os, re, traceback
from urllib.parse import parse_qsl, unquote, urlsplit


class Meldung(Exception):
    """Fehler mit verständlichem Text für die Oberfläche"""

    def __init__(self, status, text):
        super().__init__(text)
        self.status = status
        self.text = text


class Datei:
    """Antwort: eine Datei von der Platte"""

    def __init__(self, pfad, typ=None):
        self.pfad = pfad
        self.typ = (
            typ
            or {
                '.js': 'text/javascript; charset=utf-8',
                '.html': 'text/html; charset=utf-8',
                '.woff2': 'font/woff2',
                '.svg': 'image/svg+xml',
                '.json': 'application/json',
            }.get(os.path.splitext(pfad)[1])
            or mimetypes.guess_type(pfad)[0]
            or 'application/octet-stream'
        )


class Roh:
    """Antwort: rohe Daten"""

    def __init__(self, daten, typ='application/octet-stream', **kopf):
        self.daten = daten
        self.typ = typ
        self.kopf = kopf


WEGE = []
STUECK = 4 << 20


def weg(art, muster):
    """Legt fest, welche Funktion welche Anfrage beantwortet, zum Beispiel @weg("GET", "/api/start")"""

    def f(g):
        WEGE.append(
            (
                art,
                re.compile(
                    re.sub(r'\{(\w+):pfad\}', r'(?P<\1>.+)', re.sub(r'\{(\w+)\}', r'(?P<\1>[^/]+)', muster)) + '$'
                ),
                g,
                inspect.signature(g).parameters,
            )
        )
        return g

    return f


def _antwort(x, bereich):
    """Ergebnis einer Funktion in Status, Kopfzeilen und Daten umwandeln"""
    if isinstance(x, Roh):
        return 200, {'Content-Type': x.typ, **x.kopf}, x.daten
    if not isinstance(x, Datei):
        return 200, {'Content-Type': 'application/json; charset=utf-8'}, json.dumps(x, ensure_ascii=False).encode()
    if not os.path.isfile(x.pfad):
        raise Meldung(404, 'Datei nicht gefunden.')
    g = os.path.getsize(x.pfad)
    k = {'Content-Type': x.typ, 'Accept-Ranges': 'bytes'}
    m = re.match(r'bytes=(\d*)-(\d*)$', bereich or '')
    with open(x.pfad, 'rb') as f:
        if not m or not (m[1] or m[2]):
            return 200, k, f.read()
        a = int(m[1]) if m[1] else max(0, g - int(m[2]))
        b = min(
            g - 1, int(m[2]) if m[1] and m[2] else g - 1, a + STUECK - 1
        )  # Ton und Video kommen in Stücken, damit Springen schnell geht
        if a >= g:
            return 416, {**k, 'Content-Range': f'bytes */{g}'}, b''
        f.seek(a)
        return 206, {**k, 'Content-Range': f'bytes {a}-{b}/{g}'}, f.read(b - a + 1)


def rufe(art, adresse, koerper=b'', bereich=None):
    """(Status, Kopfzeilen, Inhalt)"""
    u = urlsplit(adresse)
    w = unquote(u.path)
    try:
        for a, m, g, P in WEGE:
            t = m.match(w) if a == art else None
            if not t:
                continue
            q = dict(parse_qsl(u.query))
            k = {}
            for n, p in P.items():
                if n == 'koerper':
                    k[n] = koerper
                elif n == 'd':
                    k[n] = json.loads(koerper) if koerper else {}
                elif n in t.groupdict() or n in q:
                    v = t.groupdict().get(n, q.get(n))
                    k[n] = p.annotation(v) if p.annotation in (int, float) else v
            return _antwort(g(**k), bereich)
        raise Meldung(404, 'Nicht gefunden.')
    except Meldung as e:
        s, t = e.status, e.text
    except Exception as e:
        traceback.print_exc()
        s, t = 500, 'Das hat nicht geklappt: ' + str(e)[:300]
    return (
        s,
        {'Content-Type': 'application/json; charset=utf-8'},
        json.dumps({'detail': t}, ensure_ascii=False).encode(),
    )

# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rechenteil der App: Aufnahmen verwalten, Sätzen zuordnen, auf der Zeitleiste schneiden, Klang verbessern, Videos vertonen und bauen.
Oberfläche: oberflaeche/. Zuordnen: stimmen_zuordnen.py, Tonkurve: stimmen_kurve.py, Ton und MP4: stimmen_ton.py, Rauschen und Klang: stimmen_klang.py, Videobau: bauen.py.
Jede Funktion mit @weg beantwortet eine Anfrage der Oberfläche (siehe weiche.py). Alles läuft auf diesem Rechner."""

import os, re, sys, json, time, threading, traceback, random, unicodedata, hashlib, shutil
import numpy as np
from concurrent.futures import ThreadPoolExecutor
import umgebung as um, fenster, stimmen_ton as ton, stimmen_kurve as kurve, stimmen_zuordnen as zu, stimmen_klang as kl, bauen, stimme_wandeln as wandeln
from weiche import Meldung, Datei, Roh, weg


def fehl(t):
    """Mit einer verständlichen Meldung abbrechen"""
    raise Meldung(400, t)


# ---- Ordner ----
AUSGABE = PROJEKTE = ''
LEHR = ''


def ist_lehr(d):
    """Ist das ein Ordner mit Drehbüchern?"""
    return bool(d) and all(os.path.exists(os.path.join(d, x)) for x in ('szenen', 'film.html', 'film.js'))


def ordner_setzen(d):
    """Arbeitsordner: fertige Dateien, darin projekte/ mit allen Aufnahmen"""
    global AUSGABE, PROJEKTE
    q = os.path.join(d, 'projekte')
    os.makedirs(q, exist_ok=True)
    AUSGABE, PROJEKTE = os.path.abspath(d), os.path.abspath(q)
    OFFENE_PROJEKTE.clear()
    VERLAUF.clear()
    BOGEN.clear()
    RAUSCH.clear()


def ordner_laden():
    """Zuletzt benutzte Ordner. Liegt neben der App schon ein Ordner „stimmen-ausgabe“, wird der genommen"""
    global LEHR
    e = um.einstellungen()
    d = e.get('ordner') or next(
        (x for x in (os.path.join(um.EXE, 'stimmen-ausgabe'),) if os.path.isdir(os.path.join(x, 'projekte'))), ''
    )
    l = e.get('lehr', os.path.join(um.EXE, 'programm'))
    LEHR = l if ist_lehr(l) else ''
    if d and os.path.isdir(d):
        ordner_setzen(d)


START = [os.path.abspath(x) for x in sys.argv[1:2] if os.path.isfile(x)]  # Datei auf die Exe gezogen oder „Öffnen mit“


@weg('POST', '/api/startdatei')
def api_startdatei(d):
    """Datei, mit der die App gestartet wurde"""
    return {'pfad': START.pop() if START else ''}


@weg('GET', '/api/ordner')
def api_ordner_stand():
    """Eingestellte Ordner und Fassung"""
    return {'ordner': AUSGABE, 'vorschlag': um.vorschlag(), 'lehr': LEHR, 'version': um.VERSION, 'tragbar': um.TRAGBAR}


@weg('POST', '/api/ordner/waehlen')
def api_ordner_waehlen(d):
    """Arbeitsordner wählen"""
    if BAU['laeuft']:
        fehl('Es wird gerade ein Video gebaut. Bitte kurz warten.')
    z = (
        um.vorschlag()
        if d.get('vorschlag')
        else fenster.waehle_ordner('Wo sollen Aufnahmen, Projekte und fertige Dateien liegen?', AUSGABE)
    )
    if z:
        if os.path.basename(z).lower() == 'projekte' and any(
            os.path.exists(os.path.join(z, x, 'projekt.json')) for x in os.listdir(z)
        ):
            z = os.path.dirname(z)
        try:
            ordner_setzen(z)
        except OSError:
            fehl('In diesen Ordner darf die App nicht schreiben. Bitte einen anderen wählen.')
        um.merke(ordner=AUSGABE)
    return api_ordner_stand()


@weg('POST', '/api/tragbar')
def api_tragbar():
    """Ordner neben der Exe anlegen. Ab dem nächsten Start liegt alles darin"""
    try:
        os.makedirs(um.STICK, exist_ok=True)
    except OSError:
        fehl(
            'Neben der App lässt sich kein Ordner anlegen. Leg die Exe zuerst in einen anderen Ordner oder auf den USB-Stick.'
        )
    return {'ordner': um.STICK}


@weg('POST', '/api/lehr/waehlen')
def api_lehr_waehlen(d):
    """Ordner mit Drehbüchern wählen"""
    global LEHR
    if d.get('weg'):
        LEHR = ''
        um.merke(lehr='')
        return api_ordner_stand()
    z = fenster.waehle_ordner('Ordner mit den Drehbüchern der Lehrvideos (darin liegen „szenen“ und „film.js“)', LEHR)
    if z and not ist_lehr(z):
        fehl(
            'In diesem Ordner liegen keine Drehbücher. Er muss den Unterordner „szenen“ und die Datei „film.js“ enthalten.'
        )
    if z:
        LEHR = os.path.abspath(z)
        FILME.clear()
        um.merke(lehr=LEHR)
    return api_ordner_stand()


def beschaeftigt():
    """Text für die Rückfrage beim Schließen, leer wenn nichts läuft"""
    return (
        'Es läuft noch eine Aufnahme.'
        if ZUSTAND['nimmt']
        else 'Eine Aufnahme ist noch nicht gespeichert.'
        if ZUSTAND['offen']
        else 'Es wird gerade ein Video gebaut.'
        if BAU['laeuft']
        else 'Es wird gerade gesprochen.'
        if SPRICHT['laeuft']
        else 'Es wird gerade ein Sprachmodell heruntergeladen. Beim nächsten Mal geht es an derselben Stelle weiter.'
        if ki_laedt()
        else WEITERES()
    )


SPRICHT = {'laeuft': False, 'text': '', 'schritt': 0, 'von': 0, 'projekt': None, 'fehler': '', 'nr': 0}
ki_laedt = lambda: False  # Zusatz „Stimme klonen“ (ki_sprechen.py)
ZUSTAND = {'nimmt': False, 'offen': False}


@weg('POST', '/api/zustand')
def api_zustand(d):
    """Die Oberfläche meldet, ob gerade aufgenommen wird"""
    ZUSTAND.update({k: bool(d[k]) for k in ZUSTAND if k in d})
    return {}


def extern(u):
    """Adresse im normalen Browser öffnen"""
    if u.startswith('https://'):
        os.startfile(u)


# ---- Oberfläche ----
@weg('GET', '/')
def seite():
    """Die Oberfläche"""
    return Datei(os.path.join(um.OBERFLAECHE, 'index.html'))


@weg('GET', '/o/{n}')
def teil(n):
    """Skripte, Stylesheets und Bilder der Oberfläche"""
    return Datei(os.path.join(um.OBERFLAECHE, os.path.basename(n)))


def lehrdatei(n):
    """Datei aus dem Drehbuch-Ordner, nie von außerhalb"""
    f = os.path.realpath(os.path.join(LEHR, n))
    if not LEHR or not f.startswith(os.path.realpath(LEHR) + os.sep):
        raise Meldung(404, 'Nicht gefunden.')
    return f


@weg('GET', '/lehr/{n:pfad}')
def api_lehr(n):
    """Datei aus dem Drehbuch-Ordner"""
    return Datei(lehrdatei(n))


# ---- Drehbücher ----
FILME = {}  # Nummer -> {t: Titel, p: Titelbild, s: [[Abschnitt, [Sätze]]]}. Die Drehbücher sind JavaScript, deshalb liest sie die Oberfläche und meldet den Inhalt hierher


def film(f):
    """Drehbuch eines Lehrvideos"""
    if f not in FILME:
        fehl('Das Drehbuch zu diesem Video fehlt. Wähle auf der Startseite den Ordner mit den Drehbüchern.')
    return FILME[f]


@weg('GET', '/api/drehbuecher')
def api_drehbuecher():
    """Liste der Drehbücher"""
    return (
        [
            {'nr': x[:-3], 'm': os.path.getmtime(os.path.join(LEHR, 'szenen', x))}
            for x in sorted(os.listdir(os.path.join(LEHR, 'szenen')))
            if re.fullmatch(r'[\w.]{1,8}\.js', x)
        ]
        if LEHR
        else []
    )


@weg('POST', '/api/drehbuecher')
def api_drehbuecher_melden(d):
    """Die Oberfläche liefert den Inhalt der Drehbücher"""
    FILME.clear()
    FILME.update(d)
    return {}


# ---- Projekte ----
OFFENE_PROJEKTE = {}
SCHLOSS = threading.RLock()


def ordner(pid):
    """Projektordner"""
    if not re.fullmatch(r'[\w-]{1,80}', pid):
        raise Meldung(404, 'Projekt nicht gefunden.')
    return os.path.join(PROJEKTE, pid)


def hole(pid):
    """Projekt laden, danach bleibt es im Speicher"""
    with SCHLOSS:
        if pid not in OFFENE_PROJEKTE:
            f = os.path.join(ordner(pid), 'projekt.json')
            if not os.path.exists(f):
                raise Meldung(404, 'Projekt nicht gefunden.')
            p = json.load(open(f, encoding='utf8'))
            p.setdefault('film', None)
            p.setdefault('klang', 'klar')
            p.setdefault('aufnahmen', [])
            p.setdefault('frei', False)
            p.setdefault('fein', None)
            p.setdefault('wandel', None)
            for x in p['saetze']:
                x.setdefault('sag', x['text'])
                x.setdefault('geprueft', False)
                x.setdefault('ton', '')
                x.setdefault('eigen', '')
            for f in [f for x in p['saetze'] for f in x['fassungen']]:
                f.setdefault('regler', {})
                f.setdefault('teile', [[0, f['dauer'], 0]])  # Projekte aus der ersten Fassung
            OFFENE_PROJEKTE[pid] = p
            da_ = {f['datei'] for x in p['saetze'] for f in x['fassungen']}
            for d in os.listdir(ordner(pid)):  # Versuche, die nach dem Schließen niemand mehr braucht
                if re.fullmatch(r's\d+_\d+_\d+\.wav(\.json)?', d) and d.removesuffix('.json') not in da_:
                    os.remove(os.path.join(ordner(pid), d))
        return OFFENE_PROJEKTE[pid]


VERLAUF = {}
RECHNER = ThreadPoolExecutor(min(6, os.cpu_count() or 2))


def stand_(p):
    """Teile des Projekts, die Rückgängig zurückholt"""
    return [p['saetze'], p['start'], p['klang'], p.get('fein'), p.get('wandel')]


def werte(p):
    """Klangeinstellungen des Projekts"""
    return kl.stufe(p['klang'], p.get('fein'))


def merke(p):
    """Zustand für „Rückgängig“ aufheben, immer vor einer Änderung"""
    V = VERLAUF.setdefault(p['id'], {'z': [], 'v': []})
    V['z'] = V['z'][-99:] + [json.dumps(stand_(p))]
    V['v'] = []


def sichere(p):
    """Projekt speichern: erst in eine neue Datei, dann tauschen"""
    with SCHLOSS:
        p['v'] += 1
        p['geaendert'] = time.time()
        f = os.path.join(ordner(p['id']), 'projekt.json')
        with open(f + '.neu', 'w', encoding='utf8') as h:
            json.dump(p, h, ensure_ascii=False, indent=1)
        um.ersetze(f + '.neu', f)


def satz(p, i):
    """Satz mit der Kennung i"""
    x = next((x for x in p['saetze'] if x['id'] == i), None)
    if not x:
        raise Meldung(404, 'Satz nicht gefunden.')
    return x


def da(p):
    """Alle Sätze, die nicht weggelassen sind"""
    return [x for x in p['saetze'] if not x['weg']]


def gewaehlt(x):
    """Gewählter Versuch eines Satzes"""
    return x['fassungen'][x['wahl']] if x['fassungen'] else None


def pfad(p, f):
    """Tondatei eines Versuchs"""
    return os.path.join(ordner(p['id']), f['datei'])


def analyse(p, f):
    """Tonkurve und Welle eines Versuchs, neben der Tondatei gespeichert"""
    j = pfad(p, f) + '.json'
    if os.path.exists(j):
        A = json.load(open(j, encoding='utf8'))
        if A.get('messung') == kurve.MESSUNG:
            return A
    A = kurve.analyse(ton.lies(pfad(p, f)), ton.HZ)
    with open(j + f'.{threading.get_ident()}', 'w', encoding='utf8') as h:
        json.dump(A, h)
    um.ersetze(h.name, j)
    return A


BOGEN = {}
RAUSCH = {}


def rausch(p, f, a):
    """(Rauschbild, Dauertöne) der Aufnahme, aus der ein Versuch stammt. Alte Projekte ohne Aufnahme: aus dem Versuch selbst"""
    n = f.get('aufnahme')
    w = os.path.join(ordner(p['id']), n) if n else ''
    if not os.path.exists(w):
        return kl.rauschbild(a), []
    if (p['id'], n) not in RAUSCH:
        b = ton.lies(w)
        T = kl.brummtoene(b)
        b = kl.ohne_brummen(b, T)
        RAUSCH[p['id'], n] = kl.rauschbild(b, zu.inseln(ton.pegel(b))), T
    return RAUSCH[p['id'], n]


def klang(p, f):
    """Ton eines Versuchs: entrauscht, mit angewandter Tonkurve und veränderter Stimme"""
    s = werte(p)
    w = p.get('wandel')
    k = (p['id'], f['datei'], s and s['rausch'], json.dumps([f['regler'], w], sort_keys=True))
    if k not in BOGEN:
        if len(BOGEN) > 400:
            BOGEN.clear()
        a = ton.lies(pfad(p, f))
        if s and s['rausch']:
            R, T = rausch(p, f, a)
            a = kl.entrausche(kl.ohne_brummen(a, T), R, s)
        a = a if kurve.neutral(f['regler']) else kurve.biege(a, ton.HZ, analyse(p, f), f['regler'])
        BOGEN[k] = wandeln.wandle(a, w)
    return BOGEN[k]


def tempo(f):
    """Eingestelltes Sprechtempo"""
    return float(f['regler'].get('tempo', 1))


def stuecke(p, x):
    """[(Ton, Pause danach)] eines Satzes, geschnitten wie auf der Zeitleiste"""
    f = gewaehlt(x)
    a = klang(p, f)
    q = ton.HZ / tempo(f)
    T = f['teile']
    return [
        (
            a[int(v * q) : int(b * q)],
            x['pause'] if i == len(T) - 1 else z,
            i < len(T) - 1 and not z and T[i + 1][0] == b,
        )
        for i, (v, b, z) in enumerate(T)
    ]


# ---- Aufnahmen ----
def pruefe(a):
    """Bricht bei leeren Aufnahmen ab, sonst Hinweise zur Qualität"""
    if len(a) < ton.HZ * 0.4:
        fehl('Die Aufnahme ist leer oder zu kurz.')
    p = ton.pegel(a)
    laut = np.percentile(p, 95)
    h = []
    if laut < 0.002:
        fehl('Es ist fast nichts zu hören. Ist das richtige Mikrofon gewählt?')
    if (np.abs(a) > 0.985).mean() > 0.0003:
        h.append('Die Aufnahme ist übersteuert, also zu laut. Geh etwas weiter weg vom Mikrofon.')
    if laut < 0.012:
        h.append('Die Aufnahme ist sehr leise. Geh näher ans Mikrofon.')
    if len(a) > ton.HZ * 4 and 20 * np.log10(laut / np.percentile(p, 5)) < 22:
        h.append('Im Hintergrund ist viel Rauschen oder Hall zu hören.')
    return h


def ablegen(p, a):
    """Aufnahme speichern (gleich laut, geöffnete Dateien so laut wie sie sind), bevor irgendetwas anderes schiefgehen kann. Rückgabe: (Ton, Eintrag)"""
    n = 1 + max([int(x['datei'].split('_')[1][:-4]) for x in p['aufnahmen']] + [0])
    a = a if p.get('offen') else ton.gleichlaut(a)
    e = {'datei': f'aufnahme_{n}.wav', 'dauer': round(len(a) / ton.HZ, 2), 'rest': []}
    ton.schreibe(os.path.join(ordner(p['id']), e['datei']), a)
    g = ton.pegel(a)
    r = os.path.join(ordner(p['id']), 'raumton.wav')
    if not os.path.exists(r) or not p['aufnahmen']:
        ton.schreibe(r, ton.raumton(a, zu.inseln(g), g))
    with SCHLOSS:
        p['aufnahmen'].append(e)
        sichere(p)
    return a, e


def fassung(p, x, a, e, V, art):
    """Aus einem Versuch (Stellen in der Aufnahme) eine eigene Tondatei mit etwas Luft an den Rändern machen: Dann lassen sich die Ränder auf der Zeitleiste wieder aufziehen"""
    T = V['teile']
    o = max(0.0, round(T[0][0] - 0.6, 2))
    b = min(len(a) / ton.HZ, T[-1][1] + 0.6)
    n = f's{x["id"]}_{int(time.time() * 1000) % 10**10}_{random.randrange(1000)}.wav'
    ton.schreibe(os.path.join(ordner(p['id']), n), a[int(o * ton.HZ) : int(b * ton.HZ)])
    aus = []
    for i, (v, w) in enumerate(T):
        l = T[i + 1][0] - w if i < len(T) - 1 else 0
        aus.append([round(v - o, 2), round(w - o, 2), round(l if l < 0.7 else 0.45, 2)])
    return {
        'datei': n,
        'dauer': round(b - o, 2),
        'art': art,
        'regler': {},
        'teile': aus,
        'aufnahme': e['datei'],
        'stellen': T,
        'fehlt': V.get('fehlt', []),
        'unsicher': V.get('unsicher', False),
        'voll': V.get('voll', True),
    }


def pausen(p):
    """Pausen nach den Sätzen: so, wie sie gesprochen wurden, in vernünftigen Grenzen. Vor einem neuen Abschnitt länger, nach einer Denkfrage Zeit zum Nachdenken"""
    L = da(p)
    for x, y in zip(L, L[1:] + [None]):
        f = gewaehlt(x)
        if f and f.get('ki') and x.get('natur'):
            continue  # geklonte Sätze: Pause aus der Sprechprobe
        g = gewaehlt(y) if y else None
        l = (
            g['stellen'][0][0] - f['stellen'][-1][1]
            if f and g and f.get('stellen') and g.get('stellen') and f['aufnahme'] == g['aufnahme']
            else None
        )
        l = 0.4 if l is None or l < 0 or l > 4 else l
        neu = bool(y and y['absatz'])
        x['natur'] = round(max(x.get('denk') or 0, min(1.5, max(0.9, l)) if neu else min(0.8, max(0.1, l))), 2)


def zuordnen(p, a, e, X, art, h):
    """Aufnahme den Sätzen X zuordnen. Rückgabe: Zahl der gefundenen Sätze"""
    try:
        E, rest = zu.ordne(a, ton.HZ, [x['sag'] for x in X])
    except zu.KeineErkennung as f:
        print('Keine Erkennung:', f)
        E, rest = zu.ordne_nach_laenge(a, ton.HZ, [x['sag'] for x in X])
        h.append(
            'Auf diesem Rechner fehlt die deutsche Spracherkennung von Windows. Die Sätze sind deshalb nur nach ihrer Länge geteilt, bitte alle kurz prüfen.'
        )
    n = 0
    with SCHLOSS:
        merke(p)
        neu = set()
        for x, V in zip(X, E):
            if not V:
                continue
            k = zu.bester(V)
            alt = len(x['fassungen'])
            x['fassungen'] += [fassung(p, x, a, e, v, art) for v in V]
            if V[k]['voll'] or not alt:
                x['wahl'] = alt + k
                x['geprueft'] = False
            n += 1
            neu.add(x['id']) if not alt else None
        e['rest'] = [list(r) for r in rest]
        pausen(p)
        for x in p['saetze']:
            if x['id'] in neu:
                x['pause'] = x['natur']
        sichere(p)
    return n


def ton_aus(koerper):
    """Aufnahme aus dem Mikrofon (WAV von der Oberfläche)"""
    f = os.path.join(ordner_zwischen(), f'aufnahme_{time.time_ns()}.wav')
    try:
        with open(f, 'wb') as h:
            h.write(koerper)
        return ton.lade(f)
    finally:
        os.path.exists(f) and os.remove(f)


def ordner_zwischen():
    """Ordner für vorläufige Dateien"""
    d = os.path.join(um.LOKAL, 'zwischen')
    os.makedirs(d, exist_ok=True)
    return d


# ---- Schnittstelle für die Oberfläche ----
@weg('GET', '/api/stand')
def api_stand(p=''):
    """Was gerade im Hintergrund läuft"""
    return {'bau': BAU, 'spricht': SPRICHT, 'v': hole(p)['v'] if p else 0}


@weg('GET', '/api/start')
def api_start():
    """Alles für die Startseite"""
    if not PROJEKTE:
        return {'filme': [], 'projekte': [], **api_ordner_stand()}
    L = WEITERE()
    for d in os.listdir(PROJEKTE):
        if os.path.exists(os.path.join(PROJEKTE, d, 'spuren.json')):
            continue
        try:
            p = OFFENE_PROJEKTE.get(d) or json.load(open(os.path.join(PROJEKTE, d, 'projekt.json'), encoding='utf8'))
            L.append(
                {
                    'id': d,
                    'name': p['name'],
                    'film': p.get('film'),
                    'saetze': len(da(p)),
                    'fertig': sum(bool(x['fassungen']) for x in da(p)),
                    'geaendert': p['geaendert'],
                    'frei': p.get('frei', False),
                    'welle': MINI(os.path.join(PROJEKTE, d, 'aufnahme_1.wav')),
                }
            )
        except Exception:
            pass
    return {
        'filme': [{'nr': f, 'titel': b['t']} for f, b in FILME.items()],
        'projekte': sorted(L, key=lambda x: -x['geaendert']),
        **api_ordner_stand(),
    }


def abdruck(p):
    """Kurze Kennung des Inhalts. Daran erkennt man, ob ein Video veraltet ist"""
    return hashlib.sha1(
        json.dumps(
            [
                p['start'],
                [p['klang'], p['fein']] if p.get('fein') else p['klang'],
                *([p['wandel']] if p.get('wandel') else []),
                [
                    [x['id'], x['text'], x['pause'], (f := gewaehlt(x)) and [f['datei'], f['teile'], f['regler']]]
                    for x in da(p)
                ],
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()[:12]  # ändert sich mit allem, was man im Video merkt


def zeige(p):
    """Projekt für die Oberfläche aufbereiten"""
    V = VERLAUF.get(p['id'], {})
    return {
        **p,
        'veraltet': bool(p['video'] and p['video'].get('gebaut') and p['video']['gebaut'] != abdruck(p)),
        'zurueck': len(V.get('z', [])),
        'vor': len(V.get('v', [])),
        'saetze': da(p),
    }


@weg('POST', '/api/projekt')
def api_neu(d):
    """Neues Projekt"""
    if not PROJEKTE:
        fehl('Bitte zuerst einen Speicherort wählen.')
    S = []
    f = d.get('film') or None
    offen = bool(d.get('frei'))
    if f:
        b = film(f)
        name = f'{f} {b["t"]}'
        for k, (t, Z) in enumerate(b['s']):
            for j, s in enumerate(Z):
                q = s.split('|')
                S.append(
                    {
                        'text': q[0],
                        'sag': bauen.sprich(s),
                        'absatz': j == 0 and k > 0,
                        'szene': [k, j],
                        'titel': t,
                        'denk': float(q[2]) if len(q) > 2 else 0,
                    }
                )
    elif offen:
        name = (d.get('name') or '').strip()[:60] or 'Aufnahme ' + time.strftime('%d.%m.%Y %H.%M')
    else:
        S = [{'text': t, 'sag': t, 'absatz': ab and i > 0} for i, (t, ab) in enumerate(ton.saetze(d.get('text')))]
        if not S:
            fehl('Bitte zuerst ein Video wählen oder einen Text eingeben.')
        name = (d.get('name') or '').strip()[:60] or S[0]['text'][:40].rstrip('.!?… ')
    k = (
        re.sub(
            r'[^A-Za-z0-9]+',
            '-',
            unicodedata.normalize('NFKD', name.replace('ß', 'ss')).encode('ascii', 'ignore').decode(),
        ).strip('-')[:40]
        or 'Projekt'
    )
    pid = time.strftime('%Y-%m-%d_%H%M%S_') + f'{random.randrange(1000):03}_' + k
    os.makedirs(ordner(pid))
    p = {
        'id': pid,
        'name': name,
        'film': f,
        'frei': offen,
        'klang': 'weich',
        'fein': None,
        'wandel': None,
        'start': 0.45,
        'video': None,
        'aufnahmen': [],
        'zaehler': len(S),
        'v': 0,
        'geaendert': 0,
        'saetze': [
            {
                'id': i + 1,
                'pause': 0.4,
                'weg': False,
                'geprueft': False,
                'fassungen': [],
                'wahl': -1,
                'ton': '',
                'eigen': '',
                **x,
            }
            for i, x in enumerate(S)
        ],
    }
    if d.get('offen'):
        p.update(offen=True, klang='aus', start=0)  # geöffnete Datei: klingt zuerst genau wie vorher
    OFFENE_PROJEKTE[pid] = p
    sichere(p)
    return zeige(p)


@weg('GET', '/api/projekt/{pid}')
def api_projekt(pid):
    """Projekt öffnen"""
    return zeige(hole(pid))


@weg('POST', '/api/projekt/{pid}')
def api_projekt_aendern(pid, d):
    """Projekt umbenennen"""
    p = hole(pid)
    if d.get('name', '').strip():
        p['name'] = d['name'].strip()[:60]
        sichere(p)
    return zeige(p)


DATEIEN = 'Ton und Video|*.wav;*.mp3;*.m4a;*.flac;*.ogg;*.opus;*.aac;*.wma;*.aif;*.aiff;*.mp4;*.m4v;*.mov;*.mkv;*.avi;*.wmv|Alle Dateien|*.*'


def aufnehmen(p, a):
    """Aufnahme ablegen und zuordnen: nach Text, sonst als freie Stücke"""
    h = [] if p.get('offen') else pruefe(a)
    b, e = ablegen(p, a)
    art = 'aus der Aufnahme' if len(p['aufnahmen']) == 1 else f'aus Aufnahme {len(p["aufnahmen"])}'
    n = zerlege_frei(p, b, e, art) if p['frei'] else zuordnen(p, b, e, da(p), art, h)
    return {**zeige(p), 'gefunden': n, 'hinweise': h}


FREI = {'sag': '', 'absatz': False, 'weg': False, 'geprueft': True, 'wahl': 0, 'ton': '', 'eigen': ''}


def zerlege_frei(p, a, e, art):
    """Ohne Text: Jedes Sprechstück wird ein eigenes Stück auf der Zeitleiste, die Pausen bleiben wie aufgenommen"""
    T = (
        [[0, round(len(a) / ton.HZ, 2)]] if p.get('offen') else zu.stuecke(a, ton.HZ)
    )  # geöffnete Dateien bleiben ganz, geteilt wird erst auf Wunsch
    if not T:
        fehl('Es ist keine Sprache zu hören.')
    with SCHLOSS:
        if p['saetze']:
            merke(p)  # sonst stünde nach „Rückgängig“ ein leeres Projekt da
        for i, (v, b) in enumerate(T):
            p['zaehler'] += 1
            x = {'id': p['zaehler'], 'text': f'Stück {p["zaehler"]}', **FREI}
            x['fassungen'] = []
            x['pause'] = x['natur'] = round(max(0, T[i + 1][0] - b), 2) if i < len(T) - 1 else 0.5
            x['fassungen'].append(fassung(p, x, a, e, {'teile': [[v, b]]}, art))
            p['saetze'].append(x)
        sichere(p)
    return len(T)


@weg('POST', '/api/oeffnen')
def api_oeffnen(d):
    """Der schnelle Einstieg: eine Ton- oder Videodatei wählen (oder d['pfad']) und sofort bearbeiten. Die Datei selbst bleibt unberührt, die App arbeitet mit einer Kopie"""
    f = str(d.get('pfad') or '') or fenster.waehle_datei('Datei öffnen', DATEIEN)
    if not f:
        return {}
    if not os.path.isfile(f):
        fehl('Diese Datei gibt es nicht.')
    if not PROJEKTE:
        api_ordner_waehlen({'vorschlag': True})
    a = ton.lade(f)
    if len(a) < ton.HZ * 0.1:
        fehl('In dieser Datei ist kein Ton.')
    p = OFFENE_PROJEKTE[api_neu({'frei': True, 'name': os.path.splitext(os.path.basename(f))[0], 'offen': True})['id']]
    r = aufnehmen(p, a)
    r['hinweise'] = []
    if os.path.splitext(f)[1].lower() in ('.mp4', '.mov', '.m4v'):
        try:
            nimm_video(p, f)
        except Meldung as e:
            if 'kein Bild' not in e.text:
                r['hinweise'].append('Nur der Ton ist geöffnet, das Bild nicht. ' + e.text)
    return {**r, **zeige(p)}


@weg('POST', '/api/teilen/{pid}')
def api_teilen(pid):
    """Freie Stücke an ihren Sprechpausen in einzelne Stücke teilen. An Zeiten und Klang ändert sich dabei nichts"""
    p = hole(pid)
    N = []
    A = {}
    if not p['frei']:
        fehl('Dieses Projekt ist schon nach Sätzen geteilt.')
    with SCHLOSS:
        alt = da(p)
        start = p['start']
        nr = p['zaehler']

        def pause(l):  # Stille gehört zur Pause nach dem letzten Stück, ganz am Anfang zum Beginn
            nonlocal start
            if N:
                N[-1]['pause'] = round(N[-1]['pause'] + l, 3)
            else:
                start = round(start + l, 3)

        for x in alt:
            f = gewaehlt(x)
            if not f:
                continue
            g = A.setdefault(f['datei'], ton.lies(pfad(p, f)))
            q = tempo(f)
            T = f['teile']
            for i, (v, b, z) in enumerate(T):
                z = x['pause'] if i == len(T) - 1 else z
                I = [
                    (max(v, v + s), min(b, v + t)) for s, t in zu.stuecke(g[int(v * ton.HZ) : int(b * ton.HZ)], ton.HZ)
                ] or [(v, b)]
                c = v
                for s, t in I:
                    pause((s - c) / q)
                    nr += 1
                    o = max(0.0, round(s - 0.6, 2))
                    w = min(len(g) / ton.HZ, t + 0.6)
                    n = f's{nr}_{int(time.time() * 1000) % 10**10}_{random.randrange(1000)}.wav'
                    ton.schreibe(os.path.join(ordner(pid), n), g[int(o * ton.HZ) : int(w * ton.HZ)])
                    m = max(0.0, round(f['stellen'][0][0] - 0.6, 2)) if f.get('stellen') else 0
                    N.append(
                        {
                            'id': nr,
                            'text': f'Stück {nr}',
                            **FREI,
                            'pause': 0,
                            'natur': 0,
                            'fassungen': [
                                {
                                    'datei': n,
                                    'dauer': round(w - o, 2),
                                    'art': f['art'],
                                    'regler': {
                                        k: y for k, y in f['regler'].items() if k in ('lage', 'melodie', 'tempo')
                                    },
                                    'teile': [[round(s - o, 3), round(t - o, 3), 0]],
                                    'aufnahme': f.get('aufnahme'),
                                    'stellen': [[round(m + s, 2), round(m + t, 2)]],
                                    'fehlt': [],
                                    'unsicher': False,
                                    'voll': True,
                                }
                            ],
                        }
                    )
                    c = t
                pause((b - c) / q + z)
        if len(N) <= sum(len(gewaehlt(x)['teile']) for x in alt if gewaehlt(x)):
            return {**zeige(p), 'gefunden': 0}
        for x in N:
            x['natur'] = x['pause']
        for i, x in enumerate(N, 1):
            x['text'] = f'Stück {i}'
        merke(p)
        p['zaehler'] = nr
        p['start'] = start
        for x in alt:
            x['weg'] = True
        p['saetze'] += N
        sichere(p)
    return {**zeige(p), 'gefunden': len(N)}


@weg('POST', '/api/aufnahme/{pid}')
def api_aufnahme(pid, koerper):
    """Aufnahme aus dem Mikrofon übernehmen"""
    return aufnehmen(hole(pid), ton_aus(koerper))


@weg('POST', '/api/datei/ton')
def api_datei_ton(d):
    """Tondatei auswählen, noch ohne sie zu lesen"""
    return {'pfad': fenster.waehle_datei('Tondatei wählen', DATEIEN)}


@weg('POST', '/api/laden/{pid}')
def api_laden(pid, d):
    """Aufnahme aus einer Datei übernehmen"""
    p = hole(pid)
    f = str(d.get('pfad', ''))
    if not os.path.isfile(f):
        fehl('Die Datei ist nicht mehr da.')
    return aufnehmen(p, ton.lade(f))


@weg('POST', '/api/sichern/{pid}')
def api_sichern(pid, koerper):
    """Eine Aufnahme, mit der etwas schiefging, als Datei retten"""
    f = frei({'name': hole(pid)['name'] + ' Aufnahme'}, '.wav')
    with open(f, 'wb') as h:
        h.write(koerper)
    return {'datei': os.path.basename(f)}


@weg('POST', '/api/nach/{pid}/{i}')
def api_nach(pid, i: int, koerper):
    """Einen einzelnen Satz neu eingesprochen"""
    p = hole(pid)
    x = satz(p, i)
    a = ton_aus(koerper)
    h = pruefe(a)
    b = ton.gleichlaut(a)
    I = zu.inseln(ton.pegel(b))
    n = 1 + max([int(y['datei'].split('_')[1][:-4]) for y in p['aufnahmen']] + [0])
    e = {'datei': f'aufnahme_{n}.wav', 'dauer': round(len(b) / ton.HZ, 2), 'rest': [], 'satz': i}
    V = []
    k = -1
    if not p['frei']:
        try:
            V, _ = zu.ordne(b, ton.HZ, [x['sag']])
            V = V[0]
            k = zu.bester(V)
        except zu.KeineErkennung:
            pass
    ton.schreibe(os.path.join(ordner(pid), e['datei']), b)
    if not V or V[k]['anteil'] < 0.5:
        V = [
            {'teile': [[max(0, v * zu.SCHRITT - 0.05), w * zu.SCHRITT + 0.1] for v, w in I], 'fehlt': [], 'voll': True}
        ]
        k = 0  # etwas anderes gesagt als im Text: alles nehmen
    if not V[0]['teile']:
        fehl('Es ist keine Sprache zu hören.')
    with SCHLOSS:
        merke(p)
        p['aufnahmen'].append(e)
        x['fassungen'].append(fassung(p, x, b, e, V[k], 'neu eingesprochen'))
        x['wahl'] = len(x['fassungen']) - 1
        x['geprueft'] = p['frei']
        sichere(p)
    return {**zeige(p), 'hinweise': h}


@weg('POST', '/api/stelle/{pid}/{i}')
def api_stelle(pid, i: int, d):
    """Eine von Hand gewählte Stelle der Aufnahme einem Satz geben"""
    p = hole(pid)
    x = satz(p, i)
    e = next((e for e in p['aufnahmen'] if e['datei'] == d.get('aufnahme')), None)
    if not e:
        fehl('Aufnahme nicht gefunden.')
    v, b = zahl(d['von'], 0, e['dauer']), zahl(d['bis'], 0, e['dauer'])
    if b - v < 0.1:
        fehl('Die Stelle ist zu kurz.')
    a = ton.lies(os.path.join(ordner(pid), e['datei']))
    I = [
        (max(v, s * zu.SCHRITT - 0.05), min(b, t * zu.SCHRITT + 0.1))
        for s, t in zu.inseln(ton.pegel(a))
        if t * zu.SCHRITT > v + 0.05 and s * zu.SCHRITT < b - 0.05
    ]
    T = []
    for s, t in I or [(v, b)]:
        if T and s < T[-1][1]:
            s = T[-1][1]
        if t - s >= 0.05:
            T.append([round(s, 2), round(t, 2)])
    with SCHLOSS:
        merke(p)
        x['fassungen'].append(fassung(p, x, a, e, {'teile': T}, 'von Hand gewählt'))
        x['wahl'] = len(x['fassungen']) - 1
        x['geprueft'] = True
        sichere(p)
    return zeige(p)


def zahl(x, lo, hi):
    """Zahl auf den erlaubten Bereich begrenzen"""
    x = float(x)
    if x != x:
        fehl('Ungültige Zahl.')
    return round(min(hi, max(lo, x)), 3)


@weg('POST', '/api/satz/{pid}/{i}')
def api_satz(pid, i: int, d):
    """Untertitel, Versuch, Tonkurve, „geprüft“ oder Löschen eines Satzes"""
    p = hole(pid)
    x = satz(p, i)
    f = gewaehlt(x)
    with SCHLOSS:
        if 'text' in d and not re.search(r'\w', d['text']):
            fehl('Der Satz braucht einen Text. Zum Entfernen bitte „Weglassen“ nehmen.')
        merke(p)
        if 'text' in d:
            x['text'] = re.sub(r'\s+', ' ', d['text']).replace('|', ' ').strip()
            x['sag'] = bauen.sprich(x['text'])
        if 'weg' in d:
            x['weg'] = bool(d['weg'])
        if 'ton' in d:
            x['ton'] = str(d['ton'])[:20]
            x['eigen'] = ''
        if 'eigen' in d:
            x['eigen'] = str(d['eigen']).strip()[:200]
        if 'geprueft' in d:
            x['geprueft'] = bool(d['geprueft'])
        if 'wahl' in d and 0 <= int(d['wahl']) < len(x['fassungen']):
            x['wahl'] = int(d['wahl'])
            k = gewaehlt(x).get('ki') or {}
            x['ton'], x['eigen'] = k.get('ton', ''), k.get('eigen', '')  # Tonfall gehört zum Versuch
        if 'regler' in d and f:
            g = d['regler']
            f['regler'] = {
                k: v
                for k, v in {
                    'lage': zahl(g.get('lage', 0), -8, 8),
                    'melodie': zahl(g.get('melodie', 1), 0, 2.5),
                    'ende': zahl(g.get('ende', 0), -14, 14),
                    'tempo': zahl(g.get('tempo', 1), 0.6, 1.6),
                    'punkte': sorted(
                        [zahl(a, 0, f['dauer']), zahl(b, -14, 14)] for a, b in (g.get('punkte') or [])[:40]
                    ),
                }.items()
                if v not in (0, []) and not (k in ('melodie', 'tempo') and v == 1)
            }
        sichere(p)
    return zeige(p)


@weg('POST', '/api/schnitt/{pid}')
def api_schnitt(pid, d):
    """Neue Stücke und Pausen von der Zeitleiste: {start, saetze: {id: {teile, pause}}}. Ein Satz ohne Stücke fällt weg"""
    p = hole(pid)
    with SCHLOSS:
        N = [(satz(p, int(i)), y) for i, y in (d.get('saetze') or {}).items()]
        merke(p)
        if 'start' in d:
            p['start'] = zahl(d['start'], 0, 3600)
        for x, y in N:
            if 'pause' in y:
                x['pause'] = zahl(y['pause'], 0, 600)
            f = gewaehlt(x)
            if 'teile' in y and f:
                T = [
                    [zahl(a, 0, f['dauer']), zahl(b, 0, f['dauer']), zahl(c, 0, 600)] for a, b, c in y['teile'][:20000]
                ]
                T = [z for z in T if z[1] - z[0] >= 0.02]
                if T:
                    f['teile'] = T
                else:
                    x['weg'] = True
        sichere(p)
    return zeige(p)


@weg('POST', '/api/pausen/{pid}')
def api_pausen(pid, d):
    """Alle Pausen im gleichen Verhältnis kürzer/länger oder wieder wie gesprochen"""
    p = hole(pid)
    with SCHLOSS:
        merke(p)
        pausen(p)
        for x in da(p):
            f = gewaehlt(x)
            T = f['teile'][:-1] if f else []
            if 'mal' in d:
                m = zahl(d['mal'], 0, 4)
                x['pause'] = max(x.get('denk') or 0, round(x['pause'] * m, 2))
                for y in T:
                    y[2] = round(y[2] * m, 2)
            else:
                x['pause'] = x['natur']
        sichere(p)
    return zeige(p)


@weg('POST', '/api/klang/{pid}')
def api_klang(pid, d):
    """Klang des ganzen Tons: aus, weich, klar, stark oder eigene Werte. Die Aufnahme selbst bleibt immer unverändert"""
    p = hole(pid)
    with SCHLOSS:
        if 'fein' in d:
            merke(p)
            p['fein'] = {k: zahl(d['fein'].get(k, 0), *g) for k, g in kl.GRENZEN.items()}
            p['klang'] = 'klar'
            sichere(p)
        elif d.get('stufe') not in kl.STUFEN:
            fehl('Diese Einstellung gibt es nicht.')
        elif (
            d['stufe'] != p['klang'] or p['fein']
        ):  # „Original“ ist zum Vergleichen da: eigene Werte bleiben dabei erhalten
            if d['stufe'] != 'aus' and not d.get('eigen'):
                p['fein'] = None
            p['klang'] = d['stufe']
            sichere(p)
    return zeige(p)


@weg('POST', '/api/wandel/{pid}')
def api_wandel(pid, d):
    """Stimme verändern, für das ganze Projekt. Die Aufnahme selbst bleibt immer unverändert"""
    p = hole(pid)
    w = wandeln.pruefe(d.get('w'))
    with SCHLOSS:
        if w != p['wandel']:
            merke(p)
            p['wandel'] = w
            sichere(p)
    return zeige(p)


def roh_ton(p):
    """Der ganze Ton ohne Klangbearbeitung"""
    return gesamt({**p, 'klang': 'aus', 'fein': None}, None)[0]


@weg('GET', '/api/messung/{pid}')
def api_messung(pid):
    """Lautheit vorher und nachher"""
    p = bild(hole(pid))
    a = roh_ton(p)
    b = gesamt(p, None)[0] if werte(p) else a
    return {
        'vorher': kl.messe(a),
        'nachher': kl.messe(b),
        'kurve': [kl.verlauf(a), kl.verlauf(b)],
        'hz': list(kl.TERZ),
        'v': p['v'],
    }


@weg('POST', '/api/auto/{pid}')
def api_auto(pid, d):
    """Automatisch verbessern: messen, passende Werte wählen, auf Wunsch lange Pausen kürzen. Ein Schritt für „Rückgängig“"""
    p = hole(pid)
    f, L = kl.vorschlag(roh_ton(bild(p)))
    with SCHLOSS:
        merke(p)
        p['fein'] = {**f, 'weich': 0.6}
        p['klang'] = 'klar'
        if d.get('pausen'):
            E, X = finde_stille(p, 0.9, 0.7, 0)
            if X:
                setze_stille(p, E)
                L.append(f'{len(X)} lange {"Pause" if len(X) == 1 else "Pausen"} auf 0,7 Sekunden gekürzt.')
        sichere(p)
    return {**zeige(p), 'bericht': L}


# ---- Pausen finden ----
LEISE = {}


def leise(p, f, fein):
    """Je 10 ms: Ist es hier still? Die Grenze liegt zwischen dem Rauschen und der Stimme dieser Aufnahme. fein: -1 (nur echte Stille) bis 1 (auch leise Stellen)"""
    k = (p['id'], f['datei'])
    if k not in LEISE:
        if len(LEISE) > 600:
            LEISE.clear()
        q = 20 * np.log10(ton.pegel(ton.lies(pfad(p, f))) + 1e-6)
        LEISE[k] = np.convolve(np.pad(q, 2, 'edge'), np.ones(5) / 5, 'valid')
    q = LEISE[k]
    oben = np.percentile(q, 92)
    unten = min(np.percentile(q, 4), oben - 18)
    return q < unten + (oben - unten) * (0.38 + 0.2 * fein)


def finde_stille(p, ab, auf, fein):
    """Pausen ab der Länge ab suchen, auch mitten in Stücken, und auf auf kürzen. Rückgabe: ({start, saetze}, [(Beginn, Ende, neue Länge)] auf der Zeitleiste)"""
    t = lueck = p['start']
    davor = None
    start = None
    X = []
    N = {}

    def schliess(denk=0):  # Lücke zwischen zwei klingenden Stellen festlegen
        nonlocal start
        n = round(lueck, 3)
        if n >= ab - 1e-6 and max(auf, denk) < n - 0.01:
            X.append([round(t - n, 3), round(t, 3), round(max(auf, denk), 3)])
            n = max(auf, denk)
        if davor is None:
            start = n
        else:
            davor[2] = n

    denk = 0
    for x in da(p):
        f = gewaehlt(x)
        if not f:
            continue
        q = tempo(f)
        still = leise(p, f, fein)
        T = N[x['id']] = []
        for v, b, z in f['teile']:
            i, j = int(v * 100), min(len(still), int(np.ceil(b * 100)))
            S = []
            k = i
            while k < j:
                if still[k]:
                    m = k
                    while m < j and still[m]:
                        m += 1
                    if (m - k) / 100 / q + (lueck if k == i else 0) >= ab or (m == j and k > i):
                        S.append((k, m))
                    k = m
                else:
                    k += 1
            c = v
            for k, m in S:  # etwas Luft stehen lassen, damit kein Laut abgeschnitten wird
                e = v if k == i else k / 100 + 0.08
                w = b if m == j else m / 100 - 0.07
                if m == j:
                    w = b
                    e = max(e, min(b, k / 100 + 0.14))
                if w - e < 0.03:
                    continue
                if e - c >= 0.03:
                    t += 0
                    schliess(denk)
                    denk = 0
                    davor = [round(c, 3), round(e, 3), 0]
                    T.append(davor)
                    t += (e - c) / q
                    lueck = 0
                lueck += (w - e) / q
                t += (w - e) / q
                c = w
            if b - c >= 0.03:
                schliess(denk)
                denk = 0
                davor = [round(c, 3), round(b, 3), 0]
                T.append(davor)
                t += (b - c) / q
                lueck = 0
            else:
                lueck += (b - c) / q
                t += (b - c) / q
            z = x['pause'] if [v, b, z] == f['teile'][-1] else z
            lueck += z
            t += z
        denk = x.get('denk') or 0
        if not T:
            N.pop(x['id'])  # nichts Lautes gefunden: Stück nicht anrühren
    return {'start': start if start is not None else p['start'], 'saetze': N}, X


def setze_stille(p, E):
    """Gefundene Pausen kürzen"""
    p['start'] = E['start']
    for i, T in E['saetze'].items():
        x = satz(p, i)
        f = gewaehlt(x)
        if x is not da(p)[-1]:
            x['pause'] = round(T[-1][2], 3)
        f['teile'] = [[a, b, c] for a, b, c in T]
        f['teile'][-1][2] = 0


@weg('POST', '/api/stille/{pid}')
def api_stille(pid, d):
    """Pausen suchen oder kürzen"""
    p = hole(pid)
    ab = zahl(d.get('ab', 0.6), 0.1, 10)
    auf = zahl(d.get('auf', 0.4), 0, 10)
    fein = zahl(d.get('fein', 0), -1, 1)
    with SCHLOSS:
        E, X = finde_stille(p, ab, auf, fein)
        if d.get('tun') and X:
            merke(p)
            setze_stille(p, E)
            sichere(p)
    return {**(zeige(p) if d.get('tun') else {}), 'pausen': X, 'spart': round(sum(b - a - c for a, b, c in X), 2)}


@weg('GET', '/api/spektrum/{pid}/{n}')
def api_spektrum(pid, n):
    """Spektrogramm eines Versuchs, so wie er nach der Rauschunterdrückung klingt"""
    p = hole(pid)
    f = next((f for x in p['saetze'] for f in x['fassungen'] if f['datei'] == n), None)
    if not f:
        raise Meldung(404, 'Versuch nicht gefunden.')
    return Roh(kl.spektrum(klang(p, {**f, 'regler': {}})))


@weg('POST', '/api/zurueck/{pid}')
def api_zurueck(pid, d):
    """Rückgängig oder wiederholen"""
    p = hole(pid)
    V = VERLAUF.setdefault(pid, {'z': [], 'v': []})
    if SPRICHT['laeuft'] and SPRICHT['projekt'] == pid:
        fehl('Während gesprochen wird, geht Rückgängig nicht. Bitte kurz warten oder anhalten.')
    a, b = ('v', 'z') if d.get('vor') else ('z', 'v')
    if V[a]:
        with SCHLOSS:
            V[b].append(json.dumps(stand_(p)))
            p['saetze'], p['start'], p['klang'], p['fein'], p['wandel'] = json.loads(V[a].pop())
            sichere(p)
    return zeige(p)


@weg('GET', '/api/welle/{pid}/{n}')
def api_welle(pid, n):
    """Wellenform und Tonhöhe eines Versuchs"""
    p = hole(pid)
    f = next((f for x in p['saetze'] for f in x['fassungen'] if f['datei'] == n), None)
    if not f:
        raise Meldung(404, 'Versuch nicht gefunden.')
    return analyse(p, f)


@weg('GET', '/api/rohwelle/{pid}/{n}')
def api_rohwelle(pid, n):
    """Lautstärke der ganzen Aufnahme in Schritten von 50 ms"""
    p = hole(pid)
    if n not in [e['datei'] for e in p['aufnahmen']]:
        raise Meldung(404, 'Aufnahme nicht gefunden.')
    a = np.abs(ton.lies(os.path.join(ordner(pid), n)))
    k = ton.HZ // 20
    m = len(a) // k
    return {'welle': [int(x) for x in np.minimum(100, a[: m * k].reshape(m, k).max(1) * 110)]}


def bild(p):
    """Fester Stand des Projekts: Wird während der Rechnung weitergearbeitet, mischt sich nichts"""
    with SCHLOSS:
        return json.loads(json.dumps(p))


def gesamt(p, ziel):
    """Alle Sätze mit ihren Pausen zu einem Ton zusammensetzen"""
    L = [x for x in da(p) if x['fassungen']]
    if not L:
        fehl('Es gibt noch keinen Ton.')
    if p.get('wandel'):  # rechnet länger, deshalb mehrere Sätze gleichzeitig
        list(RECHNER.map(lambda x: klang(p, gewaehlt(x)), L))
    S = [stuecke(p, x) for x in L]
    r = os.path.join(ordner(p['id']), 'raumton.wav')
    a, Z = ton.setze(
        [y for s in S for y in s], p['start'], ton.lies(r) * kl.daempfung(werte(p)) if os.path.exists(r) else None
    )
    a = kl.veredle(a, werte(p))
    ziel and ton.schreibe(ziel, a)
    i = 0
    aus = {}
    for x, s in zip(L, S):
        aus[x['id']] = Z[i : i + len(s)]
        i += len(s)
    return a, aus


@weg('POST', '/api/gesamt/{pid}')
def api_gesamt(pid):
    """Gesamtton zum Anhören"""
    p = bild(hole(pid))
    n = f'gesamt_{p["v"]}.wav'
    d = ordner(pid)
    for x in os.listdir(d):
        if x.startswith('gesamt_') and x != n:
            try:
                os.remove(os.path.join(d, x))
            except OSError:
                pass
    a, _ = gesamt(p, os.path.join(d, n))
    return {'url': f'/ton/{pid}/{n}', 'dauer': len(a) / ton.HZ, 'v': p['v']}


@weg('GET', '/ton/{pid}/{n}')
def api_ton(pid, n):
    """Tondatei zum Anhören"""
    f = os.path.join(ordner(pid), n)
    if not re.fullmatch(r'\w+\.wav', n) or not os.path.exists(f):
        raise Meldung(404, 'Ton nicht gefunden.')
    return Datei(f, 'audio/wav')


def dateiname(p):
    """Projektname als erlaubter Dateiname"""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', '', p['name']).strip(' .') or 'Ton'


def frei(p, endung):
    """Freier Dateiname im Arbeitsordner, notfalls mit Nummer"""
    n = dateiname(p)
    f = os.path.join(AUSGABE, n + endung)
    i = 2
    while os.path.exists(f):
        f = os.path.join(AUSGABE, f'{n} ({i}){endung}')
        i += 1
    return f


@weg('POST', '/api/speichern/{pid}')
def api_speichern(pid, d):
    """Ton als WAV oder M4A speichern"""
    p = bild(hole(pid))
    if d.get('format') != 'm4a':
        f = frei(p, '.wav')
        gesamt(p, f)
        return {'datei': os.path.basename(f)}
    f = frei(p, '.m4a')
    w = os.path.join(ordner(pid), 'export.wav')
    gesamt(p, w)
    try:
        ton.aac(w, f)
    finally:
        os.path.exists(w) and os.remove(w)
    return {'datei': os.path.basename(f)}


@weg('POST', '/api/datei/video/{pid}')
def api_video(pid):
    """Video auswählen und eine Kopie ins Projekt legen, das Original bleibt unberührt"""
    p = hole(pid)
    q = fenster.waehle_datei('Video wählen', 'Video (MP4, MOV)|*.mp4;*.mov;*.m4v')
    if q:
        nimm_video(p, q)
    return zeige(p)


def nimm_video(p, q):
    """Video in den Projektordner kopieren"""
    pid = p['id']
    lang = ton.dauer(q)
    d = ordner(pid)
    f = os.path.join(d, 'video_neu.teil')
    ziel = f'video_{int(time.time())}' + ('.mov' if q.lower().endswith('.mov') else '.mp4')
    try:
        shutil.copyfile(q, f)
        um.ersetze(f, os.path.join(d, ziel))
    finally:
        os.path.exists(f) and os.remove(f)
    alt = p['video']
    p['video'] = {'datei': ziel, 'name': os.path.basename(q)[:120], 'dauer': round(lang, 2)}
    sichere(p)
    if alt and not alt.get('gebaut'):
        try:
            os.remove(os.path.join(d, alt['datei']))
        except OSError:
            pass


@weg('DELETE', '/api/video/{pid}')
def api_video_weg(pid):
    """Video aus dem Projekt nehmen"""
    p = hole(pid)
    p['video'] = None
    sichere(p)
    return zeige(p)


def vorschau(p):
    """Das Werkzeug zeigt eine Kopie des gebauten Videos. So hält der Browser die fertige Datei nicht fest, und das nächste Video kann sie ersetzen"""
    d = os.path.join(ordner(p['id']), 'bau')
    n = f'vorschau_{p["video"]["gebaut"]}.mp4'
    z = os.path.join(d, n)
    q = os.path.join(AUSGABE, p['video']['datei'])
    os.makedirs(d, exist_ok=True)
    if not os.path.exists(z):
        if not os.path.exists(q):
            raise Meldung(404, 'Das Video wurde gelöscht oder umbenannt.')
        t = z + f'.{threading.get_ident()}'
        shutil.copy(q, t)
        um.ersetze(t, z)
        for x in os.listdir(d):
            if x.startswith('vorschau_') and x != n:
                try:
                    os.remove(os.path.join(d, x))
                except OSError:
                    pass  # wird gerade noch gezeigt, kommt beim nächsten Mal weg
    return z


@weg('GET', '/video/{pid}')
def api_video_zeigen(pid):
    """Video für die Anzeige"""
    p = hole(pid)
    if not p['video']:
        raise Meldung(404, 'Kein Video.')
    return Datei(
        vorschau(p) if p['video'].get('gebaut') else os.path.join(ordner(pid), p['video']['datei']), 'video/mp4'
    )


@weg('POST', '/api/vertonen/{pid}')
def api_vertonen(pid):
    """Ton unter das gewählte Video legen"""
    p = hole(pid)
    if not p['video'] or p['video'].get('gebaut'):
        fehl('Bitte zuerst ein Video wählen.')
    w = os.path.join(ordner(pid), 'vertonung.wav')
    a, _ = gesamt(bild(p), w)
    q = os.path.join(ordner(pid), p['video']['datei'])
    f = frei(p, ' (vertont)' + os.path.splitext(q)[1])
    try:
        ton.vertone(q, w, f)
    finally:
        os.path.exists(w) and os.remove(w)
    l = len(a) / ton.HZ - p['video']['dauer']
    return {
        'datei': os.path.basename(f),
        'hinweis': f'Der Ton ist {l:.1f} Sekunden länger als das Bild.'.replace('.', ',', 1) if l > 0.3 else '',
    }


@weg('GET', '/api/neu')
def api_was_neu():
    """Was ist neu: der Text aus CHANGELOG.md"""
    with open(os.path.join(um.HIER if um.FEST else os.path.dirname(um.HIER), 'CHANGELOG.md'), encoding='utf8') as h:
        return {'text': h.read()}


@weg('POST', '/api/lizenzen')
def api_lizenzen():
    """Lizenztexte öffnen"""
    z = os.path.join(um.LOKAL, 'LIZENZEN.txt')
    shutil.copyfile(os.path.join(um.HIER if um.FEST else os.path.dirname(um.HIER), 'LIZENZEN.txt'), z)
    os.startfile(z)
    return {}


@weg('POST', '/api/ordner/oeffnen')
def api_ordner():
    """Arbeitsordner im Explorer öffnen"""
    os.startfile(AUSGABE)
    return {}


# ---- Lehrvideo bauen ----
WEITERE = lambda: []
MINI = lambda f: []
WEITERES = lambda: ''  # Mehrspur-Projekte (spuren.py)
BAU = {'laeuft': False, 'projekt': None, 'fehler': '', 'nr': 0}
B_SCHLOSS = threading.Lock()


def uebergabe(p, d):
    """Ton und Zeiten für bauen.py: Beginn jedes Satzes, Untertitel und Wechsel innerhalb langer Sätze (//)"""
    b = film(p['film'])
    w = os.path.join(d, 'ton.wav')
    a, Z = gesamt(p, w)
    S = [[None] * len(z) for _, z in b['s']]
    U = [[s.split('|')[0] for s in z] for _, z in b['s']]
    K = [[[] for _ in z] for _, z in b['s']]
    for x in da(p):
        k, j = x['szene']
        if k >= len(S) or j >= len(S[k]):
            fehl('Das Drehbuch hat sich seit der Aufnahme geändert. Bitte ein neues Projekt anlegen.')
        U[k][j] = x['text']
        if x['id'] not in Z:
            continue
        z = Z[x['id']]
        S[k][j] = round(z[0][0], 3)
        q = x['text'].split(' // ')
        n = 0
        for t in q[:-1]:  # Wechsel des Untertitels: nach Textlänge geschätzt, dann auf die nächste Sprechpause gelegt
            n += len(t) + 1
            c = z[0][0] + (z[-1][1] - z[0][0]) * n / len(x['text'])
            v = [y[0] for y in z[1:] if abs(y[0] - c) < 1.2]
            K[k][j].append(round(min(v, key=lambda y: abs(y - c)) if v else c, 3))
    j = os.path.join(d, 'uebergabe.json')
    json.dump(
        {'film': p['film'], 'ton': w, 'dauer': len(a) / ton.HZ, 'saetze': S, 'texte': U, 'wechsel': K},
        open(j, 'w', encoding='utf8'),
        ensure_ascii=False,
    )
    return j


def baue(p):
    """Lehrvideo im Hintergrund bauen"""
    fest = bild(p)
    v = abdruck(fest)
    name = dateiname(p) + '.mp4'
    d = os.path.join(ordner(p['id']), 'bau')
    os.makedirs(d, exist_ok=True)
    try:
        bauen.aufnahme(uebergabe(fest, d), os.path.join(d, 'fertig.mp4'), film(p['film']).get('p'), lehrdatei)
        try:
            um.ersetze(os.path.join(d, 'fertig.mp4'), os.path.join(AUSGABE, name))
        except PermissionError:
            raise RuntimeError(
                f'„{name}“ ist noch in einem anderen Programm geöffnet. Bitte schließen und noch einmal bauen.'
            )
        with SCHLOSS:
            p['video'] = {
                'datei': name,
                'name': name,
                'dauer': round(ton.dauer(os.path.join(AUSGABE, name)), 2),
                'gebaut': v,
            }
            sichere(p)
    except Exception as e:
        traceback.print_exc()
        BAU.update(fehler='Das Video ließ sich nicht bauen: ' + str(e)[:300], nr=BAU['nr'] + 1)
    finally:
        BAU.update(laeuft=False)


@weg('POST', '/api/bau/{pid}')
def api_bau(pid):
    """Bau eines Lehrvideos beginnen"""
    p = hole(pid)
    if not p['film']:
        fehl('Dieses Projekt gehört zu keinem Lehrvideo.')
    if not any(x['fassungen'] for x in da(p)):
        fehl('Es gibt noch keinen Ton.')
    with B_SCHLOSS:
        if BAU['laeuft']:
            fehl('Es wird gerade schon ein Video gebaut.')
        BAU.update(laeuft=True, projekt=pid, fehler='')
    threading.Thread(target=baue, args=(p,), daemon=True).start()
    return {}


ordner_laden()

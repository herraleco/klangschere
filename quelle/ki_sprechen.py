# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Zusatz „Stimme klonen“: lässt Sätze sprechen und legt sie als Versuche ins Projekt. Danach sind sie normale Stücke auf der Zeitleiste.
Das Modell läuft als eigenes Programm (skripte/sprecher.py) in seiner eigenen Umgebung und spricht mit der App nur über Ein- und Ausgabe, nicht über das Netz."""

import json, os, queue, random, subprocess, threading, time, traceback
import numpy as np
import umgebung as um, werkzeug as wz, ki_modelle as mo, ki_stimmen as st, stimmen_ton as ton, bauen
from weiche import weg

fehl = wz.fehl

# ---- Das Modell als eigenes Programm ----
GELADEN = {'p': None, 'id': None, 'zeit': 0, 'geraet': ''}
GPU = threading.RLock()


def antwort(p, zeit=600):
    """Eine Antwort des Sprachprogramms lesen, nach zeit Sekunden wird es beendet"""
    w = threading.Timer(zeit, p.kill)
    w.start()  # falls es sich aufhängt
    try:
        z = p.stdout.readline()
    finally:
        w.cancel()
    if not z:
        raise RuntimeError(
            'Das Sprachmodell hat sich beendet. Einzelheiten stehen in ' + os.path.join(um.LOKAL, 'sprachmodell.txt')
        )
    r = json.loads(z)
    if r.get('fehler'):
        if 'out of memory' in r['fehler'].lower():
            raise RuntimeError(
                'Die Grafikkarte hat zu wenig freien Speicher. Bitte schließe andere Programme, die sie benutzen.'
            )
        raise RuntimeError(r['fehler'])
    return r


def entladen():
    """Sprachmodell beenden und den Speicher der Grafikkarte freigeben"""
    with GPU:
        p = GELADEN['p']
        GELADEN.update(p=None, id=None)
        if p:
            p.kill()
            p.wait()


def modell():
    """Startet das gewählte Modell, falls es nicht schon läuft"""
    with GPU:
        i = mo.gewaehlt()
        if not i:
            fehl('Es ist noch kein Sprachmodell eingerichtet.')
        if GELADEN['id'] == i and GELADEN['p'] and GELADEN['p'].poll() is None:
            return GELADEN['p']
        entladen()
        d = mo.ort(i)
        log = open(os.path.join(um.LOKAL, 'sprachmodell.txt'), 'w', encoding='utf8')
        p = mo.starte(
            [
                mo.python(d),
                '-u',
                os.path.join(um.SKRIPTE, 'sprecher.py'),
                mo.MODELLE[i]['art'],
                os.path.join(d, 'modell'),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
            encoding='utf8',
            cwd=um.LOKAL,
            env={
                'PYTHONUTF8': '1',
                'PYTHONNOUSERSITE': '1',
                'PYTHONDONTWRITEBYTECODE': '1',
                'HF_HUB_OFFLINE': '1',
                'TRANSFORMERS_OFFLINE': '1',
                'MODELSCOPE_OFFLINE': '1',
                'TOKENIZERS_PARALLELISM': 'false',
            },
        )
        log.close()
        GELADEN.update(p=p, id=i, zeit=time.time())
        try:
            GELADEN['geraet'] = antwort(p)['geraet']
        except Exception:
            entladen()
            raise
        return p


def erzeuge(**k):
    """Ein Text, eine Fassung, als Ton mit 44100 Hz"""
    with GPU:
        p = modell()
        z = os.path.join(wz.ordner_zwischen(), 'gesprochen.wav')
        try:
            p.stdin.write(
                json.dumps({**k, 'ziel': z, 'seed': k.get('seed') or random.randrange(1, 10**6)}, ensure_ascii=False)
                + '\n'
            )
            p.stdin.flush()
            antwort(p)
            return ton.lade(z)
        finally:
            GELADEN['zeit'] = time.time()
            os.path.exists(z) and os.remove(z)


def aufraeumen():
    """Nach zehn Minuten Ruhe die Grafikkarte wieder freigeben"""
    while True:
        time.sleep(30)
        if GELADEN['p'] and not LAGE['laeuft'] and time.time() - GELADEN['zeit'] > 600 and GPU.acquire(blocking=False):
            try:
                entladen()
            finally:
                GPU.release()


# ---- Einen Text in der richtigen Tonlage sprechen ----
def kann_stil():
    """Versteht das Modell Anweisungen wie „ruhig“ oder „fröhlich“?"""
    i = mo.gewaehlt()
    return bool(i and mo.MODELLE[i]['stil'])


def sprich(n, t, tonlage, eigen, seed, vor=None):
    """Das Modell bekommt die passende Sprechprobe vorangestellt. Rückgabe: (Ton, Art)"""
    T = st.toene(n)
    w = st.pfad(n, 'aufnahme.wav')
    e = um.einstellungen()
    k = dict(
        text=st.sprechtext(t), stimme=w, seed=seed, cfg=float(e.get('ki_cfg', 2)), stufen=int(e.get('ki_stufen', 10))
    )
    stil = kann_stil()
    if eigen and stil:
        return erzeuge(**k, stil=eigen), 'geklont, mit eigener Anweisung'
    if tonlage in T:
        return erzeuge(**k, vor=st.pfad(n, f'ton_{tonlage}.wav'), vortext=T[tonlage]), 'geklont, nach Sprechprobe 2'
    if tonlage and stil:
        return erzeuge(**k, stil=st.TOENE[tonlage][3]), 'geklont, mit Anweisung'
    if vor:
        return erzeuge(**k, vor=vor[0], vortext=vor[1]), 'geklont, im Anschluss an die Sätze davor'
    return erzeuge(**k, vor=w, vortext=st.text(n)), 'geklont, nach Sprechprobe 1'


def zerlege(A, dauer):
    """[[von, bis, Pause danach]]: Pausen im Satz werden zu Lücken auf der Zeitleiste, dann lassen sie sich zusammenschieben"""
    T = []
    v = 0.0
    for b, e in st.stille(A['welle']):
        T.append([v, round(b + 0.04, 2), round(e - b - 0.06, 2)])
        v = round(e - 0.02, 2)
    return T + [[v, dauer, 0.0]]


def anhaengen(p, x, a, ki, art):
    """Speichert eine Fassung (gekürzt, gleich laut) und misst sie. ki: Einstellungen, mit denen sie entstanden ist"""
    b, _, _ = st.kuerze(a)
    n = f's{x["id"]}_{int(time.time() * 1000) % 10**10}_{random.randrange(1000)}.wav'
    ton.schreibe(os.path.join(wz.ordner(p['id']), n), ton.gleichlaut(b))
    f = {'datei': n, 'dauer': round(len(b) / ton.HZ, 2), 'art': art, 'regler': {}, 'ki': ki}
    A = wz.analyse(p, f)
    f.update(hoehe=A['ende'], hz=A['mitte'], teile=zerlege(A, f['dauer']))
    with wz.SCHLOSS:
        x['fassungen'].append(f)
    return f


def ki_stand(p, x):
    """Womit ein Satz gesprochen wurde. Daran sieht man später, ob er sich geändert hat"""
    return {'text': x['sag'], 'ton': x['ton'], 'eigen': x['eigen'], 'stimme': p['stimme']}


def guete(f, mitte):
    """Kleiner ist besser: passt das Satzende zur Tonlage, ist das Tempo wie in der Sprechprobe, bleibt die Stimmlage beim Rest?"""
    k = f['ki']
    h = f['hoehe'] if f['hoehe'] is not None else 0
    pr = st.profil(k['stimme'])
    aussage = k['text'].rstrip(' "“”»«\')')[-1:] != '?'
    if k['ton'] and not k['eigen']:
        z = pr['toene'].get(k['ton'], {}).get('ende')
        z = st.TOENE[k['ton']][4] if z is None else z
        q = max(0, z - h - 1) if k['ton'] == 'frage' else max(0, h - z - 1) if k['ton'] != 'offen' else abs(h - z)
    else:
        q = max(0, h) if aussage else 0
    q += 8 * max(0, abs(np.log(len(k['text']) / max(0.2, f['dauer']) / pr['fluss']['tempo'])) - 0.4)
    q += 5 * max([0] + [y[2] - 0.5 for y in f['teile'][:-1]])  # Löcher mitten im Satz
    if mitte and f['hz'] and k['ton'] in ('', 'aussage', 'frage', 'offen') and not k['eigen']:
        q += 0.4 * max(0, abs(12 * np.log2(f['hz'] / mitte)) - 1.5)
    return q


def mitte(p):
    """Übliche Tonhöhe der gesprochenen Sätze"""
    z = [f['hz'] for f in map(wz.gewaehlt, wz.da(p)) if f and f.get('ki') and f.get('hz')]
    return float(np.median(z)) if len(z) > 2 else None


def waehle(p, x, neu):
    """Besten neuen Versuch auswählen"""
    m = mitte(p)
    with wz.SCHLOSS:
        best = min(neu, key=lambda f: guete(f, m))
        K = [f for f in x['fassungen'] if f.get('ki') and f is not best]
        zuviel = K[:-7]
        x['fassungen'] = [f for f in x['fassungen'] if not any(f is y for y in zuviel)]
        x['wahl'] = next(i for i, f in enumerate(x['fassungen']) if f is best)
        x['geprueft'] = True


def vorlauf(p, x):
    """Die bis zu zwei geklonten Sätze davor als Tonprobe: Dann schließt der neue Satz im Tonfall an, statt allein zu stehen"""
    L = wz.da(p)
    i = L.index(x) if x in L else 0
    V = []
    for y in reversed(L[max(0, i - 2) : i]):
        f = wz.gewaehlt(y)
        k = f and f.get('ki')
        if (
            not k
            or k['stimme'] != p['stimme']
            or k['ton'] not in ('', 'aussage')
            or k['eigen']
            or (f['hoehe'] or 0) > 2
        ):
            break
        V.insert(0, y)
    if sum(len(wz.gewaehlt(y)['ki']['text']) for y in V) < 25:
        return None
    a, _ = ton.setze([(ton.lies(wz.pfad(p, wz.gewaehlt(y))), y['pause']) for y in V])
    w = os.path.join(wz.ordner(p['id']), 'vorlauf.wav')
    ton.schreibe(w, a)
    return w, st.sprechtext(' '.join(wz.gewaehlt(y)['ki']['text'] for y in V))


def sprich_satz(p, x, zahl):
    """Mehrere Fassungen eines Satzes erzeugen und die passende auswählen"""
    k = ki_stand(p, x)
    v = None if x['ton'] or x['eigen'] else vorlauf(p, x)
    neu = []
    for _ in range(zahl):
        if STOPP.is_set():
            break
        a, art = sprich(k['stimme'], k['text'], k['ton'], k['eigen'], 0, v)
        neu.append(anhaengen(p, x, a, k, art))
        LAGE['schritt'] += 1
    if neu:
        waehle(p, x, neu)
        wz.sichere(p)


def bloecke(L, grenze=350):
    """Sätze eines Absatzes, die zusammen gesprochen werden: So trägt der Tonfall über mehrere Sätze"""
    B = []
    for x in L:
        if (
            B
            and not x['absatz']
            and x['ton'] == B[-1][0]['ton']
            and x['eigen'] == B[-1][0]['eigen']
            and sum(len(y['sag']) for y in B[-1]) + len(x['sag']) <= grenze
        ):
            B[-1].append(x)
        else:
            B.append([x])
    return B


def pausen(p, B):
    """Pausen aus Sprechprobe 1"""
    F = st.profil(p['stimme'])['fluss']
    L = wz.da(p)
    for x in B:
        y = L[L.index(x) + 1 :][:1]
        x['natur'] = x['pause'] = max(x.get('denk') or 0, F['absatz'] if y and y[0]['absatz'] else F['satz'])


def sprich_block(p, B):
    """Mehrere Sätze am Stück sprechen lassen, das klingt zusammenhängender"""
    T = [x['sag'] for x in B]
    best = None
    K = [ki_stand(p, x) for x in B]
    for _ in range(3):
        if STOPP.is_set():
            return
        a, art = sprich(p['stimme'], ' '.join(T), B[0]['ton'], B[0]['eigen'], 0)
        a = ton.gleichlaut(a)
        q, S = st.teile(a, T)
        soll = sum(map(len, T)) / 14.5 + 0.3
        l = len(a) / ton.HZ
        q = max(q, 1.25 * l / soll, soll / l, *(st.hast(x, y) for x, y in zip(S or [], T)))
        if S and (best is None or q < best[0]):
            best = (q, S, art)
        if best and best[0] < 1.6:
            break
    if not best or best[0] > 2.4:
        with wz.SCHLOSS:
            pausen(p, B)
        for x in B:
            sprich_satz(p, x, 2)
        return
    for i, x in enumerate(B):
        waehle(p, x, [anhaengen(p, x, best[1][i], K[i], best[2] + ', am Stück gesprochen')])
    with wz.SCHLOSS:
        pausen(p, B)
        wz.sichere(p)
    for x in B:  # Aussagen, die wie eine Frage enden, gleich ausbessern; die erste Fassung bleibt wählbar
        f = wz.gewaehlt(x)
        if (
            not x['ton']
            and not x['eigen']
            and (f['hoehe'] or 0) > 2
            and x['sag'].rstrip(' "“”»«\')')[-1:] in '.!…'
            and not STOPP.is_set()
        ):
            LAGE.update(text='Hohe Satzenden werden ausgebessert', von=LAGE['von'] + 2)
            x['ton'] = 'aussage'
            sprich_satz(p, x, 2)
            with wz.SCHLOSS:
                m = mitte(p)
                if guete({**f, 'ki': {**f['ki'], 'ton': 'aussage'}}, m) < guete(wz.gewaehlt(x), m):
                    x['wahl'] = next(i for i, y in enumerate(x['fassungen']) if y is f)
                    x['ton'] = ''
            wz.sichere(p)


# ---- Aufträge, einer nach dem anderen ----
AUFTRAEGE = queue.Queue()
STOPP = threading.Event()
LAGE = wz.SPRICHT


def arbeiten():
    """Arbeitet die Aufträge nacheinander ab (eigener Thread)"""
    while True:
        art, pid, ids, zahl = AUFTRAEGE.get()
        try:
            LAGE.update(
                laeuft=True,
                projekt=pid,
                schritt=0,
                von=0,
                text='Es wird gesprochen'
                if GELADEN['p']
                else 'Das Sprachmodell wird gestartet, das dauert rund eine halbe Minute',
            )
            modell()
            LAGE['text'] = 'Es wird gesprochen'
            p = wz.hole(pid)
            wz.merke(p)
            X = [x for x in wz.da(p) if x['id'] in ids]
            if art == 'alles':
                B = bloecke(X)
                LAGE['von'] = len(B)
                for b in B:
                    if STOPP.is_set():
                        break
                    LAGE['text'] = 'Es wird gesprochen'
                    n = LAGE['schritt']
                    sprich_block(p, b)
                    LAGE['schritt'] = max(n + 1, LAGE['schritt'])
            else:
                LAGE['von'] = len(X) * zahl
                for x in X:
                    if STOPP.is_set():
                        break
                    sprich_satz(p, x, zahl)
        except Exception as e:
            traceback.print_exc()
            LAGE.update(fehler='Das Sprechen hat nicht geklappt: ' + str(e)[:400], nr=LAGE['nr'] + 1)
        finally:
            if AUFTRAEGE.empty():
                STOPP.clear()
                LAGE.update(laeuft=False, projekt=None)


def auftrag(*x):
    """Auftrag in die Warteschlange stellen"""
    if not mo.gewaehlt():
        fehl('Es ist noch kein Sprachmodell eingerichtet. Öffne dafür oben „Stimme klonen“.')
    STOPP.clear() if not LAGE['laeuft'] else None
    LAGE.update(laeuft=True, projekt=x[1])
    AUFTRAEGE.put(x)


# ---- Für die Oberfläche ----
@weg('GET', '/api/ki')
def api_ki():
    """Stand des Zusatzes"""
    e = um.einstellungen()
    return {
        **mo.stand(),
        'laeuft': bool(GELADEN['p']),
        'geraet': GELADEN['geraet'],
        'stimmen': st.stimmen(),
        'fluss': st.FLUSS,
        'toene': [{'id': k, 'name': v[0], 'hinweis': v[1], 'text': v[2], 'ende': v[4]} for k, v in st.TOENE.items()],
        'aussprache': st.aussprache() if wz.AUSGABE else '',
        'cfg': e.get('ki_cfg', 2),
        'stufen': e.get('ki_stufen', 10),
    }


@weg('POST', '/api/ki/waehlen')
def api_waehlen(d):
    """Modell auswählen"""
    if d.get('id') not in mo.MODELLE or not mo.ort(d['id']):
        fehl('Dieses Modell ist noch nicht eingerichtet.')
    if LAGE['laeuft']:
        fehl('Es wird gerade gesprochen. Bitte kurz warten.')
    um.merke(ki_modell=d['id'])
    entladen()
    return api_ki()


@weg('POST', '/api/ki/entladen')
def api_entladen():
    """Modell aus dem Speicher nehmen"""
    if LAGE['laeuft']:
        fehl('Es wird gerade gesprochen. Bitte kurz warten.')
    entladen()
    return api_ki()


@weg('POST', '/api/ki/entfernen')
def api_entfernen(d):
    """Nur Modelle, die die App selbst geladen hat. Ein eigener Ordner wird nur vergessen, nicht gelöscht"""
    i = d.get('id')
    e = um.einstellungen().get('ki_vorhanden') or {}
    if i not in mo.MODELLE:
        fehl('Dieses Modell gibt es nicht.')
    if LAGE['laeuft'] or mo.LADE['laeuft']:
        fehl('Das Modell wird gerade gebraucht. Bitte kurz warten.')
    entladen()
    if e.get(i):
        um.merke(ki_vorhanden={k: v for k, v in e.items() if k != i})
        return api_ki()
    import shutil

    o = os.path.join(mo.basis(), i)
    for x in ('modell', 'umgebung'):
        shutil.rmtree(os.path.join(o, x), ignore_errors=True)
    for x in ('fertig.json',):
        os.path.exists(os.path.join(o, x)) and os.remove(os.path.join(o, x))
    try:
        os.rmdir(o)
    except OSError:
        pass
    return api_ki()


@weg('POST', '/api/ki/fein')
def api_fein(d):
    """Feineinstellungen merken"""
    um.merke(ki_cfg=wz.zahl(d.get('cfg', 2), 1, 3), ki_stufen=int(wz.zahl(d.get('stufen', 10), 5, 30)))
    return {}


def stimme_setzen(p, d):
    """Stimme für das Projekt festlegen"""
    n = d.get('stimme') or p.get('stimme')
    if n not in st.stimmen():
        fehl('Bitte zuerst eine Stimme wählen.')
    p['stimme'] = n


@weg('POST', '/api/klonen')
def api_klonen(d):
    """Neues Projekt, das ganz von der geklonten Stimme gesprochen wird"""
    if not mo.gewaehlt():
        fehl('Es ist noch kein Sprachmodell eingerichtet.')
    if d.get('stimme') not in st.stimmen():
        fehl('Bitte zuerst eine Stimme wählen.')
    if d.get('ton', '') not in ('', *st.TOENE):
        fehl('Diesen Tonfall gibt es nicht.')
    p = wz.hole(wz.api_neu({'text': d.get('text'), 'film': d.get('film')})['id'])
    p.update(stimme=d['stimme'], geklont=True)
    for x in p['saetze']:
        x['ton'] = d.get('ton', '')
    wz.sichere(p)
    auftrag('alles', p['id'], [x['id'] for x in p['saetze']], 1)
    return wz.zeige(p)


@weg('POST', '/api/sprechen/{pid}')
def api_sprechen(pid, d):
    """Sätze sprechen lassen"""
    p = wz.hole(pid)
    ids = [x['id'] for x in wz.da(p) if x['id'] in d.get('ids', []) and x['sag'].strip()]
    if not ids:
        fehl('Zu diesem Stück fehlt der Text. Schreib zuerst hinein, was gesprochen werden soll.')
    stimme_setzen(p, d)
    wz.sichere(p)
    auftrag('alles' if d.get('alles') else 'neu', pid, ids, min(6, max(1, int(d.get('zahl', 3)))))
    return wz.zeige(p)


@weg('POST', '/api/einfuegen/{pid}/{nach}')
def api_einfuegen(pid, nach: int, d):
    """Neue Sätze hinter einem Satz einfügen und gleich sprechen lassen"""
    p = wz.hole(pid)
    v = wz.satz(p, nach)
    S = ton.saetze(d.get('text'))
    if not S:
        fehl('Bitte einen Satz eingeben.')
    if p['film']:
        fehl('In einem Lehrvideo gehören die Sätze zu den Bildern. Neue Sätze bitte im Drehbuch ergänzen.')
    stimme_setzen(p, d)
    with wz.SCHLOSS:
        wz.merke(p)
        j = p['saetze'].index(v) + 1
        N = []
        for t, _ in S:
            p['zaehler'] += 1
            N.append(
                {
                    'id': p['zaehler'],
                    'text': t,
                    'sag': bauen.sprich(t),
                    'ton': '',
                    'eigen': '',
                    'absatz': False,
                    'denk': 0,
                    'pause': 0.45,
                    'natur': 0.45,
                    'weg': False,
                    'geprueft': False,
                    'fassungen': [],
                    'wahl': -1,
                }
            )
        N[-1]['pause'], v['pause'] = v['pause'], st.profil(p['stimme'])['fluss']['satz']
        p['saetze'][j:j] = N
        wz.sichere(p)
    auftrag('neu', pid, [x['id'] for x in N], 3)
    return wz.zeige(p)


@weg('POST', '/api/stopp')
def api_stopp():
    """Sprechen abbrechen"""
    if LAGE['laeuft']:
        STOPP.set()
    while True:
        try:
            AUFTRAEGE.get_nowait()
        except queue.Empty:
            return {}


@weg('POST', '/api/stimme/erfinden')
def api_erfinden(d):
    """Stimme aus einer Beschreibung erfinden"""
    n = st.stimmname(d.get('name'), False)
    b = (d.get('beschreibung') or '').strip()
    if not b:
        fehl('Bitte die Stimme beschreiben, am besten auf Englisch.')
    if not kann_stil():
        fehl('Das gewählte Modell kann keine Stimmen erfinden. Das geht mit VoxCPM2.')
    st.lege_an(n, st.kuerze(erzeuge(text=st.FLUSS, stil=b))[0], st.FLUSS)
    return st.antwort(n)


for f in (arbeiten, aufraeumen):
    threading.Thread(target=f, daemon=True).start()


def ende():
    """Alles beenden, die App wird geschlossen"""
    mo.ende()
    GELADEN['p'] and GELADEN['p'].kill()

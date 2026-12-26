# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Zusatz „Stimme klonen“: Stimmen und ihre zwei Sprechproben. Jede Stimme ist ein Ordner in <Arbeitsordner>/stimmen.
Probe 1 (aufnahme.wav, text.txt): Sprachfluss, also Tempo, Pausen und Satzmelodie. Probe 2 (ton_<Name>.wav, toene.json): dieselbe Person in verschiedenen Tonlagen.
Das Modell übernimmt den Tonfall der Probe, die man ihm voranstellt. Deshalb bekommt es für eine Frage die gesprochene Frage, für Begeisterung die begeisterte Probe."""

import os, json, re, shutil
import numpy as np
import werkzeug as wz, fenster, stimmen_ton as ton, stimmen_kurve as kurve
from weiche import Meldung, Datei, weg

fehl = wz.fehl
HZ = ton.HZ
FLUSS = """Guten Morgen zusammen! Heute schauen wir uns an, warum ein Löffel im heißen Kakao warm wird. Das klingt erst einmal einfach, aber dahinter steckt eine ganze Menge.

Stell dir vor, du hast drei Löffel: einen aus Metall, einen aus Holz und einen aus Kunststoff. Alle drei liegen gleich lange im selben Becher. Nach zwei Minuten fasst du die Griffe an. Was glaubst du, welcher ist am wärmsten?

Genau, es ist der Löffel aus Metall. Metalle leiten die Wärme nämlich besonders gut, Holz und Kunststoff dagegen kaum. Deshalb haben viele Töpfe einen Griff aus Kunststoff. So kannst du sie anfassen, ohne dir die Finger zu verbrennen."""
# Name, Hinweis zum Sprechen, Text, Ersatz-Anweisung ohne Probe 2 (auf Englisch, auf Deutsch kam Unsinn heraus), übliches Satzende in Halbtönen
TOENE = {
    'aussage': (
        'Aussage',
        'Ganz normal feststellen. Am Ende geht die Stimme nach unten.',
        'Der Versuch ist jetzt zu Ende. Wir stellen alles zurück in den Schrank.',
        'calm, matter-of-fact statement, falling intonation, low final pitch',
        -5,
    ),
    'frage': (
        'Frage',
        'Echte Fragen an die Klasse. Am Ende geht die Stimme nach oben.',
        'Hast du das auch gesehen? Ist das Wasser wirklich wärmer geworden?',
        'curious question, rising intonation at the end',
        6,
    ),
    'offen': (
        'Geht weiter',
        'Eine Aufzählung, die noch nicht fertig ist. Die Stimme bleibt am Ende oben.',
        'Wir brauchen ein Becherglas, einen Löffel, etwas Salz, warmes Wasser …',
        'unfinished thought, level intonation at the end, continuing',
        1,
    ),
    'ruhig': (
        'Ruhig erklären',
        'Langsam und geduldig, wie bei jemandem, der es noch nicht verstanden hat.',
        'Lass dir ruhig Zeit. Wir gehen das jetzt Schritt für Schritt zusammen durch.',
        'calm, patient teacher explaining, slow pace, warm',
        -4,
    ),
    'begeistert': (
        'Begeistert',
        'Richtig freuen, gern etwas übertreiben.',
        'Wow, schau dir das an! Das hat ja gleich beim ersten Mal geklappt!',
        'enthusiastic, excited, lively, smiling',
        -2,
    ),
    'neugierig': (
        'Neugierig',
        'Nachdenklich und gespannt.',
        'Moment mal, das ist ja merkwürdig. Das will ich jetzt genauer wissen.',
        'curious, playful tone',
        -2,
    ),
    'geheimnis': (
        'Geheimnisvoll',
        'Leise und langsam, wie beim Vorlesen einer Gruselgeschichte.',
        'Es war ganz still im Labor. Und dann, ganz langsam, veränderte sich die Farbe.',
        'mysterious, quiet, slow, storytelling',
        -4,
    ),
    'ernst': (
        'Ernst',
        'Klar und bestimmt, wie bei einer Sicherheitsregel.',
        'Beim Experimentieren gilt eine feste Regel. Die Schutzbrille bleibt immer auf.',
        'serious, neutral, clear documentary narration',
        -5,
    ),
}
VORGABE = {'tempo': 15.0, 'satz': 0.45, 'komma': 0.2, 'absatz': 0.85, 'hz': None, 'umfang': None, 'ende': None}


# ---- Ablage ----
def lager():
    """Ordner mit allen Stimmen"""
    if not wz.AUSGABE:
        fehl('Bitte zuerst einen Arbeitsordner wählen.')
    return os.path.join(wz.AUSGABE, 'stimmen')


def pfad(n, d):
    """Datei d der Stimme n"""
    return os.path.join(lager(), n, d)


def ist_stimme(d):
    """Liegen Aufnahme und Text der Stimme im Ordner?"""
    return all(os.path.isfile(os.path.join(d, x)) for x in ('aufnahme.wav', 'text.txt'))


def stimmen():
    """Namen aller Stimmen"""
    d = lager() if wz.AUSGABE else ''
    return sorted(n for n in os.listdir(d) if ist_stimme(os.path.join(d, n))) if os.path.isdir(d) else []


def da(n):
    """Prüft, ob es die Stimme gibt"""
    if n not in stimmen():
        raise Meldung(404, 'Diese Stimme gibt es nicht mehr.')
    return n


def text(n):
    """Text der Sprechprobe"""
    with open(pfad(n, 'text.txt'), encoding='utf8') as f:
        return f.read().strip()


def toene(n):
    """{Tonlage: gesprochener Text} der vorhandenen Proben"""
    try:
        T = json.load(open(pfad(n, 'toene.json'), encoding='utf8'))
    except (OSError, ValueError):
        return {}
    return {k: t for k, t in T.items() if k in TOENE and os.path.exists(pfad(n, f'ton_{k}.wav'))}


def aussprache():
    """Wörter, die das Modell falsch spricht: Zeilen „Wort = Schreibweise“"""
    try:
        return open(os.path.join(lager(), 'aussprache.txt'), encoding='utf-8-sig').read()
    except OSError:
        return ''


def sprechtext(t):
    """Wörter aus der Ausspracheliste ersetzen"""
    W = {
        a.strip().lower(): b.strip()
        for a, b in (z.split('=', 1) for z in aussprache().splitlines() if '=' in z and z[0] != '#')
    }
    return re.sub(r'[A-Za-zÄÖÜäöüß]+', lambda m: W.get(m[0].lower(), m[0]), t)


# ---- Ton teilen und messen ----
def kuerze(a):
    """Stille an den Enden weg. Rückgabe: (Ton, Sekunden vorn entfernt, Sekunden hinten entfernt)"""
    a = np.asarray(a, np.float32).reshape(-1)
    f = HZ // 100
    if len(a) < 5 * f:
        return a, 0.0, 0.0
    p = ton.pegel(a)
    k = np.where(p > np.percentile(p, 90) * 0.05)[0]
    v = max(0, k[0] - 5) * f
    e = min(len(a), (k[-1] + 11) * f)
    b = a[v:e].copy()
    m = min(len(b) // 4, HZ // 100)
    if m:
        b[:m] *= np.linspace(0, 1, m)
        b[-m:] *= np.linspace(1, 0, m)
    return b, v / HZ, (len(a) - e) / HZ


def hast(a, t):
    """Zeichen je Sekunde ohne Stille an den Enden, geteilt durch ein ruhiges Tempo (16)"""
    k = np.where(np.abs(a) > 0.02)[0]
    return len(t) / max(0.3, (k[-1] - k[0]) / HZ) / 16 if len(k) else 9


def teile(a, T):
    """Schneidet den Ton eines Abschnitts an den Sprechpausen in die Sätze T. Rückgabe: (Güte, Stücke); Güte = schlechtestes Verhältnis von Länge zu erwarteter Länge"""
    f = HZ // 100
    n = len(a) // f
    if n < 10 or np.abs(a).max() < 1e-3:
        return 99.0, None
    p = ton.pegel(a)
    still = p < np.percentile(p, 90) * 0.06
    k = np.where(~still)[0]
    A, E = k[0], k[-1] + 1
    P = []
    i = A
    while i < E:
        if still[i]:
            j = i
            while j < E and still[j]:
                j += 1
            if j - i >= 7:
                P.append(((i + j) // 2, j - i))
            i = j
        else:
            i += 1
    if len(T) == 1:
        return 1.0, [a[max(0, A - 8) * f : (E + 12) * f]]
    if len(P) < len(T) - 1:
        return 99.0, None
    g = np.array([len(t) + 6 * len(re.findall(r'[,:.!?]', t[:-1])) + 5 for t in T], float)
    g *= (E - A) / g.sum()
    K = [(A, 0)] + P + [(E, 0)]
    m = len(K)
    C = np.full((len(T) + 1, m), 1e18)
    B = np.zeros((len(T) + 1, m), int)
    C[0, 0] = 0
    for s in range(1, len(T) + 1):
        for y in range(s, m):
            if s == len(T) and y != m - 1:
                continue
            for x in range(s - 1, y):
                c = (
                    C[s - 1, x]
                    + (K[y][0] - K[x][0] - g[s - 1]) ** 2 / g[s - 1]
                    - (0.8 * min(K[y][1], 60) if y < m - 1 else 0)
                )
                if c < C[s, y]:
                    C[s, y] = c
                    B[s, y] = x
    y = m - 1
    S = [y]
    for s in range(len(T), 0, -1):
        y = B[s, y]
        S.append(y)
    S = [K[x][0] for x in S[::-1]]
    q = max(max((S[i + 1] - S[i]) / g[i], g[i] / max(1, S[i + 1] - S[i])) for i in range(len(T)))
    return float(q), [a[S[i] * f : S[i + 1] * f] for i in range(len(T))]


def stille(w, ab=0.18, schwelle=5):
    """[(Beginn, Ende)] der Pausen im Inneren, aus der Welle (je 10 ms)"""
    w = np.array(w)
    g = max(schwelle, np.percentile(w, 90) * 0.09) if len(w) else 0
    leise = w < g
    aus = []
    i = 0
    while i < len(w):
        if leise[i]:
            j = i
            while j < len(w) and leise[j]:
                j += 1
            if i > 5 and j < len(w) - 5 and (j - i) * kurve.HOP >= ab:
                aus.append((round(i * kurve.HOP, 2), round(j * kurve.HOP, 2)))
            i = j
        else:
            i += 1
    return aus


def fluss(a, t):
    """Tempo, Pausen und Melodie aus Probe 1. Pausen zählen wie auf der Zeitleiste, also zwischen den gekürzten Sätzen"""
    S = ton.saetze(t)
    T = [t for t, _ in S]
    A = kurve.analyse(a, HZ)
    v = np.array([x for x in A['hz'] if x], float)
    F = dict(VORGABE, hz=A['mitte'])
    if len(v) > 50:
        h = 12 * np.log2(v / A['mitte'])
        F['umfang'] = round(float(np.percentile(h, 90) - np.percentile(h, 10)), 1)
    q, X = teile(a, T)
    if not X or q > 3:
        F['tempo'] = round(len(t) / (len(a) / HZ) * 1.12, 1)
        return F
    K = [kuerze(x) for x in X]
    P = [K[i][2] + K[i + 1][1] for i in range(len(K) - 1)]
    ab = [S[i + 1][1] for i in range(len(P))]
    med = lambda L, sonst, lo, hi: round(float(min(hi, max(lo, np.median(L)))), 2) if L else sonst
    F['satz'] = med([p for p, x in zip(P, ab) if not x], 0.45, 0.1, 1.5)
    F['absatz'] = med([p for p, x in zip(P, ab) if x], round(F['satz'] * 1.8, 2), F['satz'], 2.5)
    B = [kurve.analyse(k[0], HZ) for k in K]
    F['komma'] = med([e - b for x in B for b, e in stille(x['welle'], 0.1)], 0.2, 0.08, 0.8)
    F['tempo'] = round(float(np.median([len(t) / (len(k[0]) / HZ) for t, k in zip(T, K) if len(t) > 20] or [15])), 1)
    E = [x['ende'] for x, t in zip(B, T) if x['ende'] is not None and t[-1] != '?']
    F['ende'] = round(float(np.median(E)), 1) if E else None
    return F


def profil(n):
    """Auswertung beider Proben; wird gespeichert und nur neu berechnet, wenn sich eine Aufnahme geändert hat"""
    D = ['aufnahme.wav'] + [f'ton_{k}.wav' for k in toene(n)]
    stand = {d: round(os.path.getmtime(pfad(n, d)), 1) for d in D}
    f = pfad(n, 'profil.json')
    try:
        P = json.load(open(f, encoding='utf8'))
        if P['stand'] == stand and P['messung'] == kurve.MESSUNG:
            return P
    except (OSError, ValueError, KeyError):
        pass
    try:
        t = open(pfad(n, 'text_absaetze.txt'), encoding='utf8').read()
    except OSError:
        t = text(n)
    P = {'stand': stand, 'messung': kurve.MESSUNG, 'fluss': fluss(ton.lade(pfad(n, 'aufnahme.wav')), t), 'toene': {}}
    for k, x in toene(n).items():
        a = ton.lade(pfad(n, f'ton_{k}.wav'))
        A = kurve.analyse(a, HZ)
        P['toene'][k] = {
            'ende': A['ende'],
            'hz': A['mitte'],
            'tempo': round(len(x) / (len(a) / HZ), 1),
            'dauer': round(len(a) / HZ, 1),
        }
    with open(f, 'w', encoding='utf8') as h:
        json.dump(P, h, ensure_ascii=False, indent=1)
    return P


def hinweise(P):
    """Tipps, wenn die Sprechprobe eintönig klingt"""
    T = P['toene']
    h = []
    e = lambda k: T.get(k, {}).get('ende')
    if e('frage') is not None and e('aussage') is not None and e('frage') - e('aussage') < 4:
        h.append(
            'Frage und Aussage enden fast gleich. Sprich die Fragen deutlicher nach oben, dann lernt die App den Unterschied.'
        )
    if e('aussage') is not None and e('aussage') > 1:
        h.append('Deine Aussage geht am Ende nach oben. Sprich sie so, als wäre damit alles gesagt.')
    z = [x['hz'] for k, x in T.items() if x['hz'] and k in ('aussage', 'begeistert', 'geheimnis')]
    if len(z) == 3 and max(z) / min(z) < 1.06:
        h.append('Die Tonlagen klingen einander sehr ähnlich. Übertreib ruhig ein bisschen.')
    return h


# ---- Anlegen ----
def sichern(n, d):
    """Alte Datei als vorher_… aufheben"""
    if os.path.exists(pfad(n, d)):
        shutil.copyfile(pfad(n, d), pfad(n, 'vorher_' + d))


def pruefe(a, t):
    """Hinweise zur Probe und die an den Enden gekürzte Fassung"""
    h = wz.pruefe(a)
    b, _, _ = kuerze(a)
    d = len(b) / HZ
    if d < 8:
        h.append('Kurz: 20 bis 30 Sekunden sind besser.')
    if d > 45:
        h.append('Lang: über 45 Sekunden bringen meist nichts mehr.')
    if not 8 <= len(t) / d <= 24:
        h.append('Länge und Text passen nicht zusammen. Hast du genau diesen Text gesprochen?')
    return b, h


def stimmname(n, ersetzen):
    """Namen prüfen und von unerlaubten Zeichen befreien"""
    n = re.sub(r'[^\w \-]', '', str(n or '')).strip()[:60]
    if not n:
        fehl('Bitte einen Namen für die Stimme eingeben.')
    if n in stimmen() and not ersetzen:
        fehl(f'„{n}“ gibt es schon. Bitte einen anderen Namen wählen.')
    return n


def lege_an(n, a, t):
    """Stimme mit Aufnahme und Text anlegen"""
    os.makedirs(pfad(n, ''), exist_ok=True)
    for x in ('aufnahme.wav', 'text.txt', 'text_absaetze.txt'):
        sichern(n, x)  # beim Ersetzen die bisherige Aufnahme aufheben
    for x, y in (('text_absaetze.txt', t), ('text.txt', re.sub(r'\s+', ' ', t).strip())):
        with open(pfad(n, x), 'w', encoding='utf8') as f:
            f.write(y)
    ton.schreibe(pfad(n, 'aufnahme.wav'), ton.gleichlaut(a))


def speichere_toene(n, a, marken):
    """Teilt Probe 2 an den Marken (Sekunden, an denen weitergeblättert wurde), jeweils an der leisesten Stelle in der Nähe. Ohne Marken an den Sprechpausen"""
    K = list(TOENE)
    T = [TOENE[k][2] for k in K]
    if marken:
        if len(marken) != len(K) - 1 or sorted(marken) != marken:
            fehl('Die Aufnahme passt nicht zu den acht Texten. Bitte noch einmal aufnehmen.')
        f = HZ // 50
        m = len(a) // f
        p = np.convolve(np.sqrt((a[: m * f].reshape(m, f) ** 2).mean(1)), np.ones(7) / 7, 'same')
        G = [0]
        for x in marken:
            lo = max(G[-1] // f + 5, int((x - 0.5) * 50))
            hi = min(m, int((x + 0.7) * 50))
            G.append((lo + int(np.argmin(p[lo:hi]))) * f if hi > lo else int(x * HZ))
        G.append(len(a))
        X = [a[G[i] : G[i + 1]] for i in range(len(K))]
    else:
        q, X = teile(a, T)
        if not X or q > 2.6:
            fehl(
                'In dieser Aufnahme finde ich die acht Texte nicht wieder. Bitte alle in der gezeigten Reihenfolge sprechen, mit einer Sekunde Pause dazwischen.'
            )
    X = [kuerze(x)[0] for x in X]
    for k, x, t in zip(K, X, T):
        if len(x) < HZ or np.percentile(np.abs(x), 95) < 0.004 or not 5 < len(t) / (len(x) / HZ) < 32:
            fehl(
                f'Bei „{TOENE[k][0]}“ passen Aufnahme und Text nicht zusammen. Bitte Probe 2 noch einmal aufnehmen und erst nach dem Sprechen auf „Weiter“ klicken.'
            )
    sichern(n, 'toene.json')
    for k, x in zip(K, X):
        sichern(n, f'ton_{k}.wav')
        ton.schreibe(pfad(n, f'ton_{k}.wav'), ton.gleichlaut(x))
    with open(pfad(n, 'toene.json'), 'w', encoding='utf8') as h:
        json.dump(dict(zip(K, T)), h, ensure_ascii=False, indent=1)


def antwort(n, h=()):
    """Gemeinsame Antwort nach einer Sprechprobe"""
    return {'name': n, 'hinweise': list(h), 'stimmen': stimmen()}


def quelle(koerper, pf):
    """Ton aus der Anfrage oder aus einer Datei"""
    return (
        wz.ton_aus(koerper) if koerper else ton.lade(pf) if os.path.isfile(pf) else fehl('Die Datei ist nicht mehr da.')
    )


@weg('POST', '/api/stimme')
def api_stimme(koerper, name='', pfad='', ersetzen=''):
    """Sprechprobe 1, aus dem Mikrofon oder aus einer Datei"""
    n = stimmname(name, ersetzen)
    b, h = pruefe(quelle(koerper, pfad), FLUSS)
    lege_an(n, b, FLUSS)
    return antwort(n, h)


@weg('POST', '/api/toene')
def api_toene(koerper, name='', pfad='', marken=''):
    """Sprechprobe 2"""
    speichere_toene(da(name), quelle(koerper, pfad), [float(x) for x in marken.split(',') if x])
    return antwort(name)


@weg('POST', '/api/stimme/ordner')
def api_stimme_ordner():
    """Vorhandene Stimmen übernehmen: Der Ordner wird kopiert, das Original bleibt"""
    z = fenster.waehle_ordner(
        'Ordner einer Stimme (darin liegen „aufnahme.wav“ und „text.txt“) oder ein Ordner mit mehreren Stimmen'
    )
    if not z:
        return antwort('')
    L = [z] if ist_stimme(z) else [os.path.join(z, x) for x in os.listdir(z) if ist_stimme(os.path.join(z, x))]
    neu = []
    if not L:
        fehl('In diesem Ordner liegt keine Stimme.')
    if os.path.realpath(L[0]).startswith(os.path.realpath(lager()) + os.sep):
        fehl('Diese Stimme ist schon in deinem Arbeitsordner.')
    for d in L:
        g = n = os.path.basename(d)
        i = 2
        while os.path.exists(pfad(n, '')):
            n = f'{g} {i}'
            i += 1
        os.makedirs(pfad(n, ''))
        for x in os.listdir(d):
            if re.fullmatch(r'aufnahme\.wav|ton_\w+\.wav|toene\.json|text\w*\.txt', x):
                shutil.copy2(os.path.join(d, x), pfad(n, x))
        neu.append(n)
    return antwort(neu[0])


@weg('POST', '/api/stimme/projekt')
def api_stimme_projekt(d):
    """Stimme aus einem Projekt mit Text: zusammenhängende, gut erkannte Sätze, bis etwa 25 Sekunden beisammen sind"""
    p = wz.bild(wz.hole(d.get('projekt', '')))
    n = stimmname(d.get('name'), False)
    best = []
    L = []
    l = 0
    if p['frei']:
        fehl('In diesem Projekt steht kein Text zu den Aufnahmen. Bitte nimm ein Projekt mit Text.')
    for x in wz.da(p) + [None]:
        f = x and wz.gewaehlt(x)
        if (
            f
            and not f.get('ki')
            and f.get('voll', True)
            and (x['geprueft'] or not (f.get('unsicher') or f.get('fehlt')))
        ):
            L.append(x)
            l += f['dauer']
        else:
            L = []
            l = 0
        if sum(wz.gewaehlt(y)['dauer'] for y in L) > sum(wz.gewaehlt(y)['dauer'] for y in best):
            best = list(L)
        if l >= 25:
            break
    if sum(wz.gewaehlt(y)['dauer'] for y in best) < 8:
        fehl('In diesem Projekt sind zu wenige sicher erkannte Sätze hintereinander. Bitte nimm Sprechprobe 1 auf.')
    for x in best:
        wz.gewaehlt(x)['regler'] = {}
    p['klang'] = 'aus'
    a, _ = ton.setze([y for x in best for y in wz.stuecke(p, x)])
    lege_an(n, a, ' '.join(x['sag'] for x in best))
    return antwort(n)


@weg('GET', '/api/profil/{n}')
def api_profil(n):
    """Gemessene Sprechweise einer Stimme"""
    P = profil(da(n))
    return {**P, 'hinweise': hinweise(P), 'probe2': len(P['toene'])}


@weg('GET', '/stimme/{n}')
def api_stimme_hoeren(n):
    """Sprechprobe anhören"""
    return Datei(pfad(da(n), 'aufnahme.wav'), 'audio/wav')


@weg('POST', '/api/stimme/weg')
def api_stimme_weg(d):
    """In den Papierkorb, damit nichts versehentlich verloren geht"""
    n = da(d.get('name'))
    import clr

    clr.AddReference('Microsoft.VisualBasic')
    from Microsoft.VisualBasic.FileIO import FileSystem, UIOption, RecycleOption

    FileSystem.DeleteDirectory(pfad(n, '').rstrip('\\/'), UIOption.OnlyErrorDialogs, RecycleOption.SendToRecycleBin)
    return antwort('')


@weg('POST', '/api/aussprache')
def api_aussprache(d):
    """Ausspracheliste speichern"""
    os.makedirs(lager(), exist_ok=True)
    with open(os.path.join(lager(), 'aussprache.txt'), 'w', encoding='utf8') as f:
        f.write(str(d.get('text', ''))[:20000])
    return {}

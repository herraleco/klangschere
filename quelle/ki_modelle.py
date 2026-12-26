# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Zusatz „Stimme klonen“: Liste der Sprachmodelle, Herunterladen und Einrichten. Nichts davon steckt in der App selbst, und ohne Zustimmung wird nichts geladen.
Ein Modell besteht aus zwei Ordnern: modell/ (von Hugging Face, fester Stand mit Prüfsummen) und umgebung/ (eigenes Python mit den passenden Paketen, eingerichtet mit uv)."""

import ctypes, hashlib, json, os, shutil, subprocess, threading, time, traceback, urllib.error, urllib.request, zipfile
import umgebung as um, fenster
from weiche import Meldung, weg


def fehl(t):
    """Mit einer verständlichen Meldung abbrechen"""
    raise Meldung(400, t)


UV = (
    'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip',
    15809813,
    '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f',
)
TORCH = '2.9.1'
STAND = '2026-12-20'  # Pakete ohne feste Liste: nur Fassungen bis zu diesem Tag
# dateien: (Name, Größe, Prüfsumme). 64 Zeichen = SHA-256, 40 Zeichen = Git-Prüfsumme
MODELLE = {
    'voxcpm2': {
        'name': 'VoxCPM2',
        'von': 'OpenBMB',
        'art': 'voxcpm2',
        'repo': 'openbmb/VoxCPM2',
        'stand': '7936080b41163874f38610f46f438e2c0757f9fd',
        'lizenz': 'Apache 2.0',
        'deutsch': 'Deutsch ist eine von 30 Sprachen.',
        'karte': 8,
        'pakete': 6.5,
        'python': '3.10',
        'liste': 'pakete-voxcpm2.txt',
        'stil': True,
        'text': 'Mit dieser App und deutschen Texten erprobt. Kann Stimmen auch frei erfinden, braucht aber eine kräftige Grafikkarte.',
        'dateien': [
            ('audiovae.pth', 376951122, '94b5d51e107e0507d4acc976cfdadb64edd6fd06d1f751dadbf2fd1594274bf1'),
            ('config.json', 4336, '792f1c223ed607f9e508c0a0deb15dd9532483be'),
            ('model.safetensors', 4580080592, 'f7f964cfa9da23653baec6e6f7750719977ad944ed9f95fe52fe3a620506891d'),
            ('special_tokens_map.json', 1632, '8619dda6f3eb6d60d0a1bb274820054e46f41699'),
            ('tokenization_voxcpm2.py', 2895, 'e7d768677298d058fa6ef8b160e3ca4430997fad'),
            ('tokenizer.json', 3676772, '41a5c2a8dba4058dd1ad73fb898abf5e4f64f0f9'),
            ('tokenizer_config.json', 5059, 'fecf4cdae73b57053cac2ad34c67febbe4e4f08b'),
            ('README.md', 7903, '8d79f2bfb65aef510fe19cf67113bbaef976e8bf'),
        ],
    },
    'qwen06': {
        'name': 'Qwen3-TTS 0.6B',
        'von': 'Alibaba Qwen',
        'art': 'qwen3tts',
        'repo': 'Qwen/Qwen3-TTS-12Hz-0.6B-Base',
        'stand': '5d83992436eae1d760afd27aff78a71d676296fc',
        'lizenz': 'Apache 2.0',
        'deutsch': 'Deutsch ist eine von 10 Sprachen.',
        'karte': 4,
        'pakete': 6,
        'python': '3.12',
        'liste': ['qwen-tts==0.1.1'],
        'stil': False,
        'text': 'Kleiner und sparsamer, mit dieser App und deutschen Texten erprobt. Rechnet länger als VoxCPM2. Kann keine Stimmen erfinden und keine Anweisungen wie „flüstern“.',
        'dateien': [
            ('config.json', 4494, '4e923f500f5c3eeb78d44072e7049b28817c2e04'),
            ('generation_config.json', 245, '1872b16d4535564abf2db5d6debe6cddd82b7f2e'),
            ('merges.txt', 1671839, '20024bfe7c83998e9aeaf98a0cd6a2ce6306c2f0'),
            ('model.safetensors', 1829344272, '180b3b10eb1c9f1b4db7806d5475bae3071c0243c299d49926bab1da3b6946f6'),
            ('preprocessor_config.json', 127, '0525dd953bb9241912f7147666f0d535165d5d4f'),
            ('speech_tokenizer/config.json', 2336, '06cc8dc4c5ec8a1929086b71b98c313020d9268b'),
            ('speech_tokenizer/configuration.json', 76, 'ab58e2eaf53cd14a1a2a7527d9261ceea93a24cd'),
            (
                'speech_tokenizer/model.safetensors',
                682293092,
                '836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258',
            ),
            ('speech_tokenizer/preprocessor_config.json', 234, 'ba40914f4f49ab98a8ca545d4892ef7291a39592'),
            ('tokenizer_config.json', 7344, '6ff9fd60cc623bb54bbd603cbd418c97a11528d7'),
            ('vocab.json', 2776833, '4783fe10ac3adce15ac8f358ef5462739852c569'),
            ('README.md', 3640, '50931da8c9b34f7233394b5c3063a47ef3285acf'),
        ],
    },
}


# ---- Wo liegt was? ----
def basis():
    """Ordner für Sprachmodelle"""
    return um.einstellungen().get('ki') or os.path.join(
        um.RECHNER if um.TRAGBAR else um.LOKAL, 'sprachmodelle'
    )  # nie auf den USB-Stick: die Modelle sind für diesen PC eingerichtet


def python(d):
    """Das eigene Python eines Modells"""
    return os.path.join(d, 'umgebung', 'Scripts', 'python.exe')


def passt(d, m):
    """Liegt in d ein fertiges Modell dieser Art, mit eigener Umgebung?"""
    return (
        bool(d)
        and os.path.isfile(python(d))
        and all(
            os.path.isfile(os.path.join(d, 'modell', n)) and os.path.getsize(os.path.join(d, 'modell', n)) == g
            for n, g, _ in m['dateien']
            if g > 5e6
        )
    )


def ort(i):
    """Ordner eines eingerichteten Modells oder ''"""
    f = (um.einstellungen().get('ki_vorhanden') or {}).get(i)
    m = MODELLE[i]
    if passt(f, m):
        return f
    d = os.path.join(basis(), i)
    return d if os.path.isfile(os.path.join(d, 'fertig.json')) and passt(d, m) else ''


def gewaehlt():
    """Das benutzte Modell: das zuletzt gewählte, sonst das erste eingerichtete"""
    w = um.einstellungen().get('ki_modell')
    return next((i for i in ([w] if w in MODELLE else []) + list(MODELLE) if ort(i)), None)


KARTE = None


def karte():
    """Grafikkarte von NVIDIA: {name, gb, treiber} oder {}"""
    global KARTE
    if KARTE is None:
        KARTE = {}
        try:
            o = subprocess.run(
                [
                    shutil.which('nvidia-smi') or os.path.join(os.environ['SystemRoot'], 'System32', 'nvidia-smi.exe'),
                    '--query-gpu=name,memory.total,driver_version',
                    '--format=csv,noheader,nounits',
                ],
                capture_output=True,
                text=True,
                timeout=15,
                creationflags=um.STUMM,
            ).stdout.splitlines()
            n, g, t = [x.strip() for x in o[0].split(',')]
            KARTE = {'name': n, 'gb': round(int(g) / 1024), 'treiber': t}
        except Exception:
            pass
    return KARTE


def frei():
    """Freier Platz auf dem Laufwerk der Modelle in Byte"""
    d = basis()
    while not os.path.isdir(d):
        d = os.path.dirname(d)
    return shutil.disk_usage(d).free


def groesse(m):
    """Größe eines Modells in Byte"""
    return sum(g for _, g, _ in m['dateien'])


# ---- Herunterladen ----
LADE = {'laeuft': False, 'modell': None, 'text': '', 'ist': 0, 'von': 0, 'fehler': '', 'nr': 0}
HALT = threading.Event()
PROZ = {'p': None}
SCHLOSS = threading.Lock()


class Halt(Exception):
    pass


def pruefsumme(f, soll):
    """Stimmt die Prüfsumme der Datei?"""
    h = hashlib.sha256() if len(soll) == 64 else hashlib.sha1(b'blob %d\0' % os.path.getsize(f))
    with open(f, 'rb') as q:
        while b := q.read(1 << 22):
            if HALT.is_set():
                raise Halt
            h.update(b)
    return h.hexdigest() == soll


def hole(url, ziel, gross, summe):
    """Datei laden und prüfen. Ein abgebrochener Download geht an derselben Stelle weiter"""
    teil = ziel + '.teil'
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    if os.path.isfile(ziel) and os.path.getsize(ziel) == gross and pruefsumme(ziel, summe):
        LADE['ist'] += gross
        return
    da = os.path.getsize(teil) if os.path.exists(teil) else 0
    if da > gross:
        os.remove(teil)
        da = 0
    LADE['ist'] += da
    fehler = 0
    while da < gross:
        try:
            q = urllib.request.Request(
                url, headers={'User-Agent': 'Mozilla/5.0', **({'Range': f'bytes={da}-'} if da else {})}
            )
            with urllib.request.urlopen(q, timeout=60) as r:
                if da and r.status != 206:
                    LADE['ist'] -= da
                    da = 0
                with open(teil, 'ab' if da else 'wb') as f:
                    while b := r.read(1 << 20):
                        if HALT.is_set():
                            raise Halt
                        f.write(b)
                        da += len(b)
                        LADE['ist'] += len(b)
                        fehler = 0
            if da < gross:
                raise OSError('Verbindung abgebrochen')
            if da > gross:
                break
        except (OSError, urllib.error.URLError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 404, 410):
                raise RuntimeError(
                    f'Die Datei ist im Netz nicht mehr zu finden (Fehler {e.code}): {os.path.basename(ziel)}'
                )
            if getattr(e, 'errno', None) == 28:
                raise RuntimeError('Die Festplatte ist voll.')
            fehler += 1
            print('Download:', e)
            if fehler > 5:
                raise RuntimeError(
                    'Keine Verbindung zum Internet. Beim nächsten Versuch geht es an derselben Stelle weiter.'
                )
            for _ in range(fehler * 20):
                if HALT.is_set():
                    raise Halt
                time.sleep(0.1)
    if not pruefsumme(teil, summe):
        os.remove(teil)
        raise RuntimeError(f'„{os.path.basename(ziel)}“ kam beschädigt an. Bitte noch einmal versuchen.')
    os.replace(teil, ziel)


def starte(b, **k):
    """Fremdes Programm starten. Die Exe merkt sich einen eigenen DLL-Ordner, den dürfen andere Programme nicht erben"""
    e = {
        x: y
        for x, y in os.environ.items()
        if not x.upper().startswith(('PYTHON', '_PYI', '_MEI', 'UV_', 'VIRTUAL_ENV', 'STIMMEN_'))
    }
    e['PATH'] = os.pathsep.join(
        x for x in e.get('PATH', '').split(os.pathsep) if not (um.FEST and x.startswith(um.HIER))
    )
    e.update(k.pop('env', {}))
    d = ctypes.windll.kernel32.SetDllDirectoryW
    with SCHLOSS:
        if um.FEST:
            d(None)
        try:
            return subprocess.Popen(b, env=e, creationflags=um.STUMM, **k)
        finally:
            if um.FEST:
                d(um.HIER)


def uv(*a):
    """uv ausführen, letzte Zeile der Ausgabe als Zwischenstand zeigen"""
    b = basis()
    p = starte(
        [os.path.join(b, 'uv', 'uv.exe'), *a],
        env={
            'UV_CACHE_DIR': os.path.join(b, 'zwischen'),
            'UV_PYTHON_INSTALL_DIR': os.path.join(b, 'python'),
            'UV_PYTHON_PREFERENCE': 'only-managed',
            'UV_NO_CONFIG': '1',
            'UV_PYTHON_INSTALL_REGISTRY': '0',
            'UV_PYTHON_INSTALL_BIN': '0',
            'UV_HTTP_TIMEOUT': '300',
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        text=True,
        encoding='utf8',
        errors='replace',
    )
    PROZ['p'] = p
    L = []
    for z in p.stdout:
        L.append(z.strip())
        print('uv:', z.rstrip())
    p.wait()
    PROZ['p'] = None
    if HALT.is_set():
        raise Halt
    if p.returncode:
        raise RuntimeError(
            'Die Programmteile ließen sich nicht einrichten. '
            + ' '.join([z for z in L if 'error' in z.lower() or '×' in z][:2] or L[-2:])[:300]
        )


def einrichten(i):
    """Modell herunterladen, prüfen und seine Umgebung einrichten"""
    m = MODELLE[i]
    b = basis()
    d = os.path.join(b, i)
    try:
        os.makedirs(d, exist_ok=True)
        LADE.update(ist=0, von=groesse(m) + UV[1], text='Das Modell wird geladen')
        z = os.path.join(b, 'uv', 'uv.zip')
        hole(UV[0], z, UV[1], UV[2])
        with zipfile.ZipFile(z) as f, open(os.path.join(b, 'uv', 'uv.exe'), 'wb') as q:
            shutil.copyfileobj(f.open(next(n for n in f.namelist() if n.split('/')[-1] == 'uv.exe')), q)
        for n, g, s in m['dateien']:
            hole(
                f'https://huggingface.co/{m["repo"]}/resolve/{m["stand"]}/{n}',
                os.path.join(d, 'modell', *n.split('/')),
                g,
                s,
            )
        LADE.update(ist=0, von=0, text='Ein eigenes Python wird eingerichtet')
        u = os.path.join(d, 'umgebung')
        uv('venv', '--python', m['python'], '--clear', u)
        py = python(d)
        LADE['text'] = 'Die Rechenprogramme werden geladen (PyTorch, mehrere GB, das dauert)'
        uv(
            'pip',
            'install',
            '--python',
            py,
            f'torch=={TORCH}',
            f'torchaudio=={TORCH}',
            '--index-url',
            'https://download.pytorch.org/whl/' + ('cu128' if karte() else 'cpu'),
        )
        LADE['text'] = 'Die restlichen Pakete werden geladen'
        uv(
            'pip',
            'install',
            '--python',
            py,
            *(
                ['-r', os.path.join(um.SKRIPTE, m['liste'])]
                if isinstance(m['liste'], str)
                else [*m['liste'], '--exclude-newer', STAND]
            ),
        )
        json.dump(
            {'modell': m['repo'], 'stand': m['stand'], 'torch': TORCH, 'karte': karte()},
            open(os.path.join(d, 'fertig.json'), 'w', encoding='utf8'),
        )
        shutil.rmtree(os.path.join(b, 'zwischen'), ignore_errors=True)
        um.merke(ki_modell=i)
        LADE['text'] = 'Fertig'
    except Halt:
        LADE['text'] = 'Angehalten. Beim nächsten Mal geht es an derselben Stelle weiter.'
    except Exception as e:
        traceback.print_exc()
        LADE.update(fehler=str(e)[:400], nr=LADE['nr'] + 1, text='')
    finally:
        LADE.update(laeuft=False)


def ende():
    """Download abbrechen, die App wird geschlossen"""
    HALT.set()
    p = PROZ['p']
    if p:
        p.kill()


# ---- Für die Oberfläche ----
def stand():
    """Alles, was die Seite „Stimme klonen“ über Modelle wissen muss"""
    k = karte()
    w = gewaehlt()
    return {
        'modelle': [
            {
                'id': i,
                **{x: m[x] for x in ('name', 'von', 'repo', 'lizenz', 'deutsch', 'karte', 'text', 'stil')},
                'laden': round(groesse(m) / 1e9 + (3.5 if k else 0.8), 1),
                'platz': round(groesse(m) / 1e9 + (m['pakete'] if k else 2.5), 1),
                'da': bool(o := ort(i)),
                'ort': o,
                'eigen': o == os.path.join(basis(), i),
                'begonnen': not o and os.path.isdir(os.path.join(basis(), i)),
                'gewaehlt': i == w,
            }
            for i, m in MODELLE.items()
        ],
        'grafik': k,
        'basis': basis(),
        'frei': round(frei() / 1e9),
        'lade': LADE,
    }


@weg('POST', '/api/ki/ordner')
def api_ordner():
    """Ordner für Sprachmodelle wählen"""
    if LADE['laeuft']:
        fehl('Es wird gerade etwas heruntergeladen.')
    z = fenster.waehle_ordner('Wohin sollen die Sprachmodelle? Sie brauchen viel Platz.', basis())
    if z:
        um.merke(ki=os.path.abspath(z))
    return stand()


@weg('POST', '/api/ki/laden')
def api_laden(d):
    """Download beginnen"""
    i = d.get('id')
    if i not in MODELLE:
        fehl('Dieses Modell gibt es nicht.')
    b = MODELLE[i]['pakete'] if karte() else 2.5
    with SCHLOSS:
        if LADE['laeuft']:
            fehl('Es wird schon ein Modell heruntergeladen.')
        da = sum(
            os.path.getsize(os.path.join(r, x)) for r, _, F in os.walk(os.path.join(basis(), i, 'modell')) for x in F
        )
        if frei() < groesse(MODELLE[i]) - da + (b + 3) * 1e9:
            fehl('Auf dieser Festplatte ist zu wenig Platz. Bitte einen anderen Ordner wählen.')
        HALT.clear()
        LADE.update(laeuft=True, modell=i, fehler='', text='Gleich geht es los', ist=0, von=0)
    threading.Thread(target=einrichten, args=(i,), daemon=True).start()
    return stand()


@weg('POST', '/api/ki/anhalten')
def api_anhalten():
    """Download anhalten, er lässt sich später fortsetzen"""
    ende()
    return stand()


@weg('POST', '/api/ki/vorhanden')
def api_vorhanden():
    """Ein Modell benutzen, das schon auf dem Rechner liegt. Es wird nur gelesen"""
    z = fenster.waehle_ordner('Ordner eines vorhandenen Modells (darin liegen „modell“ und „umgebung“)')
    if not z:
        return stand()
    i = next((i for i, m in MODELLE.items() if passt(z, m)), None)
    if not i:
        fehl(
            'In diesem Ordner liegt kein passendes Modell. Er muss die Unterordner „modell“ und „umgebung“ enthalten, und das Modell muss eines aus der Liste sein.'
        )
    um.merke(ki_vorhanden={**(um.einstellungen().get('ki_vorhanden') or {}), i: os.path.abspath(z)}, ki_modell=i)
    return stand()

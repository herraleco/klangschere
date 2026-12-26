# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Wo die App ihre Teile findet, wo sie Einstellungen ablegt und wie sie Hilfsprogramme ohne schwarzes Fenster startet."""

import json, os, subprocess, sys, threading, time

NAME = 'Klangschere'
VERSION = '2.3'
FRUEHER = 'Stimmen-Werkzeug'  # so hieß die App bis 25.12.2026


def daheim(basis):
    """Ordner der App in basis. Wer sie schon unter dem alten Namen benutzt hat, behält seinen Ordner samt Einstellungen, Projekten und Modellen"""
    neu, alt = os.path.join(basis, NAME), os.path.join(basis, FRUEHER)
    return alt if os.path.isdir(alt) and not os.path.isdir(neu) else neu


FEST = getattr(sys, 'frozen', False)
HIER = sys._MEIPASS if FEST else os.path.dirname(os.path.abspath(__file__))
EXE = os.path.dirname(sys.executable) if FEST else os.path.dirname(os.path.dirname(HIER))
SKRIPTE = os.path.join(HIER, 'skripte')
OBERFLAECHE = os.path.join(HIER, 'oberflaeche')
RECHNER = daheim(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'))  # Ordner der App auf diesem PC
STICK = os.path.join(
    EXE, NAME + '-Daten'
)  # gibt es diesen Ordner neben der Exe, liegt alles darin (tragbar, für den USB-Stick)
TRAGBAR = os.path.isdir(STICK) and not os.environ.get('STIMMEN_WERKZEUG_LOKAL')
LOKAL = os.environ.get('STIMMEN_WERKZEUG_LOKAL') or (
    STICK if TRAGBAR else RECHNER
)  # Einstellungen, Protokoll, Zwischenspeicher
os.makedirs(LOKAL, exist_ok=True)
STUMM = subprocess.CREATE_NO_WINDOW
SCHLOSS = threading.Lock()


POWERSHELL = [
    os.path.join(os.environ['SystemRoot'], 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe'),
    '-NoProfile',
    '-NonInteractive',
    '-ExecutionPolicy',
    'Bypass',
    '-File',
]


def powershell(skript, *a, zeit=900):
    """Eines der mitgelieferten Skripte ausführen (nutzt nur, was Windows mitbringt)"""
    return subprocess.run(
        [*POWERSHELL, os.path.join(SKRIPTE, skript), *a],
        capture_output=True,
        stdin=subprocess.DEVNULL,
        creationflags=STUMM,
        timeout=zeit,
    )


def ersetze(a, b):
    """os.replace mit Geduld: Virenschutz oder Datensicherung halten eine Datei manchmal für einen Augenblick fest"""
    for i in range(30):
        try:
            return os.replace(a, b)
        except PermissionError:
            if i == 29:
                raise
            time.sleep(0.1)


def _pfade(x, von, nach):
    """Den Anfang aller Pfade in x austauschen"""
    if isinstance(x, dict):
        return {k: _pfade(v, von, nach) for k, v in x.items()}
    return nach + x[len(von) :] if isinstance(x, str) and x.lower().startswith(von.lower()) else x


def einstellungen():
    """Gespeicherte Einstellungen. Tragbar stehen Pfade relativ zur Exe darin, weil der USB-Stick überall einen anderen Buchstaben hat"""
    try:
        with open(os.path.join(LOKAL, 'einstellungen.json'), encoding='utf8') as h:
            return _pfade(json.load(h), '<exe>', EXE.rstrip('\\'))
    except (OSError, ValueError):
        return {}


def merke(**k):
    """Einstellungen dazuspeichern"""
    with SCHLOSS:
        e = {**einstellungen(), **k}
        f = os.path.join(LOKAL, 'einstellungen.json')
        with open(f + '.neu', 'w', encoding='utf8') as h:
            json.dump(_pfade(e, EXE.rstrip('\\'), '<exe>') if TRAGBAR else e, h, ensure_ascii=False, indent=1)
        ersetze(f + '.neu', f)
    return e


def vorschlag():
    """Arbeitsordner, wenn niemand einen anderen wählt"""
    return os.path.join(STICK, 'Projekte und Dateien') if TRAGBAR else daheim(dokumente())


def dokumente():
    """Der Ordner „Dokumente“, auch wenn er verschoben ist (OneDrive)"""
    import ctypes

    if os.environ.get('STIMMEN_WERKZEUG_DOKUMENTE'):
        return os.environ['STIMMEN_WERKZEUG_DOKUMENTE']  # nur für Tests
    b = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, b)
    return b.value or os.path.expanduser('~')

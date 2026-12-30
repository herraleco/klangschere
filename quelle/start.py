# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Start der App. Zum Entwickeln: ..\\.venv\\Scripts\\python.exe -X utf8 start.py"""

import os, sys
import umgebung as um

if um.FEST or sys.stdout is None:  # ohne schwarzes Fenster gibt es keine Ausgabe, deshalb ins Protokoll
    f = os.path.join(um.LOKAL, 'protokoll.txt')
    sys.stdout = sys.stderr = open(f, 'w', encoding='utf8', buffering=1)
# Sonst reserviert numpy für jeden Prozessorkern viel Arbeitsspeicher. Die App rechnet nichts, was davon schneller würde
os.environ['OPENBLAS_NUM_THREADS'] = '1'
try:
    import numpy

    del os.environ['OPENBLAS_NUM_THREADS']  # soll nicht für gestartete Hilfsprogramme gelten
    import fenster, werkzeug, stimme_wandeln, spuren, ki_modelle, ki_stimmen, ki_sprechen, mithoeren

    werkzeug.ki_laedt = lambda: ki_modelle.LADE['laeuft']
except Exception:
    import ctypes, traceback

    traceback.print_exc()
    ctypes.windll.user32.MessageBoxW(
        None,
        'Die Klangschere konnte nicht starten. Einzelheiten stehen in\n' + os.path.join(um.LOKAL, 'protokoll.txt'),
        um.NAME,
        16,
    )
    os._exit(1)
if __name__ == '__main__':
    fenster.oeffne(werkzeug.beschaeftigt, werkzeug.extern)
    ki_sprechen.ende()
    mithoeren.api_ende()
    os._exit(0)

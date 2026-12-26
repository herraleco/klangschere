# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mithören beim Teleprompter: Die Spracherkennung von Windows (skripte/mithoeren.ps1) hört den laufenden Ton ab, hier wird daraus die Stelle im Text.

Die Erkennung kennt nur die Wörter rund um die aktuelle Stelle. Verspricht sich jemand, passt das Gehörte nicht zum Text und die Stelle bleibt stehen.
Fängt jemand den Satz neu an, geht sie mit zurück. Läuft ohne Internet und ohne Sprachmodell."""

import json, os, queue, shutil, struct, subprocess, tempfile, threading, winreg
from xml.sax.saxutils import escape

import soxr
import umgebung as um
from stimmen_zuordnen import woerter
from weiche import Meldung, weg

ABSCHNITT = 30  # Wörter je Abschnitt. Eingeschaltet sind immer der aktuelle und seine Nachbarn
WEITER = 50  # so viele Wörter über den Abschnitt hinaus darf ein Sprechstück gehen
SICHER = 0.2  # unsicherer Erkanntes zählt nicht
HZ = 16000
STARTZEIT = 20  # Sekunden


def moeglich():
    """Hat Windows auf diesem Rechner eine deutsche Spracherkennung?"""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Speech\Recognizers\Tokens') as alle:
            for i in range(winreg.QueryInfoKey(alle)[0]):
                with winreg.OpenKey(alle, winreg.EnumKey(alle, i) + r'\Attributes') as k:
                    if '407' in winreg.QueryValueEx(k, 'Language')[0].split(';'):
                        return True
    except OSError:
        pass
    return False


class Verfolger:
    """Findet zu den erkannten Wörtern die Stelle im Text. stelle = Nummer des nächsten Wortes, das gesprochen werden soll"""

    def __init__(self, text, anfaenge, stelle=0):
        self.text = [w.lower() for w in text]
        self.anfaenge = set(anfaenge)  # Wörter, mit denen ein Satz beginnt
        self.stelle = stelle
        self.wo = {}
        for i, w in enumerate(self.text):
            self.wo.setdefault(w, []).append(i)

    def hoere(self, erkannt):
        """erkannt: [[Wort, Sicherheit]]. Ändert die Stelle, wenn die letzten Wörter gut genug in den Text passen"""
        t = [w.lower() for w, _ in erkannt]
        if not t:
            return
        beste = None
        for e in self.wo.get(t[-1], []):
            n = 1  # so viele der letzten Wörter stehen auch im Text hintereinander
            while n < len(t) and e >= n and t[-1 - n] == self.text[e - n]:
                n += 1
            if sum(s for _, s in erkannt[-min(n, 4) :]) / min(n, 4) < SICHER:
                continue
            zeichen = sum(map(len, t[-n:]))
            anfang, neu = e + 1 - n, e + 1
            weit = neu - self.stelle
            if weit == 0:
                return
            if weit > 0:
                ausgelassen = max(0, anfang - self.stelle)
                if ausgelassen:  # je größer der Sprung, desto mehr Wörter müssen passen
                    gut = ausgelassen <= 25 and n >= 2 + ausgelassen / 2.5 and zeichen >= 8 + ausgelassen
                else:
                    gut = n >= 2 or weit == 1
                kosten = ausgelassen - n
            else:  # noch einmal angesetzt: am Satzanfang reichen zwei Wörter, mitten im Satz müssen es vier sein
                gut = weit >= -80 and (n >= 2 and zeichen >= 6 if anfang in self.anfaenge else n >= 4 and zeichen >= 16)
                kosten = -weit * 0.3 - n
            if gut and (beste is None or kosten < beste[0]):
                beste = (kosten, neu)
        if beste:
            self.stelle = beste[1]


def schreibe_grammatik(text, ordner):
    """Je Abschnitt eine Datei, die der Erkennung sagt, welche Wortfolgen vorkommen können: ab jedem Wort beliebig weit weiter"""
    for nr, von in enumerate(range(0, len(text), ABSCHNITT)):
        bis = min(len(text), von + ABSCHNITT)
        ende = min(len(text), bis + WEITER)
        starts = ''.join(f'<item><ruleref uri="#w{i}"/></item>' for i in range(von, bis))
        regeln = ''.join(
            f'<rule id="w{i}"><item>{escape(text[i])}</item>'
            + (f'<item repeat="0-1"><ruleref uri="#w{i + 1}"/></item>' if i < ende - 1 else '')
            + '</rule>'
            for i in range(von, ende)
        )
        with open(os.path.join(ordner, f'{nr}.grxml'), 'w', encoding='utf8') as h:
            h.write(
                '<?xml version="1.0" encoding="utf-8"?><grammar version="1.0" xml:lang="de-DE" root="R" xmlns="http://www.w3.org/2001/06/grammar">'
                f'<rule id="R" scope="public"><one-of>{starts}</one-of></rule>{regeln}</grammar>'
            )


class Mithoerer:
    """Ein laufendes Mithören. Die Oberfläche zählt Wörter so, wie sie dastehen, die Erkennung so, wie man sie spricht (3,5 sind drei Wörter)"""

    def __init__(self, anzeige, anfaenge, stelle):
        self.text = []
        self.von = []  # Wort der Anzeige -> erstes gesprochenes Wort
        for w in anzeige:
            self.von.append(len(self.text))
            self.text += woerter(w)
        self.von.append(len(self.text))
        if not self.text:
            raise Meldung(400, 'Im Text steht nichts, was man sprechen kann.')
        self.verfolger = Verfolger(self.text, [self.von[i] for i in anfaenge], self.von[stelle])
        self.umrechner = {}
        self.fenster = None
        self.schloss = threading.RLock()
        self.warteschlange = queue.Queue(200)  # höchstens etwa 20 Sekunden Ton, falls der Rechner nicht hinterherkommt
        self.bereit = threading.Event()
        self.ordner = tempfile.mkdtemp(prefix='mithoeren')
        schreibe_grammatik(self.text, self.ordner)
        self.programm = subprocess.Popen(
            [*um.POWERSHELL, os.path.join(um.SKRIPTE, 'mithoeren.ps1'), self.ordner],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=um.STUMM,
        )
        threading.Thread(target=self._lies, daemon=True).start()
        threading.Thread(target=self._schreibe, daemon=True).start()

    def _lies(self):
        """Erkanntes entgegennehmen (eigener Thread)"""
        for zeile in self.programm.stdout:
            try:
                x = json.loads(zeile)
            except ValueError:
                print('Mithören:', zeile.decode('cp850', 'ignore').rstrip())
                continue
            if x.get('bereit'):
                self.bereit.set()
            else:
                with self.schloss:
                    self.verfolger.hoere(x['w'])
                    self._richte_aus()
        shutil.rmtree(self.ordner, ignore_errors=True)

    def _schreibe(self):
        """Ton und Befehle weitergeben (eigener Thread, damit die Oberfläche nie warten muss)"""
        try:
            while (x := self.warteschlange.get()) is not None:
                self.programm.stdin.write(x)
                self.programm.stdin.flush()
            self.programm.stdin.close()
        except OSError:
            pass

    def _gib(self, x):
        try:
            self.warteschlange.put_nowait(x)
        except queue.Full:
            pass

    def _richte_aus(self):
        """Nur auf die Abschnitte rund um die aktuelle Stelle hören"""
        a = min(self.verfolger.stelle, len(self.text) - 1) // ABSCHNITT
        if a != self.fenster:
            self.fenster = a
            self._gib(struct.pack('<iii', -1, max(0, a - 1), a + 1))

    def ton(self, daten, rate):
        """Nächstes Stück Ton (16 Bit, ein Kanal)"""
        import numpy as np

        if rate not in self.umrechner:
            self.umrechner[rate] = soxr.ResampleStream(rate, HZ, 1, dtype='int16')
        x = self.umrechner[rate].resample_chunk(np.frombuffer(daten, '<i2')).tobytes()
        if x:
            self._gib(struct.pack('<i', len(x)) + x)

    def setze(self, stelle):
        """Jemand hat im Text geblättert"""
        with self.schloss:
            self.verfolger.stelle = self.von[max(0, min(stelle, len(self.von) - 1))]
            self._richte_aus()

    def stelle(self):
        """Nummer des nächsten Wortes in der Anzeige"""
        s = self.verfolger.stelle
        return next(i for i, v in enumerate(self.von) if v >= s)

    def lebt(self):
        return self.programm.poll() is None

    def ende(self):
        """Aufhören. Das Programm bekommt zwei Sekunden, um sich selbst zu beenden"""
        self._gib(None)

        def warte():
            try:
                self.programm.wait(2)
            except subprocess.TimeoutExpired:
                self.programm.kill()

        threading.Thread(target=warte, daemon=True).start()


LAUFEND = {'m': None}


@weg('GET', '/api/mithoeren')
def api_moeglich():
    """Kann der Teleprompter auf diesem Rechner mithören?"""
    return {'geht': moeglich()}


@weg('POST', '/api/mithoeren/start')
def api_start(d):
    """Mithören beginnen. d: woerter (wie angezeigt), saetze (Nummern der Satzanfänge), stelle"""
    api_ende()
    if not moeglich():
        raise Meldung(400, 'Windows hat auf diesem Rechner keine deutsche Spracherkennung.')
    m = LAUFEND['m'] = Mithoerer(d['woerter'], d['saetze'], d['stelle'])
    for _ in range(STARTZEIT * 10):
        if m.bereit.wait(0.1) or not m.lebt():
            break
    if not m.bereit.is_set():
        api_ende()
        raise Meldung(500, 'Die Spracherkennung von Windows ist nicht gestartet.')
    return {'stelle': m.stelle()}


def laufend():
    """Das laufende Mithören, sonst eine Meldung"""
    m = LAUFEND['m']
    if not m or not m.lebt():
        raise Meldung(409, 'Die Spracherkennung von Windows hat aufgehört.')
    return m


@weg('POST', '/api/mithoeren/ton/{rate}')
def api_ton(rate: int, koerper):
    """Nächstes Stück Ton, Antwort ist die Stelle im Text"""
    m = laufend()
    m.ton(koerper, rate)
    return {'stelle': m.stelle()}


@weg('POST', '/api/mithoeren/stelle')
def api_stelle(d):
    """Im Text wurde geblättert"""
    laufend().setze(d['stelle'])
    return {}


@weg('POST', '/api/mithoeren/ende')
def api_ende():
    """Mithören beenden"""
    m, LAUFEND['m'] = LAUFEND['m'], None
    if m:
        m.ende()
    return {}

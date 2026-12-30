<img src="logo.png" width="112" alt="Logo: eine Schere schneidet eine Tonwelle">

# Klangschere

Mit der Klangschere schneidest du Ton und Videos unter Windows. Sie ist für gesprochene Aufnahmen gemacht: Erklärvideos, Podcasts, Unterricht. Das Programm ist kostenlos, braucht kein Konto und keine Installation. Deine Aufnahmen bleiben auf deinem Rechner.

![Startseite mit den Aufgaben](bilder/start.png)

## Herunterladen und starten

1. Öffne die [neueste Fassung](https://github.com/herraleco/klangschere/releases/latest) und lade `Klangschere.exe` herunter (etwa 23 MB).
2. Doppelklicke die Datei.
3. Windows warnt dich beim ersten Start wahrscheinlich: „Der Computer wurde durch Windows geschützt“. Das liegt daran, dass die Datei keine digitale Unterschrift hat. Klicke auf „Weitere Informationen“ und dann auf „Trotzdem ausführen“. Mach das nur, wenn du die Datei von dieser Seite geladen hast.

Du brauchst Windows 10 oder 11 mit 64 Bit. Was sich geändert hat, steht unter [Was ist neu?](CHANGELOG.md).

## Die ersten Schritte

Such dir auf der Startseite eine Aufgabe aus oder zieh eine Datei ins Fenster. Danach geht es fast immer gleich weiter: bearbeiten, anhören, oben rechts exportieren. Deine Originaldatei wird nie verändert.

| Ich möchte … | So geht es |
|---|---|
| Versprecher herausschneiden | Bereich mit der Maus markieren, dann `Entf` drücken |
| lange Pausen kürzen | oben auf „Pausen kürzen“ klicken |
| Rauschen loswerden | oben auf „Stimme verbessern“ klicken |
| Musik unterlegen | Musikdatei dazuziehen. Sie kann leiser werden, sobald jemand spricht |
| etwas rückgängig machen | `Strg` + `Z` |
| beim Aufnehmen einen Text ablesen | „Aufnehmen“ wählen, dann „Mit Teleprompter …“ |

Projekte und fertige Dateien liegen im Ordner „Dokumente\Klangschere“. Über „Speicherort“ auf der Startseite kannst du einen anderen wählen.

### Vom USB-Stick benutzen

Kopier die Exe auf den Stick, starte sie dort und klicke unten auf der Startseite auf „Für USB-Stick einrichten“. Neben der Exe entsteht der Ordner „Klangschere-Daten“. Ab dem nächsten Start liegen dort Einstellungen und neue Projekte. Die Exe und dieser Ordner müssen zusammenbleiben. Beim Start entpackt sich das Programm in den Temp-Ordner des PCs und räumt ihn beim Schließen wieder auf. „Stimme klonen“ bleibt an den PC gebunden, auf dem du es eingerichtet hast.

## Was die Klangschere kann

![Mehrspur-Editor mit Sprecher und Musik](bilder/editor.png)

- **Schneiden:** beliebig viele Spuren, teilen, verschieben, ein- und ausblenden, Lautstärke als Kurve zeichnen
- **Video:** Bild und Ton zusammen schneiden und als MP4 speichern, bisher mit einer Videodatei je Projekt
- **Aufnehmen:** auch während andere Spuren laufen. Der Ton wird dabei laufend gespeichert
- **Stimme verändern:** mit deiner Betonung wie eine andere Figur klingen, zum Beispiel wie ein Esel im Stimmbruch, ohne KI
- **Stimme verbessern:** Rauschen, Zischlaute, Atmer, Lautstärke und Klang, dazu Tempo und Tonhöhe
- **Text einsprechen:** Du liest einen Text vor, die App ordnet die Aufnahme den Sätzen zu und sortiert Versprecher aus. Dafür nutzt sie die deutsche Spracherkennung von Windows
- **Speichern:** MP3, WAV, M4A, FLAC, OGG, auf Wunsch in der passenden Lautstärke für Podcast oder YouTube

### Teleprompter

![Teleprompter: Der aktuelle Satz ist hell, die anderen sind grau](bilder/teleprompter.png)

Beim Aufnehmen kann dein Text groß durchs Bild laufen. Unter „Text läuft“ wählst du, wie:

- **mit meinen Worten mit:** Der Text folgt dem, was du sagst. Verhaspelst du dich, bleibt er stehen. Fängst du den Satz neu an, springt er mit zurück. Dafür hört die deutsche Spracherkennung von Windows zu. Das läuft ohne Internet und braucht keinen Download.
- **in festem Tempo:** Du stellst die Geschwindigkeit ein. Auf Wunsch wartet der Text, solange du still bist.

Mit der Leertaste hältst du an, mit den Pfeiltasten springst du satzweise. Für eine Glasscheibe vor der Kamera gibt es Spiegelschrift.

## Das solltest du wissen

- **Die App ist neu.** Fassung 2.4 lief bisher nur auf einem einzigen Rechner. Noch nicht ausprobiert sind Videos vom Handy und andere PCs. Behalte deshalb deine Originale.
- **Fehler gefunden?** Schreib ihn unter [Issues](https://github.com/herraleco/klangschere/issues). Häng bitte keine privaten Aufnahmen an, dort kann sie jeder herunterladen.
- **Privatsphäre:** Schneiden, Aufnehmen, Teleprompter und Verbessern laufen ohne Internet und ohne KI-Modell. Nur der Zusatz „Stimme klonen“ lädt Dateien herunter, und nur, wenn du ihn einrichtest.
- **Lädt das Fenster nicht?** Dann fehlt vielleicht WebView2 von Microsoft. Es gehört normalerweise zu Windows. Die App zeigt dir sonst, wo du es bekommst.

## Zusatz: Stimme klonen

Eine KI kann einen Text mit deiner Stimme sprechen. Dafür lädst du in der App ein Sprachmodell herunter. Es steckt nicht im Programm und braucht eine Grafikkarte von NVIDIA.

| Modell | Download | Speicher der Grafikkarte | Lizenz |
|---|---|---|---|
| [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2) | etwa 8,5 GB | etwa 8 GB | Apache 2.0 |
| [Qwen3-TTS 0.6B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base) | etwa 6 GB | etwa 4 GB | Apache 2.0 |

Klone nur deine eigene Stimme oder die von jemandem, der ausdrücklich zugestimmt hat. Sag beim Veröffentlichen dazu, dass die Stimme künstlich ist.

## Lizenz

Klangschere, Copyright © 2026 herraleco. Freie Software unter der [GNU General Public License](LICENSE), Version 3 oder jeder späteren.

Du darfst das Programm benutzen, weitergeben und verändern, auch für bezahlte Arbeit. Wenn du es weitergibst, auch verändert, muss es unter derselben Lizenz bleiben und der Quellcode muss dazu erhältlich sein. Es gibt keine Garantie.

Was du mit der Klangschere aufnimmst und schneidest, gehört dir. Die Lizenz betrifft nur das Programm.

In der fertigen Datei stecken auch Teile von anderen, zum Beispiel von Microsoft. Dafür gilt eine [kleine zusätzliche Erlaubnis](LICENSE-AUSNAHME.md). Alle Lizenztexte stehen in [LIZENZEN.txt](LIZENZEN.txt).

---

## Für Leute, die programmieren

Der Rechenteil ist in Python geschrieben, die Oberfläche in einfachem JavaScript ohne Framework. Beide laufen in einem Programm: Das Fenster zeigt die Oberfläche mit WebView2, und `weiche.py` reicht ihre Anfragen direkt an Python-Funktionen weiter. Es gibt keinen Server und keinen offenen Port.

**Selbst bauen** (braucht [uv](https://docs.astral.sh/uv/)):

```powershell
powershell -ExecutionPolicy Bypass -File bauen.ps1
```

Die Exe liegt danach in `dist`. Ohne Bauen startet die App mit `.venv\Scripts\python.exe -X utf8 quelle\start.py`.

**Wo steht was?** Alles liegt in `quelle`:

| Datei | Aufgabe |
|---|---|
| `start.py` | Start der App |
| `fenster.py` | Windows-Fenster, Dateiauswahl |
| `weiche.py` | verbindet Oberfläche und Rechenteil |
| `mithoeren.py` | hört beim Teleprompter mit und findet die Stelle im Text |
| `filter.py` | Filter für die Tonbearbeitung, nur mit numpy |
| `umgebung.py` | Ordner, Einstellungen, Hilfsprogramme |
| `spuren.py` | Mehrspur-Projekte: mischen, aufnehmen, exportieren |
| `werkzeug.py` | Projekte zum Einsprechen: Sätze, Versuche, Pausen |
| `stimmen_*.py`, `tonhoehe.py` | Ton lesen und schreiben, Klang verbessern, Tonhöhe ändern, Sätze zuordnen |
| `bauen.py` | baut Lehrvideos aus Drehbüchern |
| `ki_*.py` | Zusatz „Stimme klonen“ |
| `skripte/` | Hilfsprogramme, vor allem für die Medienfunktionen von Windows |
| `oberflaeche/spuren.js` | Mehrspur-Editor |
| `stimme_wandeln.py`, `oberflaeche/wandler.js` | Stimme verändern, ohne KI |
| `oberflaeche/werkzeug.js`, `klang.js` | Editor zum Einsprechen |
| `oberflaeche/prompter.js` | Teleprompter |
| `oberflaeche/start.js`, `klonen.js` | Startseite, Stimme klonen |

Namen und Kommentare sind deutsch. Einstellungen und Fehlerprotokoll der App liegen in `%LOCALAPPDATA%\Klangschere`, vom USB-Stick aus in „Klangschere-Daten“. Das Logo zeichnet `logo.py`.

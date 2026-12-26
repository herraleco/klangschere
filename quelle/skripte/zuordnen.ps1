# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
# Hört kurze Tonstücke ab und erkennt, welche Wörter des Textes gesprochen werden.
# Eingabe $E: JSON { grxml: Datei, stuecke: [WAV-Dateien] }. Ausgabe $A: JSON mit den erkannten Wörtern je Stück
#   p = Datei, t = Wörter, davon je w = Wort, s = Sicherheit von 0 bis 1, v und b = von und bis in Sekunden (-1 = unbekannt)
# Die Erkennung von Windows darf nur zusammenhängende Wortfolgen des Textes hören (Grammatik aus stimmen_zuordnen.py).
# Deshalb ist sie viel sicherer als beim freien Mitschreiben.
param($E, $A)
Add-Type -AssemblyName System.Speech
$eingabe = Get-Content -Raw -Encoding UTF8 $E | ConvertFrom-Json

$erkennung = New-Object System.Speech.Recognition.SpeechRecognitionEngine([Globalization.CultureInfo]'de-DE')
$erkennung.LoadGrammar((New-Object System.Speech.Recognition.Grammar($eingabe.grxml)))
$erkennung.MaxAlternates = 1
try { $erkennung.UpdateRecognizerSetting('CFGConfidenceRejectionThreshold', 0) } catch {}
$erkennung.EndSilenceTimeout = [TimeSpan]::FromSeconds(1)
$erkennung.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromSeconds(1)
$erkennung.BabbleTimeout = [TimeSpan]::Zero
$erkennung.InitialSilenceTimeout = [TimeSpan]::Zero

$ergebnis = foreach ($stueck in $eingabe.stuecke) {
    $woerter = @()
    try {
        $erkennung.SetInputToWaveFile($stueck)
        for ($i = 0; $i -lt 8; $i++) {
            $gehoert = $erkennung.Recognize()
            if ($null -eq $gehoert) { break }
            foreach ($wort in $gehoert.Words) {
                $von = -1
                $bis = -1
                try {
                    $ton = $gehoert.GetAudioForWordRange($wort, $wort)
                    $von = [Math]::Round($ton.AudioPosition.TotalSeconds, 3)
                    $bis = [Math]::Round(($ton.AudioPosition + $ton.Duration).TotalSeconds, 3)
                } catch {}
                $woerter += [pscustomobject]@{ w = $wort.Text; s = [Math]::Round($wort.Confidence, 3); v = $von; b = $bis }
            }
        }
    } catch {}   # nach dem letzten Wort meldet die Erkennung das Dateiende als Fehler
    [pscustomobject]@{ p = $stueck; t = @($woerter) }
}
[IO.File]::WriteAllText($A, (ConvertTo-Json @($ergebnis) -Depth 5 -Compress), (New-Object Text.UTF8Encoding $false))

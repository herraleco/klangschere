# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
# Setzt aus einem Video die gewünschten Stücke zu einem neuen Video ohne Ton zusammen. Den Ton legt die App danach dazu.
# Die Liste enthält je Zeile ein Stück, Zeiten in Sekunden:
#   C <Anfang im Video> <Länge>    ein Stück aus dem Video
#   S <Länge> 0                    schwarzes Bild
param([string]$Quelle, [string]$Ziel, [string]$Liste)
. "$PSScriptRoot\gemeinsam.ps1"
$null = [Windows.Media.Editing.MediaComposition, Windows.Media.Editing, ContentType = WindowsRuntime]
$null = [Windows.Media.Transcoding.TranscodeFailureReason, Windows.Media.Transcoding, ContentType = WindowsRuntime]

$Clip = [Windows.Media.Editing.MediaClip]
# PowerShell findet Add an der WinRT-Liste nicht selbst, deshalb der Umweg
$hinzufuegen = [System.Collections.Generic.ICollection`1].MakeGenericType($Clip).GetMethod('Add')
$punktzahl = [Globalization.CultureInfo]::InvariantCulture

$datei = OeffneDatei $Quelle
$film = New-Object Windows.Media.Editing.MediaComposition
$original = Warte ($Clip::CreateFromFileAsync($datei)) $Clip
$dauer = $original.OriginalDuration.TotalSeconds

foreach ($zeile in Get-Content $Liste) {
    $art, $erste, $zweite = $zeile.Split(' ')
    $erste = [double]::Parse($erste, $punktzahl)
    $zweite = [double]::Parse($zweite, $punktzahl)
    if ($art -eq 'S') {
        $schwarz = [Windows.UI.Color]::FromArgb(255, 0, 0, 0)
        $stueck = $Clip::CreateFromColor($schwarz, [TimeSpan]::FromSeconds($erste))
    }
    else {
        $stueck = $original.Clone()
        $stueck.TrimTimeFromStart = [TimeSpan]::FromSeconds($erste)
        $stueck.TrimTimeFromEnd = [TimeSpan]::FromSeconds([Math]::Max(0, $dauer - $erste - $zweite))
        $stueck.Volume = 0
    }
    [void]$hinzufuegen.Invoke($film.Clips, @($stueck))
}

# Größe und Bildrate wie im Original, die Datenrate etwas höher, damit nichts sichtbar schlechter wird
$ausgabe = NeueDatei $Ziel
$Profil = [Windows.Media.MediaProperties.MediaEncodingProfile]
$alt = (Warte ($Profil::CreateFromFileAsync($datei)) $Profil).Video
$neu = $Profil::CreateMp4([Windows.Media.MediaProperties.VideoEncodingQuality]::HD1080p)
$neu.Video.Width = $alt.Width
$neu.Video.Height = $alt.Height
if ($alt.FrameRate.Numerator) {
    $neu.Video.FrameRate.Numerator = $alt.FrameRate.Numerator
    $neu.Video.FrameRate.Denominator = $alt.FrameRate.Denominator
}
$neu.Video.Bitrate = [uint32][Math]::Min(60e6, [Math]::Max(1.5 * $alt.Bitrate, 2.7 * $alt.Width * $alt.Height))

$genau = [Windows.Media.Editing.MediaTrimmingPreference]::Precise
$auftrag = $film.RenderToFileAsync($ausgabe, $genau, $neu)
$aufgabe = (AsTask 'IAsyncOperationWithProgress`2').MakeGenericMethod([Windows.Media.Transcoding.TranscodeFailureReason], [double]).Invoke($null, @($auftrag))
$aufgabe.Wait()
if ("$($aufgabe.Result)" -ne 'None') { Write-Output $aufgabe.Result; exit 1 }

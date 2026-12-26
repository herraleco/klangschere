# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
# Gemeinsamer Teil von aac.ps1, wav.ps1 und film.ps1: die Medienfunktionen von Windows (WinRT) laden und auf ihre Ergebnisse warten.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Transcoding.MediaTranscoder, Windows.Media.Transcoding, ContentType = WindowsRuntime]
$null = [Windows.Media.MediaProperties.MediaEncodingProfile, Windows.Media.MediaProperties, ContentType = WindowsRuntime]

# WinRT antwortet mit Aufträgen, die PowerShell nicht direkt abwarten kann. AsTask macht daraus gewöhnliche .NET-Aufgaben.
function AsTask($Art) {
    [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq $Art
    } | Select-Object -First 1
}
$asTask = AsTask 'IAsyncOperation`1'
$asTaskFortschritt = AsTask 'IAsyncActionWithProgress`1'

# Auf ein Ergebnis vom Typ $Typ warten
function Warte($Auftrag, $Typ) {
    $aufgabe = $asTask.MakeGenericMethod($Typ).Invoke($null, @($Auftrag))
    $aufgabe.Wait()
    $aufgabe.Result
}

function OeffneDatei($Pfad) {
    Warte ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Pfad)) ([Windows.Storage.StorageFile])
}

function NeueDatei($Pfad) {
    $ordner = Warte ([Windows.Storage.StorageFolder]::GetFolderFromPathAsync((Split-Path $Pfad))) ([Windows.Storage.StorageFolder])
    $ersetzen = [Windows.Storage.CreationCollisionOption]::ReplaceExisting
    Warte ($ordner.CreateFileAsync((Split-Path $Pfad -Leaf), $ersetzen)) ([Windows.Storage.StorageFile])
}

# Datei mit dem angegebenen Profil in ein anderes Format umwandeln
function Umwandeln($Von, $Nach, $Profil) {
    $quelle = OeffneDatei $Von
    $ziel = NeueDatei $Nach
    $umwandler = New-Object Windows.Media.Transcoding.MediaTranscoder
    $bereit = Warte ($umwandler.PrepareFileTranscodeAsync($quelle, $ziel, $Profil)) ([Windows.Media.Transcoding.PrepareTranscodeResult])
    if (-not $bereit.CanTranscode) { Write-Output $bereit.FailureReason; exit 1 }
    $asTaskFortschritt.MakeGenericMethod([double]).Invoke($null, @($bereit.TranscodeAsync())).Wait()
}

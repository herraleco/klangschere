# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
# Holt den Ton aus einer Datei, die die App nicht selbst lesen kann (M4A, MP4, MOV und andere), und schreibt ihn als WAV.
param([string]$Quelle, [string]$Wav, [int]$Kanaele = 1)
. "$PSScriptRoot\gemeinsam.ps1"

$profil = [Windows.Media.MediaProperties.MediaEncodingProfile]::CreateWav([Windows.Media.MediaProperties.AudioEncodingQuality]::High)
$profil.Audio = [Windows.Media.MediaProperties.AudioEncodingProperties]::CreatePcm(44100, $Kanaele, 16)
Umwandeln (Resolve-Path $Quelle).Path $Wav $profil

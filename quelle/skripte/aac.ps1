# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
# Wandelt eine WAV-Datei in M4A (AAC) um. Das macht Windows selbst, die App braucht dafür kein eigenes Programm.
param([string]$Wav, [string]$M4a, [int]$Kanaele = 1, [int]$Rate = 96000)
. "$PSScriptRoot\gemeinsam.ps1"

$profil = [Windows.Media.MediaProperties.MediaEncodingProfile]::CreateM4a([Windows.Media.MediaProperties.AudioEncodingQuality]::Low)
$profil.Audio = [Windows.Media.MediaProperties.AudioEncodingProperties]::CreateAac(44100, $Kanaele, $Rate)
Umwandeln (Resolve-Path $Wav).Path $M4a $profil

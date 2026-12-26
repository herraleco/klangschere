# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
# Hört beim Teleprompter laufend mit, mit der Spracherkennung, die in Windows steckt. Es geht nichts ins Internet.
# Der Ton kommt in Stücken über die Standardeingabe (16 kHz, 16 Bit, ein Kanal). Zurück geht je Erkennung eine Zeile JSON:
#   { "w": [[Wort, Sicherheit von 0 bis 1], ...] }
# Im Ordner liegen die Abschnitte des Textes als 0.grxml, 1.grxml und so weiter (siehe mithoeren.py).
param([string]$Ordner)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
Add-Type -ReferencedAssemblies System.Speech -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Speech.AudioFormat;
using System.Speech.Recognition;
using System.Text;
using System.Threading;

// Die Erkennung will im Ton springen können. Das geht bei laufendem Ton nicht, deshalb tut dieser Strom nur so.
public class Tonstrom : Stream {
    readonly BinaryReader quelle = new BinaryReader(Console.OpenStandardInput());
    readonly Action<int, int> fenster;
    int rest = 0;
    public Tonstrom(Action<int, int> fenster) { this.fenster = fenster; }

    // Vor jedem Tonstück steht seine Länge in Byte. Eine negative Zahl ist ein Befehl: Es folgen der erste und der letzte Abschnitt des Textes, auf den gehört wird.
    public override int Read(byte[] ziel, int ab, int anzahl) {
        int da = 0;
        try {
            while (da < anzahl) {
                if (rest == 0) {
                    int n = quelle.ReadInt32();
                    if (n < 0) {
                        int a = quelle.ReadInt32();
                        fenster(a, quelle.ReadInt32());
                    }
                    else rest = n;
                    continue;
                }
                int g = quelle.Read(ziel, ab + da, Math.Min(rest, anzahl - da));
                if (g == 0) break;
                da += g;
                rest -= g;
            }
        }
        catch (EndOfStreamException) { }
        return da;
    }
    public override bool CanRead { get { return true; } }
    public override bool CanSeek { get { return false; } }
    public override bool CanWrite { get { return false; } }
    public override long Length { get { return -1; } }
    public override long Position { get { return 0; } set { } }
    public override long Seek(long o, SeekOrigin w) { return 0; }
    public override void SetLength(long n) { }
    public override void Write(byte[] b, int o, int n) { }
    public override void Flush() { }
}

public static class Mithoeren {
    static readonly StreamWriter aus = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush = true };

    static void Melde(RecognitionResult r) {
        var t = new StringBuilder("{\"w\":[");
        for (int i = 0; i < r.Words.Count; i++) {
            var w = r.Words[i];
            t.Append((i > 0 ? "," : "") + "[\"" + w.Text.Replace("\\", "").Replace("\"", "") + "\"," + w.Confidence.ToString("0.00", CultureInfo.InvariantCulture) + "]");
        }
        lock (aus) aus.WriteLine(t.Append("]}").ToString());
    }

    // Nur die Abschnitte a bis b des Textes einschalten. Je weniger Wörter infrage kommen, desto sicherer ist die Erkennung.
    static void Schalte(SpeechRecognitionEngine e, Dictionary<int, Grammar> da, string ordner, int a, int b) {
        for (int i = a; i <= b; i++) {
            if (da.ContainsKey(i)) continue;
            string f = Path.Combine(ordner, i + ".grxml");
            if (!File.Exists(f)) continue;
            da[i] = new Grammar(f);
            e.LoadGrammar(da[i]);
        }
        foreach (var g in da) g.Value.Enabled = g.Key >= a && g.Key <= b;
    }

    public static void Los(string ordner) {
        var da = new Dictionary<int, Grammar>();
        var ende = new ManualResetEvent(false);
        using (var e = new SpeechRecognitionEngine(new CultureInfo("de-DE"))) {
            Schalte(e, da, ordner, 0, 1);
            e.RecognizerUpdateReached += (s, x) => { var w = (int[])x.UserToken; Schalte(e, da, ordner, w[0], w[1]); };
            e.MaxAlternates = 1;
            try { e.UpdateRecognizerSetting("CFGConfidenceRejectionThreshold", 0); } catch { }
            e.InitialSilenceTimeout = TimeSpan.Zero;
            e.BabbleTimeout = TimeSpan.Zero;
            e.EndSilenceTimeout = TimeSpan.FromSeconds(0.3);
            e.EndSilenceTimeoutAmbiguous = TimeSpan.FromSeconds(0.3);
            e.SpeechHypothesized += (s, x) => Melde(x.Result);
            e.SpeechRecognized += (s, x) => Melde(x.Result);
            e.RecognizeCompleted += (s, x) => ende.Set();
            e.SetInputToAudioStream(new Tonstrom((a, b) => e.RequestRecognizerUpdate(new[] { a, b })), new SpeechAudioFormatInfo(16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono));
            e.RecognizeAsync(RecognizeMode.Multiple);
            lock (aus) aus.WriteLine("{\"bereit\":true}");
            ende.WaitOne();
        }
    }
}
'@
[Mithoeren]::Los($Ordner)

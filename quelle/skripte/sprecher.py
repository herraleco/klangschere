# Klangschere, Copyright © 2026 herraleco
# SPDX-License-Identifier: GPL-3.0-or-later
"""Läuft als eigenes Programm in der Umgebung des Sprachmodells, nicht in der App. Bekommt Aufträge als JSON-Zeilen über die Standardeingabe und antwortet genauso (kein Port, kein Netz).
Aufruf: python sprecher.py <Art> <Modellordner> [cpu]"""

import json, os, queue, sys, threading, traceback

sys.path[:] = [
    p for p in sys.path if os.path.abspath(p or '.') != os.path.dirname(os.path.abspath(__file__))
]  # nichts aus dem Ordner der App laden
aus = os.fdopen(os.dup(1), 'w', encoding='utf8')
os.dup2(2, 1)
ein = os.fdopen(os.dup(0), 'r', encoding='utf8')
os.dup2(
    os.open(os.devnull, os.O_RDONLY), 0
)  # Während ein Faden auf Eingaben wartet, würden sonst andere Bibliotheken beim Laden hängen. Die Modelle schreiben selbst Meldungen, die sollen nicht dazwischenfunken


def sag(**k):
    """Eine Antwort an die App schicken"""
    aus.write(json.dumps(k, ensure_ascii=False) + '\n')
    aus.flush()


class VoxCPM2:
    def __init__(self, ordner, geraet):
        from voxcpm import VoxCPM

        self.m = VoxCPM.from_pretrained(
            ordner,
            load_denoiser=False,
            optimize=False,
            local_files_only=True,
            device='cpu' if geraet == 'cpu' else None,
        )
        self.hz = self.m.tts_model.sample_rate

    def sprich(self, text, stimme=None, vor=None, vortext='', stil='', cfg=2.0, stufen=10, **_):
        k = dict(text=f'({stil}){text}' if stil else text, cfg_value=cfg, inference_timesteps=stufen)
        if vor:
            k.update(prompt_wav_path=vor, prompt_text=vortext)
        if stimme:
            k.update(reference_wav_path=stimme)
        return self.m.generate(**k), self.hz


class Qwen3TTS:
    def __init__(self, ordner, geraet):
        import torch
        from qwen_tts import Qwen3TTSModel

        self.m = Qwen3TTSModel.from_pretrained(
            ordner,
            device_map='cpu' if geraet == 'cpu' else 'cuda:0',
            dtype=torch.float32 if geraet == 'cpu' else torch.bfloat16,
        )

    def sprich(self, text, stimme=None, vor=None, vortext='', **_):
        w, hz = self.m.generate_voice_clone(text=text, language='German', ref_audio=vor or stimme, ref_text=vortext)
        return w[0], hz


Q = queue.Queue()


def lies():
    """Aufträge der App annehmen"""
    for z in ein:
        Q.put(json.loads(z))
    os._exit(0)  # die App ist zu


threading.Thread(target=lies, daemon=True).start()
try:
    import torch

    g = sys.argv[3] if len(sys.argv) > 3 else 'cuda' if torch.cuda.is_available() else 'cpu'
    m = {'voxcpm2': VoxCPM2, 'qwen3tts': Qwen3TTS}[sys.argv[1]](sys.argv[2], g)
    sag(bereit=True, geraet=g)
except BaseException as e:
    traceback.print_exc()
    sag(fehler=f'{type(e).__name__}: {e}'[:400])
    os._exit(1)
import numpy as np, soundfile as sf

while True:
    d = Q.get()
    try:
        torch.manual_seed(d['seed'])
        torch.cuda.manual_seed_all(d['seed'])
        a, hz = m.sprich(**{k: v for k, v in d.items() if k not in ('ziel', 'seed')})
        a = a.detach().float().cpu().numpy() if hasattr(a, 'detach') else np.asarray(a, np.float32)
        sf.write(d['ziel'], a.reshape(-1), hz, subtype='FLOAT')
        sag(fertig=True)
    except Exception as e:
        traceback.print_exc()
        torch.cuda.empty_cache()
        sag(fehler=f'{type(e).__name__}: {e}'[:400])

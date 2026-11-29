"""Standalone voice A/B test (no Django).

Usage: python scripts/voice_ab_test.py path\\to\\my_voice.wav
A = default voice (no reference), B = cloned from your reference.
"""

import sys
import time
from pathlib import Path

import librosa
import numpy as np
import torchaudio as ta
from chatterbox.mtl_tts import ChatterboxMultilingualTTS

TEXT = "Hello, this is a short test of my voice."
OUT = Path.home() / "Desktop" / "voice_ab_test"  # outside the repo on purpose


def similarity(model, ref_path, wav_path):
    """Cosine similarity of the model's own speaker embeddings (a rough guide, not proof)."""
    try:
        a = librosa.load(str(ref_path), sr=16000)[0]
        b = librosa.load(str(wav_path), sr=16000)[0]
        ea = np.asarray(model.ve.embeds_from_wavs([a], sample_rate=16000)).mean(axis=0)
        eb = np.asarray(model.ve.embeds_from_wavs([b], sample_rate=16000)).mean(axis=0)
        return round(float(np.dot(ea, eb) / (np.linalg.norm(ea) * np.linalg.norm(eb))), 3)
    except Exception as exc:
        return f"n/a ({type(exc).__name__})"


def main():
    if len(sys.argv) < 2 or not Path(sys.argv[1]).exists():
        print("Usage: python scripts/voice_ab_test.py path\\to\\my_voice.wav")
        return 1
    ref = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)

    start = time.time()
    model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    print(f"Model loaded in {time.time() - start:.0f}s")

    # A must run FIRST: after a reference is used, the model remembers that voice.
    start = time.time()
    wav_a = model.generate(TEXT, language_id="en")
    path_a = OUT / "A_default_voice.wav"
    ta.save(str(path_a), wav_a, model.sr)
    print(f"A done in {time.time() - start:.0f}s")

    start = time.time()
    wav_b = model.generate(TEXT, language_id="en", audio_prompt_path=str(ref))
    path_b = OUT / "B_with_my_reference.wav"
    ta.save(str(path_b), wav_b, model.sr)
    print(f"B done in {time.time() - start:.0f}s")

    print("Similarity to your reference (higher = closer):")
    print("  A default voice :", similarity(model, ref, path_a))
    print("  B cloned voice  :", similarity(model, ref, path_b))
    print("Listen to the two files in:", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
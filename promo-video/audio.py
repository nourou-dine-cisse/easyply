"""
Synthesize a calm, studio-editorial 120 BPM soundtrack + frame-locked UI micro-SFX
for the 38.0s EasyPly SaaS product presentation (48 kHz stereo WAV).
Pure deterministic numpy/scipy with zero external audio dependencies.
"""
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter

SR = 48000
DURATION = 38.0
N = int(SR * DURATION)
BPM = 120.0
BEAT = 60.0 / BPM  # 0.5s


def lowpass(sig: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    b, a = butter(order, cutoff / (SR * 0.5), btype="low")
    return lfilter(b, a, sig)


def add_stereo(mix: np.ndarray, sig: np.ndarray, start_s: float, gain: float = 1.0, pan: float = 0.0) -> None:
    i0 = int(round(start_s * SR))
    if i0 >= N:
        return
    n = min(len(sig), N - i0)
    if n <= 0:
        return
    left = gain * np.sqrt(0.5 * (1.0 - pan))
    right = gain * np.sqrt(0.5 * (1.0 + pan))
    mix[i0 : i0 + n, 0] += sig[:n] * left
    mix[i0 : i0 + n, 1] += sig[:n] * right


def rhodes_chord(freqs: list[float], dur_s: float) -> np.ndarray:
    t = np.arange(int(dur_s * SR)) / SR
    out = np.zeros_like(t)
    for idx, f in enumerate(freqs):
        tine = np.sin(2 * np.pi * f * 3.0 * t) * np.exp(-t * 9.0) * 0.25
        note = np.sin(2 * np.pi * f * t + tine) * np.exp(-t * 1.15)
        note += 0.22 * np.sin(2 * np.pi * f * 2.0 * t) * np.exp(-t * 2.2)
        out += note * (1.0 - 0.06 * idx)
    attack = np.minimum(1.0, t / 0.018)
    release = np.minimum(1.0, (dur_s - t) / 0.08)
    return lowpass(out * attack * release, 3600.0) / max(len(freqs), 1)


def soft_kick() -> np.ndarray:
    t = np.arange(int(0.18 * SR)) / SR
    freq = 46.0 + 110.0 * np.exp(-t * 38.0)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = np.exp(-t * 19.0) * np.minimum(1.0, t / 0.003)
    return lowpass(np.sin(phase) * env, 260.0)


def soft_shaker(rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(0.055 * SR)) / SR
    noise = rng.standard_normal(len(t))
    b, a = butter(2, [4800.0 / (SR * 0.5), 11000.0 / (SR * 0.5)], btype="band")
    env = np.exp(-t * 75.0) * np.minimum(1.0, t / 0.004)
    return lfilter(b, a, noise) * env


def ui_click() -> np.ndarray:
    t = np.arange(int(0.045 * SR)) / SR
    sig = np.sin(2 * np.pi * 1150.0 * t) * np.exp(-t * 140.0)
    sig += 0.5 * np.sin(2 * np.pi * 2300.0 * t) * np.exp(-t * 220.0)
    return sig


def ui_pop(f0: float = 520.0, f1: float = 880.0) -> np.ndarray:
    t = np.arange(int(0.11 * SR)) / SR
    freq = f0 + (f1 - f0) * (1.0 - np.exp(-t * 26.0))
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = np.exp(-t * 28.0) * np.minimum(1.0, t / 0.005)
    return np.sin(phase) * env


def soft_whoosh(dur_s: float, rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(dur_s * SR)) / SR
    noise = rng.standard_normal(len(t))
    env = np.sin(np.pi * t / dur_s) ** 2
    return lowpass(noise, 1400.0) * env


def main() -> None:
    rng = np.random.default_rng(42)
    mix = np.zeros((N, 2), dtype=np.float64)

    # Warm D-major / B-minor studio chord progression (Dmaj9 -> Bm9 -> Gmaj7 -> A)
    chords = [
        [293.66, 369.99, 440.00, 554.37, 659.25],  # Dmaj9
        [246.94, 293.66, 369.99, 440.00, 554.37],  # Bm9
        [196.00, 293.66, 369.99, 493.88],          # Gmaj7
        [220.00, 277.18, 329.63, 440.00],          # A
    ]
    basses = [146.83, 123.47, 98.00, 110.00]

    # Scene 1 (0.0s - 3.5s): tension pad + rising swell into beat 7 drop
    pad_t = np.arange(int(3.6 * SR)) / SR
    pad = (
        0.5 * np.sin(2 * np.pi * 146.83 * pad_t)
        + 0.35 * np.sin(2 * np.pi * 220.00 * pad_t)
        + 0.25 * np.sin(2 * np.pi * 329.63 * pad_t)
    ) * np.minimum(1.0, pad_t / 0.6) * np.exp(-np.maximum(0.0, pad_t - 3.1) * 5.0)
    add_stereo(mix, lowpass(pad, 900.0), 0.0, gain=0.18)

    for hit_t in (0.08, 0.88, 1.68):
        add_stereo(mix, ui_pop(220.0, 140.0), hit_t, gain=0.22)

    add_stereo(mix, soft_whoosh(0.95, rng), 2.6, gain=0.22)

    # Main groove from 3.5s to 34.5s (15.5 chord bars)
    kick = soft_kick()
    t_chord = 3.5
    idx = 0
    while t_chord < 34.4:
        c = chords[idx % len(chords)]
        dur = min(2.0, 34.55 - t_chord)
        add_stereo(mix, rhodes_chord(c, dur), t_chord, gain=0.33, pan=-0.12 if idx % 2 == 0 else 0.12)
        bt = np.arange(int(dur * SR)) / SR
        bass = np.sin(2 * np.pi * basses[idx % len(basses)] * bt) * np.exp(-bt * 1.4) * np.minimum(1.0, bt / 0.02)
        add_stereo(mix, lowpass(bass, 220.0), t_chord, gain=0.23)
        t_chord += 2.0
        idx += 1

    # Beat-locked soft percussion (kick on beats, gentle shaker on offbeats)
    t_beat = 3.5
    step = 0
    while t_beat < 34.4:
        if step % 2 == 0:
            add_stereo(mix, kick, t_beat, gain=0.36)
        else:
            add_stereo(mix, soft_shaker(rng), t_beat, gain=0.085, pan=0.22 if (step % 4 == 1) else -0.22)
        add_stereo(mix, soft_shaker(rng), t_beat + 0.25, gain=0.045, pan=-0.18)
        t_beat += BEAT
        step += 1

    # Frame-exact UI micro-SFX synced to animation beats across all 8 scenes
    # Scene 2 (3.5s -> 8.5s): Offer capture
    add_stereo(mix, ui_click(), 5.10, gain=0.34)                # Click "Extract with AI"
    add_stereo(mix, ui_pop(480.0, 740.0), 5.95, gain=0.26)      # AI offer summary reveal

    # Scene 3 (8.5s -> 13.5s): CV upload & profile auto-fill
    add_stereo(mix, soft_whoosh(0.4, rng), 8.55, gain=0.13)     # Scene transition
    add_stereo(mix, ui_click(), 9.92, gain=0.34)                # Click "Extract profile with AI"
    add_stereo(mix, ui_pop(500.0, 780.0), 10.75, gain=0.26)     # Structured profile reveal

    # Scene 4 (13.5s -> 19.5s): CV Maker & A4 job adaptation + 3 template switches
    add_stereo(mix, soft_whoosh(0.4, rng), 13.55, gain=0.13)    # Scene transition
    add_stereo(mix, ui_click(), 14.92, gain=0.34)               # Click "Tailor CV with AI"
    add_stereo(mix, ui_pop(520.0, 840.0), 15.05, gain=0.26)     # A4 CV tailored pulse
    add_stereo(mix, ui_click(), 16.62, gain=0.30)               # Switch to Editorial Executive
    add_stereo(mix, ui_pop(580.0, 860.0), 16.70, gain=0.20)     # Template morph pop
    add_stereo(mix, ui_click(), 17.92, gain=0.30)               # Switch to Modern Two-Column
    add_stereo(mix, ui_pop(620.0, 920.0), 18.00, gain=0.22)     # Template morph pop

    # Scene 5 (19.5s -> 25.0s): ATS CV Match + Cover Letter Studio
    add_stereo(mix, soft_whoosh(0.45, rng), 19.55, gain=0.14)   # Drawer slides in
    add_stereo(mix, ui_click(), 20.62, gain=0.34)               # Click "Draft with AI"

    # Scene 6 (25.0s -> 30.5s): Pipeline drag & drop
    add_stereo(mix, soft_whoosh(0.7, rng), 26.68, gain=0.16)    # Drag card across board
    add_stereo(mix, ui_pop(540.0, 880.0), 27.80, gain=0.30)     # Drop into Interview + toast

    # Scene 7 (30.5s -> 34.5s): Light -> Dark sweep
    add_stereo(mix, soft_whoosh(1.2, rng), 31.50, gain=0.18)    # Daylight to dark wipe

    # Scene 8 (34.5s -> 38.0s): Warm resolving Dmaj9 final chord + chime
    add_stereo(mix, rhodes_chord(chords[0], 3.5), 34.5, gain=0.40)
    add_stereo(mix, ui_pop(587.33, 880.0), 34.55, gain=0.20, pan=0.15)

    # Gentle fade-out on final 0.5s & soft limiter
    fade_n = int(0.5 * SR)
    mix[-fade_n:, :] *= np.linspace(1.0, 0.0, fade_n)[:, None]
    peak = np.max(np.abs(mix))
    if peak > 0:
        mix = np.tanh((mix / peak) * 1.15) * 0.86

    out_dir = Path(__file__).resolve().parent / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_wav = out_dir / "raw_mix.wav"
    wavfile.write(out_wav, SR, (mix * 32767.0).astype(np.int16))
    print(f"Wrote {out_wav} ({DURATION}s, {SR}Hz stereo)")


if __name__ == "__main__":
    main()

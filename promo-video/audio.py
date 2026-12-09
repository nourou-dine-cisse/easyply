"""
Synthesize BOTH audio masters for the 52.0s EasyPly SaaS product presentation (48 kHz stereo WAV):
  1. out/mix_music_only.wav : Calm 120 BPM Rhodes studio soundtrack + frame-locked UI micro-SFX (no voice)
  2. out/mix_voiced.wav     : Soft English neural voiceover (en-US-AvaMultilingualNeural) layered over
                              smoothly sidechain-ducked background music + gentle UI micro-SFX
"""
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter

SR = 48000
DURATION = 52.0
N = int(SR * DURATION)
BPM = 120.0
BEAT = 60.0 / BPM  # 0.5s

VO_CLIPS: list[tuple[str, float]] = [
    ("s1_hook.wav", 0.15),
    ("s2_discover.wav", 4.80),
    ("s3_capture.wav", 11.80),
    ("s4_profile.wav", 16.75),
    ("s5_cvmaker.wav", 23.35),
    ("s6_ats_pitch.wav", 30.35),
    ("s7_pipeline.wav", 36.85),
    ("s8_theme.wav", 42.35),
    ("s9_outro.wav", 47.85),
]


def lowpass(sig: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    b, a = butter(order, cutoff / (SR * 0.5), btype="low")
    return lfilter(b, a, sig)


def highpass(sig: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    b, a = butter(order, cutoff / (SR * 0.5), btype="high")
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
        tine = np.sin(2 * np.pi * f * 3.0 * t) * np.exp(-t * 9.0) * 0.24
        note = np.sin(2 * np.pi * f * t + tine) * np.exp(-t * 1.15)
        note += 0.22 * np.sin(2 * np.pi * f * 2.0 * t) * np.exp(-t * 2.2)
        out += note * (1.0 - 0.06 * idx)
    attack = np.minimum(1.0, t / 0.02)
    release = np.minimum(1.0, (dur_s - t) / 0.08)
    return lowpass(out * attack * release, 3500.0) / max(len(freqs), 1)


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


def build_music_and_sfx() -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(42)
    music = np.zeros((N, 2), dtype=np.float64)
    sfx = np.zeros((N, 2), dtype=np.float64)

    chords = [
        [293.66, 369.99, 440.00, 554.37, 659.25],  # Dmaj9
        [246.94, 293.66, 369.99, 440.00, 554.37],  # Bm9
        [196.00, 293.66, 369.99, 493.88],          # Gmaj7
        [220.00, 277.18, 329.63, 440.00],          # A
    ]
    basses = [146.83, 123.47, 98.00, 110.00]

    # Scene 1 (0.0s -> 4.5s): warm tension pad + gentle swell
    pad_t = np.arange(int(4.6 * SR)) / SR
    pad = (
        0.5 * np.sin(2 * np.pi * 146.83 * pad_t)
        + 0.35 * np.sin(2 * np.pi * 220.00 * pad_t)
        + 0.25 * np.sin(2 * np.pi * 329.63 * pad_t)
    ) * np.minimum(1.0, pad_t / 0.6) * np.exp(-np.maximum(0.0, pad_t - 4.0) * 4.5)
    add_stereo(music, lowpass(pad, 900.0), 0.0, gain=0.18)

    for hit_t in (0.08, 1.10, 2.15):
        add_stereo(sfx, ui_pop(220.0, 140.0), hit_t, gain=0.20)
    add_stereo(sfx, soft_whoosh(0.85, rng), 3.65, gain=0.20)

    # Main studio groove from 4.5s to 47.5s
    kick = soft_kick()
    t_chord = 4.5
    idx = 0
    while t_chord < 47.4:
        c = chords[idx % len(chords)]
        dur = min(2.0, 47.55 - t_chord)
        add_stereo(music, rhodes_chord(c, dur), t_chord, gain=0.33, pan=-0.12 if idx % 2 == 0 else 0.12)
        bt = np.arange(int(dur * SR)) / SR
        bass = np.sin(2 * np.pi * basses[idx % len(basses)] * bt) * np.exp(-bt * 1.4) * np.minimum(1.0, bt / 0.02)
        add_stereo(music, lowpass(bass, 220.0), t_chord, gain=0.23)
        t_chord += 2.0
        idx += 1

    # Beat-locked soft percussion (kick + gentle shaker)
    t_beat = 4.5
    step = 0
    while t_beat < 47.4:
        if step % 2 == 0:
            add_stereo(music, kick, t_beat, gain=0.35)
        else:
            add_stereo(music, soft_shaker(rng), t_beat, gain=0.08, pan=0.22 if (step % 4 == 1) else -0.22)
        add_stereo(music, soft_shaker(rng), t_beat + 0.25, gain=0.04, pan=-0.18)
        t_beat += BEAT
        step += 1

    # Frame-locked UI micro-SFX across all 9 scenes
    # Scene 2 (4.5s -> 11.5s): Discover live offers + score toggle + 1-tap save
    add_stereo(sfx, ui_pop(520.0, 740.0), 6.75, gain=0.18)     # Score toggle demo
    add_stereo(sfx, ui_click(), 9.15, gain=0.32)               # Click "+ Add to pipeline"
    add_stereo(sfx, ui_pop(540.0, 880.0), 9.25, gain=0.26)     # Saved badge pop

    # Scene 3 (11.5s -> 16.5s): Quick Offer Capture
    add_stereo(sfx, soft_whoosh(0.4, rng), 11.55, gain=0.13)
    add_stereo(sfx, ui_click(), 13.10, gain=0.32)
    add_stereo(sfx, ui_pop(480.0, 740.0), 13.95, gain=0.24)

    # Scene 4 (16.5s -> 23.0s): Multi-Uni Profile & CV Auto-Fill
    add_stereo(sfx, soft_whoosh(0.4, rng), 16.55, gain=0.13)
    add_stereo(sfx, ui_click(), 17.92, gain=0.32)
    add_stereo(sfx, ui_pop(500.0, 780.0), 18.75, gain=0.24)

    # Scene 5 (23.0s -> 30.0s): 4-Template A4 CV Studio (Classic -> Editorial -> Modern -> Dense LaTeX)
    add_stereo(sfx, soft_whoosh(0.4, rng), 23.05, gain=0.13)
    add_stereo(sfx, ui_click(), 24.42, gain=0.32)
    add_stereo(sfx, ui_pop(520.0, 820.0), 24.52, gain=0.24)
    add_stereo(sfx, ui_click(), 25.72, gain=0.26)
    add_stereo(sfx, ui_pop(560.0, 840.0), 25.80, gain=0.18)
    add_stereo(sfx, ui_click(), 26.92, gain=0.26)
    add_stereo(sfx, ui_pop(600.0, 880.0), 27.00, gain=0.18)
    add_stereo(sfx, ui_click(), 28.12, gain=0.28)
    add_stereo(sfx, ui_pop(640.0, 960.0), 28.20, gain=0.22)

    # Scene 6 (30.0s -> 36.5s): ATS Match + Cover Letters + Direct Pitch
    add_stereo(sfx, soft_whoosh(0.45, rng), 30.05, gain=0.14)
    add_stereo(sfx, ui_click(), 31.12, gain=0.32)

    # Scene 7 (36.5s -> 42.0s): Pipeline drag & drop
    add_stereo(sfx, soft_whoosh(0.7, rng), 38.18, gain=0.16)
    add_stereo(sfx, ui_pop(540.0, 880.0), 39.30, gain=0.28)

    # Scene 8 (42.0s -> 47.5s): Light -> Obsidian Dark sweep
    add_stereo(sfx, soft_whoosh(1.3, rng), 43.15, gain=0.18)

    # Scene 9 (47.5s -> 52.0s): Warm resolving Dmaj9 final chord + chime
    add_stereo(music, rhodes_chord(chords[0], 4.5), 47.5, gain=0.40)
    add_stereo(sfx, ui_pop(587.33, 880.0), 47.55, gain=0.18, pan=0.15)

    return music, sfx


def master_and_write(mix: np.ndarray, out_path: Path) -> None:
    fade_n = int(0.6 * SR)
    mix = mix.copy()
    mix[-fade_n:, :] *= np.linspace(1.0, 0.0, fade_n)[:, None]
    peak = np.max(np.abs(mix))
    if peak > 0:
        mix = np.tanh((mix / peak) * 1.12) * 0.88
    wavfile.write(out_path, SR, (mix * 32767.0).astype(np.int16))
    print(f"Wrote {out_path} ({DURATION}s, {SR}Hz stereo)")


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    vo_dir = out_dir / "vo"

    music, sfx = build_music_and_sfx()

    # 1) Pure music + UI SFX master (NO VOICE)
    master_and_write(music + sfx, out_dir / "mix_music_only.wav")

    # 2) Voiced master: soft English voiceover + smooth sidechain-ducked music
    voice_track = np.zeros(N, dtype=np.float64)
    duck_mask = np.zeros(N, dtype=np.float64)

    for fname, start_s in VO_CLIPS:
        p = vo_dir / fname
        if not p.exists():
            raise FileNotFoundError(f"Missing voiceover clip: {p}")
        sr_clip, raw = wavfile.read(p)
        if sr_clip != SR:
            raise ValueError(f"Expected {SR}Hz WAV for {p}, got {sr_clip}Hz")
        sig = raw.astype(np.float64)
        if sig.ndim > 1:
            sig = sig.mean(axis=1)
        sig /= 32768.0
        # Gentle warm broadcast polish: remove sub-85Hz rumble, tame harshness above 9.5kHz
        sig = lowpass(highpass(sig, 85.0, order=2), 9500.0, order=2)
        rms = np.sqrt(np.mean(sig ** 2)) + 1e-9
        sig = sig * (0.145 / rms)  # consistent, gentle, intimate speaking loudness
        # Smooth 15ms micro-fades on clip edges
        f_edge = min(int(0.015 * SR), len(sig) // 4)
        if f_edge > 0:
            sig[:f_edge] *= np.linspace(0.0, 1.0, f_edge)
            sig[-f_edge:] *= np.linspace(1.0, 0.0, f_edge)

        i0 = int(round(start_s * SR))
        n = min(len(sig), N - i0)
        if n > 0:
            voice_track[i0 : i0 + n] += sig[:n]
            # Mark ducking window with 0.25s soft lead-in and 0.35s soft release
            d0 = max(0, i0 - int(0.25 * SR))
            d1 = min(N, i0 + n + int(0.35 * SR))
            duck_mask[d0:d1] = 1.0

    # Smooth the sidechain ducking envelope (music gently dips to 0.24 while voice speaks, swells back to 0.62 in pauses)
    smooth_env = lowpass(duck_mask, 2.2, order=2)
    smooth_env = np.clip(smooth_env, 0.0, 1.0)
    music_gain = 0.64 - 0.40 * smooth_env  # 0.64 between lines -> 0.24 under voice
    sfx_gain = 0.75 - 0.35 * smooth_env    # keep clicks subtle under voice

    voiced_mix = music * music_gain[:, None] + sfx * sfx_gain[:, None]
    voiced_mix[:, 0] += voice_track * 0.92
    voiced_mix[:, 1] += voice_track * 0.92
    master_and_write(voiced_mix, out_dir / "mix_voiced.wav")


if __name__ == "__main__":
    main()

import argparse
import json
from pathlib import Path

import librosa
import numpy as np


def analyze_song(audio_path: Path, min_gap: float = 1.2, start_sec: float = 0.0, duration_sec: float | None = None):
    y, sr = librosa.load(str(audio_path), sr=22050, offset=start_sec, duration=duration_sec, mono=True)
    total_dur = float(librosa.get_duration(y=y, sr=sr))

    # Beat tracking
    onset_env = librosa.onset.onset_strength(y=y, sr=sr)
    tempo, beat_frames = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr, trim=False)
    bpm = float(np.atleast_1d(tempo)[0])
    beat_times = librosa.frames_to_time(beat_frames, sr=sr) + start_sec

    # Normalized RMS energy curve for detecting verse vs chorus/drop
    rms = librosa.feature.rms(y=y)[0]
    rms_norm = rms / (np.max(rms) + 1e-8)
    rms_times = librosa.frames_to_time(np.arange(len(rms)), sr=sr) + start_sec

    # Onset strength at each beat
    beat_strengths = onset_env[np.clip(beat_frames, 0, len(onset_env) - 1)]
    max_str = float(np.max(beat_strengths)) if len(beat_strengths) else 1.0

    # Select clean cut points respecting min_gap while prioritizing strong beats
    strong_cuts = []
    last_t = start_sec - min_gap
    for idx, (t, s) in enumerate(zip(beat_times, beat_strengths)):
        t_val = float(t)
        if t_val - last_t >= min_gap:
            e_idx = int(np.argmin(np.abs(rms_times - t_val)))
            energy = float(rms_norm[e_idx])
            strong_cuts.append(
                {
                    "index": len(strong_cuts),
                    "time": round(t_val, 3),
                    "beat_strength": round(float(s) / (max_str + 1e-8), 3),
                    "energy": round(energy, 3),
                    "suggested_pacing": "fast_chorus" if energy >= 0.65 else ("medium" if energy >= 0.35 else "slow_intro_verse"),
                }
            )
            last_t = t_val

    # High-energy sections (e.g. chorus/drop windows where RMS >= 0.65 for >= 3s)
    high_sections = []
    in_sec = False
    sec_start = 0.0
    for t, e in zip(rms_times, rms_norm):
        if e >= 0.65 and not in_sec:
            in_sec = True
            sec_start = float(t)
        elif e < 0.55 and in_sec:
            in_sec = False
            if float(t) - sec_start >= 3.0:
                high_sections.append({"start": round(sec_start, 2), "end": round(float(t), 2)})
    if in_sec and (start_sec + total_dur) - sec_start >= 3.0:
        high_sections.append({"start": round(sec_start, 2), "end": round(start_sec + total_dur, 2)})

    return {
        "audio_file": str(audio_path),
        "duration_sec": round(total_dur, 3),
        "bpm": round(bpm, 2),
        "total_beats": len(beat_times),
        "min_gap_sec": min_gap,
        "beats": [round(float(t), 3) for t in beat_times],
        "strong_cuts": strong_cuts,
        "high_energy_sections": high_sections,
    }


def main():
    parser = argparse.ArgumentParser(description="Analyze song BPM, beats, and high-energy cut points for travel video beat-sync editing.")
    parser.add_argument("audio", type=Path, help="Path to audio file (.mp3, .wav, .m4a, etc.)")
    parser.add_argument("--out", type=Path, default=Path("beats.json"), help="Output JSON path")
    parser.add_argument("--min-gap", type=float, default=1.2, help="Minimum seconds between suggested cut points")
    parser.add_argument("--start", type=float, default=0.0, help="Start offset in seconds")
    parser.add_argument("--duration", type=float, default=None, help="Optional duration limit in seconds")
    args = parser.parse_args()

    result = analyze_song(args.audio, min_gap=args.min_gap, start_sec=args.start, duration_sec=args.duration)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Analyzed: {args.audio.name} | BPM={result['bpm']} | Dur={result['duration_sec']}s | Cuts={len(result['strong_cuts'])} | HighEnergy={len(result['high_energy_sections'])}")
    print(f"Saved -> {args.out}")


if __name__ == "__main__":
    main()

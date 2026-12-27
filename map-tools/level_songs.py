"""level_songs.py -- get finished songs ready to be a map's background music.

    python level_songs.py song_a.wav song_b.wav       writes songs/song_a.wav, songs/song_b.wav
    python level_songs.py *.wav --out ready --lufs -18

For each song it:
  - sets the loudness to -16 LUFS, so one song does not jump out over the next
  - keeps the loudest peak at or under -1.5 dBFS, so nothing clips
  - fades the last 1.5 seconds to silence
  - writes 16-bit stereo WAV at the song's own sample rate

WHOLE SONGS, NEVER LOOPS. The game plays a file to its end, then starts it again using the
FadeInTime in music_presets.xml. A seamless loop is loud at its last sample, so in game it is
heard as an abrupt stop and a fade back in (heard in game, 2026-12-12). A song that begins and
ends in silence restarts cleanly.

The source files are never changed. Needs: pip install numpy soundfile pyloudnorm
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def slug(path: Path) -> str:
    """The name the game will use: small letters, digits and underscores."""
    return re.sub(r"[^a-z0-9]+", "_", path.stem.lower()).strip("_")


def level(src: Path, out: Path, lufs=-16.0, peak=-1.5, fade=1.5) -> dict:
    import numpy as np
    import pyloudnorm
    import soundfile as sf

    y, rate = sf.read(src, always_2d=True)
    if y.shape[1] == 1:
        y = np.repeat(y, 2, axis=1)
    if y.shape[1] != 2:
        raise ValueError(f"{y.shape[1]} channels; music must be stereo")
    n = int(fade * rate)
    if len(y) <= max(n, rate):
        raise ValueError("too short to level")
    top = float(np.abs(y).max())
    before = pyloudnorm.Meter(rate).integrated_loudness(y)
    if top == 0 or not np.isfinite(before):
        raise ValueError("the file is silent")
    y = y * min(10 ** ((lufs - before) / 20), 10 ** (peak / 20) / top)
    if n:
        y[-n:] *= np.cos(np.linspace(0, 1, n) * np.pi / 2)[:, None]
    dst = out / f"{slug(src)}.wav"
    if dst.resolve() == src.resolve():
        raise ValueError("it would be written over itself; pick another --out folder")
    out.mkdir(parents=True, exist_ok=True)
    sf.write(dst, y, rate, subtype="PCM_16")
    return {"file": dst, "seconds": len(y) / rate, "before": before,
            "after": pyloudnorm.Meter(rate).integrated_loudness(y),
            "peak": 20 * np.log10(float(np.abs(y).max()))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("songs", nargs="+", type=Path, help="source .wav files")
    ap.add_argument("--out", type=Path, default=Path("songs"), help="folder to write to (default: songs)")
    ap.add_argument("--lufs", type=float, default=-16.0, help="target loudness (default -16)")
    ap.add_argument("--peak", type=float, default=-1.5, help="highest peak in dBFS (default -1.5)")
    ap.add_argument("--fade", type=float, default=1.5, help="seconds of fade at the end (default 1.5)")
    a = ap.parse_args()
    files = [f for s in a.songs for f in (sorted(s.parent.glob(s.name)) if "*" in s.name else [s])]
    if not files:
        print("no songs found")
        return 1
    bad = 0
    for f in files:
        try:
            r = level(f, a.out, a.lufs, a.peak, a.fade)
        except (OSError, RuntimeError, ValueError) as e:
            print(f"SKIPPED {f}: {e}")
            bad = 1
            continue
        print(f"{r['file']}  {int(r['seconds'] // 60)}:{int(r['seconds'] % 60):02d}  "
              f"{r['before']:.1f} -> {r['after']:.1f} LUFS, peak {r['peak']:.1f} dBFS")
    return bad


if __name__ == "__main__":
    sys.exit(main())

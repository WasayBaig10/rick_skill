"""Frames -> clip, and the final mix. Port of the kit's sound rules.

  python -I no_blender/assemble.py --frames frames/s1_v1 --out clips/s1_v1.mp4 \
      --fps 24 [--audio vo.wav,vo.mp3 music.mp3 ... --map "vo:0-14,music:-31"]

Audio: VO loudnorm I=-14 TP=-2 LRA=11; music I=-31 TP=-9 LRA=7 with 1.5 s fade-in
and 2.5 s fade-out; foley one quiet hit per visible action at -36..-40 LUFS
(impacts -30..-34); amix normalize=0 + limiter. No crossfades anywhere.
"""
import argparse
import os
import shutil
import subprocess
import sys

FFMPEG = os.environ.get("NB_FFMPEG", "ffmpeg")


def find_ffmpeg():
    p = shutil.which(FFMPEG)
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return None


def encode(frames_dir, out_path, fps=24, audio=None, crf=16):
    ff = find_ffmpeg()
    if not ff:
        raise SystemExit("ffmpeg not found; install it or set NB_FFMPEG")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    cmd = [ff, "-y", "-framerate", str(fps), "-i", os.path.join(frames_dir, "f%04d.png")]
    if audio:
        for a in audio:
            cmd += ["-i", a]
        cmd += ["-filter_complex", audio_filter(audio), "-map", "0:v", "-map", "[mix]"]
    cmd += ["-c:v", "libx264", "-crf", str(crf), "-preset", "slow",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if audio:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += [out_path]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(r.stderr[-2000:])
    print(f"wrote {out_path}")


def audio_filter(tracks):
    """tracks: list of (path, LUFS target or preset name). Presets: vo, music, foley, impact."""
    parts, labels = [], []
    for i, (path, preset) in enumerate(tracks, start=1):
        i_key = {
            "vo": ("-14", "-2", "11"), "music": ("-31", "-9", "7"),
            "foley": ("-38", "-6", "6"), "impact": ("-32", "-6", "6"),
        }.get(preset, ("-20", "-6", "9"))
        parts.append(
            f"[{i}:a]loudnorm=I={i_key[0]}:TP={i_key[1]}:LRA={i_key[2]},"
            f"afade=t=in:d=1.5,afade=t=out:st=99999:d=2.5[an{i}]")
        labels.append(f"[an{i}]")
    parts.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0,"
                 "alimiter=limit=0.89[mix]")
    return ";".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--audio", nargs="*", default=None,
                    help="path=preset pairs, e.g. vo.wav=vo music.mp3=music")
    ap.add_argument("--crf", type=int, default=16)
    a = ap.parse_args()
    audio = None
    if a.audio:
        audio = []
        for t in a.audio:
            path, _, preset = t.rpartition("=")
            audio.append((path, preset or "music"))
    encode(a.frames, a.out, a.fps, audio, a.crf)


if __name__ == "__main__":
    main()

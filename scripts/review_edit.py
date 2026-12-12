"""Local travel-edit review and assembly helpers. Python 3.11+, FFmpeg and FFprobe."""
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory


def run(*args):
    return subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace", check=True).stdout


def probe(path, *args):
    return json.loads(run("ffprobe", "-v", "error", *args, "-of", "json", str(path)))


def digest(path, algorithm="sha256"):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, algorithm).hexdigest()


def frame_number(timecode, fps):
    hour, minute, sec, frame = map(int, timecode.split(":"))
    if not (0 <= minute < 60 and 0 <= sec < 60 and 0 <= frame < fps and hour >= 0):
        raise ValueError(f"Invalid timecode at {fps} fps: {timecode}")
    return ((hour * 60 + minute) * 60 + sec) * fps + frame


def timeline(args):
    with args.table.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError("Timeline is empty")
    cursor = 0
    source_ranges = defaultdict(list)
    for shot, row in enumerate(rows, 1):
        start = frame_number(row["開始時間碼"], args.fps)
        end = frame_number(row["結束時間碼（不含）"], args.fps)
        count = int(row["影格數"])
        if start != cursor or count <= 0 or end - start != count:
            raise ValueError(f"Shot {shot}: expected start {cursor}, got {start}–{end} with {count} frames")
        source_in, source_out, speed = (float(row[name]) for name in ("素材入點秒", "素材出點秒", "速度"))
        if source_in < 0 or speed <= 0 or source_out <= source_in:
            raise ValueError(f"Shot {shot}: invalid source trim or speed")
        if abs(source_out - source_in - count * speed / args.fps) > .018:
            raise ValueError(f"Shot {shot}: source length, speed and timeline disagree")
        source_ranges[row["原始素材"].replace("\\", "/").casefold()].append((source_in, source_out, shot))
        cursor = end

    overlaps = []
    for source, entries in source_ranges.items():
        entries.sort()
        for i, (start, end, number) in enumerate(entries):
            for later_start, later_end, later_number in entries[i + 1:]:
                if later_start >= end - .015:
                    break
                overlaps.append({"source": source, "shots": [number, later_number],
                                 "overlap_s": round(min(end, later_end) - later_start, 4)})

    events = json.loads(args.events.read_text(encoding="utf-8-sig")) if args.events else []
    for event in events:
        name = event["label"]
        start, peak, cut = (frame_number(event[k], args.fps) for k in ("start", "peak", "cut"))
        if not 0 <= start <= peak < cut <= cursor:
            raise ValueError(f"{name}: invalid event bounds or cut before the payoff")
        if "separation" in event and cut > frame_number(event["separation"], args.fps):
            raise ValueError(f"{name}: cut includes separation after the contact")
        if "reaction_end" in event and cut < frame_number(event["reaction_end"], args.fps):
            raise ValueError(f"{name}: cut loses part of the required reaction")
    return {"shots": len(rows), "frames": cursor, "fps": args.fps,
            "exact_source_overlaps_for_review": overlaps, "events_checked": len(events)}


def audit(args):
    streams = probe(args.video, "-show_streams")["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    audio = next(s for s in streams if s["codec_type"] == "audio")
    fps = Fraction(args.fps)
    if (video["width"], video["height"], Fraction(video["avg_frame_rate"])) != (args.width, args.height, fps):
        raise ValueError("Unexpected dimensions or frame rate")
    if any(video.get(field) != "bt709" for field in ("color_space", "color_transfer", "color_primaries")):
        raise ValueError("Expected tagged Rec.709 SDR output")
    if audio["sample_rate"] != "48000":
        raise ValueError("Expected 48 kHz output")
    if abs(float(video["duration"]) - float(audio["duration"])) > .002:
        raise ValueError("Audio and video durations differ by more than 2 ms")
    packets = probe(args.video, "-select_streams", "v:0", "-show_packets",
                    "-show_entries", "packet=pts,duration")["packets"]
    step = 1 / (fps * Fraction(video["time_base"]))
    if step.denominator != 1:
        raise ValueError("Video time base cannot represent the frame cadence exactly")
    step = int(step)
    if len(packets) != args.frames or sorted(int(p["pts"]) for p in packets) != list(range(0, args.frames * step, step)):
        raise ValueError("Video frame count or timestamps disagree with the timeline")
    if any(int(p["duration"]) != step for p in packets):
        raise ValueError("Unexpected packet duration")
    options = ["ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-xerror", "-threads", "6", "-i", str(args.video)]
    if args.freeze_scan:
        options += ["-vf", "scale=640:-2,freezedetect=n=-55dB:d=0.4"]
    options += ["-af", "loudnorm=print_format=json", "-f", "null", os.devnull]
    decoded = subprocess.run(options, capture_output=True, encoding="utf-8", errors="replace", check=True)
    payload = re.findall(r"\{[^{}]+\}", decoded.stderr)
    loudness = json.loads(payload[-1])
    return {"frames": len(packets), "duration_s": float(video["duration"]), "audio_duration_s": float(audio["duration"]),
            "width": args.width, "height": args.height, "fps": args.fps, "bytes": args.video.stat().st_size,
            "sha256": digest(args.video), "md5": digest(args.video, "md5"),
            "integrated_lufs": float(loudness["input_i"]), "true_peak_dbtp": float(loudness["input_tp"]),
            "freeze_candidates": [line for line in decoded.stderr.splitlines() if "lavfi.freezedetect." in line],
            "freeze_scan_run": args.freeze_scan}


def assemble(args):
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(output)
    fps = args.fps
    if 48000 % fps:
        raise ValueError("Assembler requires an integer samples-per-frame ratio at 48 kHz")
    samples = args.frames * (48000 // fps)
    cwd = args.ass.resolve().parent if args.ass else args.playlist.resolve().parent
    filters = [f"trim=end_frame={args.frames}", f"settb=1/{fps}", "setpts=N", f"scale={args.width}:{args.height}:flags=lanczos", "setsar=1"]
    if args.ass:
        # User paths are accepted through a temp basename. FFmpeg parses filter strings separately from argv.
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.ass", args.ass.name):
            raise ValueError("Use a simple ASCII .ass filename inside its working directory")
        filters.append(f"subtitles={args.ass.name}")
    filters.append("format=nv12" if args.encoder == "h264_qsv" else "format=yuv420p")
    quality = ["-global_quality", str(args.quality)] if args.encoder == "h264_qsv" else ["-crf", str(args.quality)]
    common = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", "-xerror", "-n"]
    clock = ["-video_track_timescale", "60000", "-movie_timescale", "60000"]
    with TemporaryDirectory(prefix="travel-assemble-") as temp:
        video = str(Path(temp) / "video.mp4")
        audio = str(Path(temp) / "audio.m4a")
        command = [*common, "-f", "concat", "-safe", "0", "-i", str(args.playlist.resolve()),
                   "-map", "0:v:0", "-an", "-vf", ",".join(filters), "-filter_threads", "4",
                   "-c:v", args.encoder, "-preset", "medium", *quality, "-fps_mode", "passthrough",
                   "-enc_time_base", f"1:{fps}", "-color_primaries", "bt709", "-color_trc", "bt709",
                   "-colorspace", "bt709", "-color_range", "tv", *clock, video]
        subprocess.run(command, cwd=cwd, check=True)
        audio_filter = f"aresample=48000,apad=whole_len={samples},atrim=end_sample={samples},asetpts=N/SR/TB"
        subprocess.run([*common, "-i", str(args.audio.resolve()), "-map", "0:a:0", "-af", audio_filter,
                        "-c:a", "aac", "-b:a", "256k", "-movie_timescale", "60000", audio], check=True)
        subprocess.run([*common, "-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0",
                        "-c", "copy", *clock, "-movflags", "+faststart", str(output)], check=True)
    return {"output": str(output), "audit_required": True}


def dimensions(parser):
    parser.add_argument("--width", default=1920, type=int)
    parser.add_argument("--height", default=1080, type=int)
    parser.add_argument("--fps", default=60, type=int)
    parser.add_argument("--frames", required=True, type=int)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    check_table = commands.add_parser("timeline", help="Verify storyboard and optionally marked visual payoff frames")
    check_table.add_argument("table", type=Path)
    check_table.add_argument("--fps", type=int, default=60)
    check_table.add_argument("--events", type=Path)
    check_table.set_defaults(handler=timeline)

    check_video = commands.add_parser("audit", help="Verify format, frame timeline, loudness and full decode")
    check_video.add_argument("video", type=Path)
    check_video.add_argument("--freeze-scan", action="store_true")
    dimensions(check_video)
    check_video.set_defaults(handler=audit)

    export = commands.add_parser("assemble", help="Assemble already graded and retimed segments, PCM mix and optional ASS")
    for name in ("playlist", "audio", "output"):
        export.add_argument(name, type=Path)
    export.add_argument("--ass", type=Path)
    export.add_argument("--encoder", default="libx264", choices=("libx264", "h264_qsv"))
    export.add_argument("--quality", type=int, default=17)
    dimensions(export)
    export.set_defaults(handler=assemble)

    args = parser.parse_args()
    try:
        print(json.dumps(args.handler(args), ensure_ascii=False, indent=2))
    except (ValueError, KeyError, StopIteration, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

"""Travel MV post-production VFX & multi-split-screen renderer.

Requires: Python 3.11+, FFmpeg, OpenCV (cv2), NumPy.
Optional: ultralytics + PyTorch (for `glow-outline` AI person segmentation VFX).

All subcommands render Rec.709 CFR MP4 clips ready for direct assembly via `review_edit.py assemble`.
"""
import argparse
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np


COLORS_BGR = {
    "gold": (30, 200, 255),
    "red": (45, 55, 255),
    "purple": (255, 70, 190),
    "cyan": (255, 230, 50),
    "pink": (200, 100, 255),
    "green": (90, 255, 110),
    "white": (255, 255, 255),
}


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def probe_is_hdr(path: Path) -> bool:
    """Detect 10-bit HDR (HLG / PQ / BT.2020) clips so we auto-apply vivid HDR->Rec.709 tone mapping."""
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=color_transfer,color_primaries,color_space",
                "-of", "default=noprint_wrappers=1:nokey=1", str(path),
            ],
            text=True,
        ).lower()
        return any(k in out for k in ("arib-std-b67", "smpte2084", "bt2020"))
    except Exception:
        return False


def build_input_color_vf(path: Path, target_w: int, target_h: int, fps: int, cover: bool = True, vivid: bool = True) -> str:
    """Build color-accurate Rec.709 filter chain (auto HDR->SDR with desat=0 + vivid pop)."""
    parts = [f"fps={fps}"]
    if probe_is_hdr(path):
        parts += [
            "zscale=t=linear:npl=100",
            "format=gbrpf32le",
            "zscale=p=bt709",
            "tonemap=tonemap=hable:desat=0",
            "zscale=t=bt709:m=bt709:r=tv",
            "format=yuv420p",
        ]
    else:
        parts += ["scale=in_color_matrix=bt709:out_color_matrix=bt709:out_range=tv"]

    if cover:
        parts += [
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase:in_color_matrix=bt709",
            f"crop={target_w}:{target_h}",
            "setsar=1",
        ]
    else:
        parts += [
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:in_color_matrix=bt709",
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:black",
            "setsar=1",
        ]

    if vivid:
        parts.append("eq=saturation=1.14:contrast=1.04:brightness=0.015")
    return ",".join(parts)


def open_video_reader(path: Path, start: float, duration: float, fps: int, target_w: int, target_h: int, cover: bool = True):
    """Stream exact CFR Rec.709 BGR24 frames from FFmpeg (auto HDR->SDR tone-mapped)."""
    vf = build_input_color_vf(path, target_w, target_h, fps, cover=cover, vivid=True)
    cmd = [
        "ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
        "-i", str(path), "-vf", vf,
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-"
    ]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE)


def read_frame(proc: subprocess.Popen, w: int, h: int):
    raw = proc.stdout.read(w * h * 3)
    if len(raw) < w * h * 3:
        return None
    return np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 3)).copy()


def open_video_writer(output: Path, w: int, h: int, fps: int, encoder: str = "libx264", crf: int = 18):
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-vf", "scale=in_range=full:out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-c:v", encoder,
    ]
    if encoder == "libx264":
        cmd += ["-preset", "medium", "-crf", str(crf)]
    elif encoder == "h264_qsv":
        cmd += ["-global_quality", str(crf)]
    cmd += [
        "-pix_fmt", "yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0",
        "-movflags", "+faststart", str(output),
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def cmd_diag_split(args):
    """Animated diagonal split-screen wipe-in / wipe-out for two 9:16 vertical clips."""
    W, H, FPS = args.width, args.height, args.fps
    total_frames = int(round(args.duration * FPS))
    anim_frames = max(1, int(round(args.anim * FPS)))
    half_w = int(W * 0.62) & ~1

    p_left = open_video_reader(args.left, args.left_start, args.duration + 0.5, FPS, half_w, H, cover=True)
    p_right = open_video_reader(args.right, args.right_start, args.duration + 0.5, FPS, half_w, H, cover=True)
    writer = open_video_writer(args.output, W, H, FPS, args.encoder, args.crf)

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    slant = W * 0.10  # diagonal tilt
    line_x = (W * 0.5) + slant * (0.5 - yy / H)
    line_half_thick = max(3.0, W * 0.003)

    last_l = np.zeros((H, half_w, 3), dtype=np.uint8)
    last_r = np.zeros((H, half_w, 3), dtype=np.uint8)

    for f in range(total_frames):
        fl = read_frame(p_left, half_w, H)
        fr = read_frame(p_right, half_w, H)
        if fl is not None:
            last_l = fl
        if fr is not None:
            last_r = fr

        # Progress for slide-in and slide-out
        if f < anim_frames:
            prog = ease_out_cubic(f / anim_frames)
        elif f >= total_frames - anim_frames:
            prog = ease_out_cubic((total_frames - 1 - f) / anim_frames)
        else:
            prog = 1.0

        canvas = np.zeros((H, W, 3), dtype=np.uint8)
        # Left clip placed on left side, slides in from left
        shift_l = int(round((1.0 - prog) * (W * 0.58)))
        shift_r = int(round((1.0 - prog) * (W * 0.58)))

        left_full = np.zeros((H, W, 3), dtype=np.uint8)
        x_end_l = half_w - shift_l
        if x_end_l > 0:
            left_full[:, :x_end_l] = last_l[:, shift_l:half_w]

        right_full = np.zeros((H, W, 3), dtype=np.uint8)
        x_start_r = (W - half_w) + shift_r
        if x_start_r < W:
            right_full[:, x_start_r:W] = last_r[:, :W - x_start_r]

        mask_l = xx < (line_x - shift_l - line_half_thick)
        mask_r = xx > (line_x + shift_r + line_half_thick)
        canvas[mask_l] = left_full[mask_l]
        canvas[mask_r] = right_full[mask_r]

        # Crisp white diagonal divider line(s)
        bar_l = np.abs(xx - (line_x - shift_l)) <= line_half_thick
        bar_r = np.abs(xx - (line_x + shift_r)) <= line_half_thick
        if prog > 0.05:
            canvas[bar_l] = (255, 255, 255)
            canvas[bar_r] = (255, 255, 255)

        writer.stdin.write(canvas.tobytes())

    writer.stdin.close()
    writer.wait()
    p_left.terminate()
    p_right.terminate()
    print(f"OK diag-split -> {args.output} ({total_frames} frames @ {W}x{H}/{FPS}fps)")


def cmd_dual_side(args):
    """Side-by-side 2-panel split-screen (for 9:16 pairs or 3rd+1st person dual POV)."""
    W, H, FPS = args.width, args.height, args.fps
    total_frames = int(round(args.duration * FPS))
    gap = max(0, args.gap) & ~1
    pw = ((W - gap) // 2) & ~1

    p_l = open_video_reader(args.left, args.left_start, args.duration + 0.5, FPS, pw, H, cover=True)
    p_r = open_video_reader(args.right, args.right_start, args.duration + 0.5, FPS, W - pw - gap, H, cover=True)
    writer = open_video_writer(args.output, W, H, FPS, args.encoder, args.crf)

    last_l = np.zeros((H, pw, 3), dtype=np.uint8)
    last_r = np.zeros((H, W - pw - gap, 3), dtype=np.uint8)
    for _ in range(total_frames):
        fl = read_frame(p_l, pw, H)
        fr = read_frame(p_r, W - pw - gap, H)
        if fl is not None:
            last_l = fl
        if fr is not None:
            last_r = fr
        canvas = np.full((H, W, 3), 255 if gap > 0 else 0, dtype=np.uint8)
        canvas[:, :pw] = last_l
        canvas[:, pw + gap:] = last_r
        writer.stdin.write(canvas.tobytes())

    writer.stdin.close()
    writer.wait()
    p_l.terminate()
    p_r.terminate()
    print(f"OK dual-side -> {args.output} ({total_frames} frames)")


def cmd_strip4(args):
    """4-column vertical strip collage with zipper unfold-in and fold-out animation."""
    W, H, FPS = args.width, args.height, args.fps
    total_frames = int(round(args.duration * FPS))
    gap = max(2, int(W * 0.0025)) & ~1
    col_w = ((W - gap * 3) // 4) & ~1
    # Adjust last gap slightly if needed so 4*col_w + 3*gap fits cleanly inside W
    total_used = col_w * 4 + gap * 3
    x_pad = (W - total_used) // 2
    starts = args.starts if args.starts else [0.0] * 4
    if len(starts) < 4:
        starts = starts + [0.0] * (4 - len(starts))

    readers = [open_video_reader(c, starts[i], args.duration + 0.5, FPS, col_w, H, cover=True) for i, c in enumerate(args.clips[:4])]
    writer = open_video_writer(args.output, W, H, FPS, args.encoder, args.crf)
    last = [np.zeros((H, col_w, 3), dtype=np.uint8) for _ in range(4)]

    unfold_f = max(1, int(round(0.32 * FPS)))
    stagger_f = max(1, int(round(0.08 * FPS)))

    for f in range(total_frames):
        for i, rd in enumerate(readers):
            fr = read_frame(rd, col_w, H)
            if fr is not None:
                last[i] = fr

        canvas = np.zeros((H, W, 3), dtype=np.uint8)
        for i in range(4):
            x0 = x_pad + i * (col_w + gap)
            # In progress (left-to-right stagger) & out progress (right-to-left stagger)
            in_t = (f - i * stagger_f) / unfold_f
            out_start = total_frames - unfold_f - (3 - i) * stagger_f
            out_t = (total_frames - 1 - f - (3 - i) * stagger_f) / unfold_f
            if f < unfold_f + 3 * stagger_f:
                p = ease_out_cubic(in_t)
            elif f >= out_start:
                p = ease_out_cubic(out_t)
            else:
                p = 1.0

            vis_h = int(round(H * p))
            if vis_h > 2:
                y0 = (H - vis_h) // 2
                canvas[y0:y0 + vis_h, x0:x0 + col_w] = last[i][y0:y0 + vis_h, :]
                if i < 3 and p > 0.85:
                    canvas[y0:y0 + vis_h, x0 + col_w:x0 + col_w + gap] = (255, 255, 255)

        writer.stdin.write(canvas.tobytes())

    writer.stdin.close()
    writer.wait()
    for rd in readers:
        rd.terminate()
    print(f"OK strip4 -> {args.output} ({total_frames} frames)")


def cmd_freeze_snap(args):
    """Mid-air freeze-frame photo-snap with brief white shutter flash & black frame pop."""
    W, H, FPS = args.width, args.height, args.fps
    src_frames = int(round(args.duration * FPS))
    freeze_idx = int(round(args.freeze_at * FPS))
    hold_frames = int(round(args.hold * FPS))
    flash_frames = max(2, int(round(0.08 * FPS)))

    reader = open_video_reader(args.input, args.start, args.duration + 0.5, FPS, W, H, cover=True)
    writer = open_video_writer(args.output, W, H, FPS, args.encoder, args.crf)

    frames = []
    for _ in range(src_frames):
        fr = read_frame(reader, W, H)
        if fr is None:
            break
        frames.append(fr)
    reader.terminate()
    if not frames:
        raise RuntimeError("No frames decoded from input")
    freeze_idx = max(0, min(len(frames) - 1, freeze_idx))

    # Write pre-freeze
    for fr in frames[:freeze_idx]:
        writer.stdin.write(fr.tobytes())

    # Write freeze-frame photo snap (slight pop-in black border + subtle zoom)
    frozen = frames[freeze_idx]
    for k in range(hold_frames):
        t = k / max(1, hold_frames - 1)
        if k < flash_frames:
            # Brief shutter white flash + photo snap shrink
            scale = 0.86 + 0.06 * ease_out_cubic(k / flash_frames)
            alpha_w = 0.55 * (1.0 - k / flash_frames)
        elif k > hold_frames - flash_frames:
            scale = 0.94 + 0.06 * ease_out_cubic((k - (hold_frames - flash_frames)) / flash_frames)
            alpha_w = 0.0
        else:
            scale = 0.92 + 0.02 * t
            alpha_w = 0.0

        nw, nh = int(W * scale), int(H * scale)
        resized = cv2.resize(frozen, (nw, nh), interpolation=cv2.INTER_CUBIC)
        canvas = np.zeros((H, W, 3), dtype=np.uint8)
        x0, y0 = (W - nw) // 2, (H - nh) // 2
        # Crisp thin white photo border
        b = max(3, int(W * 0.0025))
        cv2.rectangle(canvas, (max(0, x0 - b), max(0, y0 - b)), (min(W - 1, x0 + nw + b), min(H - 1, y0 + nh + b)), (245, 245, 245), -1)
        canvas[y0:y0 + nh, x0:x0 + nw] = resized
        if alpha_w > 0.01:
            canvas = cv2.addWeighted(canvas, 1.0 - alpha_w, np.full_like(canvas, 255), alpha_w, 0)
        writer.stdin.write(canvas.tobytes())

    # Write post-freeze landing
    for fr in frames[freeze_idx:]:
        writer.stdin.write(fr.tobytes())

    writer.stdin.close()
    writer.wait()
    print(f"OK freeze-snap -> {args.output} ({len(frames) + hold_frames} frames, frozen {args.hold:.2f}s at {args.freeze_at:.2f}s)")


def radial_zoom_blur(img: np.ndarray, strength: float, steps: int = 9) -> np.ndarray:
    if strength <= 0.005:
        return img
    h, w = img.shape[:2]
    acc = img.astype(np.float32)
    cx, cy = w * 0.5, h * 0.5
    for i in range(1, steps):
        s = 1.0 + strength * (i / steps)
        M = np.array([[s, 0, cx * (1 - s)], [0, s, cy * (1 - s)]], dtype=np.float32)
        warped = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT101)
        acc += warped
    return np.clip(acc / steps, 0, 255).astype(np.uint8)


def cmd_zoom_warp(args):
    """Radial Zoom-Blur Warp transition between clip A and clip B (Cold-Open -> Title Drop)."""
    W, H, FPS = args.width, args.height, args.fps
    n_a = int(round(args.dur_a * FPS))
    n_b = int(round(args.dur_b * FPS))
    trans_f = max(4, int(round(args.trans * FPS)))

    ra = open_video_reader(args.clip_a, args.start_a, args.dur_a + 0.5, FPS, W, H, cover=True)
    rb = open_video_reader(args.clip_b, args.start_b, args.dur_b + 0.5, FPS, W, H, cover=True)
    writer = open_video_writer(args.output, W, H, FPS, args.encoder, args.crf)

    frames_a = [f for _ in range(n_a) if (f := read_frame(ra, W, H)) is not None]
    frames_b = [f for _ in range(n_b) if (f := read_frame(rb, W, H)) is not None]
    ra.terminate()
    rb.terminate()

    half = min(trans_f // 2, len(frames_a) // 2, len(frames_b) // 2)
    # Clip A normal + ramp-in zoom blur on tail
    for i, fr in enumerate(frames_a):
        rem = len(frames_a) - 1 - i
        if rem < half:
            p = ease_in_out_cubic(1.0 - rem / max(1, half))
            fr = radial_zoom_blur(fr, strength=0.38 * p, steps=10)
        writer.stdin.write(fr.tobytes())

    # Clip B ramp-out zoom blur on head + normal
    for i, fr in enumerate(frames_b):
        if i < half:
            p = ease_in_out_cubic(1.0 - i / max(1, half))
            fr = radial_zoom_blur(fr, strength=0.38 * p, steps=10)
        writer.stdin.write(fr.tobytes())

    writer.stdin.close()
    writer.wait()
    print(f"OK zoom-warp -> {args.output} ({len(frames_a) + len(frames_b)} frames)")


def cmd_speed_lines(args):
    """Overlay dynamic anime radial speed-lines around screen edges (rush-to-camera energy)."""
    W, H, FPS = args.width, args.height, args.fps
    total_frames = int(round(args.duration * FPS))
    reader = open_video_reader(args.input, args.start, args.duration + 0.5, FPS, W, H, cover=True)
    writer = open_video_writer(args.output, W, H, FPS, args.encoder, args.crf)

    rng = np.random.default_rng(42)
    cx, cy = W * 0.5, H * 0.5
    max_r = math.hypot(cx, cy)

    for f in range(total_frames):
        fr = read_frame(reader, W, H)
        if fr is None:
            break
        overlay = np.zeros_like(fr)
        # Re-seed every 2 frames for crisp anime flicker
        local_rng = np.random.default_rng(1000 + (f // 2))
        n_lines = args.density
        angles = local_rng.uniform(0, 2 * math.pi, size=n_lines)
        for ang in angles:
            r_in = max_r * local_rng.uniform(0.38, 0.62)
            r_out = max_r * 1.05
            p1 = (int(cx + r_in * math.cos(ang)), int(cy + r_in * math.sin(ang)))
            p2 = (int(cx + r_out * math.cos(ang)), int(cy + r_out * math.sin(ang)))
            thick = int(local_rng.integers(1, max(3, W // 480)))
            col = (255, 255, 255) if local_rng.random() > 0.15 else (235, 245, 255)
            cv2.line(overlay, p1, p2, col, thick, cv2.LINE_AA)
        out = cv2.addWeighted(fr, 1.0, overlay, args.alpha, 0)
        writer.stdin.write(out.tobytes())

    writer.stdin.close()
    writer.wait()
    reader.terminate()
    print(f"OK speed-lines -> {args.output} ({total_frames} frames)")


def cmd_reverse_timelapse(args):
    """Locked-off fast-forward or reverse tabletop timelapse (sushi plates / BBQ magic)."""
    W, H, FPS = args.width, args.height, args.fps
    vf_parts = [f"setpts=PTS/{args.speed:.4f}", build_input_color_vf(args.input, W, H, FPS, cover=True, vivid=True)]
    if args.reverse:
        vf_parts.append("reverse")
    vf = ",".join(vf_parts)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{args.start:.3f}", "-t", f"{args.duration:.3f}", "-i", str(args.input),
        "-vf", vf, "-an",
        "-c:v", args.encoder,
    ]
    if args.encoder == "libx264":
        cmd += ["-preset", "medium", "-crf", str(args.crf)]
    elif args.encoder == "h264_qsv":
        cmd += ["-global_quality", str(args.crf)]
    cmd += [
        "-pix_fmt", "yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0",
        "-movflags", "+faststart", str(args.output),
    ]
    subprocess.run(cmd, check=True)
    print(f"OK reverse-timelapse -> {args.output} (speed={args.speed}x, reverse={args.reverse})")


def cmd_glow_outline(args):
    """AI person segmentation neon body glow, 3D orbiting light ring, or horizontal laser scan."""
    from ultralytics import YOLO

    W, H, FPS = args.width, args.height, args.fps
    total_frames = int(round(args.duration * FPS))
    bgr = COLORS_BGR.get(args.color.lower(), COLORS_BGR["gold"])

    model_path = args.model
    if model_path == "yolo11n-seg.pt":
        cache_dir = Path.home() / ".cache" / "ultralytics"
        cache_dir.mkdir(parents=True, exist_ok=True)
        model_path = str(cache_dir / "yolo11n-seg.pt")

    model = YOLO(model_path)
    reader = open_video_reader(args.input, args.start, args.duration + 0.5, FPS, W, H, cover=True)
    writer = open_video_writer(args.output, W, H, FPS, args.encoder, args.crf)

    prev_mask = None
    kernel_edge = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(5, W // 260), max(5, W // 260)))

    for f in range(total_frames):
        fr = read_frame(reader, W, H)
        if fr is None:
            break

        # Run YOLO-seg for class 0 (person), filtering out tiny distant background people
        res = model.predict(fr, classes=[0], conf=0.35, imgsz=640, verbose=False)[0]
        mask = np.zeros((H, W), dtype=np.float32)
        if res.masks is not None and len(res.masks.data) > 0:
            raw_masks = [cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR) for m in res.masks.data.cpu().numpy()]
            areas = [float((m > 0.45).sum()) for m in raw_masks]
            max_area = max(areas) if areas else 0.0
            for m_rs, area in zip(raw_masks, areas):
                if max_area > 0 and area >= max_area * args.min_area_ratio:
                    mask = np.maximum(mask, m_rs)

        # Temporal smoothing to suppress edge jitter
        if prev_mask is not None:
            mask = 0.65 * mask + 0.35 * prev_mask
        prev_mask = mask.copy()
        bin_mask = (mask > 0.45).astype(np.uint8) * 255

        glow_layer = np.zeros((H, W, 3), dtype=np.float32)
        prog = f / max(1, total_frames - 1)

        if args.mode in ("outline", "both"):
            edge = cv2.morphologyEx(bin_mask, cv2.MORPH_GRADIENT, kernel_edge)
            core = (edge.astype(np.float32) / 255.0)[..., None]
            blur1 = cv2.GaussianBlur(edge, (0, 0), sigmaX=W * 0.006)[..., None] / 255.0
            blur2 = cv2.GaussianBlur(edge, (0, 0), sigmaX=W * 0.018)[..., None] / 255.0
            col_arr = np.array(bgr, dtype=np.float32)
            glow_layer += core * np.array([255, 255, 255], dtype=np.float32) * 0.95
            glow_layer += blur1 * col_arr * 1.45
            glow_layer += blur2 * col_arr * 0.95

        if args.mode == "laser":
            # Full-width horizontal neon laser beam sweeping top-to-bottom
            y_pos = int(H * (0.1 + 0.8 * ((prog * 2.0) % 1.0)))
            beam = np.zeros((H, W), dtype=np.uint8)
            cv2.line(beam, (0, y_pos), (W, y_pos), 255, max(4, H // 220))
            b1 = cv2.GaussianBlur(beam, (0, 0), sigmaX=0.5, sigmaY=H * 0.012)[..., None] / 255.0
            b2 = cv2.GaussianBlur(beam, (0, 0), sigmaX=0.5, sigmaY=H * 0.035)[..., None] / 255.0
            col_arr = np.array(bgr, dtype=np.float32)
            glow_layer += (beam[..., None] / 255.0) * 255.0
            glow_layer += b1 * col_arr * 1.6 + b2 * col_arr * 0.9

        if args.mode in ("ring", "both"):
            # 3D elliptical neon ring orbiting vertically around detected person
            ys, xs = np.where(bin_mask > 0)
            if len(xs) > 200:
                x0, x1 = int(xs.min()), int(xs.max())
                y0, y1 = int(ys.min()), int(ys.max())
                cx = (x0 + x1) // 2
                rx = max(30, int((x1 - x0) * 0.62))
                ry = max(12, int(rx * 0.22))
                cy = int(y0 + (y1 - y0) * (0.15 + 0.72 * (0.5 - 0.5 * math.cos(prog * 2 * math.pi * 2))))

                back_ring = np.zeros((H, W), dtype=np.uint8)
                front_ring = np.zeros((H, W), dtype=np.uint8)
                thick = max(4, H // 180)
                cv2.ellipse(back_ring, (cx, cy), (rx, ry), 0, 180, 360, 255, thick, cv2.LINE_AA)
                cv2.ellipse(front_ring, (cx, cy), (rx, ry), 0, 0, 180, 255, thick, cv2.LINE_AA)
                # Hide back arc behind person silhouette!
                back_ring[bin_mask > 0] = 0
                ring_comb = np.maximum(back_ring, front_ring)
                rb1 = cv2.GaussianBlur(ring_comb, (0, 0), sigmaX=W * 0.008)[..., None] / 255.0
                col_arr = np.array(bgr, dtype=np.float32)
                glow_layer += (ring_comb[..., None] / 255.0) * 255.0 + rb1 * col_arr * 1.6

        out = np.clip(fr.astype(np.float32) + glow_layer, 0, 255).astype(np.uint8)
        writer.stdin.write(out.tobytes())

    writer.stdin.close()
    writer.wait()
    reader.terminate()
    print(f"OK glow-outline ({args.mode}, {args.color}) -> {args.output} ({total_frames} frames)")


def add_common(sp):
    sp.add_argument("--width", type=int, default=2560)
    sp.add_argument("--height", type=int, default=1440)
    sp.add_argument("--fps", type=int, default=60)
    sp.add_argument("--encoder", choices=["libx264", "h264_qsv"], default="libx264")
    sp.add_argument("--crf", type=int, default=18)


def main():
    p = argparse.ArgumentParser(description="Travel MV VFX & Multi-Split-Screen Renderer")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("diag-split", help="Animated diagonal split-screen wipe for two 9:16 clips")
    sp.add_argument("left", type=Path)
    sp.add_argument("right", type=Path)
    sp.add_argument("output", type=Path)
    sp.add_argument("--left-start", type=float, default=0.0)
    sp.add_argument("--right-start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=3.0)
    sp.add_argument("--anim", type=float, default=0.45)
    add_common(sp)
    sp.set_defaults(func=cmd_diag_split)

    sp = sub.add_parser("dual-side", help="Side-by-side 2-panel split-screen (or 3rd+1st person dual POV)")
    sp.add_argument("left", type=Path)
    sp.add_argument("right", type=Path)
    sp.add_argument("output", type=Path)
    sp.add_argument("--left-start", type=float, default=0.0)
    sp.add_argument("--right-start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=3.0)
    sp.add_argument("--gap", type=int, default=4)
    add_common(sp)
    sp.set_defaults(func=cmd_dual_side)

    sp = sub.add_parser("strip4", help="4-column vertical strip zipper unfold collage")
    sp.add_argument("clips", type=Path, nargs=4)
    sp.add_argument("output", type=Path)
    sp.add_argument("--starts", type=float, nargs="*", default=[0.0, 0.0, 0.0, 0.0])
    sp.add_argument("--duration", type=float, default=2.5)
    add_common(sp)
    sp.set_defaults(func=cmd_strip4)

    sp = sub.add_parser("freeze-snap", help="Mid-air freeze-frame photo snap with black frame flash")
    sp.add_argument("input", type=Path)
    sp.add_argument("output", type=Path)
    sp.add_argument("--start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=2.0)
    sp.add_argument("--freeze-at", type=float, default=1.0)
    sp.add_argument("--hold", type=float, default=1.1)
    add_common(sp)
    sp.set_defaults(func=cmd_freeze_snap)

    sp = sub.add_parser("zoom-warp", help="Radial Zoom-Blur Warp transition between two clips")
    sp.add_argument("clip_a", type=Path)
    sp.add_argument("clip_b", type=Path)
    sp.add_argument("output", type=Path)
    sp.add_argument("--start-a", type=float, default=0.0)
    sp.add_argument("--dur-a", type=float, default=1.5)
    sp.add_argument("--start-b", type=float, default=0.0)
    sp.add_argument("--dur-b", type=float, default=2.0)
    sp.add_argument("--trans", type=float, default=0.6)
    add_common(sp)
    sp.set_defaults(func=cmd_zoom_warp)

    sp = sub.add_parser("speed-lines", help="Anime radial speed-lines rush overlay")
    sp.add_argument("input", type=Path)
    sp.add_argument("output", type=Path)
    sp.add_argument("--start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=2.0)
    sp.add_argument("--density", type=int, default=65)
    sp.add_argument("--alpha", type=float, default=0.72)
    add_common(sp)
    sp.set_defaults(func=cmd_speed_lines)

    sp = sub.add_parser("reverse-timelapse", help="Locked-off fast-forward or reverse tabletop timelapse")
    sp.add_argument("input", type=Path)
    sp.add_argument("output", type=Path)
    sp.add_argument("--start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=16.0)
    sp.add_argument("--speed", type=float, default=8.0)
    sp.add_argument("--reverse", action="store_true")
    add_common(sp)
    sp.set_defaults(func=cmd_reverse_timelapse)

    sp = sub.add_parser("glow-outline", help="AI person segmentation neon outline, 3D ring, or laser scan")
    sp.add_argument("input", type=Path)
    sp.add_argument("output", type=Path)
    sp.add_argument("--start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=2.0)
    sp.add_argument("--mode", choices=["outline", "ring", "laser", "both"], default="outline")
    sp.add_argument("--color", choices=list(COLORS_BGR.keys()), default="gold")
    sp.add_argument("--min-area-ratio", type=float, default=0.18, help="Keep foreground persons >= this ratio of largest person")
    sp.add_argument("--model", default="yolo11n-seg.pt")
    add_common(sp)
    sp.set_defaults(func=cmd_glow_outline)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

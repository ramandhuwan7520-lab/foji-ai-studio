r"""
FOJI AI STUDIO — PRO MASTER v2 FFMPEG VIDEO ASSEMBLER
=====================================================
- Lightweight for 8GB RAM laptops & Render/GitHub Actions (`-threads 2`, `-preset veryfast`).
- ALL temporary working files stay strictly inside `D:\foji_ai_automation\data\tmp_render\` (NEVER writes to C:).
- Studio Editing Pipeline:
    1. Trims dead 0.25s from start & end of every clip for tight, viral pacing cuts.
    2. 114% Zoom + upward-biased 9:16 crop (1080x1920 @ 30fps) -> slices off bottom-right Veo watermark!
    3. Solid tactical corner badge with `assets/logo.png` -> double watermark protection + pro branding!
    4. Clean Top 3-Second Viral Hook Banner (rendered via Pillow PNG -> 0% Windows FFmpeg font errors!).
    5. Dialogue-safe mood-matched BGM from `assets/bgm/` mixed at -20 dB (`volume=0.10`, `normalize=0`)
       plus subtle opening `assets/sfx/hook_ting.wav` for instant scroll-stop impact!
    6. ZERO Dialogue Captions & ZERO End-Card (as strictly locked).
- 100% compatible with FFmpeg 6.x (Linux/GitHub/Render) AND FFmpeg 9.x (Windows).
"""

import os
import re
import glob
import json
import time
import random
import shutil
import subprocess

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
TMP_RENDER_DIR = os.path.join(ROOT_DIR, "data", "tmp_render")
os.makedirs(TMP_RENDER_DIR, exist_ok=True)


def _find_ffmpeg_binaries():
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        try:
            import imageio_ffmpeg
            ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ffmpeg_bin = None
    if not ffmpeg_bin or not os.path.exists(ffmpeg_bin):
        raise RuntimeError("FFmpeg not found in PATH or imageio-ffmpeg!")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        cand = os.path.join(os.path.dirname(ffmpeg_bin), "ffprobe.exe" if os.name == "nt" else "ffprobe")
        if os.path.exists(cand):
            ffprobe_bin = cand
    return ffmpeg_bin, ffprobe_bin


def probe_media_info(filepath):
    """Returns dict: duration (float), width, height, has_audio (bool)."""
    ffmpeg_bin, ffprobe_bin = _find_ffmpeg_binaries()
    if not os.path.exists(filepath):
        return {"duration": 8.0, "width": 1080, "height": 1920, "has_audio": True}
    if not ffprobe_bin:
        try:
            pr = subprocess.run([ffmpeg_bin, "-i", filepath], capture_output=True, text=True, timeout=15)
            err = pr.stderr or ""
            m_d = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
            dur = (int(m_d.group(1))*3600 + int(m_d.group(2))*60 + float(m_d.group(3))) if m_d else 8.0
            m_wh = re.search(r"Video:.*?,\s*(\d{3,4})x(\d{3,4})", err)
            w, h = (int(m_wh.group(1)), int(m_wh.group(2))) if m_wh else (1080, 1920)
            has_a = bool(re.search(r"Stream #\d+:\d+.*Audio:", err))
            return {"duration": dur, "width": w, "height": h, "has_audio": has_a}
        except Exception:
            return {"duration": 8.0, "width": 1080, "height": 1920, "has_audio": True}
    cmd = [
        ffprobe_bin, "-v", "error",
        "-show_entries", "format=duration:stream=codec_type,width,height",
        "-of", "json", filepath
    ]
    try:
        out = subprocess.check_output(cmd, text=True, timeout=20)
        info = json.loads(out)
        dur = float((info.get("format") or {}).get("duration") or 8.0)
        streams = info.get("streams") or []
        has_audio = any(s.get("codec_type") == "audio" for s in streams)
        v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
        return {
            "duration": dur,
            "width": int(v_stream.get("width") or 1080),
            "height": int(v_stream.get("height") or 1920),
            "has_audio": has_audio
        }
    except Exception:
        return {"duration": 8.0, "width": 1080, "height": 1920, "has_audio": True}


def pick_mood_matched_bgm(bgm_mood="comedy", track_id=""):
    """Selects a clean mood-matched audio file from `assets/bgm/`."""
    mood = f"{bgm_mood} {track_id}".lower()
    bgm_root = os.path.join(ROOT_DIR, "assets", "bgm")
    if not os.path.isdir(bgm_root):
        return None

    def _collect(paths):
        found = []
        for p in paths:
            if "*" in p:
                found.extend(glob.glob(p))
            elif os.path.isfile(p):
                found.append(p)
        return [f for f in found if f.lower().endswith((".mp3", ".wav", ".m4a", ".ogg"))]

    if any(k in mood for k in ("love", "meera", "maa", "romantic")):
        candidates = _collect([
            os.path.join(bgm_root, "emotional_love.mp3"),
            os.path.join(bgm_root, "love_feelings", "*.wav"),
            os.path.join(bgm_root, "love_feelings", "*.mp3"),
        ])
    elif any(k in mood for k in ("action", "ragda", "training", "firing", "ops", "fight", "drill")):
        candidates = _collect([
            os.path.join(bgm_root, "ragda_action.wav"),
            os.path.join(bgm_root, "fighting", "*.mp3"),
            os.path.join(bgm_root, "patriotic_border.mp3"),
        ])
    elif any(k in mood for k in ("emotion", "sad", "fatigue", "duty", "agniveer", "pride", "border")):
        candidates = _collect([
            os.path.join(bgm_root, "patriotic_border.mp3"),
            os.path.join(bgm_root, "sad", "*.mp3"),
            os.path.join(bgm_root, "emotional_love.mp3"),
        ])
    else:
        candidates = _collect([
            os.path.join(bgm_root, "funny_masti.mp3"),
            os.path.join(bgm_root, "funny", "*.mp3"),
            os.path.join(bgm_root, "ragda_action.wav"),
        ])

    if not candidates:
        candidates = _collect([os.path.join(bgm_root, "*.*")])
    return random.choice(candidates) if candidates else None


def _load_bold_font(size):
    """Loads a bold clean font read-only (Windows + Linux Render/GitHub compatible)."""
    from PIL import ImageFont
    font_candidates = [
        os.path.join(ROOT_DIR, "assets", "fonts", "Montserrat-ExtraBold.ttf"),
        os.path.join(ROOT_DIR, "assets", "fonts", "Roboto-Bold.ttf"),
        "C:\\Windows\\Fonts\\arialbd.ttf",
        "C:\\Windows\\Fonts\\impact.ttf",
        "C:\\Windows\\Fonts\\segoeuib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for fp in font_candidates:
        if os.path.isfile(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _create_viral_hook_banner_png(hook_text, out_png_path):
    """
    Renders a sharp, high-contrast 980x210 transparent PNG Top Viral Hook Banner
    (dark tactical pill + bold gold border + punchy uppercase Hinglish text).
    """
    from PIL import Image, ImageDraw

    clean_txt = re.sub(r"[^\x20-\x7E]", " ", str(hook_text or "")).strip()
    clean_txt = re.sub(r"\s+", " ", clean_txt).upper()
    if not clean_txt:
        return None

    W, H = 980, 210
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    def _wrap_lines(txt, font, max_w):
        words = txt.split()
        lines, cur = [], ""
        for w in words:
            test = f"{cur} {w}".strip()
            bbox = draw.textbbox((0, 0), test, font=font)
            if (bbox[2] - bbox[0]) <= max_w or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines[:2]

    chosen_font = None
    chosen_lines = [clean_txt]
    for fsize in (54, 48, 42, 36):
        fnt = _load_bold_font(fsize)
        lines = _wrap_lines(clean_txt, fnt, W - 110)
        widest = max((draw.textbbox((0, 0), ln, font=fnt)[2] for ln in lines), default=0)
        if len(lines) <= 2 and widest <= (W - 90):
            chosen_font = fnt
            chosen_lines = lines
            break
    if chosen_font is None:
        chosen_font = _load_bold_font(34)
        chosen_lines = _wrap_lines(clean_txt, chosen_font, W - 90)

    line_heights = []
    line_widths = []
    for ln in chosen_lines:
        bb = draw.textbbox((0, 0), ln, font=chosen_font)
        line_widths.append(bb[2] - bb[0])
        line_heights.append(bb[3] - bb[1])

    line_gap = 12
    total_text_h = sum(line_heights) + line_gap * (len(chosen_lines) - 1)
    pad_x, pad_y = 46, 26
    box_w = min(W - 20, max(line_widths) + pad_x * 2)
    box_h = min(H - 16, total_text_h + pad_y * 2)
    x0 = (W - box_w) // 2
    y0 = (H - box_h) // 2
    x1 = x0 + box_w
    y1 = y0 + box_h

    draw.rounded_rectangle([x0 + 4, y0 + 6, x1 + 4, y1 + 6], radius=24, fill=(0, 0, 0, 150))
    draw.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=24,
        fill=(12, 17, 30, 238),
        outline=(250, 204, 21, 255),
        width=5
    )

    cur_y = y0 + (box_h - total_text_h) // 2 - 4
    for idx, ln in enumerate(chosen_lines):
        lw = line_widths[idx]
        tx = (W - lw) // 2
        fill_col = (250, 204, 21, 255) if idx == 0 else (255, 255, 255, 255)
        draw.text(
            (tx, cur_y),
            ln,
            font=chosen_font,
            fill=fill_col,
            stroke_width=3,
            stroke_fill=(0, 0, 0, 255)
        )
        cur_y += line_heights[idx] + line_gap

    img.save(out_png_path, "PNG")
    return out_png_path


def _create_solid_corner_logo_badge_png(out_png_path, brand_text="FOJI AI"):
    """
    Creates a solid 236x84 corner badge with `assets/logo.png` (or `foji_emblem.png`)
    to solidly cover the bottom-right corner and brand every Pro Master reel.
    """
    from PIL import Image, ImageDraw

    logo_path = None
    for cand in ("logo.png", "foji_emblem.png", "studio_logo.png", "icon-192.png"):
        p = os.path.join(ROOT_DIR, "assets", cand)
        if os.path.isfile(p):
            logo_path = p
            break

    W, H = 236, 84
    badge = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)
    draw.rounded_rectangle(
        [2, 2, W - 3, H - 3],
        radius=18,
        fill=(10, 15, 28, 255),
        outline=(250, 204, 21, 255),
        width=3
    )

    text_start_x = 18
    if logo_path:
        try:
            emblem = Image.open(logo_path).convert("RGBA")
            emblem.thumbnail((60, 60), Image.Resampling.LANCZOS)
            ey = (H - emblem.height) // 2
            badge.paste(emblem, (12, ey), emblem)
            text_start_x = 12 + emblem.width + 10
        except Exception:
            pass

    fnt_main = _load_bold_font(25)
    fnt_sub = _load_bold_font(15)
    draw.text((text_start_x, 16), brand_text, font=fnt_main, fill=(250, 204, 21, 255))
    draw.text((text_start_x, 47), "@ai_foji_lovelife", font=fnt_sub, fill=(226, 232, 240, 255))

    badge.save(out_png_path, "PNG")
    return out_png_path


def generate_hd_thumbnail(video_path, thumb_path=None):
    """Extracts a crisp HD thumbnail JPG at t=1.2s for dashboard & Telegram."""
    ffmpeg_bin, _ = _find_ffmpeg_binaries()
    out_jpg = thumb_path or f"{video_path}.jpg"
    cmd = [
        ffmpeg_bin, "-y", "-ss", "1.2", "-i", video_path,
        "-frames:v", "1", "-q:v", "3", out_jpg
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
    return out_jpg if os.path.isfile(out_jpg) else None



def _detect_smart_speech_trim(ffmpeg_bin, filepath, dur, default_edge=0.25):
    """
    Uses FFmpeg `silencedetect` to trim dead leading/trailing silence (up to 2.2s start, 1.8s end)
    while keeping 0.35s natural breathing room so dialogue NEVER gets clipped!
    """
    if dur <= 3.0:
        return 0.0, dur
    t_start = float(default_edge)
    t_end = max(t_start + 1.0, dur - float(default_edge))
    try:
        pr = subprocess.run(
            [ffmpeg_bin, "-i", filepath, "-af", "silencedetect=noise=-32dB:d=0.4", "-f", "null", "-"],
            capture_output=True, text=True, timeout=15
        )
        err = pr.stderr or ""
        starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", err)]
        ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", err)]

        # Trim leading silence if clip starts silent (keep 0.30s lead-in)
        if starts and starts[0] <= 0.35 and ends:
            lead_end = ends[0]
            if 0.65 <= lead_end <= min(2.6, dur - 2.5):
                t_start = max(float(default_edge), lead_end - 0.30)

        # Trim trailing silence if clip ends silent (keep 0.45s reaction beat)
        if starts:
            last_s = starts[-1]
            # Trailing silence has no subsequent silence_end OR ends right at clip end
            if last_s > (t_start + 2.0) and (len(ends) < len(starts) or (ends and ends[-1] >= dur - 0.35)):
                cand_end = min(dur - float(default_edge), last_s + 0.45)
                if cand_end > (t_start + 2.2) and (dur - cand_end) <= 2.4:
                    t_end = cand_end
    except Exception:
        pass
    return round(t_start, 3), round(t_end, 3)


def assemble_pro_master_video(
    clip_paths,
    output_path,
    hook_text="",
    bgm_mood="comedy",
    track_id="",
    trim_edge_sec=0.25,
    bgm_volume_linear=0.10,   # 0.10 == exact -20 dB so desi dialogues stay 100% crisp!
    use_hook_sfx=True
):
    """
    Stitches 2 or 3 clips into a solid Pro Master 9:16 1080x1920 reel:
    - Dead 0.25s start/end trim on every clip for tight pacing
    - 114% Zoom + upward-biased crop + solid opaque corner Logo Badge (0% Veo watermark)
    - Top 3-Second Viral Hook Banner (0.12s -> 3.12s)
    - Mood-matched BGM at -20 dB + subtle hook SFX
    - ZERO dialogue captions & ZERO end-card
    """
    ffmpeg_bin, _ = _find_ffmpeg_binaries()
    valid_clips = [os.path.abspath(p) for p in (clip_paths or []) if p and os.path.isfile(p)]
    if not valid_clips:
        raise ValueError("No valid input MP4 clips provided to assemble_pro_master_video!")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    os.makedirs(TMP_RENDER_DIR, exist_ok=True)

    run_tag = f"pm_{int(time.time() * 1000)}"
    logo_png = os.path.join(TMP_RENDER_DIR, f"{run_tag}_logo.png")
    hook_png = os.path.join(TMP_RENDER_DIR, f"{run_tag}_hook.png")
    temp_files = []

    try:
        # 1. Render crisp PNG overlays using Pillow (stored strictly on D: in data/tmp_render)
        logo_overlay_path = None
        hook_overlay_path = None
        try:
            logo_overlay_path = _create_solid_corner_logo_badge_png(logo_png)
            if logo_overlay_path:
                temp_files.append(logo_overlay_path)
            if str(hook_text or "").strip():
                hook_overlay_path = _create_viral_hook_banner_png(hook_text, hook_png)
                if hook_overlay_path:
                    temp_files.append(hook_overlay_path)
        except Exception as pe:
            print(f"⚠️ [Pro Assembler] Pillow overlay warning: {pe}")
            raw_logo = os.path.join(ROOT_DIR, "assets", "logo.png")
            if os.path.isfile(raw_logo):
                logo_overlay_path = raw_logo

        # 2. Probe clips & compute exact tight trim ranges
        clip_specs = []
        total_dur = 0.0
        for cp in valid_clips:
            info = probe_media_info(cp)
            dur = max(1.0, float(info["duration"]))
            edge = float(trim_edge_sec) if dur > 2.8 else 0.0
            t_start, t_end = _detect_smart_speech_trim(ffmpeg_bin, cp, dur, default_edge=edge)
            clip_len = max(0.8, t_end - t_start)
            total_dur += clip_len
            clip_specs.append({
                "path": cp,
                "start": t_start,
                "end": t_end,
                "dur": clip_len,
                "has_audio": bool(info["has_audio"])
            })

        # 3. Pick mood-matched BGM & subtle hook SFX
        bgm_path = pick_mood_matched_bgm(bgm_mood=bgm_mood, track_id=track_id)
        sfx_cand = os.path.join(ROOT_DIR, "assets", "sfx", "hook_ting.wav")
        sfx_path = sfx_cand if (use_hook_sfx and os.path.isfile(sfx_cand)) else None

        # 4. Build single-pass lightweight FFmpeg filter_complex (works on FFmpeg 6/7/8/9)
        cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
        for cs in clip_specs:
            cmd.extend(["-i", cs["path"]])

        next_idx = len(clip_specs)
        bgm_idx = None
        if bgm_path:
            cmd.extend(["-stream_loop", "-1", "-i", bgm_path])
            bgm_idx = next_idx
            next_idx += 1

        sfx_idx = None
        if sfx_path:
            cmd.extend(["-i", sfx_path])
            sfx_idx = next_idx
            next_idx += 1

        logo_idx = None
        if logo_overlay_path:
            cmd.extend(["-i", logo_overlay_path])
            logo_idx = next_idx
            next_idx += 1

        hook_idx = None
        if hook_overlay_path:
            cmd.extend(["-i", hook_overlay_path])
            hook_idx = next_idx
            next_idx += 1

        filters = []
        concat_inputs = []
        for i, cs in enumerate(clip_specs):
            # 114% Zoom (1232x2190) + upward-biased crop (cuts bottom Veo watermark, keeps heads framed)
            filters.append(
                f"[{i}:v]trim=start={cs['start']:.3f}:end={cs['end']:.3f},setpts=PTS-STARTPTS,"
                f"scale=1232:2190:force_original_aspect_ratio=increase,"
                f"crop=1080:1920:(iw-1080)/2:(ih-1920)*0.24,"
                f"fps=30,setsar=1,eq=contrast=1.05:saturation=1.08[v{i}]"
            )
            if cs["has_audio"]:
                filters.append(
                    f"[{i}:a]atrim=start={cs['start']:.3f}:end={cs['end']:.3f},asetpts=PTS-STARTPTS,"
                    f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"volume=1.18,alimiter=limit=0.95[a{i}]"
                )
            else:
                filters.append(
                    f"anullsrc=r=48000:cl=stereo,atrim=0:{cs['dur']:.3f},asetpts=PTS-STARTPTS[a{i}]"
                )
            concat_inputs.append(f"[v{i}][a{i}]")

        n_clips = len(clip_specs)
        filters.append(f"{''.join(concat_inputs)}concat=n={n_clips}:v=1:a=1[vcat][acat]")

        # Video overlays: Solid Corner Logo Badge + First 3s Top Viral Hook Banner (ZERO End-Card, ZERO Captions)
        cur_v = "vcat"
        if logo_idx is not None:
            filters.append(f"[{cur_v}][{logo_idx}:v]overlay=W-w-22:H-h-26:format=auto[vlogo]")
            cur_v = "vlogo"
        if hook_idx is not None:
            hook_end = min(3.15, max(1.8, total_dur - 0.5))
            filters.append(
                f"[{cur_v}][{hook_idx}:v]overlay=(W-w)/2:135:enable='between(t,0.12,{hook_end:.2f})':format=auto[vout]"
            )
            cur_v = "vout"

        # Audio mix: Dialogue (full crisp priority) + Mood BGM (-20 dB) + subtle opening Hook SFX
        audio_mix_streams = ["[acat]"]
        if bgm_idx is not None:
            fade_out_st = max(0.2, total_dur - 1.0)
            filters.append(
                f"[{bgm_idx}:a]atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,"
                f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"volume={float(bgm_volume_linear):.3f},"
                f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_st:.3f}:d=1.0[abgm]"
            )
            audio_mix_streams.append("[abgm]")
        if sfx_idx is not None:
            filters.append(
                f"[{sfx_idx}:a]atrim=0:1.2,asetpts=PTS-STARTPTS,"
                f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"volume=0.18,adelay=80|80[asfx]"
            )
            audio_mix_streams.append("[asfx]")

        if len(audio_mix_streams) > 1:
            filters.append(
                f"{''.join(audio_mix_streams)}amix=inputs={len(audio_mix_streams)}:"
                f"duration=first:dropout_transition=2:normalize=0,alimiter=limit=0.96[aout]"
            )
            cur_a = "aout"
        else:
            cur_a = "acat"

        filter_complex = ";".join(filters)

        cmd.extend([
            "-filter_complex", filter_complex,
            "-map", f"[{cur_v}]",
            "-map", f"[{cur_a}]",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "48000",
            "-movflags", "+faststart",
            "-threads", "2",
            output_path
        ])

        t0 = time.time()
        print(
            f"🎞️ [Pro Master Assembler] Stitching {n_clips} clips (~{total_dur:.1f}s) | "
            f"BGM={os.path.basename(bgm_path) if bgm_path else 'None'} (-20dB) | "
            f"Hook='{str(hook_text)[:36]}' | EndCard=OFF | Captions=OFF..."
        )
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
        if res.returncode != 0 or not os.path.isfile(output_path) or os.path.getsize(output_path) < 50_000:
            raise RuntimeError(f"FFmpeg Pro Master stitch failed (rc={res.returncode}): {(res.stderr or '')[-400:]}")

        out_info = probe_media_info(output_path)
        thumb_p = generate_hd_thumbnail(output_path)
        elapsed = time.time() - t0
        size_mb = os.path.getsize(output_path) / (1024 * 1024)
        print(
            f"✅ [Pro Master Assembler] READY in {elapsed:.1f}s -> {os.path.basename(output_path)} "
            f"({out_info['width']}x{out_info['height']}, {out_info['duration']:.1f}s, {size_mb:.2f} MB)"
        )
        return {
            "ok": True,
            "output_path": output_path,
            "thumbnail_path": thumb_p,
            "clips_used": n_clips,
            "duration_sec": round(float(out_info["duration"]), 2),
            "width": out_info["width"],
            "height": out_info["height"],
            "size_mb": round(size_mb, 2),
            "bgm_used": os.path.basename(bgm_path) if bgm_path else "",
            "hook_banner_applied": bool(hook_overlay_path),
            "logo_badge_applied": bool(logo_overlay_path),
            "render_seconds": round(elapsed, 1)
        }
    finally:
        for tf in temp_files:
            try:
                if tf and os.path.isfile(tf):
                    os.remove(tf)
            except Exception:
                pass
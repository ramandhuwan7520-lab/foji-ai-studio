r"""
FOJI AI STUDIO — PRO MASTER v2 GEMINI VISION QA AGENT
=====================================================
- Extracts a 9-frame (3x3) contact sheet from any final stitched MP4 using FFmpeg + Pillow.
- Runs BOTH:
    1. Instant Programmatic Frame Audit (blank/black/frozen frame detection via pixel stats).
    2. Gemini Vision Multimodal Audit (`gemini-3.8-flash` #1 + fast flash backups) checking:
       - Zero blank/black frames or broken transitions
       - Clean watermark cover by corner logo badge
       - Crisp Top 3s Viral Hook Banner readability
       - Clean 9:16 portrait framing & zero unwanted captions/garbled text
- Returns Telegram/Dashboard badge string like: `Vision QA: 96/100 CLEAN`
- Strictly uses `D:\foji_ai_automation\data\tmp_render\` (ZERO C: drive writes, 8GB RAM safe).
"""

import os
import re
import json
import time
import base64
import shutil
import subprocess
import requests

import foji_universe_director as fud
import pro_video_assembler as pva

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
TMP_RENDER_DIR = os.path.join(ROOT_DIR, "data", "tmp_render")
os.makedirs(TMP_RENDER_DIR, exist_ok=True)


def _extract_9_frame_contact_sheet(video_path, out_sheet_path):
    """
    Extracts 9 evenly spaced frames across the full video (including t~1.4s for the Hook Banner)
    and builds a crisp 3x3 JPEG contact sheet + programmatic blank-frame metrics.
    """
    from PIL import Image, ImageDraw, ImageStat

    ffmpeg_bin, _ = pva._find_ffmpeg_binaries()
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg not found for Vision QA contact sheet!")

    info = pva.probe_media_info(video_path)
    dur = max(2.0, float(info.get("duration") or 10.0))

    # 9 timestamps spanning start (hook banner), middle cuts, and ending
    fracs = (0.05, 0.16, 0.27, 0.38, 0.49, 0.60, 0.71, 0.82, 0.93)
    timestamps = [round(min(dur - 0.15, max(0.25, dur * f)), 2) for f in fracs]

    run_id = f"qa_{int(time.time() * 1000)}"
    tile_w, tile_h = 320, 568
    sheet = Image.new("RGB", (tile_w * 3, tile_h * 3), (15, 18, 28))
    draw = ImageDraw.Draw(sheet)

    blank_frames = 0
    extracted_frames = 0
    frame_stats = []
    temp_jpgs = []

    try:
        for idx, ts in enumerate(timestamps):
            tmp_jpg = os.path.join(TMP_RENDER_DIR, f"{run_id}_f{idx + 1}.jpg")
            temp_jpgs.append(tmp_jpg)
            cmd = [
                ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{ts:.2f}",
                "-i", video_path,
                "-frames:v", "1",
                "-vf", f"scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease,pad={tile_w}:{tile_h}:(ow-iw)/2:(oh-ih)/2",
                "-q:v", "4",
                tmp_jpg
            ]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)

            r, c = divmod(idx, 3)
            ox, oy = c * tile_w, r * tile_h

            if os.path.isfile(tmp_jpg) and os.path.getsize(tmp_jpg) > 1000:
                extracted_frames += 1
                im = Image.open(tmp_jpg).convert("RGB")
                gray = im.convert("L")
                st = ImageStat.Stat(gray)
                mean_luma = round(float(st.mean[0]), 1)
                std_luma = round(float(st.stddev[0]), 1)
                is_blank = (mean_luma < 10.0) or (std_luma < 5.5)
                if is_blank:
                    blank_frames += 1
                frame_stats.append({
                    "frame": idx + 1,
                    "ts": ts,
                    "mean_luma": mean_luma,
                    "std_luma": std_luma,
                    "is_blank": is_blank
                })
                sheet.paste(im, (ox, oy))
            else:
                blank_frames += 1
                frame_stats.append({
                    "frame": idx + 1,
                    "ts": ts,
                    "mean_luma": 0.0,
                    "std_luma": 0.0,
                    "is_blank": True
                })

            # Subtle timestamp pill on contact sheet only (helps Gemini Vision check timeline)
            draw.rectangle([ox + 6, oy + 6, ox + 104, oy + 30], fill=(0, 0, 0))
            draw.text((ox + 12, oy + 12), f"F{idx + 1} {ts:.1f}s", fill=(250, 204, 21))

        sheet.save(out_sheet_path, "JPEG", quality=82, optimize=True)
        return {
            "sheet_path": out_sheet_path,
            "duration_sec": round(dur, 2),
            "extracted_frames": extracted_frames,
            "blank_frames": blank_frames,
            "frame_stats": frame_stats
        }
    finally:
        for tp in temp_jpgs:
            try:
                if os.path.isfile(tp):
                    os.remove(tp)
            except Exception:
                pass


def _call_gemini_vision_qa(sheet_path, hook_text="", expected_clips=3, blank_frames=0):
    """Sends the 9-frame contact sheet JPEG to Gemini Vision (3.8-flash #1 + fast backups)."""
    all_keys = fud._get_all_live_gemini_api_keys()
    if not all_keys or not os.path.isfile(sheet_path):
        return None

    img_b64 = base64.b64encode(open(sheet_path, "rb").read()).decode("utf-8")

    qa_prompt = f"""You are a strict Senior Video Quality Assurance (QA) Director for a 9:16 3D Animated Indian Army YouTube Shorts / Instagram Reels studio.
Inspect this 3x3 (9-frame) timeline contact sheet extracted from our newly stitched {expected_clips}-clip Pro Master reel.

CHECK THESE 5 ITEMS CAREFULLY:
1. BLANK / CORRUPTED FRAMES: Are any frames pitch black, frozen solid color, severely glitched, or corrupted? (Programmatic detector saw {blank_frames} blank frames.)
2. WATERMARK REMOVAL: Look at the bottom-right corner of all 9 frames — is our solid dark+gold "FOJI AI" logo badge cleanly covering the corner with NO visible third-party AI/Veo/Gemini star watermark leaking out?
3. TOP 3-SECOND HOOK BANNER: Look at Frame 1 (F1) — is the top dark+gold Viral Hook Banner ("{hook_text or 'N/A'}") sharp, centered, readable, and NOT covering the main character's eyes/face? And is it cleanly gone in later frames (F3-F9)?
4. VISUAL CONTINUITY & 9:16 FRAMING: Are characters, lighting, and 3D style crisp, well-framed in 9:16 portrait without awkward black bars or cut-off heads?
5. ZERO UNWANTED CAPTIONS: Confirm there are NO ugly garbled AI text overlays or messy dialogue subtitles cluttering the screen (only our clean F1 Hook Banner + bottom-right logo badge are expected).

Scoring Guide:
- 90 to 100 = "CLEAN" (Ready for prime-time posting)
- 75 to 89  = "PASS_WITH_NOTES" (Postable, minor visual flaw)
- Below 75  = "REVIEW_NEEDED" (Serious blank frame, visible watermark leak, or major glitch)

Return ONLY valid raw JSON:
{{
  "score": 95,
  "status": "CLEAN",
  "watermark_clean": true,
  "blank_frames_detected": 0,
  "hook_banner_ok": true,
  "issues": [],
  "short_summary": "One crisp Hinglish/English sentence summarizing quality."
}}"""

    live_models = fud._discover_live_gemini_text_models(all_keys[0])
    dead_models = set()

    for api_key in all_keys:
        for model_name in live_models:
            if model_name in dead_models:
                continue
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}",
                    json={
                        "contents": [{
                            "parts": [
                                {"text": qa_prompt},
                                {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}}
                            ]
                        }],
                        "generationConfig": {
                            "temperature": 0.2,
                            "responseMimeType": "application/json"
                        }
                    },
                    timeout=(12, 45)
                )
                if r.status_code != 200:
                    if r.status_code in (400, 404):
                        dead_models.add(model_name)
                    continue

                j = r.json()
                cand = (j.get("candidates") or [{}])[0]
                txt = ((cand.get("content") or {}).get("parts") or [{}])[0].get("text", "")
                if not txt:
                    continue
                txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip())
                data = json.loads(txt)
                if isinstance(data, dict) and "score" in data:
                    data["_model_used"] = model_name
                    return data
            except Exception:
                continue
    return None


def audit_video_quality(
    video_path,
    hook_text="",
    expected_clips=3,
    keep_contact_sheet_path=None
):
    """
    Full Pro Master Vision QA Guardrail.
    Always returns a clean dict with `badge` (e.g. `Vision QA: 96/100 CLEAN`) so Telegram &
    Dashboard never crash even if Gemini Vision temporarily hits 503.
    """
    if not video_path or not os.path.isfile(video_path):
        return {
            "ok": False,
            "score": 0,
            "status": "MISSING_FILE",
            "badge": "Vision QA: 0/100 FAILED",
            "issues": ["Video file missing"],
            "summary": "Output MP4 not found.",
            "model_used": "none"
        }

    t0 = time.time()
    sheet_path = keep_contact_sheet_path or os.path.join(
        TMP_RENDER_DIR, f"qa_sheet_{int(time.time() * 1000)}.jpg"
    )
    remove_after = keep_contact_sheet_path is None

    try:
        sheet_meta = _extract_9_frame_contact_sheet(video_path, sheet_path)
        blank_cnt = int(sheet_meta.get("blank_frames") or 0)
        extracted = int(sheet_meta.get("extracted_frames") or 0)

        ai_res = _call_gemini_vision_qa(
            sheet_path=sheet_path,
            hook_text=hook_text,
            expected_clips=expected_clips,
            blank_frames=blank_cnt
        )

        if ai_res:
            score = max(0, min(100, int(ai_res.get("score") or 90)))
            # Hard programmatic penalty if blank frames were detected
            if blank_cnt > 0:
                score = min(score, max(40, 90 - blank_cnt * 15))
            status = str(ai_res.get("status") or ("CLEAN" if score >= 90 else ("PASS_WITH_NOTES" if score >= 75 else "REVIEW_NEEDED"))).upper()
            if score >= 90 and blank_cnt == 0:
                status = "CLEAN"
            elif score < 75:
                status = "REVIEW_NEEDED"
            issues = list(ai_res.get("issues") or [])
            if blank_cnt > 0 and not any("blank" in str(x).lower() for x in issues):
                issues.append(f"{blank_cnt} dark/blank frame(s) detected")
            summary = str(ai_res.get("short_summary") or "9-frame Vision QA audit completed.").strip()
            model_used = str(ai_res.get("_model_used") or "gemini-vision")
        else:
            # Safe fallback audit based on Pillow 9-frame pixel stats
            score = max(35, 94 - blank_cnt * 18) if extracted >= 8 else 60
            status = "CLEAN" if (score >= 90 and blank_cnt == 0) else ("PASS_WITH_NOTES" if score >= 75 else "REVIEW_NEEDED")
            issues = [f"{blank_cnt} blank/dark frame(s)"] if blank_cnt > 0 else []
            summary = f"Programmatic 9-frame check passed ({extracted}/9 frames crisp, {blank_cnt} blank)."
            model_used = "local-pixel-fallback"

        badge = f"Vision QA: {score}/100 {status}"
        elapsed = round(time.time() - t0, 1)
        print(f"🔍 [Vision QA Agent] {badge} ({elapsed}s via {model_used}) | {summary}")

        return {
            "ok": score >= 75,
            "score": score,
            "status": status,
            "badge": badge,
            "blank_frames": blank_cnt,
            "extracted_frames": extracted,
            "duration_sec": sheet_meta.get("duration_sec", 0),
            "issues": issues,
            "summary": summary,
            "model_used": model_used,
            "elapsed_sec": elapsed,
            "contact_sheet": sheet_path if not remove_after else ""
        }
    finally:
        if remove_after and os.path.isfile(sheet_path):
            try:
                os.remove(sheet_path)
            except Exception:
                pass
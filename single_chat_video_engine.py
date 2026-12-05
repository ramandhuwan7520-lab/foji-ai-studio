"""
SINGLE-CHAT PERSISTENT GEMINI VIDEO ENGINE (PRO v3)
- 1 Chrome Launch + 1 Account #1 Login -> All scenes in the EXACT SAME Gemini chat.
- Smart Error Guard:
    * Limit / Quota error -> Immediate clean abort.
    * Any other transient error -> Stay in same chat, wait 35s, retry same prompt (max 2 retries).
- Smart Duration Detector:
    * Checks final video duration via FFmpeg/ffprobe.
    * If final video > 11.5s -> returns ONLY that single extended video for FFmpeg final edit.
    * If final video <= 11.5s -> returns all scene clips in order for FFmpeg stitch + final edit.
- Keeps `gemini_bot.py` 100% untouched by importing its battle-tested helpers directly.
"""
import os
import re
import time
import shutil
import subprocess
import gemini_bot as gb

LIMIT_ERROR_KEYWORDS = (
    "daily limit",
    "limit reached",
    "reached your limit",
    "create video not active",
    "quota",
    "try again tomorrow",
    "too many video",
    "generation limit",
    "video limit",
    "out of video",
)

TRANSIENT_ERROR_KEYWORDS = (
    "something went wrong",
    "high traffic",
    "couldn't generate",
    "unable to generate",
    "can't generate",
    "cannot generate",
    "try again",
    "error occurred",
    "went wrong",
    "violates",
    "policy",
)


def _is_limit_error(text):
    low = str(text or "").lower()
    return any(k in low for k in LIMIT_ERROR_KEYWORDS)


def _is_transient_reply_error(text):
    low = str(text or "").lower()
    return any(k in low for k in TRANSIENT_ERROR_KEYWORDS)


def probe_video_duration_sec(video_path):
    """Returns video duration in seconds using ffprobe or imageio-ffmpeg fallback."""
    if not video_path or not os.path.isfile(video_path):
        return 0.0
    # 1. Try ffprobe
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", video_path
            ],
            stderr=subprocess.DEVNULL,
            timeout=15
        ).decode("utf-8", "ignore").strip()
        if out:
            return float(out)
    except Exception:
        pass
    # 2. Fallback: ffmpeg -i stderr parse (works with imageio-ffmpeg too)
    ff_bin = shutil.which("ffmpeg")
    if not ff_bin:
        try:
            import imageio_ffmpeg
            ff_bin = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ff_bin = None
    if ff_bin:
        try:
            res = subprocess.run(
                [ff_bin, "-i", video_path],
                capture_output=True, text=True, timeout=15
            )
            m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr or "")
            if m:
                return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        except Exception:
            pass
    return 0.0


def _wait_for_new_video_in_same_chat(driver, seen_video_urls, max_wait_sec=300):
    """
    Polls the current Gemini chat for a newly generated <video> URL not in `seen_video_urls`.
    Returns (status, video_url, dl_btn, reply_text) where status in:
      'ok', 'limit', 'retryable_error', 'timeout'
    """
    start_ts = time.time()
    stable_idle_checks = 0
    last_reply = ""
    while (time.time() - start_ts) < max_wait_sec:
        time.sleep(5)
        st = gb.get_gemini_reply_and_video_status(driver, seen_video_urls) or {}
        new_urls = [u for u in (st.get("new_video_urls") or []) if u and u not in seen_video_urls]
        reply_txt = str(st.get("screen_reply_text") or "").strip()
        is_gen = bool(st.get("is_generating"))
        if reply_txt:
            last_reply = reply_txt

        if new_urls:
            return "ok", new_urls[-1], st.get("download_btn"), reply_txt

        if _is_limit_error(reply_txt):
            return "limit", "", None, reply_txt

        if not is_gen and _is_transient_reply_error(reply_txt):
            stable_idle_checks += 1
            if stable_idle_checks >= 2:
                return "retryable_error", "", None, reply_txt
        elif not is_gen and (time.time() - start_ts) > 45:
            stable_idle_checks += 1
            if stable_idle_checks >= 4:
                return "retryable_error", "", None, last_reply or "Generation stopped without video"
        else:
            stable_idle_checks = 0

    return "timeout", "", None, last_reply or "Video generation timed out"


def _send_followup_scene_in_same_chat(driver, foji_img, fojan_img, scene_prompt):
    """Sends Scene 2 / Scene 3 inside the EXACT SAME active Gemini chat."""
    try:
        gb.dismiss_any_agree_or_consent_popup(driver)
    except Exception:
        pass

    # Attach character reference images in the same chat
    if foji_img and os.path.isfile(foji_img):
        try:
            gb.inject_character_files_into_gemini(driver, foji_img, fojan_img)
            time.sleep(2.5)
        except Exception:
            try:
                gb.paste_character_images_directly_into_prompt(driver, foji_img, fojan_img)
                time.sleep(2.5)
            except Exception:
                pass

    # Fill prompt box & click Send
    gb.fill_gemini_prompt_box_and_verify(driver, scene_prompt)
    time.sleep(1.2)
    gb.click_gemini_send_button_strictly(driver)


def run_single_chat_scenes(
    scene_prompts,
    foji_img,
    fojan_img,
    out_dir,
    telemetry_cb=None,
    log_cb=None,
    max_retries_per_scene=2,
):
    """
    Runs all scenes in ONE persistent Gemini chat (Account #1 ONLY).
    Returns dict:
      {
        "ok": True/False,
        "mode": "extended_single" | "multi_clip_stitch",
        "clips": [list of verified mp4 paths],
        "final_duration": float,
        "abort_reason": "" | "limit" | "error",
        "error": str
      }
    """
    os.makedirs(out_dir, exist_ok=True)
    raw_dl_dir = os.path.abspath(out_dir)
    total_scenes = len(scene_prompts)

    def _log(msg):
        print(f"🎬 [Single-Chat] {msg}", flush=True)
        if log_cb:
            try:
                log_cb(msg)
            except Exception:
                pass

    def _tel(step_num, title, detail, pct):
        if telemetry_cb:
            try:
                telemetry_cb(step_num, title, detail, pct)
            except Exception:
                pass

    driver = None
    downloaded_clips = []
    seen_video_urls = set()

    try:
        _tel(1, "Single-Chat Login (Acc #1)", "Opening 1 persistent Gemini session for all scenes...", 10)
        _log("Launching Chrome & signing into Gemini (Account #1 — 1 login for all scenes)...")
        driver = gb.launch_resilient_chrome_session(raw_dl_dir, start_blank=True)
        gb.install_file_dialog_blocker(driver)
        gb.inject_cookies_and_open_gemini(driver, skip_cookie_inject=False)
        time.sleep(3)
        gb.dismiss_any_agree_or_consent_popup(driver)

        if not gb.is_gemini_truly_signed_in(driver):
            try:
                gb._auto_handle_google_password_screen_if_shown(driver, account_slot=1)
                time.sleep(3)
            except Exception:
                pass

        for idx, prompt_text in enumerate(scene_prompts, start=1):
            step_map = min(idx + 1, 5)
            base_pct = 15 + int(((idx - 1) / max(total_scenes, 1)) * 55)
            _tel(step_map, f"Scene {idx}/{total_scenes} (Same Chat)", f"Generating Scene {idx} in persistent Gemini chat...", base_pct)
            _log(f"Starting Scene {idx}/{total_scenes} in the same Gemini chat...")

            scene_ok = False
            last_err = ""

            for attempt in range(1, max_retries_per_scene + 2):
                if attempt > 1:
                    _log(f"Scene {idx} retry {attempt - 1}/{max_retries_per_scene} in SAME chat (waiting 35s)...")
                    _tel(step_map, f"Scene {idx}/{total_scenes} Retry", f"Transient error -> retrying same prompt in same chat...", base_pct + 5)
                    time.sleep(35)

                try:
                    if idx == 1 and attempt == 1:
                        # Scene 1 uses the locked 13-step Veo setup (selects Create Video + chars + prompt + send)
                        gb.execute_locked_13_step_gemini_pipeline(driver, foji_img, fojan_img, prompt_text)
                    else:
                        # Check limit before follow-up if possible, then send in the SAME chat
                        try:
                            lim_check = gb.verify_create_video_selected_or_detect_limit(driver)
                            if isinstance(lim_check, str) and _is_limit_error(lim_check):
                                return {
                                    "ok": False, "mode": "aborted", "clips": downloaded_clips,
                                    "final_duration": 0.0, "abort_reason": "limit",
                                    "error": f"Gemini Veo limit reached before Scene {idx}: {lim_check}"
                                }
                        except Exception:
                            pass
                        _send_followup_scene_in_same_chat(driver, foji_img, fojan_img, prompt_text)
                except Exception as e_send:
                    last_err = str(e_send)
                    if _is_limit_error(last_err):
                        _log(f"🛑 LIMIT REACHED on Scene {idx}: {last_err} -> Aborting immediately!")
                        return {
                            "ok": False, "mode": "aborted", "clips": downloaded_clips,
                            "final_duration": 0.0, "abort_reason": "limit", "error": last_err
                        }
                    _log(f"⚠️ Scene {idx} send issue (non-limit): {last_err[:140]}")
                    continue

                # Wait for the new video in this same chat
                status, new_url, dl_btn, reply_txt = _wait_for_new_video_in_same_chat(driver, seen_video_urls, max_wait_sec=300)

                if status == "limit":
                    _log(f"🛑 LIMIT REACHED on Scene {idx}: {reply_txt[:160]} -> Aborting immediately!")
                    return {
                        "ok": False, "mode": "aborted", "clips": downloaded_clips,
                        "final_duration": 0.0, "abort_reason": "limit", "error": reply_txt
                    }

                if status != "ok" or not new_url:
                    last_err = f"{status}: {reply_txt[:160]}"
                    _log(f"⚠️ Scene {idx} failed ({last_err}) -> will retry in SAME chat.")
                    continue

                seen_video_urls.add(new_url)
                clip_out = os.path.join(raw_dl_dir, f"scene_{idx:02d}_{int(time.time())}.mp4")
                existing_mp4s = {f for f in os.listdir(raw_dl_dir) if f.endswith(".mp4")}
                _log(f"Scene {idx} ready! Downloading clip to {os.path.basename(clip_out)}...")

                dl_ok = False
                try:
                    res_dl = gb.execute_step13_download_video(
                        driver, dl_btn, new_url, raw_dl_dir, existing_mp4s, clip_out
                    )
                    if os.path.isfile(clip_out) and os.path.getsize(clip_out) > 150_000:
                        dl_ok = True
                    elif isinstance(res_dl, str) and os.path.isfile(res_dl) and os.path.getsize(res_dl) > 150_000:
                        shutil.copy2(res_dl, clip_out)
                        dl_ok = True
                except Exception as e_dl:
                    last_err = f"Download error: {e_dl}"

                if dl_ok:
                    dur = probe_video_duration_sec(clip_out)
                    downloaded_clips.append(clip_out)
                    _log(f"✅ Scene {idx}/{total_scenes} downloaded ({dur:.1f}s)!")
                    scene_ok = True
                    break
                else:
                    _log(f"⚠️ Scene {idx} download failed ({last_err}) -> retrying in SAME chat.")

            if not scene_ok:
                return {
                    "ok": False, "mode": "error", "clips": downloaded_clips,
                    "final_duration": 0.0, "abort_reason": "error",
                    "error": f"Scene {idx}/{total_scenes} failed after retries: {last_err}"
                }

        # Smart Duration Check on the LAST generated video
        last_clip = downloaded_clips[-1]
        last_dur = probe_video_duration_sec(last_clip)
        if last_dur > 11.5:
            _log(f"🌟 SMART DURATION CHECK: Last video is {last_dur:.1f}s (>11.5s) -> Using ONLY this single extended video for FFmpeg!")
            return {
                "ok": True,
                "mode": "extended_single",
                "clips": [last_clip],
                "final_duration": last_dur,
                "abort_reason": "",
                "error": ""
            }
        else:
            _log(f"🎞️ SMART DURATION CHECK: Last video is {last_dur:.1f}s (<=11.5s) -> Stitching all {len(downloaded_clips)} clips via FFmpeg!")
            return {
                "ok": True,
                "mode": "multi_clip_stitch",
                "clips": downloaded_clips,
                "final_duration": sum(probe_video_duration_sec(c) for c in downloaded_clips),
                "abort_reason": "",
                "error": ""
            }

    finally:
        if driver is not None:
            try:
                gb.save_all_browser_cookies_via_cdp(driver, force_save=True)
            except Exception:
                pass
            try:
                driver.quit()
            except Exception:
                pass

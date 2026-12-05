# SINGLE-CHAT PERSISTENT GEMINI VIDEO ENGINE (PRO v3.2 — ANTI-DUPLICATE + STRICT COUNT + TG SNAPSHOTS)
import os
import re
import glob
import time
import shutil
import hashlib
import subprocess
import gemini_bot as gb

LIMIT_ERROR_KEYWORDS = (
    "limit:",
    "daily limit",
    "limit reached",
    "reached your limit",
    "reached your video generation limit",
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


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(131072), b""):
            h.update(chunk)
    return h.hexdigest()


def probe_video_duration_sec(video_path):
    if not video_path or not os.path.isfile(video_path):
        return 0.0
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", video_path,
            ],
            stderr=subprocess.DEVNULL,
            timeout=15,
        ).decode("utf-8", "ignore").strip()
        if out:
            return float(out)
    except Exception:
        pass
    ff_bin = shutil.which("ffmpeg")
    if not ff_bin:
        try:
            import imageio_ffmpeg
            ff_bin = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ff_bin = None
    if ff_bin:
        try:
            res = subprocess.run([ff_bin, "-i", video_path], capture_output=True, text=True, timeout=15)
            m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr or "")
            if m:
                return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        except Exception:
            pass
    return 0.0


def _snapshot_dom_video_state(driver):
    """Counts exact <video> elements & model response turns currently in Gemini chat."""
    js = """
    const vids = Array.from(document.querySelectorAll('video')).map(v => {
        const s = (v.currentSrc || v.src || (v.querySelector('source') ? v.querySelector('source').src : '') || '').trim();
        return { src: s, ready: v.readyState || 0, dur: Number(v.duration || 0) };
    }).filter(x => x.src.length > 0);
    const turns = document.querySelectorAll('model-response, .model-response-text, message-content, [data-message-author-role="model"]').length;
    const latestTurn = document.querySelectorAll('model-response');
    let latestTurnHasVideo = false;
    let latestTurnVideoSrc = '';
    if (latestTurn.length > 0) {
        const lastEl = latestTurn[latestTurn.length - 1];
        const lv = lastEl.querySelector('video');
        if (lv) {
            const s = (lv.currentSrc || lv.src || (lv.querySelector('source') ? lv.querySelector('source').src : '') || '').trim();
            if (s) {
                latestTurnHasVideo = true;
                latestTurnVideoSrc = s;
            }
        }
    }
    return {
        video_count: vids.length,
        video_srcs: vids.map(x => x.src),
        latest_video_src: vids.length ? vids[vids.length - 1].src : '',
        latest_video_ready: vids.length ? vids[vids.length - 1].ready : 0,
        turn_count: turns,
        model_response_count: latestTurn.length,
        latest_turn_has_video: latestTurnHasVideo,
        latest_turn_video_src: latestTurnVideoSrc
    };
    """
    try:
        res = driver.execute_script(js)
        if isinstance(res, dict):
            return res
    except Exception:
        pass
    return {
        "video_count": 0, "video_srcs": [], "latest_video_src": "",
        "latest_video_ready": 0, "turn_count": 0, "model_response_count": 0,
        "latest_turn_has_video": False, "latest_turn_video_src": ""
    }


def _wait_for_strictly_new_video_in_same_chat(
    driver,
    prev_video_count,
    prev_model_resp_count,
    seen_video_urls,
    min_wait_sec=25,
    max_wait_sec=320,
):
    """
    Waits STRICTLY for a genuinely NEW video card created AFTER the latest prompt:
      1) Enforces minimum 25s render wait (never grabs stale clip at t=5s).
      2) Requires EITHER `video_count > prev_video_count` OR a brand-new `model-response`
         turn (`model_response_count > prev_model_resp_count`) that contains a `<video>`.
      3) Always returns the LATEST `<video>` URL (never an older clip!).
    """
    start_ts = time.time()
    stable_idle_checks = 0
    last_reply = ""

    while (time.time() - start_ts) < max_wait_sec:
        time.sleep(5)
        elapsed = time.time() - start_ts

        dom = _snapshot_dom_video_state(driver)
        st = gb.get_gemini_reply_and_video_status(driver, seen_video_urls) or {}
        reply_txt = str(st.get("screen_reply_text") or "").strip()
        is_gen = bool(st.get("is_generating"))
        if reply_txt:
            last_reply = reply_txt

        # Immediate limit check
        if _is_limit_error(reply_txt):
            return "limit", "", None, reply_txt
        try:
            vc = gb.verify_create_video_selected_or_detect_limit(driver)
            if isinstance(vc, str) and vc.startswith("LIMIT:"):
                return "limit", "", None, vc
        except Exception:
            pass

        # Gate 1: Never accept a video before min_wait_sec (prevents stale Clip 1 re-render grab!)
        if elapsed < min_wait_sec:
            continue

        # Gate 2: Strictly require NEW <video> element count OR new model-response turn containing a video
        v_count = int(dom.get("video_count") or 0)
        mr_count = int(dom.get("model_response_count") or 0)
        has_strictly_more_videos = (v_count > prev_video_count)
        has_new_turn_video = (mr_count > prev_model_resp_count) and bool(dom.get("latest_turn_has_video"))

        if has_strictly_more_videos or has_new_turn_video:
            candidate_url = dom.get("latest_turn_video_src") or dom.get("latest_video_src") or ""
            if candidate_url:
                # Give video card 4s to stabilize overlay/download controls cleanly
                time.sleep(4)
                st_fresh = gb.get_gemini_reply_and_video_status(driver, seen_video_urls) or {}
                return "ok", candidate_url, st_fresh.get("download_btn"), reply_txt

        # Gate 3: Non-limit error / stopped rendering check (only after 45s)
        if not is_gen and _is_transient_reply_error(reply_txt) and elapsed > 30:
            stable_idle_checks += 1
            if stable_idle_checks >= 2:
                return "retryable_error", "", None, reply_txt
        elif not is_gen and elapsed > 65:
            stable_idle_checks += 1
            if stable_idle_checks >= 5:
                return "retryable_error", "", None, last_reply or "Generation stopped without new video"
        else:
            stable_idle_checks = 0

    return "timeout", "", None, last_reply or "Video generation timed out"


def _send_telegram_scene_snapshot(driver, scene_idx, total_scenes, step_num, pct, note):
    """Sends a live Telegram chat screenshot confirming Scene N prompt was sent."""
    try:
        if hasattr(gb, "broadcast_live_step_snapshot"):
            gb.broadcast_live_step_snapshot(
                driver,
                step_num,
                f"🚀 Scene {scene_idx}/{total_scenes} Prompt Sent (Same Chat)",
                note,
                pct,
                send_telegram=True,
            )
    except Exception as e:
        print(f"⚠️ [Single-Chat] Telegram snapshot note: {e}", flush=True)


def _send_followup_scene_in_same_chat(driver, foji_img, fojan_img, scene_prompt, scene_idx, total_scenes, step_num, pct):
    try:
        gb.dismiss_any_agree_or_consent_popup(driver)
    except Exception:
        pass

    vc = "NOT_YET"
    try:
        vc = str(gb.verify_create_video_selected_or_detect_limit(driver) or "NOT_YET")
    except Exception:
        vc = "NOT_YET"

    if vc.startswith("LIMIT:"):
        raise RuntimeError(vc)

    if vc == "OK":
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
        if not gb.fill_gemini_prompt_box_and_verify(driver, scene_prompt):
            raise RuntimeError(f"Could not fill Scene {scene_idx} prompt in same chat.")
        time.sleep(1.2)
        gb.dismiss_any_agree_or_consent_popup(driver)
        gb.click_gemini_send_button_strictly(driver)
        time.sleep(3.0)
        _send_telegram_scene_snapshot(
            driver, scene_idx, total_scenes, step_num, pct,
            f"Scene {scene_idx}/{total_scenes} sent in SAME Gemini chat — waiting for NEW video render..."
        )
    else:
        # Re-select Create Video + 9:16 inside the SAME open chat
        gb.execute_locked_13_step_gemini_pipeline(driver, foji_img, fojan_img, scene_prompt)
        time.sleep(2.0)
        gb.dismiss_any_agree_or_consent_popup(driver)
        # Always send a clearly labeled Scene N/Total screenshot to Telegram
        _send_telegram_scene_snapshot(
            driver, scene_idx, total_scenes, step_num, pct,
            f"Scene {scene_idx}/{total_scenes} Video Mode active & sent in SAME chat — rendering..."
        )


def run_single_chat_scenes(
    scene_prompts,
    foji_img,
    fojan_img,
    out_dir,
    telemetry_cb=None,
    log_cb=None,
    max_retries_per_scene=2,
):
    os.makedirs(out_dir, exist_ok=True)
    raw_dl_dir = os.path.abspath(out_dir)
    total_scenes = len(scene_prompts)

    if (not foji_img or not os.path.isfile(foji_img)) and hasattr(gb, "find_image"):
        foji_img = gb.find_image("foji")
    if fojan_img is not None and (not os.path.isfile(fojan_img)) and hasattr(gb, "find_image"):
        fojan_img = gb.find_image("fojan")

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
    chrome_proc = None
    downloaded_clips = []
    downloaded_hashes = set()
    seen_video_urls = set()

    try:
        gb._ACTIVE_COOKIE_ACCOUNT_SLOT = 1
        _tel(1, "Single-Chat Login (Acc #1)", "Opening 1 persistent Gemini session for all scenes...", 10)
        _log(f"Launching Chrome & signing into Gemini (Acc #1 | foji={bool(foji_img)}, fojan={bool(fojan_img)})...")

        launched = gb.launch_resilient_chrome_session(raw_dl_dir, start_blank=True)
        if isinstance(launched, tuple):
            driver, chrome_proc = launched[0], launched[1]
        else:
            driver, chrome_proc = launched, None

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

        init_dom = _snapshot_dom_video_state(driver)
        seen_video_urls.update(init_dom.get("video_srcs") or [])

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
                    _tel(step_map, f"Scene {idx}/{total_scenes} Retry", "Retrying same prompt in same chat...", base_pct + 5)
                    time.sleep(35)

                # Snapshot EXACT DOM counts BEFORE sending this scene's prompt!
                pre_dom = _snapshot_dom_video_state(driver)
                prev_v_count = int(pre_dom.get("video_count") or 0)
                prev_mr_count = int(pre_dom.get("model_response_count") or 0)
                seen_video_urls.update(pre_dom.get("video_srcs") or [])
                _log(f"Scene {idx} baseline DOM -> videos={prev_v_count}, model_turns={prev_mr_count}")

                try:
                    if idx == 1 and attempt == 1:
                        gb.execute_locked_13_step_gemini_pipeline(driver, foji_img, fojan_img, prompt_text)
                        time.sleep(2.0)
                        gb.dismiss_any_agree_or_consent_popup(driver)
                    else:
                        _send_followup_scene_in_same_chat(
                            driver, foji_img, fojan_img, prompt_text,
                            idx, total_scenes, step_map, base_pct + 8
                        )
                except Exception as e_send:
                    last_err = str(e_send)
                    if _is_limit_error(last_err):
                        _log(f"🛑 LIMIT REACHED on Scene {idx}: {last_err} -> Aborting immediately!")
                        return {
                            "ok": False, "mode": "aborted", "clips": downloaded_clips,
                            "final_duration": 0.0, "abort_reason": "limit", "error": last_err,
                        }
                    _log(f"⚠️ Scene {idx} send issue (non-limit): {last_err[:150]}")
                    continue

                # STRICT WAIT: Only accept a genuinely NEW video card created after this prompt!
                status, new_url, dl_btn, reply_txt = _wait_for_strictly_new_video_in_same_chat(
                    driver,
                    prev_video_count=prev_v_count,
                    prev_model_resp_count=prev_mr_count,
                    seen_video_urls=seen_video_urls,
                    min_wait_sec=25,
                    max_wait_sec=320,
                )

                if status == "limit":
                    _log(f"🛑 LIMIT REACHED on Scene {idx}: {reply_txt[:160]} -> Aborting immediately!")
                    return {
                        "ok": False, "mode": "aborted", "clips": downloaded_clips,
                        "final_duration": 0.0, "abort_reason": "limit", "error": reply_txt,
                    }

                if status != "ok" or not new_url:
                    last_err = f"{status}: {reply_txt[:160]}"
                    _log(f"⚠️ Scene {idx} failed ({last_err}) -> will retry in SAME chat.")
                    continue

                seen_video_urls.add(new_url)
                clip_out = os.path.join(raw_dl_dir, f"scene_{idx:02d}_{int(time.time())}.mp4")
                existing_mp4s = set(glob.glob(os.path.join(raw_dl_dir, "*.mp4")))
                _log(f"Scene {idx} NEW video confirmed in DOM! Downloading strictly latest clip -> {os.path.basename(clip_out)}...")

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
                    else:
                        new_files = [
                            p for p in glob.glob(os.path.join(raw_dl_dir, "*.mp4"))
                            if p not in existing_mp4s and os.path.getsize(p) > 150_000
                        ]
                        if new_files:
                            newest = max(new_files, key=os.path.getmtime)
                            shutil.copy2(newest, clip_out)
                            dl_ok = True
                except Exception as e_dl:
                    last_err = f"Download error: {e_dl}"

                if dl_ok:
                    # ANTI-DUPLICATE SHA-256 SHIELD: Never allow Clip N to be an exact copy of Clip 1..N-1!
                    c_hash = _file_sha256(clip_out)
                    if c_hash in downloaded_hashes:
                        _log(f"🛡️ DUPLICATE CLIP BLOCKED on Scene {idx}! Downloaded file matched previous clip hash ({c_hash[:10]}). Removing & retrying!")
                        try:
                            os.remove(clip_out)
                        except Exception:
                            pass
                        last_err = "Duplicate clip hash detected (stale previous clip)"
                        continue

                    dur = probe_video_duration_sec(clip_out)
                    downloaded_hashes.add(c_hash)
                    downloaded_clips.append(clip_out)
                    _log(f"✅ Scene {idx}/{total_scenes} UNIQUE clip verified ({dur:.1f}s | sha={c_hash[:8]})!")
                    scene_ok = True
                    break
                else:
                    _log(f"⚠️ Scene {idx} download failed ({last_err}) -> retrying in SAME chat.")

            if not scene_ok:
                return {
                    "ok": False, "mode": "error", "clips": downloaded_clips,
                    "final_duration": 0.0, "abort_reason": "error",
                    "error": f"Scene {idx}/{total_scenes} failed after retries: {last_err}",
                }

        # SMART DURATION CHECK ON FINAL VIDEO (Scene 3 / Last Clip)
        last_clip = downloaded_clips[-1]
        last_dur = probe_video_duration_sec(last_clip)
        if last_dur > 11.5:
            _log(f"🌟 SMART DURATION CHECK: Final video is {last_dur:.1f}s (>11.5s) -> Using ONLY this single extended video for FFmpeg!")
            return {
                "ok": True,
                "mode": "extended_single",
                "clips": [last_clip],
                "final_duration": last_dur,
                "abort_reason": "",
                "error": "",
            }
        else:
            _log(f"🎞️ SMART DURATION CHECK: Final video is {last_dur:.1f}s (<=11.5s) -> Stitching Scene 1 -> Scene 2 -> Scene {len(downloaded_clips)} in exact order!")
            return {
                "ok": True,
                "mode": "multi_clip_stitch",
                "clips": downloaded_clips,
                "final_duration": sum(probe_video_duration_sec(c) for c in downloaded_clips),
                "abort_reason": "",
                "error": "",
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
        if chrome_proc is not None:
            try:
                chrome_proc.terminate()
            except Exception:
                pass

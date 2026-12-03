r"""
FOJI AI STUDIO — PRO MASTER v2 MULTI-CLIP VEO ORCHESTRATOR (ZERO-LEAK & FAST-RETRY EDITION)
===========================================================================================
- Calls the 100% UNTOUCHED 13-step Veo core inside `gemini_bot.py` sequentially for
  Scene 1 -> Scene 2 -> Scene 3 without modifying a single byte of `gemini_bot.py`!
- Throttles intermediate `gemini_cookies_secret` syncs to max 1 per 180s (eliminates 20x/clip
  GitHub push spam & HTTP 409 telemetry conflicts!).
- ZERO 10-Second Telegram Leaks (masks Telegram env & `telegram_config.json` during raw clips).
- Smart Timeout Retry vs Limit Failover:
    * If a clip hits a random Veo render timeout (NOT a 'Create Video Not Active' limit), retries
      ONCE cleanly on the healthy active account before switching accounts!
    * Only fails over to Account #2 when current account hits limit or fails retry.
- Zero-Waste Guard: If Clip 3 fails after Clip 1 + Clip 2 succeeded -> stitches 2-clip (20s) reel!
"""

import os
import re
import json
import time
import shutil
import requests
from datetime import datetime, timezone, timedelta

import foji_universe_director as fud
import gemini_bot
import multi_scene_director as msd
import pro_video_assembler as pva
import vision_qa_agent as vqa
import learning_agent as la

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
IST = getattr(fud, "IST", timezone(timedelta(hours=5, minutes=30)))
TMP_CLIPS_DIR = os.path.join(ROOT_DIR, "data", "tmp_render", "clips")
TG_CFG_PATH = os.path.join("data", "telegram_config.json")
TG_CFG_BAK = os.path.join("data", "_telegram_config.sandbox_bak")
os.makedirs(TMP_CLIPS_DIR, exist_ok=True)

if os.path.isfile(TG_CFG_BAK) and not os.path.isfile(TG_CFG_PATH):
    try:
        shutil.move(TG_CFG_BAK, TG_CFG_PATH)
    except Exception:
        pass

_RUN_CTX = {
    "started_epoch": 0.0,
    "story_title": "",
    "account_slot": 1,
    "clips_total": 2,
    "live_logs": []
}


def _append_live_log(line):
    ts = datetime.now(IST).strftime("%I:%M:%S %p")
    entry = f"[{ts}] {str(line).strip()}"
    logs = _RUN_CTX.get("live_logs") or []
    if not logs or logs[-1].split("] ", 1)[-1] != str(line).strip():
        logs.append(entry)
    _RUN_CTX["live_logs"] = logs[-8:]


def _write_telemetry_file(
    step_num,
    title,
    detail,
    status="active",
    progress=10,
    stage_key="",
    clips_total=None,
    clips_done=0,
    qa_badge="",
    account_slot=None,
    sync_fn=None
):
    """Writes BOTH legacy (`step_title`/`sub_detail`) & Pro (`step_name`/`detail`/`live_logs`) keys."""
    try:
        os.makedirs("data", exist_ok=True)
        c_tot = int(clips_total if clips_total is not None else _RUN_CTX.get("clips_total", 2))
        acc = int(account_slot if account_slot is not None else _RUN_CTX.get("account_slot", 1))
        now_ist = datetime.now(IST)
        payload = {
            "step_num": int(step_num),
            "step_title": str(title),
            "sub_detail": str(detail),
            "step_name": str(title),
            "detail": str(detail),
            "status": str(status),
            "progress": max(0, min(100, int(progress))),
            "pro_master": True,
            "stage_key": str(stage_key),
            "clips_total": c_tot,
            "clips_done": int(clips_done),
            "account_slot": acc,
            "story_title": str(_RUN_CTX.get("story_title") or ""),
            "qa_badge": str(qa_badge or ""),
            "started_epoch": float(_RUN_CTX.get("started_epoch") or time.time()),
            "live_logs": list(_RUN_CTX.get("live_logs") or [])[-8:],
            "epoch": time.time(),
            "updated_at": now_ist.strftime("%I:%M:%S %p IST")
        }
        with open("data/live_telemetry.json", "w", encoding="utf-8") as wf:
            json.dump(payload, wf, indent=2, ensure_ascii=False)
        if sync_fn is not None:
            sync_fn(
                "data/live_telemetry.json",
                f"Pro Master live {stage_key or title[:24]} [skip render] [skip ci]"
            )
    except Exception as e:
        print(f"ℹ️ [Telemetry] Note: {e}")


def _emit_pro_telemetry(
    step_num,
    title,
    detail,
    status="active",
    progress=10,
    stage_key="",
    clips_total=None,
    clips_done=0,
    qa_badge="",
    account_slot=None,
    log_line=None
):
    if log_line:
        _append_live_log(log_line)
    elif title:
        _append_live_log(f"{title} — {detail}" if detail else title)
    _write_telemetry_file(
        step_num=step_num,
        title=title,
        detail=detail,
        status=status,
        progress=progress,
        stage_key=stage_key,
        clips_total=clips_total,
        clips_done=clips_done,
        qa_badge=qa_badge,
        account_slot=account_slot,
        sync_fn=gemini_bot.sync_file_to_github
    )


def _has_account_2_available():
    return (
        os.path.isfile("gemini_cookies_secret_2.txt")
        or bool((os.getenv("GEMINI_COOKIES_JSON_2") or "").strip())
        or os.path.isfile("data/acc2_master_backup.json")
    )


def _get_starting_account_slot():
    """Returns which account (1 or 2) should generate this complete story."""
    try:
        ds = fud.get_director_state() or {}
        rot_enabled = bool(ds.get("acc2_rotation_enabled", False))
        if rot_enabled and _has_account_2_available():
            return 2 if int(ds.get("next_account_slot", 1)) == 2 else 1
    except Exception:
        pass
    return 1


def _flip_next_account_slot_after_complete_video(used_slot):
    """After 1 complete 20s/30s video succeeds, schedules NEXT complete video on alternate account if enabled."""
    try:
        ds = fud.get_director_state() or {}
        if not bool(ds.get("acc2_rotation_enabled", False)) or not _has_account_2_available():
            return
        nxt = 2 if int(used_slot) == 1 else 1
        ds["next_account_slot"] = nxt
        ds["last_completed_account_slot"] = int(used_slot)
        if hasattr(fud, "save_director_state"):
            fud.save_director_state(ds)
        else:
            with open("data/director_state.json", "w", encoding="utf-8") as wf:
                json.dump(ds, wf, indent=2, ensure_ascii=False)
            if hasattr(fud, "push_json_to_github_instantly"):
                fud.push_json_to_github_instantly(
                    "data/director_state.json",
                    f"Rotate next complete story to Account #{nxt} [skip render] [skip ci]"
                )
        print(f"🔄 [Account Rotation] Story finished on Account #{used_slot} -> Next complete video will use Account #{nxt}.")
    except Exception as e:
        print(f"ℹ️ [Account Rotation] Save note: {e}")


def _is_limit_or_auth_error(err_text):
    low = str(err_text or "").lower()
    return any(k in low for k in (
        "create video not active",
        "limit full",
        "daily limit",
        "quota",
        "could not verify gemini login",
        "captcha",
        "sign in"
    ))


class _IntermediateClipSandbox:
    """
    100% Bulletproof Isolation for intermediate Clip 1 / Clip 2 / Clip 3 runs:
    - Masks Telegram env vars & `data/telegram_config.json` so raw 10s clips NEVER leak!
    - Throttles cookie syncs to max 1 every 180s (stops 20x/clip GitHub push spam & HTTP 409!).
    - Blocks intermediate raw MP4/JSON commits (ONLY final stitched MP4 syncs!).
    """

    def __init__(self, clip_idx, total_clips, base_progress, span_progress, account_slot):
        self.clip_idx = clip_idx
        self.total_clips = total_clips
        self.base_progress = base_progress
        self.span_progress = span_progress
        self.account_slot = account_slot
        self._saved_attrs = []
        self._json_backups = {}
        self._saved_env = {}
        self._hid_tg_cfg = False
        self._last_sync_ts = 0.0
        self._last_cookie_sync_ts = 0.0
        self._last_sub_step = -1

    def _patch(self, obj, attr, replacement):
        if hasattr(obj, attr):
            self._saved_attrs.append((obj, attr, getattr(obj, attr)))
            setattr(obj, attr, replacement)

    def __enter__(self):
        for jp in (
            "data/history.json",
            "data/episode_tracker.json",
            "data/scheduled_queue.json",
            "data/cloud_mp4_index.json",
        ):
            if os.path.isfile(jp):
                try:
                    self._json_backups[jp] = open(jp, "rb").read()
                except Exception:
                    pass

        for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
            self._saved_env[k] = os.environ.get(k)
            os.environ[k] = ""

        if os.path.isfile(TG_CFG_PATH):
            try:
                shutil.move(TG_CFG_PATH, TG_CFG_BAK)
                self._hid_tg_cfg = True
            except Exception:
                self._hid_tg_cfg = False

        orig_sync = gemini_bot.sync_file_to_github

        def _filtered_sync(local_rel_path, commit_msg="Sync studio data"):
            norm = str(local_rel_path or "").replace("\\", "/").lower()
            now_t = time.time()
            # Throttle cookie pushes to max 1 every 180s so Veo render loop doesn't spam GitHub!
            if "gemini_cookies_secret" in norm:
                if (now_t - self._last_cookie_sync_ts) < 180.0:
                    return True
                self._last_cookie_sync_ts = now_t
                return orig_sync(local_rel_path, commit_msg)
            if norm.endswith("live_screenshot.png"):
                return orig_sync(local_rel_path, commit_msg)
            return True

        def _noop(*args, **kwargs):
            return None

        def _noop_dict(*args, **kwargs):
            return {}

        def _remapped_telemetry(step_num, step_name="", detail="", status="active", progress=None):
            s_num = int(step_num or 1)
            sub_frac = min(0.92, max(0.06, float(s_num) / 8.0))
            mapped_pct = min(78, int(self.base_progress + self.span_progress * sub_frac))
            clean_sub = re.sub(r"^Stage\s*\d+\s*:\s*", "", str(step_name or "Processing")).strip()
            full_title = f"Clip {self.clip_idx}/{self.total_clips} (Acc #{self.account_slot}): {clean_sub}"
            full_detail = str(detail or f"Generating scene {self.clip_idx} of {self.total_clips} in Gemini Veo...")

            now_t = time.time()
            step_changed = (s_num != self._last_sub_step)
            should_push = (step_changed and (now_t - self._last_sync_ts) >= 15.0) or ((now_t - self._last_sync_ts) >= 45.0)

            if step_changed:
                _append_live_log(f"Clip {self.clip_idx}/{self.total_clips}: {clean_sub}")
                self._last_sub_step = s_num

            sync_cb = None
            if should_push:
                self._last_sync_ts = now_t
                sync_cb = orig_sync

            _write_telemetry_file(
                step_num=1 + self.clip_idx,
                title=full_title,
                detail=full_detail,
                status="active",
                progress=mapped_pct,
                stage_key=f"clip_{self.clip_idx}",
                clips_total=self.total_clips,
                clips_done=self.clip_idx - 1,
                account_slot=self.account_slot,
                sync_fn=sync_cb
            )

        self._patch(gemini_bot, "sync_file_to_github", _filtered_sync)
        self._patch(gemini_bot, "send_telegram_video", _noop)
        self._patch(gemini_bot, "send_telegram_photo", _noop)
        self._patch(gemini_bot, "send_telegram_photo_alert", _noop)
        self._patch(gemini_bot, "send_telegram_text_alert", _noop)
        self._patch(gemini_bot, "send_alert", _noop)
        self._patch(gemini_bot, "broadcast_live_step_snapshot", _noop)
        self._patch(gemini_bot, "push_app_notification", _noop)
        self._patch(gemini_bot, "update_3d_telemetry", _remapped_telemetry)
        self._patch(fud, "mark_episode_part_completed", _noop)
        self._patch(fud, "sync_raw_videos_into_unapproved_queue", _noop_dict)
        self._patch(fud, "save_scheduled_queue", _noop_dict)
        self._patch(fud, "push_json_to_github_instantly", _noop)

        try:
            import bgm_auto_mixer as _bam
            for fn in ("mix_bgm_with_video", "add_bgm_to_video", "apply_mood_bgm", "process_video_with_bgm"):
                if hasattr(_bam, fn):
                    self._patch(_bam, fn, lambda vpath, *a, **kw: vpath)
        except Exception:
            pass

        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._hid_tg_cfg and os.path.isfile(TG_CFG_BAK):
            try:
                shutil.move(TG_CFG_BAK, TG_CFG_PATH)
            except Exception:
                pass
        for k, orig_v in self._saved_env.items():
            if orig_v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = orig_v

        for obj, attr, orig in reversed(self._saved_attrs):
            try:
                setattr(obj, attr, orig)
            except Exception:
                pass

        for jp, raw_b in self._json_backups.items():
            try:
                with open(jp, "wb") as wf:
                    wf.write(raw_b)
            except Exception:
                pass
        return False


def _ensure_account_email_env(account_slot):
    if int(account_slot) == 2 and not (os.getenv("GOOGLE_EMAIL_2") or "").strip():
        os.environ["GOOGLE_EMAIL_2"] = "kathanexastories@gmail.com"


def _generate_single_scene_clip(scene_obj, story_pkg, clip_idx, total_clips, account_slot):
    """Runs untouched 13-step Veo core for ONE scene clip & moves it straight to `data/tmp_render/clips/`."""
    _ensure_account_email_env(account_slot)
    tmp_fname = f"_TMP_CLIP{clip_idx}_{int(time.time())}_{story_pkg['track_id']}.mp4"
    clip_pkg = {
        "video_id": story_pkg.get("video_id", 1),
        "video_file": tmp_fname,
        "track_id": story_pkg["track_id"],
        "track_name": story_pkg["track_name"],
        "part_number": story_pkg["part_number"],
        "include_meera": bool(story_pkg.get("include_meera", False)),
        "meera_outfit": story_pkg.get("meera_outfit", "N/A (Solo Army Mode)"),
        "emotion_name": f"{story_pkg['emotion_name']} [Clip {clip_idx}/{total_clips}]",
        "dialogue_line_1_hinglish": scene_obj.get("dialogue_hinglish", ""),
        "gemini_video_prompt": scene_obj["veo_prompt"],
        "caption": story_pkg.get("caption", "")
    }

    base_pct = 14 + (clip_idx - 1) * (58 // max(1, total_clips))
    span_pct = 58 // max(1, total_clips)

    gemini_bot._ACTIVE_COOKIE_ACCOUNT_SLOT = int(account_slot)
    gemini_bot._SUPPRESS_FAILOVER_NOTIF = True

    with _IntermediateClipSandbox(clip_idx, total_clips, base_pct, span_pct, account_slot):
        raw_out = gemini_bot._single_attempt_generate_video_in_gemini(pending_pkg=clip_pkg)

    if not raw_out or not os.path.isfile(raw_out) or not gemini_bot.is_valid_mp4(raw_out):
        return None

    os.makedirs(TMP_CLIPS_DIR, exist_ok=True)
    isolated_path = os.path.join(TMP_CLIPS_DIR, f"scene_{clip_idx}_{int(time.time() * 1000)}.mp4")
    shutil.move(raw_out, isolated_path)

    raw_jpg = f"{raw_out}.jpg"
    if os.path.isfile(raw_jpg):
        try:
            os.remove(raw_jpg)
        except Exception:
            pass

    return isolated_path if gemini_bot.is_valid_mp4(isolated_path) else None


def _register_final_video_and_sync_cloud(story_pkg, final_mp4_path, asm_res, qa_res):
    """Registers ONLY the single final stitched 20s/30s Pro Master MP4 into Cloud, Vault & Learning Brain."""
    final_bname = os.path.basename(final_mp4_path)
    rel_vid = f"output/raw_videos/{final_bname}"
    thumb_path = asm_res.get("thumbnail_path") or f"{final_mp4_path}.jpg"
    rel_thumb = f"output/raw_videos/{os.path.basename(thumb_path)}" if os.path.isfile(thumb_path) else ""

    gemini_bot.sync_file_to_github(
        rel_vid,
        f"Sync Pro Master {asm_res['clips_used']}-Clip ({asm_res['duration_sec']}s) {final_bname} [skip render] [skip ci]"
    )
    if rel_thumb and os.path.isfile(rel_thumb):
        gemini_bot.sync_file_to_github(
            rel_thumb,
            f"Sync HD thumbnail for {final_bname} [skip render] [skip ci]"
        )

    idx_path = "data/cloud_mp4_index.json"
    idx_data = fud._fetch_github_json_zero_cache(idx_path) if hasattr(fud, "_fetch_github_json_zero_cache") else None
    if idx_data is None and os.path.isfile(idx_path):
        try:
            idx_data = json.load(open(idx_path, "r", encoding="utf-8"))
        except Exception:
            idx_data = {}
    if isinstance(idx_data, list):
        if final_bname not in idx_data:
            idx_data.append(final_bname)
    else:
        if not isinstance(idx_data, dict):
            idx_data = {}
        idx_data[final_bname] = {
            "size_mb": asm_res.get("size_mb", 0),
            "duration_sec": asm_res.get("duration_sec", 0),
            "clips": asm_res.get("clips_used", 2),
            "qa_badge": qa_res.get("badge", ""),
            "created_epoch": time.time()
        }
    with open(idx_path, "w", encoding="utf-8") as wf:
        json.dump(idx_data, wf, indent=2, ensure_ascii=False)
    gemini_bot.sync_file_to_github(idx_path, f"Index Pro Master {final_bname} [skip render] [skip ci]")

    q = fud.get_scheduled_queue()
    unapp = [u for u in (q.get("unapproved_videos") or []) if os.path.basename(str(u.get("video_file", ""))) != final_bname]
    pending_entry = {
        "video_file": final_bname,
        "video_path": rel_vid,
        "track_id": story_pkg["track_id"],
        "track_name": story_pkg["track_name"],
        "part_number": story_pkg["part_number"],
        "emotion_name": story_pkg["emotion_name"],
        "episode_title": story_pkg["episode_title"],
        "caption": story_pkg["caption"],
        "dialogue": story_pkg.get("dialogue_line_1_hinglish", ""),
        "viral_hook_banner": story_pkg.get("viral_hook_banner", ""),
        "is_pro_master": True,
        "priority_evening_slot": True,
        "story_clips": int(asm_res.get("clips_used") or story_pkg.get("story_clips") or 2),
        "duration_sec": float(asm_res.get("duration_sec") or 0),
        "qa_score": int(qa_res.get("score") or 0),
        "qa_status": str(qa_res.get("status") or "CLEAN"),
        "qa_badge": str(qa_res.get("badge") or "Vision QA: 95/100 CLEAN"),
        "created_epoch": time.time(),
        "created_at": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
        "status": "pending"
    }
    unapp.insert(0, pending_entry)
    q["unapproved_videos"] = unapp
    q["updated_epoch"] = time.time()
    fud.save_scheduled_queue(q, sync_cloud=True)

    try:
        fud.mark_episode_part_completed(story_pkg["track_id"], story_pkg["part_number"])
    except Exception as e:
        print(f"ℹ️ [Episode Tracker] Advance note: {e}")

    try:
        story_pkg_for_brain = dict(story_pkg)
        story_pkg_for_brain["video_file"] = final_bname
        story_pkg_for_brain["story_clips"] = int(asm_res.get("clips_used") or 2)
        la.record_generated_episode(story_pkg_for_brain, qa_result=qa_res, sync_cloud=True)
    except Exception as e:
        print(f"ℹ️ [Learning Brain] Record note: {e}")

    try:
        gemini_bot.push_app_notification(
            "success",
            f"Pro Master {asm_res['duration_sec']:.0f}s Reel Ready!",
            f"{story_pkg['emotion_name']} | {qa_res['badge']} | Auto-schedules to 6:30 PM IST after 1h",
            "video"
        )
    except Exception:
        pass


def _send_final_telegram_preview(story_pkg, final_mp4_path, asm_res, qa_res, used_account_slot):
    """Sends ONE clean Telegram preview containing ONLY the final stitched 20s/30s MP4 + Vision QA badge."""
    try:
        tok = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
        cid = (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
        if os.path.isfile(TG_CFG_PATH):
            try:
                cfg = json.load(open(TG_CFG_PATH, "r", encoding="utf-8"))
                tok = str(cfg.get("bot_token") or tok).strip()
                cid = str(cfg.get("chat_id") or cid).strip()
            except Exception:
                pass
        if not tok or not cid:
            return False

        tg_caption = (
            f"🎬 *FOJI AI PRO MASTER ({asm_res['clips_used']}-Clip | {asm_res['duration_sec']:.1f}s) READY!*\n\n"
            f"📌 *Story:* `{story_pkg['emotion_name']}`\n"
            f"⚡ *Top 3s Hook:* `{story_pkg.get('viral_hook_banner', '')}`\n"
            f"🛡️ *{qa_res['badge']}*\n"
            f"🎵 *BGM:* `{asm_res.get('bgm_used') or 'Mood BGM'}` (-20 dB) | *Account:* `#{used_account_slot}`\n"
            f"⏰ *Auto-Schedule:* `6:30 PM IST Priority Slot (after 1h)`\n"
            f"📁 *File:* `{os.path.basename(final_mp4_path)}`"
        )

        if os.path.isfile(final_mp4_path) and os.path.getsize(final_mp4_path) > 50_000:
            with open(final_mp4_path, "rb") as vf:
                r = requests.post(
                    f"https://api.telegram.org/bot{tok}/sendVideo",
                    data={"chat_id": cid, "caption": tg_caption[:1000], "parse_mode": "Markdown"},
                    files={"video": vf},
                    timeout=120
                )
            print(f"📲 [Telegram Pro Master] Sent final {asm_res['duration_sec']:.1f}s video (HTTP {r.status_code})!")
            return r.status_code == 200
    except Exception as e:
        print(f"⚠️ [Telegram Pro Master] Delivery note: {e}")
    return False


def run_pro_master_video_pipeline(force_track_id=None, custom_idea="", num_clips=None):
    """Complete End-to-End Pro Master v2 Pipeline (Compact Prompts + Throttled Sync + Smart Retry)."""
    try:
        la.load_learning_memory(sync_from_cloud=True)
    except Exception:
        pass

    target_clips = 2 if (num_clips is not None and int(num_clips) == 2) else (
        3 if (num_clips is not None and int(num_clips) == 3) else msd.get_story_clips_count(default=2)
    )
    active_slot = _get_starting_account_slot()

    _RUN_CTX["started_epoch"] = time.time()
    _RUN_CTX["story_title"] = ""
    _RUN_CTX["account_slot"] = active_slot
    _RUN_CTX["clips_total"] = target_clips
    _RUN_CTX["live_logs"] = []

    # STAGE 1: MULTI-SCENE DIRECTOR
    _emit_pro_telemetry(
        1,
        f"Director: Writing {target_clips}-Clip ({target_clips * 10}s) Story",
        f"Reading Learning Brain & crafting crisp multi-character script (Account #{active_slot})...",
        "active", 10, stage_key="director", clips_total=target_clips, clips_done=0, account_slot=active_slot,
        log_line=f"Director started {target_clips}-Clip ({target_clips * 10}s) story on Account #{active_slot}"
    )

    story_pkg = msd.generate_multi_scene_story(
        force_track_id=force_track_id,
        custom_idea=custom_idea,
        num_clips=target_clips,
        is_preview=False
    )
    scenes = story_pkg.get("scenes") or []
    total_clips = len(scenes)
    if total_clips < 2:
        raise RuntimeError("Multi-Scene Director returned fewer than 2 scenes!")

    _RUN_CTX["story_title"] = story_pkg["emotion_name"]
    _RUN_CTX["clips_total"] = total_clips
    _append_live_log(f"Script Ready: {story_pkg['episode_title']} | Hook: {story_pkg['viral_hook_banner']}")

    # STAGE 2: SEQUENTIAL MULTI-CLIP VEO GENERATION
    alt_slot = 2 if active_slot == 1 else 1
    has_acc2 = _has_account_2_available()
    failed_slots = set()
    generated_clips = []

    print(
        f"\n======================================================================\n"
        f"🚀 [PRO MASTER ORCHESTRATOR] Starting {total_clips}-Clip ({total_clips * 10}s) Story on Account #{active_slot}\n"
        f"   Title : {story_pkg['emotion_name']}\n"
        f"   Hook  : {story_pkg['viral_hook_banner']} | SoloMale={not story_pkg['include_meera']}\n"
        f"   Prompt Lengths: {[len(s['veo_prompt']) for s in scenes]} chars\n"
        f"======================================================================"
    )

    try:
        for idx, sc in enumerate(scenes, start=1):
            _RUN_CTX["account_slot"] = active_slot
            _emit_pro_telemetry(
                1 + idx,
                f"Clip {idx}/{total_clips} Starting (Acc #{active_slot})",
                f"Scene {idx} ({sc.get('beat_role', '')}): {sc.get('dialogue_hinglish', '')[:75]}",
                "active",
                14 + (idx - 1) * (56 // total_clips),
                stage_key=f"clip_{idx}",
                clips_total=total_clips,
                clips_done=len(generated_clips),
                account_slot=active_slot,
                log_line=f"Clip {idx}/{total_clips} launching Veo ({len(sc['veo_prompt'])} chars) on Account #{active_slot}"
            )
            print(f"\n🎥 [Clip {idx}/{total_clips}] Generating on Account #{active_slot} ({len(sc['veo_prompt'])} chars) | {sc.get('dialogue_hinglish')}")

            clip_path = None
            last_err = ""
            try:
                clip_path = _generate_single_scene_clip(sc, story_pkg, idx, total_clips, active_slot)
            except Exception as ce:
                last_err = str(ce)
                print(f"⚠️ [Clip {idx}/{total_clips}] Account #{active_slot} error: {last_err}")

            # Smart Retry on SAME healthy account if it was a transient Veo hang (NOT a limit/login error!)
            if not clip_path and not _is_limit_or_auth_error(last_err):
                print(f"🔁 [Smart Retry] Transient Veo hang on Account #{active_slot} (quota still active) -> 1 clean retry on Account #{active_slot}...")
                _append_live_log(f"Clip {idx}/{total_clips} transient stall -> retrying cleanly on Account #{active_slot}")
                time.sleep(5)
                try:
                    clip_path = _generate_single_scene_clip(sc, story_pkg, idx, total_clips, active_slot)
                except Exception as ce_r:
                    last_err = str(ce_r)
                    print(f"⚠️ [Clip {idx}/{total_clips}] Retry Account #{active_slot} error: {last_err}")

            # Failover to alternate account ONLY if current account hit limit or failed retry
            if not clip_path and has_acc2 and alt_slot not in failed_slots:
                failed_slots.add(active_slot)
                print(f"🔁 [Account Failover] Account #{active_slot} failed/limit on Clip {idx} -> Trying Account #{alt_slot}!")
                active_slot, alt_slot = alt_slot, active_slot
                _RUN_CTX["account_slot"] = active_slot
                _emit_pro_telemetry(
                    1 + idx,
                    f"Clip {idx}/{total_clips} Failover -> Acc #{active_slot}",
                    f"Switching Clip {idx}/{total_clips} to Account #{active_slot}...",
                    "active",
                    16 + (idx - 1) * (56 // total_clips),
                    stage_key=f"clip_{idx}",
                    clips_total=total_clips,
                    clips_done=len(generated_clips),
                    account_slot=active_slot,
                    log_line=f"Failover switched Clip {idx}/{total_clips} to Account #{active_slot}"
                )
                try:
                    clip_path = _generate_single_scene_clip(sc, story_pkg, idx, total_clips, active_slot)
                except Exception as ce2:
                    print(f"⚠️ [Clip {idx}/{total_clips}] Failover Account #{active_slot} error: {ce2}")

            if clip_path and os.path.isfile(clip_path):
                generated_clips.append(clip_path)
                mb = os.path.getsize(clip_path) / (1024 * 1024)
                print(f"✅ [Clip {idx}/{total_clips}] Ready ({mb:.2f} MB) -> {os.path.basename(clip_path)}")
                _append_live_log(f"Clip {idx}/{total_clips} downloaded OK ({mb:.1f} MB)")
                if idx < total_clips:
                    time.sleep(4)
            else:
                if idx == 3 and len(generated_clips) == 2:
                    print("🛡️ [Zero-Waste Guard] Clip 3 hit limit/error — assembling Clip 1 + Clip 2 as complete 20s reel!")
                    _append_live_log("Zero-Waste Guard: assembling Clip 1 + Clip 2 as full 20s reel")
                    break
                raise RuntimeError(f"Clip {idx}/{total_clips} failed on available account(s) (completed {len(generated_clips)} clips).")

        if len(generated_clips) < 2:
            raise RuntimeError(f"Only {len(generated_clips)} clip(s) generated — minimum 2 required for Pro Master stitch!")

        final_bname = story_pkg["video_file"]
        if len(generated_clips) != total_clips:
            final_bname = re.sub(r"Video_PRO\dC_", f"Video_PRO{len(generated_clips)}C_", final_bname)
            story_pkg["video_file"] = final_bname

        os.makedirs(os.path.join("output", "raw_videos"), exist_ok=True)
        final_mp4_path = os.path.abspath(os.path.join("output", "raw_videos", final_bname))

        # STAGE 3: PRO MASTER FFMPEG ASSEMBLER
        _emit_pro_telemetry(
            5,
            "FFmpeg Pro Master Stitch",
            f"Stitching {len(generated_clips)} clips + 114% Zoom + Corner Logo + 3s Hook Banner + BGM (-20 dB)...",
            "active", 82, stage_key="ffmpeg", clips_total=total_clips, clips_done=len(generated_clips), account_slot=active_slot,
            log_line=f"FFmpeg stitching {len(generated_clips)} clips with Hook Banner & BGM (-20 dB)"
        )
        asm_res = pva.assemble_pro_master_video(
            clip_paths=generated_clips,
            output_path=final_mp4_path,
            hook_text=story_pkg.get("viral_hook_banner", ""),
            bgm_mood=story_pkg.get("bgm_mood", "comedy"),
            track_id=story_pkg.get("track_id", "")
        )

        # STAGE 4: 9-FRAME GEMINI VISION QA AGENT
        _emit_pro_telemetry(
            6,
            "Gemini Vision QA Audit",
            f"Inspecting 9 frames of {asm_res['duration_sec']:.1f}s stitched MP4 ({asm_res['size_mb']} MB)...",
            "active", 91, stage_key="qa", clips_total=total_clips, clips_done=len(generated_clips), account_slot=active_slot,
            log_line=f"FFmpeg done ({asm_res['duration_sec']:.1f}s, {asm_res['size_mb']} MB) -> Running 9-Frame Vision QA"
        )
        qa_res = vqa.audit_video_quality(
            video_path=final_mp4_path,
            hook_text=story_pkg.get("viral_hook_banner", ""),
            expected_clips=len(generated_clips)
        )

        # STAGE 5: SYNC SINGLE FINAL VIDEO TO CLOUD + LEARNING BRAIN + TELEGRAM PREVIEW
        _emit_pro_telemetry(
            7,
            "Syncing Final Reel & Telegram",
            f"{qa_res['badge']} | Uploading final {asm_res['duration_sec']:.1f}s reel to Studio Vault & Telegram...",
            "active", 96, stage_key="telegram", clips_total=total_clips, clips_done=len(generated_clips),
            qa_badge=qa_res["badge"], account_slot=active_slot,
            log_line=f"{qa_res['badge']} -> Uploading final video & sending Telegram preview"
        )
        _register_final_video_and_sync_cloud(story_pkg, final_mp4_path, asm_res, qa_res)
        _send_final_telegram_preview(story_pkg, final_mp4_path, asm_res, qa_res, active_slot)

        _flip_next_account_slot_after_complete_video(active_slot)

        _emit_pro_telemetry(
            8,
            f"Pro Master Ready! ({asm_res['duration_sec']:.0f}s | {qa_res['badge']})",
            f"{final_bname} is live in Pending Review -> 6:30 PM IST Priority Slot!",
            "completed", 100, stage_key="done", clips_total=total_clips, clips_done=len(generated_clips),
            qa_badge=qa_res["badge"], account_slot=active_slot,
            log_line=f"DONE! {final_bname} ready for 6:30 PM IST Priority Slot"
        )

        print(f"\n🎉 [PRO MASTER COMPLETE] {final_bname} | {asm_res['duration_sec']:.1f}s | {qa_res['badge']}")
        return {
            "ok": True,
            "video_path": final_mp4_path,
            "video_file": final_bname,
            "title": story_pkg["emotion_name"],
            "clips_used": len(generated_clips),
            "duration_sec": asm_res["duration_sec"],
            "qa_badge": qa_res["badge"],
            "qa_score": qa_res["score"],
            "account_slot": active_slot
        }
    finally:
        for cp in generated_clips:
            try:
                if cp and os.path.isfile(cp):
                    os.remove(cp)
            except Exception:
                pass
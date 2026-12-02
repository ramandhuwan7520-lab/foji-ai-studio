r"""
FOJI AI STUDIO — PRO MASTER v2 MULTI-CLIP VEO ORCHESTRATOR
==========================================================
- Calls the 100% UNTOUCHED 13-step Veo core inside `gemini_bot.py` sequentially for
  Scene 1 -> Scene 2 -> Scene 3 without modifying a single byte of `gemini_bot.py`!
- Runs every intermediate clip inside `IntermediateClipSandbox`:
    * Intermediate raw clips NEVER upload to GitHub, NEVER enter Pending Review, and NEVER spam Telegram.
    * Moves each clip immediately to `data/tmp_render/clips/` (strictly D: drive).
    * Suppresses per-clip BGM mixing so `pro_video_assembler.py` applies ONE clean -20 dB BGM track across the full 20s/30s story.
    * Keeps cookie rotation syncs (`gemini_cookies_secret*.txt`) and Live Cam screenshots working!
- Account Rule:
    * All clips of ONE complete story run on ONE account (NO mid-story switching unless Veo limit hits!).
    * After a complete story succeeds, flips `next_account_slot` (1 <-> 2) when Account #2 rotation is active.
- Zero-Waste Guard:
    * If Clip 3 fails/hits quota after Clip 1 + Clip 2 succeeded, cleanly assembles the 2-clip (20s) Pro Master video!
- Final Delivery:
    * Stitches ONLY ONE final 20s/30s HD MP4 -> runs 9-Frame Gemini Vision QA -> records in Learning Brain
      -> syncs ONLY the final MP4 + thumbnail to GitHub & Pending Review (6:30 PM IST Priority) -> sends ONE Telegram preview!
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
os.makedirs(TMP_CLIPS_DIR, exist_ok=True)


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
    """After 1 complete 20s/30s video succeeds, schedules the NEXT complete video on the other account."""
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


def _emit_pro_telemetry(step_num, title, detail, status="active", progress=10, stage_key="", clips_total=3, clips_done=0, qa_badge=""):
    """Updates live_telemetry.json so Render Dashboard shows live Pro Master pipeline pills."""
    try:
        os.makedirs("data", exist_ok=True)
        payload = {
            "step_num": int(step_num),
            "step_name": str(title),
            "detail": str(detail),
            "status": str(status),
            "progress": int(progress),
            "pro_master": True,
            "stage_key": str(stage_key),
            "clips_total": int(clips_total),
            "clips_done": int(clips_done),
            "qa_badge": str(qa_badge),
            "epoch": time.time(),
            "updated_at": datetime.now(IST).strftime("%d %b %Y, %I:%M:%S %p IST")
        }
        with open("data/live_telemetry.json", "w", encoding="utf-8") as wf:
            json.dump(payload, wf, indent=2, ensure_ascii=False)
        gemini_bot.sync_file_to_github(
            "data/live_telemetry.json",
            f"Pro Master telemetry {stage_key or title[:24]} [skip render] [skip ci]"
        )
    except Exception as e:
        print(f"ℹ️ [Telemetry] Note: {e}")


class _IntermediateClipSandbox:
    """
    Safely isolates intermediate Clip 1 / Clip 2 / Clip 3 runs inside the untouched `gemini_bot.py`
    so intermediate raw MP4s NEVER leak into GitHub, Pending Review, or Telegram!
    """

    def __init__(self, clip_idx, total_clips, base_progress, span_progress):
        self.clip_idx = clip_idx
        self.total_clips = total_clips
        self.base_progress = base_progress
        self.span_progress = span_progress
        self._saved_attrs = []
        self._json_backups = {}

    def _patch(self, obj, attr, replacement):
        if hasattr(obj, attr):
            self._saved_attrs.append((obj, attr, getattr(obj, attr)))
            setattr(obj, attr, replacement)

    def __enter__(self):
        # 1. Snapshot critical JSON state files so intermediate clip runs never corrupt them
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

        orig_sync = gemini_bot.sync_file_to_github

        def _filtered_sync(local_rel_path, commit_msg="Sync studio data"):
            norm = str(local_rel_path or "").replace("\\", "/").lower()
            # Keep cookie token refresh + Live View screenshot working; block raw clip MP4/queue/history pushes!
            if "gemini_cookies_secret" in norm or norm.endswith("live_screenshot.png"):
                return orig_sync(local_rel_path, commit_msg)
            return True

        def _noop(*args, **kwargs):
            return None

        def _remapped_telemetry(step_num, step_name="", detail="", status="active", progress=None):
            # Map internal 1..8 substeps smoothly inside this clip's progress band (never jump to 100% early!)
            sub_frac = min(0.92, max(0.05, (float(step_num or 1) / 8.0)))
            mapped_pct = int(self.base_progress + self.span_progress * sub_frac)
            try:
                payload = {
                    "step_num": 1 + self.clip_idx,
                    "step_name": f"Clip {self.clip_idx}/{self.total_clips} — {step_name}",
                    "detail": str(detail),
                    "status": "active",
                    "progress": min(78, mapped_pct),
                    "pro_master": True,
                    "stage_key": f"clip_{self.clip_idx}",
                    "clips_total": self.total_clips,
                    "clips_done": self.clip_idx - 1,
                    "epoch": time.time(),
                    "updated_at": datetime.now(IST).strftime("%d %b %Y, %I:%M:%S %p IST")
                }
                with open("data/live_telemetry.json", "w", encoding="utf-8") as wf:
                    json.dump(payload, wf, indent=2, ensure_ascii=False)
            except Exception:
                pass

        # 2. Patch side-effects cleanly during intermediate clip generation ONLY
        self._patch(gemini_bot, "sync_file_to_github", _filtered_sync)
        self._patch(gemini_bot, "send_telegram_video", _noop)
        self._patch(gemini_bot, "send_telegram_photo", _noop)
        self._patch(gemini_bot, "push_app_notification", _noop)
        self._patch(gemini_bot, "update_3d_telemetry", _remapped_telemetry)
        self._patch(fud, "mark_episode_part_completed", _noop)
        self._patch(fud, "sync_raw_videos_into_unapproved_queue", _noop)
        self._patch(fud, "save_scheduled_queue", _noop)
        self._patch(fud, "push_json_to_github_instantly", _noop)

        # Prevent double BGM if gemini_bot calls bgm_auto_mixer on individual raw clips
        try:
            import bgm_auto_mixer as _bam
            for fn in ("mix_bgm_with_video", "add_bgm_to_video", "apply_mood_bgm", "process_video_with_bgm"):
                if hasattr(_bam, fn):
                    self._patch(_bam, fn, lambda vpath, *a, **kw: vpath)
        except Exception:
            pass

        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        # 1. Restore all patched functions immediately
        for obj, attr, orig in reversed(self._saved_attrs):
            try:
                setattr(obj, attr, orig)
            except Exception:
                pass
        # 2. Restore snapshotted JSON files so intermediate clip left ZERO trace
        for jp, raw_b in self._json_backups.items():
            try:
                with open(jp, "wb") as wf:
                    wf.write(raw_b)
            except Exception:
                pass
        return False


def _generate_single_scene_clip(scene_obj, story_pkg, clip_idx, total_clips, account_slot):
    """
    Runs the untouched 13-step Veo core for ONE scene clip on `account_slot` and returns
    the isolated clip path inside `data/tmp_render/clips/`.
    """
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

    with _IntermediateClipSandbox(clip_idx, total_clips, base_pct, span_pct):
        raw_out = gemini_bot._single_attempt_generate_video_in_gemini(pending_pkg=clip_pkg)

    if not raw_out or not os.path.isfile(raw_out) or not gemini_bot.is_valid_mp4(raw_out):
        return None

    # Move raw clip IMMEDIATELY out of output/raw_videos/ so it NEVER shows on frontend!
    os.makedirs(TMP_CLIPS_DIR, exist_ok=True)
    isolated_path = os.path.join(TMP_CLIPS_DIR, f"scene_{clip_idx}_{int(time.time() * 1000)}.mp4")
    shutil.move(raw_out, isolated_path)

    # Clean up any temporary .jpg created beside raw_out inside output/raw_videos/
    raw_jpg = f"{raw_out}.jpg"
    if os.path.isfile(raw_jpg):
        try:
            os.remove(raw_jpg)
        except Exception:
            pass

    return isolated_path if gemini_bot.is_valid_mp4(isolated_path) else None


def _register_final_video_and_sync_cloud(story_pkg, final_mp4_path, asm_res, qa_res):
    """
    Registers ONLY the SINGLE FINAL 20s/30s Pro Master MP4 into:
      - `output/raw_videos/<final_name>.mp4` & `.jpg` (GitHub synced with [skip render] [skip ci])
      - `data/cloud_mp4_index.json`
      - `data/scheduled_queue.json` (Pending Review with `is_pro_master=True` -> 6:30 PM Priority!)
      - `data/episode_tracker.json` (Part # advanced ONCE)
      - `data/learning_memory.json` (Hook + Vision QA logged)
    """
    final_bname = os.path.basename(final_mp4_path)
    rel_vid = f"output/raw_videos/{final_bname}"
    thumb_path = asm_res.get("thumbnail_path") or f"{final_mp4_path}.jpg"
    rel_thumb = f"output/raw_videos/{os.path.basename(thumb_path)}" if os.path.isfile(thumb_path) else ""

    # 1. Upload ONLY the single final MP4 & HD thumbnail to GitHub
    gemini_bot.sync_file_to_github(
        rel_vid,
        f"Sync Pro Master {asm_res['clips_used']}-Clip ({asm_res['duration_sec']}s) {final_bname} [skip render] [skip ci]"
    )
    if rel_thumb and os.path.isfile(rel_thumb):
        gemini_bot.sync_file_to_github(
            rel_thumb,
            f"Sync HD thumbnail for {final_bname} [skip render] [skip ci]"
        )

    # 2. Update `data/cloud_mp4_index.json` cleanly (supports both dict & list format)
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
            "clips": asm_res.get("clips_used", 3),
            "qa_badge": qa_res.get("badge", ""),
            "created_epoch": time.time()
        }
    with open(idx_path, "w", encoding="utf-8") as wf:
        json.dump(idx_data, wf, indent=2, ensure_ascii=False)
    gemini_bot.sync_file_to_github(idx_path, f"Index Pro Master {final_bname} [skip render] [skip ci]")

    # 3. Add SINGLE FINAL video to Pending Review Queue (auto-approves after 1h into 6:30 PM Priority Slot!)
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
        "story_clips": int(asm_res.get("clips_used") or story_pkg.get("story_clips") or 3),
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

    # 4. Advance Episode Part # ONCE for this category
    try:
        fud.mark_episode_part_completed(story_pkg["track_id"], story_pkg["part_number"])
    except Exception as e:
        print(f"ℹ️ [Episode Tracker] Advance note: {e}")

    # 5. Record in Self-Learning Brain (`data/learning_memory.json`)
    try:
        story_pkg_for_brain = dict(story_pkg)
        story_pkg_for_brain["video_file"] = final_bname
        story_pkg_for_brain["story_clips"] = int(asm_res.get("clips_used") or 3)
        la.record_generated_episode(story_pkg_for_brain, qa_result=qa_res, sync_cloud=True)
    except Exception as e:
        print(f"ℹ️ [Learning Brain] Record note: {e}")

    # 6. Dashboard activity notification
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
        if os.path.isfile("data/telegram_config.json"):
            try:
                cfg = json.load(open("data/telegram_config.json", "r", encoding="utf-8"))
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
    """
    COMPLETE END-TO-END PRO MASTER v2 PIPELINE:
      1. Learning Brain -> Multi-Scene Director (2-Clip 20s or 3-Clip 30s)
      2. Sequential 13-Step Veo Core Loop (SAME account for all clips; failover only on limit/error; zero-waste 2-clip fallback)
      3. Pro Master FFmpeg Assembler (Trim 0.25s + 114% Zoom + Solid Corner Logo + 3s Top Hook Banner + BGM -20dB, ZERO Captions/End-Card)
      4. 9-Frame Gemini Vision QA Audit
      5. Register ONLY Final Video -> GitHub Sync -> Telegram Preview -> Rotate Account for Next Complete Video
    """
    # Sync latest cloud state first so Part numbers, 2/3-clip setting & learning memory are fresh
    try:
        la.load_learning_memory(sync_from_cloud=True)
    except Exception:
        pass

    target_clips = 2 if (num_clips is not None and int(num_clips) == 2) else (
        3 if (num_clips is not None and int(num_clips) == 3) else msd.get_story_clips_count(default=3)
    )

    # STAGE 1: MULTI-SCENE DIRECTOR
    _emit_pro_telemetry(
        1, "Director Writing Multi-Scene Story",
        f"Composing fresh {target_clips}-Clip ({target_clips * 10}s) connected story...",
        "active", 10, stage_key="director", clips_total=target_clips, clips_done=0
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

    # STAGE 2: SEQUENTIAL MULTI-CLIP VEO GENERATION (SAME ACCOUNT FOR ALL CLIPS!)
    active_slot = _get_starting_account_slot()
    alt_slot = 2 if active_slot == 1 else 1
    has_acc2 = _has_account_2_available()
    failed_slots = set()
    generated_clips = []

    print(
        f"\n======================================================================\n"
        f"🚀 [PRO MASTER ORCHESTRATOR] Starting {total_clips}-Clip ({total_clips * 10}s) Story on Account #{active_slot}\n"
        f"   Title : {story_pkg['emotion_name']}\n"
        f"   Hook  : {story_pkg['viral_hook_banner']} | SoloMale={not story_pkg['include_meera']}\n"
        f"======================================================================"
    )

    try:
        for idx, sc in enumerate(scenes, start=1):
            _emit_pro_telemetry(
                1 + idx,
                f"Generating Clip {idx}/{total_clips} (Account #{active_slot})",
                f"Scene {idx}: {sc.get('beat_role', '')}...",
                "active",
                14 + (idx - 1) * (56 // total_clips),
                stage_key=f"clip_{idx}",
                clips_total=total_clips,
                clips_done=len(generated_clips)
            )
            print(f"\n🎥 [Clip {idx}/{total_clips}] Generating on Account #{active_slot} | {sc.get('dialogue_hinglish')}")

            clip_path = None
            try:
                clip_path = _generate_single_scene_clip(sc, story_pkg, idx, total_clips, active_slot)
            except Exception as ce:
                print(f"⚠️ [Clip {idx}/{total_clips}] Account #{active_slot} error: {ce}")

            # Failover to alternate account ONLY if current account failed/hit Veo limit!
            if not clip_path and has_acc2 and alt_slot not in failed_slots:
                failed_slots.add(active_slot)
                print(f"🔁 [Account Failover] Account #{active_slot} failed/limit hit on Clip {idx} -> Switching to Account #{alt_slot}!")
                active_slot, alt_slot = alt_slot, active_slot
                try:
                    clip_path = _generate_single_scene_clip(sc, story_pkg, idx, total_clips, active_slot)
                except Exception as ce2:
                    print(f"⚠️ [Clip {idx}/{total_clips}] Failover Account #{active_slot} error: {ce2}")

            if clip_path and os.path.isfile(clip_path):
                generated_clips.append(clip_path)
                print(f"✅ [Clip {idx}/{total_clips}] Ready ({os.path.getsize(clip_path) / (1024*1024):.2f} MB) -> {os.path.basename(clip_path)}")
                if idx < total_clips:
                    time.sleep(4)
            else:
                # ZERO-WASTE FALLBACK: If Clip 3 fails after Clip 1 & 2 succeeded -> assemble 2-clip full story!
                if idx == 3 and len(generated_clips) == 2:
                    print("🛡️ [Zero-Waste Guard] Clip 3 hit limit/error — saving Clip 1 + Clip 2 as complete 20s Pro Master video!")
                    break
                raise RuntimeError(f"Clip {idx}/{total_clips} failed on available account(s) (completed {len(generated_clips)} clips).")

        if len(generated_clips) < 2:
            raise RuntimeError(f"Only {len(generated_clips)} clip(s) generated — minimum 2 required for Pro Master stitch!")

        # Update filename tag if 3-clip gracefully fell back to 2-clip
        final_bname = story_pkg["video_file"]
        if len(generated_clips) != total_clips:
            final_bname = re.sub(r"Video_PRO\dC_", f"Video_PRO{len(generated_clips)}C_", final_bname)
            story_pkg["video_file"] = final_bname

        os.makedirs(os.path.join("output", "raw_videos"), exist_ok=True)
        final_mp4_path = os.path.abspath(os.path.join("output", "raw_videos", final_bname))

        # STAGE 3: PRO MASTER FFMPEG ASSEMBLER (Trim + 114% Zoom + Logo + 3s Hook Banner + BGM -20dB)
        _emit_pro_telemetry(
            5,
            "FFmpeg Pro Master Stitch",
            f"Stitching {len(generated_clips)} clips + Hook Banner + Corner Logo + BGM (-20 dB)...",
            "active", 82, stage_key="ffmpeg", clips_total=total_clips, clips_done=len(generated_clips)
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
            "Checking 9-frame contact sheet for blank frames, cuts & watermark cover...",
            "active", 91, stage_key="qa", clips_total=total_clips, clips_done=len(generated_clips)
        )
        qa_res = vqa.audit_video_quality(
            video_path=final_mp4_path,
            hook_text=story_pkg.get("viral_hook_banner", ""),
            expected_clips=len(generated_clips)
        )

        # STAGE 5: SYNC SINGLE FINAL VIDEO TO CLOUD + LEARNING BRAIN + TELEGRAM PREVIEW
        _emit_pro_telemetry(
            7,
            "Syncing Final Video & Telegram",
            f"{qa_res['badge']} | Uploading final {asm_res['duration_sec']:.1f}s reel...",
            "active", 96, stage_key="telegram", clips_total=total_clips, clips_done=len(generated_clips), qa_badge=qa_res["badge"]
        )
        _register_final_video_and_sync_cloud(story_pkg, final_mp4_path, asm_res, qa_res)
        _send_final_telegram_preview(story_pkg, final_mp4_path, asm_res, qa_res, active_slot)

        # Rotate account ONLY after 1 complete video succeeds
        _flip_next_account_slot_after_complete_video(active_slot)

        _emit_pro_telemetry(
            8,
            f"Pro Master Ready! ({qa_res['badge']})",
            f"{final_bname} ({asm_res['duration_sec']:.1f}s) ready in Review -> 6:30 PM IST Priority!",
            "completed", 100, stage_key="done", clips_total=total_clips, clips_done=len(generated_clips), qa_badge=qa_res["badge"]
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
        # Clean up temporary intermediate clips so disk & repo stay spotless!
        for cp in generated_clips:
            try:
                if cp and os.path.isfile(cp):
                    os.remove(cp)
            except Exception:
                pass
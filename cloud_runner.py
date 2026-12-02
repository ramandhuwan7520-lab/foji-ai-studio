# -*- coding: utf-8 -*-
"""
FOJI AI STUDIO — PRO MASTER v2 CLOUD RUNNER (GitHub Actions + Local Trigger)
============================================================================
- Scheduled Runs: Strictly generates 1 complete 20s/30s Pro Master video per session
  (5 sessions/day = 5 solid reels/day -> stays comfortably inside GitHub free minutes!).
- Uses `multi_clip_orchestrator.run_pro_master_video_pipeline()` so ONLY the single final
  stitched 20s/30s MP4 + Vision QA score reaches Dashboard, GitHub, and Telegram!
- Zero changes to locked 13-step Veo core inside `gemini_bot.py`.
"""

import os
import sys
import time
import json

if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import foji_universe_director as fud
import gemini_bot
import multi_clip_orchestrator as mco


if __name__ == "__main__":
    event_name = (os.getenv("GITHUB_EVENT_NAME", "") or "").strip().lower()
    raw_cnt = (os.getenv("BATCH_COUNT", "1") or "1").strip()
    cnt = max(1, min(2, int(raw_cnt) if raw_cnt.isdigit() else 1))

    # STRICT GITHUB MINUTES PROTECTION:
    # Scheduled runs ALWAYS produce 1 complete Pro Master 20s/30s reel (5 sessions/day = 5 solid reels/day)
    if event_name == "schedule":
        cnt = 1

    tid = (os.getenv("FORCE_TRACK_ID", "") or "").strip() or None
    idea = (os.getenv("CUSTOM_IDEA", "") or "").strip()
    clips_env = (os.getenv("STORY_CLIPS", "") or "").strip()
    num_clips = int(clips_env) if clips_env in ("2", "3") else None

    completed_videos = 0
    last_err_msg = ""

    for i in range(cnt):
        print(f"\n======================================================================")
        print(f"🎬 [PRO MASTER RUNNER] Starting Complete Multi-Scene Story {i + 1}/{cnt}...")
        print(f"======================================================================")
        try:
            res = mco.run_pro_master_video_pipeline(
                force_track_id=tid,
                custom_idea=(idea if i == 0 else ""),
                num_clips=num_clips
            )
            if res and res.get("ok") and os.path.isfile(res.get("video_path", "")):
                completed_videos += 1
                print(
                    f"✅ [PRO MASTER {i + 1}/{cnt}] SUCCESS: {res['video_file']} "
                    f"({res['duration_sec']}s | {res['qa_badge']})"
                )
        except Exception as e:
            last_err_msg = str(e)
            print(f"⚠️ [PRO MASTER {i + 1}/{cnt}] Error: {e}")

        if i < cnt - 1:
            time.sleep(6)

    # Finalize telemetry & keep repo lightweight (all with [skip render] [skip ci])
    try:
        if completed_videos == 0:
            mco._emit_pro_telemetry(
                0,
                "Pro Master Standby",
                (last_err_msg[:130] if last_err_msg else "No video generated in this run."),
                "error",
                0,
                stage_key="error"
            )
        fud.prune_old_posted_mp4s_keep_repo_light(max_age_days=7)
    except Exception as te:
        print(f"ℹ️ Finalize note: {te}")

    print(f"\n🎉 PRO MASTER RUNNER FINISHED: {completed_videos}/{cnt} complete 20s/30s reel(s) synced!")
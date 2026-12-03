# -*- coding: utf-8 -*-
"""
FOJI AI STUDIO — PRO MASTER v2 CLOUD RUNNER (STRICT 1 PRO VIDEO PER SESSION)
============================================================================
- Strictly produces 1 complete 20s/30s Pro Master video per run (5 sessions/day = 5 solid reels/day).
- Never burns daily Veo quota or GitHub free minutes by looping multiple multi-clip stories in one job.
- Uses `multi_clip_orchestrator.run_pro_master_video_pipeline()` -> ZERO 10s leaks!
"""

import os
import sys
import time

if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import foji_universe_director as fud
import multi_clip_orchestrator as mco


if __name__ == "__main__":
    tid = (os.getenv("FORCE_TRACK_ID", "") or "").strip() or None
    idea = (os.getenv("CUSTOM_IDEA", "") or "").strip()
    clips_env = (os.getenv("STORY_CLIPS", "") or "").strip()
    num_clips = int(clips_env) if clips_env in ("2", "3") else None

    completed_videos = 0
    last_err_msg = ""

    print("\n======================================================================")
    print("🎬 [PRO MASTER RUNNER] Starting 1 Complete 20s/30s Pro Master Video...")
    print("======================================================================")

    try:
        res = mco.run_pro_master_video_pipeline(
            force_track_id=tid,
            custom_idea=idea,
            num_clips=num_clips
        )
        if res and res.get("ok") and os.path.isfile(res.get("video_path", "")):
            completed_videos = 1
            print(
                f"✅ [PRO MASTER SUCCESS] {res['video_file']} "
                f"({res['duration_sec']}s | {res['qa_badge']})"
            )
    except Exception as e:
        last_err_msg = str(e)
        print(f"⚠️ [PRO MASTER ERROR] {e}")

    try:
        if completed_videos == 0:
            mco._emit_pro_telemetry(
                0,
                "Pro Master Standby",
                (last_err_msg[:140] if last_err_msg else "No video generated in this run."),
                "error",
                0,
                stage_key="error"
            )
        fud.prune_old_posted_mp4s_keep_repo_light(max_age_days=7)
    except Exception as te:
        print(f"ℹ️ Finalize note: {te}")

    print(f"\n🎉 PRO MASTER RUNNER FINISHED: {completed_videos}/1 complete Pro Master reel synced!")
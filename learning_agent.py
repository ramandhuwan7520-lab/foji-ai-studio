r"""
FOJI AI STUDIO — PRO MASTER v2 SELF-LEARNING BRAIN (`data/learning_memory.json`)
================================================================================
- Logs every generated reel's opening hook, mode, clip count, dialogue style, and Vision QA score.
- Tracks published timestamps so once a reel crosses 72 hours live, it evaluates performance
  (views, likes, comments, shares) from IG/YouTube analytics to extract:
    * `hit_patterns` (hooks, modes & punch styles to boost/remake)
    * `flop_lessons` (patterns to strictly avoid in future scripts)
- Automatically read by `multi_scene_director.py` before writing every new episode!
- Syncs `data/learning_memory.json` to GitHub with `[skip render] [skip ci]` (zero Render build waste).
"""

import os
import re
import json
import time
import requests
from datetime import datetime, timezone, timedelta

import foji_universe_director as fud

IST = getattr(fud, "IST", timezone(timedelta(hours=5, minutes=30)))
LEARNING_MEMORY_FILE = os.path.join("data", "learning_memory.json")


def _default_memory():
    return {
        "version": "pro_master_v2",
        "updated_at": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
        "updated_epoch": time.time(),
        "total_recorded": 0,
        "episodes_log": [],
        "hit_patterns": [
            {
                "track_id": "",
                "hook": "CHM / Ustad sudden entry twist",
                "lesson": "Start within 1.5s with direct clash or caught-red-handed shock, followed by fast 2-speaker Haryanvi banter and a savage final comeback.",
                "score": 95,
                "added_at": datetime.now(IST).strftime("%d %b %Y")
            }
        ],
        "flop_lessons": [
            {
                "track_id": "",
                "reason": "Slow setup or monologue",
                "lesson": "Never waste the first 3 seconds on slow walking or solo monologue without conflict; never repeat stale plots or cram over 22 words into a 10s scene.",
                "added_at": datetime.now(IST).strftime("%d %b %Y")
            }
        ],
        "mode_stats": {}
    }


def load_learning_memory(sync_from_cloud=False):
    """Loads `data/learning_memory.json` safely, initializing clean defaults if missing."""
    os.makedirs("data", exist_ok=True)
    if sync_from_cloud and hasattr(fud, "_fetch_github_json_zero_cache"):
        try:
            rem = fud._fetch_github_json_zero_cache("data/learning_memory.json")
            if isinstance(rem, dict) and "episodes_log" in rem:
                loc_ep = 0.0
                if os.path.isfile(LEARNING_MEMORY_FILE):
                    try:
                        loc_ep = float(json.load(open(LEARNING_MEMORY_FILE, "r", encoding="utf-8")).get("updated_epoch", 0))
                    except Exception:
                        pass
                if float(rem.get("updated_epoch", 0)) >= loc_ep:
                    with open(LEARNING_MEMORY_FILE, "w", encoding="utf-8") as wf:
                        json.dump(rem, wf, indent=2, ensure_ascii=False)
                    return rem
        except Exception:
            pass

    if os.path.isfile(LEARNING_MEMORY_FILE):
        try:
            data = json.load(open(LEARNING_MEMORY_FILE, "r", encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("episodes_log"), list):
                return data
        except Exception:
            pass

    mem = _default_memory()
    with open(LEARNING_MEMORY_FILE, "w", encoding="utf-8") as wf:
        json.dump(mem, wf, indent=2, ensure_ascii=False)
    return mem


def save_learning_memory(mem, sync_cloud=True, commit_msg="Update self-learning memory"):
    """Persists `data/learning_memory.json` locally and syncs to GitHub with `[skip render] [skip ci]`."""
    os.makedirs("data", exist_ok=True)
    mem["updated_at"] = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
    mem["updated_epoch"] = time.time()
    # Keep file compact & fast
    mem["episodes_log"] = list(mem.get("episodes_log") or [])[-120:]
    mem["hit_patterns"] = list(mem.get("hit_patterns") or [])[-25:]
    mem["flop_lessons"] = list(mem.get("flop_lessons") or [])[-25:]

    with open(LEARNING_MEMORY_FILE, "w", encoding="utf-8") as wf:
        json.dump(mem, wf, indent=2, ensure_ascii=False)

    if sync_cloud and hasattr(fud, "push_json_to_github_instantly"):
        safe_msg = commit_msg if "[skip render]" in commit_msg.lower() else f"{commit_msg} [skip render] [skip ci]"
        try:
            fud.push_json_to_github_instantly("data/learning_memory.json", safe_msg, blocking=False)
        except Exception:
            pass
    return mem


def record_generated_episode(pkg, qa_result=None, sync_cloud=True):
    """Records a newly generated Pro Master episode's hook, mode & QA score into the Learning Brain."""
    if not isinstance(pkg, dict):
        return None

    mem = load_learning_memory(sync_from_cloud=False)
    vf = os.path.basename(str(pkg.get("video_file") or "")).strip()
    if not vf:
        return mem

    tk = str(pkg.get("track_id") or "unknown").strip()
    hook = str(pkg.get("viral_hook_banner") or pkg.get("opening_hook_3s") or "").strip()
    title = str(pkg.get("episode_title") or pkg.get("emotion_name") or vf).strip()
    qa_score = int((qa_result or {}).get("score") or 0)
    qa_status = str((qa_result or {}).get("status") or "PENDING").upper()

    entry = {
        "video_file": vf,
        "track_id": tk,
        "track_name": str(pkg.get("track_name") or tk),
        "part_number": int(pkg.get("part_number") or 0),
        "story_clips": int(pkg.get("story_clips") or 1),
        "episode_title": title[:110],
        "hook_banner": hook[:80],
        "bgm_mood": str(pkg.get("bgm_mood") or ""),
        "dialogue_preview": str(pkg.get("dialogue_line_1_hinglish") or "")[:180],
        "qa_score": qa_score,
        "qa_status": qa_status,
        "created_epoch": time.time(),
        "created_at": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
        "published_epoch": 0.0,
        "ig_media_id": "",
        "yt_video_id": "",
        "analyzed_72h": False,
        "views_72h": 0,
        "likes_72h": 0,
        "comments_72h": 0,
        "verdict": "pending"
    }

    # Replace existing record for same filename or append
    logs = [e for e in (mem.get("episodes_log") or []) if e.get("video_file") != vf]
    logs.append(entry)
    mem["episodes_log"] = logs
    mem["total_recorded"] = max(int(mem.get("total_recorded") or 0) + 1, len(logs))

    # Update mode stats
    mstats = mem.setdefault("mode_stats", {})
    ms = mstats.setdefault(tk, {"generated": 0, "hits": 0, "flops": 0, "avg_qa": 0.0})
    prev_gen = int(ms.get("generated") or 0)
    ms["generated"] = prev_gen + 1
    if qa_score > 0:
        prev_avg = float(ms.get("avg_qa") or qa_score)
        ms["avg_qa"] = round(((prev_avg * prev_gen) + qa_score) / max(1, prev_gen + 1), 1)

    # Immediate QA self-learning: if Vision QA flags a visual issue, record a preventative lesson
    if qa_result and qa_score > 0 and qa_score < 75:
        issues_txt = "; ".join(str(x) for x in (qa_result.get("issues") or [])[:2]) or "low QA visual score"
        mem.setdefault("flop_lessons", []).append({
            "track_id": tk,
            "reason": f"Vision QA {qa_score}/100 on {vf}",
            "lesson": f"Avoid visual issue seen in '{title[:50]}': {issues_txt[:120]}",
            "added_at": datetime.now(IST).strftime("%d %b %Y")
        })

    save_learning_memory(mem, sync_cloud=sync_cloud, commit_msg=f"Log episode hook in learning_memory ({vf})")
    print(f"🧠 [Learning Brain] Recorded '{vf}' | Hook='{hook}' | QA={qa_score}/100")
    return mem


def mark_episode_published(video_file, ig_media_id="", yt_video_id="", sync_cloud=True):
    """Starts the 72-hour performance tracking clock once a reel goes live."""
    vf = os.path.basename(str(video_file or "")).strip()
    if not vf:
        return False
    mem = load_learning_memory(sync_from_cloud=False)
    updated = False
    for ep in mem.get("episodes_log") or []:
        if ep.get("video_file") == vf:
            ep["published_epoch"] = time.time()
            if ig_media_id:
                ep["ig_media_id"] = str(ig_media_id)
            if yt_video_id:
                ep["yt_video_id"] = str(yt_video_id)
            updated = True
            break
    if updated:
        save_learning_memory(mem, sync_cloud=sync_cloud, commit_msg=f"Mark published in learning_memory ({vf})")
    return updated


def _distill_lesson_via_gemini(episode_obj, verdict, views, likes, comments):
    """Uses fast Gemini Flash to turn raw 72-hour metrics into a sharp 1-line creative rule."""
    try:
        all_keys = fud._get_all_live_gemini_api_keys()
        if not all_keys:
            return None
        models = fud._discover_live_gemini_text_models(all_keys[0])
        prompt = (
            f"You are an Indian Reels growth strategist. A 3D Indian Army reel finished its 72-hour test as a {verdict.upper()}.\n"
            f"Mode: {episode_obj.get('track_name')} | Clips: {episode_obj.get('story_clips')} | "
            f"Hook Banner: '{episode_obj.get('hook_banner')}' | Title: '{episode_obj.get('episode_title')}'\n"
            f"Dialogue: {episode_obj.get('dialogue_preview')}\n"
            f"72h Metrics: Views={views}, Likes={likes}, Comments={comments}.\n"
            f"Write ONE crisp actionable rule (max 22 words, English/Hinglish) for our script director to "
            f"{'REPLICATE/BOOST' if verdict == 'hit' else 'STRICTLY AVOID'} in future episodes. Plain text only."
        )
        for m in models[:4]:
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={all_keys[0]}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=(10, 20)
                )
                if r.status_code == 200:
                    txt = (((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or [{}])[0].get("text", "")
                    clean = re.sub(r"\s+", " ", txt).strip(" \"'*-\n")
                    if len(clean) >= 12:
                        return clean[:160]
            except Exception:
                continue
    except Exception:
        pass
    return None


def run_72h_learning_cycle(metrics_by_video=None, min_age_hours=72.0, sync_cloud=True):
    """
    Evaluates published episodes >= 72 hours old using real IG/YT metrics (`metrics_by_video`)
    and updates `hit_patterns` & `flop_lessons` automatically.
    `metrics_by_video` format: { "Video_xxx.mp4": {"views": 12400, "likes": 850, "comments": 42} }
    """
    mem = load_learning_memory(sync_from_cloud=False)
    metrics_map = metrics_by_video or {}
    now_ep = time.time()
    min_age_sec = float(min_age_hours) * 3600.0

    # Calculate baseline median views from previously analyzed episodes (default 2500 views threshold)
    past_views = [int(e.get("views_72h") or 0) for e in mem.get("episodes_log", []) if e.get("analyzed_72h") and int(e.get("views_72h") or 0) > 0]
    baseline = sorted(past_views)[len(past_views) // 2] if past_views else 2500
    hit_threshold = max(2000, int(baseline * 1.35))
    flop_threshold = max(400, int(baseline * 0.55))

    newly_learned = 0
    for ep in mem.get("episodes_log") or []:
        if ep.get("analyzed_72h"):
            continue
        pub_ep = float(ep.get("published_epoch") or 0.0)
        if pub_ep <= 0 or (now_ep - pub_ep) < min_age_sec:
            continue

        vf = ep.get("video_file") or ""
        m = metrics_map.get(vf) or metrics_map.get(ep.get("ig_media_id") or "")
        if not isinstance(m, dict):
            continue

        views = int(m.get("views") or m.get("plays") or 0)
        likes = int(m.get("likes") or 0)
        comments = int(m.get("comments") or 0)
        ep["views_72h"] = views
        ep["likes_72h"] = likes
        ep["comments_72h"] = comments
        ep["analyzed_72h"] = True

        tk = ep.get("track_id") or ""
        mstats = mem.setdefault("mode_stats", {}).setdefault(tk, {"generated": 1, "hits": 0, "flops": 0, "avg_qa": 90.0})

        if views >= hit_threshold:
            ep["verdict"] = "hit"
            mstats["hits"] = int(mstats.get("hits") or 0) + 1
            lesson = _distill_lesson_via_gemini(ep, "hit", views, likes, comments) or (
                f"Remake/boost '{ep.get('hook_banner')}' style in {ep.get('track_name')} ({views} views in 72h)."
            )
            mem.setdefault("hit_patterns", []).append({
                "track_id": tk,
                "video_file": vf,
                "hook": ep.get("hook_banner") or ep.get("episode_title"),
                "lesson": lesson,
                "views": views,
                "added_at": datetime.now(IST).strftime("%d %b %Y")
            })
            newly_learned += 1
        elif views <= flop_threshold:
            ep["verdict"] = "flop"
            mstats["flops"] = int(mstats.get("flops") or 0) + 1
            lesson = _distill_lesson_via_gemini(ep, "flop", views, likes, comments) or (
                f"Avoid weak hook/pacing like '{ep.get('hook_banner')}' in {ep.get('track_name')} (only {views} views in 72h)."
            )
            mem.setdefault("flop_lessons", []).append({
                "track_id": tk,
                "video_file": vf,
                "reason": f"Low 72h reach ({views} views)",
                "lesson": lesson,
                "views": views,
                "added_at": datetime.now(IST).strftime("%d %b %Y")
            })
            newly_learned += 1
        else:
            ep["verdict"] = "average"

    if newly_learned > 0:
        save_learning_memory(mem, sync_cloud=sync_cloud, commit_msg=f"72h Self-Learning update ({newly_learned} lessons)")
    return {"analyzed_new": newly_learned, "total_hits": len(mem.get("hit_patterns") or []), "total_flops": len(mem.get("flop_lessons") or [])}


def get_learning_summary():
    """Returns compact brain stats for Render Dashboard UI."""
    mem = load_learning_memory(sync_from_cloud=False)
    return {
        "total_recorded": int(mem.get("total_recorded") or len(mem.get("episodes_log") or [])),
        "hit_patterns_count": len(mem.get("hit_patterns") or []),
        "flop_lessons_count": len(mem.get("flop_lessons") or []),
        "latest_hit": (mem.get("hit_patterns") or [{}])[-1].get("lesson", ""),
        "latest_flop": (mem.get("flop_lessons") or [{}])[-1].get("lesson", ""),
        "updated_at": mem.get("updated_at", "")
    }
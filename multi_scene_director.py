r"""
FOJI AI STUDIO — PRO MASTER v2 MULTI-SCENE STORY DIRECTOR (FAST COMPACT VEO PROMPTS)
====================================================================================
- Generates 100% original 2-Clip (20s) or 3-Clip (30s) connected mini-movies via Gemini
  (`gemini-3.8-flash` #1 + fast flash backups). ZERO hardcoded scripts/scenarios.
- Compact Veo Prompt Engine (~580-780 chars max, NEVER 1400+ chars) so Veo renders
  fast in 2-4 minutes without hanging on `Generating: True`!
- Strict Solo Male Cast Lock: 10 Army modes = 100% male army cast; Meera & Maa ONLY in `love_meera`.
- Shared Continuity Bible (Plain Uniform + Co-Characters + Location + Lighting Lock) embedded
  cleanly across all scenes.
- Top 3-second Viral Hook Banner ON | ZERO Captions | ZERO End-Card.
"""

import os
import re
import json
import time
import uuid
import requests
from datetime import datetime, timezone, timedelta

import foji_universe_director as fud

IST = getattr(fud, "IST", timezone(timedelta(hours=5, minutes=30)))
LEARNING_MEMORY_FILE = os.path.join("data", "learning_memory.json")


def get_story_clips_count(default=2):
    """Returns configured clip count (2 or 3) from director_state.json."""
    try:
        ds = fud.get_director_state() or {}
        val = int(ds.get("story_clips", default))
        return 2 if val == 2 else 3
    except Exception:
        return 2 if default == 2 else 3


def set_story_clips_count(num_clips, sync_cloud=True):
    """Persists 2-Clip (20s) or 3-Clip (30s) mode in director_state.json."""
    n = 2 if int(num_clips) == 2 else 3
    ds = fud.get_director_state() or {}
    ds["story_clips"] = n
    if hasattr(fud, "save_director_state"):
        fud.save_director_state(ds)
    else:
        os.makedirs("data", exist_ok=True)
        with open("data/director_state.json", "w", encoding="utf-8") as f:
            json.dump(ds, f, indent=2, ensure_ascii=False)
        if sync_cloud and hasattr(fud, "push_json_to_github_instantly"):
            fud.push_json_to_github_instantly(
                "data/director_state.json",
                f"Set Pro Master mode to {n}-Clip ({n*10}s) [skip render] [skip ci]"
            )
    return n


def _load_learning_guidance(track_id):
    """Reads Hit Patterns & Flop Lessons from data/learning_memory.json (if available)."""
    if not os.path.exists(LEARNING_MEMORY_FILE):
        return "Maximize 0-2s visual shock, crisp barracks banter, and killer final punch."
    try:
        mem = json.load(open(LEARNING_MEMORY_FILE, "r", encoding="utf-8"))
        hits = mem.get("hit_patterns") or []
        flops = mem.get("flop_lessons") or []
        track_hits = [h for h in hits if not h.get("track_id") or h.get("track_id") == track_id][-3:]
        recent_flops = flops[-3:]
        lines = []
        if track_hits:
            lines.append("HIT PATTERNS TO AMPLIFY:")
            for h in track_hits:
                lines.append(f"  + {str(h.get('lesson') or h.get('hook') or '')[:120]}")
        if recent_flops:
            lines.append("FLOP LESSONS TO AVOID:")
            for fl in recent_flops:
                lines.append(f"  - {str(fl.get('lesson') or fl.get('reason') or '')[:120]}")
        return "\n".join(lines) if lines else "Strong 2s conflict hook and explosive payoff."
    except Exception:
        return "Strong 2s conflict hook and explosive payoff."


def _pick_track_and_part(force_track_id=None):
    """Selects active track (respecting Auto-Rotate & 11-track order) and its next Part #."""
    tracker = fud.get_episode_tracker() or {}
    dstate = fud.get_director_state() or {}
    order = list(getattr(fud, "TRACK_ORDER", []))
    tracks_map = getattr(fud, "FOJI_UNIVERSE_TRACKS", {})

    chosen_key = None
    if force_track_id and force_track_id in tracks_map and force_track_id in order:
        chosen_key = force_track_id
    elif not bool(dstate.get("auto_rotate", True)):
        sel = str(dstate.get("active_track_id") or dstate.get("selected_track") or "").strip()
        if sel in tracks_map and sel in order:
            chosen_key = sel

    if not chosen_key:
        min_done = min(int((tracker.get(tk) or {}).get("completed_part", 0)) for tk in order)
        candidates = [tk for tk in order if int((tracker.get(tk) or {}).get("completed_part", 0)) == min_done]
        chosen_key = candidates[0] if candidates else order[0]

    track = dict(tracks_map[chosen_key])
    t_info = tracker.get(chosen_key) or {}
    done_part = int(t_info.get("completed_part") or 0)
    next_part = max(done_part + 1, int(t_info.get("next_part") or (done_part + 1)))
    return chosen_key, track, next_part


def _clean_hook_banner_text(raw_hook, fallback="FAUJI BARRACKS KAAND!"):
    """Sanitizes top 3-second Viral Hook Banner text to crisp, high-impact Hinglish (max 6 words)."""
    txt = str(raw_hook or "").strip()
    txt = re.sub(r"[^\x20-\x7E]", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip(" \"'|-:;")
    words = txt.split()
    if not words:
        return fallback
    if len(words) > 6:
        txt = " ".join(words[:6]).rstrip(",;:")
    return txt.upper()


def _trim_dialogue_words(diag, max_words=20):
    """Ensures every 10-second clip dialogue finishes cleanly inside 8.5s without cutting off."""
    clean = re.sub(r"\s+", " ", str(diag or "")).strip()
    words = clean.split()
    if len(words) <= max_words:
        return clean
    return " ".join(words[:max_words]).rstrip(",;:") + "!"


def _clip_text(txt, max_chars):
    s = re.sub(r"\s+", " ", str(txt or "")).strip()
    if len(s) <= max_chars:
        return s
    cut = s[:max_chars].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut + "."


def _build_scene_veo_prompt(
    scene_obj,
    scene_idx,
    total_scenes,
    continuity_bible,
    include_meera,
    meera_outfit,
    prev_ending_visual=""
):
    """
    Builds a CRISP, FAST-RENDERING Veo prompt (~580-780 chars max, hard cap 840 chars)
    so Gemini Veo renders reliably in 2-4 minutes without stalling while keeping
    identical character, plain uniform, and location continuity across all scenes!
    """
    co_lock = _clip_text(continuity_bible.get("co_characters_lock") or "his male army buddy and stern CHM", 95)
    loc_lock = _clip_text(continuity_bible.get("location_and_lighting_lock") or "sunlit Indian Army barracks courtyard", 105)
    cam_move = _clip_text(scene_obj.get("camera_direction") or "dynamic 3D medium close-up", 65)
    visual_action = _clip_text(scene_obj.get("visual_scene") or "", 210)
    raw_diag = _trim_dialogue_words(scene_obj.get("dialogue_hinglish") or "", max_words=20)
    bridge = _clip_text(prev_ending_visual, 75) if (scene_idx > 1 and prev_ending_visual) else ""

    if include_meera:
        cast_part = (
            f"9:16 vertical consistent semi-realistic 3D CGI film (realistic human proportions, NOT cartoonish) featuring the exact uploaded young Indian soldier "
            f"in plain olive-green uniform and Meera ({_clip_text(meera_outfit, 40)})."
        )
    else:
        cast_part = (
            f"9:16 vertical consistent semi-realistic 3D CGI film (realistic human proportions, NOT cartoonish) featuring the exact uploaded young Indian soldier "
            f"in plain olive-green uniform with {co_lock}. Strictly male cast only."
        )

    cont_part = f" Same setting: {loc_lock}. Plain uniforms: NO nameplates, NO chest text, NO cap badges, NO shoulder stars, NO lanyards."
    if bridge:
        cont_part += f" Continues from: {bridge}"

    raw_prompt = (
        f"{cast_part}{cont_part} "
        f"{cam_move}. {visual_action} "
        f"Dialogue starts immediately at 0.3s (zero silent pause), crisp Hindi/Haryanvi: \"{raw_diag}\" "
        f"No on-screen text, no captions, no watermarks."
    )

    safe_prompt = fud._sanitize_veo_safe_prompt(raw_prompt)
    # Hard safety cap so prompt NEVER bloats to 1400+ chars and stalls Veo!
    if len(safe_prompt) > 840:
        safe_prompt = _clip_text(safe_prompt, 835)
    return safe_prompt


def _call_gemini_multi_scene_writer(
    track_id,
    track,
    ep_num,
    num_clips,
    include_meera,
    meera_outfit,
    custom_idea=""
):
    """
    Calls Gemini (`gemini-3.8-flash` #1 + fast flash backups) to invent a brand-new,
    high-retention 2-clip (20s) or 3-clip (30s) connected Indian Army mini-story.
    """
    all_keys = fud._get_all_live_gemini_api_keys()
    if not all_keys:
        raise RuntimeError("No Gemini API key found in .env!")

    banned_items = []
    try:
        past_eps = fud._load_past_episodes_for_track(track_id) or []
        for ep in past_eps[-10:]:
            if isinstance(ep, dict):
                d = ep.get("dialogue") or ep.get("dialogue_line_1_hinglish") or ep.get("title") or ""
                if d:
                    banned_items.append(str(d)[:120])
    except Exception:
        pass
    try:
        if hasattr(fud, "_load_used_story_hooks"):
            for h in (fud._load_used_story_hooks() or [])[-25:]:
                if isinstance(h, dict):
                    s = f"[{h.get('track','')}] {h.get('title','')} | {h.get('d1','')}"
                    if s.strip(" []|"):
                        banned_items.append(s[:130])
    except Exception:
        pass
    avoid_block = "\n".join(f"- {b}" for b in banned_items[-24:]) or "None yet."

    learning_block = _load_learning_guidance(track_id)
    unique_seed = f"{datetime.now(IST).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    weekday_idx = datetime.now(IST).weekday()
    daily_tags = getattr(fud, "DAILY_VIRAL_HASHTAGS", {}).get(
        weekday_idx,
        "#indianarmy #faujilife #agniveer #haryanvishayari #armyreels #faujicomedy #viralreels"
    )

    clean_idea = (custom_idea or "").strip()
    user_dir = f"\nUSER CUSTOM TOPIC (HIGHEST PRIORITY): {clean_idea}\n" if clean_idea else ""

    if include_meera:
        cast_rule = (
            f"CAST MODE: FAMILY & LOVE — Young Haryanvi soldier Makra + Fojan Meera (wearing {meera_outfit}) "
            f"and/or his Indian Mother (Maa). Keep exact same outfit & setting across ALL {num_clips} scenes."
        )
    else:
        cast_rule = (
            f"CAST MODE: STRICT 100% MALE INDIAN ARMY CAST (ZERO FEMALE CHARACTERS IN ANY SCENE). "
            f"Pick 2-3 male army characters: Makra + strict CHM / egoistic BHM / loud Ustad / Senior Havildar / "
            f"Barracks Buddies (Raju, Sonu, Billa) / Mess Cook. Keep exact same characters, plain olive-green uniform "
            f"(no shoulder stars), and exact same location across ALL {num_clips} scenes!"
        )

    if num_clips == 2:
        arc_spec = """STORY ARC (2 CONNECTED 10-SECOND SCENES = 20-SECOND HIGH-RETENTION MINI-MOVIE):
- Scene 1 (0-10s — VIRAL HOOK + CONFLICT SETUP): Instant 2-second visual shock/conflict + sharp 2-speaker opening banter.
- Scene 2 (10-20s — ESCALATION + KILLER DESI PUNCHLINE / CLIMAX): Direct continuation in the EXACT SAME location delivering a fire savage Haryanvi/Hindi punchline or goosebumps climax + 1.5s reaction hold."""
    else:
        arc_spec = """STORY ARC (3 CONNECTED 10-SECOND SCENES = 30-SECOND HIGH-RETENTION MINI-MOVIE):
- Scene 1 (0-10s — VIRAL HOOK + BARRACKS SETUP): Instant 2-second scroll-stopping hook + sharp 2-speaker banter.
- Scene 2 (10-20s — COMEDY / TENSION ESCALATION): Direct continuation in the EXACT SAME location — twist escalates with sharp banter.
- Scene 3 (20-30s — KILLER DESI PUNCHLINE / CLIMAX): Direct payoff in the EXACT SAME location with a knockout comeback/emotional punch + 1.5s reaction freeze."""

    system_prompt = f"""You are India's #1 Viral 3D Animated Indian Army Short-Film Director, Comedy Writer & Haryanvi Shayar.
CREATIVE SEED (MUST BE 100% FRESH): {unique_seed}

MODE: {track['name']} ({track['badge']})
MODE BRIEF: {track['theme_brief']}
PART NUMBER: Part #{ep_num}
SCENES: {num_clips} connected scenes ({num_clips * 10}s total)
{cast_rule}
{user_dir}

{arc_spec}

SELF-LEARNING MEMORY:
{learning_block}

FORBIDDEN / ALREADY USED STORIES (NEVER REPEAT):
{avoid_block}

PRO MASTER RULES (FOLLOW 100%):
1. VIRAL HOOK BANNER: `viral_hook_banner` MUST be 3-5 ULTRA-CATCHY HINGLISH WORDS (ASCII only, NO emojis).
2. MULTI-CHARACTER DUMDAR DIALOGUES (NEVER ONLY MAKRA):
   - Every scene MUST be a sharp 2-speaker exchange (CHM vs Makra, Ustad vs Makra, Raju vs Makra, etc.) with raw, natural desi Fauji/Haryanvi attitude & friendly slang (abe oye, saale, kamine, bakchodi, gyan mat pel, teri bhains ki, band baj gayi, dhakkan, savage comebacks) — zero severe abuse that triggers AI video refusal.
   - STRICT 10-SECOND FIT: Each scene's `dialogue_hinglish` MUST be 14 to 19 spoken words MAX so it finishes cleanly inside 8.5s!
3. CONCISE VEO-FRIENDLY VISUAL DESCRIPTIONS (SO VEO RENDERS FAST):
   - Keep `visual_scene` vivid and crisp in 1-2 short English sentences (max 35 words).
   - Keep `location_and_lighting_lock` & `co_characters_lock` crisp (max 15 words each).
   - NEVER depict firearms, shooting, weapons, blood, injuries, or studio brand names.
4. BGM MOOD: Strictly one of `"comedy"`, `"action"`, `"emotional"`, `"love"`.

Return ONLY valid raw JSON:
{{
  "episode_title": "Catchy 4-7 word Hinglish title",
  "viral_hook_banner": "3-5 PUNCHY HINGLISH WORDS (ASCII ONLY)",
  "bgm_mood": "comedy | action | emotional | love",
  "continuity_bible": {{
    "co_characters_lock": "Short 10-15 word visual description of co-character(s) across all scenes",
    "location_and_lighting_lock": "Short 10-15 word single consistent Indian Army location & lighting"
  }},
  "scenes": [
    {{
      "scene_number": 1,
      "beat_role": "Hook & Setup",
      "camera_direction": "Short 6-10 word camera angle/movement",
      "visual_scene": "Crisp 20-35 word Veo-safe English action & facial expression description",
      "dialogue_hinglish": "High-voltage 2-speaker Hindi/Haryanvi dialogue (STRICT 14-19 spoken words)",
      "ending_visual_pose": "Short 8-12 word ending pose to bridge into next scene"
    }}
  ],
  "shayari_hindi": "Powerful 2-line Hindi/Haryanvi shayari matching this story",
  "song_lyrics_cue": "Trending desi/patriotic/Haryanvi vibe tag",
  "hashtags": "8-10 high-reach hashtags including {daily_tags}"
}}"""

    live_models = fud._discover_live_gemini_text_models(all_keys[0])
    dead_models = set()
    quota_exhausted = set()
    err_summary = {}

    for round_idx in range(3):
        any_retryable = False
        for k_idx, api_key in enumerate(all_keys):
            for model_name in live_models:
                if model_name in dead_models or (k_idx, model_name) in quota_exhausted:
                    continue
                try:
                    r = requests.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}",
                        json={
                            "contents": [{"parts": [{"text": system_prompt}]}],
                            "generationConfig": {
                                "temperature": 0.98,
                                "topP": 0.95,
                                "responseMimeType": "application/json"
                            }
                        },
                        timeout=(12, 45)
                    )
                    if r.status_code != 200:
                        msg_s = ""
                        try:
                            msg_s = ((r.json().get("error") or {}).get("message") or "")[:65]
                        except Exception:
                            msg_s = r.text[:65]
                        err_summary[model_name] = f"HTTP {r.status_code} ({msg_s})"
                        if r.status_code in (400, 404):
                            dead_models.add(model_name)
                        elif r.status_code == 429:
                            quota_exhausted.add((k_idx, model_name))
                        else:
                            any_retryable = True
                        continue

                    j = r.json()
                    cand = (j.get("candidates") or [{}])[0]
                    txt = ((cand.get("content") or {}).get("parts") or [{}])[0].get("text", "")
                    if not txt:
                        err_summary[model_name] = f"empty({cand.get('finishReason', '')})"
                        any_retryable = True
                        continue

                    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip())
                    data = json.loads(txt)
                    scenes = data.get("scenes") if isinstance(data, dict) else None
                    if (
                        isinstance(data, dict)
                        and isinstance(scenes, list)
                        and len(scenes) >= num_clips
                        and all(s.get("visual_scene") and s.get("dialogue_hinglish") for s in scenes[:num_clips])
                    ):
                        data["scenes"] = scenes[:num_clips]
                        data["_model_used"] = model_name
                        print(
                            f"✅ [Pro Master Multi-Scene Director] {num_clips}-Clip Story composed via "
                            f"{model_name} | SoloMale={not include_meera}"
                        )
                        return data

                    err_summary[model_name] = f"incomplete_scenes({len(scenes) if isinstance(scenes, list) else 0}/{num_clips})"
                    any_retryable = True
                except Exception as ge:
                    err_summary[model_name] = f"exc({str(ge)[:55]})"
                    any_retryable = True
                    continue

        if not any_retryable:
            break
        wait_s = 3.0 * (round_idx + 1)
        print(f"⏳ [Multi-Scene Director Retry {round_idx + 1}/3] Waiting {wait_s:.0f}s...")
        time.sleep(wait_s)

    summary_str = " | ".join(f"{m}: {s}" for m, s in err_summary.items())
    raise RuntimeError(f"Multi-Scene Director failed across live flash models -> {summary_str}")


def generate_multi_scene_story(
    video_id=None,
    force_track_id=None,
    custom_idea="",
    num_clips=None,
    is_preview=False
):
    """Main entrypoint for Pro Master v2 Multi-Scene Director (2-Clip 20s or 3-Clip 30s)."""
    clips_n = 2 if (num_clips is not None and int(num_clips) == 2) else (
        3 if (num_clips is not None and int(num_clips) == 3) else get_story_clips_count(default=2)
    )
    chosen_key, track, ep_num = _pick_track_and_part(force_track_id=force_track_id)

    clean_idea = (custom_idea or "").strip()
    idea_low = clean_idea.lower()
    explicit_couple_req = any(w in idea_low for w in ("meera", "fojan", "girlfriend", "wife", "maa", "love story"))
    include_meera = (chosen_key == "love_meera") or explicit_couple_req

    wardrobe = getattr(fud, "MEERA_WARDROBE_CATALOG", ["emerald-green salwar suit with gold border"])
    meera_outfit = wardrobe[(ep_num + int(time.time() // 60)) % len(wardrobe)] if include_meera else "N/A (Solo Army Mode)"

    print(
        f"🎬 [Pro Master Director] Directing {clips_n}-Clip ({clips_n * 10}s) Story | "
        f"Mode: {track['name']} (Part #{ep_num}) | SoloMale={not include_meera}"
    )

    ai_story = _call_gemini_multi_scene_writer(
        track_id=chosen_key,
        track=track,
        ep_num=ep_num,
        num_clips=clips_n,
        include_meera=include_meera,
        meera_outfit=meera_outfit,
        custom_idea=clean_idea
    )

    cb = ai_story.get("continuity_bible") or {}
    raw_scenes = ai_story.get("scenes") or []
    built_scenes = []
    prev_pose = ""

    for idx, sc in enumerate(raw_scenes, start=1):
        veo_prompt = _build_scene_veo_prompt(
            scene_obj=sc,
            scene_idx=idx,
            total_scenes=len(raw_scenes),
            continuity_bible=cb,
            include_meera=include_meera,
            meera_outfit=meera_outfit,
            prev_ending_visual=prev_pose
        )
        diag_clean = _trim_dialogue_words(sc.get("dialogue_hinglish") or "", max_words=20)
        built_scenes.append({
            "scene_number": idx,
            "beat_role": sc.get("beat_role") or f"Scene {idx}",
            "camera_direction": sc.get("camera_direction") or "",
            "visual_scene": sc.get("visual_scene") or "",
            "dialogue_hinglish": diag_clean,
            "ending_visual_pose": sc.get("ending_visual_pose") or "",
            "veo_prompt": veo_prompt
        })
        prev_pose = str(sc.get("ending_visual_pose") or "").strip()

    now_ist = datetime.now(IST)
    ts_tag = now_ist.strftime("%m%d_%H%M%S")
    camel_track = "".join(w.capitalize() for w in re.split(r"[_\-\s]+", chosen_key) if w)
    vid_num = int(video_id) if video_id is not None else int(now_ist.strftime("%H%M"))
    mp4_name = f"Video_PRO{clips_n}C_{vid_num:03d}_{camel_track}_Part_{ep_num:02d}_{ts_tag}.mp4"

    ep_title = str(ai_story.get("episode_title") or f"Part {ep_num}").strip()
    hook_banner = _clean_hook_banner_text(ai_story.get("viral_hook_banner"), fallback=ep_title)
    shayari = str(ai_story.get("shayari_hindi") or "").strip()
    song_cue = str(ai_story.get("song_lyrics_cue") or "Desi Fauji Vibe").strip()
    bgm_mood = str(ai_story.get("bgm_mood") or ("love" if include_meera else "comedy")).strip().lower()
    hashtags = str(ai_story.get("hashtags") or "#indianarmy #faujilife #agniveer #viralreels").strip()

    combined_diag_preview = " / ".join(s["dialogue_hinglish"] for s in built_scenes)
    caption = (
        f"🎖️ {ep_title} | {track['name']} (Part #{ep_num})\n\n"
        f"🔥 {shayari}\n\n"
        f"🎵 Vibe: {song_cue}\n\n"
        f"🇮🇳 Follow @ai_foji_lovelife for Part #{ep_num + 1}!\n\n"
        f"{hashtags}"
    )

    pkg = {
        "is_pro_master_multi_clip": True,
        "story_clips": len(built_scenes),
        "target_duration_sec": len(built_scenes) * 10,
        "priority_evening_slot": True,
        "video_id": vid_num,
        "video_file": mp4_name,
        "track_id": chosen_key,
        "track_name": track["name"],
        "part_number": ep_num,
        "include_meera": bool(include_meera),
        "meera_outfit": meera_outfit,
        "emotion_name": f"{track['name']} — Part {ep_num}: {ep_title}",
        "episode_title": ep_title,
        "viral_hook_banner": hook_banner,
        "bgm_mood": bgm_mood,
        "continuity_bible": cb,
        "scenes": built_scenes,
        "opening_hook_3s": hook_banner,
        "scene_summary": " | ".join(s["visual_scene"] for s in built_scenes),
        "dialogue_line_1_hinglish": combined_diag_preview,
        "shayari_hindi": shayari,
        "song_lyrics_cue": song_cue,
        "bgm_mood_direction": bgm_mood,
        "gemini_video_prompt": built_scenes[0]["veo_prompt"] if built_scenes else "",
        "caption": caption,
        "model_used": ai_story.get("_model_used", ""),
        "created_at": now_ist.strftime("%d %b %Y, %I:%M %p IST")
    }

    if not is_preview and hasattr(fud, "_record_used_story_hook"):
        try:
            fud._record_used_story_hook({
                "track_id": chosen_key,
                "emotion_name": pkg["emotion_name"],
                "dialogue_line_1_hinglish": built_scenes[0]["dialogue_hinglish"] if built_scenes else ep_title
            })
        except Exception:
            pass

    return pkg
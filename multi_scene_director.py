"""
FOJI AI STUDIO — PRO MASTER v2 MULTI-SCENE STORY DIRECTOR
=========================================================
- Generates 100% original 2-Clip (20s) or 3-Clip (30s) connected mini-movies via Gemini
  (`gemini-3.8-flash` #1 + fast flash backups). ZERO hardcoded scripts/scenarios.
- Strict Solo Male Cast Lock: 10 Army modes = 100% male army cast; Meera & Maa ONLY in `love_meera`.
- Shared Continuity Bible (Character + Plain Uniform + Location + Lighting Lock) embedded in
  EVERY scene prompt so fresh-chat Veo clips look like ONE continuous 3D movie.
- Reads `data/learning_memory.json` (Hit Patterns & Flop Lessons) automatically when available.
- Generates a punchy 3-second Top Viral Hook Banner (ZERO captions, ZERO end-card).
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


def get_story_clips_count(default=3):
    """Returns configured clip count (2 or 3) from director_state.json."""
    try:
        ds = fud.get_director_state() or {}
        val = int(ds.get("story_clips", default))
        return 2 if val == 2 else 3
    except Exception:
        return 3 if default != 2 else 2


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
        return "No prior analytics lessons yet — maximize 0-2s visual shock, crisp barracks comedy/emotion, and killer final punch."
    try:
        mem = json.load(open(LEARNING_MEMORY_FILE, "r", encoding="utf-8"))
        hits = mem.get("hit_patterns") or []
        flops = mem.get("flop_lessons") or []
        track_hits = [h for h in hits if not h.get("track_id") or h.get("track_id") == track_id][-4:]
        recent_flops = flops[-4:]
        lines = []
        if track_hits:
            lines.append("PROVEN HIT PATTERNS TO AMPLIFY:")
            for h in track_hits:
                lines.append(f"  + {str(h.get('lesson') or h.get('hook') or '')[:140]}")
        if recent_flops:
            lines.append("FLOP LESSONS TO STRICTLY AVOID:")
            for fl in recent_flops:
                lines.append(f"  - {str(fl.get('lesson') or fl.get('reason') or '')[:140]}")
        return "\n".join(lines) if lines else "Focus on strong 2-second conflict hook and explosive payoff."
    except Exception:
        return "Focus on strong 2-second conflict hook and explosive payoff."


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
        # Balanced auto-rotate: pick track with lowest completed_part in TRACK_ORDER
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
    # Keep ASCII letters, digits, basic punctuation so Pillow renders 0 broken glyph boxes
    txt = re.sub(r"[^\x20-\x7E]", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip(" \"'|-:;")
    words = txt.split()
    if not words:
        return fallback
    if len(words) > 6:
        txt = " ".join(words[:6]).rstrip(",;:")
    return txt.upper()


def _trim_dialogue_words(diag, max_words=22):
    """Ensures every 10-second clip dialogue finishes cleanly inside 8.5s without cutting off."""
    clean = re.sub(r"\s+", " ", str(diag or "")).strip()
    words = clean.split()
    if len(words) <= max_words:
        return clean
    return " ".join(words[:max_words]).rstrip(",;:") + "!"


def _build_scene_veo_prompt(
    scene_obj,
    scene_idx,
    total_scenes,
    continuity_bible,
    include_meera,
    meera_outfit,
    prev_ending_visual=""
):
    """Builds a rock-solid, Veo-safe, continuity-locked prompt for a single 10-second clip."""
    main_lock = continuity_bible.get("main_character_lock") or (
        "young athletic 23-year-old Haryanvi Indian Army soldier Makra in plain olive-green cotton army uniform strictly without any shoulder stars or rank badges"
    )
    co_lock = continuity_bible.get("co_characters_lock") or ""
    loc_lock = continuity_bible.get("location_and_lighting_lock") or "sunlit Indian Army barracks courtyard, warm golden lighting"
    style_lock = continuity_bible.get("camera_and_art_style_lock") or "high-detail 3D animated feature film look, expressive facial acting, sharp cinematic lighting"

    if include_meera:
        cast_prefix = (
            f"Generate a 9:16 vertical stylized 3D animated video featuring the two exact reference characters from the uploaded images: "
            f"{main_lock}, and the young Indian woman Meera wearing {meera_outfit}. "
            f"Keep faces, hair, and outfits 100% identical to the uploaded images. "
        )
    else:
        cast_prefix = (
            f"Generate a 9:16 vertical stylized 3D animated video featuring the exact young Indian Army soldier from the uploaded reference image "
            f"({main_lock}) alongside {co_lock or 'his male Indian Army buddies and stern moustached senior CHM/Ustad'}. "
            f"STRICT CAST RULE: 100% MALE INDIAN ARMY CAST ONLY — ZERO female characters anywhere in frame. "
        )

    bridge_txt = ""
    if scene_idx > 1 and prev_ending_visual:
        bridge_txt = f"Direct visual continuation from previous shot ({prev_ending_visual}). "

    visual_action = str(scene_obj.get("visual_scene") or "").strip()
    cam_move = str(scene_obj.get("camera_direction") or "").strip()
    raw_diag = _trim_dialogue_words(scene_obj.get("dialogue_hinglish") or "", max_words=22)

    raw_prompt = (
        f"{cast_prefix}"
        f"CONTINUITY LOCK (Scene {scene_idx} of {total_scenes}): Setting & lighting MUST stay strictly in {loc_lock}. "
        f"{bridge_txt}"
        f"Camera & Action: {cam_move} {visual_action} "
        f"Fast-paced crisp natural Hindi/Haryanvi 2-speaker spoken dialogue finishing completely within 8.5 seconds with a punchy 1.5-second reaction hold: \"{raw_diag}\" "
        f"Visual Style: {style_lock}, clean 9:16 portrait framing. "
        f"STRICT: ZERO on-screen text, ZERO captions, ZERO subtitles, ZERO watermarks."
    )
    return fud._sanitize_veo_safe_prompt(raw_prompt)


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

    # Load anti-repeat history (past + failed hooks)
    banned_items = []
    try:
        past_eps = fud._load_past_episodes_for_track(track_id) or []
        for ep in past_eps[-10:]:
            if isinstance(ep, dict):
                d = ep.get("dialogue") or ep.get("dialogue_line_1_hinglish") or ep.get("title") or ""
                if d:
                    banned_items.append(str(d)[:130])
    except Exception:
        pass
    try:
        if hasattr(fud, "_load_used_story_hooks"):
            for h in (fud._load_used_story_hooks() or [])[-25:]:
                if isinstance(h, dict):
                    s = f"[{h.get('track','')}] {h.get('title','')} | {h.get('d1','')}"
                    if s.strip(" []|"):
                        banned_items.append(s[:140])
    except Exception:
        pass
    avoid_block = "\n".join(f"- {b}" for b in banned_items[-26:]) or "None yet."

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
            f"and/or his Indian Mother (Maa). Keep exact same outfit & village/home setting across ALL {num_clips} scenes."
        )
    else:
        cast_rule = (
            f"CAST MODE: STRICT 100% MALE INDIAN ARMY CAST (ZERO FEMALE CHARACTERS IN ANY SCENE). "
            f"Choose 2-3 male army characters for this mini-story: Makra + strict CHM / egoistic BHM / loud Ustad / "
            f"Senior Havildar / Barracks Buddies (Raju, Sonu, Billa) / Mess Cook. "
            f"Keep the EXACT SAME characters, exact same plain olive-green uniform (no shoulder stars), and exact same "
            f"location across ALL {num_clips} scenes so they feel like ONE continuous movie!"
        )

    if num_clips == 2:
        arc_spec = """STORY ARC (2 CONNECTED 10-SECOND SCENES = 20-SECOND HIGH-RETENTION MINI-MOVIE):
- Scene 1 (0-10s — VIRAL HOOK + CONFLICT SETUP): Scroll-stopping opening moment in first 2 seconds! Instant chaos, confrontation, prank, or emotional shock. Sharp 2-speaker opening banter that hooks viewers so they CANNOT scroll away.
- Scene 2 (10-20s — ESCALATION + KILLER DESI PUNCHLINE / CLIMAX): Direct continuation 1 second later in the EXACT SAME location. Tension peaks and explodes into an unforgettable savage Haryanvi/Hindi punchline or goosebumps payoff with a 1.5s killer reaction hold!"""
    else:
        arc_spec = """STORY ARC (3 CONNECTED 10-SECOND SCENES = 30-SECOND HIGH-RETENTION MINI-MOVIE):
- Scene 1 (0-10s — VIRAL HOOK + BARRACKS SETUP): Scroll-stopping opening action in first 2 seconds! Establish the hilarious/intense situation immediately with sharp 2-speaker opening banter.
- Scene 2 (10-20s — COMEDY / TENSION ESCALATION): Direct continuation in the EXACT SAME location and lighting. Things escalate — twist deepens, senior catches on, buddy makes it worse, or emotional stakes rise with punchy 2-speaker banter.
- Scene 3 (20-30s — KILLER DESI PUNCHLINE / EMOTIONAL CLIMAX): Direct payoff in the EXACT SAME location! Deliver a viral, laugh-out-loud or goosebumps knockout comeback/climax + 1.5s epic reaction freeze that makes viewers comment & share!"""

    system_prompt = f"""You are India's #1 Viral 3D Animated Indian Army Short-Film Director, Comedy Writer & Haryanvi Shayar.
CREATIVE SEED (MUST BE 100% FRESH & ORIGINAL): {unique_seed}

MODE: {track['name']} ({track['badge']})
MODE BRIEF: {track['theme_brief']}
PART NUMBER: Part #{ep_num}
TOTAL CONNECTED SCENES TO WRITE: {num_clips} scenes ({num_clips * 10} seconds total)
{cast_rule}
{user_dir}

{arc_spec}

SELF-LEARNING PERFORMANCE MEMORY:
{learning_block}

RECENTLY USED / FORBIDDEN STORIES (NEVER REPEAT ANY IDEA OR DIALOGUE):
{avoid_block}

PRO MASTER RETENTION & VEO RULES (MUST FOLLOW 100%):
1. AUDIENCE RETENTION IS KING (20-30 SECONDS NON-STOP HOOK):
   - Every single scene must end on an active visual/dialogue beat that pulls the viewer into the next scene!
   - Write `viral_hook_banner` as 3 to 5 ULTRA-CATCHY HINGLISH WORDS (ASCII only, NO emojis) for the top 3-second banner (e.g., "CHM NE RANGEN HAATH PAKDA!", "USTAD KI MIMICRY MEIN FASA!", "3 BAJE RAAT KO KAAND!").
2. MULTI-CHARACTER DUMDAR DIALOGUES (NEVER ONLY MAKRA):
   - Every scene MUST be a sharp, fast 2-speaker exchange (e.g., CHM vs Makra, Ustad vs Makra, Raju vs Makra, BHM vs Squad, or Meera/Maa vs Makra).
   - Use raw, authentic, viral desi Fauji/Haryanvi barracks attitude & natural slang where fitting (abe oye, saale, kamine, bakchodi, gyan mat pel, teri bhains ki, band baj gayi, kutta bana diya, dhakkan, savage comebacks) WITHOUT extreme explicit abuse that causes AI video refusal.
   - STRICT 10-SECOND PACING PER SCENE: Each scene's `dialogue_hinglish` MUST be 14 to 20 spoken words MAX (excluding speaker labels) so all lines finish cleanly inside 8.5 seconds!
3. ROCK-SOLID VISUAL CONTINUITY ACROSS ALL {num_clips} CLIPS:
   - Lock ONE single consistent setting, time-of-day, lighting, uniform (plain olive-green cotton uniform strictly without shoulder stars), and co-character appearance inside `continuity_bible` — every scene MUST take place in that exact same world!
   - Give each scene an `ending_visual_pose` (1 short English sentence) so the next clip picks up smoothly from the exact same moment.
4. VEO SAFETY (ZERO REFUSALS):
   - In English visual descriptions, NEVER depict firearms, shooting, weapons, blood, injuries, bombs, or trademarked studio names. For tactical/ops modes, use intense Veo-safe cinematic grit (monsoon mud obstacle crawl, dusty target-range tactical stance, scorching desert march, misty 2 AM watchtower walkie-talkie vigilance).
5. BGM MOOD CHOICE:
   - Choose `bgm_mood` strictly from: `"comedy"`, `"action"`, `"emotional"`, `"love"`.

Return ONLY valid raw JSON matching this exact schema:
{{
  "episode_title": "Catchy 4-7 word Hinglish title",
  "viral_hook_banner": "3-5 PUNCHY HINGLISH WORDS FOR TOP BANNER (ASCII ONLY)",
  "bgm_mood": "comedy | action | emotional | love",
  "continuity_bible": {{
    "main_character_lock": "Exact visual lock for Makra (23yo athletic Haryanvi soldier, plain olive-green uniform without shoulder stars)",
    "co_characters_lock": "Exact consistent visual lock for the other 1-2 characters across all scenes",
    "location_and_lighting_lock": "Exact single consistent Indian Army location, background props, and lighting across all scenes",
    "camera_and_art_style_lock": "Consistent 3D animated cinematic style & color palette across all scenes"
  }},
  "scenes": [
    {{
      "scene_number": 1,
      "beat_role": "Hook & Setup",
      "camera_direction": "Fast kinetic camera movement & framing",
      "visual_scene": "Vivid 3D cinematic action, facial expressions, and physical reactions (clean Veo-safe English)",
      "dialogue_hinglish": "Crisp 2-speaker Hindi/Haryanvi dialogue (STRICT 14-20 spoken words)",
      "ending_visual_pose": "Exact visual state/pose at second 9.5 to bridge into next scene"
    }}
  ],
  "shayari_hindi": "Powerful 2-line Hindi/Haryanvi shayari matching this full story",
  "song_lyrics_cue": "Trending desi/patriotic/Haryanvi vibe tag for caption",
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
                        timeout=(12, 50)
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
    """
    Main entrypoint for Pro Master v2 Multi-Scene Director.
    Returns a complete 2-Clip (20s) or 3-Clip (30s) production package ready for
    the Multi-Clip Veo Orchestrator & Pro Master FFmpeg Video Assembler.
    """
    clips_n = 2 if (num_clips is not None and int(num_clips) == 2) else (
        3 if (num_clips is not None and int(num_clips) == 3) else get_story_clips_count(default=3)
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
    all_dialogues = []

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
        diag_clean = _trim_dialogue_words(sc.get("dialogue_hinglish") or "", max_words=22)
        all_dialogues.append(f"S{idx}: {diag_clean}")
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
        # Backwards-compatible summary fields for dashboard/telemetry/history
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
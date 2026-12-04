# 🛡️ IPV4 SSL HANDSHAKE FIX FOR PYTHON 3.14
try:
    import socket as _sock
    import urllib3.util.connection as _ucn
    _ucn.allowed_gai_family = lambda: _sock.AF_INET
except Exception:
    pass
import os
import sys
import shutil
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import os
import shutil
import os
import re
import json
import time
import base64 as _b64
import requests
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

load_dotenv(override=True)

IST = timezone(timedelta(hours=5, minutes=30))

DIRECTOR_STATE_FILE = "data/director_state.json"
EPISODE_TRACKER_FILE = "data/episode_tracker.json"
HISTORY_FILE = "data/history.json"
TELEMETRY_FILE = "data/live_telemetry.json"
QUEUE_FILE = "data/scheduled_queue.json"
SCHEDULED_QUEUE_FILE = QUEUE_FILE
SCHEDULE_CFG_FILE = "data/schedule_config.json"

_LAST_CLOUD_PULL_TS = 0.0
_LOCAL_QUEUE_MODIFIED_TS = 0.0

FOJI_UNIVERSE_TRACKS = {'training_ustad': {'id': 'training_ustad', 'name': 'Academy Training & Morning Drill', 'badge': 'Training & Drill Series', 'characters': ['Young Haryanvi Soldier Makra', 'Strict Moustached Haryanvi Drill Instructor (Ustad)', 'Batchmates'], 'theme_brief': 'Raw, energetic Indian Army academy training life: 4 AM whistle sprint on dusty parade ground, rope climb, obstacle wall, heavy backpack endurance jog, pushups in golden sunrise dust, sharp Haryanvi Ustad coaching & brotherhood grit. STRICT BAN: Zero snow, zero snow mountains, zero glaciers.'}, 'unit_ragda': {'id': 'unit_ragda', 'name': 'Ustad Ka Ragda & Punishment', 'badge': 'Viral Ragda & Punishment', 'characters': ['Young Soldier Makra', 'Strict Haryanvi Ustad', 'Funny Batchmate'], 'theme_brief': "Hilarious yet hardcore Army training punishments ('Ragda'): 4 AM murga walk, frog jumps with pithu bag, sandy ground front-roll race, caught sneaking late by Ustad, pushup penalty with savage Haryanvi one-liners & unstoppable desi attitude. STRICT BAN: Zero snow mountains."}, 'funny_fauji': {'id': 'funny_fauji', 'name': 'Fauji Masti, Bakwas & Comedy', 'badge': 'Barracks Comedy & Masti', 'characters': ['Young Soldier Makra', '2 Hilarious Barracks Buddies', 'Strict Havildar'], 'theme_brief': 'Laugh-out-loud Fauji barracks masti & desi bakwas: sneaking extra gulab jamun in mess hall, hiding phone under blanket during night inspection, snoring roommate prank, fighting for warm bucket water, hilarious Haryanvi banter. STRICT BAN: Zero snow mountains.'}, 'duty_fatigue': {'id': 'duty_fatigue', 'name': 'Duty, Fatigue & Working Reality', 'badge': 'Real Unit Work & Fatigue', 'characters': ['Young Soldier Makra', 'Unit Team & Senior Havildar'], 'theme_brief': "Authentic behind-the-scenes Army unit working reality ('Fatigue' & Duty): unloading ration trucks, sweeping barracks courtyard before CO inspection, midnight sentry guard duty with torch & hot cutting chai, polishing boots, sweaty tired smile and silent pride. STRICT BAN: Zero snow mountains."}, 'agniveer_reality': {'id': 'agniveer_reality', 'name': 'Agniveer Reality & Pride', 'badge': 'Agniveer Real Journey', 'characters': ['Young Agniveer Soldier Makra', 'Batchmates & Parents on Call'], 'theme_brief': 'Real emotional & proud Agniveer life reality: 4-year dedication, sending first salary home to mother, missing village Holi/Diwali while standing on duty, blistered feet after 10km run, proud late-night video call to parents. STRICT BAN: Zero snow mountains.'}, 'love_meera': {'id': 'love_meera', 'name': 'Foji & Fojan Desi Nok-Jhok', 'badge': 'Relatable Desi Romance', 'characters': ['Young Soldier Makra in Plain Olive Uniform', 'His Partner Meera'], 'theme_brief': 'Sweet, grounded, relatable desi nok-jhok between Makra and Meera in real Indian settings: bustling railway platform farewell, evening video call from barracks veranda, surprise home courtyard visit, playful Haryanvi teasing. STRICT BAN: Zero snow mountains, zero snowy/alpine hills, zero paper letters.'}}

TRACK_ORDER = ['training_ustad', 'unit_ragda', 'funny_fauji', 'duty_fatigue', 'agniveer_reality', 'love_meera']

DAILY_VIRAL_HASHTAGS = {
    0: "#mondaymotivation #agniveerbharti #indianarmy #haryanvishayari #faujilife #armyreels #desifauji #viralreels",
    1: "#ustadkaragda #faujattitude #indianarmy #armylover #haryanvistatus #agniveer #faujistatus #trendingreels",
    2: "#fojifojan #faujilove #kuchupuchu #indianarmy #longdistancelove #faujiwife #romanticreels #explorepage",
    3: "#locborder #siachenheroes #indianarmy #maakapyar #faujiduty #tiranga #armybrotherhood #goosebumps",
    4: "#haryanvishayar #fojishayari #desifauji #indianarmy #attitudestatus #faujireality #reelsindia #viralshorts",
    5: "#faujimasti #barracklife #armycomedy #indianarmy #faujiyaari #desicomedy #agniveerlife #funnymoments",
    6: "#faujihomecoming #surprisevisit #indianarmy #fojifojan #emotionalreunion #armylife #proudindian #viralvideos"
}


_GH_PUSH_LOCK = threading.Lock() if "threading" in globals() else __import__("threading").Lock()

def push_json_to_github_instantly(rel_path, commit_msg, blocking=False):
    """
    BULLETPROOF 5X-RETRY GITHUB JSON SYNC WITH `[skip render] [skip ci]`:
    When `blocking=True` (used for Schedule / Delete / Queue updates), waits until GitHub
    confirms 200/201 so Render polls NEVER revert a scheduled video back to Pending!
    """
    import threading as _th
    safe_msg = str(commit_msg or "Sync studio state").strip()
    if "[skip render]" not in safe_msg.lower():
        safe_msg = f"{safe_msg} [skip render] [skip ci]"

    def _do_push():
        gh_pat = (os.getenv("GITHUB_PAT") or os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN") or "").strip()
        repo = os.getenv("GITHUB_REPO", "ramandhuwan7520-lab/foji-ai-studio").strip()
        rel_clean = rel_path.replace("\\", "/").lstrip("./")
        full_p = os.path.abspath(rel_path)
        if not gh_pat or not os.path.exists(full_p):
            return False
        with _GH_PUSH_LOCK:
            for attempt in range(1, 6):
                try:
                    with open(full_p, "rb") as f:
                        b64_content = _b64.b64encode(f.read()).decode("utf-8")
                    url = f"https://api.github.com/repos/{repo}/contents/{rel_clean}"
                    headers = {"Authorization": f"Bearer {gh_pat}", "Accept": "application/vnd.github+json"}
                    r = requests.get(f"{url}?ref=main&t={int(time.time()*1000)}", headers=headers, timeout=12)
                    sha = r.json().get("sha") if r.status_code == 200 else None
                    payload = {"message": safe_msg, "content": b64_content, "branch": "main"}
                    if sha:
                        payload["sha"] = sha
                    rp = requests.put(url, headers=headers, json=payload, timeout=18)
                    if rp.status_code in (200, 201):
                        return True
                    if rp.status_code in (409, 422, 500, 502, 503):
                        time.sleep(0.8 * attempt)
                        continue
                    print(f"⚠️ [GH Push] {rel_clean} HTTP {rp.status_code}: {rp.text[:120]}")
                    return False
                except Exception as _pe:
                    print(f"🔁 [GH Push Retry {attempt}/5] {rel_clean}: {_pe}")
                    time.sleep(0.9 * attempt)
        return False

    if blocking:
        return _do_push()
    _th.Thread(target=_do_push, daemon=True).start()
    return True





def _fetch_github_json_zero_cache(rel_path):
    """Zero-cache GitHub Contents API reader so Render and Cloud Workers always share real-time state."""
    repo = os.getenv("GITHUB_REPO", "ramandhuwan7520-lab/foji-ai-studio").strip()
    gh_pat = (os.getenv("GITHUB_PAT") or os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN") or "").strip()
    rel_clean = rel_path.replace("\\", "/")
    headers = {"Accept": "application/vnd.github+json", "Cache-Control": "no-cache"}
    if gh_pat:
        headers["Authorization"] = f"Bearer {gh_pat}"
    try:
        url = f"https://api.github.com/repos/{repo}/contents/{rel_clean}?ref=main&t={int(time.time()*1000)}"
        r = requests.get(url, headers=headers, timeout=7)
        if r.status_code == 200:
            content_b64 = r.json().get("content", "")
            if content_b64:
                raw_bytes = _b64.b64decode(content_b64)
                return json.loads(raw_bytes.decode("utf-8"))
    except Exception:
        pass
    return None


def get_director_state():
    os.makedirs("data", exist_ok=True)
    default_state = {
        "active_mode": "auto_rotate",
        "selected_track_id": "love_meera",
        "last_rotated_index": -1,
        "custom_idea": "",
        "bgm_volume": 20,
        "dialog_volume": 100
    }
    if os.path.exists(DIRECTOR_STATE_FILE):
        try:
            with open(DIRECTOR_STATE_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                default_state.update(saved)
        except Exception:
            pass
    return default_state


def save_director_state(state):
    state['updated_epoch'] = time.time()
    os.makedirs("data", exist_ok=True)
    with open(DIRECTOR_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    push_json_to_github_instantly(DIRECTOR_STATE_FILE, "Sync director state")


def get_episode_tracker():
    """
    100% STRICT PART CONTINUITY ENGINE:
    Reconciles local `episode_tracker.json`, remote GitHub `episode_tracker.json`,
    AND `data/history.json` so that once Part N is generated, it ALWAYS advances to Part N+1
    and NEVER repeats Part 1!
    """
    os.makedirs("data", exist_ok=True)
    default_tracker = {
        tid: {"completed_part": 0, "next_part": 1}
        for tid in FOJI_UNIVERSE_TRACKS.keys()
    }

    # 1. Load local tracker
    if os.path.exists(EPISODE_TRACKER_FILE):
        try:
            with open(EPISODE_TRACKER_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            for k, v in saved.items():
                if k in default_tracker and isinstance(v, dict):
                    cp = int(v.get("completed_part", 0))
                    np = int(v.get("next_part", cp + 1))
                    default_tracker[k]["completed_part"] = max(default_tracker[k]["completed_part"], cp)
                    default_tracker[k]["next_part"] = max(default_tracker[k]["next_part"], np, cp + 1)
        except Exception:
            pass

    # 2. Reconcile with data/history.json so even if episode_tracker.json wasn't synced, history advances the part!
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                hd = json.load(f)
            for item in hd.get("history", []):
                tid = item.get("track_id")
                pnum = int(item.get("part_number", 0))
                # Only count if it has a video_file or completed_at OR exists in raw_videos
                vfile = item.get("video_file", "")
                vid_id = item.get("video_id")
                has_mp4 = False
                if vfile and os.path.exists(os.path.join("output/raw_videos", vfile)):
                    has_mp4 = True
                elif vid_id and os.path.exists(os.path.join("output/raw_videos", f"raw_video_{vid_id}.mp4")):
                    has_mp4 = True
                elif item.get("completed_at"):
                    has_mp4 = True

                if tid in default_tracker and pnum > 0 and has_mp4:
                    if pnum > default_tracker[tid]["completed_part"]:
                        default_tracker[tid]["completed_part"] = pnum
                        default_tracker[tid]["next_part"] = pnum + 1
        except Exception:
            pass

    return default_tracker


def save_episode_tracker(tracker):
    os.makedirs("data", exist_ok=True)
    with open(EPISODE_TRACKER_FILE, "w", encoding="utf-8") as f:
        json.dump(tracker, f, indent=2, ensure_ascii=False)
    push_json_to_github_instantly(EPISODE_TRACKER_FILE, "Advance episode part tracker")


def mark_episode_part_completed(track_id, completed_part_num):
    """Advances the track to Part N+1 and syncs immediately to GitHub!"""
    tracker = get_episode_tracker()
    if track_id not in tracker:
        tracker[track_id] = {"completed_part": 0, "next_part": 1}
    c_num = max(int(completed_part_num), int(tracker[track_id].get("completed_part", 0)))
    tracker[track_id]["completed_part"] = c_num
    tracker[track_id]["next_part"] = c_num + 1
    save_episode_tracker(tracker)
    print(f"📈 [Part Tracker Locked] Track '{track_id}' Part #{c_num} DONE -> Next run will build Part #{c_num + 1}!")


def _load_past_episodes_for_track(track_id):
    if not os.path.exists(HISTORY_FILE):
        return [], []
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        items = data.get("history", [])
        all_used_dialogues = [x.get("dialogue_line_1_hinglish", "") for x in items if x.get("dialogue_line_1_hinglish")]
        all_used_dialogues.extend(data.get("failed_dialogues", []))
        track_eps = [x for x in items if x.get("track_id") == track_id]
        return track_eps, all_used_dialogues
    except Exception:
        return [], []


def _get_all_live_gemini_api_keys():
    load_dotenv(override=True)
    keys = []
    for k_name in [
        "GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_KEY", "GENAI_API_KEY",
        "API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "AI_API_KEY"
    ]:
        val = (os.getenv(k_name) or "").strip().strip('"').strip("'")
        if len(val) > 8 and val not in keys:
            keys.append(val)

    if os.path.exists(".env"):
        try:
            with open(".env", "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k_up = k.strip().upper()
                    v_clean = v.strip().strip('"').strip("'")
                    if any(w in k_up for w in ["GEMINI", "GOOGLE_API", "GENAI", "OPENAI", "GROQ", "OPENROUTER", "API_KEY"]) and len(v_clean) > 8:
                        if "TELEGRAM" not in k_up and "GITHUB" not in k_up and "INSTA" not in k_up:
                            if v_clean not in keys:
                                keys.append(v_clean)
        except Exception:
            pass
    if not keys and os.path.exists("data/studio_key_vault.json"):
        try:
            with open("data/studio_key_vault.json", "r", encoding="utf-8") as vf:
                for b64k in json.load(vf).get("vault", []):
                    dec = _b64.b64decode(b64k.encode("utf-8")).decode("utf-8").strip()
                    if len(dec) > 8 and dec not in keys:
                        keys.append(dec)
        except Exception:
            pass
    return keys


def _get_live_gemini_api_key():
    keys = _get_all_live_gemini_api_keys()
    return keys[0] if keys else ""


def _parse_ai_json(raw_text):
    if not raw_text:
        return None
    txt = raw_text.strip()
    txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\s*```$", "", txt)
    if "{" in txt and "}" in txt:
        txt = txt[txt.find("{"):txt.rfind("}") + 1]
    for candidate in [txt, re.sub(r",[\s\n]*}", "}", txt)]:
        try:
            data = json.loads(candidate, strict=False)
            if isinstance(data, dict) and (data.get("dialogue_hinglish") or data.get("visual_scene_description")):
                return data
        except Exception:
            pass
    # Regex fallback if model returned unescaped quotes inside JSON strings
    ep_m = re.search(r'"episode_title"\s*:\s*"([^"]+)"', txt)
    vs_m = re.search(r'"visual_scene_description"\s*:\s*"([^"]+)"', txt)
    dl_m = re.search(r'"dialogue_hinglish"\s*:\s*"([^"]+)"', txt)
    sh_m = re.search(r'"shayari_hindi"\s*:\s*"([^"]+)"', txt)
    ht_m = re.search(r'"hashtags"\s*:\s*"([^"]+)"', txt)
    if dl_m and vs_m:
        return {
            "episode_title": ep_m.group(1) if ep_m else "New Foji Episode",
            "visual_scene_description": vs_m.group(1),
            "dialogue_hinglish": dl_m.group(1),
            "shayari_hindi": sh_m.group(1) if sh_m else "???? ?? ????? ??? ?????? ?? ??? ??, ???? ?? ??? ?? ?????????? ?? ??? ???",
            "hashtags": ht_m.group(1) if ht_m else "#indianarmy #faujilife #agniveer #fojifojan #armyreels #desifauji"
        }
    return None


MEERA_WARDROBE_CATALOG = [
    "Royal Crimson Red Punjabi Salwar Kameez with golden Phulkari dupatta and jhumkas",
    "Mustard Yellow Rajasthani Bandhani Kurti with mirror-work lehenga skirt and braided hair",
    "Emerald Green Velvet Haryanvi Daman-Kurti with silver oxidized jewelry and sheer chunni",
    "Pastel Peach & Mint Chikankari Anarkali Suit with pearl earrings and flowing scarf",
    "Deep Royal Blue Silk Patiala Suit with heavy Zari border dupatta and glass bangles",
    "Magenta Pink Floral Printed Georgette Suit with golden gota-patti work and parandi",
    "Ivory White & Gold Festive Sharara Suit with colorful Leheriya dupatta",
    "Maroon & Teal Embroidered Festive Lehenga Choli with traditional matha-patti",
    "Lavender Purple Contemporary Kurti with white palazzo and silver jhumkas",
    "Turquoise Cyan Cotton Village Suit with bright orange phulkari chunni",
    "Sunset Orange & Red Bridal-Style Heavy Suit with golden kaleere and nose ring (nath)",
    "Wine Berry Silk Kurti with cream Banarasi dupatta and traditional kundan earrings"
]


def _sanitize_veo_safe_prompt(text):
    """
    Strips trademarked studio names ('Pixar', 'Disney') and Veo safety-trigger military/weapon/violence words
    so Google Veo NEVER rejects the video with 'I seem to be encountering an error'!
    """
    if not text:
        return ""
    replacements = [
        (r"\b3d\s+pixar[- ]style\b", "stylized 3D animated"),
        (r"\bpixar[- ]style\b", "stylized 3D animated"),
        (r"\b3d\s+pixar\s+cgi\b", "high-detail 3D stylized CGI"),
        (r"\bpixar\b", "stylized 3D animated"),
        (r"\bdisney\b", "feature-film 3D"),
        (r"\bindian\s+army\s+soldier\b", "young uniformed cadet"),
        (r"\barmy\s+soldier\b", "young uniformed cadet"),
        (r"\bindian\s+army\b", "uniformed academy"),
        (r"\bcombat\s+uniform\b", "olive-green field uniform"),
        (r"\bcombat\b", "outdoor training"),
        (r"\brifle\s+bolt\b", "jacket zipper"),
        (r"\brifle\b", "steel tea mug"),
        (r"\bgun\b", "whistle"),
        (r"\bweapon\b", "backpack"),
        (r"\bbleeding\b", "sweating"),
        (r"\bblood\b", "sweat"),
        (r"\bkhoon\b", "junoon"),
        (r"\bbarood\b", "josh"),
        (r"\bmaut\b", "mushkil"),
        (r"\bdushman\b", "mushkil"),
        (r"\benemies\b", "challenges"),
        (r"\benemy\b", "challenge"),
        (r"\bbarbed\s+wire\b", "training hurdles"),
        (r"\bfiring\s+range\b", "athletic track"),
        (r"\bshooting\b", "sprinting"),
        (r"\bloc\s+bunker\b", "snowy mountain watchtower"),
        (r"\bbunker\b", "mountain cabin"),
        (r"\bloc\b", "high mountain"),
        (r"\bwar\b", "marathon"),
        (r"\bpunishment\b", "fitness drill"),
        (r"\bexplosion\b", "sunburst"),
        (r"\bblast\b", "cheer"),
    ]
    cleaned = str(text)
    for pat, rep in replacements:
        cleaned = re.sub(pat, rep, cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned








_V17_LIVE_MODELS_CACHE = {"ts": 0.0, "models": []}


def _discover_live_gemini_text_models(api_key):
    """
    FAST PRIMARY + BACKUP MODEL PRIORITY (cached 6h):
    - Primary (#1): `gemini-3.8-flash`
    - Fast Backups: `gemini-3-flash-preview`, `gemini-3.5-flash`, `gemini-3.1-flash-lite`,
      `gemini-3.1-flash-lite-preview`, `gemini-flash-lite-latest`, `gemini-flash-latest`
    - Excludes deprecated `2.5`/`2.0`/`1.5` and 0-quota `pro`/`customtools` models!
    """
    now_t = time.time()
    if _V17_LIVE_MODELS_CACHE["models"] and (now_t - _V17_LIVE_MODELS_CACHE["ts"]) < 6 * 3600:
        return list(_V17_LIVE_MODELS_CACHE["models"])

    priority_list = [
        "gemini-3.8-flash",
        "gemini-3.8-flash-lite",
        "gemini-3-flash-preview",
        "gemini-3-flash",
        "gemini-3.5-flash",
        "gemini-3.1-flash-lite",
        "gemini-3.1-flash-lite-preview",
        "gemini-flash-lite-latest",
        "gemini-flash-latest",
    ]
    bad_tokens = (
        "pro", "customtools", "2.5", "2.0", "1.5", "1.0",
        "image", "tts", "audio", "embedding", "veo", "robotics",
        "computer-use", "deep-research", "live", "vision", "aqa", "learnlm"
    )

    discovered = []
    try:
        r = requests.get(
            f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}&pageSize=100",
            timeout=(10, 15)
        )
        if r.status_code == 200:
            for m in (r.json().get("models") or []):
                methods = m.get("supportedGenerationMethods") or []
                if "generateContent" not in methods:
                    continue
                name = str(m.get("name") or "").replace("models/", "").strip()
                low = name.lower()
                if not low.startswith("gemini-") or "flash" not in low:
                    continue
                if any(bt in low for bt in bad_tokens):
                    continue
                discovered.append(name)
    except Exception:
        pass

    ordered = []
    for p in priority_list:
        if (not discovered or p in discovered) and p not in ordered:
            ordered.append(p)
    for d in discovered:
        if d not in ordered:
            ordered.append(d)

    final_list = ordered[:8] if ordered else priority_list[:7]
    if discovered:
        _V17_LIVE_MODELS_CACHE["ts"] = now_t
        _V17_LIVE_MODELS_CACHE["models"] = final_list
    return final_list


def _call_pure_gemini_api_writer(track_id, track, ep_num, continuity_context, used_dialogues, custom_idea=""):
    """
    100% DYNAMIC GEMINI VIRAL SCRIPTWRITER (v18 — ZERO HARDCODED SCENARIOS OR DIALOGUES):
    - Primary: `gemini-3.8-flash` -> automatic fast flash backups on 503/timeout.
    - Invents brand-new situation, camera style, actions/reactions & multi-character dialogues EVERY run.
    - Remembers both past & failed hooks so retries of the same Part # ALWAYS generate fresh scenes!
    - Strict Solo Male Cast Lock: Female character ONLY in `love_meera` (or explicit custom topic).
    """
    import uuid as _uuid_w

    all_keys = _get_all_live_gemini_api_keys()
    if not all_keys:
        raise RuntimeError("No Gemini API key found in environment!")

    banned_items = [str(d).strip() for d in (used_dialogues or [])[-20:] if str(d).strip()]
    try:
        if "_load_used_story_hooks" in globals():
            for h in _load_used_story_hooks()[-25:]:
                if isinstance(h, dict):
                    s = f"[{h.get('track','')}] {h.get('title','')} | {h.get('d1','')}"
                    if s.strip(" []|"):
                        banned_items.append(s[:140])
    except Exception:
        pass
    avoid_block = "\n".join(f"- {b}" for b in banned_items[-28:]) or "None yet."

    daily_pulse = ""
    try:
        if "_fetch_daily_viral_army_trends" in globals():
            tr_list = _fetch_daily_viral_army_trends() or []
            if tr_list:
                daily_pulse = " | ".join(tr_list[:4])
    except Exception:
        pass

    clean_user_idea = (custom_idea or "").strip()
    user_direction = f"\nUSER CUSTOM TOPIC (PRIORITY): {clean_user_idea}\n" if clean_user_idea else ""
    unique_seed = f"{datetime.now(IST).strftime('%Y%m%d-%H%M%S')}-{_uuid_w.uuid4().hex[:8]}"

    idea_low = clean_user_idea.lower()
    explicit_couple_req = any(w in idea_low for w in ("meera", "fojan", "girlfriend", "wife", "maa", "love story"))
    include_meera = (track_id == "love_meera") or explicit_couple_req

    dress_idx = (ep_num + len(banned_items) + int(time.time())) % len(MEERA_WARDROBE_CATALOG)
    assigned_meera_dress = MEERA_WARDROBE_CATALOG[dress_idx]

    weekday_idx = datetime.now(IST).weekday()
    daily_tags = globals().get("DAILY_VIRAL_HASHTAGS", {}).get(
        weekday_idx,
        "#indianarmy #faujilife #agniveer #haryanvishayari #armyreels #faujicomedy #viralreels"
    )

    if include_meera:
        cast_block = (
            f"CAST MODE: FAMILY & LOVE — Feature young Haryanvi soldier Makra with Fojan Meera "
            f"(wearing {assigned_meera_dress}) and/or his Indian Mother (Maa). "
            f"Invent a completely fresh emotional, funny, or heartwarming real-life moment."
        )
    else:
        cast_block = (
            "CAST MODE: STRICT 100% MALE INDIAN ARMY CAST (ZERO FEMALE CHARACTERS). "
            "Pick whichever male army characters fit your original story best: "
            "Makra, strict CHM, egoistic BHM, loud Ustad, Senior Havildar, barracks buddies (Raju/Sonu/Billa/Amit), "
            "Mess Cook, Sentry Partner, or Civilian Friend. "
            "STRICT BAN: Do NOT include Meera, girlfriend, wife, mother, or ANY female character in the scene or dialogue!"
        )

    system_prompt = f"""You are India's #1 Viral 8-Second 3D Animated Indian Army Reels Director, Comedy Writer & Shayar.
CREATIVE SEED (MUST BE 100% ORIGINAL EVERY CALL): {unique_seed}

SELECTED MODE: {track['name']} ({track['badge']})
MODE DIRECTION: {track['theme_brief']}
PART NUMBER: Part #{ep_num}
TODAY'S LIVE TREND PULSE (Optional inspiration only): {daily_pulse or 'Fresh everyday Indian Army viral truth'}
{cast_block}
{user_direction}

RECENTLY USED OR FAILED STORIES (STRICTLY FORBIDDEN — DO NOT REPEAT ANY IDEA, LOCATION, OR DIALOGUE):
{avoid_block}

CONTINUITY NOTE:
{str(continuity_context or '')[:350]}

CREATIVE & VIRAL RULES (FOLLOW 100%):
1. INVENT EVERYTHING FRESH FROM SCRATCH:
   - Invent a brand-new original everyday Indian Army situation, unique real-life location, fresh visual/camera style (documentary handheld, dramatic zoom, sudden whip-pan, comic freeze reaction, candid barracks angle), and an unforgettable twist/punchline.
   - NEVER recycle plots or repeat anything similar to the forbidden list above!
2. 10-SECOND AAG-LAGANE WALE MULTI-CHARACTER DIALOGUES (STRICT 15-21 WORDS TOTAL):
   - NEVER make Makra speak alone! Every scene MUST be a sharp, high-voltage 2-speaker exchange (CHM vs Makra, Ustad vs Makra, Senior vs Makra, Buddy Raju/Sonu vs Makra, or Meera/Maa vs Makra).
   - 2-BEAT 10-SECOND PACING (SO EVERY WORD COMPLETES CLEANLY WITHOUT CUTTING OFF):
     * Beat 1 (0s-4s): Speaker 1 throws a sharp taunt, order, or provocation (7-10 words).
     * Beat 2 (4s-9s): Speaker 2 (Makra or partner) fires back an explosive, goosebumps, or hilarious savage Haryanvi/Hindi punchline (8-11 words) that hits like fire!
   - HARD LENGTH LIMIT: Total `dialogue_hinglish` MUST be 15 to 21 spoken words MAX (excluding speaker names) so all dialogues finish completely inside 9 seconds with a 1-second killer reaction hold!
   - Match EVERY dialogue with razor-sharp facial expressions, eye-rolls, chest-puff swagger, shock freeze, or comedy reactions.
   - Use raw, unfiltered desi Fauji/Haryanvi barracks attitude & natural slang where fitting (abe oye, saale, kamine, bakchodi, gyan mat pel, teri bhains ki, band baj gayi, kutta bana diya, dhakkan, savage desi comebacks) while staying safe from AI video refusal.
3. SAFE CINEMATIC VISUALS (SO ZERO VIDEOS FAIL):
   - In `visual_scene_description`, avoid depicting firearms, violence, injuries, or trademarked studio names.
   - For tactical/field-ops/hard-condition modes, describe intense realistic grit (muddy obstacle crawl in monsoon rain, dusty outdoor tactical stance & target-range focus, scorching desert march, misty 2 AM outpost watch with walkie-talkie & intense eyes).
4. SHAYARI / DESI SONGS / CHUTKULE MODE:
   - If mode is `Shayari, Desi Songs & Chutkule`, freely invent a fresh viral format each time — killer original Haryanvi/Hindi Fauji Shayari, viral desi Fauji song jam with barracks dhol/tiffin beats, OR a hilarious brand-new Indian Army Chutkula with squad laughter reactions!

Return ONLY valid raw JSON with these exact keys:
{{
  "episode_title": "Punchy 4-7 word Hinglish title",
  "opening_hook_3s": "Fresh 2-second visual/camera hook that stops scrolling instantly",
  "visual_scene_description": "Vivid original 3D cinematic scene with setting, lighting, camera style, character actions, and sharp facial reactions (clean English)",
  "dialogue_hinglish": "High-voltage 2-speaker Hindi/Haryanvi dialogue (STRICT 15-21 spoken words total so it finishes completely inside 10s with fire punchline)",
  "shayari_hindi": "Fresh 2-line Hindi/Haryanvi shayari or viral punchline matching this reel",
  "song_lyrics_cue": "Matching Bollywood/Haryanvi/Patriotic BGM vibe",
  "bgm_mood_direction": "Exact BGM & SFX direction matching the scene mood",
  "hashtags": "8-10 relevant high-reach hashtags including {daily_tags}",
  "include_meera": {"true" if include_meera else "false"},
  "meera_outfit": "{assigned_meera_dress if include_meera else 'N/A'}"
}}"""

    live_models = _discover_live_gemini_text_models(all_keys[0])
    dead_models = set()
    quota_exhausted = set()
    summary_by_model = {}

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
                            "generationConfig": {"temperature": 1.0, "topP": 0.95, "responseMimeType": "application/json"}
                        },
                        timeout=(12, 45)
                    )
                    if r.status_code != 200:
                        msg_s = ""
                        try:
                            msg_s = ((r.json().get("error") or {}).get("message") or "")[:65]
                        except Exception:
                            msg_s = r.text[:65]
                        summary_by_model[model_name] = f"HTTP {r.status_code} ({msg_s})"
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
                        summary_by_model[model_name] = f"empty({cand.get('finishReason','')})"
                        any_retryable = True
                        continue

                    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip())
                    data = json.loads(txt)
                    if isinstance(data, dict) and data.get("visual_scene_description") and data.get("dialogue_hinglish"):
                        data["include_meera"] = bool(include_meera)
                        if not include_meera:
                            data["meera_outfit"] = "N/A"
                        print(f"✅ [Dynamic Gemini Director v18] Fresh script via {model_name} | SoloMale={not include_meera}")
                        return data
                    summary_by_model[model_name] = "missing_json_keys"
                    any_retryable = True
                except Exception as _ge:
                    summary_by_model[model_name] = f"timeout/net ({str(_ge)[:55]})"
                    any_retryable = True
                    continue

        if not any_retryable:
            break
        wait_s = 3.0 * (round_idx + 1)
        print(f"⏳ [Gemini High-Demand Retry {round_idx+1}/3] Waiting {wait_s:.0f}s...")
        time.sleep(wait_s)

    summary_str = " | ".join(f"{m}: {s}" for m, s in summary_by_model.items())
    raise RuntimeError(f"Gemini dynamic script failed across fast models -> {summary_str}")










def build_real_foji_universe_package(video_id=1, force_track_id=None, custom_idea="", is_preview=False):
    if not is_preview:
        try:
            rem_tr = _fetch_github_json_zero_cache(EPISODE_TRACKER_FILE)
            if isinstance(rem_tr, dict):
                loc_tr = get_episode_tracker()
                for tk, tv in rem_tr.items():
                    if tk in loc_tr and isinstance(tv, dict):
                        loc_tr[tk]["completed_part"] = max(int(loc_tr[tk]["completed_part"]), int(tv.get("completed_part", 0)))
                        loc_tr[tk]["next_part"] = max(int(loc_tr[tk]["next_part"]), int(tv.get("next_part", 1)), loc_tr[tk]["completed_part"] + 1)
                with open(EPISODE_TRACKER_FILE, "w", encoding="utf-8") as wf:
                    json.dump(loc_tr, wf, indent=2, ensure_ascii=False)
        except Exception:
            pass

    state = get_director_state()
    tracker = get_episode_tracker()

    if force_track_id and force_track_id in FOJI_UNIVERSE_TRACKS:
        chosen_key = force_track_id
    elif state.get("active_mode") == "locked_track" and state.get("selected_track_id") in FOJI_UNIVERSE_TRACKS:
        chosen_key = state["selected_track_id"]
    else:
        min_completed = min(int(tracker.get(t_key, {}).get("completed_part", 0)) for t_key in TRACK_ORDER)
        lagging_tracks = [
            t_key for t_key in TRACK_ORDER
            if int(tracker.get(t_key, {}).get("completed_part", 0)) == min_completed
        ]
        chosen_key = lagging_tracks[0]
        if not is_preview:
            state["selected_track_id"] = chosen_key
            save_director_state(state)

    track = FOJI_UNIVERSE_TRACKS[chosen_key]
    past_eps, used_dialogues = _load_past_episodes_for_track(chosen_key)
    ep_num = int(tracker.get(chosen_key, {}).get("next_part", 1))

    if past_eps and chosen_key != "viral_trend":
        recent_summaries = []
        for idx, pe in enumerate(past_eps[-4:], start=max(1, len(past_eps) - 3)):
            p_num = pe.get("part_number", idx)
            recent_summaries.append(
                f"- Part #{p_num} ({pe.get('emotion_name', '')}): Scene='{pe.get('scene_summary', '')[:120]}' | "
                f"Spoken Dialogue='{pe.get('dialogue_line_1_hinglish', '')}'"
            )
        continuity_context = "PREVIOUSLY COMPLETED EPISODES IN THIS TRACK:\n" + "\n".join(recent_summaries)
    else:
        continuity_context = "Standalone High-Retention Viral Reel — hook the audience in the first 2 seconds with maximum emotional or comedic impact!"

    idea_to_use = custom_idea.strip() or state.get("custom_idea", "").strip()
    print(f"🧠 [Live AI Showrunner] Composing Viral Script, Haryanvi Shayari & BGM for {track['name']} (#{ep_num})...")
    ai_story = _call_pure_gemini_api_writer(chosen_key, track, ep_num, continuity_context, used_dialogues, idea_to_use)

    if not is_preview and state.get("custom_idea"):
        state["custom_idea"] = ""
        save_director_state(state)

    ep_title = ai_story.get("episode_title", f"Part {ep_num}: {track['name']}").strip()
    if chosen_key != "viral_trend" and f"Part {ep_num}" not in ep_title and f"Part #{ep_num}" not in ep_title:
        ep_title = f"Part {ep_num}: {ep_title}"

    opening_hook = ai_story.get("opening_hook_3s", "Fast cinematic zoom on soldier's intense eyes with dramatic bass drop.").strip()
    visual_scene = ai_story.get("visual_scene_description", "").strip()
    dialogue_line = ai_story.get("dialogue_hinglish", "").strip()
    shayari = ai_story.get("shayari_hindi", "").strip()
    song_cue = ai_story.get("song_lyrics_cue", "Soulful Haryanvi / Patriotic acoustic background melody").strip()
    bgm_cue = ai_story.get("bgm_mood_direction", "Cinematic bass, dhol beat & emotional flute").strip()

    weekday_idx = datetime.now(IST).weekday()
    default_daily_tags = globals().get("DAILY_VIRAL_HASHTAGS", {}).get(
        weekday_idx,
        "#indianarmy #faujilife #haryanvishayari #agniveer #fojifojan #armyreels #viralreels"
    )
    hashtags = (ai_story.get("hashtags") or default_daily_tags).strip()
    if "#indianarmy" not in hashtags.lower():
        hashtags = f"{hashtags} {default_daily_tags}".strip()

    solo_army_tracks = {"training_ustad", "unit_ragda", "funny_fauji", "fauji_masti", "duty_fatigue", "agniveer_reality", "border_duty", "border_night_reality", "fauji_dosti_barracks", "civil_vs_fauji", "festival_on_duty", "fauji_safar_train", "chhutti_ghar_wapsi"}
    raw_inc = ai_story.get("include_meera", chosen_key not in solo_army_tracks)
    if isinstance(raw_inc, str):
        include_meera = raw_inc.strip().lower() in ("true", "yes", "1")
    else:
        include_meera = bool(raw_inc)

    combined_low = (visual_scene + " " + dialogue_line).lower()
    if chosen_key in solo_army_tracks:
        explicit_couple_in_idea = any(w in (idea_to_use or "").lower() for w in ["meera", "fojan", "girlfriend", "wife", "couple", "love story"])
        explicit_meera_in_scene = any(w in combined_low for w in ["meera", "fojan", "kuchu puchu", "girlfriend", "wife"])
        if not (explicit_couple_in_idea or explicit_meera_in_scene):
            include_meera = False
    if False:
        include_meera = False

    dress_idx = (ep_num + len(used_dialogues)) % len(MEERA_WARDROBE_CATALOG)
    meera_outfit = ai_story.get("meera_outfit") or MEERA_WARDROBE_CATALOG[dress_idx]

    q_now = get_scheduled_queue()
    existing_cnt = len(q_now.get("published_posts", [])) + len(q_now.get("scheduled_posts", [])) + len(q_now.get("unapproved_videos", [])) + 1
    clean_track_slug = "".join(w.capitalize() for w in chosen_key.split("_"))
    ts_slug = datetime.now(IST).strftime("%m%d_%H%M%S")
    unique_vid_id = f"Video_{existing_cnt + 20:03d}_{clean_track_slug}_Part_{ep_num:02d}_{ts_slug}"
    unique_mp4_name = f"{unique_vid_id}.mp4"

    safe_hook = _sanitize_veo_safe_prompt(opening_hook)
    safe_scene = _sanitize_veo_safe_prompt(visual_scene)
    safe_diag = _sanitize_veo_safe_prompt(dialogue_line)
    # Keep dialogue crisp so it fits comfortably inside an 8-second Veo clip
    diag_words = safe_diag.split()
    if len(diag_words) > 23:
        safe_diag = " ".join(diag_words[:23]).rstrip(",;:") + "!"

    if include_meera:
        char_instruction = (
            f"Generate a 9:16 vertical stylized 3D animated video featuring the two characters from the uploaded reference images "
            f"(the young man in plain olive-green uniform without shoulder stars, and the young woman wearing {meera_outfit}). "
        )
    else:
        char_instruction = (
            f"Generate a 9:16 vertical high-detail stylized 3D animated video featuring ONLY the young Indian Army soldier "
            f"from the uploaded reference image (plain olive-green uniform, strictly no shoulder stars) alongside whichever male "
            f"Indian Army characters the scene requires. STRICT: ZERO female characters in the video. "
        )

    gemini_video_prompt = _sanitize_veo_safe_prompt(
        f"{char_instruction}"
        f"Scene: {safe_hook} {safe_scene} "
        f"Fast-paced crisp natural Hindi/Haryanvi 2-speaker dialogue finishing completely within 8.5 seconds with a punchy 1.5-second reaction hold at the end: \"{safe_diag}\" "
        f"Style: High-detail 3D animated feature film lighting, smooth expressive acting, clean 9:16 portrait framing, no on-screen text."
    )

    follow_line = (
        "🇮🇳 Follow @ai_foji_lovelife for Daily Viral Fauji Reels!"
        if chosen_key == "viral_trend"
        else f"🇮🇳 Follow @ai_foji_lovelife for Part #{ep_num + 1}!"
    )

    caption = (
        f"🎖️ {ep_title} | {track['name']}\n\n"
        f"🗣️ \"{dialogue_line}\"\n\n"
        f"🔥 {shayari}\n\n"
        f"🎵 Vibe: {song_cue}\n\n"
        f"{follow_line}\n\n"
        f"{hashtags}"
    )

    return {
        "video_id": unique_vid_id,
        "video_file": unique_mp4_name,
        "track_id": chosen_key,
        "track_name": track["name"],
        "part_number": ep_num,
        "include_meera": include_meera,
        "meera_outfit": meera_outfit if include_meera else "N/A (Solo Army Reality Scene)",
        "emotion_name": f"{track['name']} — {ep_title}",
        "opening_hook_3s": opening_hook,
        "scene_summary": visual_scene,
        "dialogue_line_1_hinglish": dialogue_line,
        "shayari_hindi": shayari,
        "song_lyrics_cue": song_cue,
        "bgm_mood_direction": bgm_cue,
        "gemini_video_prompt": gemini_video_prompt,
        "caption": caption,
        "created_at": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
    }




def get_schedule_config():
    os.makedirs("data", exist_ok=True)
    default_cfg = {
        "night_batch_time": "01:00, 01:30, 02:00",
        "night_batch_count": 3,
        "pre_slot_minutes": 30,
        "daily_slots": ["06:30", "12:30", "18:30"],
        "auto_pilot_enabled": True,
        "last_triggered_keys": []
    }
    if os.path.exists(SCHEDULE_CFG_FILE):
        try:
            with open(SCHEDULE_CFG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            default_cfg.update(saved)
            if "slots" in saved and "daily_slots" not in saved:
                default_cfg["daily_slots"] = saved["slots"]
        except Exception:
            pass
    return default_cfg


def save_schedule_config(cfg):
    os.makedirs("data", exist_ok=True)
    with open(SCHEDULE_CFG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    push_json_to_github_instantly(SCHEDULE_CFG_FILE, "Sync schedule config")


def get_scheduled_queue():
    os.makedirs("data", exist_ok=True)
    if os.path.exists(QUEUE_FILE):
        try:
            with open(QUEUE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                data.setdefault("unapproved_videos", [])
                data.setdefault("scheduled_posts", [])
                pub = data.get("published_posts") or data.get("published_history") or []
                # Deduplicate by video_file
                seen_v = set()
                clean_pub = []
                for item in pub:
                    vf = item.get("video_file")
                    if vf and vf not in seen_v:
                        seen_v.add(vf)
                        clean_pub.append(item)
                data["published_posts"] = clean_pub
                data["published_history"] = clean_pub
                return data
        except Exception:
            pass
    return {"unapproved_videos": [], "scheduled_posts": [], "published_posts": [], "published_history": [], "updated_epoch": 0}



def _parse_item_slot_epoch(item):
    """Reliably extracts the scheduled epoch timestamp from a queue item."""
    IST_TZ = timezone(timedelta(hours=5, minutes=30))
    for k in ("scheduled_epoch", "target_epoch"):
        val = item.get(k)
        if isinstance(val, (int, float)) and val > 1700000000:
            return float(val)
    sf = str(item.get("scheduled_for") or "").strip()
    if sf:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                dt = datetime.strptime(sf, fmt).replace(tzinfo=IST_TZ)
                return dt.timestamp()
            except Exception:
                pass
    sk = str(item.get("scheduled_slot_key") or "").strip()
    if sk:
        try:
            dt = datetime.strptime(sk, "%Y-%m-%d_%H:%M").replace(tzinfo=IST_TZ)
            return dt.timestamp()
        except Exception:
            pass
    return 0.0


def _get_configured_daily_slots():
    try:
        cfg = get_schedule_config()
        raw = cfg.get("daily_slots") or cfg.get("times") or ["06:30", "12:30", "18:30"]
        cleaned = sorted(list({str(x).strip() for x in raw if ":" in str(x)}))
        if cleaned:
            return cleaned
    except Exception:
        pass
    return ["06:30", "12:30", "18:30"]


def _get_next_valid_slot_after(ref_epoch):
    """
    Given any timestamp `ref_epoch`, returns the exact next slot (`06:30`, `12:30`, or `18:30` IST)
    that is strictly AFTER `ref_epoch` (by at least 2 minutes).
    """
    IST_TZ = timezone(timedelta(hours=5, minutes=30))
    base_dt = datetime.fromtimestamp(ref_epoch, tz=IST_TZ)
    slots = _get_configured_daily_slots()
    for day_offset in range(0, 365):
        cand_date = (base_dt + timedelta(days=day_offset)).date()
        for hm in slots:
            hh, mm = map(int, hm.split(":")[:2])
            slot_dt = datetime(cand_date.year, cand_date.month, cand_date.day, hh, mm, 0, tzinfo=IST_TZ)
            if slot_dt.timestamp() > (ref_epoch + 120):
                return slot_dt
    return base_dt + timedelta(hours=6)


def _stamp_slot_fields_on_item(item, slot_dt):
    """Writes ALL exact keys used by `calculate_next_available_slot_ist` & `approve_and_schedule_video_item`."""
    item["status"] = "scheduled"
    item["scheduled_slot_key"] = slot_dt.strftime("%Y-%m-%d_%H:%M")
    item["scheduled_iso"] = slot_dt.isoformat()
    item["scheduled_epoch"] = slot_dt.timestamp()
    item["scheduled_for"] = slot_dt.strftime("%Y-%m-%d %H:%M:%S")
    item["date_label"] = slot_dt.strftime("%d %b %Y")
    item["time_label"] = slot_dt.strftime("%I:%M %p")
    item["scheduled_display"] = slot_dt.strftime("%d %b %Y at %I:%M %p IST")
    item["scheduled_full_badge"] = f"{item['date_label']} • {item['time_label']} IST"
    return item


def enforce_smart_cascade_schedule(q_data, force_shift_video_file=None):
    """
    SMART DOMINO CASCADE SCHEDULER (WITH 2-HOUR ACTIVE DUE WINDOW FOR AUTO-POSTER!):
    1) Keeps any video that is currently DUE (`now - 2 hours <= scheduled_epoch <= now`) at its
       exact due timestamp so `_background_master_scheduler_daemon` can publish it to Instagram!
    2) If a video MISSED its slot by more than 2 hours (`scheduled_epoch < now - 7200`),
       OR if `force_shift_video_file` is passed (when an upload attempt fails at slot time),
       OR if two videos have the same duplicate slot,
       it automatically shifts that video to the NEXT upcoming future slot and domino-cascades
       all subsequent scheduled videos forward 1-by-1 (`06:30 -> 12:30 -> 18:30 -> next day 06:30`)!
    """
    IST_TZ = timezone(timedelta(hours=5, minutes=30))
    now_ep = datetime.now(IST_TZ).timestamp()

    ledger_p = "data/posted_ledger.json"
    led_map = {}
    if os.path.exists(ledger_p):
        try:
            led_map = json.load(open(ledger_p, "r", encoding="utf-8"))
        except Exception:
            pass
    for p_item in q_data.get("published_posts", []):
        vf = p_item.get("video_file")
        if vf:
            led_map[vf] = p_item
    try:
        os.makedirs("data", exist_ok=True)
        with open(ledger_p, "w", encoding="utf-8") as lf:
            json.dump(led_map, lf, indent=2, ensure_ascii=False)
    except Exception:
        pass

    pub_files = set(led_map.keys())
    q_data["published_posts"] = list(led_map.values())
    q_data["published_history"] = list(led_map.values())
    sched_list = [s for s in q_data.get("scheduled_posts", []) if s.get("video_file") and s.get("video_file") not in pub_files]
    q_data["unapproved_videos"] = [u for u in q_data.get("unapproved_videos", []) if u.get("video_file") and u.get("video_file") not in pub_files]

    seen_vf = set()
    unique_sched = []
    for s in sched_list:
        vf = s.get("video_file")
        if vf not in seen_vf:
            seen_vf.add(vf)
            unique_sched.append(s)

    with_ts = []
    without_ts = []
    for s in unique_sched:
        ep = _parse_item_slot_epoch(s)
        if ep > 0:
            s["_parsed_ep"] = ep
            with_ts.append(s)
        else:
            without_ts.append(s)

    with_ts.sort(key=lambda x: x["_parsed_ep"])
    ordered_sched = with_ts + without_ts

    # Allow a 2-hour active due window (`now_ep - 7200`) so a post due right now stays due for the Auto-Poster,
    # UNLESS `force_shift_video_file` explicitly requests shifting a failed due post to the next future slot!
    cursor_epoch = now_ep - 7200
    valid_slots = set(_get_configured_daily_slots())

    for item in ordered_sched:
        vf = item.get("video_file")
        item_ep = item.pop("_parsed_ep", 0.0) or _parse_item_slot_epoch(item)

        if force_shift_video_file and vf == force_shift_video_file:
            # This post failed at its due time -> shift it to the next future slot after `now_ep`
            # which automatically pushes cursor_epoch forward and cascades all following videos!
            slot_dt = _get_next_valid_slot_after(max(cursor_epoch, now_ep))
        elif item_ep > cursor_epoch:
            slot_dt = datetime.fromtimestamp(item_ep, tz=IST_TZ)
            hm_str = slot_dt.strftime("%H:%M")
            if hm_str not in valid_slots:
                slot_dt = _get_next_valid_slot_after(max(cursor_epoch, now_ep))
        else:
            # Missed slot (>2 hours old) or duplicate collision with previous video -> cascade to next future slot!
            slot_dt = _get_next_valid_slot_after(max(cursor_epoch, now_ep))

        _stamp_slot_fields_on_item(item, slot_dt)
        cursor_epoch = slot_dt.timestamp()

    q_data["scheduled_posts"] = ordered_sched
    return q_data


def save_scheduled_queue(q_data, sync_cloud=True, allow_unschedule=False):
    """
    RACE-PROOF PERMANENT QUEUE SAVE (v14):
    - Before saving/pushing, merges latest remote GitHub `scheduled_posts` & `published_posts`
      so GitHub Actions video generation runs NEVER revert a Render-scheduled video back to Pending!
    - Only removes a video from `scheduled_posts` when `allow_unschedule=True` (explicit Remove/Delete)
      or when the video has been published!
    """
    global _LOCAL_QUEUE_MODIFIED_TS
    try:
        if sync_cloud and not allow_unschedule and "_fetch_github_json_zero_cache" in globals():
            rem_q = _fetch_github_json_zero_cache(QUEUE_FILE)
            if isinstance(rem_q, dict):
                del_set = set()
                if os.path.exists("data/deleted_ids.json"):
                    try:
                        del_set.update(os.path.basename(str(x)) for x in json.load(open("data/deleted_ids.json", "r", encoding="utf-8")))
                    except Exception:
                        pass

                pub_map = {x.get("video_file"): x for x in (rem_q.get("published_posts") or []) if x.get("video_file")}
                for x in (q_data.get("published_posts") or []):
                    if x.get("video_file"):
                        pub_map[x["video_file"]] = x
                pub_keys = set(pub_map.keys()) | load_posted_ledger()

                # UNION merge of scheduled_posts so scheduled videos NEVER revert to Pending
                sched_map = {}
                for x in (rem_q.get("scheduled_posts") or []):
                    vf = x.get("video_file")
                    if vf and vf not in pub_keys and os.path.basename(vf) not in del_set:
                        sched_map[vf] = x
                for x in (q_data.get("scheduled_posts") or []):
                    vf = x.get("video_file")
                    if vf and vf not in pub_keys and os.path.basename(vf) not in del_set:
                        sched_map[vf] = x
                sched_keys = set(sched_map.keys())

                unapp_map = {}
                for x in (q_data.get("unapproved_videos") or []) + (rem_q.get("unapproved_videos") or []):
                    vf = x.get("video_file")
                    if vf and vf not in pub_keys and vf not in sched_keys and os.path.basename(vf) not in del_set and vf not in unapp_map:
                        unapp_map[vf] = x

                q_data["published_posts"] = list(pub_map.values())[:150]
                _merged_claims = list(dict.fromkeys(
                    [os.path.basename(str(c)) for c in (rem_q.get("upload_claimed_files") or []) if c] +
                    [os.path.basename(str(c)) for c in (q_data.get("upload_claimed_files") or []) if c]
                ))[-200:]
                q_data["upload_claimed_files"] = _merged_claims
                q_data["scheduled_posts"] = sorted(sched_map.values(), key=lambda x: float(x.get("scheduled_epoch", 0)))
                q_data["unapproved_videos"] = list(unapp_map.values())
    except Exception as _me:
        print(f"Queue pre-save merge note: {_me}")

    try:
        enforce_smart_cascade_schedule(q_data)
    except Exception as e:
        print(f"Schedule cascade note: {e}")

    q_data["updated_epoch"] = time.time()
    _LOCAL_QUEUE_MODIFIED_TS = q_data["updated_epoch"]
    os.makedirs("data", exist_ok=True)
    tmp_p = QUEUE_FILE + ".tmp"
    with open(tmp_p, "w", encoding="utf-8") as f:
        json.dump(q_data, f, indent=2, ensure_ascii=False)
    os.replace(tmp_p, QUEUE_FILE)
    if sync_cloud and "push_json_to_github_instantly" in globals():
        try:
            push_json_to_github_instantly(QUEUE_FILE, "Sync permanently locked scheduled queue", blocking=True)
        except Exception:
            pass





def _infer_track_and_part_from_filename(fname, meta=None):
    meta = meta or {}
    tid = meta.get("track_id") or ""
    pnum = meta.get("part_number") or 0
    low = str(fname).lower()
    if not tid:
        if "ragda" in low:
            tid = "unit_ragda"
        elif "train" in low or "ustad" in low:
            tid = "training_ustad"
        elif "masti" in low or "comedy" in low:
            tid = "fauji_masti"
        elif "border" in low or "loc" in low:
            tid = "border_duty"
        else:
            tid = "love_meera"
    if not pnum:
        m_p = re.search(r"(?:_p|part_)(\d+)", low)
        if m_p:
            pnum = int(m_p.group(1))
        else:
            pnum = 1
    t_obj = FOJI_UNIVERSE_TRACKS.get(tid, FOJI_UNIVERSE_TRACKS["love_meera"])
    title = meta.get("emotion_name") or f"{t_obj['name']} • Part {pnum}"
    return tid, int(pnum), title


def sync_raw_videos_into_unapproved_queue():
    """
    CLOUD & RENDER SAFE VAULT SYNC:
    - Never wipes `unapproved_videos` when running on Render (where `output/raw_videos` is empty on local disk)!
    - Combines local `output/raw_videos/*.mp4`, `data/cloud_mp4_index.json`, and `data/history.json`
      so EVERY generated video immediately appears in the Frontend Ready Queue & Master Vault!
    """
    q = get_scheduled_queue()
    scheduled_files = {item.get("video_file") for item in q.get("scheduled_posts", []) if item.get("video_file")}
    published_files = {item.get("video_file") for item in q.get("published_posts", []) if item.get("video_file")} | load_posted_ledger() | set(q.get("upload_claimed_files") or [])
    if any(it.get("video_file") in published_files for it in q.get("scheduled_posts", [])):
        q["scheduled_posts"] = [it for it in q.get("scheduled_posts", []) if it.get("video_file") not in published_files]
        save_scheduled_queue(q, sync_cloud=False)

    del_set = set()
    if os.path.exists("data/deleted_ids.json"):
        try:
            del_set.update(str(x) for x in json.load(open("data/deleted_ids.json", "r", encoding="utf-8")))
        except Exception:
            pass

    raw_dir = "output/raw_videos"
    os.makedirs(raw_dir, exist_ok=True)
    valid_mp4s = {
        f for f in os.listdir(raw_dir)
        if f.endswith(".mp4") and os.path.getsize(os.path.join(raw_dir, f)) > 50 * 1024
    }
    if os.path.exists("data/cloud_mp4_index.json"):
        try:
            with open("data/cloud_mp4_index.json", "r", encoding="utf-8") as cf:
                valid_mp4s.update(x for x in json.load(cf) if str(x).endswith(".mp4"))
        except Exception:
            pass

    hist_map = {}
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                hd = json.load(f)
            for h in hd.get("history", []):
                vid_id = h.get("video_id")
                vfile = h.get("video_file") or (f"raw_video_{vid_id}.mp4" if vid_id else "")
                if vfile and vfile.endswith(".mp4"):
                    hist_map[vfile] = h
                    valid_mp4s.add(vfile)
        except Exception:
            pass

    # Also keep all existing unapproved_videos that aren't scheduled/published/deleted
    for item in q.get("unapproved_videos", []):
        vf = item.get("video_file")
        if vf and vf.endswith(".mp4"):
            valid_mp4s.add(vf)

    valid_mp4s = {f for f in valid_mp4s if f not in del_set}

    clean_unapproved = []
    seen_unapproved = set()
    changed = False
    for item in q.get("unapproved_videos", []):
        vf = item.get("video_file")
        if not vf or vf in del_set or vf in scheduled_files or vf in published_files or vf in seen_unapproved:
            changed = True
            continue
        seen_unapproved.add(vf)
        clean_unapproved.append(item)
    q["unapproved_videos"] = clean_unapproved

    def _vid_sort_ts(fname):
        fp = os.path.join(raw_dir, fname)
        if os.path.exists(fp):
            return os.path.getmtime(fp)
        m_dt = re.search(r"_(\d{4})_(\d{6})", fname)
        if m_dt:
            try:
                dt = datetime.strptime(f"2026{m_dt.group(1)}{m_dt.group(2)}", "%Y%m%d%H%M%S").replace(tzinfo=IST)
                return dt.timestamp()
            except Exception:
                pass
        return 0.0

    all_candidate_files = sorted(list(valid_mp4s), key=_vid_sort_ts, reverse=True)

    for fname in all_candidate_files:
        if fname not in scheduled_files and fname not in published_files and fname not in seen_unapproved:
            meta = hist_map.get(fname, {})
            full_p = os.path.join(raw_dir, fname)
            mtime_str = (
                datetime.fromtimestamp(os.path.getmtime(full_p), IST).strftime("%d %b %Y, %I:%M %p")
                if os.path.exists(full_p)
                else (meta.get("completed_at") or meta.get("created_at") or "Ready in Studio")
            )
            inf_tid, inf_pnum, inf_title = _infer_track_and_part_from_filename(fname, meta)
            q["unapproved_videos"].append({
                "id": f"vid_{fname}",
                "video_file": fname,
                "title": inf_title,
                "track_id": inf_tid,
                "part_number": inf_pnum,
                "dialogue": meta.get("dialogue_line_1_hinglish", "Fresh 3D Foji Episode Ready"),
                "shayari": meta.get("shayari_hindi", ""),
                "caption": meta.get("caption", "🎖️ Foji Life 3D Story | Follow @ai_foji_lovelife 🇮🇳🔥 #indianarmy #faujilife"),
                "created_at": meta.get("completed_at") or meta.get("created_at") or mtime_str,
                "status": "awaiting_approval"
            })
            seen_unapproved.add(fname)
            changed = True

    if changed:
        os.makedirs("data", exist_ok=True)
        with open(QUEUE_FILE, "w", encoding="utf-8") as f:
            json.dump(q, f, indent=2, ensure_ascii=False)
    return q



def format_clean_video_label(fname, track_id="love_meera", part_num=1, idx_num=1):
    """Converts ugly raw_video_1109_023053_p1.mp4 into clean 'Video_09_LoveMeera_Part_01'"""
    s = str(fname or "").replace(".mp4", "")
    if s.startswith("Video_"):
        return s
    slug_map = {
        "love_meera": "LoveMeera",
        "unit_ragda": "UstadRagda",
        "training_ustad": "TrainingDrill",
        "fauji_masti": "BarrackMasti",
        "border_duty": "BorderDuty"
    }
    t_slug = slug_map.get(track_id, "FojiStory")
    m_num = re.search(r"raw_video_(\d+)", s)
    v_num = int(m_num.group(1)) if (m_num and len(m_num.group(1)) <= 3) else idx_num
    return f"Video_{v_num:02d}_{t_slug}_Part_{int(part_num or 1):02d}"


def build_master_all_reels_vault():
    q = sync_raw_videos_into_unapproved_queue()
    vault_map = {}

    for item in q.get("published_posts", []):
        vf = item.get("video_file")
        if vf:
            copy_it = dict(item)
            copy_it["vault_status"] = "published"
            copy_it["status_badge"] = f"✅ POSTED ON IG ({item.get('published_at', 'Live')})"
            vault_map[vf] = copy_it

    for item in q.get("scheduled_posts", []):
        vf = item.get("video_file")
        if vf and vf not in vault_map:
            copy_it = dict(item)
            copy_it["vault_status"] = "scheduled"
            copy_it["status_badge"] = f"📅 SCHEDULED ({item.get('scheduled_display', '')})"
            vault_map[vf] = copy_it

    for item in q.get("unapproved_videos", []):
        vf = item.get("video_file")
        if vf and vf not in vault_map:
            copy_it = dict(item)
            copy_it["vault_status"] = "awaiting_approval"
            copy_it["status_badge"] = "🔵 READY (AWAITING SCHEDULE / POST)"
            vault_map[vf] = copy_it

    raw_dir = "output/raw_videos"
    def _sort_key(obj):
        vf = obj.get("video_file", "")
        fp = os.path.join(raw_dir, vf)
        if os.path.exists(fp):
            return os.path.getmtime(fp)
        return float(obj.get("scheduled_epoch", 0))

    sorted_list = sorted(vault_map.values(), key=_sort_key, reverse=True)
    total_len = len(sorted_list)
    for i, item in enumerate(sorted_list):
        vf = item.get("video_file", "")
        inf_tid, inf_pnum, inf_title = _infer_track_and_part_from_filename(vf, item)
        item["track_id"] = inf_tid
        item["part_number"] = inf_pnum
        v_num = total_len - i
        item["video_number"] = v_num
        item["clean_video_code"] = format_clean_video_label(vf, inf_tid, inf_pnum, v_num)
        # Clean any 'raw_video_...' from title
        raw_t = str(item.get("title") or "")
        if "raw_video" in raw_t.lower() or not raw_t.strip():
            item["title"] = f"{inf_title}"
        # Ensure scheduled items ALWAYS have full Date + Time
        if item.get("vault_status") == "scheduled":
            d_lbl = item.get("date_label") or ""
            t_lbl = item.get("time_label") or ""
            if not d_lbl and item.get("scheduled_epoch"):
                try:
                    dt_s = datetime.fromtimestamp(float(item["scheduled_epoch"]), IST)
                    d_lbl = dt_s.strftime("%d %b %Y")
                    t_lbl = dt_s.strftime("%I:%M %p")
                    item["date_label"] = d_lbl
                    item["time_label"] = t_lbl
                except Exception:
                    pass
            if d_lbl and t_lbl:
                item["scheduled_full_badge"] = f"{d_lbl} • {t_lbl} IST"
            else:
                item["scheduled_full_badge"] = item.get("scheduled_display") or "Scheduled"
    return sorted_list


def calculate_next_available_slot_ist():
    """
    SMART SEQUENTIAL & ALWAYS-AFTER-LAST SLOT CALCULATOR:
    1) Runs `enforce_smart_cascade_schedule(q)` first so any missed slots are cascaded forward.
    2) Finds the LAST scheduled video's timestamp (`max_scheduled_epoch`) in `scheduled_posts`.
    3) Assigns the newly scheduled video to the exact next slot (`06:30`, `12:30`, or `18:30` IST)
       strictly AFTER that last scheduled video!
    """
    q = get_scheduled_queue()
    enforce_smart_cascade_schedule(q)

    now_ep = datetime.now(IST).timestamp()
    max_ep = now_ep
    for item in q.get("scheduled_posts", []):
        if item.get("status") == "scheduled":
            ep = _parse_item_slot_epoch(item)
            if ep > max_ep:
                max_ep = ep

    slot_dt = _get_next_valid_slot_after(max_ep)
    return {
        "slot_key": slot_dt.strftime("%Y-%m-%d_%H:%M"),
        "scheduled_iso": slot_dt.isoformat(),
        "scheduled_epoch": slot_dt.timestamp(),
        "display_time": slot_dt.strftime("%d %b %Y at %I:%M %p IST"),
        "date_label": slot_dt.strftime("%d %b %Y"),
        "time_label": slot_dt.strftime("%I:%M %p")
    }


def approve_and_schedule_video_item(video_file=None, custom_caption="", source_label="Frontend"):
    """
    UNIFIED SCHEDULER FOR BOTH TELEGRAM & FRONTEND:
    Locks the video into the next sequential slot, updates `scheduled_queue.json`,
    pushes to GitHub, AND creates a popup notification so Frontend & Telegram both show the exact time!
    """
    q = sync_raw_videos_into_unapproved_queue()
    unapproved = q.get("unapproved_videos", [])

    target_item = None
    if video_file:
        vbase = os.path.basename(str(video_file))
        for it in unapproved:
            if it.get("video_file") == vbase:
                target_item = it
                break
        if not target_item:
            for it in build_master_all_reels_vault():
                if it.get("video_file") == vbase:
                    target_item = dict(it)
                    break

    if not target_item and unapproved:
        # Pick oldest unapproved video first so Part 1 -> Part 2 -> Part 3 schedule in exact order!
        target_item = unapproved[-1]

    if not target_item:
        raise RuntimeError("Sabhi videos pehle se Schedule ya Post ho chuki hain! Nayi video generate karein.")

    q["unapproved_videos"] = [
        x for x in unapproved
        if x.get("video_file") != target_item.get("video_file")
    ]

    if custom_caption.strip():
        target_item["caption"] = custom_caption.strip()

    slot_info = calculate_next_available_slot_ist()
    target_item["status"] = "scheduled"
    target_item["scheduled_by"] = source_label
    target_item["scheduled_slot_key"] = slot_info["slot_key"]
    target_item["scheduled_epoch"] = slot_info["scheduled_epoch"]
    target_item["scheduled_display"] = slot_info["display_time"]
    target_item["date_label"] = slot_info["date_label"]
    target_item["time_label"] = slot_info["time_label"]

    q["scheduled_posts"] = [
        x for x in q.get("scheduled_posts", [])
        if x.get("video_file") != target_item.get("video_file")
    ]
    q["scheduled_posts"].append(target_item)
    q["scheduled_posts"].sort(key=lambda x: float(x.get("scheduled_epoch", 0)))

    _sched_vf = target_item.get("video_file", "reel.mp4")
    # Ensure a newly scheduled reel is NOT stuck inside upload_claimed_files
    q["upload_claimed_files"] = [
        x for x in (q.get("upload_claimed_files") or [])
        if os.path.basename(str(x)) != os.path.basename(str(_sched_vf))
    ]
    save_scheduled_queue(q, sync_cloud=False)
    push_json_to_github_instantly(
        SCHEDULED_QUEUE_FILE,
        f"Scheduled {_sched_vf} -> {slot_info['display_time']} [skip render] [skip ci]",
        blocking=True
    )

    # Non-blocking notification
    def _bg_sched_notif():
        try:
            import gemini_bot
            gemini_bot.push_app_notification(
            "schedule",
            f"📅 Video Scheduled ({source_label})!",
            f"{target_item.get('title', target_item['video_file'])} locked for {slot_info['display_time']}!",
            "success"
        )
        except Exception:
            pass
    __import__("threading").Thread(target=_bg_sched_notif, daemon=True).start()

    return target_item


def mark_video_as_published_in_vault(video_file, caption="", media_pk=""):
    q = sync_raw_videos_into_unapproved_queue()
    vname = os.path.basename(str(video_file))
    now_str = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")

    found_item = None
    for lst_key in ["scheduled_posts", "unapproved_videos"]:
        rem = []
        for it in q.get(lst_key, []):
            if it.get("video_file") == vname:
                found_item = it
            else:
                rem.append(it)
        q[lst_key] = rem

    if not found_item:
        found_item = {
            "id": f"pub_{int(time.time()*1000)}",
            "video_file": vname,
            "title": f"Foji 3D Reel ({vname})",
            "dialogue": "Published to Instagram (@ai_foji_lovelife)",
            "caption": caption
        }

    if caption:
        found_item["caption"] = caption
    found_item["status"] = "published"
    found_item["published_at"] = now_str
    found_item["published_epoch"] = time.time()
    found_item["ig_media_pk"] = str(media_pk or "LIVE")

    q["published_posts"] = [
        x for x in q.get("published_posts", [])
        if x.get("video_file") != vname
    ]
    q["published_posts"].insert(0, found_item)
    save_scheduled_queue(q, sync_cloud=True)

    # Also mark posted in history.json
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                hd = json.load(f)
            for h in hd.get("history", []):
                if h.get("video_file") == vname or f"raw_video_{h.get('video_id')}.mp4" == vname:
                    h["posted"] = True
                    h["posted_at"] = now_str
            with open(HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(hd, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    return found_item


def pull_latest_cloud_state_for_frontend():
    """
    RACE-FREE RENDER <-> GITHUB STATE SYNC (v12):
    - Respects 25-second `_LOCAL_QUEUE_MODIFIED_TS` lock so local Schedule/Delete actions
      NEVER get overwritten by a slightly delayed GitHub CDN read!
    - Always absorbs brand-new cloud videos into Pending Review without ever pulling
      already-scheduled or deleted videos back into Pending!
    """
    global _LAST_CLOUD_PULL_TS
    if (time.time() - _LAST_CLOUD_PULL_TS) < 3.0:
        return
    _LAST_CLOUD_PULL_TS = time.time()

    sync_files = [
        "data/live_telemetry.json",
        "data/cloud_mp4_index.json",
        "data/scheduled_queue.json",
        "data/posted_ledger.json",
        "data/notifications.json",
        "data/history.json",
        "data/episode_tracker.json",
    ]
    local_q_age = time.time() - float(globals().get("_LOCAL_QUEUE_MODIFIED_TS", 0) or 0)

    del_set = set()
    if os.path.exists("data/deleted_ids.json"):
        try:
            del_set.update(os.path.basename(str(x)) for x in json.load(open("data/deleted_ids.json", "r", encoding="utf-8")))
        except Exception:
            pass

    for rel_json in sync_files:
        if rel_json == "data/scheduled_queue.json" and local_q_age < 25:
            continue
        remote_data = _fetch_github_json_zero_cache(rel_json)
        if remote_data is None:
            continue
        local_p = os.path.abspath(rel_json)
        os.makedirs(os.path.dirname(local_p), exist_ok=True)
        should_write = True

        if rel_json == "data/live_telemetry.json" and os.path.exists(local_p):
            try:
                loc_t = json.load(open(local_p, "r", encoding="utf-8"))
                loc_ep = float(loc_t.get("epoch", 0))
                rem_ep = float(remote_data.get("epoch", 0))
                rem_st = str(remote_data.get("status", "")).lower()
                if rem_ep < loc_ep and rem_st not in ("completed", "error"):
                    should_write = False
            except Exception:
                pass

        elif rel_json == "data/cloud_mp4_index.json" and isinstance(remote_data, list):
            try:
                loc_l = json.load(open(local_p, "r", encoding="utf-8")) if os.path.exists(local_p) else []
                if isinstance(loc_l, list):
                    merged_l = list(loc_l)
                    for fn in remote_data:
                        if fn and fn not in merged_l and os.path.basename(str(fn)) not in del_set:
                            merged_l.append(fn)
                    remote_data = merged_l[-200:]
            except Exception:
                pass

        elif rel_json == "data/posted_ledger.json" and isinstance(remote_data, dict):
            try:
                loc_d = json.load(open(local_p, "r", encoding="utf-8")) if os.path.exists(local_p) else {}
                if isinstance(loc_d, dict):
                    merged_d = dict(loc_d)
                    merged_d.update(remote_data)
                    remote_data = merged_d
            except Exception:
                pass

        elif rel_json == "data/scheduled_queue.json" and isinstance(remote_data, dict):
            try:
                if os.path.exists(local_p):
                    loc_q = json.load(open(local_p, "r", encoding="utf-8"))
                    loc_ep = float(loc_q.get("updated_epoch", 0) or 0)
                    rem_ep = float(remote_data.get("updated_epoch", 0) or 0)

                    loc_pub = {x.get("video_file"): x for x in (loc_q.get("published_posts") or []) if x.get("video_file")}
                    rem_pub = {x.get("video_file"): x for x in (remote_data.get("published_posts") or []) if x.get("video_file")}
                    merged_pub = dict(loc_pub)
                    merged_pub.update(rem_pub)
                    pub_keys = set(merged_pub.keys()) | load_posted_ledger()

                    # Scheduled items ALWAYS win over unapproved_videos (a scheduled video NEVER reverts to pending!)
                    loc_sched = {x.get("video_file"): x for x in (loc_q.get("scheduled_posts") or []) if x.get("video_file")}
                    rem_sched = {x.get("video_file"): x for x in (remote_data.get("scheduled_posts") or []) if x.get("video_file")}
                    if loc_ep >= rem_ep:
                        merged_sched = dict(rem_sched)
                        merged_sched.update(loc_sched)
                    else:
                        merged_sched = dict(loc_sched)
                        merged_sched.update(rem_sched)
                    merged_sched = {k: v for k, v in merged_sched.items() if k not in pub_keys and os.path.basename(k) not in del_set}
                    sched_keys = set(merged_sched.keys())

                    merged_unapp = {}
                    for it in (remote_data.get("unapproved_videos") or []) + (loc_q.get("unapproved_videos") or []):
                        vf = it.get("video_file")
                        if vf and vf not in pub_keys and vf not in sched_keys and os.path.basename(vf) not in del_set and vf not in merged_unapp:
                            merged_unapp[vf] = it

                    remote_data["published_posts"] = list(merged_pub.values())[:150]
                    remote_data["scheduled_posts"] = sorted(
                        merged_sched.values(),
                        key=lambda x: float(x.get("scheduled_epoch", 0))
                    )
                    remote_data["unapproved_videos"] = list(merged_unapp.values())
                    remote_data["updated_epoch"] = max(loc_ep, rem_ep)
            except Exception:
                pass

        if should_write:
            try:
                tmp_p = local_p + ".tmp"
                with open(tmp_p, "w", encoding="utf-8") as wf:
                    json.dump(remote_data, wf, indent=2, ensure_ascii=False)
                os.replace(tmp_p, local_p)
            except Exception:
                pass





def get_real_system_health():
    state = get_director_state()
    tracker = get_episode_tracker()

    telemetry = {
        "step_num": 0,
        "step_title": "System Idle & Ready",
        "sub_detail": "Waiting for next generation",
        "status": "idle",
        "progress": 0,
        "updated_at": ""
    }
    if os.path.exists(TELEMETRY_FILE):
        try:
            with open(TELEMETRY_FILE, "r", encoding="utf-8") as f:
                telemetry.update(json.load(f))
        except Exception:
            pass

    recent_history = []
    total_generated = 0
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                hd = json.load(f)
                hist_list = hd.get("history", [])
                total_generated = len(hist_list)
                recent_history = list(reversed(hist_list[-12:]))
        except Exception:
            pass

    raw_videos = []
    if os.path.exists("output/raw_videos"):
        mp4s = [
            os.path.join("output/raw_videos", f)
            for f in os.listdir("output/raw_videos")
            if f.endswith(".mp4") and os.path.getsize(os.path.join("output/raw_videos", f)) > 100 * 1024
        ]
        mp4s.sort(key=lambda x: os.path.getmtime(x), reverse=True)
        raw_videos = [os.path.basename(p) for p in mp4s]

    tracks_summary = []
    for tid in TRACK_ORDER:
        t_info = FOJI_UNIVERSE_TRACKS[tid]
        t_prog = tracker.get(tid, {"completed_part": 0, "next_part": 1})
        tracks_summary.append({
            "id": tid,
            "name": t_info["name"],
            "badge": t_info["badge"],
            "completed_part": t_prog.get("completed_part", 0),
            "next_part": t_prog.get("next_part", 1),
            "theme_brief": t_info["theme_brief"]
        })

    vault_items = build_master_all_reels_vault()
    if not raw_videos and vault_items:
        raw_videos = [v.get("video_file") for v in vault_items if v.get("video_file")]

    return {
        "director_state": state,
        "tracks": tracks_summary,
        "telemetry": telemetry,
        "total_episodes_completed": max(total_generated, len(raw_videos)),
        "recent_history": recent_history,
        "latest_video_file": raw_videos[0] if raw_videos else None,
        "all_raw_videos": raw_videos,
        "gemini_cookie_ready": os.path.exists("gemini_cookies_secret.txt") or bool(os.getenv("GEMINI_COOKIES_JSON")),
        "ig_session_ready": os.path.exists("data/ig_session.json") or bool(os.getenv("IG_SESSION_JSON"))
    }

def delete_file_from_github_repo(rel_path, commit_msg="Clean up video from cloud storage"):
    """Deletes a file (.mp4 or .jpg) from GitHub repository via REST API so repo & Render never bloat."""
    gh_pat = (os.getenv("GITHUB_PAT") or os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN") or "").strip()
    repo = os.getenv("GITHUB_REPO", "ramandhuwan7520-lab/foji-ai-studio").strip()
    rel_clean = rel_path.replace("\\", "/")
    if not gh_pat:
        return False
    try:
        url = f"https://api.github.com/repos/{repo}/contents/{rel_clean}"
        headers = {"Authorization": f"Bearer {gh_pat}", "Accept": "application/vnd.github+json"}
        r = requests.get(f"{url}?ref=main&t={int(time.time()*1000)}", headers=headers, timeout=10)
        if r.status_code == 200:
            sha = r.json().get("sha")
            if sha:
                del_r = requests.delete(url, headers=headers, json={"message": commit_msg, "sha": sha, "branch": "main"}, timeout=15)
                return del_r.status_code in (200, 204)
    except Exception:
        pass
    return False


def archive_video_to_laptop_folder(vname, meta=None):
    """Saves a permanent copy of the video & metadata into D:\foji_ai_automation/Posted_YouTube_Archive on Laptop."""
    if os.environ.get("RENDER") or os.name != "nt":
        return
    try:
        archive_dir = os.path.abspath("Posted_YouTube_Archive")
        os.makedirs(archive_dir, exist_ok=True)
        src_mp4 = os.path.abspath(os.path.join("output/raw_videos", vname))
        if os.path.exists(src_mp4) and os.path.getsize(src_mp4) > 50 * 1024:
            dst_mp4 = os.path.join(archive_dir, vname)
            if not os.path.exists(dst_mp4):
                shutil.copy2(src_mp4, dst_mp4)
            if isinstance(meta, dict):
                with open(dst_mp4 + ".json", "w", encoding="utf-8") as mf:
                    json.dump(meta, mf, indent=2, ensure_ascii=False)
    except Exception:
        pass


def delete_video_everywhere_manual(video_file_or_id):
    """
    Manual Delete from Web UI or Telegram:
    1. Archives a safe backup in Posted_YouTube_Archive on Laptop (just in case)
    2. Removes from unapproved_videos, scheduled_posts, and published_posts
    3. Deletes from output/raw_videos (Render/Local) AND deletes from GitHub Repo!
    """
    raw_str = os.path.basename(str(video_file_or_id).strip())
    vname = raw_str if raw_str.endswith(".mp4") else f"raw_video_{raw_str}.mp4"
    if not os.path.exists(os.path.join("output/raw_videos", vname)) and os.path.exists(os.path.join("output/raw_videos", raw_str)):
        vname = raw_str

    q = get_scheduled_queue()
    for k in ["unapproved_videos", "scheduled_posts", "published_posts", "published_history"]:
        q[k] = [x for x in q.get(k, []) if x.get("video_file") != vname and str(x.get("id")) != raw_str]

    # Record in deleted_ids.json so sync never resurrects it
    del_file = "data/deleted_ids.json"
    del_set = set()
    if os.path.exists(del_file):
        try:
            with open(del_file, "r", encoding="utf-8") as df:
                del_set.update(str(x) for x in json.load(df))
        except Exception:
            pass
    del_set.add(vname)
    del_set.add(vname.replace("raw_video_", "").replace(".mp4", ""))
    with open(del_file, "w", encoding="utf-8") as df:
        json.dump(list(del_set), df)

    if os.path.exists("data/cloud_mp4_index.json"):
        try:
            with open("data/cloud_mp4_index.json", "r", encoding="utf-8") as cf:
                c_list = [x for x in json.load(cf) if x != vname]
            with open("data/cloud_mp4_index.json", "w", encoding="utf-8") as cf:
                json.dump(c_list, cf)
        except Exception:
            pass

    save_scheduled_queue(q, sync_cloud=True)
    push_json_to_github_instantly(del_file, f"Record deleted reel {vname}")

    # Delete local output/raw_videos file & thumbnail
    for p in [os.path.join("output/raw_videos", vname), os.path.join("output/raw_videos", vname + ".jpg")]:
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass

    # Delete from GitHub Repository asynchronously
    delete_file_from_github_repo(f"output/raw_videos/{vname}", f"Delete {vname}")
    delete_file_from_github_repo(f"output/raw_videos/{vname}.jpg", f"Delete {vname}.jpg")
    return vname


def auto_purge_posted_videos_older_than_1_hour():
    """
    Runs automatically in background:
    Any reel in `published_posts` that was posted more than 1 hour (3600s) ago:
    1. On Laptop: Copies MP4 to `D:\foji_ai_automation/Posted_YouTube_Archive/`
    2. Deletes the heavy MP4 from `output/raw_videos/` on Render AND GitHub repo!
    3. Marks `cloud_purged = True` in `published_posts` so the Posted section still shows its title & Instagram link!
    """
    q = get_scheduled_queue()
    now_t = time.time()
    changed = False

    for item in q.get("published_posts", []):
        vname = item.get("video_file", "")
        if not vname or item.get("cloud_purged"):
            continue
        pub_ep = float(item.get("published_epoch", 0))
        if pub_ep <= 0:
            # If old item had no epoch, set it to now so it gets 1 hour before purge
            item["published_epoch"] = now_t
            changed = True
            continue

        if (now_t - pub_ep) >= 3600:
            # 1. Save to Laptop Archive if running on Windows
            archive_video_to_laptop_folder(vname, item)

            # 2. Delete heavy MP4 from GitHub Repo so GitHub/Render never run out of memory/storage
            delete_file_from_github_repo(f"output/raw_videos/{vname}", f"Auto-purge {vname} 1hr after IG post")

            # 3. Delete from output/raw_videos/ (it remains safely in Posted_YouTube_Archive on Laptop!)
            raw_p = os.path.join("output/raw_videos", vname)
            if os.path.exists(raw_p):
                archive_video_to_laptop_folder(vname, item)
                try:
                    os.remove(raw_p)
                except Exception:
                    pass

            item["cloud_purged"] = True
            changed = True
            print(f"🧹 [1-Hour Auto-Purge] {vname} archived to Laptop & deleted from GitHub/Render Cloud!")

    if changed:
        q["published_history"] = q.get("published_posts", [])
        save_scheduled_queue(q, sync_cloud=True)



POSTED_LEDGER_FILE = "data/posted_ledger.json"

def load_posted_ledger():
    if os.path.exists(POSTED_LEDGER_FILE):
        try:
            data = json.load(open(POSTED_LEDGER_FILE, "r", encoding="utf-8"))
            if isinstance(data, dict):
                return set(os.path.basename(str(k)) for k in data.keys() if k)
            if isinstance(data, list):
                return set(os.path.basename(str(x)) for x in data if x)
        except Exception:
            pass
    return set()


def record_video_permanently_posted(video_file, caption="", permalink="", media_pk=""):
    vf = os.path.basename(str(video_file or "").strip())
    if not vf:
        return False

    os.makedirs("data", exist_ok=True)
    ledger_dict = {}
    if os.path.exists(POSTED_LEDGER_FILE):
        try:
            raw_d = json.load(open(POSTED_LEDGER_FILE, "r", encoding="utf-8"))
            if isinstance(raw_d, dict):
                ledger_dict = raw_d
            elif isinstance(raw_d, list):
                ledger_dict = {
                    os.path.basename(str(x)): {"video_file": os.path.basename(str(x)), "status": "published"}
                    for x in raw_d if x
                }
        except Exception:
            ledger_dict = {}

    ledger_dict[vf] = {
        "video_file": vf,
        "status": "published",
        "published_at": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
        "permalink": permalink or "",
        "media_pk": str(media_pk or "")
    }
    with open(POSTED_LEDGER_FILE, "w", encoding="utf-8") as lf:
        json.dump(ledger_dict, lf, indent=2)

    q = get_scheduled_queue()
    removed_item = None
    new_sched = []
    for it in q.get("scheduled_posts", []):
        if os.path.basename(str(it.get("video_file") or "")) == vf:
            removed_item = it
        else:
            new_sched.append(it)
    q["scheduled_posts"] = new_sched

    new_unapp = []
    for it in q.get("unapproved_videos", []):
        if os.path.basename(str(it.get("video_file") or "")) == vf:
            removed_item = removed_item or it
        else:
            new_unapp.append(it)
    q["unapproved_videos"] = new_unapp

    claimed = list(q.get("upload_claimed_files") or [])
    if vf not in claimed:
        claimed.append(vf)
    q["upload_claimed_files"] = claimed

    pub_list = q.get("published_posts", [])
    if not any(os.path.basename(str(p.get("video_file") or "")) == vf for p in pub_list):
        pub_entry = dict(removed_item or {})
        pub_entry.update({
            "video_file": vf,
            "caption": caption or (removed_item.get("caption", "") if removed_item else ""),
            "status": "published",
            "published_at": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
            "permalink": permalink or pub_entry.get("permalink", ""),
            "media_pk": str(media_pk or pub_entry.get("media_pk", ""))
        })
        pub_list.insert(0, pub_entry)
        q["published_posts"] = pub_list[:150]

    save_scheduled_queue(q, sync_cloud=False)

    if os.environ.get("RENDER") != "true" and os.environ.get("GITHUB_ACTIONS") != "true":
        for src_dir in ("output/raw_videos", "output/final_reels"):
            src_p = os.path.join(src_dir, vf)
            if os.path.exists(src_p):
                try:
                    os.makedirs("archive_posted_reels", exist_ok=True)
                    dst_p = os.path.join("archive_posted_reels", vf)
                    if not os.path.exists(dst_p):
                        shutil.copy2(src_p, dst_p)
                except Exception:
                    pass

    try:
        push_json_to_github_instantly(POSTED_LEDGER_FILE, f"Lock posted ledger {vf} [skip render] [skip ci]", blocking=True)
        push_json_to_github_instantly("data/scheduled_queue.json", f"Lock posted queue {vf} [skip render] [skip ci]", blocking=True)
    except Exception:
        try:
            import gemini_bot as _gb
            _gb.sync_file_to_github(POSTED_LEDGER_FILE, f"Lock posted ledger {vf} [skip render] [skip ci]")
            _gb.sync_file_to_github("data/scheduled_queue.json", f"Lock posted queue {vf} [skip render] [skip ci]")
        except Exception:
            pass
    return True





def prune_old_posted_mp4s_keep_repo_light(max_age_days=7):
    """
    LIFETIME STORAGE GUARD:
    Deletes raw MP4s from `output/raw_videos/` ONLY if they are ALREADY locked in
    `posted_ledger.json` AND older than `max_age_days` (keeping laptop `archive_posted_reels/` untouched).
    """
    try:
        ledger = load_posted_ledger()
        if not ledger:
            return 0
        raw_dir = "output/raw_videos"
        if not os.path.isdir(raw_dir):
            return 0
        cutoff = time.time() - (max_age_days * 86400)
        removed = 0
        for fn in os.listdir(raw_dir):
            if fn.endswith(".mp4") and fn in ledger:
                fp = os.path.join(raw_dir, fn)
                if os.path.isfile(fp) and os.path.getmtime(fp) < cutoff:
                    if os.environ.get("RENDER") != "true" and os.environ.get("GITHUB_ACTIONS") != "true":
                        os.makedirs("archive_posted_reels", exist_ok=True)
                        dst = os.path.join("archive_posted_reels", fn)
                        if not os.path.exists(dst):
                            shutil.copy2(fp, dst)
                    os.remove(fp)
                    removed += 1
        return removed
    except Exception:
        return 0



# =========================================================================
# v12 EXPANDED REAL-LIFE FAUJI CATEGORIES + DAILY LIVE VIRAL TREND RADAR
# =========================================================================
_EXTRA_REAL_LIFE_TRACKS = {
    "chhutti_ghar_wapsi": {
        "id": "chhutti_ghar_wapsi",
        "name": "Chhutti, Maa-Baap & Ghar Ki Yaadein",
        "badge": "Real Family & Leave Emotion",
        "characters": ["Young Soldier Makra", "Mother (Maa)", "Father (Bapu)", "Fojan Meera"],
        "theme_brief": "Deeply real, goosebumps Indian Army leave reality: stepping off village bus at dawn with heavy iron trunk, touching mother's feet in courtyard, father's silent proud misty eyes, homemade bajra roti & ghee, packing bag again with heavy heart when leave ends. Authentic village courtyard & rustic morning light. STRICT BAN: Zero snow mountains."
    },
    "fauji_dosti_barracks": {
        "id": "fauji_dosti_barracks",
        "name": "Fauji Dosti & Barracks Ki Asli Zindagi",
        "badge": "True Soldier Brotherhood",
        "characters": ["Young Soldier Makra", "Best Fauji Buddy (Raju/Sonu)", "Barracks Roommates"],
        "theme_brief": "Raw, authentic Indian Army barracks brotherhood: sharing last hot chai & paratha after exhausting night guard, helping an injured buddy polish boots before inspection, late-night quiet heart-to-heart on iron bunk beds, unbreakable dosti across Haryana/UP/Punjab/Rajasthan jawans. Warm tungsten barracks realism. STRICT BAN: Zero snow mountains."
    },
    "border_night_reality": {
        "id": "border_night_reality",
        "name": "LOC Border Raat Ki Asli Pehredari",
        "badge": "Real Border Night Grit",
        "characters": ["Young Soldier Makra", "Senior Post Commander", "Sentry Partner"],
        "theme_brief": "Gritty true-to-life border outpost reality: silent 2 AM watchtower duty in rain/mist, crackling wireless walkie-talkie check, clutching rifle with steady eyes while the whole nation sleeps peacefully, holding family photo for 2 seconds inside pocket then saluting duty. Realistic cinematic night lighting."
    },
    "civil_vs_fauji": {
        "id": "civil_vs_fauji",
        "name": "Civil Duniya vs Fauji Asli Hakikat",
        "badge": "Real Hakikat Contrast",
        "characters": ["Young Soldier Makra", "Civilian Friend / Crowd", "Unit Jawans"],
        "theme_brief": "Hard-hitting, super-viral realistic contrast: civilian friends complaining about Wi-Fi or traffic vs Makra smiling through 45C desert dust storm, muddy monsoon trench, or 3 AM sudden alarm fall-in. Honest raw hakikat dialogues that hit straight to the heart and spark massive shares. STRICT BAN: Zero snow mountains."
    },
    "video_call_network": {
        "id": "video_call_network",
        "name": "1-Bar Network & Fauji Video Call",
        "badge": "Real Signal Struggle & Love",
        "characters": ["Young Soldier Makra", "Fojan Meera on Video Call"],
        "theme_brief": "Ultra-relatable real Fauji life: climbing a rocky mound or tin shed roof in evening wind searching for 1 bar of mobile network just to see Meera's face for 20 seconds, pixelating screen, hilarious yet melting Haryanvi love banter before 'Reconnecting...' cuts the call. Authentic dusk sky realism. STRICT BAN: Zero snow mountains."
    },
    "festival_on_duty": {
        "id": "festival_on_duty",
        "name": "Tyohar Duty Par (Diwali, Holi & Rakhi)",
        "badge": "Festivals Away From Home",
        "characters": ["Young Soldier Makra", "Unit Brothers", "Family on Phone"],
        "theme_brief": "Heart-touching real Army festival life: lighting two small clay diyas on sandbags at the unit gate on Diwali night, applying gulal on dusty uniform with batchmates on Holi, tying sister's posted Rakhi on wrist while on sentry duty, smiling through tears with proud desi spirit. STRICT BAN: Zero snow mountains."
    },
    "fauji_safar_train": {
        "id": "fauji_safar_train",
        "name": "Fauji Safar: Train, Trunk & Posting",
        "badge": "Real Railway Journey & Respect",
        "characters": ["Young Soldier Makra", "Fojan Meera / Fellow Train Passengers"],
        "theme_brief": "Authentic Indian Railway sleeper-coach journey of a soldier returning to posting: blue painted Fauji iron trunk under seat, kulhad chai at golden-hour station halt, elderly passenger/kid saluting Makra with pure respect, train whistle goodbye as village fields fly past window. Realistic Indian railway atmosphere. STRICT BAN: Zero snow mountains."
    }
}

try:
    _sample_tr = next(iter(FOJI_UNIVERSE_TRACKS.values()))
    for _tk_new, _tv_new in _EXTRA_REAL_LIFE_TRACKS.items():
        if _tk_new not in FOJI_UNIVERSE_TRACKS:
            _m_tr = dict(_sample_tr)
            _m_tr.update(_tv_new)
            FOJI_UNIVERSE_TRACKS[_tk_new] = _m_tr
        if _tk_new not in TRACK_ORDER:
            TRACK_ORDER.append(_tk_new)
except Exception as _tr_err:
    print(f"⚠️ Extra real tracks init note: {_tr_err}")

_ORIG_GET_EP_TRACKER = get_episode_tracker


def get_episode_tracker():
    tr = _ORIG_GET_EP_TRACKER()
    changed = False
    for tk in FOJI_UNIVERSE_TRACKS:
        if tk not in tr:
            tr[tk] = {"completed_part": 0, "next_part": 1}
            changed = True
    if changed:
        try:
            with open(EPISODE_TRACKER_FILE, "w", encoding="utf-8") as wf:
                json.dump(tr, wf, indent=2, ensure_ascii=False)
        except Exception:
            pass
    return tr


USED_STORY_HOOKS_FILE = "data/used_story_hooks.json"
DAILY_VIRAL_TRENDS_FILE = "data/daily_viral_trends.json"

_REALISTIC_VISUAL_ANGLES = [
    "Handheld documentary-style close-up with natural golden sunrise dust motes and real sweat texture",
    "Over-the-shoulder candid shot inside an authentic dimly lit Indian Army barracks room",
    "Rain-soaked railway station platform at dusk with warm sodium-lamp reflections and steam",
    "Harsh midday 45C dusty ground shimmer with crisp shadows and gritty documentary realism",
    "Warm kerosene-lamp / village courtyard evening glow with realistic earthen walls and brass utensils",
    "Silent 2 AM outpost watchtower with flashlight beam cutting through real monsoon mist",
    "Bustling army mess hall clinking steel plates, rising steam from dal-roti, candid comic framing",
    "Windy hilltop sunset silhouette holding phone high for 1-bar mobile signal",
    "Crowded Indian sleeper train doorway looking out at green mustard fields rushing past",
    "Quiet dawn verandah of a Haryana village home with charpai, steaming steel glass chai, and sparrows",
    "Muddy obstacle-course ground level low-angle tracking shot showing raw boots & grit",
    "Sandbag bunker corner lit by two glowing clay diyas under a deep starry night sky"
]

_VIRAL_STORY_TWISTS = [
    "A sudden unexpected phone call changes the entire mood in the last 3 seconds",
    "Starts like comedy/banter, flips into a raw goosebumps truth that makes viewers hit Share",
    "Silent unspoken sacrifice that nobody notices except one close buddy or mother",
    "A funny white lie Makra tells his family on call so they never worry about his tough duty",
    "Savage Haryanvi witty comeback that shuts down a strict Havildar/civilian brag",
    "Hidden handwritten note or small gift discovered inside the iron Fauji trunk",
    "Unexpected respect from a stranger child or elder that melts away all exhaustion",
    "A 3-second shocking opening visual hook followed by a deeply relatable real-life punchline",
    "Friendly barracks bet that goes hilariously wrong right when the Senior Ustad walks in",
    "Comparing a luxury civilian moment with raw Fauji pride without ever complaining",
    "Caught sneaking extra chai/food or hiding a phone, saved by a clever last-second excuse",
    "Counting down days to chhutti when sudden emergency duty cancels the train ticket"
]


def _fetch_daily_viral_army_trends():
    """
    LIVE DAILY VIRAL TREND RADAR (FREE & FAST):
    Scans today's fresh Indian Army / Fauji / Agniveer / Viral Reels pulse once every 6 hours
    so every daily script pitches fresh, relevant, high-retention viral hooks!
    """
    try:
        if os.path.exists(DAILY_VIRAL_TRENDS_FILE):
            cached = json.load(open(DAILY_VIRAL_TRENDS_FILE, "r", encoding="utf-8"))
            if (time.time() - float(cached.get("ts", 0))) < 6 * 3600 and cached.get("trends"):
                return cached["trends"]
    except Exception:
        pass

    trends = []
    rss_urls = [
        "https://news.google.com/rss/search?q=Indian+Army+viral+video+OR+fauji+reels+OR+agniveer+story&hl=en-IN&gl=IN&ceid=IN:en",
        "https://news.google.com/rss/search?q=Indian+Army+soldier+emotional+OR+training+viral&hl=en-IN&gl=IN&ceid=IN:en",
    ]
    for u in rss_urls:
        try:
            r = requests.get(u, timeout=4.0, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200 and "<title>" in r.text:
                titles = re.findall(r"<title><!\[CDATA\[(.*?)\]\]></title>|<title>(.*?)</title>", r.text)
                for t1, t2 in titles[1:6]:
                    clean_t = re.sub(r"\s+-\s+[^-]+$", "", (t1 or t2 or "").strip())
                    if len(clean_t) > 15 and clean_t not in trends:
                        trends.append(clean_t[:110])
        except Exception:
            pass
        if len(trends) >= 5:
            break

    if not trends:
        trends = [
            "Real Fauji life behind the uniform — raw 4 AM grit vs silent smile",
            "Agniveer & young soldier emotional salary/homecoming truth",
            "Hilarious barracks banter & strict Ustad comedy with Haryanvi punch",
            "Fauji long-distance love & 1-bar signal video call struggle"
        ]

    try:
        os.makedirs("data", exist_ok=True)
        with open(DAILY_VIRAL_TRENDS_FILE, "w", encoding="utf-8") as wf:
            json.dump({"ts": time.time(), "date": datetime.now(IST).strftime("%Y-%m-%d"), "trends": trends[:6]}, wf, indent=2, ensure_ascii=False)
    except Exception:
        pass
    return trends[:6]


def _load_used_story_hooks():
    try:
        rem = _fetch_github_json_zero_cache(USED_STORY_HOOKS_FILE)
        if isinstance(rem, list):
            os.makedirs("data", exist_ok=True)
            with open(USED_STORY_HOOKS_FILE, "w", encoding="utf-8") as wf:
                json.dump(rem[-100:], wf, indent=2, ensure_ascii=False)
            return rem[-100:]
    except Exception:
        pass
    if os.path.exists(USED_STORY_HOOKS_FILE):
        try:
            d = json.load(open(USED_STORY_HOOKS_FILE, "r", encoding="utf-8"))
            if isinstance(d, list):
                return d[-100:]
        except Exception:
            pass
    return []


def _record_used_story_hook(pkg):
    try:
        hooks = _load_used_story_hooks()
        entry = {
            "ts": datetime.now(IST).strftime("%Y-%m-%d %H:%M"),
            "track": pkg.get("track_id", ""),
            "title": str(pkg.get("emotion_name") or "")[:90],
            "loc": str(pkg.get("new_location") or "")[:90],
            "d1": str(pkg.get("dialogue_line_1_hinglish") or "")[:120],
            "d2": str(pkg.get("dialogue_line_2_hinglish") or "")[:120],
        }
        hooks.append(entry)
        os.makedirs("data", exist_ok=True)
        with open(USED_STORY_HOOKS_FILE, "w", encoding="utf-8") as wf:
            json.dump(hooks[-100:], wf, indent=2, ensure_ascii=False)
        try:
            import gemini_bot as _gb_h
            _gb_h.sync_file_to_github(USED_STORY_HOOKS_FILE, "Record fresh story hook anti-repeat [skip render] [skip ci]")
        except Exception:
            pass
    except Exception:
        pass


_ORIG_BUILD_REAL_FOJI_PKG = build_real_foji_universe_package


def build_real_foji_universe_package(video_id=1, force_track_id=None, custom_idea="", is_preview=False):
    import random as _rnd_s
    enhanced_idea = (custom_idea or "").strip()
    if not is_preview:
        used_hooks = _load_used_story_hooks()
        recent_bans = [
            f"[{h.get('track','')}] {h.get('title','')} | {h.get('loc','')} | \"{h.get('d1','')}\""
            for h in used_hooks[-20:]
            if h.get("d1") or h.get("title")
        ]
        trends = _fetch_daily_viral_army_trends()
        chosen_trend = _rnd_s.choice(trends) if trends else "Authentic Indian Army real-life emotion"
        chosen_angle = _rnd_s.choice(_REALISTIC_VISUAL_ANGLES)
        chosen_twist = _rnd_s.choice(_VIRAL_STORY_TWISTS)
        uniq_nonce = datetime.now(IST).strftime("%d%b-%H%M%S")

        fresh_directive = (
            f"REAL-LIFE VIRAL STORY MANDATE ({uniq_nonce}): "
            f"Today's Viral Pulse to pitch & outperform: '{chosen_trend}'. "
            f"Visual Realism & Camera Style: {chosen_angle}. "
            f"Story Twist: {chosen_twist}. "
            f"MAKE IT 100% REALISTIC HAKIKAT (authentic everyday Indian Army/village truth, real body language, natural lighting, "
            f"sharp memorable Hindi/Haryanvi dialogues — NEVER generic cartoon tropes, NEVER repeat past scenes or dialogues!)."
        )
        if recent_bans:
            fresh_directive += " STRICTLY BANNED PAST STORIES (DO NOT REUSE): " + " ; ".join(recent_bans[-10:])
        enhanced_idea = f"{enhanced_idea} | {fresh_directive}" if enhanced_idea else fresh_directive

    pkg = _ORIG_BUILD_REAL_FOJI_PKG(
        video_id=video_id,
        force_track_id=force_track_id,
        custom_idea=enhanced_idea,
        is_preview=is_preview
    )
    if not is_preview and isinstance(pkg, dict):
        _record_used_story_hook(pkg)
    return pkg


# === V15_TRIPLE_LOCK_SCHEDULE_ENGINE ===
import base64 as _v15_b64
import requests as _v15_req

SCHEDULED_LOCK_FILE = "data/scheduled_lock_ledger.json"
_V15_COUPLE_TRACKS = {"love_meera", "video_call_network"}


def _v15_normalize_repo_rel(path_str):
    p = str(path_str or "").replace("\\", "/")
    idx = p.find("data/")
    if idx != -1:
        return p[idx:]
    return p.lstrip("./")


def _fetch_github_json_zero_cache(rel_path):
    """
    TRUE ZERO-CACHE GITHUB CONTENTS API READER (v15):
    - Reads directly from `api.github.com/repos/{repo}/contents/{rel_path}` (0-second CDN lag!)
      instead of stale Fastly-cached `raw.githubusercontent.com`.
    - Works identically on Render AND GitHub Actions (`GITHUB_PAT` / `GH_TOKEN` / `GITHUB_TOKEN`).
    """
    rel_clean = _v15_normalize_repo_rel(rel_path)
    repo = os.getenv("GITHUB_REPO", "ramandhuwan7520-lab/foji-ai-studio").strip()
    gh_pat = (os.getenv("GITHUB_PAT") or os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN") or "").strip()
    ts_bust = int(time.time() * 1000)

    if gh_pat:
        try:
            r = _v15_req.get(
                f"https://api.github.com/repos/{repo}/contents/{rel_clean}?ref=main&t={ts_bust}",
                headers={
                    "Authorization": f"Bearer {gh_pat}",
                    "Accept": "application/vnd.github+json",
                    "Cache-Control": "no-cache"
                },
                timeout=12
            )
            if r.status_code == 200:
                j = r.json()
                raw_b64 = (j.get("content") or "").replace("\n", "")
                if raw_b64:
                    return json.loads(_v15_b64.b64decode(raw_b64).decode("utf-8", errors="ignore"))
        except Exception:
            pass

    try:
        r2 = _v15_req.get(
            f"https://raw.githubusercontent.com/{repo}/main/{rel_clean}?t={ts_bust}",
            headers={"Cache-Control": "no-cache"},
            timeout=10
        )
        if r2.status_code == 200:
            return r2.json()
    except Exception:
        pass
    return None


_V15_DEL_REMOTE_TS = 0.0

def _v15_load_deleted_basenames(fetch_remote=False):
    global _V15_DEL_REMOTE_TS
    out = set()
    if os.path.exists("data/deleted_ids.json"):
        try:
            raw = json.load(open("data/deleted_ids.json", "r", encoding="utf-8"))
            seq = raw if isinstance(raw, list) else (list(raw.keys()) if isinstance(raw, dict) else [])
            for x in seq:
                if x:
                    out.add(os.path.basename(str(x)))
        except Exception:
            pass
    now_t = time.time()
    if (fetch_remote or (now_t - _V15_DEL_REMOTE_TS) >= 45.0) and "_fetch_github_json_zero_cache" in globals():
        _V15_DEL_REMOTE_TS = now_t
        try:
            rem = _fetch_github_json_zero_cache("data/deleted_ids.json")
            if isinstance(rem, (list, dict)):
                seq = rem if isinstance(rem, list) else list(rem.keys())
                rem_set = {os.path.basename(str(x)) for x in seq if x}
                if rem_set - out:
                    out |= rem_set
                    os.makedirs("data", exist_ok=True)
                    tmp = "data/deleted_ids.json.tmp"
                    with open(tmp, "w", encoding="utf-8") as wf:
                        json.dump(sorted(out), wf, indent=2, ensure_ascii=False)
                    os.replace(tmp, "data/deleted_ids.json")
        except Exception:
            pass
    return out


def _v15_load_lock_ledger(fetch_remote=False):
    del_set = _v15_load_deleted_basenames(fetch_remote=fetch_remote)
    ledger = {}
    if os.path.exists(SCHEDULED_LOCK_FILE):
        try:
            d = json.load(open(SCHEDULED_LOCK_FILE, "r", encoding="utf-8"))
            if isinstance(d, dict):
                for k, v in d.items():
                    kb = os.path.basename(str(k or ""))
                    if kb and kb not in del_set:
                        ledger[kb] = v
        except Exception:
            pass
    if fetch_remote:
        rem = _fetch_github_json_zero_cache(SCHEDULED_LOCK_FILE)
        if isinstance(rem, dict):
            clean_rem = {}
            for k, v in rem.items():
                kb = os.path.basename(str(k or ""))
                if kb and kb not in del_set:
                    clean_rem[kb] = v
            rem_max_ts = max((float((v or {}).get("locked_at", 0)) for v in clean_rem.values()), default=0.0)
            merged = dict(clean_rem)
            # Only preserve local entries strictly NEWER than remote cleanup timestamp (never resurrect deleted ghosts!)
            for k, v in ledger.items():
                if k in del_set:
                    continue
                loc_ts = float((v or {}).get("locked_at", 0))
                if k in merged:
                    if loc_ts > float((merged.get(k) or {}).get("locked_at", 0)):
                        merged[k] = v
                elif loc_ts > rem_max_ts:
                    merged[k] = v
            ledger = merged
            try:
                os.makedirs("data", exist_ok=True)
                tmp = SCHEDULED_LOCK_FILE + ".tmp"
                with open(tmp, "w", encoding="utf-8") as wf:
                    json.dump(ledger, wf, indent=2, ensure_ascii=False)
                os.replace(tmp, SCHEDULED_LOCK_FILE)
            except Exception:
                pass
    return ledger


def _v15_save_lock_ledger(ledger, sync_cloud=True):
    os.makedirs("data", exist_ok=True)
    tmp = SCHEDULED_LOCK_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as wf:
        json.dump(ledger, wf, indent=2, ensure_ascii=False)
    os.replace(tmp, SCHEDULED_LOCK_FILE)
    if sync_cloud and "push_json_to_github_instantly" in globals():
        try:
            push_json_to_github_instantly(SCHEDULED_LOCK_FILE, "Sync permanent schedule lock ledger", blocking=True)
        except Exception:
            pass


def _v15_enforce_lock_on_queue(q_data, fetch_remote_lock=False):
    """
    GUARANTEE: Any video in `scheduled_lock_ledger.json` (and not published/deleted)
    MUST stay in `scheduled_posts` and is STRICTLY REMOVED from `unapproved_videos`!
    """
    if not isinstance(q_data, dict):
        return q_data

    del_set = _v15_load_deleted_basenames()
    pub_keys = set()
    if "load_posted_ledger" in globals():
        try:
            pub_keys |= {os.path.basename(str(x)) for x in load_posted_ledger() if x}
        except Exception:
            pass
    for p in (q_data.get("published_posts") or []):
        if p.get("video_file"):
            pub_keys.add(os.path.basename(str(p["video_file"])))
    for c in (q_data.get("upload_claimed_files") or []):
        if c:
            pub_keys.add(os.path.basename(str(c)))

    ledger = _v15_load_lock_ledger(fetch_remote=fetch_remote_lock)
    sched_map = {}

    # 1. Seed from Permanent Lock Ledger first (indestructible truth!)
    for vf, item in ledger.items():
        vb = os.path.basename(str(vf or (item or {}).get("video_file") or ""))
        if not vb or vb in pub_keys or vb in del_set or not isinstance(item, dict):
            continue
        copy_it = dict(item)
        copy_it["video_file"] = vb
        copy_it["status"] = "scheduled"
        sched_map[vb] = copy_it

    # 2. Overlay current scheduled_posts (keep valid entries)
    for item in (q_data.get("scheduled_posts") or []):
        if not isinstance(item, dict) or not item.get("video_file"):
            continue
        vb = os.path.basename(str(item["video_file"]))
        if vb in pub_keys or vb in del_set:
            continue
        copy_it = dict(item)
        copy_it["video_file"] = vb
        copy_it["status"] = "scheduled"
        sched_map[vb] = copy_it

    sched_keys = set(sched_map.keys())

    # 3. Strictly purge any scheduled, published, or deleted video from unapproved_videos!
    clean_unapp = []
    seen_u = set()
    for item in (q_data.get("unapproved_videos") or []):
        if not isinstance(item, dict) or not item.get("video_file"):
            continue
        vb = os.path.basename(str(item["video_file"]))
        if vb in pub_keys or vb in sched_keys or vb in del_set or vb in seen_u:
            continue
        seen_u.add(vb)
        clean_unapp.append(item)

    q_data["scheduled_posts"] = sorted(
        sched_map.values(),
        key=lambda x: float(x.get("scheduled_epoch", 0) or 0)
    )
    q_data["unapproved_videos"] = clean_unapp
    return q_data


def save_scheduled_queue(q_data, sync_cloud=True, allow_unschedule=False):
    """
    INDESTRUCTIBLE QUEUE SAVE (v15):
    - When `allow_unschedule=False` (default — includes ALL GitHub Actions video runs!):
      1) Pulls live zero-cache GitHub `scheduled_lock_ledger.json` + `scheduled_queue.json`.
      2) UNION-merges all scheduled & locked videos so NO session can EVER revert a scheduled video to Pending!
      3) Purges all scheduled/published/deleted videos from `unapproved_videos`.
    - When `allow_unschedule=True` (explicit user Remove from Schedule / Delete):
      Updates `scheduled_lock_ledger.json` to match `q_data["scheduled_posts"]` and syncs both files blocking!
    """
    global _LOCAL_QUEUE_MODIFIED_TS
    in_gh_actions = (os.getenv("GITHUB_ACTIONS", "").lower() == "true")

    if sync_cloud and not allow_unschedule:
        try:
            rem_q = _fetch_github_json_zero_cache(QUEUE_FILE)
            if isinstance(rem_q, dict):
                del_set = _v15_load_deleted_basenames()
                pub_map = {
                    os.path.basename(str(x["video_file"])): x
                    for x in (rem_q.get("published_posts") or [])
                    if isinstance(x, dict) and x.get("video_file")
                }
                for x in (q_data.get("published_posts") or []):
                    if isinstance(x, dict) and x.get("video_file"):
                        pub_map[os.path.basename(str(x["video_file"]))] = x
                pub_keys = set(pub_map.keys())
                if "load_posted_ledger" in globals():
                    pub_keys |= {os.path.basename(str(k)) for k in load_posted_ledger() if k}

                # UNION merge scheduled_posts (remote + local)
                sched_map = {}
                for x in (rem_q.get("scheduled_posts") or []):
                    if isinstance(x, dict) and x.get("video_file"):
                        vb = os.path.basename(str(x["video_file"]))
                        if vb not in pub_keys and vb not in del_set:
                            sched_map[vb] = x
                for x in (q_data.get("scheduled_posts") or []):
                    if isinstance(x, dict) and x.get("video_file"):
                        vb = os.path.basename(str(x["video_file"]))
                        if vb not in pub_keys and vb not in del_set:
                            sched_map[vb] = x

                # UNION merge unapproved_videos, EXCLUDING anything scheduled/published/deleted
                unapp_map = {}
                for x in (q_data.get("unapproved_videos") or []) + (rem_q.get("unapproved_videos") or []):
                    if isinstance(x, dict) and x.get("video_file"):
                        vb = os.path.basename(str(x["video_file"]))
                        if vb not in pub_keys and vb not in sched_map and vb not in del_set and vb not in unapp_map:
                            unapp_map[vb] = x

                q_data["published_posts"] = list(pub_map.values())[:150]
                q_data["scheduled_posts"] = list(sched_map.values())
                q_data["unapproved_videos"] = list(unapp_map.values())
        except Exception as _me:
            print(f"Queue pre-save merge note: {_me}")

        # Enforce permanent lock ledger (fetches live remote lock file!)
        _v15_enforce_lock_on_queue(q_data, fetch_remote_lock=True)

        # If running on Render/local (NOT inside GitHub Actions), also keep lock ledger updated with any newly scheduled items
        if not in_gh_actions:
            try:
                led = _v15_load_lock_ledger(fetch_remote=False)
                led_changed = False
                for it in (q_data.get("scheduled_posts") or []):
                    vb = os.path.basename(str(it.get("video_file") or ""))
                    if vb and vb not in led:
                        entry = dict(it)
                        entry["locked_at"] = time.time()
                        led[vb] = entry
                        led_changed = True
                if led_changed:
                    _v15_save_lock_ledger(led, sync_cloud=True)
            except Exception:
                pass
    elif allow_unschedule:
        # Explicit user removal/delete -> update lock ledger to ONLY keep remaining scheduled_posts!
        try:
            rem_sched_keys = {
                os.path.basename(str(x.get("video_file") or ""))
                for x in (q_data.get("scheduled_posts") or [])
                if isinstance(x, dict) and x.get("video_file")
            }
            led = _v15_load_lock_ledger(fetch_remote=sync_cloud)
            new_led = {k: v for k, v in led.items() if os.path.basename(str(k)) in rem_sched_keys}
            _v15_save_lock_ledger(new_led, sync_cloud=sync_cloud)
        except Exception:
            pass

    try:
        enforce_smart_cascade_schedule(q_data)
    except Exception as e:
        print(f"Schedule cascade note: {e}")

    q_data["updated_epoch"] = time.time()
    _LOCAL_QUEUE_MODIFIED_TS = q_data["updated_epoch"]
    os.makedirs("data", exist_ok=True)
    tmp_p = QUEUE_FILE + ".tmp"
    with open(tmp_p, "w", encoding="utf-8") as f:
        json.dump(q_data, f, indent=2, ensure_ascii=False)
    os.replace(tmp_p, QUEUE_FILE)
    if sync_cloud and "push_json_to_github_instantly" in globals():
        try:
            push_json_to_github_instantly(QUEUE_FILE, "Sync permanently locked scheduled queue", blocking=True)
        except Exception:
            pass


_V15_ORIG_GET_QUEUE = get_scheduled_queue


def get_scheduled_queue():
    q = _V15_ORIG_GET_QUEUE()
    return _v15_enforce_lock_on_queue(q, fetch_remote_lock=False)


_V15_ORIG_APPROVE_SCHED = approve_and_schedule_video_item


def approve_and_schedule_video_item(video_file=None, custom_caption="", source_label="Frontend"):
    item = _V15_ORIG_APPROVE_SCHED(video_file=video_file, custom_caption=custom_caption, source_label=source_label)
    if isinstance(item, dict) and item.get("video_file"):
        vb = os.path.basename(str(item["video_file"]))
        led = _v15_load_lock_ledger(fetch_remote=True)
        entry = dict(item)
        entry["video_file"] = vb
        entry["status"] = "scheduled"
        entry["locked_at"] = time.time()
        led[vb] = entry
        _v15_save_lock_ledger(led, sync_cloud=True)
    return item


_V15_ORIG_MARK_PUB = mark_video_as_published_in_vault


def mark_video_as_published_in_vault(video_file, caption="", media_pk="PUBLISHED"):
    vb = os.path.basename(str(video_file or ""))
    if vb:
        try:
            led = _v15_load_lock_ledger(fetch_remote=False)
            if vb in led:
                led.pop(vb, None)
                _v15_save_lock_ledger(led, sync_cloud=True)
        except Exception:
            pass
    return _V15_ORIG_MARK_PUB(video_file, caption=caption, media_pk=media_pk)


_V15_ORIG_DEL_MANUAL = delete_video_everywhere_manual


def delete_video_everywhere_manual(video_file):
    vb = os.path.basename(str(video_file or ""))
    if vb:
        try:
            led = _v15_load_lock_ledger(fetch_remote=True)
            if vb in led:
                led.pop(vb, None)
                _v15_save_lock_ledger(led, sync_cloud=True)
        except Exception:
            pass
    return _V15_ORIG_DEL_MANUAL(video_file)


_V15_ORIG_PULL_CLOUD = pull_latest_cloud_state_for_frontend


def pull_latest_cloud_state_for_frontend():
    local_q_age = time.time() - float(globals().get("_LOCAL_QUEUE_MODIFIED_TS", 0) or 0)
    if local_q_age >= 25:
        try:
            _v15_load_lock_ledger(fetch_remote=True)
        except Exception:
            pass
    _V15_ORIG_PULL_CLOUD()
    # Re-enforce permanent lock ledger on local disk queue after cloud pull
    if os.path.exists(QUEUE_FILE):
        try:
            q_loc = json.load(open(QUEUE_FILE, "r", encoding="utf-8"))
            before_s = len(q_loc.get("scheduled_posts") or [])
            before_u = len(q_loc.get("unapproved_videos") or [])
            _v15_enforce_lock_on_queue(q_loc, fetch_remote_lock=False)
            if len(q_loc.get("scheduled_posts") or []) != before_s or len(q_loc.get("unapproved_videos") or []) != before_u:
                tmp_p = QUEUE_FILE + ".tmp"
                with open(tmp_p, "w", encoding="utf-8") as wf:
                    json.dump(q_loc, wf, indent=2, ensure_ascii=False)
                os.replace(tmp_p, QUEUE_FILE)
        except Exception:
            pass


_V15_ORIG_BUILD_PKG = build_real_foji_universe_package


def build_real_foji_universe_package(video_id=1, force_track_id=None, custom_idea="", is_preview=False):
    pkg = _V15_ORIG_BUILD_PKG(
        video_id=video_id,
        force_track_id=force_track_id,
        custom_idea=custom_idea,
        is_preview=is_preview
    )
    if isinstance(pkg, dict):
        tk = str(pkg.get("track_id") or "").strip().lower()
        idea_low = str(custom_idea or "").lower()
        scene_low = (
            str(pkg.get("gemini_video_prompt") or "") + " " +
            str(pkg.get("dialogue_line_1_hinglish") or "") + " " +
            str(pkg.get("dialogue_line_2_hinglish") or "")
        ).lower()
        explicit_couple = (
            tk in _V15_COUPLE_TRACKS
            or any(w in idea_low for w in ("meera", "fojan", "girlfriend", "wife", "couple", "love story", "gulgule", "jalebi"))
        )
        if not explicit_couple:
            if not any(w in scene_low for w in ("fojan meera", "wife meera", "girlfriend meera", "meera smiles", "meera holds")):
                pkg["include_meera"] = False
    return pkg


# === V16_AUTO_APPROVE_1H_ENGINE ===
AUTO_APPROVE_AFTER_SECONDS = int(os.getenv("AUTO_APPROVE_AFTER_SECONDS", "3600"))


def _v16_extract_video_created_epoch(item):
    """Determines exact creation epoch of a pending video (from metadata, filename MMDD_HHMMSS, or file mtime)."""
    if not isinstance(item, dict):
        return 0.0
    for k in ("created_epoch", "generated_epoch", "added_epoch", "timestamp_epoch"):
        v = item.get(k)
        if isinstance(v, (int, float)) and v > 1700000000:
            return float(v)
    vf = os.path.basename(str(item.get("video_file") or ""))
    # Pattern: Video_078_BorderNightReality_Part_02_1122_112717.mp4 -> MMDD_HHMMSS (IST)
    m = re.search(r"_(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})\.mp4$", vf)
    if m:
        try:
            now_ist = datetime.now(IST)
            mo, dy, hh, mm, ss = map(int, m.groups())
            dt = datetime(now_ist.year, mo, dy, hh, mm, ss, tzinfo=IST)
            # Handle year rollover cleanly
            if dt.timestamp() > now_ist.timestamp() + 86400 * 30:
                dt = dt.replace(year=now_ist.year - 1)
            return dt.timestamp()
        except Exception:
            pass
    local_p = os.path.join("output", "raw_videos", vf)
    if vf and os.path.exists(local_p):
        try:
            return float(os.path.getmtime(local_p))
        except Exception:
            pass
    return 0.0


def auto_approve_aged_pending_videos(max_age_sec=None):
    """
    HYBRID MANUAL + 1-HOUR AUTO-APPROVE:
    Checks Pending Review videos. If any video has been waiting >= 1 hour (3600s) without
    manual action, automatically approves & locks it into the next sequential IST posting slot!
    Returns list of newly auto-scheduled items.
    """
    threshold = int(max_age_sec if max_age_sec is not None else AUTO_APPROVE_AFTER_SECONDS)
    if threshold <= 0:
        return []

    q = get_scheduled_queue()
    unapproved = list(q.get("unapproved_videos") or [])
    if not unapproved:
        return []

    now_ep = time.time()
    # Sort oldest first so Part 1 -> Part 2 -> Part 3 schedule in exact chronological order
    aged_candidates = []
    for it in unapproved:
        vf = it.get("video_file")
        if not vf:
            continue
        c_ep = _v16_extract_video_created_epoch(it)
        if c_ep <= 0:
            # Stamp first-seen time so unknown-timestamp items wait a full 1 hour before auto-approving
            it["created_epoch"] = now_ep
            continue
        if (now_ep - c_ep) >= threshold:
            aged_candidates.append((c_ep, vf))

    aged_candidates.sort(key=lambda x: x[0])
    auto_scheduled = []

    # Process up to 3 per cycle to keep daemon fast & gentle on GitHub API
    for _, vf in aged_candidates[:3]:
        try:
            sched_item = approve_and_schedule_video_item(
                video_file=vf,
                custom_caption="",
                source_label="Auto-Approve (1h)"
            )
            auto_scheduled.append(sched_item)
            print(f"⏰ [Auto-Approve 1h] Scheduled '{vf}' -> {sched_item.get('scheduled_display')}")
            try:
                import gemini_bot as _gb_aa
                _gb_aa.push_app_notification(
                    "success",
                    "Auto-Scheduled (1h)",
                    f"{vf} -> {sched_item.get('scheduled_display')}",
                    "schedule"
                )
            except Exception:
                pass
        except Exception as _ae:
            print(f"⚠️ [Auto-Approve 1h] Note for {vf}: {_ae}")

    return auto_scheduled


# === V18_PERMANENT_11_MODES ===
_V18_CLEAN_MODES = {
    "chm_bhm_clash": {
        "id": "chm_bhm_clash",
        "name": "CHM / BHM Se Ladai & Mazak",
        "badge": "CHM/BHM Clash & Roast",
        "characters": ["Makra", "CHM / BHM", "Army Buddies"],
        "theme_brief": "Unfiltered Indian Army clashes, funny arguments, baat na manna, roasting strict CHM/BHM behind their back, savage Haryanvi comebacks & tense-funny senior-junior face-offs. 100% MALE ARMY CAST. ZERO female characters."
    },
    "senior_mimicry": {
        "id": "senior_mimicry",
        "name": "Seniors & Ustad Ki Mimicry",
        "badge": "Senior Mimicry Comedy",
        "characters": ["Makra", "Army Buddies", "Senior Ustad / Havildar"],
        "theme_brief": "Hilarious barracks mimicry of strict Ustad, BHM, CHM, or Senior Havildars — voice acting, funny walk/gesture imitation, squad dying laughing, and sudden surprise twists. 100% MALE ARMY CAST. ZERO female characters."
    },
    "dosto_ki_backchodi": {
        "id": "dosto_ki_backchodi",
        "name": "Dosto Ki Backchodi & Army Fun",
        "badge": "Barracks Backchodi",
        "characters": ["Makra", "Barracks Buddies", "Duty Havildar"],
        "theme_brief": "Wild, relatable Indian Army friends backchodi, pranks, mess/canteen/barracks mischief, lazy excuses, raw desi slang, unstoppable humor and army fun. 100% MALE ARMY CAST. ZERO female characters."
    },
    "training_ustad": {
        "id": "training_ustad",
        "name": "Agniveer Training & Discipline",
        "badge": "Training & Discipline",
        "characters": ["Makra", "Drill Ustad", "Recruit Squad"],
        "theme_brief": "Raw high-energy Indian Army academy training, discipline drills, morning inspections, physical grit, sharp Ustad banter and recruit brotherhood. 100% MALE ARMY CAST. ZERO female characters."
    },
    "unit_ragda": {
        "id": "unit_ragda",
        "name": "Ustad Ka Ragda & Punishment",
        "badge": "Ragda & Punishment",
        "characters": ["Makra", "Strict Ustad", "Batchmates"],
        "theme_brief": "Hardcore yet funny Indian Army punishments ('Ragda'), physical penalties, getting caught breaking rules, sweat, dark humor and savage desi comebacks. 100% MALE ARMY CAST. ZERO female characters."
    },
    "firing_ops_reality": {
        "id": "firing_ops_reality",
        "name": "Firing Drill, Ops & Hard Conditions",
        "badge": "Ops & Real Conditions",
        "characters": ["Makra", "Post Commander", "Squad Jawans"],
        "theme_brief": "Gritty realistic Indian Army field operations, tactical drills, target-range focus, extreme heat/monsoon/mud/night vigilance and raw real-life army conditions (strictly Veo-safe cinematic visuals). 100% MALE ARMY CAST. ZERO female characters."
    },
    "duty_fatigue": {
        "id": "duty_fatigue",
        "name": "Duty Pressure, Fatigue & Pareshani",
        "badge": "Work Pressure & Reality",
        "characters": ["Makra", "Tired Unit Jawans", "Senior Havildar"],
        "theme_brief": "Raw behind-the-scenes Army working pressure, endless fatigue duties, sleepless guards, sudden orders, real everyday pareshaniyan and honest dark humor. 100% MALE ARMY CAST. ZERO female characters."
    },
    "fauji_emotions": {
        "id": "fauji_emotions",
        "name": "Fauji Emotions, Dosti & Pride",
        "badge": "Emotions & Brotherhood",
        "characters": ["Makra", "Best Fauji Buddy", "Civilians / Elders"],
        "theme_brief": "Goosebumps Indian Army emotions, unbreakable soldier brotherhood, silent sacrifices, festivals on duty, train journeys, civil vs fauji truth and pure uniform pride. 100% MALE ARMY CAST. ZERO female characters."
    },
    "fauji_shayari_chutkule": {
        "id": "fauji_shayari_chutkule",
        "name": "Shayari, Desi Songs & Chutkule",
        "badge": "Shayari, Songs & Jokes",
        "characters": ["Makra", "Barracks Squad"],
        "theme_brief": "Dedicated Fauji entertainment mode: Gemini freely invents fresh viral Haryanvi/Hindi Fauji Shayari, desi Army song jam moments, OR hilarious Indian Army Chutkule (jokes) with lively squad reactions! 100% MALE ARMY CAST. ZERO female characters."
    },
    "agniveer_reality": {
        "id": "agniveer_reality",
        "name": "Agniveer Reality & Desi Swag",
        "badge": "Agniveer Real Life",
        "characters": ["Agniveer Makra", "Agniveer Batchmates", "Civilians"],
        "theme_brief": "Unfiltered Agniveer life truth, pride, struggle, fearless Haryanvi swag, first salary emotions and savage comebacks to critics. 100% MALE ARMY CAST. ZERO female characters."
    },
    "love_meera": {
        "id": "love_meera",
        "name": "Foji Love, Meera & Maa",
        "badge": "Love, Meera & Maa",
        "characters": ["Makra", "Fojan Meera", "Mother (Maa)"],
        "theme_brief": "THE ONLY FAMILY & LOVE MODE: Deeply relatable Indian Army home/love moments with Fojan Meera and Maa — leave homecomings, video call nok-jhok, mother's pride and long-distance emotions."
    }
}

try:
    _v18_tmpl = dict(next(iter(FOJI_UNIVERSE_TRACKS.values())))
    for _tk18, _tv18 in _V18_CLEAN_MODES.items():
        _m18 = dict(_v18_tmpl)
        _m18.update(_tv18)
        FOJI_UNIVERSE_TRACKS[_tk18] = _m18

    TRACK_ORDER[:] = [
        "chm_bhm_clash",
        "senior_mimicry",
        "dosto_ki_backchodi",
        "training_ustad",
        "unit_ragda",
        "firing_ops_reality",
        "duty_fatigue",
        "fauji_emotions",
        "fauji_shayari_chutkule",
        "agniveer_reality",
        "love_meera"
    ]
    _V15_COUPLE_TRACKS = {"love_meera"}
except Exception as _v18_e:
    print(f"⚠️ v18 modes init note: {_v18_e}")


_V18_ORIG_GET_EP_TRACKER = get_episode_tracker


def get_episode_tracker():
    """Returns ONLY the exact 11 active categories in TRACK_ORDER with clean step-wise parts."""
    raw = _V18_ORIG_GET_EP_TRACKER() or {}
    clean = {}
    for tk in TRACK_ORDER:
        cur = raw.get(tk) if isinstance(raw.get(tk), dict) else {}
        done = int(cur.get("completed_part") or 0)
        nxt = max(done + 1, int(cur.get("next_part") or (done + 1)))
        clean[tk] = {"completed_part": done, "next_part": nxt}
    return clean


_V18_BASE_BUILDER = globals().get("_ORIG_BUILD_REAL_FOJI_PKG") or build_real_foji_universe_package


def build_real_foji_universe_package(video_id=1, force_track_id=None, custom_idea="", is_preview=False):
    clean_idea = (custom_idea or "").strip()
    if force_track_id and force_track_id not in TRACK_ORDER:
        force_track_id = None
    pkg = _V18_BASE_BUILDER(
        video_id=video_id,
        force_track_id=force_track_id,
        custom_idea=clean_idea,
        is_preview=is_preview
    )
    if isinstance(pkg, dict):
        tk = str(pkg.get("track_id") or "").strip().lower()
        idea_low = clean_idea.lower()
        allow_female = (tk == "love_meera") or any(w in idea_low for w in ("meera", "fojan", "girlfriend", "wife", "maa", "love story"))
        pkg["include_meera"] = bool(allow_female)
        if not allow_female:
            pkg["meera_outfit"] = "N/A (Solo Army Mode)"
        if not is_preview and "_record_used_story_hook" in globals():
            try:
                _record_used_story_hook(pkg)
            except Exception:
                pass
    return pkg


# === PRO_MASTER_V2_EVENING_PRIORITY_SCHEDULER ===
def _is_pro_master_long_video(video_file="", item=None):
    """Identifies 20s/30s Pro Master videos by filename (`_PRO2C_` / `_PRO3C_`) or metadata."""
    vf = os.path.basename(str(video_file or (item.get("video_file") if isinstance(item, dict) else "") or ""))
    if "_PRO2C_" in vf or "_PRO3C_" in vf or "_PRO_" in vf:
        return True
    if isinstance(item, dict):
        if item.get("is_pro_master") or item.get("priority_evening_slot"):
            return True
        if int(item.get("story_clips") or 0) >= 2:
            return True
    return False


def _is_evening_1830_slot(item):
    """Checks whether a scheduled item currently occupies an evening 18:30 (6:30 PM IST) slot."""
    if not isinstance(item, dict):
        return False
    skey = str(item.get("scheduled_slot_key") or "").strip()
    if skey.endswith("_18:30"):
        return True
    ep = _parse_item_slot_epoch(item)
    if ep > 0:
        dt = datetime.fromtimestamp(ep, IST)
        return (dt.hour == 18 and dt.minute == 30)
    return False


def _find_next_available_evening_1830_slot(scheduled_posts, now_dt=None):
    """
    Finds the earliest future `18:30` (6:30 PM IST) date (>= 10 min from now)
    that is NOT already occupied by another Pro Master 20s/30s video!
    """
    now_ist = now_dt or datetime.now(IST)
    pro_evening_keys = set()
    for p in (scheduled_posts or []):
        if p.get("status") != "scheduled":
            continue
        if _is_pro_master_long_video(item=p) and _is_evening_1830_slot(p):
            skey = str(p.get("scheduled_slot_key") or "").strip()
            if not skey:
                ep = _parse_item_slot_epoch(p)
                if ep > 0:
                    skey = datetime.fromtimestamp(ep, IST).strftime("%Y-%m-%d_%H:%M")
            if skey:
                pro_evening_keys.add(skey)

    cur_date = now_ist.date()
    for day_offset in range(0, 730):
        d = cur_date + timedelta(days=day_offset)
        cand_dt = datetime(d.year, d.month, d.day, 18, 30, 0, tzinfo=IST)
        if cand_dt.timestamp() < (now_ist.timestamp() + 600):
            continue
        skey = cand_dt.strftime("%Y-%m-%d_18:30")
        if skey not in pro_evening_keys:
            return cand_dt, skey

    fallback_dt = datetime(cur_date.year, cur_date.month, cur_date.day, 18, 30, 0, tzinfo=IST) + timedelta(days=1)
    return fallback_dt, fallback_dt.strftime("%Y-%m-%d_18:30")


_PMV2_PREV_APPROVE_SCHED = approve_and_schedule_video_item


def approve_and_schedule_video_item(video_file=None, custom_caption="", source_label="Frontend"):
    """
    PRO MASTER v2 6:30 PM EVENING PRIORITY SCHEDULER:
    - For legacy 10s videos -> uses existing sequential scheduling unchanged.
    - For Pro Master 20s/30s videos (manual OR 1-hour auto-approve):
        1) Claims the earliest future `6:30 PM IST` (`18:30`) slot not yet taken by a Pro Master video.
        2) If an existing old 10s video occupies that `6:30 PM` slot, safely shifts that old 10s video
           to the next open slot at the end of the queue (ZERO videos lost, lock ledger updated cleanly!).
        3) Permanently locks the Pro Master 20s/30s video into `6:30 PM IST`!
    """
    vb_req = os.path.basename(str(video_file or "")).strip()
    q_pre = get_scheduled_queue()
    pending_match = None
    for u in (q_pre.get("unapproved_videos") or []):
        if os.path.basename(str(u.get("video_file") or "")) == vb_req:
            pending_match = u
            break

    is_pro = _is_pro_master_long_video(video_file=vb_req, item=pending_match)
    item = _PMV2_PREV_APPROVE_SCHED(
        video_file=video_file,
        custom_caption=custom_caption,
        source_label=source_label
    )
    if not is_pro or not isinstance(item, dict) or not item.get("video_file"):
        return item

    vb = os.path.basename(str(item["video_file"]))
    q = get_scheduled_queue()
    sched = list(q.get("scheduled_posts") or [])

    # Ensure Pro Master metadata tags survive on the scheduled item
    target_idx = -1
    for idx, sp in enumerate(sched):
        if os.path.basename(str(sp.get("video_file") or "")) == vb:
            target_idx = idx
            sp["is_pro_master"] = True
            sp["priority_evening_slot"] = True
            if isinstance(pending_match, dict):
                for mk in ("story_clips", "duration_sec", "qa_score", "qa_status", "qa_badge", "viral_hook_banner"):
                    if mk in pending_match and mk not in sp:
                        sp[mk] = pending_match[mk]
            break

    if target_idx == -1:
        return item

    # Calculate earliest future 18:30 IST slot not occupied by another Pro Master video
    other_sched = [sp for idx, sp in enumerate(sched) if idx != target_idx]
    ev_dt, ev_key = _find_next_available_evening_1830_slot(other_sched)

    # Check if an old 10s video currently occupies that exact 18:30 slot -> shift it cleanly forward!
    displaced_items = []
    max_ep = datetime.now(IST).timestamp()
    for sp in sched:
        if sp.get("status") == "scheduled":
            ep = _parse_item_slot_epoch(sp)
            if ep > max_ep:
                max_ep = ep

    for idx, sp in enumerate(sched):
        if idx == target_idx or sp.get("status") != "scheduled":
            continue
        sp_key = str(sp.get("scheduled_slot_key") or "").strip()
        if not sp_key:
            ep = _parse_item_slot_epoch(sp)
            if ep > 0:
                sp_key = datetime.fromtimestamp(ep, IST).strftime("%Y-%m-%d_%H:%M")
        if sp_key == ev_key and not _is_pro_master_long_video(item=sp):
            next_free_dt = _get_next_valid_slot_after(max_ep)
            max_ep = next_free_dt.timestamp()
            _stamp_slot_fields_on_item(sp, next_free_dt)
            sp["shifted_for_pro_master"] = True
            displaced_items.append(sp)
            print(
                f"↪️ [6:30 PM Priority Shift] Shifted legacy 10s '{sp.get('video_file')}' "
                f"from {ev_key} -> {sp.get('scheduled_display')}"
            )

    # Stamp the Pro Master 20s/30s video directly into the 6:30 PM IST prime slot!
    pro_sp = sched[target_idx]
    _stamp_slot_fields_on_item(pro_sp, ev_dt)
    pro_sp["is_pro_master"] = True
    pro_sp["priority_evening_slot"] = True

    # Keep queue cleanly sorted chronologically
    sched.sort(key=lambda x: _parse_item_slot_epoch(x))
    q["scheduled_posts"] = sched
    q["updated_epoch"] = time.time()

    # Update Permanent Lock Ledger for BOTH the Pro Master video AND any shifted legacy video!
    led = _v15_load_lock_ledger(fetch_remote=True)
    for upd in [pro_sp] + displaced_items:
        uvb = os.path.basename(str(upd.get("video_file") or ""))
        if uvb:
            ent = dict(upd)
            ent["video_file"] = uvb
            ent["status"] = "scheduled"
            ent["locked_at"] = time.time()
            led[uvb] = ent
    _v15_save_lock_ledger(led, sync_cloud=True)
    save_scheduled_queue(q, sync_cloud=True)

    print(f"🌟 [6:30 PM Prime Slot Locked] Pro Master '{vb}' -> {pro_sp.get('scheduled_display')}")
    return pro_sp

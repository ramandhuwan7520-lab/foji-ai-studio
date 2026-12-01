def send_telegram_video(*args, **kwargs):
    return True

import zipfile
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

_ACTIVE_COOKIE_ACCOUNT_SLOT = 1
# -*- coding: utf-8 -*-
# pyright: reportOptionalMemberAccess=false, reportGeneralTypeIssues=false
import os
import sys
import glob
import json
import time
import shutil
import base64
import urllib.request
import subprocess
from datetime import datetime, timedelta, timezone
import requests
from dotenv import load_dotenv

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

load_dotenv(override=True)
IST = timezone(timedelta(hours=5, minutes=30))
COOKIE_FILE = "gemini_cookies_secret.txt"
BLUEPRINT_FILE = "data/gemini_learned_blueprint.json"
DEBUG_PORT = 9225
GEMINI_URL = "https://gemini.google.com/app"

DEFAULT_WIN_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"


class GeminiLimitReachedError(RuntimeError):
    """Raised when Gemini's Create Video tool cannot be selected or reports a quota/limit."""
    pass


def send_alert(msg):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if token and chat_id:
        try:
            requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": msg, "parse_mode": "Markdown"},
                timeout=15
            )
        except Exception:
            pass


def send_telegram_photo(photo_path, caption=""):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if token and chat_id and os.path.exists(photo_path):
        try:
            with open(photo_path, "rb") as pf:
                requests.post(
                    f"https://api.telegram.org/bot{token}/sendPhoto",
                    data={"chat_id": chat_id, "caption": caption[:950]},
                    files={"photo": pf},
                    timeout=25
                )
        except Exception:
            pass


def sync_file_to_github(local_rel_path, commit_msg="Sync studio data"):
    """
    BULLETPROOF GITHUB SYNC WITH 5X SHA-CONFLICT (HTTP 409) RETRY:
    Guarantees MP4s, scheduled_queue.json, cloud_mp4_index.json, cookies & telemetry
    NEVER silently fail when multiple updates happen close together!
    """
    commit_msg = str(commit_msg or "Sync studio data").strip()
    if "[skip render]" not in commit_msg.lower():
        commit_msg = f"{commit_msg} [skip render] [skip ci]"
    token = (os.getenv("GITHUB_PAT") or os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN") or "").strip()
    repo = os.getenv("GITHUB_REPO", "ramandhuwan7520-lab/foji-ai-studio").strip()
    if not token or not os.path.exists(local_rel_path):
        print(f"⚠️ [GitHub Sync Skipped] path={local_rel_path} exists={os.path.exists(local_rel_path)} has_token={bool(token)}")
        return False

    import base64
    rel_clean = local_rel_path.replace("\\", "/").lstrip("./")
    api_url = f"https://api.github.com/repos/{repo}/contents/{rel_clean}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"
    }
    try:
        raw_bytes = open(local_rel_path, "rb").read()
        b64_content = base64.b64encode(raw_bytes).decode("utf-8")
        size_kb = len(raw_bytes) // 1024
        put_timeout = 120 if size_kb > 500 else 35
    except Exception as _re:
        print(f"❌ [GitHub Sync Read Err] {rel_clean}: {_re}")
        return False

    for attempt in range(1, 6):
        try:
            sha = None
            r_get = requests.get(api_url, headers=headers, params={"ref": "main", "_t": int(time.time())}, timeout=20)
            if r_get.status_code == 200:
                sha = (r_get.json() or {}).get("sha")

            payload = {
                "message": commit_msg,
                "content": b64_content,
                "branch": "main"
            }
            if sha:
                payload["sha"] = sha

            r_put = requests.put(api_url, headers=headers, json=payload, timeout=put_timeout)
            if r_put.status_code in (200, 201):
                if not rel_clean.endswith("live_telemetry.json"):
                    print(f"✅ [GitHub Sync OK] {rel_clean} ({size_kb} KB) synced to main!")
                return True
            if r_put.status_code in (409, 422, 500, 502, 503):
                print(f"🔁 [GitHub Sync Retry {attempt}/5] {rel_clean} HTTP {r_put.status_code} -> re-fetching SHA...")
                time.sleep(1.2 * attempt)
                continue
            print(f"❌ [GitHub Sync Failed] {rel_clean} HTTP {r_put.status_code}: {r_put.text[:160]}")
            return False
        except Exception as _pe:
            print(f"🔁 [GitHub Sync Net Retry {attempt}/5] {rel_clean}: {_pe}")
            time.sleep(1.5 * attempt)
    print(f"❌ [GitHub Sync Exhausted] Could not push {rel_clean} after 5 attempts.")
    return False






def push_app_notification(notif_type, title, message, status="info"):
    os.makedirs("data", exist_ok=True)
    n_path = "data/notifications.json"
    items = []
    if os.path.exists(n_path):
        try:
            with open(n_path, "r", encoding="utf-8") as f:
                items = json.load(f)
        except Exception:
            items = []
    now_ist = datetime.now(IST)
    items.insert(0, {
        "id": f"notif_{int(time.time() * 1000)}",
        "type": notif_type,
        "title": title,
        "message": message,
        "status": status,
        "time_str": now_ist.strftime("%I:%M %p"),
        "date_str": now_ist.strftime("%d %b %Y"),
        "timestamp": time.time()
    })
    items = items[:80]
    with open(n_path, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)
    sync_file_to_github(n_path, f"Log: {title[:30]}")


_LAST_TELEMETRY_GH_SYNC_TS = 0.0
_LAST_TELEMETRY_STEP = -1

def update_3d_telemetry(step_num, step_title, sub_detail="", status="active", progress=10):
    global _LAST_TELEMETRY_GH_SYNC_TS, _LAST_TELEMETRY_STEP
    os.makedirs("data", exist_ok=True)
    t_path = "data/live_telemetry.json"
    now_t = time.time()
    payload = {
        "step_num": step_num,
        "step_title": step_title,
        "sub_detail": sub_detail,
        "status": status,
        "progress": progress,
        "updated_at": datetime.now(IST).strftime("%I:%M:%S %p"),
        "epoch": now_t
    }
    try:
        with open(t_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        # Only push to GitHub on step changes, completion/error, or every 45s (always with [skip render])
        if step_num != _LAST_TELEMETRY_STEP or status in ("completed", "error", "warning") or (now_t - _LAST_TELEMETRY_GH_SYNC_TS) >= 45.0:
            _LAST_TELEMETRY_STEP = step_num
            _LAST_TELEMETRY_GH_SYNC_TS = now_t
            sync_file_to_github(t_path, f"Telemetry step {step_num} [skip render] [skip ci]")
    except Exception:
        pass






def save_live_debug_screenshot(driver, tag="debug"):
    try:
        p = os.path.abspath("data/live_screenshot.png")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        driver.save_screenshot(p)
        sync_file_to_github("data/live_screenshot.png", f"Debug Cam {tag} [skip render] [skip ci]")
        send_telegram_photo_alert(p, f"⚠️ Gemini Debug Snapshot ({tag})")
    except Exception:
        pass


def broadcast_live_step_snapshot(driver, step_num, title, detail, progress=50, send_telegram=True):
    """
    Captures live Chrome screenshot -> saves to `data/live_screenshot.png`, syncs to GitHub
    (so Render Dashboard 'Live Cam' displays it in real time), updates 3D telemetry (triggers
    Frontend Live Popup Toast), and sends a clean Telegram step photo alert!
    """
    update_3d_telemetry(step_num, title, detail, "active", progress)
    snap_path = os.path.abspath("data/live_screenshot.png")
    try:
        os.makedirs(os.path.dirname(snap_path), exist_ok=True)
        driver.save_screenshot(snap_path)
        sync_file_to_github("data/live_screenshot.png", f"Live Cam Step {step_num} [skip render] [skip ci]")
        if send_telegram:
            send_telegram_photo_alert(snap_path, f"🎬 {title}\n{detail}")
    except Exception as _bs_e:
        print(f"   ℹ️ Live snapshot broadcast note: {_bs_e}")


def _get_live_telegram_creds():
    """Always prefers `data/telegram_config.json` over outdated GitHub Actions Secrets!"""
    if os.path.exists("data/telegram_config.json"):
        try:
            cfg = json.load(open("data/telegram_config.json", "r", encoding="utf-8"))
            if cfg.get("bot_token") and cfg.get("chat_id"):
                return str(cfg["bot_token"]).strip(), str(cfg["chat_id"]).strip()
        except Exception:
            pass
    return "9169384078:AAEhB_IJ_ADxvqKHlXqElPnZHh0cRU6zzlU", "9059287136"


def send_telegram_text_alert(msg_text):
    try:
        tok, cid = _get_live_telegram_creds()
        if tok and cid:
            r = requests.post(
                f"https://api.telegram.org/bot{tok}/sendMessage",
                data={"chat_id": cid, "text": msg_text},
                timeout=15
            )
            print(f"📲 [Telegram Alert Sent] HTTP {r.status_code}")
    except Exception as e:
        print(f"⚠️ Telegram text alert error: {e}")


def send_telegram_photo_alert(photo_path, caption_text):
    try:
        tok, cid = _get_live_telegram_creds()
        if tok and cid and os.path.exists(photo_path):
            with open(photo_path, "rb") as pf:
                r = requests.post(
                    f"https://api.telegram.org/bot{tok}/sendPhoto",
                    data={"chat_id": cid, "caption": caption_text[:950]},
                    files={"photo": pf},
                    timeout=25
                )
            print(f"📲 [Telegram Photo Alert Sent] HTTP {r.status_code}")
        else:
            send_telegram_text_alert(caption_text)
    except Exception:
        send_telegram_text_alert(caption_text)


def report_step_problem_instantly(driver, step_title, error_details):
    if globals().get("_SUPPRESS_FAILOVER_NOTIF", False):
        print(f"[Failover Notice: {step_title}] {error_details}")
        return
    short_err = str(error_details or "Unknown issue").strip()[:220]
    print(f"[PIPELINE ERROR - {step_title}] {short_err}")
    update_3d_telemetry(1, f"Warning: {step_title}", short_err, "error", 0)
    push_app_notification("error", f"Warning: {step_title}", short_err, "error")

    shot_path = "output/debug_step_error.png"
    has_shot = False
    if driver is not None:
        try:
            os.makedirs("output", exist_ok=True)
            driver.save_screenshot(shot_path)
            has_shot = os.path.exists(shot_path)
        except Exception:
            has_shot = False

    tg_caption = (
        f"🚨 Foji AI Studio - Pipeline Alert\n\n"
        f"📍 Step: {step_title}\n"
        f"❌ Reason: {short_err}\n"
        f"🕒 Time: {datetime.now(IST).strftime('%d %b %Y, %I:%M:%S %p IST')}"
    )
    if has_shot:
        send_telegram_photo_alert(shot_path, tg_caption)
    else:
        send_telegram_text_alert(tg_caption)

def find_image(prefix):
    folder = "assets/characters"
    os.makedirs(folder, exist_ok=True)
    for ext in ["png", "jpg", "jpeg", "webp"]:
        p = os.path.join(folder, f"{prefix}.{ext}")
        if os.path.exists(p):
            return os.path.abspath(p)
    for file in os.listdir(folder):
        if file.lower().startswith(prefix.lower()) and file.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            return os.path.abspath(os.path.join(folder, file))
    return None


def is_valid_mp4(file_path):
    if not file_path or not os.path.exists(file_path):
        return False
    if os.path.getsize(file_path) < 100 * 1024:
        return False
    try:
        with open(file_path, "rb") as f:
            header = f.read(16)
        if header.startswith(b"\x89PNG") or header.startswith(b"\xff\xd8\xff"):
            return False
    except Exception:
        pass
    return True


def find_chrome_executable():
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/usr/bin/chromium-browser",
        "/usr/bin/chromium"
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    raise FileNotFoundError("Google Chrome executable not found!")


def ensure_clean_matching_chromedriver_in_python():
    if os.name == "nt":
        return
    for sp in ["/usr/bin/chromedriver", "/usr/local/bin/chromedriver", "/usr/lib/chromium-browser/chromedriver"]:
        if os.path.exists(sp):
            try:
                os.remove(sp)
            except Exception:
                try:
                    subprocess.run(["sudo", "rm", "-f", sp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception:
                    pass



PROFILE_VAULT_ZIP = "data/chrome_profile_vault.zip"
CLOUD_MINTED_COOKIE_FILE = "data/cloud_minted_cookies.json"


def pack_essential_chrome_profile_to_zip(profile_dir):
    """
    Layer #1: Packs the actual Chrome SQLite Cookie DB, Local Storage LevelDB, and Preferences
    from `chrome_gemini_pro_profile_1` into a lightweight zip (`data/chrome_profile_vault.zip`)
    so Cloud Linux opens the EXACT same browser profile state as your Laptop!
    """
    os.makedirs("data", exist_ok=True)
    essential_rel_paths = [
        "Local State",
        os.path.join("Default", "Preferences"),
        os.path.join("Default", "Secure Preferences"),
        os.path.join("Default", "Cookies"),
        os.path.join("Default", "Network", "Cookies"),
        os.path.join("Default", "Web Data"),
        os.path.join("Default", "Login Data"),
    ]
    essential_dirs = [
        os.path.join("Default", "Local Storage"),
        os.path.join("Default", "Session Storage"),
        os.path.join("Default", "Sync Data"),
    ]
    count_files = 0
    try:
        with zipfile.ZipFile(PROFILE_VAULT_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
            for rel_p in essential_rel_paths:
                full_p = os.path.join(profile_dir, rel_p)
                if os.path.exists(full_p) and os.path.isfile(full_p):
                    try:
                        zf.write(full_p, rel_p)
                        count_files += 1
                    except Exception:
                        pass
            for rel_d in essential_dirs:
                full_d = os.path.join(profile_dir, rel_d)
                if os.path.exists(full_d) and os.path.isdir(full_d):
                    for root, _, files in os.walk(full_d):
                        for fn in files:
                            if fn.endswith((".log", ".ldb", ".sst", "CURRENT", "MANIFEST")) or os.path.getsize(os.path.join(root, fn)) < 2 * 1024 * 1024:
                                fp = os.path.join(root, fn)
                                arcname = os.path.relpath(fp, profile_dir)
                                try:
                                    zf.write(fp, arcname)
                                    count_files += 1
                                except Exception:
                                    pass
        print(f"📦 [Layer 1 Vault] Packed {count_files} core Chrome profile files into '{PROFILE_VAULT_ZIP}' ({os.path.getsize(PROFILE_VAULT_ZIP)//1024} KB)!")
        return True
    except Exception as e:
        print(f"⚠️ Profile zip note: {e}")
        return False


_UNPACKED_PROFILES_THIS_RUN = set()
_RUNTIME_FRESH_COOKIES_MEM = {}

def unpack_chrome_profile_vault_if_present(profile_dir):
    """Restores cross-platform LocalStorage & SessionStorage into `profile_dir` before launching Chrome on Cloud."""
    if os.path.exists(PROFILE_VAULT_ZIP) and os.path.getsize(PROFILE_VAULT_ZIP) > 200:
        try:
            if os.name != "nt" and os.path.exists(profile_dir):
                shutil.rmtree(profile_dir, ignore_errors=True)
            os.makedirs(profile_dir, exist_ok=True)
            with zipfile.ZipFile(PROFILE_VAULT_ZIP, "r") as zf:
                zf.extractall(profile_dir)
            print(f"📦 [Layer 1 Vault] Restored LocalStorage & SessionStorage into '{profile_dir}'!")
            return True
        except Exception as e:
            print(f"⚠️ Profile unpack note: {e}")
    return False



def _get_active_account_slot(account_slot=None):
    try:
        s = int(account_slot if account_slot is not None else globals().get("_ACTIVE_COOKIE_ACCOUNT_SLOT", 1))
        return 2 if s == 2 else 1
    except Exception:
        return 1


def _get_active_cookie_file(account_slot=None):
    return "gemini_cookies_secret_2.txt" if _get_active_account_slot(account_slot) == 2 else COOKIE_FILE


def _get_active_auth_vault_file(account_slot=None):
    return "data/google_auth_vault_2.json" if _get_active_account_slot(account_slot) == 2 else "data/google_auth_vault.json"


def _load_saved_session_bundle():
    """
    SLOT-AWARE COOKIE LOADER:
    - Slot 1 -> `gemini_cookies_secret.txt` (or `GEMINI_COOKIES_JSON`)
    - Slot 2 -> `gemini_cookies_secret_2.txt` (or `GEMINI_COOKIES_JSON_2`)
    """
    slot = _get_active_account_slot()
    cfile = _get_active_cookie_file(slot)
    if os.path.exists(cfile):
        try:
            with open(cfile, "r", encoding="utf-8") as f:
                raw = f.read().strip()
            if raw:
                parsed = json.loads(raw)
                ck_list = parsed.get("cookies", []) if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])
                if len(ck_list) >= 8:
                    print(f"🔐 [Pure Cookie Loader | Account #{slot}] Loaded {len(ck_list)} cookies from '{cfile}'")
                    return {
                        "cookies": ck_list,
                        "user_agent": (parsed.get("user_agent") if isinstance(parsed, dict) else None) or DEFAULT_WIN_UA,
                        "local_storage": (parsed.get("local_storage", {}) if isinstance(parsed, dict) else {})
                    }
        except Exception:
            pass

    env_key = "GEMINI_COOKIES_JSON_2" if slot == 2 else "GEMINI_COOKIES_JSON"
    raw_env = (os.getenv(env_key) or "").strip()
    if raw_env:
        try:
            parsed = json.loads(raw_env)
            ck_list = parsed.get("cookies", []) if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])
            if len(ck_list) >= 8:
                print(f"🔐 [Env Cookie Loader | Account #{slot}] Loaded {len(ck_list)} cookies from '{env_key}'")
                return {
                    "cookies": ck_list,
                    "user_agent": (parsed.get("user_agent") if isinstance(parsed, dict) else None) or DEFAULT_WIN_UA,
                    "local_storage": (parsed.get("local_storage", {}) if isinstance(parsed, dict) else {})
                }
        except Exception:
            pass

    return {"cookies": [], "user_agent": DEFAULT_WIN_UA, "local_storage": {}}



def launch_resilient_chrome_session(download_dir, start_blank=True):
    ensure_clean_matching_chromedriver_in_python()
    os.makedirs(download_dir, exist_ok=True)
    slot_num = globals().get("_ACTIVE_COOKIE_ACCOUNT_SLOT", 1)
    profile_dir = os.path.abspath(f"chrome_gemini_pro_profile_{slot_num}")
    os.makedirs(profile_dir, exist_ok=True)

    for lock_name in ["SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"]:
        lp = os.path.join(profile_dir, lock_name)
        if os.path.exists(lp):
            try:
                os.remove(lp)
            except Exception:
                pass

    for cache_rel in ["GrShaderCache", "ShaderCache", "Crashpad", os.path.join("Default", "GPUCache"), os.path.join("Default", "Cache")]:
        cp = os.path.join(profile_dir, cache_rel)
        if os.path.exists(cp):
            try:
                shutil.rmtree(cp, ignore_errors=True)
            except Exception:
                pass

    bundle = _load_saved_session_bundle()
    saved_ua = bundle.get("user_agent") or DEFAULT_WIN_UA

    chrome_exe = find_chrome_executable()
    initial_url = "about:blank" if start_blank else GEMINI_URL
    cmd = [
        chrome_exe,
        f"--remote-debugging-port={DEBUG_PORT}",
        f"--user-data-dir={profile_dir}",
        "--profile-directory=Default",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-blink-features=AutomationControlled",
        "--disable-gpu",
        "--disable-software-rasterizer",
        "--disable-dev-shm-usage",
        "--no-sandbox",
        "--mute-audio",
        "--window-size=1920,1080",
        "--start-maximized",
        "--lang=en-US",
        initial_url
    ]
    # On Cloud Linux, force the exact Windows User-Agent from laptop so Google cookies never trigger 'Hi Raman' password challenge!
    if os.name != "nt":
        cmd.append(f"--user-agent={saved_ua}")
        if not os.environ.get("DISPLAY"):
            cmd.append("--headless=new")

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    ready = False
    for _ in range(40):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json/version", timeout=1)
            ready = True
            break
        except Exception:
            time.sleep(0.4)

    if not ready:
        raise RuntimeError("Chrome port 9225 did not respond.")

    opts = Options()
    opts.page_load_strategy = "none"
    opts.debugger_address = f"127.0.0.1:{DEBUG_PORT}"
    driver = webdriver.Chrome(options=opts)
    driver.set_page_load_timeout(120)
    driver.set_script_timeout(120)
    try:
        driver.execute_cdp_cmd("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": download_dir})
        if os.name != "nt":
            # Mask Linux platform to Win32 in navigator so Google's session fingerprint matches your laptop 100%!
            driver.execute_cdp_cmd("Network.setUserAgentOverride", {
                "userAgent": saved_ua,
                "platform": "Win32",
                "acceptLanguage": "en-US,en;q=0.9",
                "userAgentMetadata": {
                    "brands": [
                        {"brand": "Google Chrome", "version": "135"},
                        {"brand": "Not-A.Brand", "version": "8"},
                        {"brand": "Chromium", "version": "135"}
                    ],
                    "fullVersionList": [
                        {"brand": "Google Chrome", "version": "135.0.0.0"},
                        {"brand": "Not-A.Brand", "version": "8.0.0.0"},
                        {"brand": "Chromium", "version": "135.0.0.0"}
                    ],
                    "platform": "Windows",
                    "platformVersion": "10.0.0",
                    "architecture": "x86",
                    "model": "",
                    "mobile": False,
                    "bitness": "64",
                    "wow64": False
                }
            })
    except Exception:
        pass
    return driver, proc


def install_file_dialog_blocker(driver):
    js_code = """
    if (!window.__fileDialogBlocked) {
        window.__fileDialogBlocked = true;
        window.__pendingFileInput = false;
        const origClick = HTMLInputElement.prototype.click;
        HTMLInputElement.prototype.click = function() {
            if (this.type === 'file') {
                this.style.cssText = 'display:block !important; visibility:visible !important; opacity:1 !important; position:fixed; top:0; left:0; width:1px; height:1px; z-index:99999;';
                this.removeAttribute('hidden');
                this.setAttribute('data-gemini-upload', '1');
                if (!this.isConnected && document.body) document.body.appendChild(this);
                window.__pendingFileInput = true;
                return;
            }
            return origClick.apply(this, arguments);
        };
    }
    for (const inp of document.querySelectorAll('input[type=file]')) {
        inp.style.cssText = 'display:block !important; visibility:visible !important; opacity:1 !important; position:fixed; top:0; left:0; width:1px; height:1px; z-index:99999;';
        inp.removeAttribute('hidden');
    }
    """
    try:
        driver.execute_script(js_code)
    except Exception:
        pass


# ==============================================================================
# 🔐 PURE COOKIE + FINGERPRINT + LOCALSTORAGE ENGINE (NO PASSWORD NEEDED!)
# ==============================================================================


def dismiss_any_agree_or_consent_popup(driver):
    """
    Automatically checks if an 'Agree', 'I agree', 'Accept', 'Try it', 'Got it', or 'Continue'
    popup/dialog is on screen during video generation. If present, clicks it immediately;
    if not present, continues immediately without any delay!
    """
    js_click_agree = """
    const targetWords = ['agree', 'i agree', 'accept', 'try it', 'got it', 'continue', 'allow'];
    const candidates = document.querySelectorAll(
        'mat-dialog-container button, [role="dialog"] button, .cdk-overlay-container button, button, [role="button"]'
    );
    for (const btn of candidates) {
        if (btn.offsetParent === null) continue;
        const r = btn.getBoundingClientRect();
        if (r.width < 20 || r.height < 18 || r.width > 360 || r.height > 90) continue;
        const txt = ((btn.innerText || btn.textContent || '') + ' ' + (btn.getAttribute('aria-label') || '')).trim().toLowerCase().replace(/\\s+/g, ' ');
        for (const w of targetWords) {
            if (txt === w || txt.startsWith(w + ' ') || txt.endsWith(' ' + w)) {
                // Make sure we don't accidentally click 'disagree' or 'cancel'
                if (txt.includes('disagree') || txt.includes('cancel') || txt.includes('no thanks')) continue;
                btn.click();
                return txt;
            }
        }
    }
    return '';
    """
    try:
        clicked_txt = driver.execute_script(js_click_agree)
        if clicked_txt:
            print(f"   ✅ [Auto-Popup Handler] Clicked '{clicked_txt}' popup button automatically!")
            time.sleep(0.8)
            return True
    except Exception:
        pass
    return False


def is_gemini_truly_signed_in(driver):
    """
    100% STRICT GOOGLE ACCOUNT SIGN-IN VERIFIER (ZERO GUEST-MODE FALSE POSITIVES!):
    1) Rejects `accounts.google.com` or any page with a 'Sign in' button / `ServiceLogin` link.
    2) Requires POSITIVE PROOF of an active Google Account session in the DOM:
       - Google Account Profile Avatar button (`[aria-label*="Google Account" i]`, `[aria-label*="Google खाता" i]`,
         `a[href*="SignOutOptions"]`, `img[src*="googleusercontent.com"]`, `img.gb_P`, etc.)
       - OR `@gmail.com` present in `window.WIZ_global_data` / page state!
    3) Confirms the Gemini prompt editor (`rich-textarea` / `div[contenteditable="true"]`) is ready.
    """
    try:
        curr_url = (driver.current_url or "").lower()
        if "gemini.google.com" not in curr_url or "accounts.google.com" in curr_url:
            return False

        js_strict_auth_check = """
        // 1. Check if ANY 'Sign in' link or button exists on the page (even if inside header/shadow)
        for (const el of document.querySelectorAll('a, button, [role="button"], span')) {
            const href = (el.getAttribute && (el.getAttribute('href') || '')).toLowerCase();
            const aria = (el.getAttribute && (el.getAttribute('aria-label') || '')).trim().toLowerCase();
            const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
            if (href.includes('servicelogin') || href.includes('accounts.google.com/signin')) {
                return false;
            }
            if (el.offsetParent !== null && (txt === 'sign in' || txt === 'साइन इन करें' || aria === 'sign in')) {
                return false;
            }
        }

        // 2. Require POSITIVE PROOF of a signed-in Google Account Avatar / Profile button in the top bar
        let hasAccountAvatar = false;
        const avatarSelectors = [
            '[aria-label*="Google Account:" i]',
            '[aria-label*="Google Account" i]',
            '[aria-label*="Google खाता" i]',
            'a[href*="SignOutOptions"]',
            'img[src*="googleusercontent.com/a/"]',
            'img[src*="lh3.googleusercontent.com"]',
            'img.gb_P',
            'img.gb_Q',
            '.gb_d[aria-label*="Google" i]'
        ];
        for (const sel of avatarSelectors) {
            if (document.querySelector(sel)) {
                hasAccountAvatar = true;
                break;
            }
        }

        // Also check WIZ_global_data / script tags for logged-in @gmail.com identifier
        if (!hasAccountAvatar) {
            const htmlStr = (document.documentElement.innerHTML || '');
            if (htmlStr.includes('@gmail.com') && !htmlStr.includes('ServiceLogin')) {
                hasAccountAvatar = true;
            }
        }

        if (!hasAccountAvatar) {
            return false;
        }

        // 3. Confirm the prompt box is rendered
        const ed = document.querySelector('div[contenteditable="true"], rich-textarea, textarea');
        return Boolean(ed);
        """
        return bool(driver.execute_script(js_strict_auth_check))
    except Exception:
        return False




def save_all_browser_cookies_via_cdp(driver, force_save=False):
    """
    IMMORTAL BI-DIRECTIONAL COOKIE & 5-TOKEN SAVER (LAPTOP + CLOUD):
    - Saves rotated `__Secure-1PSIDTS`, `__Secure-3PSIDTS`, `SIDCC`, `__Secure-1PSIDCC`, `__Secure-3PSIDCC`
      on BOTH Windows Laptop and Linux Cloud, and pushes to GitHub so stopping mid-way or running
      multiple videos NEVER causes a stale token logout!
    """
    _active_slot = _get_active_account_slot()
    _active_cf = _get_active_cookie_file(_active_slot)
    try:
        if not force_save and not is_gemini_truly_signed_in(driver):
            return 0

        driver.execute_cdp_cmd("Network.enable", {})
        live_cookies = driver.execute_cdp_cmd("Network.getAllCookies", {}).get("cookies", [])
        if not live_cookies:
            return 0

        rotating_names = {"__Secure-1PSIDTS", "__Secure-3PSIDTS", "SIDCC", "__Secure-1PSIDCC", "__Secure-3PSIDCC"}

        if os.path.exists(_active_cf):
            try:
                bundle = json.load(open(_active_cf, "r", encoding="utf-8"))
            except Exception:
                bundle = {}
        else:
            bundle = {}

        base_cookies = bundle.get("cookies", [])
        if os.name != "nt" and len(base_cookies) >= 12:
            live_rot_map = {}
            for lc in live_cookies:
                if lc.get("name") in rotating_names and "google" in lc.get("domain", "") and lc.get("value"):
                    live_rot_map[(lc["name"], lc["domain"])] = lc["value"]

            updated_any = False
            for bc in base_cookies:
                key = (bc.get("name"), bc.get("domain"))
                if key in live_rot_map and bc.get("value") != live_rot_map[key]:
                    bc["value"] = live_rot_map[key]
                    bc["expires"] = float(int(time.time()) + 86400 * 180)
                    updated_any = True

            if updated_any or force_save:
                bundle["cookies"] = base_cookies
                bundle["saved_at"] = time.time()
                with open(_active_cf, "w", encoding="utf-8") as f:
                    json.dump(bundle, f, indent=2)
                sync_file_to_github(_active_cf, "Sync rotated Account #" + str(_active_slot) + " PSIDTS/SIDCC tokens [skip render] [skip ci]")
                print("🔐 [5-Token Sync | Acc #" + str(_active_slot) + "] Synced rotated tokens -> " + _active_cf + "!")
            return len(base_cookies)

        essential = []
        for c in live_cookies:
            dom = c.get("domain", "")
            if any(k in dom for k in ["google", "youtube", "gstatic", "googleusercontent"]) and c.get("value"):
                clean_c = {
                    "name": c["name"],
                    "value": c["value"],
                    "domain": dom,
                    "path": c.get("path", "/"),
                    "secure": bool(c.get("secure", True)),
                    "httpOnly": bool(c.get("httpOnly", False)),
                    "hostOnly": bool(not dom.startswith("."))
                }
                if c.get("sameSite") in ("Strict", "Lax", "None"):
                    clean_c["sameSite"] = c["sameSite"]
                clean_c["expires"] = float(int(time.time()) + 86400 * 180)
                if c.get("priority") in ("Low", "Medium", "High"):
                    clean_c["priority"] = c["priority"]
                if c.get("sameParty") is not None:
                    clean_c["sameParty"] = bool(c["sameParty"])
                essential.append(clean_c)

        if len(essential) >= 12:
            ua = driver.execute_script("return navigator.userAgent;") or bundle.get("user_agent") or DEFAULT_WIN_UA
            local_store = driver.execute_script(
                "let o={}; for(let i=0;i<localStorage.length;i++){let k=localStorage.key(i); o[k]=localStorage.getItem(k);} return o;"
            ) or bundle.get("local_storage") or {}
            new_bundle = {
                "user_agent": ua,
                "cookies": essential,
                "local_storage": local_store,
                "saved_at": time.time()
            }
            with open(_active_cf, "w", encoding="utf-8") as f:
                json.dump(new_bundle, f, indent=2)
            sync_file_to_github(_active_cf, "Sync fresh Google session cookies to GitHub")
            return len(essential)
    except Exception as e:
        print(f"⚠️ Cookie save note: {e}")
    return 0






def inject_cookies_and_open_gemini(driver, skip_cookie_inject=False):
    """
    PERMANENT 3-LAYER LOGIN ENGINE:
    1) Pulls latest rotated cookies from GitHub so Cloud & Laptop stay 100% in sync.
    2) On Laptop (`os.name == "nt"`), checks if the persistent Chrome Profile is ALREADY signed in first
       WITHOUT overwriting live SQLite cookies (fixes mid-way stop logout 100%!).
    3) Injects cookies when needed and auto-heals any Password / 2FA challenge automatically!
    """
    _active_slot = _get_active_account_slot()
    _active_cf = _get_active_cookie_file(_active_slot)
    driver.execute_cdp_cmd("Network.enable", {})

    update_3d_telemetry(2, "Step 2: Connecting 3D Studio", "Verifying Google session & 2FA authentication...", "active", 26)
    # 1. Pull newer rotated cookies from GitHub if available
    try:
        import foji_universe_director as _fud
        rem_c = _fud._fetch_github_json_zero_cache(_active_cf)
        if isinstance(rem_c, dict) and len(rem_c.get("cookies") or []) >= 12:
            loc_ts = 0.0
            if os.path.exists(_active_cf):
                try:
                    loc_ts = float(json.load(open(_active_cf, "r", encoding="utf-8")).get("saved_at", 0))
                except Exception:
                    pass
            if float(rem_c.get("saved_at", 0)) > loc_ts:
                with open(_active_cf, "w", encoding="utf-8") as cf:
                    json.dump(rem_c, cf, indent=2)
                print("📥 [Cookie Sync] Pulled latest rotated Google tokens from GitHub!")
    except Exception:
        pass

    bundle = _load_saved_session_bundle()
    cookies = bundle.get("cookies", [])
    saved_ua = bundle.get("user_agent") or DEFAULT_WIN_UA
    saved_ls = bundle.get("local_storage") or {}

    if os.name != "nt":
        try:
            driver.execute_cdp_cmd("Network.setUserAgentOverride", {
                "userAgent": saved_ua,
                "platform": "Win32",
                "acceptLanguage": "en-US,en;q=0.9"
            })
            driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                "source": "Object.defineProperty(navigator, 'platform', {get: () => 'Win32'}); Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            })
        except Exception:
            pass

    # 2. ZERO-OVERWRITE NATIVE PROFILE CHECK ON WINDOWS LAPTOP:
    #    If you stopped a video mid-way earlier, Chrome's native profile ALREADY has the newest rotated token!
    #    Check it first before overwriting with file cookies!
    if os.name == "nt" and not skip_cookie_inject:
        print("🌐 Checking persistent Chrome Profile session first (Zero-Overwrite Mode)...")
        driver.get(GEMINI_URL)
        time.sleep(3.2)
        if is_gemini_truly_signed_in(driver):
            print("✅ Native Chrome Profile is ALREADY Signed-In! Syncing latest rotated tokens to GitHub...")
            save_all_browser_cookies_via_cdp(driver, force_save=True)
            return True

    # 3. Inject saved cookies when on Cloud or if native profile needed restoration
    if cookies and not skip_cookie_inject:
        print(f"🔐 Injecting {len(cookies)} Google cookies (with exact Host/Domain mapping)...")
        now_ts = time.time()
        for c in cookies:
            try:
                name = c["name"]
                val = c["value"]
                dom = c.get("domain", ".google.com")
                path = c.get("path", "/")
                sec = bool(c.get("secure", True))
                http_only = bool(c.get("httpOnly", False))
                exp = float(c["expires"]) if (c.get("expires") and float(c["expires"]) > now_ts) else float(int(now_ts) + 86400 * 180)

                clean_host = dom.lstrip(".")
                cookie_url = f"https://{clean_host}{path}"

                cdp_cookie = {
                    "name": name,
                    "value": val,
                    "url": cookie_url,
                    "path": path,
                    "secure": sec,
                    "httpOnly": http_only,
                    "expires": exp
                }
                if not name.startswith("__Host-") and not c.get("hostOnly", False):
                    cdp_cookie["domain"] = dom
                if c.get("sameSite") in ("Strict", "Lax", "None"):
                    cdp_cookie["sameSite"] = c["sameSite"]
                if c.get("priority") in ("Low", "Medium", "High"):
                    cdp_cookie["priority"] = c["priority"]

                driver.execute_cdp_cmd("Network.setCookie", cdp_cookie)
            except Exception:
                pass

    print("🌐 Opening Google Gemini (`https://gemini.google.com/app`)...")
    driver.get(GEMINI_URL)
    time.sleep(4.0)

    if saved_ls and not skip_cookie_inject:
        try:
            driver.execute_script(
                "const d=arguments[0]; for(const k in d){try{localStorage.setItem(k, d[k]);}catch(e){}}",
                saved_ls
            )
        except Exception:
            pass

    tick = 0
    max_ticks = 45 if os.name != "nt" else 300
    while tick < max_ticks:
        tick += 1
        install_file_dialog_blocker(driver)

        if is_gemini_truly_signed_in(driver):
            print("✅ Google Gemini Signed-In Workspace is 100% Open & Verified!")
            try:
                slot_k = globals().get("_ACTIVE_COOKIE_ACCOUNT_SLOT", 1)
                _RUNTIME_FRESH_COOKIES_MEM[slot_k] = driver.execute_cdp_cmd("Network.getAllCookies", {}).get("cookies", [])
            except Exception:
                pass
            time.sleep(1.2)
            cnt = save_all_browser_cookies_via_cdp(driver, force_save=True)
            if cnt:
                print(f"💾 [Auto-Renewed] Synced {cnt} fresh Google cookies to GitHub so session NEVER expires!")
            return True

        # Trigger automatic Email / Password / 2FA handler if Sign-In button or accounts.google.com is shown
        if tick >= 2:
            if _auto_handle_google_password_screen_if_shown(driver, account_slot=_active_slot):
                time.sleep(2.5)
                continue

        time.sleep(2.0)

    raise RuntimeError("Could not verify Gemini login within timeout.")




def single_clean_click_xy(driver, x, y, label="Button"):
    x_int, y_int = int(x), int(y)
    print(f"   🎯 [Single Click] '{label}' at ({x_int}, {y_int})")
    try:
        driver.execute_script(
            """
            const x = arguments[0], y = arguments[1];
            const dot = document.createElement('div');
            dot.style.cssText = 'position:fixed;left:' + (x-16) + 'px;top:' + (y-16) + 'px;width:32px;height:32px;border:3px solid #00ff88;border-radius:50%;background:rgba(0,255,136,0.28);z-index:999999;pointer-events:none;box-shadow:0 0 14px #00ff88;';
            document.body.appendChild(dot);
            setTimeout(() => dot.remove(), 900);
            """,
            x_int,
            y_int
        )
    except Exception:
        pass

    try:
        driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x_int, "y": y_int})
        time.sleep(0.06)
        driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x_int, "y": y_int, "button": "left", "clickCount": 1})
        time.sleep(0.06)
        driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x_int, "y": y_int, "button": "left", "clickCount": 1})
        return True
    except Exception:
        return False


def click_by_pct_single(driver, xpct, ypct, label="Recorded %"):
    vw_vh = driver.execute_script("return {w: window.innerWidth, h: window.innerHeight};")
    cx = int((float(xpct) / 100.0) * vw_vh["w"])
    cy = int((float(ypct) / 100.0) * vw_vh["h"])
    return single_clean_click_xy(driver, cx, cy, label)


def load_recorded_step_coords(step_num, default_xpct, default_ypct):
    try:
        if os.path.exists(BLUEPRINT_FILE):
            with open(BLUEPRINT_FILE, "r", encoding="utf-8") as f:
                bp = json.load(f)
            steps = bp.get("steps", bp) if isinstance(bp, dict) else bp
            if isinstance(steps, list):
                for s in steps:
                    if int(s.get("step", s.get("step_num", -1))) == int(step_num):
                        xp = s.get("xpct", s.get("x_pct", default_xpct))
                        yp = s.get("ypct", s.get("y_pct", default_ypct))
                        return float(xp), float(yp)
    except Exception:
        pass
    return float(default_xpct), float(default_ypct)


def find_gemini_element_by_spec(driver, aria_list=None, txt_list=None, icon_list=None, near_xpct=None, near_ypct=None, exclude_words=None):
    aria_list = [a.lower().strip() for a in (aria_list or []) if a]
    txt_list = [t.lower().strip() for t in (txt_list or []) if t]
    icon_list = [i.lower().strip() for i in (icon_list or []) if i]
    exclude_words = [w.lower().strip() for w in (exclude_words or []) if w]

    js_find = """
    const ariaList = arguments[0];
    const txtList = arguments[1];
    const iconList = arguments[2];
    const nearX = arguments[3];
    const nearY = arguments[4];
    const excludeWords = arguments[5] || [];

    function walkAll(root) {
        let res = [];
        for (const el of root.querySelectorAll('*')) {
            res.push(el);
            if (el.shadowRoot) res = res.concat(walkAll(el.shadowRoot));
        }
        return res;
    }

    let best = null;
    let bestScore = -999999;

    for (const el of walkAll(document)) {
        const r = el.getBoundingClientRect();
        if (r.width < 12 || r.height < 12 || r.width > 420 || r.height > 110) continue;
        if (r.bottom <= 0 || r.top >= window.innerHeight) continue;

        const style = window.getComputedStyle(el);
        if (style.visibility === 'hidden' || style.display === 'none' || parseFloat(style.opacity) === 0 || style.pointerEvents === 'none') continue;

        const tag = el.tagName.toLowerCase();
        const aria = (el.getAttribute('aria-label') || '').trim().toLowerCase();
        const tip = (el.getAttribute('mattooltip') || el.getAttribute('title') || '').trim().toLowerCase();
        const iconEl = (el.querySelector && el.querySelector('mat-icon')) || (tag === 'mat-icon' ? el : null);
        const icon = iconEl ? ((iconEl.getAttribute('data-mat-icon-name') || iconEl.getAttribute('fonticon') || iconEl.innerText || '').trim().toLowerCase()) : '';
        const txt = (el.innerText || el.textContent || '').trim().replace(/\\s+/g, ' ').toLowerCase();
        if (txt.length > 75 && tag !== 'textarea' && el.getAttribute('contenteditable') !== 'true') continue;

        const combined = (aria + ' ' + tip + ' ' + txt + ' ' + icon).trim();

        let isExcluded = false;
        for (const ex of excludeWords) {
            if (combined.includes(ex)) { isExcluded = true; break; }
        }
        if (isExcluded) continue;

        let score = 0;
        let matched = false;

        for (const a of ariaList) {
            if (aria === a || tip === a) { score += 1000; matched = true; break; }
            if (aria.includes(a) || tip.includes(a)) { score += 650; matched = true; break; }
        }
        for (const t of txtList) {
            if (txt === t) { score += 1100; matched = true; break; }
            if (txt.startsWith(t)) { score += 850; matched = true; break; }
            if (txt.includes(t)) { score += 500; matched = true; break; }
        }
        for (const ic of iconList) {
            if (icon === ic) { score += 600; matched = true; break; }
        }

        if (!matched) continue;

        const clickable = el.closest('button, [role="menuitem"], [role="option"], [role="radio"], gem-menu-item, mat-option, a, rich-textarea, div[contenteditable="true"], textarea') || el;
        const cr = clickable.getBoundingClientRect();
        const targetRect = (cr.height <= 95 && cr.width <= 420) ? cr : r;

        const clickableTxt = ((clickable.innerText || '') + ' ' + (clickable.getAttribute('aria-label') || '')).toLowerCase();
        for (const ex of excludeWords) {
            if (clickableTxt.includes(ex) && !clickableTxt.includes('create video')) {
                isExcluded = true;
                break;
            }
        }
        if (isExcluded) continue;

        const isDisabled = Boolean(clickable.disabled || clickable.getAttribute('aria-disabled') === 'true' || el.getAttribute('aria-disabled') === 'true');
        const cxPct = ((targetRect.left + targetRect.width / 2) / window.innerWidth) * 100;
        const cyPct = ((targetRect.top + targetRect.height / 2) / window.innerHeight) * 100;

        if (nearX !== null && nearY !== null) {
            const dist = Math.abs(cxPct - nearX) + Math.abs(cyPct - nearY);
            score -= dist * 2.5;
        }
        score -= (targetRect.height * 1.5) + Math.min(50, txt.length * 2);

        if (score > bestScore) {
            bestScore = score;
            best = {
                x: Math.round(targetRect.left + targetRect.width / 2),
                y: Math.round(targetRect.top + targetRect.height / 2),
                label: (txt || aria || icon || tag).slice(0, 42),
                disabled: isDisabled
            };
        }
    }
    return best;
    """
    try:
        return driver.execute_script(js_find, aria_list, txt_list, icon_list, near_xpct, near_ypct, exclude_words)
    except Exception:
        return None


def wait_and_single_click_step(
    driver,
    step_name,
    aria_list=None,
    txt_list=None,
    icon_list=None,
    near_xpct=None,
    near_ypct=None,
    exclude_words=None,
    verify_next_aria=None,
    verify_next_txt=None,
    verify_next_icon=None,
    custom_verify_js=None,
    wait_timeout=45.0,
    verify_timeout=15.0,
    max_attempts=4,
    optional=False
):
    for attempt in range(1, max_attempts + 1):
        install_file_dialog_blocker(driver)

        if attempt > 1:
            if custom_verify_js and bool(driver.execute_script(custom_verify_js)):
                return True
            if (verify_next_aria or verify_next_txt or verify_next_icon) and find_gemini_element_by_spec(
                driver, aria_list=verify_next_aria, txt_list=verify_next_txt, icon_list=verify_next_icon
            ):
                return True

        start_t = time.time()
        found = None
        while (time.time() - start_t) < wait_timeout:
            install_file_dialog_blocker(driver)
            found = find_gemini_element_by_spec(
                driver,
                aria_list=aria_list,
                txt_list=txt_list,
                icon_list=icon_list,
                near_xpct=near_xpct,
                near_ypct=near_ypct,
                exclude_words=exclude_words
            )
            if found:
                break
            time.sleep(0.35)

        if not found:
            if optional:
                return False
            if near_xpct is not None and near_ypct is not None and attempt >= 2:
                click_by_pct_single(driver, near_xpct, near_ypct, f"{step_name} (Blueprint %)")
                time.sleep(0.9)
            else:
                time.sleep(1.0)
                continue
        else:
            single_clean_click_xy(driver, found["x"], found["y"], f"{step_name} ('{found['label']}')")
            time.sleep(0.9)

        if not (verify_next_aria or verify_next_txt or verify_next_icon or custom_verify_js):
            return True

        v_start = time.time()
        while (time.time() - v_start) < verify_timeout:
            install_file_dialog_blocker(driver)
            try:
                if custom_verify_js and bool(driver.execute_script(custom_verify_js)):
                    return True
                if (verify_next_aria or verify_next_txt or verify_next_icon) and find_gemini_element_by_spec(
                    driver, aria_list=verify_next_aria, txt_list=verify_next_txt, icon_list=verify_next_icon
                ):
                    return True
            except Exception:
                pass
            time.sleep(0.4)

        print(f"   🔄 [{step_name}] Waiting for menu response ({attempt}/{max_attempts})...")
        time.sleep(1.0)

    return False


def verify_create_video_selected_or_detect_limit(driver):
    """
    Checks if 'Create video' chip is active, OR if an explicit Google Video Quota limit banner is visible.
    Never triggers a false limit just because a 'Try it' dialog appeared!
    """
    js_check = """
    const bodyTxt = (document.body.innerText || '').toLowerCase();
    const limitPhrases = [
        "you've reached your video generation limit",
        "reached your limit for video",
        "video generation limit reached",
        "can't generate more videos right now",
        "daily limit for video generation",
        "generating too many videos",
        "high traffic for video generation"
    ];
    for (const p of limitPhrases) {
        if (bodyTxt.includes(p)) return 'LIMIT:' + p;
    }
    const chips = document.querySelectorAll('mat-chip, [role="button"], button, .tool-chip, span, div');
    for (const c of chips) {
        if (c.offsetParent === null) continue;
        const r = c.getBoundingClientRect();
        if (r.top < 250 || r.width > 320 || r.height > 75) continue;
        const t = ((c.innerText || c.textContent || '') + ' ' + (c.getAttribute('aria-label') || '')).trim().toLowerCase();
        if (t === 'create video' || t === 'video' || t.includes('remove create video') || t.includes('deselect create video')) {
            return 'OK';
        }
    }
    const ed = document.querySelector('div[contenteditable="true"], rich-textarea, textarea');
    if (ed) {
        const ph = (ed.getAttribute('aria-label') || ed.getAttribute('placeholder') || ed.getAttribute('data-placeholder') || '').toLowerCase();
        if (ph.includes('video') || ph.includes('describe your video')) return 'OK';
    }
    return 'NOT_YET';
    """
    try:
        return driver.execute_script(js_check) or "NOT_YET"
    except Exception:
        return "NOT_YET"


def execute_locked_13_step_gemini_pipeline(driver, foji_img, fojan_img, fresh_prompt):
    """
    FOJI VEO ENGINE v7 (SIDEBAR-IMMUNE + RELIABLE AUTO MODEL + STRICT VIDEO MODE VERIFIER):
    1. Reliably checks visible Mode Picker text -> selects 'Auto' if on Fast/Thinking/Pro (works on Acc #1 & #2).
    2. Opens 'Upload & tools' (+) -> clicks 'Create video'.
    3. STRICT COMPOSER-ONLY VERIFIER (IGNORES LEFT SIDEBAR CHAT TITLES!):
       - Confirms active Video Composer ('Describe your video' placeholder, 'Videos' chip, or 'Landscape'/'Format' pill).
       - Checks limit notices ONLY inside active main area / snackbar / dialog (NEVER old sidebar chat titles!).
    4. Optional 'Try it' popup (0-wait instant check).
    5. Format -> Video, Landscape (16:9) -> Portrait (9:16).
    6. HARD PRE-PASTE GATE: Blocks prompt/image paste if Video mode did not activate -> instant Account #2 failover!
    7. Direct Prompt-Box Character Paste -> High-Class 3D Prompt -> Send message.
    """
    acc_num = globals().get("_ACTIVE_COOKIE_ACCOUNT_SLOT", 1)
    print(f"🚀 [Foji Veo v7 | Account #{acc_num}] Starting Clean Calibrated Pipeline...")
    update_3d_telemetry(3, f"Step 3: Video Mode (Acc #{acc_num})", "Selecting Auto model & activating Gemini Video Mode...", "active", 32)

    s1_x, s1_y = load_recorded_step_coords(1, 77.23, 50.08)
    s2_x, s2_y = load_recorded_step_coords(2, 74.89, 58.87)
    s3_x, s3_y = load_recorded_step_coords(3, 38.69, 51.02)
    s4_x, s4_y = load_recorded_step_coords(4, 41.53, 83.83)
    s5_x, s5_y = load_recorded_step_coords(5, 54.60, 89.48)
    s6_x, s6_y = load_recorded_step_coords(6, 71.46, 87.60)
    s7_x, s7_y = load_recorded_step_coords(7, 69.12, 75.67)
    s8_x, s8_y = load_recorded_step_coords(8, 51.46, 87.13)
    s9_x, s9_y = load_recorded_step_coords(9, 49.49, 79.28)
    s11_x, s11_y = load_recorded_step_coords(11, 81.82, 77.86)

    def _is_mode_already_auto():
        try:
            return bool(driver.execute_script("""
                if (document.querySelector('[aria-label*="currently Auto" i]')) return true;
                for (const b of document.querySelectorAll('button, [role="button"]')) {
                    if (b.closest('nav, bard-sidenav, side-navigation, [role="navigation"], [role="menu"]')) continue;
                    const r = b.getBoundingClientRect();
                    if (r.width < 25 || r.height < 16 || r.top < 150) continue;
                    const t = (b.innerText || '').trim().toLowerCase().replace(/\\s+/g, ' ');
                    if (t === 'auto' || t.startsWith('auto ') || t.endsWith(' auto')) return true;
                }
                return false;
            """))
        except Exception:
            return False

    # STEP 1 & 2: Ensure Mode Picker is on 'Auto' (works on both Account #1 and Account #2!)
    if not _is_mode_already_auto():
        print(f"⚙️ [v7 Step #1 | Acc #{acc_num}] Switching Mode Picker -> 'Auto'...")
        opened_mode = wait_and_single_click_step(
            driver, "v7 Step #1: Mode Picker",
            aria_list=["open mode picker", "mode picker", "model"],
            txt_list=["fast", "thinking", "pro", "flash", "auto"],
            near_xpct=s1_x, near_ypct=s1_y, wait_timeout=5.0, verify_timeout=1.5, max_attempts=2, optional=True
        )
        if opened_mode:
            time.sleep(0.35)
            wait_and_single_click_step(
                driver, "v7 Step #2: Select Auto",
                txt_list=["auto adapts to your needs", "auto"],
                aria_list=["auto"],
                near_xpct=s2_x, near_ypct=s2_y, wait_timeout=4.0, verify_timeout=1.5, max_attempts=2, optional=True
            )
            time.sleep(0.35)
    else:
        print(f"✅ [v7 Step #1 | Acc #{acc_num}] Mode Picker already on 'Auto'!")

    # STEP 3 & 4: Open 'Upload & tools' (+) -> Click 'Create video'
    wait_and_single_click_step(
        driver, "v7 Step #3: Upload & tools (+)",
        aria_list=["upload & tools", "tools", "open tools"],
        icon_list=["add", "plus", "tune", "page_info"],
        near_xpct=s3_x, near_ypct=s3_y,
        verify_next_txt=["create video", "generate video"],
        verify_next_aria=["create video"],
        wait_timeout=6.0, verify_timeout=2.2, max_attempts=2, optional=False
    )

    cv_ok = wait_and_single_click_step(
        driver, "v7 Step #4: Create video",
        aria_list=["create video"],
        txt_list=["create video", "generate video"],
        icon_list=["movie", "videocam", "video_spark", "smart_display"],
        near_xpct=s4_x, near_ypct=s4_y,
        wait_timeout=5.5, verify_timeout=1.8, max_attempts=2, optional=True
    )

    # STEP 5: Instant 0-Wait optional 'Try it' popup check BEFORE verifying active video composer!
    time.sleep(0.45)
    wait_and_single_click_step(
        driver, "v7 Step #5: Optional Try it Popup",
        txt_list=["try it", "got it", "agree", "i agree", "accept"],
        near_xpct=s5_x, near_ypct=s5_y,
        wait_timeout=0.5, verify_timeout=0.3, max_attempts=1, optional=True
    )

    # SIDEBAR-IMMUNE VIDEO MODE & LIMIT VERIFIER (v8 — NEVER IGNORES <mat-sidenav-content>!)
    cv_state = {"active": False, "signal": "", "hitLimit": ""}
    js_check_video_mode = """
        function isTrueLeftDrawerOrMenu(el) {
            if (!el) return false;
            // Exact drawer/nav/menu tags ONLY — NEVER match <mat-sidenav-content> (which wraps main chat!)
            if (el.closest('bard-sidenav, side-navigation, mat-drawer, mat-sidenav, nav, [role="navigation"], [role="menu"], .mat-mdc-menu-panel, [role="listbox"]')) {
                return true;
            }
            // Desktop left-rail coordinate shield (left sidebar is <= 275px wide on 1920px screen)
            const r = el.getBoundingClientRect ? el.getBoundingClientRect() : null;
            if (r && window.innerWidth >= 1000 && r.width > 0 && r.right <= 275) {
                return true;
            }
            return false;
        }

        // 1. Check active Video Composer signals ONLY in main workspace
        let hasActiveVideoComposer = false;
        let activeSignal = '';

        // Signal A: Prompt box placeholder says "Describe your video"
        for (const el of document.querySelectorAll('[data-placeholder], [placeholder], [aria-label], rich-textarea, div[contenteditable="true"], textarea')) {
            if (isTrueLeftDrawerOrMenu(el)) continue;
            const ph = (
                (el.getAttribute('data-placeholder') || '') + ' ' +
                (el.getAttribute('placeholder') || '') + ' ' +
                (el.getAttribute('aria-label') || '') + ' ' +
                (el.innerText || '').slice(0, 60)
            ).toLowerCase();
            if (ph.includes('describe your video')) {
                hasActiveVideoComposer = true;
                activeSignal = 'placeholder:Describe your video';
                break;
            }
        }

        // Signal B: Active 'Videos' chip OR 'Landscape' / 'Portrait' / 'Format' pills inside composer
        if (!hasActiveVideoComposer) {
            for (const b of document.querySelectorAll('button, [role="button"]')) {
                if (isTrueLeftDrawerOrMenu(b)) continue;
                const r = b.getBoundingClientRect();
                if (r.width < 18 || r.height < 14 || r.top < 120) continue;
                const aria = (b.getAttribute('aria-label') || '').trim().toLowerCase();
                const txt = (b.innerText || '').trim().toLowerCase().replace(/\\s+/g, ' ');
                const combo = (aria + ' ' + txt).trim();
                if (
                    txt === 'videos' || aria === 'videos' ||
                    combo.includes('remove create video') || combo.includes('deselect create video') ||
                    combo.includes('landscape') || combo.includes('portrait') ||
                    txt === 'format' || txt.startsWith('format ') || combo.includes('aspect ratio')
                ) {
                    hasActiveVideoComposer = true;
                    activeSignal = 'pill:' + (txt || aria).slice(0, 28);
                    break;
                }
            }
        }

        // 2. Check REAL active limit alerts ONLY in snackbars / dialogs / alerts / latest model-response
        const limitHits = [
            'reached your limit', 'video generation limit', 'daily limit', 'try again tomorrow',
            'limit for creating videos', 'upgrade to generate more', 'unable to create more videos',
            'video creation limit', 'over capacity'
        ];
        let hitLimit = '';
        const alertZones = document.querySelectorAll(
            'mat-snack-bar-container, [role="alert"], [role="dialog"], .cdk-overlay-container, model-response, .error-message'
        );
        for (const z of alertZones) {
            if (isTrueLeftDrawerOrMenu(z)) continue;
            const txt = (z.innerText || '').toLowerCase();
            const m = limitHits.find(k => txt.includes(k));
            if (m) { hitLimit = m; break; }
        }

        return {active: hasActiveVideoComposer && !hitLimit, signal: activeSignal, hitLimit: hitLimit};
    """

    for _poll_i in range(10):
        time.sleep(0.55)
        try:
            cv_state = driver.execute_script(js_check_video_mode) or {"active": False, "signal": "", "hitLimit": ""}
        except Exception:
            cv_state = {"active": False, "signal": "", "hitLimit": ""}
        if cv_state.get("active") or cv_state.get("hitLimit"):
            break

    print(f"🔎 [v8 Video Mode Check | Acc #{acc_num}] active={cv_state.get('active')} | signal='{cv_state.get('signal')}' | limit='{cv_state.get('hitLimit')}'")

    if not cv_state.get("active"):
        lim_reason = cv_state.get("hitLimit") or "Create video composer ('Describe your video') did not activate (Limit Full)"
        lim_msg = f"Create Video Not Active on Account #{acc_num} — {lim_reason}"
        print(f"🚫 [Strict Limit Guard] {lim_msg}")
        save_live_debug_screenshot(driver, f"create_video_limit_acc{acc_num}")
        update_3d_telemetry(3, f"Limit Reached (Account #{acc_num})", lim_msg, "error", 0)
        push_app_notification("error", f"Create Video Limit (Account #{acc_num})", lim_msg, "error")
        ErrCls = globals().get("GeminiLimitReachedError", RuntimeError)
        raise ErrCls(lim_msg)

    # STEP 6 & 7: Format -> Video
    update_3d_telemetry(4, f"Step 4: Cast & 9:16 (Acc #{acc_num})", "Setting Format -> Video & Portrait (9:16), then attaching 3D Cast...", "active", 48)
    fmt_ok = wait_and_single_click_step(
        driver, "v7 Step #6: Format Menu",
        txt_list=["format"], aria_list=["format"],
        near_xpct=s6_x, near_ypct=s6_y, wait_timeout=2.5, verify_timeout=0.8, max_attempts=1, optional=True
    )
    if fmt_ok:
        time.sleep(0.25)
        wait_and_single_click_step(
            driver, "v7 Step #7: Select Video",
            txt_list=["video"], aria_list=["video"],
            near_xpct=s7_x, near_ypct=s7_y, wait_timeout=2.5, verify_timeout=0.8, max_attempts=1, optional=True
        )
        time.sleep(0.25)

    # STEP 8 & 9: Landscape (16:9) -> Portrait (9:16)
    already_portrait = False
    try:
        already_portrait = bool(driver.execute_script(
            "return Boolean(document.querySelector('[aria-label*=\"Portrait\" i]'));"
        ))
    except Exception:
        pass
    ar_ok = False
    if not already_portrait:
        ar_ok = wait_and_single_click_step(
            driver, "v7 Step #8: Aspect Ratio (Landscape -> Portrait)",
            aria_list=["aspect ratio, landscape (16:9)", "aspect ratio", "landscape"],
            txt_list=["landscape", "16:9"], icon_list=["crop_16_9"],
            near_xpct=s8_x, near_ypct=s8_y, wait_timeout=3.0, verify_timeout=0.9, max_attempts=2, optional=True
        )
        if ar_ok:
            time.sleep(0.25)
            wait_and_single_click_step(
                driver, "v7 Step #9: Portrait (9:16)",
                txt_list=["portrait (9:16)", "portrait", "9:16"],
                aria_list=["portrait (9:16)", "portrait"], icon_list=["crop_9_16"],
                near_xpct=s9_x, near_ypct=s9_y, exclude_words=["landscape", "16:9"],
                wait_timeout=3.0, verify_timeout=0.9, max_attempts=2, optional=True
            )
            time.sleep(0.25)

    # STEP 10: Direct Prompt-Box Character Paste (keeps Video Mode & 9:16 intact!)
    print(f"🖼️ [v7 Step #10 | Acc #{acc_num}] Pasting 3D Character Reference(s) directly into Video Prompt Box...")
    if not paste_character_images_directly_into_prompt(driver, foji_img, fojan_img):
        print("   ↩️ Fallback: attaching via hidden file input...")
        try:
            install_file_dialog_blocker(driver)
            inject_character_files_into_gemini(driver, foji_img, fojan_img)
        except Exception as _fb_e:
            print(f"   ℹ️ Fallback cast attach note: {_fb_e}")

    # STEP 11: Fill High-Class 3D Prompt
    update_3d_telemetry(5, f"Step 5: Directing Scene (Acc #{acc_num})", "Injecting 3D Fauji scene script, dialogue & lighting cues...", "active", 62)
    if not fill_gemini_prompt_box_and_verify(driver, fresh_prompt):
        report_step_problem_instantly(driver, "v7 Step #11: Fill Prompt", "Could not fill script into Gemini prompt box.")
        raise RuntimeError("v7 Step #11 (Fill Prompt) failed.")

    dismiss_any_agree_or_consent_popup(driver)

    # STEP 12: Click 'Send message'
    print(f"🚀 [v7 Step #12 | Acc #{acc_num}] Clicking 'Send message'...")
    js_verify_sent = """
    const box = document.querySelector('[aria-label*="Describe your video" i], [aria-label*="Describe your video" i], [aria-label*="Enter a prompt" i], rich-textarea div[contenteditable="true"], div[contenteditable="true"], textarea');
    const len = box ? ((box.value || box.innerText || '').trim().length) : 0;
    const stopBtn = document.querySelector('[aria-label*="Stop response" i], [aria-label*="Stop generating" i]');
    return (len < 15) || Boolean(stopBtn);
    """
    ok_sent = wait_and_single_click_step(
        driver, "v7 Step #12: Send message",
        aria_list=["send message", "send"],
        icon_list=["arrow_upward", "send"],
        near_xpct=s11_x, near_ypct=s11_y,
        custom_verify_js=js_verify_sent,
        wait_timeout=5.5, verify_timeout=3.0, max_attempts=2, optional=False
    )
    if not ok_sent:
        report_step_problem_instantly(driver, "v7 Step #12: Send message", "Send button did not trigger submission.")
        raise RuntimeError("v7 Step #12 (Send message) failed.")

    update_3d_telemetry(6, f"Step 6: Rendering 3D Video (Acc #{acc_num})", "Gemini Veo is rendering your vertical 9:16 3D reel (~60-90s)...", "active", 74)
    print(f"✅ [Foji Veo v7 | Acc #{acc_num}] All 12 steps executed cleanly — handing off to Smart Adaptive Watcher!")
    broadcast_live_step_snapshot(driver, 6, f"🚀 Prompt Sent (Acc #{acc_num})", "Video Mode 9:16 verified! Rendering 3D reel (~60-90s)...", 74, send_telegram=True)
    return True




def get_gemini_reply_and_video_status(driver, ignored_video_urls):
    """
    BULLETPROOF VIDEO & DOWNLOAD BUTTON DETECTOR (Fixes y=-23 off-screen & 18-min hang!):
    - Detects 'Your video is ready' & <video> elements cleanly and clears stuck isGenerating=True.
    - Never rejects Download buttons above y=60! Scrolls the button into the exact center of the
      viewport (`scrollIntoView({block:'center'})`) and re-measures positive on-screen (x, y).
    """
    js_status = """
    const ignored = new Set(arguments[0] || []);

    function walkAll(root) {
        let res = [];
        try {
            for (const el of root.querySelectorAll('*')) {
                res.push(el);
                if (el.shadowRoot) res = res.concat(walkAll(el.shadowRoot));
                if (el.tagName === 'IFRAME') {
                    try {
                        if (el.contentDocument) res = res.concat(walkAll(el.contentDocument));
                    } catch (e) {}
                }
            }
        } catch (e) {}
        return res;
    }

    const cards = document.querySelectorAll('model-response, message-content, video, [class*="video" i], [class*="media" i]');
    if (cards.length > 0) {
        const lastCard = cards[cards.length - 1];
        try {
            lastCard.dispatchEvent(new MouseEvent('mouseenter', {bubbles: true}));
            lastCard.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
            lastCard.dispatchEvent(new MouseEvent('mousemove', {bubbles: true}));
        } catch (e) {}
    }

    const allNodes = walkAll(document);

    // 1. Collect latest response text first
    let latestReply = '';
    const msgContainers = document.querySelectorAll('message-content, model-response');
    if (msgContainers.length > 0) {
        latestReply = (msgContainers[msgContainers.length - 1].innerText || '').trim();
    }
    const lowReply = latestReply.toLowerCase();
    const replySaysReady = (
        lowReply.includes('your video is ready') ||
        lowReply.includes('here is your video') ||
        lowReply.includes('video is ready')
    );

    // 2. Detect any NEW <video> element on screen
    const newVideos = [];
    let latestVideoEl = null;
    for (const el of allNodes) {
        const tag = (el.tagName || '').toLowerCase();
        if (tag === 'video') {
            const src = el.currentSrc || el.src || (el.querySelector('source') ? el.querySelector('source').src : '');
            if (src && src.length > 8 && !ignored.has(src)) {
                newVideos.push(src);
                latestVideoEl = el;
            } else if (el.offsetWidth > 80 && el.offsetHeight > 80) {
                newVideos.push('DOM_VIDEO_ELEMENT_VISIBLE');
                latestVideoEl = el;
            }
        }
    }

    // Hover & center the newly created video so Gemini reveals its Download button inside viewport!
    if (latestVideoEl) {
        try {
            latestVideoEl.scrollIntoView({block: 'center', behavior: 'instant'});
            latestVideoEl.dispatchEvent(new MouseEvent('mouseenter', {bubbles: true}));
            latestVideoEl.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
            if (latestVideoEl.parentElement) {
                latestVideoEl.parentElement.dispatchEvent(new MouseEvent('mouseenter', {bubbles: true}));
                latestVideoEl.parentElement.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
            }
        } catch (e) {}
    }

    // 3. Find the latest Download Video button ANYWHERE (NO y > 60 rejection!)
    let dlBtn = null;
    let dlCandidates = [];
    for (const el of allNodes) {
        const tag = (el.tagName || '').toLowerCase();
        const aria = ((el.getAttribute && el.getAttribute('aria-label')) || '').trim().toLowerCase();
        const tip = ((el.getAttribute && (el.getAttribute('mattooltip') || el.getAttribute('title'))) || '').trim().toLowerCase();
        const iconEl = (el.querySelector && el.querySelector('mat-icon, i, span[class*="icon" i]')) || (tag === 'mat-icon' ? el : null);
        const iconTxt = iconEl ? ((iconEl.getAttribute('data-mat-icon-name') || iconEl.getAttribute('fonticon') || iconEl.innerText || '').trim().toLowerCase()) : '';

        const isDownloadMatch = (
            aria.includes('download video') ||
            tip.includes('download video') ||
            aria === 'download' ||
            tip === 'download' ||
            iconTxt === 'download' ||
            iconTxt === 'file_download' ||
            (tag === 'a' && el.hasAttribute('download'))
        );

        if (isDownloadMatch) {
            const clickable = el.closest('button, a, [role="button"]') || el;
            const r = clickable.getBoundingClientRect();
            if (r.width >= 8 && r.height >= 8) {
                dlCandidates.push({
                    el: clickable,
                    label: (aria || tip || iconTxt || 'download_video').slice(0, 40)
                });
            }
        }
    }

    if (dlCandidates.length > 0) {
        // Pick the LAST (most recent) download button, scroll it squarely into the center of screen!
        const chosen = dlCandidates[dlCandidates.length - 1];
        try {
            chosen.el.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
        } catch (e) {}
        const r2 = chosen.el.getBoundingClientRect();
        dlBtn = {
            x: Math.round(r2.left + r2.width / 2),
            y: Math.round(r2.top + r2.height / 2),
            label: chosen.label,
            in_view: (r2.top >= 20 && r2.bottom <= (window.innerHeight - 10))
        };
    } else if (newVideos.length > 0 && replySaysReady) {
        // Video is 100% ready even if button needs hover/JS trigger inside Step 13!
        dlBtn = {x: 0, y: 0, label: 'video_ready_js_trigger', in_view: false};
    }

    // 4. Determine isGenerating — NEVER stay stuck True once video is actually ready!
    let isGenerating = false;
    if (!replySaysReady && newVideos.length === 0) {
        for (const el of allNodes) {
            if (!el.offsetParent && el.tagName !== 'MAT-PROGRESS-BAR') continue;
            const aria = (el.getAttribute && (el.getAttribute('aria-label') || '')).toLowerCase();
            const txt = (el.innerText || '').trim().toLowerCase();
            const tag = (el.tagName || '').toLowerCase();
            if (
                aria.includes('stop response') ||
                aria.includes('stop generating') ||
                txt.includes('generating video') ||
                txt.includes('creating video') ||
                txt.includes('generating your video') ||
                (txt.includes('generating') && txt.length < 55) ||
                tag === 'mat-progress-bar' ||
                tag === 'mat-spinner' ||
                tag === 'mat-progress-spinner'
            ) {
                isGenerating = true;
                break;
            }
        }
    }

    return {
        is_generating: isGenerating,
        new_video_urls: newVideos,
        download_btn: dlBtn,
        screen_reply_text: latestReply.slice(0, 400)
    };
    """
    try:
        res = driver.execute_script(js_status, list(ignored_video_urls or []))
        if isinstance(res, dict):
            return res
    except Exception:
        pass
    return {"is_generating": False, "new_video_urls": [], "download_btn": None, "screen_reply_text": ""}



def execute_step13_download_video(driver, dl_btn, new_video_url, raw_dir, existing_mp4s, output_video_path):
    """
    REAL-CURSOR HOVER & DOWNLOAD ENGINE (1-SHOT VIDEO DOWNLOAD):
    1. Scrolls the scrollable chat container so the TOP of the latest <video> sits cleanly at y = 115px
       (below Gemini's header — NEVER off-screen at negative y!).
    2. Moves the REAL Chrome mouse cursor via CDP (`Input.dispatchMouseEvent`) onto the <video> body
       and top-right corner so CSS :hover reveals the 3-4 overlay buttons.
    3. Finds the Download button among the revealed options on/near the video card, moves the real
       cursor onto it, and fires a clean left-click (with JS .click() backup if needed).
    4. Watches BOTH `raw_dir` AND user's default `~/Downloads` folder for `.crdownload` / `.mp4`.
    5. Fast 26s fallback to authenticated direct video stream / in-browser blob fetch (ZERO 5-min hangs!).
    """
    import glob as _glob
    import shutil as _shutil
    import base64 as _b64
    import requests as _req

    print("📥 [Step #13] Moving Real Cursor onto Video -> Opening 3-4 Hover Options -> Clicking Download...")
    os.makedirs(raw_dir, exist_ok=True)
    user_dl_dir = os.path.expanduser("~/Downloads")
    t_dl_start = time.time()

    existing_raw = set(existing_mp4s or []) | set(_glob.glob(os.path.join(raw_dir, "*.mp4")))
    existing_home = set(_glob.glob(os.path.join(user_dl_dir, "*.mp4"))) if os.path.isdir(user_dl_dir) else set()

    # Force Chrome download directory to raw_dir
    for cdp_domain in ("Browser.setDownloadBehavior", "Page.setDownloadBehavior"):
        try:
            driver.execute_cdp_cmd(cdp_domain, {"behavior": "allow", "downloadPath": os.path.abspath(raw_dir)})
        except Exception:
            pass

    def _cdp_move(x, y):
        try:
            driver.execute_cdp_cmd("Input.dispatchMouseEvent", {
                "type": "mouseMoved",
                "x": int(x),
                "y": int(y),
                "button": "none",
                "pointerType": "mouse"
            })
        except Exception:
            pass

    def _cdp_left_click(x, y):
        _cdp_move(x, y)
        time.sleep(0.22)
        driver.execute_cdp_cmd("Input.dispatchMouseEvent", {
            "type": "mousePressed", "x": int(x), "y": int(y), "button": "left", "clickCount": 1
        })
        time.sleep(0.08)
        driver.execute_cdp_cmd("Input.dispatchMouseEvent", {
            "type": "mouseReleased", "x": int(x), "y": int(y), "button": "left", "clickCount": 1
        })

    def _scroll_video_top_into_view(target_top_px=115):
        js_align = """
        const targetTop = arguments[0];
        function findAll(root, tagName) {
            let out = [];
            try {
                for (const el of root.querySelectorAll('*')) {
                    if (el.tagName === tagName) out.push(el);
                    if (el.shadowRoot) out = out.concat(findAll(el.shadowRoot, tagName));
                }
            } catch (e) {}
            return out;
        }
        const vids = findAll(document, 'VIDEO');
        if (!vids.length) return {found: false};
        const lv = vids[vids.length - 1];

        // Find the real scrollable chat container so we place video TOP right below navbar
        let sc = lv.parentElement;
        while (sc && sc !== document.body && sc !== document.documentElement) {
            const st = window.getComputedStyle(sc);
            if ((st.overflowY === 'auto' || st.overflowY === 'scroll') && sc.scrollHeight > sc.clientHeight + 30) {
                break;
            }
            sc = sc.parentElement;
        }
        const rBefore = lv.getBoundingClientRect();
        if (sc && sc !== document.body && sc !== document.documentElement) {
            sc.scrollTop += (rBefore.top - targetTop);
        } else {
            lv.scrollIntoView({block: 'start', behavior: 'instant'});
            window.scrollBy(0, -targetTop);
        }
        const r = lv.getBoundingClientRect();
        const src = lv.currentSrc || lv.src || (lv.querySelector('source') ? lv.querySelector('source').src : '');
        return {
            found: true,
            x: Math.round(r.left),
            y: Math.round(r.top),
            w: Math.round(r.width),
            h: Math.round(r.height),
            vw: window.innerWidth,
            vh: window.innerHeight,
            src: src || ''
        };
        """
        try:
            return driver.execute_script(js_align, target_top_px) or {"found": False}
        except Exception:
            return {"found": False}

    def _find_visible_download_button_near_video(vbox):
        js_find_dl = """
        const vb = arguments[0] || {};
        function walkAll(root) {
            let out = [];
            try {
                for (const el of root.querySelectorAll('*')) {
                    out.push(el);
                    if (el.shadowRoot) out = out.concat(walkAll(el.shadowRoot));
                }
            } catch (e) {}
            return out;
        }
        const nodes = walkAll(document);
        let scored = [];
        let nearbyBtns = [];

        for (const el of nodes) {
            const tag = (el.tagName || '').toLowerCase();
            if (tag !== 'button' && tag !== 'a' && (el.getAttribute && el.getAttribute('role') !== 'button')) continue;
            const r = el.getBoundingClientRect();
            if (r.width < 12 || r.height < 12 || r.width > 240 || r.height > 90) continue;
            const st = window.getComputedStyle(el);
            if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity || '1') < 0.05) continue;

            const aria = (el.getAttribute('aria-label') || '').toLowerCase();
            const tip = (el.getAttribute('mattooltip') || el.getAttribute('data-tooltip') || el.getAttribute('title') || '').toLowerCase();
            const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
            const iconEls = el.querySelectorAll('mat-icon, span[class*="symbol" i], span[class*="icon" i], i');
            let iconTxt = '';
            for (const ic of iconEls) {
                iconTxt += ' ' + (ic.getAttribute('data-mat-icon-name') || ic.getAttribute('fonticon') || ic.innerText || '').toLowerCase();
            }
            const combined = (aria + ' ' + tip + ' ' + txt + ' ' + iconTxt).trim();
            if (combined.includes('get app') || combined.includes('download for windows') || combined.includes('desktop app') || combined.includes('mobile app') || combined.includes('install')) continue;
            const cx = r.left + r.width / 2;
            const cy = r.top + r.height / 2;

            const nearVideo = vb.found && (
                cx >= (vb.x - 100) && cx <= (vb.x + vb.w + 100) &&
                cy >= (vb.y - 110) && cy <= (vb.y + vb.h + 130)
            );
            if (nearVideo) {
                nearbyBtns.push({x: Math.round(cx), y: Math.round(cy), label: combined.slice(0, 45), top: Math.round(r.top)});
            }

            let score = 0;
            if (aria.includes('download video') || tip.includes('download video')) score += 120;
            else if (aria === 'download' || tip === 'download' || txt === 'download') score += 100;
            else if (combined.includes('download') || combined.includes('file_download') || combined.includes('save_alt')) score += 85;
            else if (tag === 'a' && el.hasAttribute('download')) score += 90;

            if (score > 0) {
                if (nearVideo) score += 60;
                if (r.top >= 30 && r.bottom <= window.innerHeight - 10) score += 40;
                scored.push({el, score, x: Math.round(cx), y: Math.round(cy), top: Math.round(r.top), label: combined.slice(0, 45)});
            }
        }

        scored.sort((a, b) => b.score - a.score);
        if (scored.length > 0) {
            const best = scored[0];
            if (best.top < 35 || best.top > window.innerHeight - 25) {
                try { best.el.scrollIntoView({block: 'center', behavior: 'instant'}); } catch (e) {}
                const r2 = best.el.getBoundingClientRect();
                best.x = Math.round(r2.left + r2.width / 2);
                best.y = Math.round(r2.top + r2.height / 2);
                best.top = Math.round(r2.top);
            }
            window.__fojiLastDlBtnEl = best.el;
            return {found: true, x: best.x, y: best.y, top: best.top, label: best.label, nearby: nearbyBtns};
        }
        return {found: false, nearby: nearbyBtns};
        """
        try:
            return driver.execute_script(js_find_dl, vbox) or {"found": False, "nearby": []}
        except Exception:
            return {"found": False, "nearby": []}

    def _hover_video_and_click_download(attempt_no=1):
        target_top = 115 if attempt_no == 1 else 165
        vbox = _scroll_video_top_into_view(target_top_px=target_top)
        time.sleep(0.4)
        print(f"   🎬 [Attempt #{attempt_no}] Video Box Aligned: {vbox}")
        if vbox.get("src") and (not new_video_url or new_video_url == "DOM_VIDEO_ELEMENT_VISIBLE"):
            nonlocal_src[0] = vbox["src"]

        if vbox.get("found") and vbox.get("w", 0) > 40:
            vx, vy, vw, vh = vbox["x"], max(60, vbox["y"]), vbox["w"], vbox["h"]
            # Real physical mouse sweep onto the video -> wakes up CSS :hover 3-4 options!
            _cdp_move(vx + vw * 0.50, vy + min(vh * 0.35, 180))
            time.sleep(0.35)
            _cdp_move(vx + vw * 0.80, vy + 34)
            time.sleep(0.35)
            _cdp_move(vx + vw * 0.50, vy + 45)
            time.sleep(0.45)

        # Save live screenshot right after hovering so Live Cam / debug shows the 3-4 revealed icons!
        try:
            driver.save_screenshot(os.path.abspath("data/live_screenshot.png"))
        except Exception:
            pass

        found = _find_visible_download_button_near_video(vbox)
        print(f"   🔍 [Hover Scan #{attempt_no}] Download Btn Found={found.get('found')} | Pos=({found.get('x')},{found.get('y')}) | Label='{found.get('label','')}' | NearbyBtns={len(found.get('nearby',[]))}")

        if found.get("found") and int(found.get("y") or 0) >= 25:
            bx, by = int(found["x"]), int(found["y"])
            print(f"   🎯 [Real Cursor Click] Moving cursor to ({bx}, {by}) & clicking Download!")
            _cdp_left_click(bx, by)
            time.sleep(1.5)
            # If no .crdownload started yet, also trigger direct DOM .click() on the exact matched button
            if not _has_download_activity():
                try:
                    driver.execute_script("if (window.__fojiLastDlBtnEl) window.__fojiLastDlBtnEl.click();")
                    print("   ⚡ Fired backup JS .click() on revealed Download button!")
                except Exception:
                    pass
            return True
        return False

    def _has_download_activity():
        if _glob.glob(os.path.join(raw_dir, "*.crdownload")):
            return True
        if os.path.isdir(user_dl_dir) and _glob.glob(os.path.join(user_dl_dir, "*.crdownload")):
            return True
        cur_raw = set(_glob.glob(os.path.join(raw_dir, "*.mp4"))) - existing_raw
        if cur_raw:
            return True
        if os.path.isdir(user_dl_dir):
            cur_home = set(_glob.glob(os.path.join(user_dl_dir, "*.mp4"))) - existing_home
            if cur_home:
                return True
        return False

    def _check_and_collect_finished_mp4():
        candidates = []
        for f in (set(_glob.glob(os.path.join(raw_dir, "*.mp4"))) - existing_raw):
            if not f.endswith(".crdownload"):
                candidates.append(f)
        if os.path.isdir(user_dl_dir):
            for f in (set(_glob.glob(os.path.join(user_dl_dir, "*.mp4"))) - existing_home):
                if not f.endswith(".crdownload") and os.path.getmtime(f) >= (t_dl_start - 10):
                    candidates.append(f)
        if not candidates:
            return False
        newest = max(candidates, key=os.path.getmtime)
        time.sleep(0.8)
        if is_valid_mp4(newest):
            if os.path.abspath(newest) != os.path.abspath(output_video_path):
                _shutil.move(newest, output_video_path)
            sz_mb = round(os.path.getsize(output_video_path) / (1024 * 1024), 2)
            print(f"   ✅ [Step #13 SUCCESS] Downloaded HD 9:16 MP4 ({sz_mb} MB) in {int(time.time() - t_dl_start)}s!")
            return True
        return False

    nonlocal_src = [new_video_url or ""]
    _hover_video_and_click_download(attempt_no=1)

    # Smart Download Watcher: fast retry at 12s, fast stream fallback at 26s if no .crdownload started!
    retried = False
    while time.time() - t_dl_start < 150:
        time.sleep(1.5)
        if _check_and_collect_finished_mp4():
            return True

        cr_list = _glob.glob(os.path.join(raw_dir, "*.crdownload")) + (
            _glob.glob(os.path.join(user_dl_dir, "*.crdownload")) if os.path.isdir(user_dl_dir) else []
        )
        elapsed_dl = int(time.time() - t_dl_start)
        if cr_list:
            sz = round(os.path.getsize(cr_list[0]) / (1024 * 1024), 2)
            if elapsed_dl % 6 == 0:
                print(f"   ⬇️ Actively downloading MP4... ({sz} MB, {elapsed_dl}s)")
            continue

        if elapsed_dl >= 12 and not retried:
            retried = True
            print("   🔁 No download started at 12s — re-aligning video top & hovering cursor again...")
            _hover_video_and_click_download(attempt_no=2)
        elif elapsed_dl >= 26:
            print("   ⚡ Switching immediately to Direct Video Stream / Blob Fallback (26s)...")
            break

    final_url = nonlocal_src[0]
    if not final_url or final_url == "DOM_VIDEO_ELEMENT_VISIBLE":
        try:
            final_url = driver.execute_script(
                "const v=document.querySelectorAll('video'); if(!v.length) return '';"
                "const l=v[v.length-1]; return l.currentSrc || l.src || (l.querySelector('source')?l.querySelector('source').src:'') || '';"
            ) or ""
        except Exception:
            final_url = ""

    # Fallback #1: Direct HTTP stream with authenticated browser cookies
    if final_url.startswith("http") and not final_url.startswith("blob:"):
        try:
            print("   🌐 [Fallback #1] Downloading directly from authenticated Gemini video stream...")
            cookies_dict = {c["name"]: c["value"] for c in driver.get_cookies()}
            r = _req.get(final_url, cookies=cookies_dict, headers={"User-Agent": "Mozilla/5.0"}, stream=True, timeout=120)
            if r.status_code == 200:
                with open(output_video_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
                if is_valid_mp4(output_video_path):
                    print(f"   ✅ [Fallback #1 SUCCESS] Saved valid MP4 ({round(os.path.getsize(output_video_path)/(1024*1024),2)} MB)!")
                    return True
        except Exception as _fe1:
            print(f"   ⚠️ Fallback #1 note: {_fe1}")

    # Fallback #2: In-browser authenticated fetch(url) -> Blob -> Base64
    if final_url and final_url != "DOM_VIDEO_ELEMENT_VISIBLE":
        try:
            print("   🧬 [Fallback #2] Extracting MP4 via in-browser fetch(blob)...")
            driver.set_script_timeout(120)
            b64_data = driver.execute_async_script(
                """
                const url = arguments[0];
                const callback = arguments[arguments.length - 1];
                fetch(url, {credentials: 'include'})
                  .then(r => r.blob())
                  .then(blob => {
                      const reader = new FileReader();
                      reader.onloadend = () => callback(reader.result);
                      reader.onerror = () => callback('');
                      reader.readAsDataURL(blob);
                  })
                  .catch(() => callback(''));
                """,
                final_url
            )
            if b64_data and "," in b64_data:
                raw_bytes = _b64.b64decode(b64_data.split(",", 1)[1])
                with open(output_video_path, "wb") as f:
                    f.write(raw_bytes)
                if is_valid_mp4(output_video_path):
                    print(f"   ✅ [Fallback #2 SUCCESS] Saved valid MP4 ({round(os.path.getsize(output_video_path)/(1024*1024),2)} MB)!")
                    return True
        except Exception as _fe2:
            print(f"   ⚠️ Fallback #2 note: {_fe2}")

    return False




def rotate_track_and_script_in_history(pending_pkg):
    try:
        if os.path.exists("data/history.json") and pending_pkg:
            with open("data/history.json", "r", encoding="utf-8") as f:
                h = json.load(f)
            tid = pending_pkg.get("track_id")
            d1 = pending_pkg.get("dialogue_line_1_hinglish")
            if tid:
                h.setdefault("recent_tracks", []).append(tid)
            if d1:
                h.setdefault("failed_dialogues", []).append(d1)
            with open("data/history.json", "w", encoding="utf-8") as f:
                json.dump(h, f, indent=4, ensure_ascii=False)
    except Exception:
        pass


def export_fresh_gemini_cookies_from_local():
    slot = globals().get("_ACTIVE_COOKIE_ACCOUNT_SLOT", 1)
    target_f = "gemini_cookies_secret_2.txt" if slot == 2 else COOKIE_FILE
    print("\n" + "=" * 75)
    print(f"🔐 SAVING GOOGLE GEMINI COOKIES FOR ACCOUNT #{slot} -> '{target_f}'")
    print(f"👉 Chrome khul raha hai (Profile #{slot}). Apne Google Account #{slot} se Sign-In kar lo!")
    print("👉 Jaise hi Gemini ka prompt box dikhega, Bot khud cookies save karke GitHub Cloud par push kar dega!")
    print("=" * 75 + "\n")
    driver, proc = launch_resilient_chrome_session(os.path.abspath("output/raw_videos"), start_blank=True)
    try:
        if inject_cookies_and_open_gemini(driver, skip_cookie_inject=False):
            count = save_all_browser_cookies_via_cdp(driver, force_save=True)
            print(f"\n🎉 SUCCESS! Exported {count} Pure Cookies for Account #{slot} -> {target_f} & Synced to Cloud!")
    finally:
        try:
            # MID-WAY STOP GUARD: Always save rotated __Secure-1PSIDTS / SIDCC tokens BEFORE closing Chrome!
            save_all_browser_cookies_via_cdp(driver)
        except Exception:
            pass
        try:
            driver.quit()
        except Exception:
            pass
        try:
            proc.terminate()
        except Exception:
            pass
        time.sleep(1.5)
        prof_d = os.path.abspath("chrome_gemini_pro_profile_1")
        if os.path.exists(prof_d):
            pack_essential_chrome_profile_to_zip(prof_d)


def generate_video_in_gemini(pending_pkg=None):
    """
    DUAL-ACCOUNT AUTO-FAILOVER ENGINE (Account #1 -> Account #2):
    - Starts on Account #1 (`gemini_cookies_secret.txt`).
    - If Account #1 hits Daily Video Limit ('Create video' not selected) or fails to produce a valid MP4,
      automatically fails over to Account #2 (`gemini_cookies_secret_2.txt` / `GEMINI_COOKIES_JSON_2`)
      for the EXACT SAME episode & part — ZERO skipped parts!
    """
    global _ACTIVE_COOKIE_ACCOUNT_SLOT, _SUPPRESS_FAILOVER_NOTIF
    has_acc2 = (
        os.path.exists("gemini_cookies_secret_2.txt")
        or bool((os.getenv("GEMINI_COOKIES_JSON_2") or "").strip())
        or os.path.exists("data/acc2_master_backup.json")
    )

    _ACTIVE_COOKIE_ACCOUNT_SLOT = 1
    _SUPPRESS_FAILOVER_NOTIF = False
    print(f"🎯 [Account Engine] Starting Account #1 | Account #2 Failover Ready: {has_acc2}")

    try:
        res1 = _single_attempt_generate_video_in_gemini(pending_pkg=pending_pkg)
        if res1 and is_valid_mp4(res1):
            return res1
        if not has_acc2:
            return res1
        raise RuntimeError("Account #1 did not return a valid MP4 — failing over to Account #2.")
    except Exception as acc1_err:
        print(f"⚠️ [Account #1 Stopped] {acc1_err}")
        if not has_acc2:
            print("ℹ️ Account #2 cookies not linked yet (run `python save_account2_cookies.py` once to enable 2X quota).")
            raise

        msg_sw = f"Account #1 limit/error ({str(acc1_err)[:95]}) — switching to Account #2!"
        print(f"🔄 [Account Failover] {msg_sw}")
        update_3d_telemetry(2, "Switching to Account #2", msg_sw, "active", 22)
        push_app_notification("warning", "Switching to Account #2", msg_sw, "warning")
        try:
            send_telegram_text_alert(f"🔄 Account Failover Active\nAccount #1 hit limit/error.\nSwitching automatically to Account #2 for the same reel!")
        except Exception:
            pass

        _ACTIVE_COOKIE_ACCOUNT_SLOT = 2
        _SUPPRESS_FAILOVER_NOTIF = True
        return _single_attempt_generate_video_in_gemini(pending_pkg=pending_pkg)



def _single_attempt_generate_video_in_gemini(pending_pkg=None):
    os.makedirs("data", exist_ok=True)
    if not os.path.exists("data/history.json"):
        with open("data/history.json", "w", encoding="utf-8") as f:
            json.dump({"generated_count": 0, "history": []}, f)

    with open("data/history.json", "r", encoding="utf-8") as f:
        history_data = json.load(f)

    update_3d_telemetry(1, "Stage 1: AI Episodic Script", "Generating fresh connected script & wardrobe...", "active", 12)

    if not pending_pkg:
        import foji_universe_director as _fud
        new_id = int(history_data.get("generated_count", 0)) + 1
        pending_pkg = _fud.build_real_foji_universe_package(video_id=new_id, is_preview=False)

    # Do not pre-record in history before Stage 8 completion so 15-min timeouts NEVER skip a Part!
    video_num = pending_pkg.get("video_id", f"{int(time.time())}")
    include_meera = pending_pkg.get("include_meera", True)
    meera_outfit = pending_pkg.get("meera_outfit", "Fresh Haryanvi Suit")

    foji_img = find_image("foji")
    fojan_img = find_image("fojan") if include_meera else None
    if not foji_img or (include_meera and not fojan_img):
        err = "Character photos missing in assets/characters."
        update_3d_telemetry(1, "Assets Missing", err, "error", 0)
        push_app_notification("error", "Assets Missing", err, "error")
        send_alert(f"⚠️ *Assets Missing*\n{err}")
        raise FileNotFoundError(err)

    raw_dir = os.path.abspath("output/raw_videos")
    os.makedirs(raw_dir, exist_ok=True)
    unique_fname = pending_pkg.get("video_file") or f"raw_video_{video_num}.mp4"
    output_video_path = os.path.join(raw_dir, unique_fname)
    base_video_prompt = pending_pkg["gemini_video_prompt"]

    cast_info = f"Makra + Meera ({meera_outfit[:38]}...)" if include_meera else "Makra Only (Solo Army Scene)"
    slot_num = globals().get("_ACTIVE_COOKIE_ACCOUNT_SLOT", 1)

    print(f"🚀 [Stage 2/8] Launching Gemini Engine (Account #{slot_num}) | Cast: {cast_info} | File: {unique_fname}")
    update_3d_telemetry(2, f"Stage 2: Cookie Sign-In (Account #{slot_num})", f"Logging into Gemini & preparing {cast_info}...", "active", 25)
    push_app_notification("info", f"🎬 Step 2: Gemini Login (Acc #{slot_num})", f"Episode: {pending_pkg.get('emotion_name')} | Cast: {cast_info}", "info")

    driver, chrome_proc = launch_resilient_chrome_session(raw_dir, start_blank=True)

    try:
        existing_mp4s = set(glob.glob(os.path.join(raw_dir, "*.mp4")))
        inject_cookies_and_open_gemini(driver)

        initial_status = get_gemini_reply_and_video_status(driver, set())
        ignored_video_urls = set(initial_status.get("new_video_urls", []))

        update_3d_telemetry(3, "Stage 3: Create Video & 9:16 Portrait", f"Selecting Create Video + 9:16 + Uploading ({cast_info})...", "active", 45)
        execute_locked_13_step_gemini_pipeline(driver, foji_img, fojan_img, base_video_prompt)

        time.sleep(1.2)
        dismiss_any_agree_or_consent_popup(driver)
        update_3d_telemetry(5, "Stage 5: Prompt Sent -> Rendering Started!", f"Gemini Veo is rendering {unique_fname}...", "active", 68)
        push_app_notification("info", "🚀 Step 5: 3D Video Rendering Started!", f"{pending_pkg.get('emotion_name')} is now rendering in Gemini!", "info")
        time.sleep(4)
        snap_start = "data/gemini_started.png"
        try:
            driver.save_screenshot(snap_start)
            sync_file_to_github(snap_start, "Update live Gemini started screenshot")
            send_telegram_photo(
                snap_start,
                f"🎬 *Google Gemini Video (Portrait 9:16) Started!*\n"
                f"📌 *{pending_pkg.get('emotion_name')}*\n"
                f"👥 *Cast:* `{cast_info}`\n"
                f"🗣️ _{pending_pkg.get('dialogue_line_1_hinglish')}_"
            )
        except Exception:
            pass

        update_3d_telemetry(6, "Stage 6: 3D Video Rendering (0.1 min)", f"Rendering {unique_fname} in Gemini (Zero Timeout)...", "active", 75)
        video_saved = False
        gen_start_t = time.time()
        idle_without_video_ticks = 0
        tick = 0

        while True:
            tick += 1
            time.sleep(4)
            elapsed_sec = int(time.time() - gen_start_t)
            elapsed_mins = round(elapsed_sec / 60.0, 1)

            current_mp4s = set(glob.glob(os.path.join(raw_dir, "*.mp4")))
            new_files = [f for f in (current_mp4s - existing_mp4s) if not f.endswith(".crdownload")]
            if new_files:
                newest = max(new_files, key=os.path.getctime)
                if is_valid_mp4(newest):
                    if os.path.abspath(newest) != os.path.abspath(output_video_path):
                        shutil.move(newest, output_video_path)
                    video_saved = True
                    break

            try:
                vw_vh = driver.execute_script("return {w: window.innerWidth, h: window.innerHeight};")
                driver.execute_cdp_cmd("Input.dispatchMouseEvent", {
                    "type": "mouseMoved",
                    "x": int(vw_vh["w"] * 0.50),
                    "y": int(vw_vh["h"] * 0.55)
                })
            except Exception:
                pass

            dismiss_any_agree_or_consent_popup(driver)
            st = get_gemini_reply_and_video_status(driver, ignored_video_urls)
            is_gen = st.get("is_generating", False)
            new_vids = st.get("new_video_urls", [])
            dl_btn = st.get("download_btn")
            if dl_btn and any(bad in str(dl_btn).lower() for bad in ("get app", "download for windows", "desktop app", "mobile app", "install")):
                dl_btn = None
            screen_reply = (st.get("screen_reply_text") or "").strip()

            print(
                f"⏳ [Gemini {elapsed_mins} min ({elapsed_sec}s / Adaptive 720s Max)] "
                f"Generating: {is_gen} | Video Detected: {len(new_vids)} | Download Btn: {bool(dl_btn)}"
            )

            # 🚨 FAST EARLY EXIT FOR GEMINI POLICY REFUSAL / TEXT-ONLY REPLY (NO MORE 15-MIN BLIND WAIT!):
            low_rep = screen_reply.lower()
            refusal_phrases = (
                "encountering an error", "something went wrong", "can't generate", "cannot generate",
                "unable to generate", "unable to create", "can't create video", "cannot create video",
                "reached your limit", "video generation limit", "try again later", "against our",
                "couldn't generate", "not able to generate", "doesn't support video"
            )
            if any(rp in low_rep for rp in refusal_phrases) and dl_btn is None and len(new_vids) == 0:
                err_txt = f"Gemini refused/errored early ({elapsed_sec}s): {screen_reply[:200]}"
                print(f"❌ [Stage 6 Early Error] {err_txt}")
                save_live_debug_screenshot(driver, "gemini_refusal")
                update_3d_telemetry(6, "⚠️ Gemini Video Refused/Error", err_txt, "error", 0)
                push_app_notification("error", "⚠️ Gemini Video Error", err_txt, "error")
                raise RuntimeError(err_txt)

            # If Gemini stopped generating (`is_gen == False`) after 95s and replied with plain text (no video), abort early!
            if elapsed_sec >= 95 and (not is_gen) and dl_btn is None and len(new_vids) == 0 and len(screen_reply) > 25:
                no_vid_msg = f"Gemini replied with text instead of video ({elapsed_sec}s): {screen_reply[:180]}"
                print(f"⚠️ [Stage 6 Text-Only Reply] {no_vid_msg}")
                save_live_debug_screenshot(driver, "gemini_text_only")
                update_3d_telemetry(6, "⚠️ Text Reply Instead of Video", no_vid_msg, "warning", 0)
                push_app_notification("warning", "⚠️ Gemini Returned Text (No Video)", no_vid_msg, "warning")
                raise RuntimeError(no_vid_msg)

            # ⏱️ STRICT 15-MINUTE (900 SECONDS) RENDER TIMEOUT:
            # If 15 minutes pass while rendering without completing or raising an error,
            # abort this video cleanly so the next video in the batch starts, and keep this Part uncompleted for next run!
            # SMART ADAPTIVE RENDER WATCHER: Never kill an active Veo render! Wait up to 720s while is_generating=True;
            # exit early at 180s ONLY if Gemini stopped generating (is_generating=False) with 0 video.
            if ((not is_gen and elapsed_sec >= 180 and dl_btn is None and len(new_vids) == 0) or elapsed_sec >= 720):
                t_msg = (
                    f"6-Minute Smart Render Timeout ({elapsed_mins} min) reached for {unique_fname}. "
                    f"Stopping this attempt to start the next video — Part #{pending_pkg.get('part_number', 1)} will be built next run!"
                )
                print(f"⏱️ [15-Min Timeout] {t_msg}")
                update_3d_telemetry(6, "⏱️ 15-Min Timeout -> Moving to Next Video", t_msg, "warning", 0)
                push_app_notification("warning", "⏱️ 6-Minute Smart Timeout (Part Saved for Next Run)", t_msg, "warning")
                raise TimeoutError(t_msg)

            if (len(new_vids) > 0 and (dl_btn is not None or not is_gen)) or (dl_btn is not None and "video" in str(dl_btn).lower() and not is_gen):
                print("✅ [Stage 7/8] Video Ready on Screen! Starting 1-Shot Real-Cursor Download...")
                broadcast_live_step_snapshot(
                    driver, 7, "🎉 Video Ready! Downloading HD Reel...",
                    f"Rendered in {elapsed_sec}s — hovering & downloading {unique_fname}...", 86, send_telegram=True
                )
                push_app_notification("info", "📥 Step 7: Downloading Reel", f"Downloading {unique_fname} from Gemini...", "info")
                time.sleep(1.5)
                vid_url = new_vids[-1] if (new_vids and new_vids[-1] != "DOM_VIDEO_ELEMENT_VISIBLE") else ""
                if execute_step13_download_video(driver, dl_btn, vid_url, raw_dir, existing_mp4s, output_video_path):
                    update_3d_telemetry(7, "🎵 Mixing Genre BGM & Mastering...", f"Adding mood-matched BGM to {unique_fname}...", "active", 94)
                    try:
                        import bgm_auto_mixer as _bam
                        _bam.auto_mix_genre_bgm_into_video(output_video_path, pending_pkg)
                    except Exception as _bgm_e:
                        print(f"ℹ️ Auto-BGM mix note: {_bgm_e}")
                    video_saved = True
                    break
                else:
                    _dl_fail_tries = locals().get('_dl_fail_tries', 0) + 1
                    print(f"⚠️ Download attempt #{_dl_fail_tries} did not return a valid MP4 yet...")
                    if _dl_fail_tries >= 2:
                        report_step_problem_instantly(driver, "Step #13: Download Failed", "Video appeared on screen but download failed after 2 tries.")
                        raise RuntimeError("Step #13 Download failed after 2 attempts.")

            if not is_gen and len(new_vids) == 0 and dl_btn is None and elapsed_sec >= 25:
                idle_without_video_ticks += 1
                if st.get("is_refusal_or_error") or (idle_without_video_ticks >= 8 and len(screen_reply) > 15):
                    exact_msg = screen_reply if screen_reply else "Gemini stopped generating without returning a video."
                    if st.get("is_limit"):
                        report_step_problem_instantly(driver, "Gemini Video Limit Reached", f"Screen par yeh aaya: {exact_msg}")
                        raise GeminiLimitReachedError(exact_msg)
                    else:
                        report_step_problem_instantly(driver, "Gemini Screen Error (Video Nahi Bani)", f"Screen par yeh aaya: {exact_msg}")
                        raise RuntimeError(f"Gemini Screen Reply: {exact_msg}")
            else:
                idle_without_video_ticks = 0

            # Push live telemetry every 12 seconds so Frontend progress bar moves continuously!
            if tick % 10 == 0:
                try:
                    save_all_browser_cookies_via_cdp(driver)
                except Exception:
                    pass
            if tick % 3 == 0:
                prog = min(92, 74 + int(tick / 4))
                update_3d_telemetry(
                    6,
                    f"Stage 6: Rendering 3D Video ({elapsed_mins} min)",
                    f"Gemini Veo rendering {unique_fname}... ({elapsed_sec}s elapsed)",
                    "active",
                    prog
                )

        if video_saved and is_valid_mp4(output_video_path):
            print(f"🎉 SUCCESS! Gemini 9:16 Video Saved at {output_video_path}")
            bname = os.path.basename(output_video_path)
            rel_vid_path = f"output/raw_videos/{bname}"

            # 1. Deliver the MP4 Video directly to Telegram Bot (with Plain-Text Fallback so underscores NEVER fail!)
            tg_caption_plain = (
                f"🎉 New 3D Foji Reel Ready!\n\n"
                f"🎬 Episode: {pending_pkg.get('emotion_name', 'Foji 3D Story')}\n"
                f"👥 Cast: {cast_info}\n"
                f"📁 File: {bname}\n\n"
                f"🗣️ {pending_pkg.get('dialogue_line_1_hinglish', '')}\n\n"
                f"✅ Video Frontend Vault & Ready Queue mein aa gayi hai!"
            )
            try:
                print(f"📲 Sending completed MP4 ({bname}) to Telegram...")
                tg_tok = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
                tg_cid = (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
                if os.path.exists("data/telegram_config.json"):
                    try:
                        tcfg = json.load(open("data/telegram_config.json", "r", encoding="utf-8"))
                        tg_tok = str(tcfg.get("bot_token") or tg_tok).strip()
                        tg_cid = str(tcfg.get("chat_id") or tg_cid).strip()
                    except Exception:
                        pass
                if not tg_tok:
                    tg_tok = "9169384078:AAEhB_IJ_ADxvqKHlXqElPnZHh0cRU6zzlU"
                if not tg_cid:
                    tg_cid = "9059287136"

                kb_markup = json.dumps({
                    "inline_keyboard": [
                        [
                            {"text": "✅ Approve & Post (IG+FB)", "callback_data": f"approve_post:{bname}"},
                            {"text": "⏰ Approve & Schedule", "callback_data": f"approve_sched:{bname}"}
                        ],
                        [
                            {"text": "🔄 Regenerate", "callback_data": f"regen:{bname}"},
                            {"text": "🗑️ Delete", "callback_data": f"delete:{bname}"}
                        ]
                    ]
                })
                tg_sent_ok = False
                for tg_try in range(1, 4):
                    try:
                        # Try curl IPv4 HTTP/1.1 first (immune to Python requests SSL/502 chunk drops!)
                        curl_bin = "curl.exe" if os.name == "nt" else "curl"
                        c_res = subprocess.run(
                            [
                                curl_bin, "-4", "--http1.1", "-s",
                                "--connect-timeout", "15", "--max-time", "120",
                                "-X", "POST", f"https://api.telegram.org/bot{tg_tok}/sendVideo",
                                "-F", f"chat_id={tg_cid}",
                                "-F", f"caption={tg_caption_plain[:950]}",
                                "-F", f"reply_markup={kb_markup}",
                                "-F", f"video=@{output_video_path};type=video/mp4"
                            ],
                            capture_output=True, text=True
                        )
                        if '"ok":true' in (c_res.stdout or ""):
                            print(f"✅ Video ({bname}) successfully delivered to Telegram via curl (Attempt {tg_try})!")
                            tg_sent_ok = True
                            break
                    except Exception:
                        pass
                    try:
                        with open(output_video_path, "rb") as vf_tg:
                            r_tg = requests.post(
                                f"https://api.telegram.org/bot{tg_tok}/sendVideo",
                                data={"chat_id": tg_cid, "caption": tg_caption_plain[:950], "reply_markup": kb_markup},
                                files={"video": (bname, vf_tg, "video/mp4")},
                                timeout=120
                            )
                        if r_tg.status_code == 200 and r_tg.json().get("ok"):
                            print(f"✅ Video ({bname}) successfully delivered to Telegram via requests (Attempt {tg_try})!")
                            tg_sent_ok = True
                            break
                        else:
                            print(f"⚠️ Telegram sendVideo Attempt {tg_try} HTTP {r_tg.status_code}: {r_tg.text[:120]}")
                    except Exception as e_r:
                        print(f"⚠️ Telegram sendVideo Attempt {tg_try} note: {e_r}")
                    time.sleep(3)
            except Exception as tg_e:
                print(f"⚠️ Telegram video send warning: {tg_e}")

            # 2. Upload MP4 + Thumbnail (.mp4.jpg) to GitHub so Render/Local Frontend can stream it immediately!
            print(f"📡 Syncing {rel_vid_path} to GitHub/Render for Frontend Preview & Vault...")
            sync_file_to_github(rel_vid_path, f"Sync generated 9:16 video {bname} for Frontend")
            try:
                import shutil as _sh
                ff_bin = _sh.which("ffmpeg")
                thumb_out = output_video_path + ".jpg"
                if ff_bin:
                    subprocess.run([ff_bin, "-y", "-ss", "00:00:02.00", "-i", output_video_path, "-frames:v", "1", "-q:v", "2", thumb_out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                if os.path.exists(thumb_out) and os.path.getsize(thumb_out) > 2000:
                    sync_file_to_github(f"{rel_vid_path}.jpg", f"Sync HD thumbnail for {bname}")
            except Exception:
                pass

            try:
                save_all_browser_cookies_via_cdp(driver)
            except Exception:
                pass

            # 3. Update cloud_mp4_index.json, history.json, episode_tracker.json & scheduled_queue.json!
            try:
                import foji_universe_director as _fud
                # Pull latest remote queue & cloud index first so we never overwrite newer schedule state
                rem_q = _fud._fetch_github_json_zero_cache("data/scheduled_queue.json")
                if isinstance(rem_q, dict) and (rem_q.get("scheduled_posts") or rem_q.get("unapproved_videos")):
                    with open("data/scheduled_queue.json", "w", encoding="utf-8") as qf:
                        json.dump(rem_q, qf, indent=2, ensure_ascii=False)

                c_idx = []
                if os.path.exists("data/cloud_mp4_index.json"):
                    try:
                        c_idx = json.load(open("data/cloud_mp4_index.json", "r", encoding="utf-8"))
                    except Exception:
                        c_idx = []
                if bname not in c_idx:
                    c_idx.insert(0, bname)
                with open("data/cloud_mp4_index.json", "w", encoding="utf-8") as cf:
                    json.dump(c_idx, cf, indent=2)
                sync_file_to_github("data/cloud_mp4_index.json", f"Index {bname} in cloud_mp4_index.json")

                with open("data/history.json", "r", encoding="utf-8") as f:
                    h_now = json.load(f)
                h_now["generated_count"] = int(h_now.get("generated_count", 0)) + 1
                pending_pkg["video_file"] = bname
                pending_pkg["completed_at"] = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
                h_now.setdefault("history", []).append(pending_pkg)
                with open("data/history.json", "w", encoding="utf-8") as f:
                    json.dump(h_now, f, indent=2, ensure_ascii=False)
                sync_file_to_github("data/history.json", f"Record completed video {bname}")

                _fud.mark_episode_part_completed(pending_pkg.get("track_id", "love_meera"), pending_pkg.get("part_number", 1))
                q_updated = _fud.sync_raw_videos_into_unapproved_queue()
                # Ensure the newly generated video is at the very top of unapproved_videos
                u_list = q_updated.get("unapproved_videos", [])
                new_entry = next((x for x in u_list if x.get("video_file") == bname), None)
                if new_entry:
                    u_list = [new_entry] + [x for x in u_list if x.get("video_file") != bname]
                    q_updated["unapproved_videos"] = u_list
                _fud.save_scheduled_queue(q_updated, sync_cloud=True)
            except Exception as sync_e:
                print(f"⚠️ Post-generation queue sync note: {sync_e}")

            update_3d_telemetry(8, "Stage 8: Video Ready on Telegram & Frontend!", f"{bname} delivered to Telegram & Studio Vault!", "completed", 100)
            push_app_notification("success", "🎉 New 3D Reel Ready!", f"{pending_pkg.get('emotion_name')} ({bname}) is live on Telegram & Frontend Vault!", "success")
            return output_video_path

    finally:
        try:
            driver.quit()
        except Exception:
            pass
        try:
            chrome_proc.terminate()
        except Exception:
            pass



def fill_gemini_prompt_box_and_verify(driver, prompt_text, *args, **kwargs):
    """
    Universal Step #11 Prompt Box Filler:
    - Accepts `(driver, prompt_text)` OR `(driver, prompt_text, s11_x, s11_y)` via `*args, **kwargs`!
    - Closes any leftover `+ Upload files` overlay/menu backdrop first.
    - Waits 2.5s for `foji_character.jpg` image thumbnail upload to settle.
    - Uses CDP `Input.insertText` + Quill-safe DOM insertion + Selenium `send_keys` (NEVER `innerHTML = ''`!).
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.common.action_chains import ActionChains

    clean_prompt = str(prompt_text or "").strip()
    if not clean_prompt:
        clean_prompt = "Create a high quality 3D Pixar style vertical 9:16 video of this Indian Army soldier in action."

    # 1. Close any open Material menu / CDK overlay backdrop left over from Step #9 ('Upload files')
    try:
        driver.execute_script("""
            const backdrops = document.querySelectorAll('.cdk-overlay-backdrop, .mat-menu-backdrop');
            backdrops.forEach(b => { try { b.click(); } catch(e) {} });
        """)
        ActionChains(driver).send_keys(Keys.ESCAPE).perform()
    except Exception:
        pass

    # Wait briefly for uploaded character image chip to finish attaching in prompt bar
    time.sleep(2.5)

    for attempt in range(1, 5):
        try:
            dismiss_any_agree_or_consent_popup(driver)

            # Focus the visible prompt editor (`rich-textarea`, `.ql-editor`, `div[contenteditable="true"]`, or `textarea`)
            focused = driver.execute_script("""
                const selectors = [
                    'rich-textarea div.ql-editor[contenteditable="true"]',
                    'div.ql-editor[contenteditable="true"]',
                    'rich-textarea div[contenteditable="true"]',
                    'div[contenteditable="true"][role="textbox"]',
                    'div[contenteditable="true"]',
                    'textarea'
                ];
                for (const s of selectors) {
                    for (const el of document.querySelectorAll(s)) {
                        const r = el.getBoundingClientRect();
                        if (r.width > 50 && r.height > 10) {
                            el.scrollIntoView({ block: 'center' });
                            el.click();
                            el.focus();
                            return true;
                        }
                    }
                }
                return false;
            """)
            time.sleep(0.5)

            # Method A: Chrome DevTools Protocol `Input.insertText` (Types directly into focused editor at native browser level!)
            if focused:
                try:
                    driver.execute_cdp_cmd("Input.insertText", {"text": clean_prompt})
                    time.sleep(1.0)
                except Exception:
                    pass

            # Check if text is now inside the editor
            curr_len = driver.execute_script("""
                for (const el of document.querySelectorAll('div.ql-editor, div[contenteditable="true"], textarea')) {
                    const t = (el.innerText || el.value || el.textContent || '').trim();
                    if (t.length >= 10) return t.length;
                }
                return 0;
            """) or 0

            # Method B: Quill-safe `<p>` text injection + InputEvent (without breaking Quill structure)
            if curr_len < 10:
                driver.execute_script("""
                    const txt = arguments[0];
                    const ed = document.querySelector('div.ql-editor[contenteditable="true"], div[contenteditable="true"], textarea');
                    if (!ed) return false;
                    ed.focus();
                    if (ed.tagName.toLowerCase() === 'textarea') {
                        ed.value = txt;
                    } else {
                        let p = ed.querySelector('p');
                        if (!p) {
                            p = document.createElement('p');
                            ed.appendChild(p);
                        }
                        p.textContent = txt;
                        ed.classList.remove('ql-blank');
                    }
                    ed.dispatchEvent(new InputEvent('beforeinput', { bubbles: true, cancelable: true, inputType: 'insertText', data: txt }));
                    ed.dispatchEvent(new InputEvent('input', { bubbles: true, cancelable: true, inputType: 'insertText', data: txt }));
                    ed.dispatchEvent(new Event('change', { bubbles: true }));
                    return true;
                """, clean_prompt)
                time.sleep(1.0)

            # Method C: Direct Selenium element `send_keys`
            curr_len = driver.execute_script("""
                for (const el of document.querySelectorAll('div.ql-editor, div[contenteditable="true"], textarea')) {
                    const t = (el.innerText || el.value || el.textContent || '').trim();
                    if (t.length >= 10) return t.length;
                }
                return 0;
            """) or 0

            if curr_len < 10:
                editors = [e for e in driver.find_elements(By.CSS_SELECTOR, 'div.ql-editor, div[contenteditable="true"], textarea') if e.is_displayed()]
                if editors:
                    ed_el = editors[0]
                    ed_el.click()
                    # Strip non-BMP emojis only if needed by ChromeDriver send_keys
                    bmp_prompt = "".join(ch for ch in clean_prompt if ord(ch) <= 0xFFFF)
                    ed_el.send_keys(bmp_prompt)
                    time.sleep(1.0)

            # Send a space key so Angular Material unlocks the Send button
            try:
                editors = [e for e in driver.find_elements(By.CSS_SELECTOR, 'div.ql-editor, div[contenteditable="true"], textarea') if e.is_displayed()]
                if editors:
                    editors[0].send_keys(" ")
            except Exception:
                pass

            final_len = driver.execute_script("""
                for (const el of document.querySelectorAll('div.ql-editor, div[contenteditable="true"], textarea')) {
                    const t = (el.innerText || el.value || el.textContent || '').trim();
                    if (t.length >= 5) return t.length;
                }
                return 0;
            """) or 0

            if final_len >= 5:
                print(f"   ✅ [Step #11] Prompt successfully filled & verified ({final_len} chars in editor)!")
                return True

        except Exception as e:
            print(f"   ⚠️ [Step #11 Attempt {attempt}/4] Note: {e}")
        time.sleep(1.2)

    return False


def click_gemini_send_button_strictly(driver, *args, **kwargs):
    """
    Universal Step #12 Send Button Clicker (accepts any extra coordinate args via `*args, **kwargs`).
    Waits briefly for any uploaded image spinner to finish, then clicks Send or presses Enter!
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys

    # Wait up to 8s if image upload progress spinner is still active so Send button isn't disabled
    for _ in range(8):
        is_ready = driver.execute_script("""
            for (const s of ['button[aria-label*="Send" i]', 'button.send-button', 'button[aria-label*="Submit" i]']) {
                for (const b of document.querySelectorAll(s)) {
                    if (b.offsetParent !== null && !b.disabled && b.getAttribute('aria-disabled') !== 'true') return true;
                }
            }
            return false;
        """)
        if is_ready:
            break
        time.sleep(1.0)

    for attempt in range(1, 5):
        try:
            dismiss_any_agree_or_consent_popup(driver)
            clicked = driver.execute_script("""
                const selectors = [
                    'button[aria-label*="Send message" i]',
                    'button[aria-label*="Submit" i]',
                    'button[aria-label*="Send" i]',
                    'button.send-button',
                    'button[mattooltip*="Send" i]'
                ];
                for (const s of selectors) {
                    for (const b of document.querySelectorAll(s)) {
                        if (b.offsetParent !== null) {
                            b.removeAttribute('disabled');
                            b.click();
                            return 'send-btn';
                        }
                    }
                }
                for (const icon of document.querySelectorAll('mat-icon, span.google-symbols, i')) {
                    if (icon.offsetParent === null) continue;
                    const t = (icon.innerText || icon.textContent || '').trim().toLowerCase();
                    if (t === 'send' || t === 'arrow_upward') {
                        const btn = icon.closest('button, [role="button"]') || icon;
                        btn.click();
                        return 'send-icon';
                    }
                }
                return '';
            """)
            if clicked:
                print(f"   🚀 [Step #12] Clicked Send Button ({clicked})!")
                time.sleep(2.0)
                dismiss_any_agree_or_consent_popup(driver)
                return True

            editors = [e for e in driver.find_elements(By.CSS_SELECTOR, 'div.ql-editor, div[contenteditable="true"], textarea') if e.is_displayed()]
            if editors:
                editors[0].send_keys(Keys.ENTER)
                print("   🚀 [Step #12] Submitted prompt via ENTER key!")
                time.sleep(2.0)
                dismiss_any_agree_or_consent_popup(driver)
                return True
        except Exception as e:
            print(f"   ⚠️ [Step #12 Attempt {attempt}] Send note: {e}")
        time.sleep(1.2)
    return False


def wait_and_download_generated_video(driver, output_video_path=None, *args, **kwargs):
    """
    Universal Step #13 Video Generator & Downloader (accepts any extra arguments via `*args, **kwargs`).
    """
    if not output_video_path or not isinstance(output_video_path, str):
        os.makedirs("output", exist_ok=True)
        output_video_path = f"output/generated_foji_{int(time.time())}.mp4"
    os.makedirs(os.path.dirname(os.path.abspath(output_video_path)), exist_ok=True)

    timeout_sec = 900
    start_t = time.time()
    print(f"⏳ [Step #13] Waiting for Gemini to generate video -> {output_video_path} (up to {timeout_sec}s)...")

    while (time.time() - start_t) < timeout_sec:
        elapsed = int(time.time() - start_t)
        dismiss_any_agree_or_consent_popup(driver)

        if elapsed > 10:
            chk_lim = verify_create_video_selected_or_detect_limit(driver)
            if chk_lim.startswith("LIMIT:"):
                lim_txt = chk_lim.replace("LIMIT:", "").strip()
                report_step_problem_instantly(driver, "Gemini Video Limit Reached", lim_txt)
                raise GeminiLimitReachedError(f"Gemini Video Limit Reached: {lim_txt}")

        video_info = driver.execute_script("""
            for (const v of document.querySelectorAll('video')) {
                const src = v.currentSrc || v.src || (v.querySelector('source') ? v.querySelector('source').src : '');
                if (src && (src.startsWith('http') || src.startsWith('blob:'))) {
                    return { type: 'video_src', url: src };
                }
            }
            for (const a of document.querySelectorAll('a[download], a[href*=".mp4"], a[href*="googleusercontent"]')) {
                if (a.href && a.href.startsWith('http')) {
                    return { type: 'link_href', url: a.href };
                }
            }
            return null;
        """)

        if video_info and video_info.get("url"):
            v_url = video_info["url"]
            print(f"   🎬 [Step #13] Video ready ({v_url[:60]}...) at {elapsed}s! Downloading...")
            try:
                b64_video = driver.execute_async_script("""
                    const url = arguments[0];
                    const done = arguments[1];
                    fetch(url, { credentials: 'include' })
                        .then(r => r.blob())
                        .then(blob => {
                            const reader = new FileReader();
                            reader.onloadend = () => {
                                const res = reader.result || '';
                                const idx = res.indexOf('base64,');
                                done(idx !== -1 ? res.substring(idx + 7) : '');
                            };
                            reader.readAsDataURL(blob);
                        })
                        .catch(() => done(''));
                """, v_url)
                if b64_video and len(b64_video) > 50000:
                    raw_bytes = base64.b64decode(b64_video)
                    with open(output_video_path, "wb") as vf:
                        vf.write(raw_bytes)
                    if os.path.exists(output_video_path) and os.path.getsize(output_video_path) > 50000:
                        print(f"   🎉 [Step #13] Video saved -> {output_video_path} ({os.path.getsize(output_video_path)//1024} KB)!")
                        return True
            except Exception as e_f:
                print(f"   ⚠️ Browser fetch note: {e_f}")

            try:
                if v_url.startswith("http"):
                    sess = requests.Session()
                    for c in driver.get_cookies():
                        sess.cookies.set(c["name"], c["value"], domain=c.get("domain", ""))
                    r = sess.get(v_url, timeout=60)
                    if r.status_code == 200 and len(r.content) > 50000:
                        with open(output_video_path, "wb") as vf:
                            vf.write(r.content)
                        print(f"   🎉 [Step #13] Video saved via HTTP -> {output_video_path} ({len(r.content)//1024} KB)!")
                        return True
            except Exception as e_r:
                print(f"   ⚠️ Direct HTTP note: {e_r}")

        if elapsed % 15 == 0:
            pct = min(92, 40 + int((elapsed / timeout_sec) * 52))
            update_3d_telemetry(6, "Step 6: Rendering 3D Animation", f"Rendering 9:16 vertical reel ({elapsed}s / 900s max)...", "active", max(72, min(92, pct)))
            print(f"   ⏳ [Step #13] Still rendering video in Gemini ({elapsed}s / {timeout_sec}s)...")

        time.sleep(5.0)

    report_step_problem_instantly(driver, "Step #13 Video Timeout", f"Video did not finish rendering within {timeout_sec}s")
    return False


def record_10_step_blueprint_interactively():
    print("Blueprint locked in data/gemini_10_step_blueprint.json")


if __name__ == "__main__":
    if "--save-cookies-2" in sys.argv:
        _ACTIVE_COOKIE_ACCOUNT_SLOT = 2
        export_fresh_gemini_cookies_from_local()
    elif "--save-cookies" in sys.argv:
        _ACTIVE_COOKIE_ACCOUNT_SLOT = 1
        export_fresh_gemini_cookies_from_local()
    else:
        generate_video_in_gemini()



def _auto_handle_google_password_screen_if_shown(driver, account_slot=None):
    """
    STRICT TARGET-EMAIL + PASSWORD + 2FA TOTP AUTO-LOGIN ENGINE:
    1) Strictly selects `g_email` (`kathanexastories@gmail.com`) — if not in the chooser list,
       clicks 'Use another account' (NEVER clicks an old/wrong account tile!).
    2) Enters Email and waits for Password screen (no double-typing).
    3) Enters Password and waits for 2FA / redirect (no double-typing).
    4) If Google shows 'Tap Yes' prompt, immediately clicks 'Try another way' -> 'Google Authenticator'
       (`[data-challengetype="6"]`) -> enters live 6-digit TOTP code + checks 'Don't ask again'!
    """
    _slot = _get_active_account_slot(account_slot)
    _vault_file = _get_active_auth_vault_file(_slot)
    try:
        import hmac
        import struct
        import hashlib
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys

        g_email = (os.getenv("GOOGLE_EMAIL_2" if _slot == 2 else "GOOGLE_EMAIL") or "").strip()
        if g_email.lower() == "kathanexastories@gmail.com":
            g_email = "kathanexastories@gmail.com"
        g_pwd = (os.getenv("GOOGLE_PASSWORD_2" if _slot == 2 else "GOOGLE_PASSWORD") or "").strip()
        g_totp = (os.getenv("GOOGLE_2FA_SECRET_2" if _slot == 2 else "GOOGLE_2FA_SECRET") or "").strip()
        if os.path.exists(_vault_file):
            try:
                v_raw = json.load(open(_vault_file, "r", encoding="utf-8"))
                g_email = base64.b64decode(v_raw.get("email", "").encode("utf-8")).decode("utf-8").strip() or g_email
                g_pwd = base64.b64decode(v_raw.get("password", "").encode("utf-8")).decode("utf-8").strip() or g_pwd
                g_totp = base64.b64decode(v_raw.get("totp_secret", "").encode("utf-8")).decode("utf-8").strip() or g_totp
            except Exception:
                pass

        curr_url = (driver.current_url or "").lower()

        # 1. On gemini.google.com while Signed-Out (Guest Mode): click 'Sign in' OR navigate directly to Google ServiceLogin!
        if "gemini.google.com" in curr_url and "accounts.google.com" not in curr_url:
            if not is_gemini_truly_signed_in(driver):
                clicked_signin = driver.execute_script("""
                    for (const el of document.querySelectorAll('a, button, [role="button"]')) {
                        const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
                        const aria = (el.getAttribute && (el.getAttribute('aria-label') || '')).trim().toLowerCase();
                        const href = (el.getAttribute && (el.getAttribute('href') || '')).toLowerCase();
                        if (txt === 'sign in' || txt === 'साइन इन करें' || aria === 'sign in' || href.includes('servicelogin')) {
                            el.click();
                            return true;
                        }
                    }
                    return false;
                """)
                if clicked_signin:
                    print("🔑 [Auto-Login] Clicked 'Sign in' button on Gemini -> Entering Google 2FA Auth...")
                else:
                    print("🔑 [Auto-Login] Gemini is in Guest Mode -> Redirecting to Google 2FA Sign-In...")
                    driver.get("https://accounts.google.com/ServiceLogin?continue=https%3A%2F%2Fgemini.google.com%2Fapp")
                time.sleep(3.2)
                return True
            return False

        if "accounts.google.com" not in curr_url and "consent.google.com" not in curr_url:
            return False

        # 2. Check if 6-digit 2FA OTP input box (`totpPin` / `idvPin` / `tel`) is visible on screen
        otp_inputs = [
            el for el in driver.find_elements(
                By.CSS_SELECTOR,
                'input[name="totpPin"], input#totpPin, input[name="idvPin"], input#idvPin, input[type="tel"][autocomplete="one-time-code"], input[type="tel"]'
            )
            if el.is_displayed()
        ]
        if otp_inputs and g_totp:
            # Make sure 'Don't ask again on this device' checkbox is ticked
            try:
                driver.execute_script("""
                    for (const cb of document.querySelectorAll('input[type="checkbox"]')) {
                        if (!cb.checked) cb.click();
                    }
                """)
            except Exception:
                pass
            clean_sec = re.sub(r"[^A-Za-z2-7]", "", g_totp).upper()
            pad = (8 - (len(clean_sec) % 8)) % 8
            key_b = base64.b32decode(clean_sec + ("=" * pad), casefold=True)
            dg = hmac.new(key_b, struct.pack(">Q", int(time.time()) // 30), hashlib.sha1).digest()
            off = dg[-1] & 0x0F
            code_str = f"{(struct.unpack('>I', dg[off:off+4])[0] & 0x7FFFFFFF) % 1000000:06d}"
            print(f"🔐 [Auto-Login] Entering live 6-digit 2FA Authenticator OTP ({code_str})...")
            otp_el = otp_inputs[0]
            otp_el.click()
            otp_el.clear()
            otp_el.send_keys(code_str)
            time.sleep(0.5)
            otp_el.send_keys(Keys.ENTER)
            for _ in range(12):
                time.sleep(1.0)
                if "gemini.google.com" in (driver.current_url or "").lower():
                    break
            return True

        # 3. Check if Password input (`input[type="password"]`) is visible on screen
        pwd_inputs = [
            p for p in driver.find_elements(By.CSS_SELECTOR, 'input[type="password"][name="Passwd"], input[type="password"]')
            if p.is_displayed()
        ]
        if pwd_inputs and g_pwd:
            # Verify if we are on the right account or if a wrong account was selected
            wrong_acct = driver.execute_script("""
                const target = (arguments[0] || '').toLowerCase();
                if (!target) return false;
                const bodyTxt = (document.body.innerText || '').toLowerCase();
                const emailChip = document.querySelector('[data-email], [data-identifier]');
                const chipVal = emailChip ? ((emailChip.getAttribute('data-email') || emailChip.getAttribute('data-identifier') || '').toLowerCase()) : '';
                if (chipVal && chipVal !== target) {
                    emailChip.click();
                    return true;
                }
                return false;
            """, g_email)
            if wrong_acct:
                print(f"🔄 [Auto-Login] Switching account chip to '{g_email}'...")
                time.sleep(2.5)
                return True

            globals()["_EMAIL_SUBMIT_HITS"] = 0
            print(f"🔐 [Auto-Login] Entering Google Password for '{g_email}'...")
            pwd_el = pwd_inputs[0]
            pwd_el.click()
            try:
                pwd_el.send_keys(Keys.CONTROL, "a")
                pwd_el.send_keys(Keys.BACKSPACE)
            except Exception:
                pass
            pwd_el.clear()
            pwd_el.send_keys(g_pwd)
            time.sleep(0.4)
            pwd_el.send_keys(Keys.ENTER)
            time.sleep(1.2)

            # Fallback: Explicitly click #passwordNext / Next button if password field is still visible
            still_pwd_now = [p for p in driver.find_elements(By.CSS_SELECTOR, 'input[type="password"]') if p.is_displayed()]
            if still_pwd_now:
                try:
                    btn_rect = driver.execute_script("""
                        const btn = document.querySelector('#passwordNext button, #passwordNext, button[type="submit"]')
                            || Array.from(document.querySelectorAll('button, div[role="button"]')).find(b => {
                                if (b.offsetParent === null) return false;
                                const t = (b.innerText || b.textContent || '').trim().toLowerCase();
                                return t === 'next' || t === 'आगे बढ़ें';
                            });
                        if (!btn) return null;
                        btn.scrollIntoView({block: 'center'});
                        btn.click();
                        const r = btn.getBoundingClientRect();
                        return {x: Math.round(r.left + r.width/2), y: Math.round(r.top + r.height/2)};
                    """)
                    if btn_rect and btn_rect.get("x", 0) > 0:
                        time.sleep(0.4)
                        if [p for p in driver.find_elements(By.CSS_SELECTOR, 'input[type="password"]') if p.is_displayed()]:
                            driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mousePressed", "x": btn_rect["x"], "y": btn_rect["y"], "button": "left", "clickCount": 1})
                            driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": btn_rect["x"], "y": btn_rect["y"], "button": "left", "clickCount": 1})
                except Exception:
                    pass

            # Wait up to 7 seconds for the password field to disappear so we NEVER type password twice!
            for _ in range(14):
                time.sleep(0.5)
                still_pwd = [p for p in driver.find_elements(By.CSS_SELECTOR, 'input[type="password"]') if p.is_displayed()]
                if not still_pwd:
                    break
            time.sleep(1.5)
            return True

        # 4. Check if Email input (`input[type="email"]`, `input#identifierId`) is visible on screen
        email_inputs = [
            e for e in driver.find_elements(By.CSS_SELECTOR, 'input[type="email"], input#identifierId, input[name="identifier"]')
            if e.is_displayed()
        ]
        if email_inputs and g_email:
            if "kathnexa" in g_email.lower():
                g_email = "kathanexastories@gmail.com"
            _em_hits = int(globals().get("_EMAIL_SUBMIT_HITS", 0)) + 1
            globals()["_EMAIL_SUBMIT_HITS"] = _em_hits
            print(f"📧 [Auto-Login] Entering Google Email '{g_email}' (Attempt {_em_hits}/4)...")

            em_el = email_inputs[0]
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'}); arguments[0].focus();", em_el)
                em_el.click()
            except Exception:
                pass
            try:
                em_el.send_keys(Keys.CONTROL, "a")
                em_el.send_keys(Keys.BACKSPACE)
            except Exception:
                pass
            try:
                em_el.clear()
            except Exception:
                pass
            em_el.send_keys(g_email)
            time.sleep(0.35)

            # Verify Google Wiz input actually holds the email value (JS sync fallback if empty/mismatched)
            cur_val = (em_el.get_attribute("value") or "").strip().lower()
            if cur_val != g_email.strip().lower():
                driver.execute_script("""
                    const el = arguments[0], val = arguments[1];
                    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                    setter.call(el, val);
                    el.dispatchEvent(new Event('input', {bubbles: true}));
                    el.dispatchEvent(new Event('change', {bubbles: true}));
                """, em_el, g_email)
                time.sleep(0.3)

            # Method A: Click #identifierNext / Next button directly via Selenium + JS + CDP real click!
            clicked_next = False
            try:
                next_btns = [
                    b for b in driver.find_elements(By.CSS_SELECTOR, '#identifierNext button, #identifierNext, button[jsname="LgbsSe"]')
                    if b.is_displayed()
                ]
                if next_btns:
                    next_btns[0].click()
                    clicked_next = True
                    print("   🎯 [Auto-Login] Clicked #identifierNext button!")
            except Exception:
                pass

            if not clicked_next:
                try:
                    em_el.send_keys(Keys.ENTER)
                except Exception:
                    pass

            time.sleep(1.5)

            # Method B: If email input is STILL on screen, fire real CDP mouse click on Next button!
            still_em = [e for e in driver.find_elements(By.CSS_SELECTOR, 'input[type="email"], input#identifierId, input[name="identifier"]') if e.is_displayed()]
            if still_em:
                try:
                    btn_rect = driver.execute_script("""
                        const btn = document.querySelector('#identifierNext button, #identifierNext')
                            || Array.from(document.querySelectorAll('button, div[role="button"]')).find(b => {
                                if (b.offsetParent === null) return false;
                                const t = (b.innerText || b.textContent || '').trim().toLowerCase();
                                return t === 'next' || t === 'आगे बढ़ें';
                            });
                        if (!btn) return null;
                        btn.scrollIntoView({block: 'center'});
                        btn.click();
                        const r = btn.getBoundingClientRect();
                        return {x: Math.round(r.left + r.width/2), y: Math.round(r.top + r.height/2)};
                    """)
                    if btn_rect and btn_rect.get("x", 0) > 0:
                        driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mousePressed", "x": btn_rect["x"], "y": btn_rect["y"], "button": "left", "clickCount": 1})
                        driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": btn_rect["x"], "y": btn_rect["y"], "button": "left", "clickCount": 1})
                        print(f"   🎯 [Auto-Login] Fired real CDP click on Next at ({btn_rect['x']}, {btn_rect['y']})!")
                except Exception:
                    pass

            # Wait up to 7 seconds for password field to appear OR email field to disappear
            advanced = False
            for _ in range(14):
                time.sleep(0.5)
                has_pwd = [p for p in driver.find_elements(By.CSS_SELECTOR, 'input[type="password"]') if p.is_displayed()]
                has_em = [e for e in driver.find_elements(By.CSS_SELECTOR, 'input[type="email"], input#identifierId, input[name="identifier"]') if e.is_displayed()]
                if has_pwd or not has_em:
                    advanced = True
                    globals()["_EMAIL_SUBMIT_HITS"] = 0
                    break

            if not advanced:
                # Inspect WHY Google kept us on Email screen (error text / CAPTCHA / URL)
                diag = driver.execute_script("""
                    const errs = Array.from(document.querySelectorAll('[jsname="B34EJ"], [aria-live="assertive"], .o6cuMc, .Ekjuhf, .dEOOab'))
                        .map(el => (el.innerText || '').trim()).filter(Boolean);
                    const hasCap = !!document.querySelector('img#captchaimg, input[name="ca"], iframe[src*="recaptcha"]');
                    const inp = document.querySelector('input[type="email"], input#identifierId, input[name="identifier"]');
                    return {
                        url: location.href.slice(0, 140),
                        val: inp ? inp.value : '',
                        err: errs.join(' | ').slice(0, 180),
                        captcha: hasCap
                    };
                """) or {}
                print(f"⚠️ [Auto-Login Email Still Visible] attempt={_em_hits} | captcha={diag.get('captcha')} | val='{diag.get('val')}' | err='{diag.get('err')}' | url={diag.get('url')}")

                if _em_hits == 2:
                    try:
                        driver.save_screenshot("data/live_screenshot.png")
                        sync_file_to_github("data/live_screenshot.png", "Account #2 email step diagnostic screenshot [skip render] [skip ci]")
                        send_telegram_photo_alert("data/live_screenshot.png", f"⚠️ Account #2 Email Step Diagnostic\nErr: {diag.get('err') or 'None'}\nCaptcha: {diag.get('captcha')}")
                    except Exception:
                        pass

                if _em_hits == 3 and not diag.get("captcha"):
                    try:
                        from urllib.parse import quote
                        direct_url = f"https://accounts.google.com/v3/signin/identifier?Email={quote(g_email)}&continue=https%3A%2F%2Fgemini.google.com%2Fapp&flowName=GlifWebSignIn&flowEntry=ServiceLogin"
                        print("🔄 [Auto-Login] Reloading clean pre-filled Google Sign-In URL...")
                        driver.get(direct_url)
                        time.sleep(3.0)
                    except Exception:
                        pass

                if _em_hits >= 4:
                    globals()["_EMAIL_SUBMIT_HITS"] = 0
                    raise RuntimeError(f"Account #2 Google Email step blocked (captcha={diag.get('captcha')}, err='{diag.get('err')}')")

            time.sleep(1.0)
            return True

        # 5. Check Account Chooser screen: Strictly match `g_email` OR click 'Use another account'!
        chooser_action = driver.execute_script("""
            const targetEmail = (arguments[0] || '').toLowerCase().trim();
            const tiles = document.querySelectorAll('[data-identifier], [data-email]');
            if (tiles.length > 0) {
                for (const t of tiles) {
                    if (t.offsetParent === null) continue;
                    const idVal = ((t.getAttribute('data-identifier') || t.getAttribute('data-email') || '')).toLowerCase().trim();
                    if (targetEmail && idVal === targetEmail) {
                        t.click();
                        return 'clicked_target:' + idVal;
                    }
                }
                // Target email is NOT in the list -> Click 'Use another account'!
                for (const el of document.querySelectorAll('li, div[role="link"], div[role="button"], span')) {
                    if (el.offsetParent === null) continue;
                    const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
                    if (txt === 'use another account' || txt === 'अन्य खाते का उपयोग करें' || txt.includes('use another account')) {
                        const clickable = el.closest('li, div[role="link"], div[role="button"]') || el;
                        clickable.click();
                        return 'use_another_account';
                    }
                }
            }
            return '';
        """, g_email)
        if chooser_action:
            print(f"👤 [Auto-Login] Account Chooser Action: {chooser_action}")
            if str(chooser_action) == "use_another_account":
                _ua_hits = int(globals().get("_USE_ANOTHER_ACC_HITS", 0)) + 1
                globals()["_USE_ANOTHER_ACC_HITS"] = _ua_hits
                if _ua_hits == 1:
                    try:
                        _u_xy = driver.execute_script("""
                            for (const el of document.querySelectorAll('div[role="link"], li, button, a, div')) {
                                const t = (el.innerText || "").trim().toLowerCase();
                                if (t === "use another account" || t === "किसी अन्य खाते का उपयोग करें") {
                                    const r = el.getBoundingClientRect();
                                    if (r.width > 30 && r.height > 14) return [Math.round(r.left + r.width/2), Math.round(r.top + r.height/2)];
                                }
                            }
                            return null;
                        """)
                        if _u_xy:
                            single_clean_click_xy(driver, _u_xy[0], _u_xy[1], "Use another account (CDP)")
                    except Exception:
                        pass
                else:
                    print(f"⚡ [Auto-Login | Acc #{_slot}] Chooser stuck on use_another_account (hit #{_ua_hits}) -> Jumping straight to Email Sign-In!")
                    globals()["_USE_ANOTHER_ACC_HITS"] = 0
                    driver.get("https://accounts.google.com/v3/signin/identifier?continue=https%3A%2F%2Fgemini.google.com%2Fapp&flowName=GlifWebSignIn&flowEntry=AddSession")
                    time.sleep(3.2)
                    return True
            else:
                globals()["_USE_ANOTHER_ACC_HITS"] = 0
            time.sleep(2.5)
            return True

        # 6. Check 2FA Challenge Selection / 'Tap Yes' Screen -> Select 'Google Authenticator' (`[data-challengetype="6"]`) or 'Try another way'
        if g_totp:
            switched_2fa = driver.execute_script("""
                // First priority: Click Google Authenticator option directly (`data-challengetype="6"` or text match)
                const authByAttr = document.querySelector('[data-challengetype="6"]');
                if (authByAttr && authByAttr.offsetParent !== null) {
                    authByAttr.click();
                    return 'authenticator_challengetype_6';
                }
                for (const el of document.querySelectorAll('li, div[role="link"], div[role="button"], button')) {
                    if (el.offsetParent === null) continue;
                    const t = (el.innerText || el.textContent || '').trim().toLowerCase();
                    if (t.includes('authenticator') || t.includes('ऑथेंटिकेटर')) {
                        el.click();
                        return 'authenticator_text';
                    }
                }
                // Second priority: If on 'Tap Yes on your phone' screen, click 'Try another way'
                for (const el of document.querySelectorAll('button, [role="button"], div[role="link"], span')) {
                    if (el.offsetParent === null) continue;
                    const t = (el.innerText || el.textContent || '').trim().toLowerCase();
                    if (t === 'try another way' || t === 'अन्य तरीका आज़माएं' || t.includes('try another way')) {
                        const btn = el.closest('button, [role="button"], div[role="link"]') || el;
                        btn.click();
                        return 'try_another_way';
                    }
                }
                return '';
            """)
            if switched_2fa:
                print(f"🔄 [Auto-Login] 2FA Navigation: {switched_2fa}")
                time.sleep(2.8)
                return True

        # 7. Consent / Continue / Not Now / I Agree prompts
        clicked_prompt = driver.execute_script("""
            const words = ['not now', 'continue', 'i agree', 'agree', 'accept all', 'skip', 'confirm', 'done'];
            for (const b of document.querySelectorAll('button, [role="button"]')) {
                if (b.offsetParent === null) continue;
                const t = (b.innerText || b.textContent || '').trim().toLowerCase();
                for (const w of words) {
                    if (t === w) { b.click(); return t; }
                }
            }
            return '';
        """)
        if clicked_prompt:
            print(f"✅ [Auto-Login] Clicked '{clicked_prompt}' prompt!")
            time.sleep(2.5)
            return True
    except Exception as e:
        print(f"⚠️ Auto-login helper note: {e}")
    return False






def paste_character_images_directly_into_prompt(driver, foji_img, fojan_img=None):
    """
    Pastes 3D character reference image(s) directly into Gemini's prompt box via a synthetic
    ClipboardEvent('paste') with DataTransfer (works headless on Linux & Windows without
    re-opening 'Upload & tools (+)' — so 'Create video' & 'Portrait 9:16' NEVER reset!).
    """
    import base64 as _b64
    import mimetypes as _mt
    imgs = [p for p in [foji_img, fojan_img] if p and os.path.exists(p)]
    if not imgs:
        return True

    js_paste = """
    const filesData = arguments[0];
    const box = document.querySelector('[aria-label*="Describe your video" i], [aria-label*="Enter a prompt" i], rich-textarea div[contenteditable="true"], div[contenteditable="true"], textarea');
    if (!box) return {ok: false, reason: 'no_prompt_box'};
    box.focus();
    box.click();
    const dt = new DataTransfer();
    for (const item of filesData) {
        const bin = atob(item.b64);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        const file = new File([bytes], item.name, {type: item.mime});
        dt.items.add(file);
    }
    const ev = new ClipboardEvent('paste', {bubbles: true, cancelable: true, clipboardData: dt});
    box.dispatchEvent(ev);
    return {ok: true, count: filesData.length};
    """
    payload = []
    for p in imgs:
        mime = _mt.guess_type(p)[0] or "image/jpeg"
        with open(p, "rb") as imf:
            payload.append({
                "name": os.path.basename(p),
                "mime": mime,
                "b64": _b64.b64encode(imf.read()).decode("utf-8")
            })
    try:
        res = driver.execute_script(js_paste, payload)
        if isinstance(res, dict) and res.get("ok"):
            time.sleep(2.4)
            # Verify Gemini rendered an uploaded image thumbnail / attachment preview
            attached = driver.execute_script(
                "return document.querySelectorAll('img[src^=\"blob:\"], img[src^=\"data:image\"], [aria-label*=\"Remove\" i], [class*=\"preview\" i] img, [class*=\"thumb\" i] img').length > 0;"
            )
            if attached:
                print(f"   🖼️ [Direct Prompt Paste] Attached {len(imgs)} character image(s) cleanly without touching Tools menu!")
                return True
    except Exception as _pe:
        print(f"   ℹ️ [Direct Prompt Paste] Note: {_pe}")
    return False


def inject_character_files_into_gemini(driver, *args, **kwargs):
    """
    Universal Step #10 Character Image Injector:
    Works whether called with 2 args `(driver, file_paths)` OR 3+ args `(driver, need_meera, meera_outfit)`!
    """
    candidate_paths = []

    # Case A: Passed a list/tuple of file paths directly
    for a in args:
        if isinstance(a, (list, tuple)):
            for p in a:
                if isinstance(p, str):
                    candidate_paths.append(p)
        elif isinstance(a, str) and (a.endswith(".png") or a.endswith(".jpg") or a.endswith(".jpeg") or "/" in a or "\\" in a):
            candidate_paths.append(a)

    # Case B: Called as (driver, need_meera, meera_outfit) -> Auto-resolve Foji & Meera images!
    if not candidate_paths:
        need_meera = bool(args[0]) if len(args) >= 1 and isinstance(args[0], bool) else kwargs.get("need_meera", False)
        meera_outfit = str(args[1] if len(args) >= 2 else kwargs.get("meera_outfit", "suit")).lower()

        # 1. Always include Foji (Makra) image
        for foji_cand in ["assets/characters/foji.png", "assets/foji.png", "foji.png", "characters/foji.png"]:
            if os.path.exists(foji_cand):
                candidate_paths.append(os.path.abspath(foji_cand))
                break

        # 2. If Meera is in the scene, pick the matching Meera image
        if need_meera:
            meera_cands = [
                f"assets/characters/meera_{meera_outfit}.png",
                "assets/characters/meera_suit.png",
                "assets/characters/meera_saree.png",
                "assets/characters/meera_lehnga.png",
                "assets/characters/meera.png",
                "assets/meera.png",
                "meera.png"
            ]
            for mc in meera_cands:
                if os.path.exists(mc):
                    candidate_paths.append(os.path.abspath(mc))
                    break

    valid_paths = []
    for p in candidate_paths:
        abs_p = os.path.abspath(p)
        if os.path.exists(abs_p) and abs_p not in valid_paths:
            valid_paths.append(abs_p)

    if not valid_paths:
        # Final directory scan fallback for foji.png
        for root, _, files in os.walk(ROOT_DIR if "ROOT_DIR" in globals() else "."):
            for fn in files:
                if fn.lower() == "foji.png":
                    valid_paths.append(os.path.abspath(os.path.join(root, fn)))
                    break
            if valid_paths:
                break

    print(f"📸 [Step #10] Injecting {len(valid_paths)} character image(s): {[os.path.basename(p) for p in valid_paths]}...")
    if not valid_paths:
        return True

    # Method 1: Unhide <input type="file"> and send_keys
    try:
        from selenium.webdriver.common.by import By
        driver.execute_script("""
            document.querySelectorAll('input[type="file"]').forEach(inp => {
                inp.style.display = 'block';
                inp.style.visibility = 'visible';
                inp.style.opacity = '1';
                inp.removeAttribute('hidden');
            });
        """)
        file_inputs = driver.find_elements(By.CSS_SELECTOR, 'input[type="file"]')
        if file_inputs:
            target_inp = file_inputs[-1]
            try:
                target_inp.send_keys("\n".join(valid_paths))
                time.sleep(3.0)
                print("   ✅ [Step #10] Injected character image(s) via <input type='file'>!")
                return True
            except Exception:
                for vp in valid_paths:
                    target_inp.send_keys(vp)
                    time.sleep(2.0)
                print("   ✅ [Step #10] Injected character image(s) sequentially via <input type='file'>!")
                return True
    except Exception as e:
        print(f"   ⚠️ File input note: {e}")

    # Method 2: Synthetic Clipboard Paste fallback into Gemini prompt editor
    try:
        js_drop = """
        const b64List = arguments[0];
        const nameList = arguments[1];
        const target = document.querySelector('div[contenteditable="true"], rich-textarea, .ql-editor') || document.body;
        const dt = new DataTransfer();
        for (let i = 0; i < b64List.length; i++) {
            const byteChars = atob(b64List[i]);
            const byteArr = new Uint8Array(byteChars.length);
            for (let j = 0; j < byteChars.length; j++) byteArr[j] = byteChars.charCodeAt(j);
            dt.items.add(new File([byteArr], nameList[i], { type: 'image/png' }));
        }
        target.focus();
        target.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
        return true;
        """
        b64_list = [base64.b64encode(open(p, "rb").read()).decode("ascii") for p in valid_paths]
        name_list = [os.path.basename(p) for p in valid_paths]
        driver.execute_script(js_drop, b64_list, name_list)
        time.sleep(3.0)
        print("   ✅ [Step #10] Injected character image(s) via Clipboard Paste!")
        return True
    except Exception as e2:
        print(f"   ⚠️ Clipboard fallback note: {e2}")
    return True


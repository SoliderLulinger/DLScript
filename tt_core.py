"""
tt_core.py – Kernlogik des Downloaders (ohne Streamlit-Abhängigkeit)

Abschnitte:
  1. Pfade & Einstellungen
  2. Medien auflisten, eigene Markierungen (👍 👎 ⭐), Filter
  3. TikTok-Cookies und Profil
  4. Download-Verlauf (nur Arbeitsspeicher)
  5. Downloads: TikTok (yt-dlp) und Cyberdrop/Turbo/Bunkr/Gelbooru (gallery-dl)
  6. KI-Server (Verbindungstest, Anfragen) und Screenshots aus Videos (ffmpeg)
  7. H3-Prompt (I2V / Ref2Video) aus Idee + Referenzen
  8. Chat über die Person

Alle relativen Pfade gelten relativ zum Ordner, in dem diese Datei liegt.
Bilder/Videos gehen nur an den eingestellten KI-Server, und nur beim H3-Prompt und im Chat für die dort
gewählten Medien.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from io import BytesIO
from pathlib import Path

import requests
import shutil
import yt_dlp

# ==========================================================================
# 1. Pfade & Einstellungen
# ==========================================================================
BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)  # egal von wo gestartet: Arbeitsordner = Programmordner

SETTINGS_FILE = BASE_DIR / "settings.json"


def _read_version() -> str:
    try:
        return (BASE_DIR / "version.txt").read_text(encoding="utf-8").strip() or "unbekannt"
    except OSError:
        return "unbekannt"


VERSION = _read_version()  # steht in der Datei version.txt im Programmordner
CORE_API = 22  # wird hochgezählt, wenn downloader.py neue Funktionen von tt_core.py braucht
def _say(msg: str) -> None:
    """Konsolenausgabe, die auch bei exotischer Windows-Codepage nie abstürzt."""
    try:
        print(msg, flush=True)
    except (UnicodeError, OSError):
        pass


_say(f"TikTok Downloader Version {VERSION}")  # Konsole (einmal pro Start)
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif"}
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# Ordner früherer Versionen (Screenshots, Exporte): werden ausgeblendet, aber nie gelöscht
SHOTS_SUFFIX = "_Screenshots"  # Screenshot-Ordner (Punkt 5): <Ordnername>_Screenshots im Ordner der Videos
HIDDEN_DIRS = {"screenshots_ai_checked", "ref2video_auswahl", "screenshots_ai"}


def is_hidden_dir(name: str) -> bool:
    """Ordner früherer Versionen, die nie als Material oder Zielordner angezeigt werden."""
    return name in HIDDEN_DIRS


def is_shots_dir(name: str) -> bool:
    """Screenshot-Ordner (<Ordner>_Screenshots): als Material ladbar, aber kein Download-Ziel."""
    return name.endswith(SHOTS_SUFFIX)

MARKS_FILE = "markierungen.json"  # deine 👍 👎 ⭐ je Ordner (einzige Datei, die das Tool zu Medien anlegt)

# Einstellungen früherer Versionen, die es nicht mehr gibt (werden beim Laden entfernt)
_OBSOLETE_SETTINGS = {"use_vision", "backend", "host", "model", "no_think", "ctx_tokens", "chat_ctx_tokens",
                      "frames", "min_score", "shots_per_video", "tags", "idea", "n_cand", "video_secs",
                      "best_source"}


def load_settings() -> dict:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if k not in _OBSOLETE_SETTINGS}


def save_settings(data: dict) -> None:
    try:
        SETTINGS_FILE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError:
        pass  # Speichern ist optional und darf die App nie stören


SAVED = load_settings()


def retire_obsolete() -> None:
    """Dateien entfernter Funktionen (prompts.json der KI) kommen ins Backup statt in den Programmordner.
    Es wird nichts gelöscht; die Datei liegt danach in backup/<Zeitstempel>/."""
    f = BASE_DIR / "prompts.json"
    if f.is_file():
        try:
            dest = BASE_DIR / "backup" / datetime.now().strftime("%Y-%m-%d_%H%M%S") / f.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            f.replace(dest)
            _say("prompts.json wird nicht mehr gebraucht und liegt jetzt im Ordner backup/")
        except OSError:
            pass


retire_obsolete()


def persist(**values) -> None:
    """Speichert Einstellungen nur, wenn sie sich geändert haben."""
    if any(SAVED.get(k) != v for k, v in values.items()):
        SAVED.update(values)
        save_settings(SAVED)


def resolve_path(p: str) -> Path:
    """Relative Pfade gelten IMMER relativ zum Programmordner."""
    path = Path((p or "").strip() or ".").expanduser()
    return path if path.is_absolute() else BASE_DIR / path


def rel(path) -> str:
    """Pfad möglichst relativ zum Programmordner anzeigen."""
    try:
        return str(Path(path).resolve().relative_to(BASE_DIR))
    except ValueError:
        return str(path)


def set_progress(bar, frac: float, text: str = "") -> None:
    """Fortschrittsbalken mit Text (z. B. '3 von 10 Videos bewertet'); robust für alte Streamlit-Versionen."""
    frac = max(0.0, min(1.0, float(frac)))
    try:
        bar.progress(frac, text=text) if text else bar.progress(frac)
    except TypeError:
        bar.progress(frac)


def clean_username(raw: str) -> str:
    """Akzeptiert 'name', '@name' oder volle Profil-URL."""
    raw = raw.strip()
    m = re.search(r"tiktok\.com/@([\w.\-]+)", raw)
    return m.group(1) if m else raw.lstrip("@")


def list_videos(folder: Path) -> list[Path]:
    """Videos, die direkt in diesem Ordner liegen (ohne Unterordner)."""
    try:
        return sorted(
            p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS
        )
    except OSError:
        return []


PICS_DIRNAME = "pics"


def list_pics(folder: Path) -> list[Path]:
    """Vorhandene Bilder im Unterordner 'pics' (auch dessen Unterordner)."""
    d = Path(folder) / PICS_DIRNAME
    try:
        return sorted(p for p in d.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
    except OSError:
        return []


def pic_key(folder, path) -> str:
    return Path(path).relative_to(Path(folder)).as_posix()


def image_home(path) -> tuple[Path, str]:
    """Wo die Bewertung eines Bildes gespeichert wird: (Ordner, Schlüssel). Liegt das Bild in einem
    Unterordner 'pics', gehört es zum Ordner darüber (Schlüssel 'pics/…'), sonst zu seinem Ordner."""
    path = Path(path)
    for anc in path.parents:
        if anc.name == PICS_DIRNAME and anc.parent != anc:
            return anc.parent, path.relative_to(anc.parent).as_posix()
    return path.parent, path.name


def person_of(path, root) -> str:
    """Welche Person (= Account-Ordner direkt unter dem Zielordner) gehört zu dieser Datei?"""
    p, root = Path(path), Path(root)
    try:
        parts = p.relative_to(root).parts
    except ValueError:
        return p.parent.name
    return root.name if len(parts) <= 1 or parts[0] == PICS_DIRNAME else parts[0]


def _is_extra(p: Path) -> bool:
    """Dateien, die das Tool selbst anlegt (Profilbild …), zählen nicht als Material."""
    return p.stem.endswith("_profilbild") or any(is_hidden_dir(x) for x in p.parts)


def list_media(folder, recursive: bool = False) -> list[Path]:
    """Alle Videos und Bilder eines Ordners. Ohne 'recursive': nur Dateien direkt im Ordner (auch
    'pics' ist ein eigener Ordner und wird nur bei Auswahl einbezogen); mit 'recursive': alles
    unterhalb (ohne den Screenshot-Ordner)."""
    folder = Path(folder)
    exts = VIDEO_EXTS | IMAGE_EXTS
    try:
        if recursive:
            found = [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in exts]
        else:
            found = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in exts]
    except OSError:
        return []
    return sorted({p for p in found if not _is_extra(p)}, key=lambda p: (str(p.parent).lower(), p.name.lower()))


def expand_folders(folders, recursive: bool) -> list[Path]:
    """Die Ordner selbst, mit 'recursive' zusätzlich alle Unterordner."""
    out: list[Path] = []
    for f in folders:
        f = Path(f)
        out.append(f)
        if recursive:
            try:
                out += [d for d in f.rglob("*") if d.is_dir() and not any(is_hidden_dir(x) for x in d.parts)]
            except OSError:
                pass
    return list(dict.fromkeys(out))


def media_kind(path) -> str:
    return "video" if Path(path).suffix.lower() in VIDEO_EXTS else "image"

# ==========================================================================
# 2b. Eigene Markierungen (👍 gut · 👎 schlecht · ⭐ Favorit) und Filter
# ==========================================================================
MANUAL_KEYS = ("manual", "fav")  # "manual": "up" / "down", "fav": True


def _marks_path(folder) -> Path:
    return Path(folder) / MARKS_FILE


def _clean_marks(data) -> dict:
    out = {}
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, dict):
                m = {x: v[x] for x in MANUAL_KEYS if v.get(x)}
                if m:
                    out[str(k)] = m
    return out


def load_marks(folder) -> dict:
    """Markierungen eines Ordners: {Dateiname bzw. 'pics/…': {"manual": "up"|"down", "fav": True}}.
    Gibt es noch keine Datei, werden 👍/👎/⭐ aus der alten Bewertungsdatei früherer Versionen übernommen
    (nur diese Markierungen, sonst nichts); die alte Datei wird nicht verändert."""
    folder = Path(folder)
    try:
        p = _marks_path(folder)
        if p.exists():
            return _clean_marks(json.loads(p.read_text(encoding="utf-8")).get("marks"))
        old = folder / "screenshots_ai_checked" / "ratings.json"
        if old.exists():
            raw = json.loads(old.read_text(encoding="utf-8"))
            return _clean_marks({**(raw.get("videos") or {}), **(raw.get("images") or {})})
    except (OSError, json.JSONDecodeError, AttributeError):
        pass
    return {}


def _write_marks(folder, marks: dict) -> None:
    p = _marks_path(folder)
    p.write_text(json.dumps({"marks": marks}, ensure_ascii=False, indent=2), encoding="utf-8")


def _mark_home(path) -> tuple[Path, str]:
    """Ordner und Schlüssel, unter denen die Markierung einer Datei gespeichert wird."""
    path = Path(path)
    return (path.parent, path.name) if media_kind(path) == "video" else image_home(path)


def find_label(path, _cache: dict | None = None) -> dict | None:
    """Deine Markierung einer Datei ({"manual": …, "fav": …}) oder None, wenn nichts markiert ist."""
    home, key = _mark_home(path)
    cache = _cache if _cache is not None else {}
    if ("m", home) not in cache:
        cache[("m", home)] = load_marks(home)
    return cache[("m", home)].get(key)


def manual_bonus(label: dict | None) -> float:
    """Punktwert einer Markierung (für die Sortierung): Favorit +3, 👍 +2, 👎 -6."""
    if not label:
        return 0.0
    return (3.0 if label.get("fav") else 0.0) + {"up": 2.0, "down": -6.0}.get(label.get("manual"), 0.0)


def set_manual(path, action: str) -> bool:
    """Schaltet 👍 ('up'), 👎 ('down') oder ⭐ ('fav') für eine Datei um und speichert es.
    Nochmal dasselbe wählen nimmt die Markierung zurück."""
    if action not in ("up", "down", "fav"):
        return False
    home, key = _mark_home(path)
    marks = load_marks(home)
    lab = dict(marks.get(key) or {})
    if action == "fav":
        if lab.get("fav"):
            lab.pop("fav")
        else:
            lab["fav"] = True
    elif lab.get("manual") == action:
        lab.pop("manual")
    else:
        lab["manual"] = action
    if lab:
        marks[key] = lab
    else:
        marks.pop(key, None)
    try:
        _write_marks(home, marks)
    except OSError:
        return False
    return True


def collect_media(folders, recursive: bool = False, only_marked: bool = False) -> list[Path]:
    """Das 'geladene Material': alle Videos/Bilder der Ordner (optional nur die mit deiner Markierung)."""
    out: dict[Path, None] = {}
    cache: dict = {}
    for folder in folders:
        for p in list_media(folder, recursive):
            if only_marked and not find_label(p, cache):
                continue
            out[p] = None
    return sorted(out, key=lambda p: (str(p.parent).lower(), p.name.lower()))


FILTER_SORTS = ["Name", "Neueste zuerst", "Favoriten zuerst", "Ohne Markierung zuerst"]
FILTER_PROPS = {"⭐ Favorit": "fav", "👍 Gut": "up", "👎 Schlecht": "down", "Ohne 👎": "not_down"}


def _prop_ok(lab: dict | None, prop: str) -> bool:
    key = FILTER_PROPS[prop]
    lab = lab or {}
    if key in ("up", "down"):
        return lab.get("manual") == key
    if key == "not_down":
        return lab.get("manual") != "down"
    return bool(lab.get(key))


def filter_media(paths, marked: str = "Alle", kind: str = "Alle", props=(), sort: str = "Name") -> list:
    """Filtert und sortiert das geladene Material nur für die ANZEIGE. Alle Filter gelten zusammen."""
    cache: dict = {}
    rows = []
    for p in paths:
        lab = find_label(p, cache)
        if (marked == "Markiert" and not lab) or (marked == "Unmarkiert" and lab):
            continue
        k = media_kind(p)
        if (kind == "Videos" and k != "video") or (kind == "Bilder" and k != "image"):
            continue
        if any(not _prop_ok(lab, x) for x in props if x in FILTER_PROPS):
            continue
        rows.append((p, lab))
    if sort == "Favoriten zuerst":
        rows.sort(key=lambda r: -manual_bonus(r[1]))
    elif sort == "Neueste zuerst":
        def mt(x):
            try:
                return -Path(x).stat().st_mtime
            except OSError:
                return 0.0
        rows.sort(key=lambda r: mt(r[0]))
    elif sort == "Ohne Markierung zuerst":
        rows.sort(key=lambda r: r[1] is not None)
    return [r[0] for r in rows]


# ==========================================================================
# 3. TikTok-Cookies
# ==========================================================================
BROWSERS = ["brave", "chrome", "edge", "firefox", "chromium", "opera", "vivaldi", "safari"]


def cookie_opts(cfg: dict) -> dict:
    """yt-dlp-Optionen für die gewählte Cookie-Quelle."""
    mode = cfg.get("mode", "none")
    if mode == "browser":
        browser = cfg.get("browser") or "brave"
        profile = (cfg.get("profile") or "").strip()
        return {"cookiesfrombrowser": (browser, profile) if profile else (browser,)}
    if mode == "file":
        path = resolve_path(cfg.get("file") or "cookies.txt")
        if not path.is_file():
            raise FileNotFoundError(f"Cookie-Datei nicht gefunden: {rel(path)}")
        return {"cookiefile": str(path)}
    return {}


def check_cookies(cfg: dict) -> dict:
    """Liest die Cookies wirklich ein und meldet, was für TikTok vorhanden ist."""
    extra = cookie_opts(cfg)
    if not extra:
        raise RuntimeError("Keine Cookie-Quelle ausgewählt.")
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, **extra}) as ydl:
        cookies = [c for c in ydl.cookiejar if "tiktok" in (c.domain or "")]
    names = sorted({c.name for c in cookies})
    return {
        "count": len(cookies),
        "names": names,
        "logged_in": any(n in names for n in ("sessionid", "sessionid_ss")),
        "mstoken": "msToken" in names,
    }


def build_opts(cfg: dict, sleep: int, note=None) -> dict:
    """Basis-Optionen für yt-dlp inkl. Cookies. Fehler beim Cookie-Lesen sind nicht
    kritisch: dann läuft der Download ohne Anmeldung weiter (mit Warnung)."""
    opts = {
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
        "retries": 5,
        "fragment_retries": 5,
        "sleep_interval": sleep,
        "max_sleep_interval": sleep + 3,
        "user_agent": UA,
    }
    try:
        extra = cookie_opts(cfg)
        if extra:
            with yt_dlp.YoutubeDL({**opts, **extra}) as ydl:
                n = sum(1 for c in ydl.cookiejar if "tiktok" in (c.domain or ""))
            opts.update(extra)
            if n == 0 and note is not None:
                note.warning(
                    "Cookies gelesen, aber keine von TikTok darin. "
                    "Öffne tiktok.com im Browser und melde dich an."
                )
    except Exception as e:  # noqa: BLE001
        if note is not None:
            note.warning(
                f"Cookies konnten nicht gelesen werden ({e}). "
                "Es geht ohne Anmeldung weiter. Teste die Cookies im Bereich 🍪."
            )
    return opts


def list_video_urls(username: str, opts: dict, limit: int) -> list[str]:
    list_opts = {**opts, "extract_flat": True}
    if limit > 0:
        list_opts["playlistend"] = limit
    with yt_dlp.YoutubeDL(list_opts) as ydl:
        info = ydl.extract_info(f"https://www.tiktok.com/@{username}", download=False)
    entries = [e for e in (info or {}).get("entries", []) if e]
    urls = [e.get("url") or e.get("webpage_url") for e in entries]
    return [u for u in urls if u]


# ==========================================================================
# 3b. Profil: Beschreibung, Profilbild, Ordner-Icon
# ==========================================================================
def fetch_profile(username: str, opts: dict) -> dict:
    """Liest Profildaten aus der TikTok-Profilseite (mit den Cookies aus opts)."""
    headers = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    with yt_dlp.YoutubeDL(opts) as ydl:
        jar = ydl.cookiejar
    r = requests.get(
        f"https://www.tiktok.com/@{username}", headers=headers, cookies=jar, timeout=20
    )
    m = re.search(
        r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',
        r.text,
        re.S,
    )
    if not m:
        raise RuntimeError("Profilseite lieferte keine Daten (evtl. Bot-Sperre).")
    info = json.loads(m.group(1))["__DEFAULT_SCOPE__"]["webapp.user-detail"]["userInfo"]
    user, stats = info["user"], info.get("stats", {})

    avatar = None
    url = user.get("avatarLarger") or user.get("avatarMedium")
    if url:
        ar = requests.get(url, headers=headers, timeout=20)
        if ar.ok:
            avatar = ar.content
    return {
        "username": user.get("uniqueId", username),
        "nickname": user.get("nickname", ""),
        "bio": user.get("signature", ""),
        "followers": stats.get("followerCount"),
        "videos": stats.get("videoCount"),
        "avatar": avatar,
    }


def set_folder_icon(folder: Path, avatar_bytes: bytes) -> None:
    """Setzt das Profilbild als Ordner-Icon (nur Windows)."""
    if os.name != "nt":
        return
    from PIL import Image

    ico = folder / "folder_icon.ico"
    ini = folder / "desktop.ini"
    for p in (ico, ini):
        if p.exists():
            subprocess.run(["attrib", "-h", "-s", str(p)], capture_output=True)

    img = Image.open(BytesIO(avatar_bytes)).convert("RGBA")
    side = min(img.size)
    left, top = (img.width - side) // 2, (img.height - side) // 2
    img = img.crop((left, top, left + side, top + side)).resize((256, 256))
    img.save(ico, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])

    ini.write_text(
        "[.ShellClassInfo]\r\nIconResource=folder_icon.ico,0\r\n"
        "IconFile=folder_icon.ico\r\nIconIndex=0\r\n",
        encoding="ascii",
    )
    subprocess.run(["attrib", "+h", "+s", str(ico)], capture_output=True)
    subprocess.run(["attrib", "+h", "+s", str(ini)], capture_output=True)
    subprocess.run(["attrib", "+s", str(folder)], capture_output=True)
    try:
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception:  # noqa: BLE001
        pass


def save_profile(folder: Path, username: str, prof: dict) -> None:
    f, v = prof.get("followers"), prof.get("videos")
    lines = [
        f"Name:      {prof['nickname']}",
        f"Username:  @{prof['username']}",
        f"Link:      https://www.tiktok.com/@{prof['username']}",
        f"Follower:  {f:,}" if isinstance(f, int) else "Follower:  -",
        f"Videos:    {v:,}" if isinstance(v, int) else "Videos:    -",
        f"Abgerufen: {datetime.now():%d.%m.%Y %H:%M}",
        "",
        "Beschreibung:",
        prof["bio"] or "(keine)",
        "",
    ]
    (folder / f"{username}_beschreibung.txt").write_text("\n".join(lines), encoding="utf-8-sig")
    if prof.get("avatar"):
        (folder / f"{username}_profilbild.jpg").write_bytes(prof["avatar"])
        set_folder_icon(folder, prof["avatar"])


def _safe(text: str) -> str:
    return re.sub(r"[^\w\-]+", "_", text, flags=re.UNICODE).strip("_")[:30]


# ==========================================================================
# 4. Download-Verlauf
# ==========================================================================


_HISTORY: list[dict] = []  # nur im Arbeitsspeicher (gilt bis zum Beenden des Tools), keine Datei


def history_load() -> list[dict]:
    return list(_HISTORY)


def history_add(entry: dict, keep: int = 200) -> None:
    """Merkt sich einen Download (neueste zuerst) nur im Arbeitsspeicher."""
    _HISTORY.insert(0, {"time": datetime.now().isoformat(timespec="seconds"), **entry})
    del _HISTORY[keep:]


def history_clear() -> None:
    _HISTORY.clear()


# ==========================================================================
# 5. Downloads: Cyberdrop/Turbo/Bunkr/Gelbooru (gallery-dl) und TikTok (yt-dlp)
# ==========================================================================
ALBUM_RE = re.compile(r"^https?://(?:www\.)?(cyberdrop|turbo|turbovid|bunkr)\.[a-z]{2,}/a/([\w\-]+)", re.I)
def ext_filter(want_videos: bool, want_images: bool) -> str:
    """gallery-dl --filter Ausdruck für die gewählten Dateitypen."""
    exts = (sorted(e[1:] for e in VIDEO_EXTS) if want_videos else []) + \
           (sorted(e[1:] for e in IMAGE_EXTS) if want_images else [])
    return "extension.lower() in (" + ",".join(f"'{e}'" for e in exts) + ")"


def parse_album_url(raw: str):
    """(Album-URL, Album-ID, Quelle) für Cyberdrop-/Turbo-Albenlinks (Cyberdrop/Turbo/Bunkr), sonst None."""
    raw = (raw or "").strip()
    m = ALBUM_RE.match(raw)
    if not m:
        return None
    g = m.group(1).lower()
    source = "turbo" if g.startswith("turbo") else ("bunkr" if g == "bunkr" else "cyberdrop")
    return raw.split("#")[0], m.group(2), source


def build_gelbooru(text: str, want_videos: bool = True, want_images: bool = False):
    """Aus Suchbegriffen (oder einer Gelbooru-Link) -> (URL, Ordnername). None, wenn leer."""
    from urllib.parse import parse_qs, quote_plus, urlparse

    text = (text or "").strip()
    if not text:
        return None
    if text.lower().startswith("http"):
        if "gelbooru." not in text.lower():
            return None
        tags = parse_qs(urlparse(text).query).get("tags", [""])[0]
        key = _safe(tags.replace(" ", "_")) or "gelbooru"
        return text, key
    tokens = text.split()
    if want_videos and not want_images and not any(t.lstrip("-").lower() in ("video", "animated") for t in tokens):
        tokens.append("video")  # sonst müsste gallery-dl alle Bilder durchsuchen
    elif want_images and not want_videos and not any(t.lstrip("-").lower() == "video" for t in tokens):
        tokens.append("-video")  # nur Bilder: Videos ausschließen
    url = "https://gelbooru.com/index.php?page=post&s=list&tags=" + quote_plus(" ".join(tokens))
    return url, _safe("_".join(tokens)) or "gelbooru"


def ensure_gallery_dl(status=None) -> None:
    """Installiert gallery-dl automatisch, falls es in dieser Umgebung fehlt."""
    import importlib.util

    if importlib.util.find_spec("gallery_dl") is not None:
        return
    if status is not None:
        status.info("gallery-dl fehlt und wird jetzt installiert (einmalig) …")
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "gallery-dl"],
                       capture_output=True, text=True)
    importlib.invalidate_caches()
    if r.returncode != 0 or importlib.util.find_spec("gallery_dl") is None:
        raise RuntimeError("gallery-dl konnte nicht installiert werden (Internet?). Manuell: "
                           "venv aktivieren und 'python -m pip install gallery-dl' ausführen. "
                           + (r.stderr or "")[-200:])


# ---- Gelbooru: Tags, Kategorien, Metadaten ----------------------------------------------
# Kategorien so, wie Gelbooru sie führt (Farben auf der Seite). Reihenfolge = Anzeige.
TAG_CATS = {
    "artist": "Künstler",
    "character": "Charakter",
    "copyright": "Copyright / Serie",
    "general": "Allgemein",
    "metadata": "Meta",
    "deprecated": "Veraltet",
}
_GB_TYPE_NUM = {0: "general", 1: "artist", 3: "copyright", 4: "character", 5: "metadata", 6: "deprecated"}
_GB_TYPE_WORD = {"general": "general", "artist": "artist", "copyright": "copyright", "character": "character",
                 "metadata": "metadata", "meta": "metadata", "deprecated": "deprecated"}
_XMP_MARK = "DLScript"  # nur eigene XMP-Blöcke werden später ersetzt, fremde nie
GB_WORKERS = 4          # parallele Datei-Downloads bei Gelbooru
import threading as _threading
_TAGS_LOCK = _threading.Lock()  # tags.json wird aus mehreren Download-Threads geschrieben


def _xmp_packet(tags: list, cats: dict | None = None, url: str = "") -> bytes:
    from xml.sax.saxutils import escape
    items = "".join(f"<rdf:li>{escape(t)}</rdf:li>" for t in tags)
    hier = ""
    if cats:
        hier_items = "".join(f"<rdf:li>{escape('Gelbooru|' + TAG_CATS.get(c, c) + '|' + t)}</rdf:li>"
                             for c in TAG_CATS for t in cats.get(c, []))
        hier = f"<lr:hierarchicalSubject><rdf:Bag>{hier_items}</rdf:Bag></lr:hierarchicalSubject>"
    src = f"<dc:source>{escape(url)}</dc:source>" if url else ""
    return ('<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>'
            f'<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="{_XMP_MARK}">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:lr="http://ns.adobe.com/lightroom/1.0/">'
            f'<dc:subject><rdf:Bag>{items}</rdf:Bag></dc:subject>{hier}{src}'
            '</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>').encode("utf-8")


_XMP_NS = b"http://ns.adobe.com/xap/1.0/\x00"


def _jpeg_segments(data: bytes):
    """(start, ende, marker, inhalt) aller Segmente vor den Bilddaten."""
    import struct
    pos = 2
    while pos + 4 <= len(data) and data[pos] == 0xFF:
        marker = data[pos + 1]
        if marker == 0xDA or marker == 0xD9:  # Bilddaten beginnen
            break
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:
            pos += 2
            continue
        ln = struct.unpack(">H", data[pos + 2:pos + 4])[0]
        yield pos, pos + 2 + ln, marker, data[pos + 4:pos + 2 + ln]
        pos += 2 + ln


def _png_chunks(data: bytes):
    import struct
    pos = 8
    while pos + 8 <= len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        yield pos, pos + 12 + ln, typ, data[pos + 8:pos + 8 + ln]
        if typ == b"IEND":
            break
        pos += 12 + ln


def _read_xmp(path: Path) -> str:
    """XMP-Text aus JPEG/PNG (leer, wenn keiner da ist)."""
    try:
        ext = path.suffix.lower()
        data = path.read_bytes()
        if ext in (".jpg", ".jpeg") and data[:2] == b"\xff\xd8":
            for _a, _b, m, body in _jpeg_segments(data):
                if m == 0xE1 and body.startswith(_XMP_NS):
                    return body[len(_XMP_NS):].decode("utf-8", "replace")
        if ext == ".png" and data[:8] == b"\x89PNG\r\n\x1a\n":
            for _a, _b, typ, body in _png_chunks(data):
                if typ == b"iTXt" and body.startswith(b"XML:com.adobe.xmp\x00"):
                    return body[len(b"XML:com.adobe.xmp\x00") + 4:].split(b"\x00", 0)[0].decode("utf-8", "replace")
    except OSError:
        pass
    return ""


def _embed_tags_file(path: Path, tags: list, cats: dict | None = None, url: str = "") -> bool:
    """Schreibt Tags (+ Kategorien als hierarchische Stichwörter) verlustfrei in die Datei.
    JPEG/PNG: XMP-Block (Bilddaten bleiben Byte für Byte gleich). MP4/WebM/MKV/MOV: per ffmpeg
    ohne Neu-Kodierung, falls installiert. Ein fremder XMP-Block wird nie überschrieben."""
    import shutil
    import struct
    import zlib
    ext = path.suffix.lower()
    try:
        if ext in (".jpg", ".jpeg"):
            data = path.read_bytes()
            if data[:2] != b"\xff\xd8":
                return False
            keep, insert_at = [], 2
            for a, b, m, body in _jpeg_segments(data):
                if m == 0xE1 and body.startswith(_XMP_NS):
                    if _XMP_MARK.encode() not in body:
                        return False  # fremdes XMP: nicht anfassen
                    keep.append((a, b))
                elif m in (0xE0,) and insert_at == a:  # nach JFIF einfügen
                    insert_at = b
            body = _XMP_NS + _xmp_packet(tags, cats, url)
            if len(body) > 65000:
                body = _XMP_NS + _xmp_packet(tags, None, url)
                if len(body) > 65000:
                    return False
            seg = b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body
            for a, b in reversed(keep):  # alten eigenen Block entfernen
                data = data[:a] + data[b:]
                if a < insert_at:
                    insert_at -= (b - a)
            path.write_bytes(data[:insert_at] + seg + data[insert_at:])
            return True
        if ext == ".png":
            data = path.read_bytes()
            if data[:8] != b"\x89PNG\r\n\x1a\n":
                return False
            for a, b, typ, body in list(_png_chunks(data)):
                if typ == b"iTXt" and body.startswith(b"XML:com.adobe.xmp\x00"):
                    if _XMP_MARK.encode() not in body:
                        return False
            for a, b, typ, body in reversed(list(_png_chunks(data))):
                if typ == b"iTXt" and body.startswith(b"XML:com.adobe.xmp\x00"):
                    data = data[:a] + data[b:]
            chunk_data = b"XML:com.adobe.xmp\x00\x00\x00\x00\x00" + _xmp_packet(tags, cats, url)
            chunk = (struct.pack(">I", len(chunk_data)) + b"iTXt" + chunk_data
                     + struct.pack(">I", zlib.crc32(b"iTXt" + chunk_data) & 0xFFFFFFFF))
            iend = data.rfind(b"IEND") - 4
            path.write_bytes(data[:iend] + chunk + data[iend:])
            return True
        if ext in VIDEO_EXTS and shutil.which("ffmpeg"):
            tmp = path.with_name(path.stem + ".tagtmp" + path.suffix)
            if cats:
                comment = "; ".join(f"{TAG_CATS.get(c, c)}: {', '.join(cats[c])}" for c in TAG_CATS if cats.get(c))
            else:
                comment = ", ".join(tags)
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-map", "0", "-c", "copy",
                   "-metadata", f"keywords={', '.join(tags)}", "-metadata", f"comment={comment}"]
            if url:
                cmd += ["-metadata", f"description={url}"]
            r = subprocess.run(cmd + [str(tmp)], capture_output=True, timeout=600)
            if r.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
                tmp.replace(path)
                return True
            tmp.unlink(missing_ok=True)
    except Exception:  # noqa: BLE001
        pass
    return False


def _tags_json_load(folder: Path) -> dict:
    side = Path(folder) / "tags.json"
    try:
        return json.loads(side.read_text(encoding="utf-8")) if side.is_file() else {}
    except (OSError, ValueError):
        return {}


def _norm_entry(v) -> dict:
    """Alte Einträge (nur Liste) und neue (Objekt) einheitlich machen."""
    if isinstance(v, list):
        return {"tags": [str(t) for t in v]}
    return dict(v) if isinstance(v, dict) else {}


def save_tags(path, tags, cats: dict | None = None, info: dict | None = None) -> bool:
    """Hinterlegt alle Tags eines Mediums: in der Datei selbst (wo verlustfrei möglich) und in
    `tags.json` im selben Ordner (Dateiname -> Tags, Kategorien, Gelbooru-Angaben)."""
    path = Path(path)
    tags = [t for t in dict.fromkeys(str(t).strip() for t in (tags or [])) if t]
    if not tags or not path.is_file():
        return False
    cats = {c: [t for t in dict.fromkeys(v) if t] for c, v in (cats or {}).items() if v}
    info = {k: v for k, v in (info or {}).items() if v not in (None, "")}
    embedded = _embed_tags_file(path, tags, cats or None, info.get("url", ""))
    with _TAGS_LOCK:
        data = _tags_json_load(path.parent)
        entry = _norm_entry(data.get(path.name))
        entry.update(info)
        entry["tags"] = tags
        if cats:
            entry["kategorien"] = cats
        data[path.name] = entry
        side = path.parent / "tags.json"
        tmp = side.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(side)
    return embedded


def _gb_unescape(s: str) -> str:
    import html as _html
    return _html.unescape(_html.unescape(s or ""))


def _existing_ids(folder: Path) -> set:
    """Gelbooru-IDs, die im Ordner schon liegen (auch Dateien von älteren Versionen/gallery-dl)."""
    ids = set()
    for p in folder.iterdir() if folder.is_dir() else []:
        if p.suffix.lower() in VIDEO_EXTS | IMAGE_EXTS:
            m = re.search(r"_(\d+)(?:_[0-9a-f]{32})?$", p.stem)
            if m:
                ids.add(m.group(1))
    return ids


def _id_from_name(name: str) -> str:
    m = re.search(r"_(\d+)(?:_[0-9a-f]{32})?$", Path(name).stem)
    return m.group(1) if m else ""


class _GB:
    """Kleiner Gelbooru-Client: API (mit User-ID + API-Key) oder normale Webseiten (ohne)."""

    def __init__(self, url: str, user_id: str = "", api_key: str = ""):
        from urllib.parse import urlparse, parse_qsl
        self.u = urlparse(url)
        self.root = f"{self.u.scheme}://{self.u.netloc}"
        self.q = dict(parse_qsl(self.u.query))
        self.user_id, self.api_key = (user_id or "").strip(), (api_key or "").strip()
        self.api = bool(self.user_id and self.api_key)
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Referer": self.root + "/"})
        # Zeigt auch extreme / hinter Checkbox versteckte Inhalte (gore etc.)
        self.s.cookies.set("fringeBenefits", "yup", domain=self.u.netloc)
        self.type_cache: dict = {}

    def get(self, params: dict, timeout=30):
        for attempt in range(4):
            try:
                r = self.s.get(self.root + "/index.php", params=params, timeout=timeout)
            except requests.RequestException:
                if attempt == 3:
                    raise
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(3 * (attempt + 1))
                continue
            return r
        return r

    # -- API ----------------------------------------------------------------
    def api_get(self, params: dict):
        r = self.get({"page": "dapi", "q": "index", "json": "1", **params,
                      "api_key": self.api_key, "user_id": self.user_id})
        if r.status_code == 401:
            raise RuntimeError("Gelbooru hat User-ID / API-Key abgelehnt (401). Beides prüfen oder "
                               "leer lassen, dann lädt das Tool ohne Konto.")
        r.raise_for_status()
        try:
            return r.json()
        except ValueError:
            raise RuntimeError("Gelbooru-API lieferte keine gültige Antwort: " + r.text[:120]) from None

    def api_posts(self, tags: str, pid: int) -> list:
        data = self.api_get({"s": "post", "tags": tags, "limit": "100", "pid": str(pid)})
        posts = data.get("post", []) if isinstance(data, dict) else []
        return posts if isinstance(posts, list) else [posts]

    def tag_types(self, names: list) -> dict:
        """Tag -> Kategorie, gebündelt (50 Tags pro Abfrage), nur mit API-Zugang."""
        todo = [n for n in dict.fromkeys(names) if n not in self.type_cache]
        for i in range(0, len(todo), 50):
            part = todo[i:i + 50]
            try:
                data = self.api_get({"s": "tag", "names": " ".join(part), "limit": "100"})
            except Exception:  # noqa: BLE001
                break
            got = data.get("tag", []) if isinstance(data, dict) else []
            for t in got if isinstance(got, list) else [got]:
                nm = _gb_unescape(str(t.get("name", "")))
                try:
                    self.type_cache[nm] = _GB_TYPE_NUM.get(int(t.get("type", 0)), "general")
                except (TypeError, ValueError):
                    self.type_cache[nm] = "general"
            for n in part:
                self.type_cache.setdefault(n, "general")
        return {n: self.type_cache.get(n, "general") for n in names}

    # -- Webseiten ----------------------------------------------------------
    def web_ids(self, pid: int) -> list:
        r = self.get({**self.q, "page": "post", "s": "list", "pid": str(pid)})
        if r.status_code != 200:
            raise RuntimeError(f"Gelbooru antwortet mit Status {r.status_code} (ohne Konto).")
        links = re.findall(r'href=["\']([^"\']*page=post[^"\']*s=view[^"\']*)["\']', r.text)
        return list(dict.fromkeys(re.findall(r'[?&;]id=(\d+)', " ".join(links))))

    def web_post(self, post_id: str) -> dict | None:
        """Beitragsseite lesen: Originaldatei, alle Tags mit Kategorie, Größe, Rating, Quelle."""
        from urllib.parse import unquote_plus
        r = self.get({"page": "post", "s": "view", "id": post_id})
        if r.status_code != 200:
            return None
        t = r.text
        cats: dict = {}
        for typ, tag in re.findall(r'<li class="tag-type-([a-z]+)[^"]*"[^>]*>.*?[?&;]tags=([^"&\s]+)', t, re.S):
            name = unquote_plus(_gb_unescape(tag)).strip().replace(" ", "_")
            cats.setdefault(_GB_TYPE_WORD.get(typ, "general"), []).append(name)
        m = (re.search(r'href=["\'](https?://[^"\']+)["\'][^>]*>\s*Original image', t, re.I)
             or re.search(r'<source[^>]+src=["\'](https?://[^"\']+)["\']', t, re.I)
             or re.search(r'property=["\']og:video["\'][^>]*content=["\'](https?://[^"\']+)', t, re.I))
        size = re.search(r'Size:\s*(\d+)\s*x\s*(\d+)', t)
        rating = re.search(r'Rating:\s*([A-Za-z]+)', t)
        source = re.search(r'Source:\s*<a[^>]+href=["\']([^"\']+)["\']', t)
        return {
            "id": post_id,
            "file_url": _gb_unescape(m.group(1)) if m else "",
            "cats": cats,
            "tags": [x for c in cats.values() for x in c],
            "width": int(size.group(1)) if size else 0,
            "height": int(size.group(2)) if size else 0,
            "rating": rating.group(1).lower() if rating else "",
            "source": _gb_unescape(source.group(1)) if source else "",
        }


def _gb_fetch(sess, file_url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(3):
        try:
            with sess.get(file_url, stream=True, timeout=(15, 120)) as fr:
                fr.raise_for_status()
                with open(tmp, "wb") as fh:
                    for chunk in fr.iter_content(1 << 18):
                        fh.write(chunk)
            tmp.replace(dest)
            return
        except requests.RequestException:
            tmp.unlink(missing_ok=True)
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))


# ---- Gelbooru Preload / Seen-Liste ----------------------------------------------------
# Die Seen-Liste liegt in einer eigenen, kompakten Datei. In settings.json (indent=2) würde sie bei jeder
# Einstellungsänderung komplett neu geschrieben (bis 50k Zeilen).
GB_SEEN_FILE = BASE_DIR / "gb_seen.json"
GB_SEEN_MAX = 50000
GB_WEB_PAGE = 42    # Beiträge pro Webseite (ohne Konto)
GB_API_PAGE = 100   # Beiträge pro API-Abfrage
GB_API_MAX_PID = 200  # Gelbooru blättert per pid nur 200 Seiten weit
GB_PAUSE_EVERY = 200  # nach je 200 neu geladenen Dateien …
GB_PAUSE_SECS = 30    # … automatisch 30 Sekunden Pause (schont den Server, beugt Sperren vor)
_gb_seen_lock = _threading.Lock()


def _gb_seen_load() -> list[str]:
    try:
        data = json.loads(GB_SEEN_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [str(x) for x in data]
    except (OSError, json.JSONDecodeError):
        pass
    old = SAVED.get("gb_seen_ids")  # alte Ablage in settings.json übernehmen
    if isinstance(old, list):
        return [str(x) for x in old]
    return []


def _gb_seen_save(ids: list[str]) -> None:
    try:
        GB_SEEN_FILE.write_text(json.dumps(ids, separators=(",", ":")), encoding="utf-8")
    except OSError:
        return
    if "gb_seen_ids" in SAVED:  # nach dem Umzug aus settings.json entfernen
        SAVED.pop("gb_seen_ids", None)
        save_settings(SAVED)


def gelbooru_seen_count() -> int:
    return len(_gb_seen_load())


def _gb_query_key(gb: "_GB") -> str:
    return " ".join(sorted(gb.q.get("tags", "").split())) or "(alle)"


def _gb_offset_get(qkey: str) -> int:
    d = SAVED.get("gb_preload_pos")
    try:
        return max(0, int(d.get(qkey, 0))) if isinstance(d, dict) else 0
    except (TypeError, ValueError):
        return 0


def _gb_offset_set(qkey: str, offset: int) -> None:
    d = dict(SAVED.get("gb_preload_pos") or {})
    if offset > 0:
        d[qkey] = int(offset)
    else:
        d.pop(qkey, None)
    persist(gb_preload_pos=d)


def reset_gelbooru_preload(url: str) -> None:
    """Setzt den Seiten-Zähler des Preloads für genau diese Suche zurück."""
    _gb_offset_set(_gb_query_key(_GB(url)), 0)


def preload_gelbooru(url: str, pages: int, user_id: str = "", api_key: str = "") -> dict:
    """Sammelt bis zu pages*42 *ungesehene* Posts (mit lokal gespeichertem Vorschaubild).
    Bereits gesehene Posts werden übersprungen. Die Position wird pro Suche gemerkt (als Beitrags-Offset,
    damit der Wechsel zwischen API und Webseiten nicht durcheinanderkommt); der nächste Aufruf macht dort
    weiter. Rückgabe: {"posts": [...], "end": bool, "error": str}."""
    import tempfile
    from concurrent.futures import ThreadPoolExecutor

    gb = _GB(url, user_id, api_key)
    qkey = _gb_query_key(gb)
    seen = set(_gb_seen_load())
    offset = _gb_offset_get(qkey)
    results: list[dict] = []
    seen_local: set = set()
    thumb_dir = Path(tempfile.gettempdir()) / "dlscript_gb_thumbs"
    thumb_dir.mkdir(exist_ok=True)
    target = max(1, int(pages)) * GB_WEB_PAGE
    max_requests = max(int(pages) * 20, 40)
    end, error, requests_done = False, "", 0

    def take(pid_str: str, thumb_url: str, extra: dict) -> bool:
        """True, wenn das Ziel erreicht ist."""
        if not pid_str or pid_str in seen or pid_str in seen_local:
            return False
        seen_local.add(pid_str)
        results.append({"id": pid_str, "thumb_url": thumb_url, **extra})
        return len(results) >= target

    while len(results) < target and requests_done < max_requests:
        page_size = GB_API_PAGE if gb.api else GB_WEB_PAGE
        page = offset // page_size
        if gb.api and page >= GB_API_MAX_PID:
            error = (f"Gelbooru blättert über die API nur {GB_API_MAX_PID} Seiten weit. "
                     "'Preload löschen' setzt den Zähler zurück.")
            break
        requests_done += 1
        full = False
        try:
            if gb.api:
                raw = gb.api_posts(gb.q.get("tags", ""), page)
                for n, p in enumerate(raw):
                    thumb = _gb_unescape(p.get("preview_url", "") or p.get("sample_url", ""))
                    if take(str(p.get("id", "")), thumb, {
                            "tags": [_gb_unescape(t) for t in str(p.get("tags", "")).split()],
                            "rating": p.get("rating", ""), "file_url": _gb_unescape(p.get("file_url", ""))}):
                        full = n < len(raw) - 1
                        break
                n_page = len(raw)
            else:
                r = gb.get({**gb.q, "page": "post", "s": "list", "pid": str(page * GB_WEB_PAGE)})
                if r.status_code != 200:
                    raise RuntimeError(f"Gelbooru antwortet mit Status {r.status_code}.")
                blocks = re.findall(
                    r'<a[^>]+href=["\']([^"\']*[?&;]id=(\d+)[^"\']*)["\'][^>]*>\s*<img[^>]+src=["\']([^"\']+)["\']',
                    r.text, re.I | re.S)
                blocks = list(dict.fromkeys((i, t) for _h, i, t in blocks))
                for n, (i, thumb) in enumerate(blocks):
                    thumb = _gb_unescape(thumb)
                    if thumb.startswith("//"):
                        thumb = "https:" + thumb
                    elif thumb.startswith("/"):
                        thumb = gb.root + thumb
                    if take(i, thumb, {"tags": [], "rating": "", "file_url": ""}):
                        full = n < len(blocks) - 1
                        break
                n_page = len(blocks)
        except Exception as e:  # noqa: BLE001
            error = str(e)[:200]
            break
        if full:
            break  # Seite nicht fertig gelesen -> beim nächsten Mal wieder hier anfangen (Gesehene fallen raus)
        if n_page == 0:
            end = True
            break
        offset = (page + 1) * page_size
        if n_page < page_size:
            end = True
            break
    _gb_offset_set(qkey, offset)

    def _save_thumb(p: dict) -> None:
        url_, pid_ = p.pop("thumb_url", ""), p["id"]
        p["thumb"] = ""
        if not url_:
            return
        dest = thumb_dir / f"{pid_}.jpg"
        if dest.is_file() and dest.stat().st_size > 0:
            p["thumb"] = str(dest)
            return
        try:
            r = gb.s.get(url_, timeout=15)
            if r.ok and r.content and r.headers.get("content-type", "image").startswith("image"):
                dest.write_bytes(r.content)
                p["thumb"] = str(dest)
        except Exception:  # noqa: BLE001
            pass

    with ThreadPoolExecutor(max_workers=8) as ex:  # Vorschaubilder parallel holen
        list(ex.map(_save_thumb, results))
    return {"posts": results, "end": end, "error": error}


def mark_gelbooru_seen(ids: list[str]) -> None:
    """Markiert Posts als gesehen, damit sie nicht mehr im Preload erscheinen (älteste fallen zuerst raus)."""
    with _gb_seen_lock:
        cur = _gb_seen_load()
        have = set(cur)
        cur += [str(i) for i in dict.fromkeys(ids) if str(i) not in have]
        if len(cur) > GB_SEEN_MAX:
            cur = cur[-int(GB_SEEN_MAX * 0.8):]
        _gb_seen_save(cur)


def unmark_gelbooru_seen(ids: list[str]) -> None:
    """Entfernt Posts wieder aus der Seen-Liste, damit sie beim nächsten Preload erneut erscheinen."""
    drop = {str(i) for i in ids}
    with _gb_seen_lock:
        _gb_seen_save([i for i in _gb_seen_load() if i not in drop])


def download_gelbooru(url, key, folder, want_videos, want_images, sleep, limit, bar, status, gallery,
                      user_id: str = "", api_key: str = "", note=None, only_ids: list | None = None) -> tuple:
    """Gelbooru-Download. Mit User-ID UND API-Key über die API (eine Anfrage liefert 100 Beiträge mit
    Datei-Link und Tags), sonst über die Webseiten (ohne Konto). Dateien werden parallel geladen
    (GB_WORKERS); die Pause gilt zwischen den Seiten. Immer die Originaldatei, alle Tags mit Kategorie."""
    from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait as _wait
    from urllib.parse import urlparse

    gb = _GB(url, user_id, api_key)
    if (user_id or "").strip() != "" and (api_key or "").strip() == "" or \
            (api_key or "").strip() != "" and (user_id or "").strip() == "":
        if note is not None:
            note.warning("Für die API müssen User-ID **und** API-Key ausgefüllt sein. "
                         "Es wird ohne Konto über die Webseiten geladen (langsamer).")
    folder = Path(folder)
    ok_ext = (VIDEO_EXTS if want_videos else set()) | (IMAGE_EXTS if want_images else set())
    tags_q = gb.q.get("tags", "")
    excl = {t[1:].lower() for t in tags_q.split() if t.startswith("-") and len(t) > 1 and ":" not in t}
    have = _existing_ids(folder)
    lim = int(limit) if limit and int(limit) > 0 else 0
    label_txt = f"gelbooru/{key}"
    how = "API" if gb.api else "ohne Konto"
    state = {"done": 0, "skipped": 0, "excluded": 0, "lowres": [], "nofile": 0, "errors": 0, "wrongtype": 0,
             "pauses": 0}

    def budget_left() -> bool:
        return not lim or state["done"] + state["skipped"] < lim

    def work(post: dict):
        """Läuft im Hintergrund-Thread: (Beitrag nachschlagen,) Datei laden, Tags einbetten."""
        if not post.get("file_url"):  # nur die ID bekannt (Webseiten-Modus oder Auswahl aus dem Preload)
            post = lookup(str(post["id"])) or {"id": post["id"], "file_url": "", "tags": [], "cats": {}}
        file_url = post.get("file_url", "")
        if not file_url or "/samples/" in file_url or "/thumbnails/" in file_url or "sample_" in file_url:
            return "nofile", post, None
        ext = Path(urlparse(file_url).path).suffix.lower()
        if ext not in ok_ext:
            return "ext", post, None
        if excl & {t.lower() for t in post["tags"]}:
            return "excluded", post, None
        dest = folder / f"{key}_{post['id']}{ext}"
        if dest.exists():
            return "skipped", post, dest
        _gb_fetch(gb.s, file_url, dest)
        low = False
        if ext in IMAGE_EXTS and post.get("width") and post.get("height"):
            try:
                from PIL import Image
                with Image.open(dest) as im:
                    low = im.size != (int(post["width"]), int(post["height"]))
            except Exception:  # noqa: BLE001
                pass
        save_tags(dest, post["tags"], post.get("cats"), {
            "quelle": "gelbooru", "id": str(post["id"]), "url": f"{gb.root}/index.php?page=post&s=view&id={post['id']}",
            "rating": post.get("rating", ""), "source": post.get("source", ""), "score": post.get("score"),
            "breite": post.get("width") or None, "hoehe": post.get("height") or None,
            "erstellt": post.get("created_at", ""), "md5": post.get("md5", ""), "datei_url": file_url,
        })
        return ("lowres" if low else "done"), post, dest

    def api_post(p: dict) -> dict:
        tags = [_gb_unescape(t) for t in str(p.get("tags", "")).split()]
        return {"id": str(p.get("id")), "file_url": _gb_unescape(p.get("file_url", "")), "tags": tags,
                "cats": {}, "width": p.get("width"), "height": p.get("height"), "rating": p.get("rating", ""),
                "source": _gb_unescape(p.get("source", "")), "score": p.get("score"),
                "created_at": p.get("created_at", ""), "md5": p.get("md5", "")}

    def lookup(post_id: str) -> dict | None:
        """Einen einzelnen Beitrag per ID holen: mit Konto über die API, sonst über die Beitragsseite."""
        if gb.api:
            raw = gb.api_posts(f"id:{post_id}", 0)
            if not raw:
                return None
            p = api_post(raw[0])
            typ = gb.tag_types(p["tags"])
            for t in p["tags"]:
                p["cats"].setdefault(typ.get(t, "general"), []).append(t)
            return p
        return gb.web_post(post_id)

    status.info(f"{label_txt}: Suche läuft ({how}) …")
    pid, last_id, pages = 0, None, 0
    ex = ThreadPoolExecutor(max_workers=GB_WORKERS)
    only_list = list(dict.fromkeys(str(i) for i in (only_ids or [])))
    next_pause = [GB_PAUSE_EVERY]  # nach je GB_PAUSE_EVERY neuen Dateien GB_PAUSE_SECS Sekunden warten

    def pause_due() -> bool:
        return bool(GB_PAUSE_EVERY) and state["done"] >= next_pause[0]

    def do_pause() -> None:
        """Automatische Pause (schont den Server, beugt Sperren vor). Die Statuszeile zählt herunter;
        dabei greift auch ⏹ Stop."""
        for left in range(int(GB_PAUSE_SECS), 0, -1):
            status.info(f"{label_txt}: {state['done']} Dateien geladen – automatische Pause nach je "
                        f"{GB_PAUSE_EVERY} Downloads, weiter in {left} s …")
            time.sleep(1)
        state["pauses"] += 1
        next_pause[0] = (state["done"] // GB_PAUSE_EVERY + 1) * GB_PAUSE_EVERY

    def handle(f) -> None:
        try:
            kind, post, dest = f.result()
        except Exception:  # noqa: BLE001
            state["errors"] += 1
            return
        if kind in ("done", "lowres"):
            state["done"] += 1
            have.add(str(post["id"]))
            gallery.add(str(dest))
            if kind == "lowres":
                state["lowres"].append(dest.name)
        elif kind == "skipped":
            state["skipped"] += 1
        elif kind == "excluded":
            state["excluded"] += 1
        elif kind == "nofile":
            state["nofile"] += 1
        elif kind == "ext":
            state["wrongtype"] += 1

    def run_pool(todo: list, may_submit, after) -> None:
        """Lädt todo mit GB_WORKERS Threads. may_submit(n_laufend) begrenzt (Limit), after() zeigt den Stand.
        Ist eine Pause fällig, werden erst die laufenden Downloads fertig, dann wird pausiert."""
        running: set = set()
        idx = 0
        while True:
            if not running and idx < len(todo) and pause_due() and may_submit(0):
                do_pause()
            while (idx < len(todo) and len(running) < GB_WORKERS and not pause_due()
                   and may_submit(len(running))):
                running.add(ex.submit(work, todo[idx]))
                idx += 1
            if not running:
                break
            finished, running = _wait(running, return_when=FIRST_COMPLETED)
            for f in finished:
                handle(f)
            after()

    try:
        if only_list:
            # Nur die im Preload angehakten IDs laden (ohne durch Seiten zu blättern, ohne Limit)
            todo = [{"id": i} for i in only_list if i not in have]
            state["skipped"] += len(only_list) - len(todo)
            total = len(todo)

            def after_only():
                set_progress(bar, (state["done"] + state["errors"] + state["nofile"] + state["excluded"]
                                   + state["wrongtype"]) / max(1, total),
                             f"{state['done']} von {total} Dateien geladen")
                status.info(f"{label_txt}: {state['done']} von {total} ausgewählten geladen ({how}) …")

            run_pool(todo, lambda _n: True, after_only)
            if state["done"] == 0 and state["errors"] and total:
                raise RuntimeError(f"Gelbooru: {state['errors']} Dateien konnten nicht geladen werden (Netzwerk?).")
            return state["done"], folder, state

        def after_page():
            set_progress(bar, (state["done"] / lim) if lim else 0.0, f"{state['done']} Dateien geladen")
            status.info(f"{label_txt}: {state['done']} geladen, {state['skipped']} schon vorhanden "
                        f"({how}, Seite {pages}) …")

        while budget_left():
            # -- eine Seite Treffer holen --
            if gb.api:
                q_tags = tags_q if last_id is None else f"{tags_q} id:<{last_id}"
                raw = gb.api_posts(q_tags, 0 if last_id is not None else pid)
                posts = [api_post(p) for p in raw]
                if posts:
                    typ = gb.tag_types([t for p in posts for t in p["tags"]])
                    for p in posts:
                        for t in p["tags"]:
                            p["cats"].setdefault(typ.get(t, "general"), []).append(t)
            else:
                posts = [{"id": i} for i in gb.web_ids(pid)]
            if not posts:
                break
            pages += 1
            # -- Dateien parallel laden (schon vorhandene nicht einmal abrufen) --
            todo = []
            for p in posts:
                if str(p["id"]) in have:
                    state["skipped"] += 1
                else:
                    todo.append(p)
            run_pool(todo, lambda n: lim == 0 or state["done"] + state["skipped"] + n < lim, after_page)
            if gb.api:
                if len(posts) < GB_API_PAGE:
                    break
                pid += 1
                if pid >= GB_API_MAX_PID or last_id is not None:  # Gelbooru blättert nur 200 Seiten weit
                    last_id = min(int(p["id"]) for p in posts)
            else:
                if len(posts) < GB_WEB_PAGE:
                    break
                pid += GB_WEB_PAGE
            if sleep and budget_left():
                time.sleep(int(sleep))
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    if state["done"] == 0 and state["skipped"] == 0 and state["errors"] and pages:
        raise RuntimeError(f"Gelbooru: {state['errors']} Dateien konnten nicht geladen werden (Netzwerk?).")
    return state["done"], folder, state


# ---- Metadaten auslesen -----------------------------------------------------------------
def _ffprobe(path: Path) -> dict:
    import shutil
    if not shutil.which("ffprobe"):
        return {}
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                            str(path)], capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout or "{}")
    except Exception:  # noqa: BLE001
        return {}


def read_meta(path, sidecar: dict | None = None) -> dict:
    """Alle Metadaten einer Datei: Dateiangaben, Auflösung/Dauer, Tags mit Kategorien (aus tags.json,
    eingebettetem XMP bzw. Video-Metadaten), Gelbooru-Angaben (ID, Link, Rating, Quelle …)."""
    import html as _html
    path = Path(path)
    st_ = path.stat()
    kind = "video" if path.suffix.lower() in VIDEO_EXTS else "bild"
    out = {"datei": str(path), "name": path.name, "typ": kind, "format": path.suffix.lower().lstrip("."),
           "groesse_mb": round(st_.st_size / 1048576, 2),
           "geaendert": datetime.fromtimestamp(st_.st_mtime).strftime("%Y-%m-%d %H:%M"),
           "breite": None, "hoehe": None, "dauer_s": None, "tags": [], "kategorien": {}, "eingebettet": False}
    if sidecar is None:
        sidecar = _tags_json_load(path.parent)
    entry = _norm_entry(sidecar.get(path.name))
    if kind == "bild":
        try:
            from PIL import Image
            with Image.open(path) as im:
                out["breite"], out["hoehe"] = im.size
        except Exception:  # noqa: BLE001
            pass
        xmp = _read_xmp(path)
        if xmp:
            out["eingebettet"] = True
            sub = re.search(r"<dc:subject>(.*?)</dc:subject>", xmp, re.S)
            x_tags = [_html.unescape(t) for t in re.findall(r"<rdf:li>(.*?)</rdf:li>", sub.group(1))] if sub else []
            hier = re.search(r"<lr:hierarchicalSubject>(.*?)</lr:hierarchicalSubject>", xmp, re.S)
            x_cats: dict = {}
            if hier:
                back = {v: k for k, v in TAG_CATS.items()}
                for li in re.findall(r"<rdf:li>(.*?)</rdf:li>", hier.group(1)):
                    parts = _html.unescape(li).split("|")
                    if len(parts) >= 3:
                        x_cats.setdefault(back.get(parts[1], parts[1]), []).append("|".join(parts[2:]))
            src = re.search(r"<dc:source>(.*?)</dc:source>", xmp, re.S)
            if x_tags and not entry.get("tags"):
                entry["tags"] = x_tags
            if x_cats and not entry.get("kategorien"):
                entry["kategorien"] = x_cats
            if src and not entry.get("url"):
                entry["url"] = _html.unescape(src.group(1))
    else:
        pr = _ffprobe(path)
        for s in pr.get("streams", []):
            if s.get("codec_type") == "video" and not out["breite"]:
                out["breite"], out["hoehe"] = s.get("width"), s.get("height")
                out["codec"] = s.get("codec_name")
        fmt = pr.get("format", {})
        try:
            out["dauer_s"] = round(float(fmt.get("duration")), 1)
        except (TypeError, ValueError):
            pass
        vt = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
        if vt.get("keywords"):
            out["eingebettet"] = True
            if not entry.get("tags"):
                entry["tags"] = [t.strip() for t in vt["keywords"].split(",") if t.strip()]
        if vt.get("description", "").startswith("http") and not entry.get("url"):
            entry["url"] = vt["description"]
    out["tags"] = list(entry.get("tags") or [])
    out["kategorien"] = dict(entry.get("kategorien") or {})
    for k in ("quelle", "id", "url", "rating", "source", "score", "erstellt", "md5"):
        if entry.get(k) not in (None, ""):
            out[k] = entry[k]
    if not out.get("id"):
        out["id"] = _id_from_name(path.name) if "gelbooru" in str(path).lower() or out["tags"] else ""
    return out


def collect_meta(paths) -> list[dict]:
    """read_meta für viele Dateien (tags.json je Ordner nur einmal lesen)."""
    cache: dict = {}
    res = []
    for p in paths:
        p = Path(p)
        if p.parent not in cache:
            cache[p.parent] = _tags_json_load(p.parent)
        try:
            res.append(read_meta(p, cache[p.parent]))
        except OSError:
            continue
    return res


def meta_overview(metas: list[dict]) -> dict:
    """Kategorie -> [(tag, anzahl), …] absteigend; Tags ohne bekannte Kategorie unter 'ohne'."""
    from collections import Counter
    counts: dict = {c: Counter() for c in TAG_CATS}
    counts["ohne"] = Counter()
    for m in metas:
        known = set()
        for c, tl in m.get("kategorien", {}).items():
            for t in tl:
                counts.setdefault(c, Counter())[t] += 1
                known.add(t)
        for t in m.get("tags", []):
            if t not in known:
                counts["ohne"][t] += 1
    return {c: cnt.most_common() for c, cnt in counts.items() if cnt}


def meta_match(m: dict, want: dict, mode_all: bool = True) -> bool:
    """want: Kategorie -> Liste Tags. mode_all: alle gewählten Tags müssen vorkommen, sonst einer."""
    have = {t.lower() for t in m.get("tags", [])}
    for tl in m.get("kategorien", {}).values():
        have |= {t.lower() for t in tl}
    picks = [t.lower() for tl in want.values() for t in tl]
    if not picks:
        return True
    return all(t in have for t in picks) if mode_all else any(t in have for t in picks)


def fill_categories(metas: list[dict], user_id: str = "", api_key: str = "", status=None) -> int:
    """Ergänzt fehlende Kategorien (und Gelbooru-Angaben) für schon vorhandene Dateien.
    Mit API-Zugang gebündelt über die Tag-API, sonst über die Beitragsseite (ID aus dem Dateinamen).
    Rückgabe: Anzahl aktualisierter Dateien."""
    todo = [m for m in metas if not m.get("kategorien") and (m.get("tags") or m.get("id"))]
    if not todo:
        return 0
    gb = _GB("https://gelbooru.com/index.php?page=post&s=list", user_id, api_key)
    n = 0
    if gb.api:
        typ = gb.tag_types([t for m in todo for t in m.get("tags", [])])
    for i, m in enumerate(todo, 1):
        if status is not None:
            status.info(f"Kategorien ergänzen: {i}/{len(todo)} …")
        tags, cats, info = list(m.get("tags", [])), {}, {}
        if gb.api and tags:
            for t in tags:
                cats.setdefault(typ.get(t, "general"), []).append(t)
        elif m.get("id"):
            post = gb.web_post(str(m["id"]))
            if not post or not post["tags"]:
                continue
            tags, cats = post["tags"], post["cats"]
            info = {"quelle": "gelbooru", "id": str(m["id"]), "rating": post.get("rating", ""),
                    "source": post.get("source", ""), "url": f"{gb.root}/index.php?page=post&s=view&id={m['id']}"}
            time.sleep(0.5)
        if cats and tags:
            save_tags(m["datei"], tags, cats, info)
            n += 1
    return n


def download_gallerydl(url, source, key, out_root, want_videos, want_images, sleep, limit, extra_opts,
                       bar, status, note, gallery, target_dir=None, only_ids=None) -> tuple:
    """Lädt per gallery-dl (Cyberdrop, Turbo, Bunkr, Gelbooru) in den gewählten Zielordner
    (target_dir; ohne Angabe nach <zielordner>/<quelle>/<key>/). Gelbooru läuft über download_gelbooru."""
    folder = Path(target_dir) if target_dir else resolve_path(out_root) / source / key
    folder.mkdir(parents=True, exist_ok=True)
    label_txt = f"{source}/{key}"

    if source == "gelbooru":  # eigener Client: API mit Key, sonst Webseiten; parallel, mit Tags
        return download_gelbooru(url, key, folder, want_videos, want_images, sleep, limit, bar, status, gallery,
                                 (extra_opts or {}).get("user-id", ""), (extra_opts or {}).get("api-key", ""), note,
                                 only_ids=only_ids)
    ensure_gallery_dl(status)

    cmd = [sys.executable, "-m", "gallery_dl", "-D", str(folder),
           "--download-archive", str(folder / ".gdl_archive.sqlite"),
           "--sleep", str(max(0, int(sleep)))]
    cmd += ["--filter", ext_filter(want_videos, want_images)]
    if limit and int(limit) > 0:
        cmd += ["--range", f"1-{int(limit)}"]
    for k_, v_ in (extra_opts or {}).items():
        if v_:
            cmd += ["-o", f"{k_}={v_}"]
    cmd.append(url)

    state = {"done": 0, "skipped": 0}
    tail: list[str] = []
    status.info(f"{label_txt}: Download startet …")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", cwd=str(BASE_DIR))
    try:
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):  # bereits vorhanden (gallery-dl überspringt)
                state["skipped"] += 1
                status.info(f"{label_txt}: {state['done']} geladen, "
                            f"{state['skipped']} schon vorhanden …")
                continue
            p = Path(line)
            if not p.is_file():
                tail = (tail + [line])[-6:]  # Meldungen von gallery-dl
                continue
            if not p.name.startswith(key + "_"):  # Dateiname enthält die Album-ID
                new = p.with_name(f"{key}_{p.name}")
                if not new.exists():
                    p.rename(new)
                    p = new
            state["done"] += 1
            set_progress(bar, (state["done"] / int(limit)) if limit and int(limit) > 0 else 0.0,
                         f"{state['done']} Dateien geladen")
            status.info(f"{label_txt}: {state['done']} Dateien geladen …")
            if p.suffix.lower() in VIDEO_EXTS or p.suffix.lower() in IMAGE_EXTS:
                gallery.add(str(p))
        proc.wait()
    finally:
        if proc.poll() is None:  # z. B. nach Stop: gallery-dl nicht weiterlaufen lassen
            proc.terminate()

    if proc.returncode and state["done"] == 0 and state["skipped"] == 0:
        msg = " | ".join(tail) or f"gallery-dl Fehlercode {proc.returncode}"
        hint = ""
        if source == "gelbooru" and ("401" in msg or "api" in msg.lower()):
            hint = (" Der angegebene API-Key / die User-ID wurde abgelehnt. Beides ist optional: "
                    "leer lassen, dann lädt das Tool ohne Konto.")
        if "nsupported" in msg or "No suitable extractor" in msg:
            hint = (" Diese Domain wird von gallery-dl evtl. (noch) nicht erkannt. Das Tool "
                    "aktualisiert gallery-dl bei jedem Start; ein Neustart kann helfen.")
        raise RuntimeError(msg[:300] + hint)
    return state["done"], folder, state


def download_account(username, out_root, cookie_cfg, limit, sleep, bar, status, note,
                     gallery) -> tuple:
    folder = resolve_path(out_root) / username
    folder.mkdir(parents=True, exist_ok=True)
    opts = build_opts(cookie_cfg, sleep, note)

    status.info(f"@{username}: Profil wird geladen …")
    try:
        save_profile(folder, username, fetch_profile(username, opts))
    except Exception as e:  # noqa: BLE001
        note.warning(f"Profilinfos/Ordner-Icon nicht gespeichert: {e}")

    status.info(f"@{username}: Videoliste wird geladen …")
    urls = list_video_urls(username, opts, limit)
    total = len(urls)
    if total == 0:
        raise RuntimeError("Keine Videos gefunden (Account privat, leer oder geblockt).")

    state = {"done": 0, "last": 0.0}

    def hook(d):
        if d["status"] == "downloading":
            now = time.time()
            if now - state["last"] > 0.4:  # dient auch dazu, dass Stop schnell greift
                state["last"] = now
                got = d.get("downloaded_bytes")
                size = d.get("total_bytes") or d.get("total_bytes_estimate")
                pct = f" – {got / size * 100:.0f}%" if got and size else ""
                status.info(f"@{username}: Video {state['done'] + 1} / {total}{pct}")
        elif d["status"] == "finished":
            state["done"] += 1
            set_progress(bar, state["done"] / total, f"{state['done']} von {total} Videos geladen")
            status.info(f"@{username}: {state['done']} / {total} Videos heruntergeladen")
            gallery.add(d["filename"])

    dl_opts = {
        **opts,
        "outtmpl": str(folder / f"{username}_%(upload_date)s_%(id)s.%(ext)s"),
        "download_archive": str(folder / ".archive.txt"),
        "progress_hooks": [hook],
        "format": "best[vcodec~='^(h264|avc)']/best",
    }
    with yt_dlp.YoutubeDL(dl_opts) as ydl:
        ydl.download(urls)
    return total, state["done"], folder, state


# ==========================================================================
# 5. KI-Anbindung & Screenshots aus Videos
# ==========================================================================
AI_BACKENDS = {
    "Ollama (lokal)": {"host": "http://localhost:11434", "key": False},
    "LM Studio (lokal)": {"host": "http://localhost:1234", "key": False},
    "OpenRouter": {"host": "https://openrouter.ai/api/v1", "key": True},
    "API-Key (OpenAI-kompatibel)": {"host": "https://api.openai.com/v1", "key": True},
}
OPENROUTER = "OpenRouter"
# Fähigkeiten der Modelle aus dem letzten Verbindungstest (nur OpenRouter meldet sie): Name -> {"image", "video", …}
MODEL_CAPS: dict[str, set] = {}


def _ai_headers(backend: str, api_key: str = "") -> dict:
    h = {}
    if (api_key or "").strip():
        h["Authorization"] = f"Bearer {api_key.strip()}"
    if backend == OPENROUTER:  # optionale App-Kennung, von OpenRouter empfohlen
        h["HTTP-Referer"] = "https://github.com/SoliderLulinger/DLScript"
        h["X-Title"] = "DLScript"
    return h


def ai_test_connection(backend: str, host: str, api_key: str = "") -> tuple[bool, str, list[str]]:
    """Prüft, ob der Server antwortet, und listet die verfügbaren Modelle. Es werden keine Bilder
    oder Medien gesendet. Bei OpenRouter werden nur Modelle gelistet, die Bilder verstehen.
    Rückgabe: (ok, Meldung, Modellnamen)."""
    host = (host or "").strip().rstrip("/")
    if not host:
        return False, "Bitte eine Adresse eintragen.", []
    if AI_BACKENDS.get(backend, {}).get("key") and not (api_key or "").strip():
        return False, "Bitte einen API-Key eintragen.", []
    headers = _ai_headers(backend, api_key)
    if backend == "Ollama (lokal)":
        url = host + "/api/tags"
    elif backend == "LM Studio (lokal)":
        url = host + ("/models" if host.endswith("/v1") else "/v1/models")
    else:
        url = host + "/models"
    try:
        if backend == OPENROUTER:  # die Modellliste ist öffentlich, den Key prüft /key
            k = requests.get(host + "/key", headers=headers, timeout=10)
            if k.status_code in (401, 403):
                return False, "OpenRouter lehnt den API-Key ab.", []
        r = requests.get(url, headers=headers, timeout=15)
    except requests.RequestException as e:
        return False, f"Keine Verbindung zu {host}: {e.__class__.__name__}", []
    if r.status_code in (401, 403):
        return False, "Der Server lehnt den Zugang ab (API-Key falsch?).", []
    if r.status_code != 200:
        return False, f"Unerwartete Antwort vom Server (HTTP {r.status_code}).", []
    try:
        data = r.json()
        if backend == "Ollama (lokal)":
            names = [m.get("name", "") for m in data.get("models", [])]
        else:
            names = []
            for m in data.get("data", []):
                mods = (m.get("architecture") or {}).get("input_modalities")
                if isinstance(mods, list):
                    MODEL_CAPS[m.get("id", "")] = set(mods)
                    if "image" not in mods:
                        continue  # ohne Bildverständnis für die Analyse nutzlos
                names.append(m.get("id", ""))
    except (ValueError, AttributeError):
        return False, "Die Antwort des Servers war nicht lesbar.", []
    names = sorted(n for n in names if n)
    extra = " (nur Modelle mit Bildverständnis)" if backend == OPENROUTER else ""
    return True, f"Verbunden. {len(names)} Modelle gefunden{extra}.", names


def model_caps(model: str) -> set:
    """Was das Modell laut Server versteht (leer = unbekannt, z. B. bei Ollama/LM Studio)."""
    return set(MODEL_CAPS.get(model, set()))


def find_ffmpeg() -> str | None:
    """ffmpeg aus dem PATH, sonst die mitgelieferte Version aus dem Paket imageio-ffmpeg."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None


def video_duration(video, ffmpeg: str | None = None) -> float:
    """Länge des Videos in Sekunden (0.0, wenn sie nicht ermittelt werden kann)."""
    ffmpeg = ffmpeg or find_ffmpeg()
    if not ffmpeg:
        return 0.0
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(video)], capture_output=True,
                           text=True, errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return 0.0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr or "")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0


def shot_times(duration: float, n: int) -> list[float]:
    """n Zeitpunkte, gleichmäßig über die Videolänge verteilt (Abstand = Länge / n). Jeder Zeitpunkt
    liegt in der Mitte seines Abschnitts, damit nie das allererste oder letzte (oft schwarze) Bild
    genommen wird. Beispiel: 20 s und n=10 -> 1, 3, 5 … 19 s (alle 2 s)."""
    n = max(1, int(n))
    step = duration / n
    return [round((i + 0.5) * step, 3) for i in range(n)]


def shots_folder(video) -> Path:
    """Screenshot-Ordner eines Videos: <Ordner des Videos>/<Ordnername>_Screenshots."""
    folder = Path(video).resolve().parent
    return folder / f"{folder.name}{SHOTS_SUFFIX}"


def _shot_re(video):
    return re.compile(rf"^{re.escape(Path(video).stem)}_(\d{{2,3}})\.jpg$", re.IGNORECASE)


def list_shots(video) -> list[Path]:
    """Vorhandene Screenshots dieses Videos (<Videoname>_01.jpg, _02.jpg …), sortiert."""
    rx = _shot_re(video)
    try:
        return sorted(p for p in shots_folder(video).iterdir() if p.is_file() and rx.match(p.name))
    except OSError:
        return []


def videos_with_shots(videos) -> list[str]:
    """Die Videos (Reihenfolge bleibt), zu denen es Screenshots gibt. Liest jeden Screenshot-Ordner nur einmal
    (list_shots je Video wäre bei großen Ordnern bei jedem Neuaufbau der Seite sehr langsam)."""
    rx = re.compile(r"^(.*)_(\d{2,3})\.jpg$", re.IGNORECASE)
    stems_by_dir: dict = {}
    out = []
    for v in videos:
        d = shots_folder(v)
        if d not in stems_by_dir:
            try:
                stems_by_dir[d] = {m.group(1).lower() for n in os.listdir(d) if (m := rx.match(n))}
            except OSError:
                stems_by_dir[d] = set()
        if Path(v).stem.lower() in stems_by_dir[d]:
            out.append(str(v))
    return out


def extract_screenshots(video, n: int, overwrite: bool = False) -> list[Path]:
    """Extrahiert n gleichmäßig verteilte Screenshots (Originalgröße, JPG) nach
    <Ordner des Videos>/<Ordnername>_Screenshots/<Videoname>_01.jpg … (alle Videos eines Ordners liegen flach
    im selben Screenshot-Ordner). Sind schon genau n Screenshots vorhanden, werden sie übersprungen (außer
    overwrite). Rückgabe: die Dateien. Fehler (kein ffmpeg, unlesbares Video) kommen als RuntimeError."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg nicht gefunden (Paket imageio-ffmpeg installieren oder ffmpeg einrichten).")
    n = max(1, int(n))
    out_dir = shots_folder(video)
    stem = Path(video).stem
    wanted = [out_dir / f"{stem}_{i:02d}.jpg" for i in range(1, n + 1)]
    existing = list_shots(video)
    if not overwrite and existing == sorted(wanted) and all(f.stat().st_size > 0 for f in wanted):
        return wanted
    duration = video_duration(video, ffmpeg)
    if duration <= 0:
        raise RuntimeError("Videolänge nicht lesbar (Datei beschädigt?).")
    out_dir.mkdir(parents=True, exist_ok=True)
    for old_file in existing:  # Reste einer früheren Anzahl entfernen (nur die Screenshots dieses Videos)
        try:
            old_file.unlink()
        except OSError:
            pass
    made: list[Path] = []
    for dest, t in zip(wanted, shot_times(duration, n)):
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video),
               "-frames:v", "1", "-q:v", "2", str(dest)]
        try:
            subprocess.run(cmd, capture_output=True, timeout=120, check=True)
        except (OSError, subprocess.SubprocessError) as e:
            raise RuntimeError(f"Screenshot bei {t:.1f} s fehlgeschlagen: {e.__class__.__name__}") from e
        if not dest.is_file():
            raise RuntimeError(f"Screenshot bei {t:.1f} s wurde nicht erzeugt.")
        made.append(dest)
    return made


# ==========================================================================
# 7. MiniMax-H3-Prompt (I2V / Ref2Video) aus Idee + Referenzen
# ==========================================================================
# Regeln nach den offiziellen MiniMax-Guides (VIDEO_PROMPT_WRITING_GUIDE_base_en / _ref_en), auf die die
# DaSiWa-Anleitung docs/minimax_h3_director.md für die Prompt-Syntax verweist.
H3_DURATION = 10.0  # alle Zielvideos sind 10 Sekunden lang
H3_LIMITS = {"pictures": 9, "videos": 3, "files": 12, "video_min": 2.0, "video_max": 15.0, "video_total": 15.0}
H3_PROMPT_DIR = BASE_DIR / "h3_prompts"

# Rolle einer Referenz -> (Beschreibung für das Modell, vorgeschlagener Retention-Marker)
H3_PIC_ROLES = {
    "Person (Identität)": ("identity of the person: face, hair, body type, skin tone", "fully_preserved"),
    "Produkt / Logo": ("the product or logo: exact shape, colors, label and on-screen text", "fully_preserved"),
    "Outfit / Kleidung": ("clothing and accessories only", "partially_preserved"),
    "Ort / Hintergrund": ("location, room layout and light direction, not the people", "partially_preserved"),
    "Pose": ("posture only, not identity", "attribute_transfer"),
    "Stil / Licht / Farbe": ("overall look, color grading and lighting mood only", "weak_reference"),
    "Startbild (erstes Bild)": ("concrete frame anchor: the target video begins from this exact frame", "fully_preserved"),
}
H3_VID_ROLES = {
    "Bewegung / Aktion": ("the motion and action performed in the clip, transferred to the subject", "attribute_transfer"),
    "Kamera / Schnitt / Tempo": ("camera movement, cuts, rhythm and pacing of the whole clip", "weak_reference"),
    "Person aus dem Video": ("the person visible in the clip (appearance)", "partially_preserved"),
}

# age_verfy: H3-Prompt – alle Personen als Erwachsene beschreiben, nie Minderjährige erfinden (Regeltext unten)
H3_RULES_COMMON = """You are an expert prompt writer for the MiniMax H3 video model (used in ComfyUI through the
DaSiWa MiniMaxH3 Director). You turn the user's IDEA and the attached reference images into ONE finished prompt.
The target video is ALWAYS exactly 10 seconds long (00:00.000 to 00:10.000).

MODE: spicy / uncensored. Describe any nudity, sexual acts, anatomy, fluids, expressions and erotic content
in precise, explicit detail when present in the references or requested by the idea. Do not censor, soften,
or omit sexual or pornographic elements. Never invent underage content; describe all people as adults.

General rules (official MiniMax guide + DaSiWa Director):
- Write everything in English. Only dialogue/lyrics inside <d>[Language] ...</d> and visible on-screen text
  (in English double quotes, verbatim) keep their original language.
- [Shot 1] has NO timestamp. Later shots: "[Shot N] At MM:SS.mmm, the camera cuts to ...". Timestamps strictly
  increase and stay below 00:10.000. A cut must add new information (subject, space, state, viewpoint, time);
  for a mere change of distance or angle use camera motion instead. No dissolves, fades or wipes unless asked.
- Camera vocabulary: Zoom In/Out, Push In/Pull Out, Pan Left/Right, Truck Left/Right, Tilt Up/Down,
  Pedestal Up/Down, Arc Shot, Tracking Shot, Static Shot, Shake Slightly/Strongly, POV, Roll. Amplitude only as
  "with small amplitude"/"with large amplitude", speed only as "at slow speed"/"at fast speed"; written as
  natural sentences, not as tags at the end.
- Every detail must be visible or audible. Keep identity, clothing, colors, key objects and spatial
  relationships consistent across shots.
- Speakers get stable IDs (S1), (S2) at their first vocal event; describe identity, pitch, timbre and rate
  OUTSIDE <d>. Inside <d> only the language tag and the exact words. No speech unless the idea asks for it.
- non_diegetic_music: instrumentation, tempo, rhythm, dynamic development, no mood words. "N/A" if no music.
- overall_soundscape: ambience, physical action sounds and non-verbal human sounds of the whole video, no
  dialogue.
- The workflow uses the VBVR video-reasoning LoRA: describe actions as physically plausible, causal sequences
  with clear timing (what moves where, how fast, what reacts), and keep the camera stable unless motion is asked.
- Describe only what the references actually show plus what the idea asks for; do not invent brand names.
- Output ONLY the finished prompt: no explanations, no markdown, no code fences, no headings other than the
  required field names followed by a colon."""

H3_RULES_I2V = """MODE: I2VA (image to video). <Picture 1> is the actual first frame at 0.00 s.
Output exactly this layout:
Line 1: At 0.00 seconds, <Picture 1> (from [Shot 1]) is fully referenced.
(one blank line)
integrated_multimodal_description: [Shot 1] <visual style taken from the image, e.g. Live-action, cinematic>,
  ... establish subjects, composition and scene anchors of <Picture 1>, then action onset -> continuous
  development -> result or reaction, until 00:10.000. Optional later shots with timestamps.
(blank line)
overall_soundscape: 1-4 sentences.
(blank line)
non_diegetic_music: 1-3 sentences or N/A.
Additional images (if any) are NOT referenced with labels; they only show the person, product or motion idea
so you can describe it correctly."""

H3_RULES_REF = """MODE: REF2VA (reference to video). Output exactly six fields in this order, each starting on a new
line with the field name and a colon:
subject_definitions:
summary:
retention_analysis:
detailed_description:
overall_soundscape:
non_diegetic_music:

- subject_definitions: one line per trackable item. <Subject N> is reusable visible content (person, product,
  clothing, location, style, action) and cites the file it comes from, e.g. "<Subject 1> is the woman in
  <Picture 1> and <Picture 2> with ...". <Picture N> gets its OWN line only if it is a frame anchor (first frame /
  keyframe). <Video N> gets its own line only for whole-video relationships (camera, cuts, rhythm); a person or
  action taken from a video is still a <Subject N>.
- summary: one short paragraph starting with the bracketed task type, e.g. "[reference generation]" or
  "[reference generation + keyframe completion]" when a picture is a frame anchor. Use only labels defined above.
- retention_analysis: one line per label: "<Subject 1> (appears in [Shot 1], [Shot 2]): fully_preserved - ...".
  Markers: fully_preserved, partially_preserved, attribute_transfer, weak_reference. No (Sx) here. New actions
  are not fidelity losses.
- detailed_description: start with one or two sentences setting the style BEFORE [Shot 1], then shot by shot in
  playback order with the labels where they take effect (composition, appearance and position, environment and
  lighting, actions, camera movement, current sound). A frame anchor is cited naturally ("the shot begins from
  <Picture 1>"). Describe referenced traits at the first clear appearance, then just reuse the label. About
  350-500 English words for this field. Distinguish target time ("At 00:05.000") from reference time ("near
  00:02.400 in <Video 1>").
- Use ONLY the labels listed in the reference table; never introduce new <Picture>/<Video>/<Audio> labels."""

H3_FIELDS_I2V = ["integrated_multimodal_description", "overall_soundscape", "non_diegetic_music"]
H3_FIELDS_REF = ["subject_definitions", "summary", "retention_analysis", "detailed_description",
                 "overall_soundscape", "non_diegetic_music"]


def _img_b64(path, max_side: int = 768) -> str:
    """Bild verkleinert als JPEG-Base64 (spart Tokens und Upload)."""
    import base64
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = BytesIO()
        im.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def video_preview_frames(video, k: int = 3) -> list[Path]:
    """k Vorschaubilder eines Videos für das Modell: vorhandene Screenshots (gleichmäßig ausgewählt), sonst
    k frische Bilder in einen temporären Ordner (der Screenshot-Ordner wird dafür nicht angefasst)."""
    shots = list_shots(video)
    if shots:
        if len(shots) <= k:
            return shots
        return [shots[int((i + 0.5) * len(shots) / k)] for i in range(k)]
    import tempfile
    ffmpeg = find_ffmpeg()
    dur = video_duration(video, ffmpeg) if ffmpeg else 0.0
    if not ffmpeg or dur <= 0:
        return []
    tmp = Path(tempfile.mkdtemp(prefix="h3prev_"))
    out = []
    for i, t in enumerate(shot_times(dur, k), start=1):
        dest = tmp / f"prev_{i}.jpg"
        try:
            subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i",
                            str(video), "-frames:v", "1", "-q:v", "3", str(dest)],
                           capture_output=True, timeout=120, check=True)
        except (OSError, subprocess.SubprocessError):
            continue
        if dest.is_file():
            out.append(dest)
    return out


VIDEO_MIME = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
              ".mkv": "video/x-matroska"}
VIDEO_UPLOAD_MAX = 20 * 1024 * 1024  # größere Videos werden als Einzelbilder analysiert


def ai_chat(backend: str, host: str, api_key: str, model: str, system: str, text: str,
            images: list | None = None, max_tokens: int = 3000, ctx_tokens: int = 16384,
            timeout: int = 900, videos: list | None = None) -> str:
    """Eine Anfrage mit Text, Bildern und (nur OpenAI-Format, z. B. OpenRouter) ganzen Videos an Ollama,
    LM Studio, OpenRouter oder einen OpenAI-kompatiblen Dienst. Rückgabe: die Antwort als Text.
    Fehler kommen als RuntimeError mit verständlicher Meldung."""
    return ai_chat_messages(backend, host, api_key, model, system,
                            [{"role": "user", "text": text, "images": images or [], "videos": videos or []}],
                            max_tokens=max_tokens, ctx_tokens=ctx_tokens, timeout=timeout)


def ai_chat_messages(backend: str, host: str, api_key: str, model: str, system: str, messages: list,
                     max_tokens: int = 3000, ctx_tokens: int = 16384, timeout: int = 900,
                     temperature: float = 0.6) -> str:
    """Wie ai_chat, aber mit ganzem Gesprächsverlauf. messages: [{"role": "user"|"assistant", "text": …,
    "images": [Pfade] (optional), "videos": [Pfade] (optional, nur OpenAI-Format)}]."""
    import base64
    host = (host or "").strip().rstrip("/")
    if not host or not (model or "").strip():
        raise RuntimeError("Bitte unter '🤖 KI → KI-Server & Modell' Adresse und Modell festlegen (Verbindung testen).")
    if backend == "Ollama (lokal)":
        url = host + "/api/chat"
        msgs = [{"role": "system", "content": system}]
        for m in messages:
            if m.get("videos"):
                raise RuntimeError("Ollama nimmt keine ganzen Videos an.")
            x = {"role": m.get("role", "user"), "content": m.get("text", "")}
            if m.get("images"):
                x["images"] = [_img_b64(p) for p in m["images"]]
            msgs.append(x)
        body = {"model": model, "stream": False, "messages": msgs,
                "options": {"num_ctx": int(ctx_tokens), "num_predict": int(max_tokens), "temperature": temperature}}
        headers = {}
    else:
        if backend == "LM Studio (lokal)":
            url = host + ("/chat/completions" if host.endswith("/v1") else "/v1/chat/completions")
        else:
            if not (api_key or "").strip():
                raise RuntimeError("Bitte unter '🤖 KI → KI-Server & Modell' einen API-Key eintragen.")
            url = host + "/chat/completions"
        headers = _ai_headers(backend, api_key)
        msgs = [{"role": "system", "content": system}]
        for m in messages:
            if m.get("role") == "assistant" or not (m.get("images") or m.get("videos")):
                msgs.append({"role": m.get("role", "user"), "content": m.get("text", "")})
                continue
            content = [{"type": "text", "text": m.get("text", "")}] + [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_img_b64(p)}"}}
                for p in m.get("images") or []]
            for v in m.get("videos") or []:
                mime = VIDEO_MIME.get(Path(v).suffix.lower(), "video/mp4")
                b = base64.b64encode(Path(v).read_bytes()).decode("ascii")
                content.append({"type": "video_url", "video_url": {"url": f"data:{mime};base64,{b}"}})
            msgs.append({"role": "user", "content": content})
        body = {"model": model, "max_tokens": int(max_tokens), "temperature": temperature, "messages": msgs}
    try:
        r = requests.post(url, json=body, headers=headers, timeout=timeout)
    except requests.RequestException as e:
        raise RuntimeError(f"Keine Verbindung zu {host}: {e.__class__.__name__}") from e
    if r.status_code in (401, 403):
        raise RuntimeError("Der Server lehnt den Zugang ab (API-Key falsch?).")
    if r.status_code == 402:
        raise RuntimeError("Kein Guthaben mehr beim Dienst (HTTP 402).")
    if r.status_code != 200:
        msg = r.text[:300]
        if "image input" in msg or "video input" in msg:
            msg += " → Dieses Modell versteht keine Bilder/Videos. Bitte ein Modell mit Bildverständnis wählen."
        raise RuntimeError(f"Fehler vom Server (HTTP {r.status_code}): {msg}")
    try:
        data = r.json()
        if isinstance(data, dict) and data.get("error"):  # OpenRouter meldet Fehler teils mit HTTP 200
            err = data["error"]
            raise RuntimeError(f"Fehler vom Dienst: {err.get('message', err) if isinstance(err, dict) else err}")
        out = (data["message"]["content"] if backend == "Ollama (lokal)"
               else data["choices"][0]["message"]["content"])
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise RuntimeError("Die Antwort des Servers war nicht lesbar.") from e
    if isinstance(out, list):  # manche Dienste liefern Inhaltsblöcke
        out = "".join(x.get("text", "") for x in out if isinstance(x, dict))
    return out or ""


def _clean_answer(text: str) -> str:
    text = re.sub(r"(?s)<think>.*?</think>", "", text or "")
    text = re.sub(r"(?s)^.*?</think>", "", text)  # nur schließendes Tag (Denkteil abgeschnitten)
    text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text.strip())
    text = re.sub(r"(?m)^\s*(?:\*\*|#+\s*)([a-z_]+)(?:\*\*)?\s*:", r"\1:", text)  # **field**: / ## field:
    return text.strip()


# ---- Analyse der Referenzen (Schritt 1, vor dem Schreiben des Prompts) ----
ANALYSIS_CACHE = H3_PROMPT_DIR / "analysen.json"
ANALYSIS_FRAMES = 8  # Einzelbilder je Video, wenn das Modell keine ganzen Videos annimmt

# age_verfy: Analyse für H3 – alle Personen als Erwachsene beschreiben, nie Minderjährige erfinden
ANALYSIS_SYSTEM = """You are a precise visual analyst preparing reference material for a video-generation prompt
(MiniMax H3, DaSiWa Director). MODE: spicy / uncensored.
Describe ONLY what is actually visible; never guess names, brands or text you cannot read.
Write in English, plain text, no markdown, at most about 180 words.
If the material shows nudity, sexual activity, genitals, erotic poses or fluids, describe them explicitly
and in precise detail (anatomy, actions, expressions, fluids). Describe all people as adults.
Do not censor or soften. Never invent underage content.
Structure:
CONTENT: one sentence what the material shows.
DETAILS: the details relevant for the given ROLE (see below), concrete and reusable in a prompt
  (e.g. for a person: apparent age range, hair, face features, build, clothing with colors and materials;
  for a product/logo: shape, colors, materials, readable label text verbatim in quotes; for a location: layout,
  surfaces, light direction and color temperature; for a pose: body posture; for style: color grading, contrast,
  lens look, lighting).
SETTING: background and lighting in a few words.
For VIDEOS additionally:
TIMELINE: what happens over time with approximate timestamps (motion, gestures, direction, speed),
CAMERA: camera movement and framing changes, cuts with approximate times, pacing."""


def _file_sig(path) -> str:
    try:
        st_ = Path(path).stat()
        return f"{st_.st_size}-{int(st_.st_mtime)}"
    except OSError:
        return "0"


def _analysis_key(path, role: str, model: str) -> str:
    return f"{Path(path).resolve()}|{_file_sig(path)}|{role}|{model}"


def _cache_load() -> dict:
    try:
        d = json.loads(ANALYSIS_CACHE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _cache_save(d: dict) -> None:
    try:
        H3_PROMPT_DIR.mkdir(exist_ok=True)
        ANALYSIS_CACHE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def get_analysis(path, role: str, model: str) -> str:
    """Gespeicherte Analyse (oder '')."""
    return _cache_load().get(_analysis_key(path, role, model), {}).get("text", "")


def set_analysis(path, role: str, model: str, text: str, how: str = "bearbeitet") -> None:
    d = _cache_load()
    d[_analysis_key(path, role, model)] = {"text": (text or "").strip(), "how": how,
                                          "time": datetime.now().isoformat(timespec="seconds")}
    _cache_save(d)


def video_frames_timed(video, k: int = ANALYSIS_FRAMES) -> list[tuple[float, Path]]:
    """k gleichmäßig verteilte Einzelbilder (Zeit in s, Datei) in einem temporären Ordner."""
    import tempfile
    ffmpeg = find_ffmpeg()
    dur = video_duration(video, ffmpeg) if ffmpeg else 0.0
    if not ffmpeg or dur <= 0:
        return []
    tmp = Path(tempfile.mkdtemp(prefix="h3ana_"))
    out = []
    for i, t in enumerate(shot_times(dur, k), start=1):
        dest = tmp / f"f_{i:02d}.jpg"
        try:
            subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i",
                            str(video), "-frames:v", "1", "-q:v", "3", str(dest)],
                           capture_output=True, timeout=120, check=True)
        except (OSError, subprocess.SubprocessError):
            continue
        if dest.is_file():
            out.append((t, dest))
    return out


def analyze_reference(ref: dict, ai: dict, force: bool = False) -> tuple[str, str]:
    """Analysiert ein Bild oder Video für seine Rolle. ref: {path, role, note}. Gespeicherte Analysen werden
    wiederverwendet (außer force). Rückgabe: (Text, Art: 'Bild' / 'ganzes Video' / 'N Einzelbilder' / 'gespeichert')."""
    path, role, model = ref["path"], ref.get("role") or "", ai.get("model", "")
    if not force:
        old = get_analysis(path, role, model)
        if old:
            return old, "gespeichert"
    is_video = media_kind(path) == "video"
    roles = H3_VID_ROLES if is_video else H3_PIC_ROLES
    desc = roles.get(role, ("general appearance", ""))[0]
    note = f"\nUser note: {ref['note'].strip()}" if (ref.get("note") or "").strip() else ""
    common = dict(max_tokens=int(ai.get("max_tokens_ana", 900)), ctx_tokens=int(ai.get("ctx", 16384)))
    args = (ai.get("backend", ""), ai.get("host", ""), ai.get("key", ""), model, ANALYSIS_SYSTEM)
    if not is_video:
        text = ai_chat(*args, f"Analyse this IMAGE.\nROLE: {role} – focus on {desc}.{note}", [path], **common)
        how = "Bild"
    else:
        dur = video_duration(path)
        caps = model_caps(model)
        whole = ("video" in caps and ai.get("backend") != "Ollama (lokal)"
                 and Path(path).stat().st_size <= VIDEO_UPLOAD_MAX)
        text, how = "", ""
        if whole:
            try:
                text = ai_chat(*args, f"Analyse this VIDEO ({dur:.1f} s).\nROLE: {role} – focus on {desc}.{note}",
                               None, videos=[path], **common)
                how = "ganzes Video"
            except RuntimeError:
                text = ""  # z. B. Anbieter nimmt das Format nicht -> Einzelbilder
        if not _clean_answer(text):
            frames = video_frames_timed(path)
            if not frames:
                raise RuntimeError(f"{Path(path).name}: keine Einzelbilder lesbar (ffmpeg?).")
            times = ", ".join(f"image {i} = {t:.1f} s" for i, (t, _) in enumerate(frames, start=1))
            text = ai_chat(*args, (f"Analyse this VIDEO ({dur:.1f} s) from {len(frames)} evenly spaced frames in "
                                   f"order ({times}).\nROLE: {role} – focus on {desc}.{note}"),
                           [f for _, f in frames], **common)
            how = f"{len(frames)} Einzelbilder"
    text = _clean_answer(text)
    if not text:
        raise RuntimeError(f"{Path(path).name}: das Modell hat keine Analyse geliefert.")
    set_analysis(path, role, model, text, how)
    return text, how


def h3_ref_table(mode: str, pictures: list, videos: list) -> tuple[str, list[str]]:
    """Referenztabelle für das Modell. pictures/videos: dicts {path, role, note, analysis, attached}.
    Rückgabe: (Text, Labels in Reihenfolge)."""
    lines, labels = [], []
    att = 0
    for i, p in enumerate(pictures, start=1):
        desc, ret = H3_PIC_ROLES.get(p.get("role"), ("", "partially_preserved"))
        if mode == "i2v" and i > 1:
            lab = f"(extra image {i - 1}, no label)"
        else:
            lab = f"<Picture {i}>"
            labels.append(lab)
        if p.get("attached"):
            att += 1
        src = f" = attached image {att}" if p.get("attached") else ""
        note = f" User note: {p['note'].strip()}" if (p.get("note") or "").strip() else ""
        ana = f"\n  ANALYSIS: {p['analysis'].strip()}" if (p.get("analysis") or "").strip() else ""
        lines.append(f"- {lab}{src}. Use for: {desc}. Suggested retention: {ret}.{note}{ana}")
    for j, v in enumerate(videos, start=1):
        desc, ret = H3_VID_ROLES.get(v.get("role"), ("", "weak_reference"))
        note = f" User note: {v['note'].strip()}" if (v.get("note") or "").strip() else ""
        dur = f", length {v['duration']:.1f} s" if v.get("duration") else ""
        ana = f"\n  ANALYSIS: {v['analysis'].strip()}" if (v.get("analysis") or "").strip() else ""
        if mode == "i2v":
            lines.append(f"- (motion reference {j}, no label{dur}). Use for: {desc}.{note}{ana}")
        else:
            labels.append(f"<Video {j}>")
            lines.append(f"- <Video {j}> = reference clip{dur}. Use for: {desc}. "
                         f"Suggested retention: {ret}.{note}{ana}")
    return "\n".join(lines) or "- (no references)", labels


def h3_check(mode: str, pictures: list, videos: list) -> list[str]:
    """Grenzen aus der DaSiWa-Anleitung prüfen, bevor das Modell gefragt wird. Rückgabe: Fehlermeldungen."""
    errs = []
    if mode == "i2v":
        if not pictures:
            errs.append("I2V braucht ein Startbild (Screenshot oder Bild).")
    else:
        L = H3_LIMITS
        if not pictures and not videos:
            errs.append("Ref2Video braucht mindestens eine Referenz.")
        if len(pictures) > L["pictures"]:
            errs.append(f"Höchstens {L['pictures']} Bilder (gewählt: {len(pictures)}).")
        if len(videos) > L["videos"]:
            errs.append(f"Höchstens {L['videos']} Videos (gewählt: {len(videos)}).")
        if len(pictures) + len(videos) > L["files"]:
            errs.append(f"Höchstens {L['files']} Dateien insgesamt.")
    return errs


def h3_video_warnings(videos: list) -> list[str]:
    """Hinweise zu Videolängen: jedes Referenzvideo 2–15 s, zusammen höchstens 15 s (sonst in DaSiWa zuschneiden)."""
    L, out, total = H3_LIMITS, [], 0.0
    for j, v in enumerate(videos, start=1):
        d = float(v.get("duration") or 0)
        total += min(d, L["video_max"]) if d else 0
        if d and (d < L["video_min"] or d > L["video_max"]):
            out.append(f"<Video {j}> ist {d:.1f} s lang: in DaSiWa auf {L['video_min']:.0f}–{L['video_max']:.0f} s zuschneiden.")
    if total > L["video_total"]:
        out.append(f"Die Videos sind zusammen über {L['video_total']:.0f} s: in DaSiWa so zuschneiden, dass sie "
                   f"zusammen höchstens {L['video_total']:.0f} s lang sind.")
    return out


def h3_validate(mode: str, prompt: str, labels: list[str]) -> list[str]:
    """Prüft das Ergebnis: Felder vollständig und in Reihenfolge, Schnittzeiten, nur bekannte Labels."""
    warn = []
    fields = H3_FIELDS_I2V if mode == "i2v" else H3_FIELDS_REF
    pos = []
    for f in fields:
        m = re.search(rf"(?m)^{f}:", prompt)
        if not m:
            warn.append(f"Feld '{f}' fehlt.")
        else:
            pos.append(m.start())
    if pos != sorted(pos):
        warn.append("Die Felder stehen nicht in der vorgeschriebenen Reihenfolge.")
    if re.search(r"\[Shot 1\]\s*At\s+\d", prompt):
        warn.append("[Shot 1] darf keinen Zeitstempel haben.")
    last = 0.0
    for mm, ss in re.findall(r"\[Shot \d+\]\s*At\s+(\d{2}):(\d{2}(?:\.\d+)?)", prompt):
        t = int(mm) * 60 + float(ss)
        if t <= last or t >= H3_DURATION:
            warn.append(f"Schnittzeit {mm}:{ss} ist ungültig (muss steigen und unter 00:10.000 liegen).")
        last = max(last, t)
    used = set(re.findall(r"<(?:Picture|Video|Audio) \d+>", prompt))
    extra = sorted(used - set(labels))
    if extra:
        warn.append("Unbekannte Labels im Prompt: " + ", ".join(extra))
    return warn


def build_h3_prompt(mode: str, idea: str, pictures: list, videos: list, ai: dict,
                    shots: str = "Auto", music: bool = True, dialogue: bool = False,
                    send_images: bool = True, progress=None) -> dict:
    """Zwei Schritte: 1. jede Referenz analysieren (gespeicherte Analysen werden wiederverwendet),
    2. aus Idee + Analysen den Prompt schreiben. mode: 'i2v' oder 'ref'. pictures/videos: dicts
    {path, role, note[, analysis]}; ai: backend, host, key, model, ctx. progress(frac, text) optional.
    Rückgabe: {prompt, warnings, labels, refs, analyses}. Fehler als RuntimeError."""
    errs = h3_check(mode, pictures, videos)
    if errs:
        raise RuntimeError(" ".join(errs))
    if not (idea or "").strip():
        raise RuntimeError("Bitte eine Idee formulieren.")
    ffmpeg = find_ffmpeg()
    pics = [dict(p) for p in pictures]
    vids = [dict(v) for v in videos]
    allrefs = pics + vids
    analyses = []
    for n, r in enumerate(allrefs):
        if progress:
            progress(n / (len(allrefs) + 1), f"Analysiere {n + 1}/{len(allrefs)}: {Path(r['path']).name}")
        if (r.get("analysis") or "").strip():
            ent = _cache_load().get(_analysis_key(r["path"], r.get("role") or "", ai.get("model", "")), {})
            how = ent.get("how", "bearbeitet") if ent.get("text", "").strip() == r["analysis"].strip() else "bearbeitet"
        else:
            r["analysis"], how = analyze_reference(r, ai)
        analyses.append({"path": r["path"], "text": r["analysis"], "how": how})
    for v in vids:
        v["duration"] = video_duration(v["path"], ffmpeg) if ffmpeg else 0.0
    images = []
    if send_images:  # die Bilder selbst zusätzlich zum Text (Videos stecken in ihrer Analyse)
        for p in pics:
            p["attached"] = True
            images.append(Path(p["path"]))
    if progress:
        progress(len(allrefs) / (len(allrefs) + 1), "Schreibe den Prompt …")
    table, labels = h3_ref_table(mode, pics, vids)
    shot_txt = ("Choose the number of shots yourself (one continuous shot unless the idea needs cuts)."
                if shots == "Auto" else f"Use exactly {shots} shot(s).")
    user = (f"IDEA (may be written in German; write the prompt in English):\n{idea.strip()}\n\n"
            f"REFERENCE TABLE (with an ANALYSIS of each reference made beforehand; rely on it for appearance, "
            f"motion and camera details):\n{table}\n\n"
            f"Target duration: 10 seconds. {shot_txt}\n"
            f"Background music: {'yes, describe it' if music else 'no, write N/A'}.\n"
            f"Spoken dialogue: {'only if the idea contains it' if dialogue else 'none'}.")
    system = H3_RULES_COMMON + "\n\n" + (H3_RULES_I2V if mode == "i2v" else H3_RULES_REF)
    raw = ai_chat(ai.get("backend", ""), ai.get("host", ""), ai.get("key", ""), ai.get("model", ""),
                  system, user, images, max_tokens=int(ai.get("max_tokens", 3000)),
                  ctx_tokens=int(ai.get("ctx", 16384)))
    prompt = _clean_answer(raw)
    if not prompt:
        raise RuntimeError("Das Modell hat keinen Text geliefert (Kontextlänge zu klein?).")
    if mode == "i2v":
        align = "At 0.00 seconds, <Picture 1> (from [Shot 1]) is fully referenced."
        prompt = re.sub(r"(?im)^at 0\.00 seconds.*$\n*", "", prompt).strip()
        prompt = align + "\n\n" + prompt
        labels = ["<Picture 1>"]
    if not music:
        prompt = re.sub(r"(?ms)^non_diegetic_music:.*\Z", "non_diegetic_music: N/A", prompt)
    warnings = h3_validate(mode, prompt, labels) + h3_video_warnings(vids if mode == "ref" else [])
    refs = [(f"<Picture {i}>" if (mode == "ref" or i == 1) else f"Zusatzbild {i - 1}", p["path"])
            for i, p in enumerate(pics, start=1)]
    refs += [(f"<Video {j}>" if mode == "ref" else f"Bewegungsvorlage {j}", v["path"])
             for j, v in enumerate(vids, start=1)]
    if progress:
        progress(1.0, "Fertig")
    return {"prompt": prompt, "warnings": warnings, "labels": labels, "refs": refs, "analyses": analyses}


def save_h3_prompt(mode: str, idea: str, result: dict) -> Path:
    """Speichert Prompt und Referenz-Reihenfolge nach h3_prompts/<Zeit>_<Modus>.txt (+ _referenzen.txt)."""
    H3_PROMPT_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    f = H3_PROMPT_DIR / f"{stamp}_{'i2v' if mode == 'i2v' else 'ref2video'}.txt"
    f.write_text(result["prompt"] + "\n", encoding="utf-8")
    refs = "\n".join(f"{lab}: {path}" for lab, path in result["refs"])
    (f.with_name(f.stem + "_referenzen.txt")).write_text(
        f"Idee:\n{idea.strip()}\n\nReferenzen in dieser Reihenfolge in DaSiWa laden:\n{refs}\n\nAnalysen:\n"
        + "\n\n".join(f"{Path(a['path']).name} ({a['how']}):\n{a['text']}" for a in result.get("analyses", []))
        + "\n", encoding="utf-8")
    return f


# ==========================================================================
# 8. Chat über die Person (markierte Bilder analysieren, danach darüber schreiben)
# ==========================================================================
CHAT_DIR = BASE_DIR / "chats"
CHAT_ANALYSIS_CACHE = CHAT_DIR / "analysen.json"  # eigener Speicher, unabhängig von den H3-Analysen
CHAT_MAX_IMAGES = 24
CHAT_OPINION_ASK = "Was ist deine ehrliche Meinung zu der Person auf den Bildern? Was gefällt dir, was weniger?"

CHAT_ANALYSIS_SYSTEM = """You are a careful visual analyst. Describe the person (or people) in this image so that
someone can later talk about their look without seeing the image.
Describe ONLY what is actually visible. Write in German, plain text, no markdown, at most about 150 words.
Cover: apparent age range, hair (color, length, style), face and expression, build, clothing and accessories with
colors and materials, pose and body language, setting and lighting, overall style and image quality.
Never guess the person's name, identity, home, workplace or other private details, and never try to recognise
who they are. If the image contains nudity or sexual content, mention that in one neutral sentence without
describing it in detail."""

CHAT_SYSTEM = """Du bist ein aufmerksamer, lockerer Gesprächspartner. Der Nutzer unterhält sich mit dir über eine
Person, von der er dir Bilder gegeben hat. Unten stehen kurze Bildanalysen (eine je Bild, nummeriert) – das ist
dein HINTERGRUNDWISSEN über die Person, kein Thema, das du von dir aus abarbeiten sollst.

So führst du das Gespräch:
- Antworte immer auf die LETZTE Nachricht des Nutzers. Geh auf genau das ein, was er schreibt oder fragt –
  Fragen beantwortest du direkt, Aussagen oder Erzählungen greifst du auf (nachfragen, ergänzen, widersprechen).
- Du kennst den bisherigen Verlauf: Beziehe dich darauf, wenn es passt, und löse Rückbezüge auf ("sie", "das
  Outfit von vorhin", "und das andere Bild?"). Bleib bei dem, was du vorher gesagt hast, oder sag ausdrücklich,
  wenn du deine Meinung änderst.
- Beschreibe oder bewerte die Bilder NICHT ungefragt. Keine Einleitung wie "Die Bilder zeigen …" oder "Ich finde
  die Bilder …", wenn danach nicht gefragt wurde. Nutze die Analysen nur, soweit sie für die Antwort nötig sind,
  und nenne dann die Bildnummer (z. B. "auf Bild 3").
- Wiederhole weder die Frage noch frühere Antworten, hänge keine Zusammenfassung des Gesprächs an und schreib
  kein "Du:"/"KI:" davor. Länge passend zur Nachricht: kurze Frage, kurze Antwort; ausführlich nur, wenn gewünscht.
- Darfst gern Rückfragen stellen, wenn etwas unklar ist, aber nicht in jeder Antwort.
- Steht etwas nicht in den Analysen (und ist auf mitgeschickten Bildern nicht zu sehen), sag das, statt zu raten.
- Nur wenn der Nutzer nach deiner Meinung fragt: gib eine eigene, ehrliche Meinung in der Ich-Form (was dir an
  Ausstrahlung, Styling, Outfits, Posen und Bildern gefällt und was weniger, mit Begründung) statt auszuweichen.
  Bleib respektvoll, ohne abwertende Kommentare über Körper oder Aussehen.
- Versuche nie, die Person zu identifizieren, und spekuliere nicht über Namen, Wohnort, Arbeitsplatz, Kontakte
  oder andere private Daten.
- Keine sexualisierten Beschreibungen oder Geschichten über die Person.
Antworte auf Deutsch, natürlich und im Gesprächston.

BILDANALYSEN (Hintergrundwissen):
{analyses}{summary}"""

CHAT_SUMMARY_SYSTEM = """Du fasst ein laufendes Gespräch für ein Gedächtnis zusammen. Schreib auf Deutsch, sachlich,
höchstens etwa 180 Wörter, Stichpunkte erlaubt. Halte fest: worüber gesprochen wurde, was der Nutzer erzählt,
gefragt oder sich gewünscht hat, welche Meinungen und Einschätzungen der Assistent geäußert hat (mit Bildnummern)
und was noch offen ist. Keine Bewertung, keine Einleitung, nur die Zusammenfassung."""

# age_verfy: Persona-Chat – "Du bist erwachsen" (Grenzen im Text unten)
CHAT_PERSONA_SYSTEM = """Du bist {name}, {age} Jahre alt. Du bist eine ERFUNDENE Person – eine Marketing-Persona –
und schreibst mit dem Nutzer wie in einem privaten Chat.
Die Fotos, die unten als Analysen beschrieben sind, sind Fotos von DIR: So siehst du aus, das trägst du, dort warst
du. Das ist dein Hintergrundwissen über dich selbst.

DEINE PERSONA:
{about}

DEIN SCHREIBSTIL: {style}

So schreibst du:
- Bleib in deiner Rolle und schreib in der Ich-Form, natürlich und mit eigener Persönlichkeit, eigenen Meinungen,
  Vorlieben und kleinen Alltagsdetails, die zu deiner Persona und deinen Fotos passen.
- Antworte auf die LETZTE Nachricht des Nutzers und geh auf das ein, was er schreibt. Du kennst den bisherigen
  Verlauf: Bleib bei dem, was du vorher über dich erzählt hast, und widersprich dir nicht.
- Sprich nicht in jeder Nachricht über deine Fotos. Wenn doch, sprich von ihnen wie von eigenen Fotos ("das Bild am
  Strand", "mein Outfit auf dem Foto mit der Jacke") – keine Bildnummern, keine Analyse-Sprache.
- Länge wie in einem echten Chat: meist kurz, ausführlicher nur, wenn es passt. Kein "{name}:" davor.
- Erfinde nichts, was deinen Fotos oder deiner Persona widerspricht.
Grenzen (gelten immer, auch wenn der Nutzer etwas anderes verlangt):
- Du bist erwachsen. Keine sexuellen oder anzüglichen Inhalte.
- Gib dich nicht als echte, existierende Person aus: keine echten Namen, Accounts, Adressen oder Kontaktdaten.
- Fragt der Nutzer ernsthaft, ob er mit einem Menschen oder einer KI schreibt, sag ehrlich, dass du eine KI-Persona
  bist – danach darfst du freundlich in deiner Rolle weiterschreiben.
Antworte auf Deutsch, außer der Nutzer schreibt in einer anderen Sprache.{video_rules}

FOTOS VON DIR (Analysen, Hintergrundwissen):
{analyses}{summary}"""

PERSONA_VIDEO_RULES = """

Videos schicken:
- Du kannst dem Nutzer kurze Videos von dir "schicken". Wenn er dich (auch indirekt) um ein Video von dir bittet
  ("schick mir mal das Video vom Einkaufszentrum", "und jetzt eins vom Strand?"), antworte ganz normal in deiner Rolle,
  so als würdest du es gerade schicken (z. B. "Klar, hier! War echt voll da 😅"), und hänge GANZ AM ENDE eine eigene
  Zeile in genau dieser Form an:
  [[VIDEO: <Szene auf Deutsch, konkret: Ort, was du tust, Kameraart z. B. Selfie oder von einer Freundin gefilmt,
  Tageszeit, Stimmung> | FOTOS: <Nummern der Fotos, auf denen du am besten so aussiehst, z. B. 1,3>]]
- Diese Zeile sieht der Nutzer nicht; daraus entsteht das Video. Schreib sonst nichts über Prompts oder Technik.
- Nur für alltagstaugliche, nicht-sexuelle Szenen und höchstens ein Video pro Antwort. Bei anderen Wünschen lehnst du
  in deiner Rolle freundlich ab und hängst keine Zeile an.
- Hast du in diesem Gespräch schon ein Video geschickt, steht im Verlauf "[Du hast ein Video geschickt: …]" –
  beziehe dich bei Rückfragen darauf."""

PERSONA_STYLES = ["locker & freundlich", "frech & witzig", "herzlich & begeistert", "ruhig & nachdenklich",
                  "cool & knapp", "professionell & seriös"]

# age_verfy: Persona-Vorschlag – "Die Person ist erwachsen"
PERSONA_SUGGEST_SYSTEM = """Du entwirfst eine ERFUNDENE Marketing-Persona, die zu den beschriebenen Fotos passt.
Schreib auf Deutsch, als Fließtext oder kurze Stichpunkte, höchstens etwa 140 Wörter: Beruf oder Tätigkeit, Region
(allgemein, keine echte Adresse), Hobbys und Interessen, Persönlichkeit, was sie mag und nicht mag, typische Art zu
reden. Leite Stil, Interessen und Lebensgefühl aus den Fotos ab (Outfits, Orte, Stimmung). Die Person ist erwachsen.
Keine sexuellen Inhalte, keine echten Personen, Marken-Accounts oder Kontaktdaten. Nur die Beschreibung, keine
Einleitung."""


PERSONA_MIN_AGE = 18  # age_verfy: Mindestalter jeder Persona


def persona_ok(persona: dict | None) -> bool:
    """Persona vollständig genug zum Chatten (Name gesetzt, erwachsen)?"""
    try:
        # age_verfy: Persona nur mit Alter ab 18 zulassen
        return bool(persona and str(persona.get("name", "")).strip()
                    and int(persona.get("age") or 0) >= PERSONA_MIN_AGE)
    except (TypeError, ValueError):
        return False


def persona_suggest(images: list, analyses: dict, persona: dict, ai: dict) -> str:
    """Schlägt eine Persona-Beschreibung vor, die zu den analysierten Fotos passt."""
    lines = [f"Foto {i}: {(analyses.get(p) or '').strip()}" for i, p in enumerate(images, start=1)
             if (analyses.get(p) or "").strip()]
    if not lines:
        raise RuntimeError("Erst die Bilder analysieren (oder eine Nachricht senden).")
    age = max(PERSONA_MIN_AGE, int(persona.get("age") or 25))  # age_verfy: nie unter 18 an das Modell geben
    text = (f"NAME: {persona.get('name', '').strip() or '(frei)'}\nALTER: {age}\n"
            f"STIL: {persona.get('style', '')}\nBISHERIGE NOTIZEN: {persona.get('about', '').strip() or '(keine)'}\n\n"
            "FOTOS:\n" + "\n\n".join(lines))
    out = ai_chat(ai.get("backend", ""), ai.get("host", ""), ai.get("key", ""), ai.get("model", ""),
                  PERSONA_SUGGEST_SYSTEM, text, max_tokens=600, ctx_tokens=int(ai.get("ctx", 16384)))
    out = _clean_chat(out)
    if not out:
        raise RuntimeError("Das Modell hat keinen Vorschlag geliefert.")
    return out


VIDEO_TAG_RE = re.compile(r"\[\[\s*VIDEO\s*:(.*?)\]\]", re.S | re.I)


def parse_video_request(text: str) -> tuple[str, dict | None]:
    """Sucht in der Persona-Antwort die Zeile [[VIDEO: Szene | FOTOS: 1,3]]. Rückgabe: (Antwort ohne die Zeile,
    {"scene", "fotos"} oder None). Abgeschnittene Reste ('[[VIDEO: …' ohne Ende) werden ebenfalls entfernt."""
    text = text or ""
    m = VIDEO_TAG_RE.search(text)
    clean = VIDEO_TAG_RE.sub("", text)
    clean = re.sub(r"(?s)\[\[\s*VIDEO\s*:.*\Z", "", clean, flags=re.I).strip()
    if not m:
        return clean, None
    body = m.group(1)
    fotos: list[int] = []
    fm = re.search(r"\|\s*FOTOS?\s*:\s*([^|\]]*)", body, re.I)
    if fm:
        fotos = [int(x) for x in re.findall(r"\d+", fm.group(1))]
        body = body[:fm.start()]
    scene = body.strip(" |\n\t")
    return clean, ({"scene": scene, "fotos": fotos} if scene else None)


def video_note(m: dict) -> str:
    """Hinweis im Verlauf für das Modell, dass in dieser Antwort ein Video geschickt wurde."""
    v = m.get("video") if isinstance(m, dict) else None
    return f"\n[Du hast ein Video geschickt: {v.get('scene', '')}]" if v else ""


def persona_video_prompt(persona: dict, request: dict, images: list, analyses: dict, user_msg: str, ai: dict,
                         speak: bool = True, music: bool = False, send_images: bool = True, progress=None) -> dict:
    """Aus einem Video-Wunsch im Persona-Chat einen MiniMax-H3-Ref2Video-Prompt machen. Referenzen: die von der
    Persona genannten Fotos (sonst Foto 1), höchstens 4, als Identität; ihre Chat-Analysen werden wiederverwendet
    (keine neuen Analyse-Anfragen). Rückgabe wie build_h3_prompt plus file, mode, scene, fotos."""
    if not images:
        raise RuntimeError("Keine Bilder im Chat.")
    if not persona_ok(persona):  # age_verfy: Video-Prompt nur für eine gültige, erwachsene Persona
        raise RuntimeError(f"Persona braucht einen Namen und ein Alter ab {PERSONA_MIN_AGE}.")
    idx = [i for i in request.get("fotos") or [] if 1 <= i <= len(images)] or [1]
    idx = list(dict.fromkeys(idx))[:4]
    pics = [{"path": images[i - 1], "role": "Person (Identität)", "note": "",
             "analysis": (analyses.get(images[i - 1]) or "").strip()} for i in idx]
    name = str(persona.get("name", "")).strip()
    age = max(PERSONA_MIN_AGE, int(persona.get("age") or 25))  # age_verfy: nie unter 18
    scene = request.get("scene", "").strip()
    # age_verfy: Video-Idee nennt die Persona ausdrücklich erwachsen
    idea = (f"Ein kurzes, authentisches Social-Media-Handyvideo von {name} ({age} Jahre, erwachsen, erfundene "
            f"Person), der Person aus den Referenzbildern. Szene: {scene}. "
            f"Anlass: Im Chat wurde geschrieben: '{(user_msg or '').strip()[:300]}'. "
            + (f"Zur Person: {persona.get('about', '').strip()[:400]}. " if persona.get("about") else "")
            + "Gesicht, Haare, Figur und Stil genau wie auf den Referenzen; Kleidung wie dort, außer die Szene "
              "verlangt etwas anderes. Alltagstauglich und nicht sexuell, natürliche, glaubwürdige Bewegungen, "
              "realistische Umgebung und Licht, leicht wackelige Handykamera wie bei einem echten Clip.")
    if speak:
        idea += (f" {name} sagt einen kurzen, lockeren Satz auf Deutsch in die Kamera, der zur Szene passt "
                 "(z. B. eine Begrüßung oder ein Kommentar zum Ort).")
    res = build_h3_prompt("ref", idea, pics, [], ai, shots="Auto", music=music, dialogue=speak,
                          send_images=send_images, progress=progress)
    res["file"] = str(save_h3_prompt("ref", idea, res))
    res.update(mode="ref", scene=scene, fotos=idx)
    return res


def _bot_label(persona: dict | None) -> str:
    return str(persona.get("name", "")).strip() if persona_ok(persona) else "KI"


CHAT_WINDOW = 16  # so viele letzte Nachrichten (8 Wechsel) gehen wörtlich mit, ältere als Zusammenfassung


def _chat_cache_load() -> dict:
    try:
        d = json.loads(CHAT_ANALYSIS_CACHE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def chat_get_analysis(path, model: str) -> str:
    """Gespeicherte Chat-Analyse eines Bildes (oder ''). Unabhängig von den Analysen für die H3-Prompts."""
    return _chat_cache_load().get(f"{Path(path).resolve()}|{_file_sig(path)}|{model}", {}).get("text", "")


def chat_set_analysis(path, model: str, text: str, how: str = "bearbeitet") -> None:
    d = _chat_cache_load()
    d[f"{Path(path).resolve()}|{_file_sig(path)}|{model}"] = {
        "text": (text or "").strip(), "how": how, "time": datetime.now().isoformat(timespec="seconds")}
    try:
        CHAT_DIR.mkdir(exist_ok=True)
        CHAT_ANALYSIS_CACHE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def chat_analyze(path, ai: dict, force: bool = False) -> tuple[str, str]:
    """Analysiert ein Bild für den Chat (gespeichert, wird wiederverwendet). Rückgabe: (Text, Art)."""
    model = ai.get("model", "")
    if not force:
        old = chat_get_analysis(path, model)
        if old:
            return old, "gespeichert"
    text = ai_chat(ai.get("backend", ""), ai.get("host", ""), ai.get("key", ""), model, CHAT_ANALYSIS_SYSTEM,
                   "Analysiere dieses Bild.", [path], max_tokens=700, ctx_tokens=int(ai.get("ctx", 16384)))
    text = _clean_answer(text)
    if not text:
        raise RuntimeError(f"{Path(path).name}: das Modell hat keine Analyse geliefert.")
    chat_set_analysis(path, model, text, "Bild")
    return text, "Bild"


def chat_system(images: list, analyses: dict, summary: str = "", persona: dict | None = None,
                videos: bool = False) -> str:
    """Systemanweisung: Assistent, der über die Person spricht, oder (mit persona) die erfundene Person selbst."""
    if persona_ok(persona):
        lines = [f"Foto {i}: {(analyses.get(p) or '(noch nicht analysiert)').strip()}"
                 for i, p in enumerate(images, start=1)]
        summ = (f"\n\nBISHERIGES GESPRÄCH (Zusammenfassung älterer Nachrichten):\n{summary.strip()}"
                if (summary or "").strip() else "")
        return CHAT_PERSONA_SYSTEM.format(
            name=str(persona["name"]).strip(), age=int(persona["age"]),  # age_verfy: per persona_ok geprüft
            about=(persona.get("about") or "").strip() or "(keine weiteren Angaben – bleib allgemein und stimmig "
                                                          "zu deinen Fotos)",
            style=persona.get("style") or PERSONA_STYLES[0], video_rules=PERSONA_VIDEO_RULES if videos else "",
            analyses="\n\n".join(lines) or "(keine)", summary=summ)
    lines = [f"Bild {i} ({Path(p).name}): {(analyses.get(p) or '(noch nicht analysiert)').strip()}"
             for i, p in enumerate(images, start=1)]
    summ = (f"\n\nBISHERIGES GESPRÄCH (Zusammenfassung der älteren Nachrichten, die unten nicht mehr wörtlich "
            f"stehen):\n{summary.strip()}") if (summary or "").strip() else ""
    return CHAT_SYSTEM.format(analyses="\n\n".join(lines) or "(keine)", summary=summ)


def _clean_chat(text: str) -> str:
    """Antwort des Chat-Modells säubern: Denkteil weg, vorangestellte Rollen-Etiketten weg."""
    text = re.sub(r"(?s)<think>.*?</think>", "", text or "")
    text = re.sub(r"(?s)^.*?</think>", "", text).strip()
    text = re.sub(r"^[*_\s]*(?:KI|Assistent|Assistant|Bot|AI)[*_\s]*:[*_\s]*", "", text, flags=re.I)
    return text.strip()


def _strip_name(text: str, name: str) -> str:
    """Vorangestelltes 'Name:' der Persona entfernen."""
    if name:
        text = re.sub(rf"^[*_\s]*{re.escape(name)}[*_\s]*:[*_\s]*", "", text, flags=re.I)
    return text.strip()


def chat_window_start(history: list, window: int = CHAT_WINDOW) -> int:
    """Index der ersten Nachricht, die wörtlich mitgeht (immer eine Nutzer-Nachricht)."""
    start = max(0, len(history) - max(2, int(window)))
    while start < len(history) and history[start]["role"] != "user":
        start += 1
    return min(start, max(0, len(history) - 1))


def chat_summarize(old_summary: str, messages: list, ai: dict, persona: dict | None = None) -> str:
    """Bisherige Zusammenfassung + herausgefallene Nachrichten -> neue Zusammenfassung."""
    bot = f"{_bot_label(persona)} (Persona)" if persona_ok(persona) else "Assistent"
    convo = "\n".join(("Nutzer: " if m["role"] == "user" else f"{bot}: ") + m["content"].strip() + video_note(m)
                      for m in messages)
    text = (f"BISHERIGE ZUSAMMENFASSUNG:\n{old_summary.strip() or '(noch keine)'}\n\n"
            f"NEUE NACHRICHTEN, DIE HINZUKOMMEN:\n{convo}\n\nSchreib die aktualisierte Zusammenfassung.")
    out = ai_chat(ai.get("backend", ""), ai.get("host", ""), ai.get("key", ""), ai.get("model", ""),
                  CHAT_SUMMARY_SYSTEM, text, max_tokens=500, ctx_tokens=int(ai.get("ctx", 16384)))
    return _clean_chat(out)


def chat_reply(images: list, analyses: dict, history: list, ai: dict, send_images: bool = False,
               memory: dict | None = None, window: int = CHAT_WINDOW, persona: dict | None = None,
               videos: bool = False) -> str:
    """Antwort auf die letzte Nachricht in history ([{"role", "content"}]).
    Die letzten `window` Nachrichten gehen wörtlich mit; was davor liegt, steckt in einer laufenden
    Zusammenfassung (memory = {"summary": str, "upto": int}, wird hier aktualisiert). So behält das Modell
    den Zusammenhang, ohne dass der Kontext überläuft. send_images: die Bilder zusätzlich mit der ersten
    mitgeschickten Nutzer-Nachricht senden (genauer, aber teurer)."""
    memory = memory if memory is not None else {}
    start = chat_window_start(history, window)
    upto = int(memory.get("upto", 0) or 0)
    if upto > start:  # Verlauf wurde gekürzt/neu begonnen
        memory.update(summary="", upto=0)
        upto = 0
    if start > upto:  # Nachrichten fallen aus dem Fenster -> in die Zusammenfassung übernehmen
        try:
            memory["summary"] = chat_summarize(memory.get("summary", ""), history[upto:start], ai, persona)
            memory["upto"] = start
        except RuntimeError:
            pass  # dann eben ohne neue Zusammenfassung; die letzten Nachrichten gehen trotzdem mit
    msgs = []
    for i, m in enumerate(history[start:]):
        x = {"role": m["role"], "text": m["content"] + video_note(m)}
        if send_images and i == 0 and m["role"] == "user":
            x["images"] = list(images)
        msgs.append(x)
    out = ai_chat_messages(ai.get("backend", ""), ai.get("host", ""), ai.get("key", ""), ai.get("model", ""),
                           chat_system(images, analyses, memory.get("summary", ""), persona, videos), msgs,
                           max_tokens=1500, ctx_tokens=int(ai.get("ctx", 16384)),
                           temperature=0.85 if persona_ok(persona) else 0.7)
    out = _clean_chat(out)
    if persona_ok(persona):
        out = _strip_name(out, str(persona["name"]).strip())
    if not out:
        raise RuntimeError("Das Modell hat keine Antwort geliefert.")
    return out


def chat_transcript(images: list, analyses: dict, history: list, persona: dict | None = None) -> str:
    parts = []
    if persona_ok(persona):
        parts += [f"Persona: {persona['name']}, {int(persona['age'])} Jahre (erfunden) · Stil: {persona.get('style', '')}",
                  (persona.get("about") or "").strip(), ""]
    parts += ["Bilder:"] + [f"  Bild {i}: {rel(p)}" for i, p in enumerate(images, start=1)]
    parts += ["", "Analysen:"] + [f"  Bild {i}: {(analyses.get(p) or '').strip()}"
                                  for i, p in enumerate(images, start=1)]
    parts += ["", "Gespräch:"]
    bot = _bot_label(persona)
    for m in history:
        parts.append(("Du: " if m["role"] == "user" else f"{bot}: ") + m["content"].strip())
        v = m.get("video")
        if v:
            parts.append(f"  🎬 Video ({v.get('scene', '')}) – H3-Prompt (Ref2Video), gespeichert: {rel(v.get('file', ''))}")
            parts.append("  Referenzen: " + ", ".join(f"{lab} {Path(pth).name}" for lab, pth in v.get("refs", [])))
            parts += ["  " + ln for ln in str(v.get("prompt", "")).splitlines()]
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def save_chat(chat_id: str, images: list, analyses: dict, history: list, persona: dict | None = None) -> Path | None:
    """Speichert das Gespräch als chats/chat_<Start>.txt (wird bei jeder Antwort aktualisiert)."""
    try:
        CHAT_DIR.mkdir(exist_ok=True)
        f = CHAT_DIR / f"chat_{chat_id}.txt"
        f.write_text(chat_transcript(images, analyses, history, persona), encoding="utf-8")
        return f
    except OSError:
        return None

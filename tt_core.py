"""
tt_core.py – Kernlogik des Downloaders (ohne Streamlit-Abhängigkeit)

Abschnitte:
  1. Pfade & Einstellungen
  2. Medien auflisten, eigene Markierungen (👍 👎 ⭐), Filter
  3. TikTok-Cookies und Profil
  4. Download-Verlauf (nur Arbeitsspeicher)
  5. Downloads: TikTok (yt-dlp) und Cyberdrop/Turbo/Bunkr/Gelbooru (gallery-dl)
  6. Screenshots aus Videos (ffmpeg)

Alle relativen Pfade gelten relativ zum Ordner, in dem diese Datei liegt.
Es werden keine Bilder oder Videos an andere Dienste gesendet.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from functools import lru_cache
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
CORE_API = 27  # wird hochgezählt, wenn downloader.py neue Funktionen von tt_core.py braucht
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
    """Ordner früherer Versionen und Systemordner, die nie als Material oder Zielordner angezeigt werden."""
    return name in HIDDEN_DIRS or name in ("$RECYCLE.BIN", "System Volume Information")


def is_shots_dir(name: str) -> bool:
    """Screenshot-Ordner (<Ordner>_Screenshots): als Material ladbar, aber kein Download-Ziel."""
    return name.endswith(SHOTS_SUFFIX)

MARKS_FILE = "markierungen.json"  # deine 👍 👎 ⭐ je Ordner (einzige Datei, die das Tool zu Medien anlegt)

# Einstellungen früherer Versionen, die es nicht mehr gibt (werden beim Laden entfernt)
_OBSOLETE_SETTINGS = {"use_vision", "backend", "host", "model", "no_think", "ctx_tokens", "chat_ctx_tokens",
                      "frames", "min_score", "shots_per_video", "tags", "idea", "n_cand", "video_secs",
                      "best_source"}
_OBSOLETE_PREFIXES = ("ai_", "h3_", "chat_", "persona")  # u. a. gespeicherte Adressen und API-Keys der KI-Dienste


def _is_obsolete(key: str) -> bool:
    return key in _OBSOLETE_SETTINGS or key.startswith(_OBSOLETE_PREFIXES)


def read_json(path, strict: bool = False) -> dict:
    """Liest eine JSON-Datei; fehlt sie oder ist sie unlesbar, kommt {}.
    strict=True gehört vor jedes Speichern: Eine gesperrte Datei (OneDrive, Virenscanner) löst dann einen OSError
    aus, eine beschädigte wird als '<Name>.kaputt-<Zeit>' aufgehoben. Sonst würde {} alles Vorhandene überschreiben."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except OSError:
        if strict:
            raise
        return {}
    except ValueError:
        if strict:
            path.replace(path.with_name(f"{path.name}.kaputt-{datetime.now():%Y%m%d-%H%M%S}"))
            _say(f"{path.name} war beschädigt und wurde als Kopie aufgehoben ({path.parent})")
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path, data, indent: int = 2) -> None:
    """Schreibt erst in eine Hilfsdatei und ersetzt dann das Original (nie halb geschriebene Dateien)."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf-8")
    for i in range(5):
        try:
            tmp.replace(path)
            return
        except PermissionError:  # Windows: Datei gerade von einem anderen Programm geöffnet
            if i == 4:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(.1)


def load_settings() -> dict:
    global _SETTINGS_LOCKED
    for _ in range(10):
        try:
            data = read_json(SETTINGS_FILE, strict=True)
            break
        except OSError:  # von einem anderen Programm gesperrt: kurz warten
            time.sleep(.2)
    else:
        _SETTINGS_LOCKED = True  # nicht lesbar: auch nicht überschreiben (Abos, Kanäle, API-Key)
        _say("settings.json ist nicht lesbar. Einstellungen werden in dieser Sitzung nicht gespeichert.")
        return {}
    return {k: v for k, v in data.items() if not _is_obsolete(k)}


_SETTINGS_LOCKED = False
_SETTINGS_LOCK = threading.RLock()  # Oberfläche und Hintergrund-Downloads speichern beide


def save_settings(data: dict) -> None:
    if _SETTINGS_LOCKED:
        return
    try:
        with _SETTINGS_LOCK:
            write_json(SETTINGS_FILE, data)
    except OSError:
        pass  # Speichern ist optional und darf die App nie stören


SAVED = load_settings()


def _purge_settings() -> None:
    """Alte Einträge (u. a. API-Keys der entfernten KI-Funktionen) sofort aus settings.json löschen."""
    if any(_is_obsolete(k) for k in read_json(SETTINGS_FILE)):
        save_settings(SAVED)


_purge_settings()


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
    with _SETTINGS_LOCK:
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


# ---- Ordnerauswahl im Explorer ------------------------------------------------------------
# Läuft als eigener Prozess: tkinter darf nicht in den Threads von Streamlit laufen.
_PICK_TK = r"""
import json, sys
import tkinter as tk
from tkinter import filedialog
try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)  # Windows: scharfe Schrift bei Skalierung
except Exception:
    pass
root = tk.Tk()
root.withdraw()
root.attributes("-topmost", True)  # sonst liegt das Fenster hinter dem Browser
root.update()
print(json.dumps(filedialog.askdirectory(parent=root, title=sys.argv[1], initialdir=sys.argv[2]) or ""))
"""
_PICK_PS = (
    "[Console]::OutputEncoding=[Text.Encoding]::UTF8;Add-Type -AssemblyName System.Windows.Forms;"
    "$f=New-Object Windows.Forms.Form -Property @{TopMost=$true};"
    "$d=New-Object Windows.Forms.FolderBrowserDialog;$d.Description=$env:TT_TITLE;$d.SelectedPath=$env:TT_START;"
    "if($d.ShowDialog($f) -eq 'OK'){[Console]::Write($d.SelectedPath)}")
_PICK_OSA = ('on run argv\nreturn POSIX path of (choose folder with prompt (item 1 of argv) '
             'default location (POSIX file (item 2 of argv)))\nend run')


def pick_folder(title: str, start="") -> str:
    """Öffnet die Ordnerauswahl des Systems (Windows: Explorer, macOS: Finder) auf dem Rechner, auf dem das Tool
    läuft. Rückgabe: gewählter Pfad, "" bei Abbruch. RuntimeError, wenn kein Fenster geöffnet werden kann."""
    begin = Path(start) if start else BASE_DIR
    while not begin.is_dir() and begin != begin.parent:  # nächster Ordner, den es gibt
        begin = begin.parent
    begin = str(begin.resolve())
    tk_cmd = [sys.executable, "-c", _PICK_TK, title, begin]
    if sys.platform == "win32":
        cmds = [tk_cmd, ["powershell", "-NoProfile", "-STA", "-Command", _PICK_PS]]
    elif sys.platform == "darwin":
        cmds = [["osascript", "-e", _PICK_OSA, title, begin], tk_cmd]
    else:
        cmds = [tk_cmd]
        if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
            cmds = [["zenity", "--file-selection", "--directory", f"--title={title}", f"--filename={begin}/"],
                    ["kdialog", "--title", title, "--getexistingdirectory", begin], tk_cmd]
    flags = {"creationflags": 0x08000000} if sys.platform == "win32" else {}  # kein Konsolenfenster
    for cmd in cmds:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                               env={**os.environ, "TT_TITLE": title, "TT_START": begin}, **flags)
        except subprocess.TimeoutExpired:
            return ""  # Fenster 10 Minuten offen gelassen: wie Abbruch
        except OSError:
            continue  # Programm nicht vorhanden -> nächste Möglichkeit
        out = r.stdout.strip()
        if cmd is tk_cmd:
            if r.returncode:
                continue
            out = json.loads(out.splitlines()[-1]) if out else ""
        elif r.returncode and not (cmd[0] in ("zenity", "kdialog") and r.returncode == 1) and "-128" not in r.stderr:
            continue  # echter Fehler (kein Abbruch durch den Nutzer)
        return str(Path(out)) if out else ""
    raise RuntimeError("Das Auswahlfenster konnte nicht geöffnet werden.")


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


_DIRS: dict = {}  # Ordner -> (Änderungszeit, Unterordner, Anzahl Medien)


def scan_dir(folder) -> tuple[list[Path], int]:
    """Unterordner und Anzahl der Medien direkt in einem Ordner. Gemerkt, solange sich der Ordner nicht ändert:
    Die Oberfläche braucht das bei jedem Klick für alle Ordner."""
    folder = Path(folder)
    try:
        stamp = folder.stat().st_mtime_ns
        hit = _DIRS.get(folder)
        if hit and hit[0] == stamp:
            return hit[1], hit[2]
        subs, n = [], 0
        with os.scandir(folder) as it:
            for e in it:
                try:
                    if e.is_dir():
                        subs.append(folder / e.name)
                    elif os.path.splitext(e.name)[1].lower() in VIDEO_EXTS | IMAGE_EXTS:
                        n += not _is_extra(Path(e.name))
                except OSError:  # gesperrter Systemordner
                    continue
    except OSError:
        return [], 0
    subs.sort()
    if is_hidden_dir(folder.name):
        n = 0
    if time.time_ns() - stamp > 3_000_000_000:  # gerade geändert: noch nicht merken (USB-Sticks zählen in 2-s-Schritten)
        _DIRS[folder] = (stamp, subs, n)
    return subs, n


def media_kind(path) -> str:
    return "video" if Path(path).suffix.lower() in VIDEO_EXTS else "image"

# ==========================================================================
# 2b. Eigene Markierungen (👍 gut · 👎 schlecht · ⭐ Favorit · 1–5 Sterne · eigene Tags) und Filter
# ==========================================================================
MANUAL_KEYS = ("manual", "fav", "stars", "tags")  # "up"/"down", True, 1–5, [eigene Tags]


def _marks_path(folder) -> Path:
    return Path(folder) / MARKS_FILE


def _clean_marks(data) -> dict:
    out = {}
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, dict):
                m = {x: v[x] for x in MANUAL_KEYS if v.get(x)}
                if not (isinstance(m.get("stars"), int) and 1 <= m["stars"] <= 5):
                    m.pop("stars", None)
                if not isinstance(m.get("tags"), list):  # alte Bewertungsdateien: fremdes Format
                    m.pop("tags", None)
                if m:
                    out[str(k)] = m
    return out


_MARKS_LOCK = threading.RLock()  # lesen, ändern, speichern immer am Stück


def load_marks(folder, strict: bool = False) -> dict:
    """Markierungen eines Ordners: {Dateiname bzw. 'pics/…': {"manual": …, "fav": …, "stars": …, "tags": …}}.
    Gibt es noch keine Datei, werden 👍/👎/⭐ aus der alten Bewertungsdatei früherer Versionen übernommen
    (nur diese Markierungen, sonst nichts); die alte Datei wird nicht verändert. strict: siehe read_json."""
    folder = Path(folder)
    p = _marks_path(folder)
    if p.exists():
        return _clean_marks(read_json(p, strict).get("marks"))
    raw = read_json(folder / "screenshots_ai_checked" / "ratings.json")
    out = {}
    for part in ("videos", "images"):
        if isinstance(raw.get(part), dict):
            out.update(raw[part])
    return _clean_marks(out)


def load_gone(folder) -> set:
    """Gelbooru-IDs, die du aus diesem Ordner aussortiert hast (werden nicht erneut geladen)."""
    ids = read_json(_marks_path(folder)).get("aussortiert")
    return {str(x) for x in ids} if isinstance(ids, list) else set()


def _write_marks(folder, marks: dict, gone=()) -> None:
    data: dict = {"marks": marks}
    ids = load_gone(folder) | set(gone)
    if ids:
        data["aussortiert"] = sorted(ids)
    write_json(_marks_path(folder), data)


@lru_cache(maxsize=200_000)  # wird bei jedem Klick für jedes geladene Medium gebraucht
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
    lab = find_label(path) or {}
    if action == "fav":
        return set_mark(path, fav=not lab.get("fav"))
    return set_mark(path, manual=None if lab.get("manual") == action else action)


def set_mark(path, **values) -> bool:
    """Setzt Markierungen fest (kein Umschalten): manual="up"|"down", fav=True, stars=1–5, tags=[…].
    None, False, 0 oder [] entfernt die jeweilige Markierung."""
    home, key = _mark_home(path)
    try:
        with _MARKS_LOCK:
            marks = load_marks(home, strict=True)
            marks[key] = {**(marks.get(key) or {}), **values}
            _write_marks(home, _clean_marks(marks))
    except OSError:
        return False
    return True


def is_rated(label: dict | None) -> bool:
    """👍 👎 ⭐ oder Sterne vergeben? (Eigene Tags allein zählen nicht als Bewertung.)"""
    return bool(label and (label.get("manual") or label.get("fav") or label.get("stars")))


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


FILTER_SORTS = ["Name", "Neueste zuerst", "Favoriten zuerst", "Meiste Sterne zuerst",
                "Ohne Markierung zuerst"]
FILTER_PROPS = {"⭐ Favorit": "fav", "👍 Gut": "up", "👎 Schlecht": "down", "Ohne 👎": "not_down"}


def _prop_ok(lab: dict | None, prop: str) -> bool:
    key = FILTER_PROPS[prop]
    lab = lab or {}
    if key in ("up", "down"):
        return lab.get("manual") == key
    if key == "not_down":
        return lab.get("manual") != "down"
    return bool(lab.get(key))


def filter_media(paths, marked: str = "Alle", kind: str = "Alle", props=(), sort: str = "Name",
                 min_stars: int = 0, tags=()) -> list:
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
        if (lab or {}).get("stars", 0) < min_stars or not set(tags) <= set((lab or {}).get("tags", [])):
            continue
        rows.append((p, lab))
    if sort == "Favoriten zuerst":
        rows.sort(key=lambda r: -manual_bonus(r[1]))
    elif sort == "Meiste Sterne zuerst":
        rows.sort(key=lambda r: -(r[1] or {}).get("stars", 0))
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
_TAGS_LOCK = threading.Lock()  # tags.json wird aus mehreren Download-Threads geschrieben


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


def _tags_json_load(folder: Path, strict: bool = False) -> dict:
    return read_json(Path(folder) / "tags.json", strict)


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
        data = _tags_json_load(path.parent, strict=True)
        entry = _norm_entry(data.get(path.name))
        entry.update(info)
        entry["tags"] = tags
        if cats:
            entry["kategorien"] = cats
        data[path.name] = entry
        write_json(path.parent / "tags.json", data, indent=1)
    return embedded


def _gb_unescape(s: str) -> str:
    import html as _html
    return _html.unescape(_html.unescape(s or ""))


def _existing_ids(folder: Path, with_gone: bool = True) -> set:
    """Gelbooru-IDs, die im Ordner schon liegen (auch Dateien von älteren Versionen/gallery-dl), mit with_gone
    auch die aussortierten."""
    ids = load_gone(folder) if with_gone else set()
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
_gb_seen_lock = threading.Lock()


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
    have = _existing_ids(folder, with_gone=not only_ids)  # im Preload angehakt: auch Aussortiertes wieder laden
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
    if hasattr(status, "attach_proc"):  # Hintergrund-Download: Stop beendet gallery-dl sofort
        status.attach_proc(proc)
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
                     gallery, only_urls=None) -> tuple:
    """Lädt die Videos eines Accounts, mit only_urls nur genau diese (aus 'Meine Kanäle')."""
    folder = resolve_path(out_root) / username
    folder.mkdir(parents=True, exist_ok=True)
    opts = build_opts(cookie_cfg, sleep, note)

    if not only_urls or not (folder / f"{username}_beschreibung.txt").is_file():
        status.info(f"@{username}: Profil wird geladen …")
        try:
            save_profile(folder, username, fetch_profile(username, opts))
        except Exception as e:  # noqa: BLE001
            note.warning(f"Profilinfos/Ordner-Icon nicht gespeichert: {e}")

    if only_urls:
        urls = list(only_urls)
    else:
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
# 6. Screenshots aus Videos (ffmpeg)
# ==========================================================================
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


_SHOTS_SRC = ".quelle.txt"  # nur bei freiem Speicherort: merkt sich, zu welchem Videoordner die Bilder gehören


def shots_folder(video, out_root=None) -> Path:
    """Screenshot-Ordner eines Videos: <Ordner des Videos>/<Ordnername>_Screenshots, mit out_root (frei gewählter
    Speicherort) <out_root>/<Ordnername>_Screenshots. Gehört der dort schon zu einem anderen, gleichnamigen
    Videoordner, wird <Ordnername>_2_Screenshots usw. genommen, damit sich Bilder nie überschreiben."""
    folder = Path(video).resolve().parent
    if not out_root or Path(out_root).resolve() == folder:
        return folder / f"{folder.name}{SHOTS_SUFFIX}"
    i = 1
    while True:
        d = Path(out_root) / f"{folder.name}{'' if i == 1 else f'_{i}'}{SHOTS_SUFFIX}"
        if not d.exists():
            return d
        try:
            if (d / _SHOTS_SRC).read_text(encoding="utf-8").strip() == str(folder):
                return d
        except (OSError, ValueError):
            pass
        i += 1


def _shot_re(video):
    return re.compile(rf"^{re.escape(Path(video).stem)}_(\d{{2,3}})\.jpg$", re.IGNORECASE)


def list_shots(video, folder=None) -> list[Path]:
    """Vorhandene Screenshots dieses Videos (<Videoname>_01.jpg, _02.jpg …), sortiert."""
    rx = _shot_re(video)
    try:
        return sorted(p for p in Path(folder or shots_folder(video)).iterdir() if p.is_file() and rx.match(p.name))
    except OSError:
        return []


def extract_screenshots(video, n: int, overwrite: bool = False, out_root=None,
                        check=lambda: None) -> list[Path]:
    """Extrahiert n gleichmäßig verteilte Screenshots (Originalgröße, JPG) nach
    <Ordner des Videos>/<Ordnername>_Screenshots/<Videoname>_01.jpg … (alle Videos eines Ordners liegen flach
    im selben Screenshot-Ordner), mit out_root in den frei gewählten Speicherort (siehe shots_folder). check() wird vor jedem
    Bild aufgerufen (Stop). Sind schon genau n Screenshots vorhanden, werden sie übersprungen (außer
    overwrite). Rückgabe: die Dateien. Fehler (kein ffmpeg, unlesbares Video) kommen als RuntimeError."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg nicht gefunden (Paket imageio-ffmpeg installieren oder ffmpeg einrichten).")
    n = max(1, int(n))
    out_dir = shots_folder(video, out_root)
    stem = Path(video).stem
    wanted = [out_dir / f"{stem}_{i:02d}.jpg" for i in range(1, n + 1)]
    existing = list_shots(video, out_dir)
    if not overwrite and existing == sorted(wanted) and all(f.stat().st_size > 0 for f in wanted):
        return wanted
    duration = video_duration(video, ffmpeg)
    if duration <= 0:
        raise RuntimeError("Videolänge nicht lesbar (Datei beschädigt?).")
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        if out_dir != shots_folder(video):
            (out_dir / _SHOTS_SRC).write_text(str(Path(video).resolve().parent), encoding="utf-8")
    except OSError as e:
        raise RuntimeError(f"Speicherort nicht beschreibbar: {out_dir}") from e
    for old_file in existing:  # Reste einer früheren Anzahl entfernen (nur die Screenshots dieses Videos)
        try:
            old_file.unlink()
        except OSError:
            pass
    made: list[Path] = []
    for dest, t in zip(wanted, shot_times(duration, n)):
        check()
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

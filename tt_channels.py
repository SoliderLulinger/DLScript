"""
tt_channels.py – Meine TikTok-Kanäle: Liste der abonnierten Kanäle, Prüfung auf neue Videos (ohne Streamlit)

Die Liste kommt direkt von TikTok (mit deinen Cookies), aus dem TikTok-Datenexport oder aus schon geladenen
Accounts und steht in settings.json. Die Prüfung lädt nichts herunter: Sie holt je Kanal nur die Liste der neuesten
Videos und vergleicht sie mit dem, was im Account-Ordner schon geladen wurde (.archive.txt).
"""

from __future__ import annotations

import io
import json
import random
import re
import time
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import requests
import yt_dlp

import tt_core as core

NAME_RE = re.compile(r"(?=.*\w)[\w.\-]{1,40}")
MAX_FAILS = 2          # so oft erfolglos versucht: gilt als nicht ladbar (z. B. Foto-Beiträge)
FAILED_FILE = ".nicht_geladen.txt"
RESULTS: dict = {}     # Kanal -> {"videos": [{"id", "url", "title"}], "full": bool, "error": str, "time": str}


# ==========================================================================
# Liste der Kanäle
# ==========================================================================
def channels() -> list[dict]:
    return [c for c in core.SAVED.get("channels", []) if isinstance(c, dict) and c.get("name")]


def add(items) -> int:
    """Kanäle ergänzen ([(Name, Anzeigename)]). Rückgabe: Anzahl der wirklich neuen."""
    with core._SETTINGS_LOCK:
        cur = {c["name"].lower(): dict(c) for c in channels()}
        n = len(cur)
        for raw, nick in items:
            name = core.clean_username(str(raw)).strip()
            if not NAME_RE.fullmatch(name):
                continue
            c = cur.setdefault(name.lower(), {"name": name, "nick": ""})
            if nick:
                c["nick"] = str(nick)
        core.persist(channels=sorted(cur.values(), key=lambda c: c["name"].lower()))
        return len(cur) - n


def remove(names) -> None:
    with core._SETTINGS_LOCK:
        core.persist(channels=[c for c in channels() if c["name"] not in set(names)])


def local_accounts(root) -> list[tuple]:
    """Accounts, die schon einmal geladen wurden (Ordner mit TikTok-Archivdatei)."""
    try:
        return [(d.name, "") for d in Path(root).iterdir() if (d / ".archive.txt").is_file()]
    except OSError:
        return []


def parse_export(data: bytes, filename: str) -> list[tuple]:
    """Nutzernamen aus dem TikTok-Datenexport (.zip, .json, .txt) oder einer einfachen Liste (ein Name pro Zeile)."""
    found: list[str] = []

    def walk(node, inside=False):
        if isinstance(node, dict):
            for k, v in node.items():
                if inside and k.lower() == "username" and isinstance(v, str):
                    found.append(v)
                else:
                    walk(v, inside or k.lower().startswith("following"))
        elif isinstance(node, list):
            for v in node:
                walk(v, inside)

    def read(raw: bytes, name: str, direct: bool):
        text = raw.decode("utf-8-sig", "replace")
        if name.lower().endswith(".json"):
            try:
                walk(json.loads(text))
            except ValueError:
                pass
            return
        inside, labelled = Path(name).stem.lower().startswith("following"), False
        for line in text.splitlines():
            m = re.match(r"\s*user ?name:\s*(\S+)", line, re.I)
            if m:
                labelled = True
                if inside:
                    found.append(m[1])
            elif "follow" in line.lower() and ":" not in line.strip().rstrip(":"):  # Überschrift eines Abschnitts
                inside = "following" in line.lower()
        if direct and not labelled:
            found.extend(x.strip() for x in text.splitlines() if x.strip())

    if filename.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for n in z.namelist():
                    if n.lower().endswith((".json", ".txt")):
                        read(z.read(n), n, False)
        except (zipfile.BadZipFile, RuntimeError) as e:
            raise RuntimeError("Die .zip-Datei ist nicht lesbar.") from e
    else:
        read(data, filename, True)
    return [(n, "") for n in dict.fromkeys(found)]


def fetch_following(cookie_cfg: dict, progress=lambda n: None) -> list[tuple]:
    """Holt die Liste 'Folge ich' des angemeldeten Kontos direkt von TikTok. TikTok sperrt solche Abfragen
    manchmal; dann kommt ein RuntimeError mit dem Hinweis auf den Datenexport."""
    hint = " Nimm stattdessen den TikTok-Datenexport (Weg 2), der ist zuverlässiger."
    extra = core.cookie_opts(cookie_cfg)
    if not extra:
        raise RuntimeError("Dafür muss oben unter '🍪 TikTok-Anmeldung' eine Cookie-Quelle gewählt sein.")
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, **extra}) as ydl:
        jar = ydl.cookiejar
    s = requests.Session()
    s.headers.update({"User-Agent": core.UA, "Accept-Language": "en-US,en;q=0.9", "Referer": "https://www.tiktok.com/"})
    for c in jar:
        if "tiktok" in (c.domain or ""):
            s.cookies.set_cookie(c)
    try:
        page = s.get("https://www.tiktok.com/", timeout=20).text
        m = re.search(r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', page, re.S)
        ctx = json.loads(m.group(1)).get("__DEFAULT_SCOPE__", {}).get("webapp.app-context", {}) if m else {}
        me = ctx.get("user") or {}
        if not me.get("secUid"):
            raise RuntimeError("TikTok erkennt keine Anmeldung. Im Browser bei tiktok.com anmelden, Browser schließen "
                               "und erneut versuchen." + hint)
        out: dict = {}
        cursor = 0
        device = str(ctx.get("wid") or random.randint(7250000000000000000, 7325099899999994577))
        for _ in range(400):
            r = s.get("https://www.tiktok.com/api/user/list/", timeout=20, params={
                "aid": "1988", "app_language": "en", "app_name": "tiktok_web", "browser_language": "en-US",
                "browser_name": "Mozilla", "browser_online": "true", "browser_platform": "Win32",
                "channel": "tiktok_web", "cookie_enabled": "true", "count": "30", "device_id": device,
                "device_platform": "web_pc", "os": "windows", "region": ctx.get("region") or "DE",
                "maxCursor": "0", "minCursor": str(cursor), "scene": "21", "secUid": me["secUid"],
                "msToken": next((k.value for k in s.cookies if k.name == "msToken"), "")})
            try:
                d = r.json()
            except ValueError:
                d = {}
            users = [u.get("user") or {} for u in d.get("userList") or []]
            before = len(out)
            out.update({u["uniqueId"]: u.get("nickname", "") for u in users if u.get("uniqueId")})
            if not users and not out:
                raise RuntimeError("TikTok hat die Liste nicht herausgegeben." + hint)
            progress(len(out))
            nxt = int(d.get("minCursor") or 0)
            if not d.get("hasMore") or nxt == cursor or len(out) == before:
                break
            cursor = nxt
            time.sleep(1)
    except (requests.RequestException, ValueError, TypeError) as e:
        raise RuntimeError(f"TikTok ist gerade nicht erreichbar ({type(e).__name__})." + hint) from e
    return list(out.items())


# ==========================================================================
# Was habe ich schon?
# ==========================================================================
_HAVE: dict = {}


def have_ids(folder) -> set:
    """IDs der schon geladenen Videos eines Accounts (auch gelöschte und verschobene stehen im Archiv)."""
    folder = Path(folder)
    arch = folder / ".archive.txt"
    try:
        stamp = (arch.stat().st_mtime_ns, arch.stat().st_size)
        if _HAVE.get(arch, (None,))[0] != stamp:
            _HAVE[arch] = (stamp, set(re.findall(r"^tiktok (\d+)", arch.read_text(encoding="utf-8"), re.M)))
        return _HAVE[arch][1]
    except OSError:
        pass
    return {m[1] for p in core.list_videos(folder) if (m := re.search(r"_(\d{15,})$", p.stem))}


def failed_ids(folder) -> dict:
    """Videos, die beim Laden nicht ankamen: {ID: Anzahl der Versuche}."""
    try:
        return dict(Counter((Path(folder) / FAILED_FILE).read_text(encoding="utf-8").split()))
    except OSError:
        return {}


def note_failed(folder, urls) -> int:
    """Nach einem Download: welche der gewünschten Videos kamen nicht an? Nur merken, wenn andere geklappt haben
    oder genau diese schon einmal fehlten (sonst war es eher eine Sperre oder das Netz)."""
    ids = [m[1] for u in urls if (m := re.search(r"/(\d{15,})", u))]
    missing = [i for i in ids if i not in have_ids(folder)]
    if missing and (len(missing) < len(ids) or set(missing) <= set(failed_ids(folder))):
        with open(Path(folder) / FAILED_FILE, "a", encoding="utf-8") as f:
            f.write("".join(f"{i}\n" for i in missing))
    return len(missing)


def posted(video_id) -> datetime:
    """Zeitpunkt des Hochladens: steckt in den oberen 32 Bit der TikTok-ID."""
    return datetime.fromtimestamp(int(video_id) >> 32)


def status(name: str, root) -> dict:
    """Vergleicht das Prüfergebnis eines Kanals mit den geladenen Videos.
    new: neuer als das neueste geladene Video · older: ältere, die fehlen · never: noch nie etwas geladen."""
    folder = Path(root) / name
    have = have_ids(folder)
    res = RESULTS.get(name)
    last = max(map(int, have), default=0)
    out = {"never": not have, "have": len(have), "last": posted(last) if last else None, "checked": bool(res),
           "error": (res or {}).get("error", ""), "new": [], "older": [], "full": (res or {}).get("full", False),
           "seen": len((res or {}).get("videos", []))}
    if res:
        tries = failed_ids(folder)
        for v in res["videos"]:
            if v["id"] not in have and tries.get(v["id"], 0) < MAX_FAILS:
                # einmal misslungen: bleibt 'neu', auch wenn inzwischen neuere geladen sind
                out["new" if int(v["id"]) > last or v["id"] in tries else "older"].append(v)
    return out


# ==========================================================================
# Prüfen (läuft als Auftrag in der Warteschlange)
# ==========================================================================
def check(names, depth: int, cookie_cfg: dict, pause: int, out, note) -> tuple[int, int]:
    """Holt je Kanal die neuesten 'depth' Videos (nur die Liste). out/note: Fortschritt; out.check() = Stop."""
    opts = core.build_opts(cookie_cfg, 0, note)
    opts.update(extract_flat=True, playlistend=int(depth), ignoreerrors=False)
    ok = bad = in_row = 0
    with yt_dlp.YoutubeDL(opts) as ydl:
        for i, name in enumerate(names):
            out.progress(i / len(names), f"{i + 1} von {len(names)} Kanälen")
            out.info(f"Prüfe @{name} …")
            res = {"videos": [], "full": False, "error": "", "time": datetime.now().isoformat(timespec="seconds")}
            try:
                info = ydl.extract_info(f"https://www.tiktok.com/@{name}", download=False) or {}
                for e in info.get("entries") or []:
                    if e and str(e.get("id", "")).isdigit():
                        res["videos"].append({"id": str(e["id"]), "title": e.get("title") or "",
                                              "url": e.get("url") or f"https://www.tiktok.com/@{name}/video/{e['id']}"})
                res["full"] = len(res["videos"]) >= int(depth)
                ok, in_row = ok + 1, 0
            except Exception as e:  # noqa: BLE001
                msg = re.sub(r"\x1b\[[\d;]*m|^ERROR:\s*|\[[^\]]*\]\s*\S+:\s*", "", str(e)).strip()
                low = msg.lower()
                if "private" in low:
                    res["error"] = "privat oder keine Freigabe"
                elif "not have any videos" in low:
                    res["error"], ok = "keine Videos", ok + 1
                else:
                    res["error"], in_row = msg[:120] or type(e).__name__, in_row + 1
                bad += res["error"] != "keine Videos"
            RESULTS[name] = res
            if in_row >= 5:
                raise RuntimeError("5 Kanäle hintereinander nicht lesbar, TikTok blockiert vermutlich gerade. Später "
                                   "erneut versuchen oder die TikTok-Anmeldung (Cookies) einschalten.")
            for _ in range(0 if i == len(names) - 1 else max(1, int(pause)) * 2):  # kurze Pause, Stop greift sofort
                out.check()
                time.sleep(.5)
    return ok, bad

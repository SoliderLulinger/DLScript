"""
tt_extra.py – Werkzeuge rund um geladene Medien (ohne Streamlit-Abhängigkeit)

  1. Dateien: Papierkorb, Kopieren/Verschieben samt Markierungen und Tags, im Explorer zeigen
  2. Duplikate: gleiche und fast gleiche Bilder und Videos finden
  3. Statistik je Account
  4. Abos und zuletzt benutzte Ordner (gespeichert in settings.json)
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import tt_core as core


# ==========================================================================
# 1. Dateien
# ==========================================================================
def _no_trash(path: Path) -> bool:
    """Windows: Netzlaufwerke und USB-Sticks haben keinen Papierkorb, dort würde sofort endgültig gelöscht."""
    if sys.platform != "win32":
        return False
    import ctypes
    return ctypes.windll.kernel32.GetDriveTypeW(str(Path(path.anchor))) != 3  # 3 = fest eingebautes Laufwerk


def _forget(path: Path) -> None:
    """Merkt sich die Gelbooru-ID einer aussortierten Datei, damit 'Nur Neues' sie nicht wieder lädt.
    (TikTok und die Alben merken sich Geladenes schon selbst in ihren Archivdateien.)"""
    if core._norm_entry(core._tags_json_load(path.parent).get(path.name)).get("quelle") != "gelbooru" \
            and "gelbooru" not in str(path).lower():
        return
    gid = core._id_from_name(path.name)
    if gid:
        with core._MARKS_LOCK:
            core._write_marks(path.parent, core.load_marks(path.parent, strict=True), gone=[gid])


def trash(path) -> None:
    """Legt eine Datei in den Papierkorb. Markierung und Tags bleiben gespeichert (falls du sie wiederherstellst).
    Geht das nicht, kommt ein RuntimeError; es wird nie endgültig gelöscht."""
    path = Path(path).resolve()
    if not path.is_file():
        raise RuntimeError("Datei nicht gefunden")
    if _no_trash(path):
        raise RuntimeError("auf diesem Laufwerk gibt es keinen Papierkorb (nicht gelöscht, bitte verschieben)")
    try:
        from send2trash import send2trash
    except ImportError as e:
        raise RuntimeError("Paket Send2Trash fehlt, bitte das Programm neu starten") from e
    try:
        send2trash(str(path))
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"Papierkorb nicht möglich: {e}") from e
    try:
        _forget(path)
    except OSError:
        pass


def _free_name(dest: Path, name: str) -> Path:
    p, i = dest / name, 2
    while p.exists():
        p = dest / f"{Path(name).stem} ({i}){Path(name).suffix}"
        i += 1
    return p


def transfer(path, dest, move: bool) -> Path:
    """Kopiert oder verschiebt eine Datei samt Markierungen und Tags. Vorhandene Dateien werden nie
    überschrieben (der Name bekommt dann ' (2)')."""
    path, dest = Path(path), Path(dest)
    if not path.is_file():
        raise RuntimeError("Datei nicht gefunden")
    if path.parent.resolve() == dest.resolve():
        raise RuntimeError("liegt schon im Zielordner")
    home, key = core._mark_home(path)
    label = core.load_marks(home).get(key)
    try:
        dest.mkdir(parents=True, exist_ok=True)
        new = _free_name(dest, path.name)
        shutil.move(str(path), str(new)) if move else shutil.copy2(path, new)
    except OSError as e:
        raise RuntimeError(str(e)) from e
    try:
        if label:
            core.set_mark(new, **label)
        with core._TAGS_LOCK:
            src = core._tags_json_load(path.parent)
            if path.name in src:
                data = core._tags_json_load(dest, strict=True)
                data[new.name] = src[path.name]
                core.write_json(dest / "tags.json", data, indent=1)
        if move:
            _forget(path)
            if label:
                core.set_mark(path, **dict.fromkeys(label))
    except OSError:
        pass  # die Datei selbst ist sicher angekommen
    return new


def reveal(path) -> None:
    """Zeigt die Datei im Explorer (markiert), macOS: Finder, Linux: öffnet den Ordner."""
    path = Path(path).resolve()
    try:
        if sys.platform == "win32":
            subprocess.Popen(f'explorer /select,"{path}"')
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path.parent)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        raise RuntimeError(f"Ordner konnte nicht geöffnet werden: {e}") from e


# ==========================================================================
# 2. Duplikate
# ==========================================================================
# Stufe: (höchstens abweichende Bits von 128, höchstens mittlere Farbabweichung von 255)
DUP_LEVELS = {"Nur identische Dateien": None, "Fast gleich (empfohlen)": (10, 6.0), "Ähnlich (mehr Treffer)": (22, 14.0)}
_GRID = 9              # jedes Bild wird auf 9×9 Farbpunkte verkleinert und verglichen
_FRAMES = (.2, .5, .8)  # Videos: Bilder an diesen Stellen
_FEAT: dict = {}        # Zwischenspeicher: (Pfad, Änderungszeit, Größe) -> Merkmale


def _features(path: str) -> dict:
    import numpy as np
    p = Path(path)
    s = p.stat()
    key = (path, s.st_mtime_ns, s.st_size)
    if key in _FEAT:
        return _FEAT[key]
    out = {"path": path, "size": s.st_size, "w": 0, "h": 0, "dur": 0.0, "thumb": None}
    try:
        if core.media_kind(p) == "video":
            exe = core.find_ffmpeg()
            r = subprocess.run([exe, "-hide_banner", "-i", path], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60)
            m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
            out["dur"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0
            m = re.search(r"Video:.*?\b(\d{2,5})x(\d{2,5})\b", r.stderr)
            out["w"], out["h"] = (int(m[1]), int(m[2])) if m else (0, 0)
            raw = b""
            for f in _FRAMES if out["dur"] else ():
                raw += subprocess.run(
                    [exe, "-loglevel", "error", "-ss", f"{out['dur'] * f:.3f}", "-i", path, "-frames:v", "1", "-vf",
                     f"scale={_GRID}:{_GRID}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                    capture_output=True, timeout=60).stdout
            if len(raw) == len(_FRAMES) * _GRID * _GRID * 3:
                out["thumb"] = np.frombuffer(raw, np.uint8).reshape(len(_FRAMES), _GRID, _GRID, 3)
        else:
            from PIL import Image
            with Image.open(p) as im:
                out["w"], out["h"] = im.size
                im.draft("RGB", (256, 256))  # JPEG: gleich verkleinert laden (viel schneller)
                im = im.convert("RGBA")
                bg = Image.new("RGBA", im.size, "white")
                bg.alpha_composite(im)
                small = bg.convert("RGB").resize((_GRID, _GRID), Image.BOX)
                out["thumb"] = np.asarray(small, np.uint8).reshape(1, _GRID, _GRID, 3)
    except Exception:  # noqa: BLE001  (unlesbar: nur Vergleich auf identische Dateien)
        pass
    _FEAT[key] = out
    return out


def _bits(thumbs):
    """Helligkeitsverlauf waagerecht und senkrecht als Bits (N × Bytes)."""
    import numpy as np
    g = thumbs.astype(np.int16).mean(axis=-1)
    a = (g[:, :, :-1, 1:] - g[:, :, :-1, :-1] > 2).reshape(len(g), -1)
    b = (g[:, :, 1:, :-1] - g[:, :, :-1, :-1] > 2).reshape(len(g), -1)
    return np.packbits(np.concatenate([a, b], axis=1), axis=1)


def _sha(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def find_duplicates(paths, level: str, progress=lambda frac, text: None) -> list[dict]:
    """Gruppen gleicher Medien: [{"exact": bool, "items": [Merkmale, …]}], das beste Exemplar zuerst
    (deine Bewertung, dann Auflösung, dann Dateigröße)."""
    import numpy as np
    paths = [p for p in dict.fromkeys(map(str, paths)) if os.path.isfile(p)]
    feats, n = [], len(paths)
    with ThreadPoolExecutor(4) as ex:
        futs = [ex.submit(_features, p) for p in paths]
        try:
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    feats.append(f.result())
                except OSError:
                    pass
                if i % 5 == 0 or i == n:
                    progress(i / n * .9, f"{i} von {n} Medien verglichen")
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
    feats.sort(key=lambda f: f["path"])
    parent = list(range(len(feats)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    # identische Dateien (gleiche Größe und gleiche Prüfsumme)
    by_size: dict = {}
    for i, f in enumerate(feats):
        by_size.setdefault(f["size"], []).append(i)
    sha: dict = {}
    for group in by_size.values():
        if len(group) > 1:
            first: dict = {}
            for i in group:
                try:
                    sha[i] = _sha(feats[i]["path"])
                except OSError:
                    continue
                parent[find(i)] = find(first.setdefault(sha[i], i))
    # fast gleiche Medien
    if DUP_LEVELS[level]:
        max_bits, max_diff = DUP_LEVELS[level]
        for frames in (1, len(_FRAMES)):
            idx = [i for i, f in enumerate(feats) if f["thumb"] is not None and len(f["thumb"]) == frames
                   and f["thumb"].std() > 4]  # einfarbige Bilder sehen sich immer ähnlich
            if len(idx) < 2:
                continue
            th = np.stack([feats[i]["thumb"] for i in idx])
            bits, small = _bits(th), th.reshape(len(idx), -1).astype(np.int16)
            ratio = np.array([feats[i]["w"] / max(1, feats[i]["h"]) for i in idx])
            dur = np.array([feats[i]["dur"] for i in idx])
            count = np.array([bin(x).count("1") for x in range(256)], np.uint16)
            for a in range(len(idx) - 1):
                d = count[bits[a + 1:] ^ bits[a]].sum(axis=1)
                hit = np.flatnonzero((d <= max_bits * frames) & (abs(ratio[a + 1:] / ratio[a] - 1) < .05)
                                     & (abs(dur[a + 1:] - dur[a]) <= max(.5, dur[a] * .03))) + a + 1
                for b in hit:
                    if abs(small[a] - small[b]).mean() <= max_diff:
                        parent[find(idx[a])] = find(idx[b])
    groups: dict = {}
    for i in range(len(feats)):
        groups.setdefault(find(i), []).append(i)
    cache: dict = {}

    def rank(f):
        lab = core.find_label(f["path"], cache) or {}
        return (-core.manual_bonus(lab) - lab.get("stars", 0), -f["w"] * f["h"], -f["size"], f["path"])

    res = [{"exact": len({sha.get(i, i) for i in g}) == 1, "items": sorted((feats[i] for i in g), key=rank)}
           for g in groups.values() if len(g) > 1]
    progress(1.0, "Fertig")
    return sorted(res, key=lambda g: (not g["exact"], g["items"][0]["path"]))


# ==========================================================================
# 3. Statistik
# ==========================================================================
def stats(root) -> list[dict]:
    """Je Account (Ordner direkt unter dem Hauptordner): Anzahl, Speicherplatz, Bewertungen. Ohne Screenshots."""
    rows: dict = {}
    cache: dict = {}
    for p in core.list_media(root, True):
        if any(core.is_shots_dir(x) for x in p.relative_to(root).parts[:-1]):
            continue
        r = rows.setdefault(core.person_of(p, root), {"v": 0, "b": 0, "size": 0, "up": 0, "down": 0, "fav": 0,
                                                      "stars": []})
        lab = core.find_label(p, cache) or {}
        r["v" if core.media_kind(p) == "video" else "b"] += 1
        try:
            r["size"] += p.stat().st_size
        except OSError:
            pass
        if lab.get("manual"):
            r[lab["manual"]] += 1
        r["fav"] += bool(lab.get("fav"))
        if lab.get("stars"):
            r["stars"].append(lab["stars"])
    return [{"Account": k, "Videos": r["v"], "Bilder": r["b"], "MB": round(r["size"] / 1048576, 1),
             "👍": r["up"], "👎": r["down"], "⭐": r["fav"],
             "Ø Sterne": round(sum(r["stars"]) / len(r["stars"]), 1) if r["stars"] else None,
             "👍-Quote": round(100 * r["up"] / (r["up"] + r["down"])) if r["up"] + r["down"] else None}
            for k, r in sorted(rows.items(), key=lambda x: -x[1]["size"])]


# ==========================================================================
# 4. Abos und zuletzt benutzte Ordner
# ==========================================================================
def abos() -> list[dict]:
    return [a for a in core.SAVED.get("abos", []) if isinstance(a, dict) and a.get("id")]


def abo_add(spec: dict) -> bool:
    """Speichert einen Download als Abo. False, wenn es ihn schon gibt."""
    keep = {k: spec[k] for k in ("source", "label", "url", "target", "videos", "images", "limit")}
    keep["target"] = str(keep["target"])
    keep["id"] = hashlib.sha1(f"{keep['source']}|{keep['url']}|{keep['target']}".encode()).hexdigest()[:12]
    with core._SETTINGS_LOCK:
        cur = abos()
        if any(a["id"] == keep["id"] for a in cur):
            return False
        core.persist(abos=cur + [keep])
    return True


def abo_remove(abo_id: str) -> None:
    with core._SETTINGS_LOCK:
        core.persist(abos=[a for a in abos() if a["id"] != abo_id])


def abo_result(abo_id: str, new: int, error: str = "") -> None:
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    with core._SETTINGS_LOCK:
        core.persist(abos=[{**a, "last": now, "new": new, "error": error[:120]} if a["id"] == abo_id else a
                           for a in abos()])


def recent_add(folder) -> None:
    folder = str(folder)
    core.persist(recent_dirs=([folder] + [d for d in core.SAVED.get("recent_dirs", []) if d != folder])[:8])


def recents() -> list[str]:
    return [d for d in core.SAVED.get("recent_dirs", []) if os.path.isdir(d)]


def my_tags_add(tags) -> None:
    have = core.SAVED.get("my_tags", [])
    new = sorted({*have, *tags}, key=str.lower)
    if new != have:
        core.persist(my_tags=new)

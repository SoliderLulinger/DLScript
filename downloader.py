"""
TikTok Downloader – Oberfläche (Streamlit)
==========================================
Die Logik steckt in tt_core.py (Downloads, Markierungen), tt_jobs.py (Warteschlange),
tt_channels.py (Meine TikTok-Kanäle) und tt_extra.py (Aufräumen, Duplikate, Statistik, Abos),
tt_style.py (Aussehen). Alle Dateien liegen im selben Ordner.

Aufbau:
  Links:   laufende Aufträge, darunter die Reiter
           ⬇ Download   – Quelle, Ziel, Start; Einstellungen, TikTok-Anmeldung, Gelbooru-Preload, Verlauf
           🔔 Neues      – Meine TikTok-Kanäle und Abos: nur laden, was dazugekommen ist
           🗂 Medien     – Medien laden, Screenshots aus Videos, Metadaten
           🧹 Aufräumen  – nach Bewertung aussortieren/kopieren/verschieben, Duplikate, Statistik
  Rechts:  🖼 Galerie, ⚡ Schnell-Bewertung, Kanal-Liste oder Duplikat-Vergleich

Start:  python -m streamlit run downloader.py   (oder start_downloader.bat / .sh)
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tt_channels as chan  # noqa: E402
import tt_core as core  # noqa: E402
import tt_extra as extra  # noqa: E402
import tt_jobs as jobs  # noqa: E402
import tt_style as style  # noqa: E402
from tt_core import SAVED, persist, rel, resolve_path  # noqa: E402

def ensure_theme():
    """Schreibt das dunkle Design in .streamlit/config.toml (greift ab dem naechsten Start).
    Gibt True zurueck, wenn das Design gerade neu eingetragen wurde."""
    try:
        if st.get_option("theme.base") == "dark" and \
                str(st.get_option("theme.backgroundColor")).lower() == "#0b0f1a":
            return False
        cfg = Path(__file__).resolve().parent / ".streamlit" / "config.toml"
        cfg.parent.mkdir(exist_ok=True)
        old = cfg.read_text(encoding="utf-8") if cfg.exists() else "[browser]\ngatherUsageStats = false\n"
        rest = re.sub(r"(?ms)^\[theme\].*?(?=^\[|\Z)", "", old).rstrip() + "\n\n"
        cfg.write_text(rest + style.DARK_THEME, encoding="utf-8")
        return True
    except Exception:
        return False


st.set_page_config(page_title=f"TikTok Downloader v{core.VERSION}", layout="wide")

# Nach einem Update im laufenden Betrieb lädt Streamlit nur diese Datei neu, nicht tt_core.py.
# Dann passen Versionen nicht zusammen -> klare Anweisung statt Fehlermeldung.
_disk_version = core._read_version() if hasattr(core, "_read_version") else core.VERSION
if getattr(core, "CORE_API", 0) < 27:
    st.error("⚠️ Die Datei **tt_core.py** ist älter als **downloader.py** – das Update wurde nicht vollständig "
             f"eingespielt. Geladen wurde: `{getattr(core, '__file__', '?')}`. Bitte das Programm schließen und "
             "`tt_core.py` aus dem aktuellen Update bzw. Komplettpaket in genau diesen Ordner kopieren "
             "(alte Datei ersetzen), danach neu starten.")
    st.stop()
try:
    _st_ver = tuple(int(x) for x in re.findall(r"\d+", st.__version__)[:2])
except ValueError:
    _st_ver = (0, 0)
if _st_ver < (1, 49):
    st.error(f"⚠️ Streamlit {st.__version__} ist zu alt (nötig: 1.49 oder neuer). Bitte das Programm schließen und "
             "start_downloader.bat bzw. start_downloader.sh erneut starten – dabei wird Streamlit aktualisiert.")
    st.stop()
if _disk_version != core.VERSION:
    st.error(f"🔄 Update erkannt (v{core.VERSION} → v{_disk_version}). Bitte das Programm **komplett neu "
             "starten**: Konsolenfenster schließen und start_downloader.bat erneut ausführen.")
    st.stop()

_INJECT_HTML = (
    "<script>(function(){try{var d=window.parent.document;"
    "if(d.getElementById('lazy-video-js'))return;"
    "var s=d.createElement('script');s.id='lazy-video-js';"
    "s.textContent=" + json.dumps(style.PAGE_JS) + ";d.head.appendChild(s);}catch(e){}})();</script>"
)
try:
    if hasattr(st, "iframe"):  # neuere Streamlit-Versionen (components.html ist dort veraltet)
        st.iframe(_INJECT_HTML, height=1)
    else:
        components.html(_INJECT_HTML, height=0)
except Exception:  # noqa: BLE001  (Lazy Loading ist nur eine Optimierung)
    pass

st.markdown(style.CSS, unsafe_allow_html=True)
if st.get_option("theme.base") == "dark":
    st.markdown("<style>\n" + style.DARK_EXTRA + "</style>", unsafe_allow_html=True)

if ensure_theme():
    st.info("🌙 Dunkles Design wurde eingetragen – bitte das Programm einmal neu starten, dann ist es aktiv.")



PAGE_SIZES = [12, 24, 50]
PAGE_SIZE = SAVED.get("page_size") if SAVED.get("page_size") in PAGE_SIZES else 50  # Medien pro Galerie-Seite


def esc(text) -> str:
    """Namen und Pfade für Beschriftungen: Zeichen wie _ * [ ] $ oder \\ sonst als Formatierung gelesen."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!$~|<>])", r"\\\1", str(text))


def count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def show_video(path: str, key: str):
    """Video stumm, automatisch und in Schleife. Ein eindeutiger Alt-Text macht jedes Element
    unverwechselbar. Ältere Streamlit-Versionen kennen 'alt' nicht und lehnen dann ein zweites, inhaltlich
    identisches Video ab -> statt eines Absturzes erscheint ein Hinweis auf das Duplikat."""
    base = {"autoplay": True, "muted": True, "loop": True}
    for kwargs in ({**base, "alt": f"{Path(path).name} [{key}]"}, base, {}):
        try:
            st.video(path, **kwargs)
            return
        except TypeError:  # ältere Streamlit-Version kennt einzelne Optionen nicht
            continue
        except Exception as e:  # noqa: BLE001
            if "Duplicate" in type(e).__name__:
                st.info("🎬 Duplikat: inhaltlich identisch mit einem anderen Video auf dieser Seite.")
                return
            raise


def _tabs(labels: list, key: str):
    """Reiter; mit Schlüssel (neuere Streamlit-Versionen), damit der gewählte Reiter beim Neuaufbau bleibt."""
    try:
        return st.tabs(labels, key=key)
    except TypeError:
        return st.tabs(labels)


def _toast(msg: str, icon: str = "✅"):
    try:
        st.toast(msg, icon=icon)
    except Exception:  # noqa: BLE001
        pass


# ==========================================================================
# Callbacks: Galerie, Screenshots
# ==========================================================================
def manual_cb(path: str, action: str):
    """👍 / 👎 / ⭐ unter einem Medium: Markierung speichern (markierungen.json im Ordner)."""
    if not core.set_manual(path, action):
        mark_failed()


def mark_failed():
    _toast("Markierung konnte nicht gespeichert werden (Ordner schreibgeschützt?).", "⚠️")


def stars_cb(path: str):
    """Sterne unter einem Medium (nochmal derselbe Stern nimmt sie zurück)."""
    v = st.session_state.get(f"stars::{path}")
    if not core.set_mark(path, stars=None if v is None else int(v) + 1):
        mark_failed()


def tags_cb(path: str, key: str):
    tags = list(dict.fromkeys(x.strip() for x in st.session_state.get(key) or [] if x.strip()))
    if core.set_mark(path, tags=tags):
        extra.my_tags_add(tags)
    else:
        mark_failed()


def reveal_cb(path: str):
    try:
        extra.reveal(path)
    except RuntimeError as e:
        _toast(str(e), "⚠️")


def more_menu(path: str, label: dict, prefix: str = "more"):
    """Aufklappmenü eines Mediums: eigene Tags, im Explorer zeigen."""
    tags = label.get("tags", [])
    with st.popover(f"🏷 {len(tags)}" if tags else "⋯", width="stretch"):
        st.caption(esc(Path(path).name))
        k = f"{prefix}_tags::{path}"
        st.session_state[k] = list(tags)
        st.multiselect("Eigene Tags", sorted({*SAVED.get("my_tags", []), *tags}, key=str.lower), key=k,
                       accept_new_options=True, placeholder="Wählen oder neu eintippen …", on_change=tags_cb,
                       args=(path, k))
        st.button("📂 Im Explorer zeigen", key=f"{prefix}_rev::{path}", on_click=reveal_cb, args=(path,),
                  width="stretch")


def toggle_shot_sel(path: str):
    """Haken '📸 Screenshots' unter einem Video gesetzt/entfernt."""
    sel = list(st.session_state.shot_sel)
    if st.session_state.get(f"shotsel::{path}"):
        if path not in sel:
            sel.append(path)
    elif path in sel:
        sel.remove(path)
    st.session_state.shot_sel = sel


def shot_remove_cb(path: str):
    st.session_state.shot_sel = [p for p in st.session_state.shot_sel if p != path]


def shot_select_cb(mode: str):
    """Videos für Screenshots wählen: 'page' (diese Galerie-Seite), 'shown' (alle gefilterten),
    'all' (alle geladenen) oder 'none'."""
    if mode == "none":
        st.session_state.shot_sel = []
        return
    if mode == "page":
        src = st.session_state.get("media_page_items") or []
    elif mode == "shown" and st.session_state.get("media_shown") is not None:
        src = st.session_state.media_shown
    else:
        src = st.session_state.media_list
    vids = [p for p in src if core.media_kind(p) == "video"]
    st.session_state.shot_sel = list(dict.fromkeys(list(st.session_state.shot_sel) + vids))


# ==========================================================================
# Galerie
# ==========================================================================
class Gallery:
    """Raster aus Videos/Bildern. marks=True: 👍 👎 ⭐, Sterne, Tags und Auswahl für Screenshots."""

    def __init__(self, container, cols: int, marks: bool = False):
        self.container, self.grid, self.marks = container, cols, marks
        self.count, self.cols, self._cache = 0, None, {}

    def add(self, path: str):
        if self.count % self.grid == 0:
            self.cols = self.container.columns(self.grid)
        uid = f"gal{self.count}"
        with self.cols[self.count % self.grid]:
            show_medium(path, uid)
            if self.marks:
                self._manual_buttons(core.find_label(path, self._cache) or {}, path)
                if core.media_kind(path) == "video":
                    _k = f"shotsel::{path}"
                    st.session_state[_k] = path in st.session_state.shot_sel
                    st.checkbox("📸 Screenshots", key=_k, on_change=toggle_shot_sel, args=(path,),
                                help="Video für '🗂 Medien → Screenshots aus Videos' auswählen.")
            name = Path(path).name
            st.caption(esc(name if len(name) <= 38 else name[:35] + "…"))
        self.count += 1

    @staticmethod
    def _manual_buttons(label: dict, path: str):
        """Eigenes Urteil: 👍 gut, 👎 schlecht, ⭐ Favorit, 1–5 Sterne, eigene Tags."""
        m1, m2, m3 = st.columns(3, gap="small")
        for col, act, icon, tip in ((m1, "up", "👍", "Gut"),
                                    (m2, "down", "👎", "Schlecht"),
                                    (m3, "fav", "⭐", "Favorit")):
            on = bool(label.get("fav")) if act == "fav" else label.get("manual") == act
            col.button(icon, key=f"man::{act}::{path}", type="primary" if on else "secondary",
                       on_click=manual_cb, args=(path, act), help=tip, width="stretch")
        s1, s2 = st.columns([2, 1], gap="small", vertical_alignment="center")
        with s1:
            k = f"stars::{path}"
            st.session_state[k] = label["stars"] - 1 if label.get("stars") else None
            st.feedback("stars", key=k, on_change=stars_cb, args=(path,))
        with s2:
            more_menu(path, label)


def show_medium(path: str, uid: str):
    if not Path(path).is_file():
        st.caption("⚠️ Datei nicht mehr vorhanden")
    elif core.media_kind(path) == "image":
        try:
            st.image(path, width="stretch")
        except Exception:  # noqa: BLE001  (beschädigt oder unbekanntes Format)
            st.caption("⚠️ Bild nicht lesbar")
    else:
        show_video(path, f"{uid}::video")


# ---- Seiten ------------------------------------------------------------------
def _page_set(page: int):
    st.session_state.media_page = int(page)


def _page_pick():
    st.session_state.media_page = int(st.session_state.get("pg_sel", 1))


def page_slice(items: list, sig) -> tuple[int, int, list]:
    """Aktuelle Seite (1-basiert), Seitenzahl und die Einträge der Seite. Ändert sich die Liste oder ein Filter
    (sig), geht es zurück auf Seite 1."""
    n_pages = max(1, -(-len(items) // PAGE_SIZE))
    if st.session_state.get("media_page_sig") != sig:
        st.session_state.media_page_sig = sig
        st.session_state.media_page = 1
    page = min(max(1, int(st.session_state.get("media_page", 1) or 1)), n_pages)
    st.session_state.media_page = page
    return page, n_pages, items[(page - 1) * PAGE_SIZE: page * PAGE_SIZE]


def page_nav(page: int, n_pages: int, n_items: int, where: str):
    """Blättern: oben mit Seitenauswahl, unten (am Ende der Galerie) mit Zurück/Weiter."""
    if n_pages <= 1:
        return
    a, b = (page - 1) * PAGE_SIZE + 1, min(page * PAGE_SIZE, n_items)
    c1, c2, c3 = st.columns([1, 2, 1])
    c1.button("◀ Zurück", key=f"pg_prev_{where}", on_click=_page_set, args=(page - 1,), disabled=page <= 1,
              width="stretch")
    if where == "top":
        st.session_state["pg_sel"] = page
        c2.selectbox("Seite", list(range(1, n_pages + 1)), key="pg_sel", on_change=_page_pick,
                     label_visibility="collapsed",
                     format_func=lambda p: f"Seite {p} von {n_pages}  ·  Medien "
                                           f"{(p - 1) * PAGE_SIZE + 1}–{min(p * PAGE_SIZE, n_items)}")
    else:
        c2.markdown(f"<div class='tt-pageinfo'>Seite {page} von {n_pages} · Medien {a}–{b} von {n_items}</div>",
                    unsafe_allow_html=True)
    c3.button("Weiter ▶", key=f"pg_next_{where}", on_click=_page_set, args=(page + 1,), disabled=page >= n_pages,
              width="stretch")


def show_page(nav_box, container, items: list, sig, marks: bool, empty_msg: str):
    """Eine Seite (PAGE_SIZE Medien) mit Blättern oben (nav_box) und unten (am Ende des Scrollbereichs)."""
    page, n_pages, part = page_slice(items, sig)
    st.session_state.media_page_items = part if marks else []
    with nav_box:
        page_nav(page, n_pages, len(items), "top")
    if not items:
        with container:
            st.info(empty_msg)
        return
    with container:
        st.markdown(f"<div class='tt-page-marker' data-page='{page}'></div>", unsafe_allow_html=True)
    g = Gallery(container, GRID_COLS, marks=marks)
    for p in part:
        g.add(p)
    if n_pages > 1:
        with container:
            st.divider()
            page_nav(page, n_pages, len(items), "bottom")


# ==========================================================================
# Geladenes Material (Auswahl, Laden, Umschalten)
# ==========================================================================
st.session_state.setdefault("media_list", [])      # das geladene Material (Pfade)
st.session_state.setdefault("media_src", [])       # Ordner, aus denen geladen wurde
st.session_state.setdefault("media_marked_only", False)
st.session_state.setdefault("incl_sub", False)
st.session_state.setdefault("live_ids", set())     # Downloads dieser Sitzung seit dem letzten Leerlauf
st.session_state.setdefault("dup_sel", set())      # zum Aussortieren angehakte Duplikate
st.session_state.setdefault("shot_sel", [])         # für Screenshots angehakte Videos (Pfade)


def refresh_media():
    """Liste des geladenen Materials aus den gemerkten Ordnern neu aufbauen."""
    if not st.session_state.media_src:
        return
    files = core.collect_media([Path(f) for f in st.session_state.media_src],
                               st.session_state.incl_sub, st.session_state.media_marked_only)
    st.session_state.media_list = [str(p) for p in files]
    _keep = set(st.session_state.media_list)
    st.session_state.shot_sel = [p for p in st.session_state.shot_sel if p in _keep]
    st.session_state.view = "media"
    _c: dict = {}
    extra.my_tags_add({x for p in files for x in (core.find_label(p, _c) or {}).get("tags", [])})


def load_media(folders, only_marked: bool):
    st.session_state.media_src = [str(f) for f in folders]
    st.session_state.media_marked_only = only_marked
    refresh_media()


# ---- Ordner frei im Explorer wählen --------------------------------------------
def apply_folder(d: str, apply, args=()):
    """Gewählten Ordner übernehmen und für '🕘' merken."""
    if not Path(d).is_dir():
        st.session_state.pick_msg = f"Den Ordner '{esc(d)}' gibt es nicht mehr."
        return
    extra.recent_add(d)
    apply(d, *args)


def open_explorer_cb(title: str, start: str, apply, args=()):
    try:
        d = core.pick_folder(title, start)
    except RuntimeError as e:
        st.session_state.pick_msg = str(e)
        return
    if d:
        apply_folder(d, apply, args)


def folder_buttons(label: str, key: str, title: str, start, apply, args=(), help: str | None = None):
    """Knopf 'im Explorer wählen' und daneben 🕘 mit den zuletzt benutzten Ordnern."""
    a, b = st.columns([4, 1], gap="small")
    a.button(label, key=key, width="stretch", on_click=open_explorer_cb, args=(title, str(start), apply, args),
             help=help)
    with b.popover("🕘", width="stretch", help="Zuletzt benutzte Ordner"):
        last = extra.recents()
        if not last:
            st.caption("Hier erscheinen die Ordner, die du im Explorer gewählt hast.")
        for i, d in enumerate(last):
            st.button(f"📁 {esc(d)}", key=f"{key}_r{i}", width="stretch", on_click=apply_folder, args=(d, apply, args))


def _root_dir() -> Path:
    return resolve_path(st.session_state.get("out_root_in") or "downloads")


def set_root(d: str):
    st.session_state.out_root_in = rel(d)


def set_free_target(path: str):
    """Zielordner, der auch außerhalb des Hauptordners liegen darf ("" = keiner)."""
    st.session_state.dl_target = st.session_state.dl_free = path
    persist(dl_target=path, dl_free=path)


def set_meta_dir(d: str):
    st.session_state.meta_dir = d


def set_saved_dir(d: str, name: str):
    persist(**{name: d})


def load_folder(d: str):
    """Beliebigen Ordner (auch außerhalb des Hauptordners) in die Galerie laden."""
    load_cb([d], False)


def set_shot_videos(d: str):
    """Ordner mit Videos: in die Galerie laden und alle Videos darin für Screenshots anhaken."""
    vids = [str(p) for p in core.collect_media([Path(d)], st.session_state.incl_sub) if core.media_kind(p) == "video"]
    if not vids:
        st.session_state.pick_msg = f"In '{esc(rel(d))}' liegen keine Videos." + (
            "" if st.session_state.incl_sub else " Liegen sie in Unterordnern? Dann 'Auch Unterordner einbeziehen' "
                                                 "einschalten und den Ordner erneut wählen.")
        return
    load_media([Path(d)], False)
    st.session_state.shot_sel = vids
    st.session_state.load_msg = {"kind": "ok"}


def chosen_folder(path: str, key: str, on_click, args=()):
    """Frei gewählten Ordner anzeigen, mit ✕ zum Zurücknehmen."""
    a, b = st.columns([6, 1], vertical_alignment="center")
    a.markdown(f"📁 {esc(path)}" + ("" if Path(path).is_dir() else "  \n⚠️ Ordner nicht gefunden"))
    b.button("✕", key=key, on_click=on_click, args=args, width="stretch", help="Auswahl zurücknehmen")


def meta_read_cb(folders: list):
    """Metadaten: alle Dateien der gewählten Ordner (sonst das geladene Material) auslesen."""
    if folders:
        files = [str(p) for p in core.collect_media([Path(f) for f in folders], st.session_state.incl_sub, False)]
    else:
        files = list(st.session_state.media_list)
    if not files:
        st.session_state.meta_msg = ("warn", "Im gewählten Ordner liegen keine Videos oder Bilder."
                                     + ("" if st.session_state.incl_sub else " Unterordner sind ausgeschaltet.")
                                     if folders else "Bitte einen Ordner wählen oder Material laden.")
        return
    st.session_state.meta_list = core.collect_meta(files)
    st.session_state.meta_msg = ("ok", f"{len(files)} Dateien ausgelesen.")


def meta_fill_cb():
    """Fehlende Kategorien für ältere Dateien ergänzen (API mit Key, sonst Beitragsseite)."""
    metas = st.session_state.get("meta_list", [])
    try:
        n = core.fill_categories(metas, SAVED.get("gb_user", ""), SAVED.get("gb_key", ""))
    except Exception as e:  # noqa: BLE001
        st.session_state.meta_msg = ("error", f"Kategorien konnten nicht ergänzt werden: {e}")
        return
    st.session_state.meta_list = core.collect_meta([m["datei"] for m in metas])
    st.session_state.meta_msg = ("ok", f"Kategorien für {n} Dateien ergänzt.")


def meta_show_cb(paths: list):
    st.session_state.media_list = list(paths)
    st.session_state.shot_sel = []
    st.session_state.media_src = []
    st.session_state.view = "media"


def load_cb(folders: list, only_marked: bool):
    """Klick auf 'Medien laden': läuft VOR dem Neuaufbau der Seite, damit Galerie und Knöpfe sofort das
    neue Material kennen."""
    if not folders:
        st.session_state.load_msg = {"kind": "warn", "text": "Bitte unter 'Medien laden' mindestens einen Ordner "
                                                             "wählen."}
        return
    old = (list(st.session_state.media_list), list(st.session_state.media_src),
           st.session_state.media_marked_only)
    old_sel = list(st.session_state.shot_sel)
    st.session_state.shot_sel = []  # neues Material: alte Screenshot-Haken gelten nicht mehr
    load_media([Path(f) for f in folders], only_marked)
    if not st.session_state.media_list:
        st.session_state.shot_sel = old_sel
        (st.session_state.media_list, st.session_state.media_src, st.session_state.media_marked_only) = old
        st.session_state.load_msg = {"kind": "error", "text": (
            "Kein markiertes Material gefunden. Markiere Medien mit 👍 👎 ⭐ oder wähle andere Ordner."
            if only_marked else "In den gewählten Ordnern liegen keine Videos oder Bilder.")}
    else:
        st.session_state.load_msg = {"kind": "ok"}


def show_files_cb(files: list):
    """Heruntergeladene Dateien als geladenes Material zeigen."""
    st.session_state.media_list = [f for f in files if Path(f).is_file()]
    st.session_state.shot_sel = []
    st.session_state.media_src = []
    st.session_state.view = "media"


def queue_specs(specs: list):
    """Aufträge für den Hintergrund einreihen und kurz melden, was passiert ist."""
    new = [i for i in map(jobs.enqueue, specs) if i]
    n = len(new)
    st.session_state.live_ids.update(new)
    st.session_state.had_active = st.session_state.get("had_active") or bool(new)
    if n:
        _toast(count(n, "Auftrag", "Aufträge") + " gestartet oder in der Warteschlange.", "⏳")
    if n < len(specs):
        _toast(f"{len(specs) - n} schon in der Warteschlange.", "ℹ️")


def abo_run_cb(abo_id: str | None = None):
    queue_specs([{**a, "abo": a["id"]} for a in extra.abos() if abo_id in (None, a["id"])])


def toggle_sub():
    st.session_state.incl_sub = not st.session_state.incl_sub
    refresh_media()


# ---- ⚡ Schnell-Bewertung ---------------------------------------------------------
def quick_start_cb(only_new: bool):
    items = st.session_state.get("media_shown") or []
    cache: dict = {}
    if only_new:
        items = [p for p in items if not core.is_rated(core.find_label(p, cache))]
    st.session_state.qr_list, st.session_state.qr_idx = [str(p) for p in items], 0
    st.session_state.view = "quick"


def quick_cb(idx: int, **mark):
    """Markierung setzen und weiter. idx steckt im Knopf: schnelles Doppeldrücken überspringt kein Medium."""
    if mark and not core.set_mark(st.session_state.qr_list[idx], **mark):
        mark_failed()
        return
    st.session_state.qr_idx = idx + 1


def quick_go_cb(idx: int):
    st.session_state.qr_idx = max(0, idx)


# ---- 👥 Meine TikTok-Kanäle --------------------------------------------------------
def chan_add(items: list, where: str):
    n = chan.add(items)
    st.session_state.chan_msg = (("ok", f"{n} Kanäle ergänzt, {len(items) - n} standen schon in der Liste.") if items
                                 else ("warn", f"Keine Kanäle gefunden ({where})."))
    if items:
        st.session_state.view = "channels"


def chan_local_cb():
    chan_add(chan.local_accounts(_root_dir()), "keine schon geladenen TikTok-Accounts im Hauptordner")


def chan_check_cb(names: list):
    """Prüfung einreihen; danach sind die Kanäle mit Neuem angehakt."""
    queue_specs([{"source": "kanäle", "label": count(len(names), "Kanal prüfen", "Kanäle prüfen"), "url": ",".join(names), "names": names,
                  "target": str(_root_dir()), "videos": True, "images": False,
                  "depth": int(SAVED.get("chan_depth", 30))}])
    st.session_state.chan_preselect = True
    st.session_state.view = "channels"


def chan_load_cb(todo: dict):
    """Nur die fehlenden Videos der angehakten Kanäle laden (je Kanal ein Auftrag)."""
    queue_specs([{"source": "tiktok", "label": f"@{n}", "url": n, "target": str(_root_dir() / n), "videos": True,
                  "images": False, "limit": 0, "only_urls": urls} for n, urls in todo.items()])


def chan_remove_cb(names: list):
    chan.remove(names)
    st.session_state.chan_sel = set()


# ---- 🧹 Aufräumen ----------------------------------------------------------------
CLEAN_WHAT = {
    "👎 Schlecht": lambda x: x.get("manual") == "down",
    "⭐ Favoriten": lambda x: bool(x.get("fav")),
    "👍 Gut": lambda x: x.get("manual") == "up",
    "4 Sterne und mehr": lambda x: x.get("stars", 0) >= 4,
    "2 Sterne und weniger": lambda x: 1 <= x.get("stars", 0) <= 2,
    "Alle ohne Bewertung": lambda x: not core.is_rated(x),
    "Alles": lambda x: True,
}
CLEAN_HOW = {"🗑 In den Papierkorb": "trash", "📋 Kopieren": "copy", "➡ Verschieben": "move"}


def plan_cb(how: str, paths: list, dest: str = ""):
    """Aktion vormerken; ausgeführt wird sie erst nach der Rückfrage (Kopieren sofort)."""
    st.session_state.plan = {"how": how, "paths": list(paths), "dest": dest, "go": how == "copy"}


def plan_go_cb():
    if st.session_state.get("plan"):
        st.session_state.plan["go"] = True


def plan_cancel_cb():
    st.session_state.plan = None


def shots_cb(paths: list, n: int, overwrite: bool, out_root: str):
    queue_specs([{"source": "screenshots", "label": "Screenshots aus " + count(len(paths), "Video", "Videos"),
                  "url": "|".join(paths), "target": out_root, "paths": paths, "n": n, "overwrite": overwrite,
                  "out_root": out_root or None}])
    st.session_state.shots_over = False  # gilt nur für einen Lauf


def dup_go_cb(level: str):
    paths = list(st.session_state.media_list)
    queue_specs([{"source": "duplikate", "label": "Duplikate in " + count(len(paths), "Medium", "Medien"),
                  "url": "|".join(paths), "target": level, "paths": paths, "level": level}])


def drop_missing():
    """Gelöschte und verschobene Dateien aus allen Listen nehmen."""
    ss = st.session_state
    ss.media_list = [p for p in ss.media_list if Path(p).is_file()]
    _keep = set(ss.media_list)
    ss.shot_sel = [p for p in ss.shot_sel if p in _keep]
    ss.meta_list = [m for m in ss.get("meta_list", []) if Path(m["datei"]).is_file()]
    groups = [{**g, "items": [x for x in g["items"] if Path(x["path"]).is_file()]} for g in ss.get("dupes") or []]
    ss.dupes = [g for g in groups if len(g["items"]) > 1] if ss.get("dupes") is not None else None


# ---- Duplikate --------------------------------------------------------------------
DUP_PAGE = 10


def dup_suggest_cb(groups: list):
    """In den Gruppen alles außer dem besten Exemplar anhaken."""
    for g in groups:
        for i, x in enumerate(g["items"]):
            st.session_state[f"dup::{x['path']}"] = i > 0
            (st.session_state.dup_sel.add if i else st.session_state.dup_sel.discard)(x["path"])


def dup_none_cb():
    for x in st.session_state.dup_sel:
        st.session_state[f"dup::{x}"] = False
    st.session_state.dup_sel = set()


def dup_toggle_cb(path: str):
    (st.session_state.dup_sel.add if st.session_state.get(f"dup::{path}")
     else st.session_state.dup_sel.discard)(path)


def dup_page_cb(page: int):
    st.session_state.dup_page = page


def view_cb(name: str):
    st.session_state.view = name


def sub_button(key: str):
    """Schalter 'Unterordner' (ein gemeinsamer Wert für Medien laden, Screenshots und Metadaten)."""
    st.session_state[key] = st.session_state.incl_sub
    st.toggle("Auch Unterordner einbeziehen", key=key, on_change=toggle_sub,
              help="Aus: nur Dateien direkt in den gewählten Ordnern. An: alle Videos und Bilder in allen "
                   "Unterordnern. Gilt für Medien laden, Screenshots und Metadaten.")


def redo_cb(idx: int):
    hist = core.history_load()
    if 0 <= idx < len(hist):
        h = hist[idx]
        queue_specs([{k: h.get(k) for k in ("source", "label", "url", "target", "videos", "images")}
                     | {"limit": SAVED.get("limit_tt", 0) if h["source"] == "tiktok" else SAVED.get("limit_other", 50)}])


TREE_MAX = 1000  # mehr Ordner zeigt der Baum nicht (z. B. wenn ein ganzes Laufwerk gewählt ist)


def folder_tree(root: Path, with_pics: bool = False) -> list[tuple[Path, int]]:
    """Ordner unterhalb von root als Liste (Ordner, Tiefe), höchstens TREE_MAX; Tool-Ordner werden ausgeblendet.
    'pics'- und Screenshot-Ordner nur mit with_pics (als eigene, anhakbare Ordner)."""
    hidden = {core.PICS_DIRNAME} if not with_pics else set()
    out: list[tuple[Path, int]] = []

    def is_shown(name: str) -> bool:
        return not (name in hidden or core.is_hidden_dir(name) or name.startswith(".")
                    or (not with_pics and core.is_shots_dir(name)))

    def walk(folder: Path, depth: int):
        if len(out) >= TREE_MAX:
            return
        out.append((folder, depth))
        for sub in core.scan_dir(folder)[0]:
            if is_shown(sub.name):
                walk(sub, depth + 1)

    walk(root, 0)
    return out


def tree_hint(tree: list):
    if len(tree) >= TREE_MAX:
        st.caption(f"⚠️ Sehr viele Ordner: nur die ersten {TREE_MAX} werden angezeigt. Wähle besser einen kleineren "
                   "Hauptordner.")


def pick_dl_target(path_str: str):
    """Haken gesetzt/entfernt: genau ein Zielordner bleibt gewählt."""
    if st.session_state.get(f"dlt::{path_str}"):
        st.session_state.dl_target = path_str
    elif st.session_state.get("dl_target") == path_str:
        st.session_state.dl_target = ""


def create_dl_folder(base: str):
    """Neuen Unterordner unter dem Zielordner (oder Zielordner selbst) anlegen und auswählen."""
    name = core._safe(st.session_state.get("dl_newname", "").strip())
    if not name:
        return
    try:
        new = Path(base) / name
        new.mkdir(parents=True, exist_ok=True)
        set_free_target(str(new))
        st.session_state.dl_newname = ""
    except OSError as e:
        st.session_state.dl_new_err = str(e)


def create_dl_root(root: str):
    try:
        Path(root).mkdir(parents=True, exist_ok=True)
        st.session_state.dl_target = root
    except OSError as e:
        st.session_state.dl_new_err = str(e)


def _tree_checkbox(text: str, key: str, depth: int, **kw) -> bool:
    """Checkbox, je nach Tiefe im Ordnerbaum eingerückt."""
    if depth:
        _, cell = st.columns([depth, 12])
        with cell:
            return st.checkbox(text, key=key, **kw)
    return st.checkbox(text, key=key, **kw)


# ==========================================================================
# Kopfbereich: Titel und Ansicht
# ==========================================================================
_hd1, _hd2 = st.columns([4, 1], vertical_alignment="center")
_hd1.markdown(
    f"<div class='tt-head'><span class='tt-title'>TikTok Downloader</span>"
    f"<span class='tt-ver'>Version {core.VERSION}</span></div>",
    unsafe_allow_html=True)
with _hd2.popover("⚙ Ansicht", width="stretch"):
    col_pct = st.slider(
        "↔ Breite der linken Spalte", 20, 70, int(SAVED.get("col_pct", 38)), format="%d%%",
        help="Verbreitert die linke Spalte, um mehr Text zu lesen. Wird gespeichert.",
    )
    gallery_h = st.slider(
        "↕ Höhe der Galerie (px)", 400, 2000, int(SAVED.get("gallery_h", 1000)), step=50,
        help="Die Galerie rechts bekommt eine eigene Scrollleiste und scrollt getrennt von der Seite. "
             "Wird gespeichert.",
    )
    PAGE_SIZE = st.segmented_control("Medien pro Seite", PAGE_SIZES, default=PAGE_SIZE, key="page_size_in",
                                     help="Weniger ist schneller, vor allem bei vielen oder großen Videos.") or PAGE_SIZE
persist(col_pct=col_pct, gallery_h=gallery_h, page_size=PAGE_SIZE)
_right = 100 - col_pct
GRID_COLS = 4 if _right >= 60 else 3 if _right >= 45 else 2

col_left, col_right = st.columns([col_pct, _right], gap="large")

# Standardwerte, falls ein Bereich gerade nicht angezeigt wird 
raw_names = cd_urls = gb_tags = ""
gb_user, gb_key = SAVED.get("gb_user", ""), SAVED.get("gb_key", "")
ck = {"mode": SAVED.get("cookie_mode", "none"), "browser": SAVED.get("cookie_browser", "brave"),
      "profile": SAVED.get("cookie_profile", ""), "file": SAVED.get("cookie_file", "cookies.txt")}

# ==========================================================================
# Linke Spalte
# ==========================================================================
with col_left:
    jobs_area = st.container()
    progress_area = st.container()
    tab_dl, tab_new, tab_media, tab_clean = _tabs(["⬇ Download", "🔔 Neues", "🗂 Medien", "🧹 Aufräumen"], key="left_tab")

    # ======================================================================
    # Reiter: Download (Was? -> Wohin? -> Start, darunter Seltenes)
    # ======================================================================
    with tab_dl:
        SOURCES = ["TikTok", "Cyberdrop / Turbo / Bunkr", "Gelbooru"]
        _saved_src = SAVED.get("source", "TikTok")
        source = st.selectbox(
            "Quelle", SOURCES, index=SOURCES.index(_saved_src) if _saved_src in SOURCES else 0,
            help="Wähle, woher geladen wird. Darunter erscheinen die passenden Felder.",
        )
        persist(source=source)

        if source == "TikTok":
            raw_names = st.text_area(
                "Accounts (Username oder Profil-URL, einer pro Zeile)",
                placeholder="khaby.lame\n@mrbeast\nhttps://www.tiktok.com/@charlidamelio",
                height=110,
            )
        elif source == "Cyberdrop / Turbo / Bunkr":
            st.caption("Album-Links (cyberdrop.cr/a/…, turbo.cr/a/… oder bunkr.cr/a/…), einer pro Zeile. "
                       "Nur für Material, das du nutzen darfst, z. B. Creator, die zugestimmt haben.")
            cd_urls = st.text_area("Album-Links", height=110,
                                   placeholder="https://cyberdrop.cr/a/abc123\nhttps://turbo.cr/a/xyz789\n"
                                               "https://bunkr.cr/a/def456")
        else:
            gb_tags = st.text_input(
                "Suchbegriffe (Tags, mit Leerzeichen) oder Gelbooru-Link",
                value=SAVED.get("gb_tags", ""), placeholder="dancing 1girl",
                help="Tags ausschließen mit Minus davor, z. B. '-black_hair' (Material mit diesem Tag wird "
                     "nicht geladen). Nur Videos: Tag 'video' wird ergänzt. Nur Bilder: '-video' "
                     "schließt Videos aus. Geladen wird immer die Originaldatei in voller Auflösung.",
            )
            persist(gb_tags=gb_tags.strip())

        want_videos, want_images = True, False
        if source != "TikTok":
            _c1, _c2 = st.columns(2)
            want_videos = _c1.checkbox("🎬 Videos laden", value=bool(SAVED.get("dl_videos", True)))
            want_images = _c2.checkbox("🖼 Bilder laden", value=bool(SAVED.get("dl_images", False)))
            persist(dl_videos=want_videos, dl_images=want_images)

        st.session_state.setdefault("out_root_in", SAVED.get("out_root", "downloads"))

        def root_field():
            """Hauptordner: bei TikTok das Ziel, sonst unter Einstellungen."""
            value = st.text_input(
                "Hauptordner für Downloads", key="out_root_in",
                help="TikTok legt darin je Account einen Ordner an. 'Medien laden' zeigt die Ordner dieses "
                     "Hauptordners.")
            persist(out_root=value.strip())
            folder_buttons("📁 Hauptordner im Explorer wählen", "pick_root", "Hauptordner für Downloads wählen",
                           _root_dir(), set_root, help="Beliebigen Ordner als Hauptordner wählen.")
            return value

        dl_target: Path | None = None
        st.markdown("**Wohin?**")
        if source == "TikTok":
            out_root = root_field()
        else:
            out_root = st.session_state.out_root_in
            # Zielordner: Struktur anzeigen, Haken setzen = dort hinein wird geladen
            _root = resolve_path(out_root or "downloads")
            st.session_state.setdefault("dl_target", SAVED.get("dl_target", ""))
            st.session_state.setdefault("dl_free", SAVED.get("dl_free", ""))
            _t = Path(st.session_state.dl_target) if st.session_state.dl_target else None
            _inside = _t is not None and (_t == _root or _root in _t.parents)
            if _t and not (_t.is_dir() and (_inside or str(_t) == st.session_state.dl_free)):
                st.session_state.dl_target, _t = "", None  # Ordner weg oder anderer Hauptordner
            folder_buttons("📁 Zielordner im Explorer wählen", "pick_target", "Zielordner für den Download wählen",
                           _t or _root, set_free_target,
                           help="Der Ordner darf überall liegen, auch auf einem anderen Laufwerk.")
            if _t and not _inside:
                chosen_folder(str(_t), "clear_target", set_free_target, ("",))
            if not _root.is_dir():
                st.caption(f"Den Hauptordner '{rel(_root)}' gibt es noch nicht.")
                st.button("Hauptordner anlegen", on_click=create_dl_root, args=(str(_root),), key="dl_make_root")
            else:
                st.caption("Oder einen Ordner im Hauptordner anhaken:")
                _tree = folder_tree(_root)
                with st.container(height=200, border=True):
                    for _f, _d in _tree:
                        _k = f"dlt::{_f}"
                        st.session_state[_k] = (str(_f) == st.session_state.dl_target)
                        _tree_checkbox(f"📁 {esc(_f.name)}{'' if _d else ' (Hauptordner)'}", _k, _d,
                                       on_change=pick_dl_target, args=(str(_f),))
                tree_hint(_tree)
            if _t:
                dl_target = _t
                persist(dl_target=str(_t))
                st.caption(f"Geladen wird nach: **{esc(rel(_t))}**")
            else:
                st.caption("⬆ Wähle den Ordner, in den geladen werden soll.")
            if _t or _root.is_dir():
                _n1, _n2 = st.columns([3, 2])
                _n1.text_input("Neuer Unterordner", key="dl_newname", placeholder="z. B. anna",
                               label_visibility="collapsed")
                _n2.button("➕ Ordner anlegen", on_click=create_dl_folder,
                           args=(str(_t or _root),), key="dl_make_folder", width="stretch",
                           help="Legt einen neuen Ordner unter dem gewählten Ordner an und wählt ihn aus.")
            if st.session_state.get("dl_new_err"):
                st.warning(st.session_state.pop("dl_new_err"))

        _g1, _g2 = st.columns([3, 2], gap="small")
        go = _g1.button("⬇ Download starten", type="primary", width="stretch",
                        help="Läuft im Hintergrund. Läuft schon einer, kommt der neue in die Warteschlange.")
        abo_add = _g2.button("🔔 Als Abo merken", width="stretch", key="abo_add",
                             help="Speichert diese Eingabe samt Ziel. Unter '🔔 Neues' lädst du später mit einem Klick, "
                                  "was dazugekommen ist.")

        with st.expander("⚙ Einstellungen", expanded=False):
            if source == "TikTok":
                limit = st.number_input("Max. Videos pro Account (0 = alle)", 0, value=int(SAVED.get("limit_tt", 0)),
                                        step=10)
                persist(limit_tt=int(limit))
            else:
                limit = st.number_input("Max. Dateien pro Link/Suche (0 = alle)", 0,
                                        value=int(SAVED.get("limit_other", 50)), step=10,
                                        help="Zählt neue und schon vorhandene Dateien.")
                persist(limit_other=int(limit))
            sleep = st.slider("Pause zwischen Downloads (Sek.)", 0, 10, int(SAVED.get("sleep", 2)),
                              help="TikTok, Cyberdrop/Turbo/Bunkr: Pause nach jeder Datei. Gelbooru: Pause nur "
                                   "zwischen den Trefferseiten, die Dateien selbst laden parallel.")
            persist(sleep=sleep)
            if source == "Gelbooru":
                st.caption(f"⏸ Zusätzlich pausiert Gelbooru automatisch {core.GB_PAUSE_SECS} Sekunden nach je "
                           f"{core.GB_PAUSE_EVERY} geladenen Dateien.")
                _g1, _g2 = st.columns(2)
                gb_user = _g1.text_input("Gelbooru User-ID (optional)", value=SAVED.get("gb_user", ""))
                gb_key = _g2.text_input("Gelbooru API-Key (optional)", value=SAVED.get("gb_key", ""),
                                        type="password",
                                        help="Nicht nötig: ohne Konto und ohne Key lädt das Tool über die normalen "
                                             "Webseiten. Nur ausfüllen, wenn du die API nutzen willst. "
                                             "Wird in settings.json gespeichert.")
                persist(gb_user=gb_user.strip(), gb_key=gb_key.strip())
            if source != "TikTok":
                root_field()

        # ---- TikTok: Anmeldung ----
        if source == "TikTok":
            with st.expander("🍪 TikTok-Anmeldung (Cookies vom Browser)", expanded=False):
                st.caption("Das Tool nutzt die Cookies deines Browsers (darin steckt auch der msToken). "
                           "Du musst nichts kopieren, nur in diesem Browser bei tiktok.com angemeldet sein.")
                modes = {"Keine": "none", "Aus Browser lesen": "browser", "cookies.txt-Datei": "file"}
                _mv = list(modes.values())
                mode_label = st.radio("Cookie-Quelle", list(modes), horizontal=True,
                                      index=_mv.index(ck["mode"]) if ck["mode"] in _mv else 0)
                ck["mode"] = modes[mode_label]
                if ck["mode"] == "browser":
                    ck["browser"] = st.selectbox(
                        "Browser", core.BROWSERS,
                        index=core.BROWSERS.index(ck["browser"]) if ck["browser"] in core.BROWSERS else 0,
                        help="Den Browser vorher schließen, sonst ist die Cookie-Datenbank gesperrt.")
                    ck["profile"] = st.text_input(
                        "Profil (optional)", value=ck["profile"],
                        help="Nur nötig, wenn du in Brave mehrere Profile nutzt, z. B. 'Profile 1'.")
                elif ck["mode"] == "file":
                    ck["file"] = st.text_input(
                        "Pfad zur cookies.txt (relativ zu downloader.py)", value=ck["file"],
                        help="Export z. B. mit der Browser-Erweiterung 'Get cookies.txt LOCALLY'. "
                             "Der sicherste Weg, falls das direkte Auslesen nicht klappt.")
                persist(cookie_mode=ck["mode"], cookie_browser=ck["browser"],
                        cookie_profile=ck["profile"], cookie_file=ck["file"])
                if ck["mode"] != "none" and st.button("🍪 Cookies testen", width="stretch"):
                    try:
                        res = core.check_cookies(ck)
                        if res["count"] == 0:
                            st.error("Keine TikTok-Cookies gefunden. tiktok.com im Browser öffnen "
                                     "und anmelden, Browser schließen, erneut testen.")
                        else:
                            st.success(f"{res['count']} TikTok-Cookies gefunden.")
                            st.write(f"{'✅' if res['logged_in'] else '❌'} Angemeldet (sessionid)  ·  "
                                     f"{'✅' if res['mstoken'] else '❌'} msToken")
                            if not res["logged_in"]:
                                st.caption("Ohne Anmeldung klappt es oft trotzdem, bei Blockaden "
                                           "aber besser angemeldet.")
                    except Exception as e:  # noqa: BLE001
                        st.error(f"Cookies konnten nicht gelesen werden: {e}")
                        st.caption("Tipp: Browser komplett schließen. Bei Brave/Chrome unter Windows "
                                   "blockiert die Cookie-Verschlüsselung das Lesen manchmal. Dann die "
                                   "Option 'cookies.txt-Datei' verwenden.")

        # ---- Gelbooru: Preload ----
        if source == "Gelbooru":
            with st.expander("🔍 Preload: vor dem Download auswählen", expanded=bool(
                    st.session_state.get("gb_pre_posts"))):
                st.caption("Lädt Vorschaubilder ungesehener Posts in die Galerie rechts. Dort anhaken und "
                           "'⬇ Angehakte laden' klicken.")
                pre_pages = st.number_input("Seiten vorladen (nur ungesehene)", 1, 20, 2, key="gb_pre_pages")
                c_pre, c_clear = st.columns(2)
                _pre_job = core.build_gelbooru(gb_tags, want_videos, want_images)
                if c_pre.button("🔍 Preload starten", width="stretch", key="gb_preload"):
                    if not _pre_job:
                        st.warning("Bitte zuerst Suchbegriffe (oder einen Gelbooru-Link) eingeben.")
                    elif not (want_videos or want_images):
                        st.warning("Bitte mindestens 🎬 Videos oder 🖼 Bilder auswählen.")
                    else:
                        with st.spinner("Lade Vorschau …"):
                            try:
                                res = core.preload_gelbooru(_pre_job[0], int(pre_pages), gb_user, gb_key)
                                posts = res["posts"]
                                st.session_state["gb_pre_posts"] = posts
                                st.session_state["gb_pre_job"] = _pre_job  # Download nutzt genau diese Suche
                                st.session_state["gb_pre_checked"] = set()
                                st.session_state["gb_pre_gen"] = st.session_state.get("gb_pre_gen", 0) + 1
                                if posts:
                                    core.mark_gelbooru_seen([p["id"] for p in posts])
                                if res["error"]:
                                    (st.warning if posts else st.error)(f"Preload: {res['error']}")
                                if not posts and not res["error"]:
                                    st.info("Keine ungesehenen Posts mehr für diese Suche."
                                            + (" Ende der Suche erreicht." if res["end"] else "")
                                            + " '🗑 Preload löschen' setzt den Seiten-Zähler zurück.")
                                elif res["end"]:
                                    st.caption("Ende der Suche erreicht.")
                            except Exception as e:  # noqa: BLE001
                                st.error(f"Preload fehlgeschlagen: {e}")
                if c_clear.button("🗑 Preload löschen", width="stretch", key="gb_clear",
                                  help="Leert die Vorschau; die Posts erscheinen beim nächsten Preload wieder."):
                    ids = [p["id"] for p in st.session_state.get("gb_pre_posts", [])]
                    if ids:
                        core.unmark_gelbooru_seen(ids)
                    _job = st.session_state.get("gb_pre_job") or _pre_job
                    if _job:
                        core.reset_gelbooru_preload(_job[0])
                    st.session_state["gb_pre_posts"] = []
                    st.session_state["gb_pre_checked"] = set()
                    st.session_state["gb_pre_gen"] = st.session_state.get("gb_pre_gen", 0) + 1
                    st.success("Preload geleert – Posts erscheinen beim nächsten Mal wieder.")

        # ---- Verlauf ----
        with st.expander("🕘 Download-Verlauf", expanded=False):
            _hist = core.history_load()
            if not _hist:
                st.caption("Noch keine Downloads seit dem Start. Jeder Download erscheint hier mit Datum, Ziel und "
                           "Anzahl (nur im Arbeitsspeicher, es wird keine Datei angelegt).")
            else:
                _rows = [{"Zeit": h.get("time", "").replace("T", " ")[:16], "Quelle": h.get("source", ""),
                          "Link / Account": h.get("label", ""),
                          "Ziel": rel(Path(h["target"])) if h.get("target") else "",
                          "Neu": h.get("new", 0), "Schon da": h.get("skipped", 0),
                          "Status": "✅" if h.get("ok", True) else "⚠️ " + str(h.get("error", ""))[:60]}
                         for h in _hist[:30]]
                st.dataframe(_rows, hide_index=True, width="stretch",
                             height=min(240, 45 + 35 * len(_rows)))
                _hi = st.selectbox("Eintrag", list(range(len(_rows))), key="hist_pick",
                                   format_func=lambda i, _rows=_rows: f"{_rows[i]['Zeit']} · {_rows[i]['Quelle']} · "
                                                         f"{_rows[i]['Link / Account']}")
                _h1, _h2 = st.columns([3, 2])
                _h1.button("↻ Nur Neues nachladen", on_click=redo_cb, args=(_hi,), width="stretch",
                           key="hist_redo", help="Startet den Download erneut (gespeichertes Ziel und Typ, aktuelle "
                           "Pause und Max.-Anzahl der jeweiligen Quelle). Vorhandene Dateien werden übersprungen.")
                _h2.button("🧹 Verlauf leeren", on_click=core.history_clear, width="stretch",
                           key="hist_clear")

    # ======================================================================
    # Reiter: Neues (Kanäle und Abos)
    # ======================================================================
    with tab_new:
        _cm = st.session_state.pop("chan_msg", None)
        if _cm:
            (st.success if _cm[0] == "ok" else st.warning)(_cm[1])
        with st.expander("👥 Meine TikTok-Kanäle", expanded=True):
            _chs = chan.channels()
            st.caption("Liste der Kanäle, denen du folgst. Das Tool prüft sie und lädt nur, was du noch nicht hast."
                       + (f" In der Liste: {len(_chs)}." if _chs else ""))
            if _chs:
                _depth = st.number_input("Wie viele der neuesten Videos je Kanal ansehen?", 5, 500,
                                         int(SAVED.get("chan_depth", 30)), step=5, key="chan_depth",
                                         help="Mehr dauert länger. 30 reicht, wenn du regelmäßig prüfst.")
                persist(chan_depth=int(_depth))
                st.button(f"🔍 Alle prüfen ({len(_chs)})", key="chan_check", type="primary", width="stretch",
                          on_click=chan_check_cb, args=([c["name"] for c in _chs],))
                st.button("📋 Kanal-Liste zeigen", key="chan_show", width="stretch", on_click=view_cb,
                          args=("channels",))
            with st.popover("➕ Kanäle hinzufügen", width="stretch"):
                st.markdown("**1. Direkt von TikTok**")
                chan_fetch = st.button("👥 Folge-ich-Liste abrufen", key="chan_fetch", width="stretch",
                                       help="Nutzt die Cookies aus '⬇ Download → 🍪 TikTok-Anmeldung'.")
                st.caption("Braucht die TikTok-Anmeldung (Reiter Download). TikTok sperrt das manchmal, dann Weg 2.")
                st.markdown("**2. Aus dem TikTok-Datenexport**")
                st.caption("In der TikTok-App unter Einstellungen → Konto → Daten herunterladen anfordern "
                           "(Format JSON), dann die Datei hier hineinziehen. Auch möglich: eine .txt mit einem "
                           "Namen pro Zeile.")
                _up = st.file_uploader("Export-Datei", type=["zip", "json", "txt"], key="chan_file",
                                       label_visibility="collapsed")
                if _up is not None and st.session_state.get("chan_file_done") != _up.file_id:
                    st.session_state.chan_file_done = _up.file_id
                    try:
                        chan_add(chan.parse_export(_up.getvalue(), _up.name), "in der Datei steht keine Liste "
                                                                              "'Following'")
                    except RuntimeError as e:
                        st.session_state.chan_msg = ("warn", str(e))
                    st.rerun()
                st.markdown("**3. Schon geladene Accounts**")
                st.button("📁 Aus dem Hauptordner übernehmen", key="chan_local", width="stretch",
                          on_click=chan_local_cb)

        _abos = extra.abos()
        with st.expander("🔔 Abos", expanded=True):
            st.caption("Gemerkte Accounts, Alben und Suchen: ein Klick lädt überall nur Neues."
                       + ("" if _abos else " Noch leer. Im Reiter '⬇ Download' ausfüllen und '🔔 Als Abo merken' "
                                           "klicken."))
            if _abos:
                st.button("🔄 Alle auf Neues prüfen", type="primary", width="stretch", key="abo_all",
                          on_click=abo_run_cb)
                with st.container(height=min(320, 30 + 78 * len(_abos)), border=True):
                    for _a in _abos:
                        _a1, _a2, _a3 = st.columns([6, 1, 1], vertical_alignment="center", gap="small")
                        _info = ("noch nie geprüft" if not _a.get("last") else
                                 f"{_a['last']} · " + (f"⚠️ {_a['error']}" if _a.get("error") else f"{_a['new']} neu"))
                        _a1.markdown(f"**{esc(_a['label'])}** · {_a['source']}")
                        _a1.caption(esc(f"{_info} · {rel(_a['target'])}"))
                        _a2.button("🔄", key=f"abo_run::{_a['id']}", on_click=abo_run_cb, args=(_a["id"],),
                                   help="Auf Neues prüfen", width="stretch")
                        _a3.button("✕", key=f"abo_rm::{_a['id']}", on_click=extra.abo_remove, args=(_a["id"],),
                                   help="Abo entfernen (Dateien bleiben)", width="stretch")

    # ======================================================================
    # Reiter: Medien
    # ======================================================================
    selected_folders: list[Path] = []
    tree: list[tuple[Path, int]] = []
    shot_videos: list[str] = []
    with tab_media:
        # ---- Medien laden ----
        with st.expander("📂 Medien laden", expanded=True):
            root_dir = resolve_path(out_root or "downloads")
            if not root_dir.is_dir():
                st.caption(f"Der Ordner '{rel(root_dir)}' existiert noch nicht. Lade zuerst etwas herunter.")
            else:
                tree = folder_tree(root_dir, with_pics=True)
                keys = {f: f"sel::{f}" for f, _ in tree}

                def set_all_folders(value: bool):
                    for k in keys.values():
                        st.session_state[k] = value

                f1, f2 = st.columns(2)
                f1.button("Alle Ordner", on_click=set_all_folders, args=(True,), width="stretch")
                f2.button("Keine Ordner", on_click=set_all_folders, args=(False,), width="stretch")
                with st.container(height=240, border=True):
                    for folder, depth in tree:
                        n = core.scan_dir(folder)[1]
                        name = esc(folder.name) + ("" if depth else " (Hauptordner)")
                        _icon = ("🖼" if folder.name == core.PICS_DIRNAME else
                                 "📸" if core.is_shots_dir(folder.name) else "📁")
                        if _tree_checkbox(f"{_icon} {name} · {n} Dateien", keys[folder], depth):
                            selected_folders.append(folder)
                tree_hint(tree)
            sub_button("sub_left")
            _l1, _l2 = st.columns(2)
            _l1.button(f"🗂 {len(selected_folders)} Ordner laden", type="primary", width="stretch", key="media_load",
                       disabled=not selected_folders, on_click=load_cb, args=([str(f) for f in selected_folders], False))
            _l2.button(
                "⭐ Nur Markiertes laden", width="stretch",
                on_click=load_cb, args=([str(f) for f in selected_folders] or [str(f) for f, _ in tree], True),
                help="Lädt nur Videos und Bilder, die du mit 👍 👎 oder ⭐ markiert hast. Ist kein Ordner "
                     "gewählt, werden alle Ordner unterhalb des Hauptordners durchsucht.")
            folder_buttons("📁 Anderen Ordner im Explorer laden", "pick_media", "Ordner mit Medien wählen", _root_dir(),
                           load_folder, help="Lädt einen beliebigen Ordner, auch außerhalb des Hauptordners.")

        # ---- Screenshots ----
        with st.expander("📸 Screenshots aus Videos", expanded=False):
            st.markdown("**Welche Videos?**")
            folder_buttons("📁 Ordner mit Videos im Explorer wählen", "pick_shot_videos",
                           "Ordner mit Videos für Screenshots wählen", _root_dir(), set_shot_videos,
                           help="Lädt den Ordner in die Galerie und hakt alle Videos darin an. Einzelne kannst du "
                                "danach wieder abwählen.")
            sub_button("sub_shots")
            _ml = set(st.session_state.media_list)
            shot_videos = [p for p in st.session_state.shot_sel if p in _ml]
            if not st.session_state.media_list:
                st.caption("Oder lade Medien (oben). Danach setzt du in der Galerie unter jedem Video den Haken "
                           "'📸 Screenshots'.")
            else:
                st.markdown(f"**Markierte Videos: {len(shot_videos)}**")
                if not shot_videos:
                    st.caption("Noch keins. Setze in der Galerie unter den gewünschten Videos den Haken "
                               "'📸 Screenshots'. Nur diese Videos werden verarbeitet.")
                else:
                    with st.container(height=min(220, 48 + 38 * len(shot_videos)), border=True):
                        for _v in shot_videos:
                            _v1, _v2 = st.columns([6, 1], vertical_alignment="center")
                            _v1.caption(f"🎬 {esc(rel(_v))}")
                            _v2.button("✕", key=f"shot_rm::{_v}", on_click=shot_remove_cb, args=(_v,),
                                       width="stretch", help="Haken entfernen")
                with st.popover("☑ Mehrere Videos auf einmal anhaken", width="stretch"):
                    st.caption("Setzt den Haken '📸 Screenshots' bei vielen Videos gleichzeitig.")
                    st.button("Alle Videos dieser Galerie-Seite anhaken", on_click=shot_select_cb, args=("page",),
                              key="shot_page", width="stretch")
                    st.button("Alle Videos passend zu den Filtern anhaken (alle Seiten)", on_click=shot_select_cb,
                              args=("shown",), key="shot_all_shown", width="stretch")
                    st.button("Alle geladenen Videos anhaken", on_click=shot_select_cb, args=("all",),
                              key="shot_all_loaded", width="stretch")
                st.button("Alle Haken entfernen", on_click=shot_select_cb, args=("none",), key="shot_none",
                          width="stretch", disabled=not shot_videos)
            st.markdown("**Wohin speichern?**")
            shots_out = SAVED.get("shots_out", "")
            folder_buttons("📁 Speicherort im Explorer wählen", "pick_shots_out", "Speicherort für Screenshots wählen",
                           shots_out or _root_dir(), set_saved_dir, ("shots_out",),
                           help="Darin entsteht je Videoordner ein Ordner '<Ordnername>_Screenshots'. Wird gespeichert.")
            if shots_out:
                chosen_folder(shots_out, "clear_shots_out", set_saved_dir, ("", "shots_out"))
            else:
                st.caption("Standard: im Ordner des jeweiligen Videos.")
            if shot_videos:
                # ein Video je Ordner genügt (bei vielen Videos sonst langsam)
                _outs = sorted({rel(core.shots_folder(p, shots_out))
                                for p in {Path(v).parent: v for v in shot_videos}.values()})
                st.caption("Ablage: " + " · ".join(_outs[:4]) + (f" · … (+{len(_outs) - 4})"
                                                                 if len(_outs) > 4 else ""))
            if not core.find_ffmpeg():
                st.warning("ffmpeg wurde nicht gefunden. Das Paket 'imageio-ffmpeg' wird beim Start aus "
                           "requirements.txt installiert (Programm neu starten) oder ffmpeg im PATH einrichten.")
            st.markdown("**Wie viele?**")
            shots_n = st.number_input(
                "Anzahl Screenshots pro Video", 1, 200, int(SAVED.get("shots_n", 10)), step=1, key="shots_n_in",
                help="Gleichmäßig über das Video verteilt. Beispiel: 10 Bilder bei 20 Sekunden = alle 2 Sekunden "
                     "eines (jeweils in der Mitte ihres Abschnitts, also nie das allererste/letzte Bild).")
            persist(shots_n=int(shots_n))
            shots_over = st.checkbox("Vorhandene Screenshots neu erzeugen", key="shots_over",
                                     help="Gilt nur für den nächsten Lauf (wird danach wieder ausgeschaltet). Aus: "
                                          "Videos, die schon genau diese Anzahl Screenshots haben, werden "
                                          "übersprungen.")
            st.button("📸 Screenshots aus " + count(len(shot_videos), "Video", "Videos") + " erstellen", type="primary",
                      width="stretch", key="shots_go", disabled=not shot_videos, on_click=shots_cb,
                      args=(shot_videos, int(shots_n), bool(shots_over), shots_out))

        # ---- Metadaten ----
        with st.expander("🏷 Metadaten (Tags auslesen & kategorisieren)", expanded=False):
            meta_dir = st.session_state.get("meta_dir", "")
            folder_buttons("📁 Ordner im Explorer wählen", "pick_meta", "Ordner für die Metadaten wählen",
                           meta_dir or _root_dir(), set_meta_dir)
            if meta_dir:
                chosen_folder(meta_dir, "clear_meta", set_meta_dir, ("",))
            sub_button("sub_meta")
            st.caption("Liest den hier gewählten Ordner. Ohne Auswahl: die oben unter 'Medien laden' angehakten "
                       "Ordner, sonst das geladene Material. Quellen: `tags.json`, in die "
                       "Datei eingebettete Stichwörter (XMP / Video-Metadaten), Auflösung, Dauer, Größe.")
            _m1, _m2 = st.columns(2)
            _m1.button("🔍 Metadaten auslesen", type="primary", width="stretch", key="meta_read",
                       on_click=meta_read_cb, args=([meta_dir] if meta_dir else [str(f) for f in selected_folders],))
            _metas = st.session_state.get("meta_list", [])
            _m2.button("🏷 Fehlende Kategorien ergänzen", width="stretch", key="meta_fill",
                       on_click=meta_fill_cb, disabled=not _metas,
                       help="Für Dateien mit Tags, aber ohne Kategorie (z. B. aus älteren Versionen). Mit "
                            "Gelbooru-User-ID und API-Key gebündelt über die API, sonst über die Beitragsseite "
                            "(ID aus dem Dateinamen). Schreibt tags.json und die Stichwörter in der Datei neu.")
            _mm = st.session_state.pop("meta_msg", None)
            if _mm:
                {"ok": st.success, "warn": st.warning, "error": st.error}[_mm[0]](_mm[1])
            if _metas:
                _with_tags = sum(1 for m in _metas if m["tags"])
                _with_cat = sum(1 for m in _metas if m["kategorien"])
                _emb = sum(1 for m in _metas if m["eingebettet"])
                st.caption(f"{len(_metas)} Dateien · {_with_tags} mit Tags · {_with_cat} mit Kategorien · "
                           f"{_emb} mit eingebetteten Stichwörtern")
                _ov = core.meta_overview(_metas)
                _cat_names = {**core.TAG_CATS, "ohne": "Ohne Kategorie"}
                _cats = [c for c in list(core.TAG_CATS) + ["ohne"] if c in _ov]
                if _cats:
                    st.markdown("**Tags nach Kategorie** (Anzahl Dateien)")
                    for _tab, _c in zip(st.tabs([f"{_cat_names[c]} ({len(_ov[c])})" for c in _cats]), _cats):
                        with _tab:
                            st.dataframe([{"Tag": t, "Dateien": n} for t, n in _ov[_c]], hide_index=True,
                                         width="stretch", height=min(260, 40 + 35 * len(_ov[_c])))
                    st.markdown("**Filtern**")
                    _want = {}
                    for _c in _cats:
                        _cnt = dict(_ov[_c])
                        _want[_c] = st.multiselect(_cat_names[_c], list(_cnt), key=f"meta_f_{_c}",
                                                   format_func=lambda t, _cnt=_cnt: f"{t} ({_cnt[t]})",
                                                   placeholder="Tag wählen …")
                    _mode = st.radio("Verknüpfung", ["alle gewählten Tags", "mindestens einer"], horizontal=True,
                                     key="meta_mode")
                    _hits = [m for m in _metas if core.meta_match(m, _want, _mode == "alle gewählten Tags")]
                else:
                    st.info("Keine Tags gefunden. Tags gibt es für Gelbooru-Downloads ab Version 1.3.3.")
                    _hits = list(_metas)
                st.button(f"🖼 {len(_hits)} Treffer in der Galerie zeigen", width="stretch",
                          key="meta_show", on_click=meta_show_cb, args=([m["datei"] for m in _hits],),
                          disabled=not _hits)

                def _join(m, c):
                    return ", ".join(m["kategorien"].get(c, []))

                _rows = [{
                    "Datei": m["name"], "Typ": m["typ"],
                    "Auflösung": f"{m['breite']}×{m['hoehe']}" if m.get("breite") else "",
                    "Dauer (s)": m.get("dauer_s"), "MB": m["groesse_mb"], "Rating": m.get("rating", ""),
                    "Künstler": _join(m, "artist"), "Charakter": _join(m, "character"),
                    "Copyright / Serie": _join(m, "copyright"), "Allgemein": _join(m, "general"),
                    "Meta": _join(m, "metadata"),
                    "Tags gesamt": len(m["tags"]), "Link": m.get("url", ""),
                } for m in _hits]
                if _rows:
                    st.dataframe(_rows, hide_index=True, width="stretch",
                                 height=min(320, 40 + 35 * len(_rows)),
                                 column_config={"Link": st.column_config.LinkColumn("Link", display_text="öffnen")})
                    _pick = st.selectbox("Alle Metadaten einer Datei", list(range(len(_hits))), key="meta_pick",
                                         format_func=lambda i: _hits[i]["name"])
                    st.json(_hits[_pick], expanded=False)
                    _buf = io.StringIO()
                    _w = csv.DictWriter(_buf, fieldnames=list(_rows[0]), delimiter=";")
                    _w.writeheader()
                    _w.writerows(_rows)
                    _d1, _d2 = st.columns(2)
                    _d1.download_button("⬇ Tabelle (.csv)", _buf.getvalue().encode("utf-8-sig"), "metadaten.csv",
                                        width="stretch", key="meta_csv")
                    _d2.download_button("⬇ Alles (.json)", json.dumps(_hits, ensure_ascii=False, indent=1),
                                        "metadaten.json", width="stretch", key="meta_json")

    # ======================================================================
    # Reiter: Aufräumen
    # ======================================================================
    with tab_clean:
        _ml_all = st.session_state.media_list
        if not _ml_all:
            st.info("Lade zuerst Medien im Reiter '🗂 Medien'. Aufräumen und Duplikate arbeiten mit dem geladenen "
                    "Material.")
        with st.expander("🧹 Nach Bewertung aufräumen", expanded=True):
            cl_what = st.selectbox("Welche Medien?", list(CLEAN_WHAT), key="cl_what")
            cl_how = CLEAN_HOW[st.radio("Was soll passieren?", list(CLEAN_HOW), key="cl_how", horizontal=True)]
            cl_dest = SAVED.get("clean_dest", "")
            if cl_how != "trash":
                folder_buttons("📁 Zielordner im Explorer wählen", "pick_clean", "Zielordner wählen",
                               cl_dest or _root_dir(), set_saved_dir, ("clean_dest",),
                               help="Markierungen und Tags wandern mit. Vorhandene Dateien werden nie überschrieben.")
                if cl_dest:
                    chosen_folder(cl_dest, "clear_clean", set_saved_dir, ("", "clean_dest"))
            _c: dict = {}
            cl_hits = [p for p in _ml_all if CLEAN_WHAT[cl_what](core.find_label(p, _c) or {})]
            st.caption(f"Trifft auf **{len(cl_hits)}** von {len(_ml_all)} geladenen Medien zu.")
            st.button({"trash": f"🗑 {len(cl_hits)} in den Papierkorb …", "copy": f"📋 {len(cl_hits)} kopieren",
                       "move": f"➡ {len(cl_hits)} verschieben …"}[cl_how], key="cl_go", type="primary", width="stretch",
                      disabled=not cl_hits or (cl_how != "trash" and not cl_dest), on_click=plan_cb,
                      args=(cl_how, cl_hits, cl_dest))
        with st.expander("👯 Duplikate finden", expanded=False):
            dup_level = st.selectbox("Wie ähnlich?", list(extra.DUP_LEVELS), index=1, key="dup_level",
                                     help="'Fast gleich' findet auch andere Auflösungen und Komprimierungen. 'Ähnlich' "
                                          "zeigt mehr, aber auch Varianten, die keine echten Duplikate sind.")
            st.button("👯 Duplikate suchen", type="primary", width="stretch", key="dup_go", disabled=len(_ml_all) < 2,
                      on_click=dup_go_cb, args=(dup_level,), help="Läuft im Hintergrund.")
            if st.session_state.get("dupes"):
                st.button(f"Ergebnis zeigen ({len(st.session_state.dupes)} Gruppen)", width="stretch", key="dup_show",
                          on_click=view_cb, args=("dupes",))
        with st.expander("📊 Statistik je Account", expanded=False):
            if st.button("📊 Hauptordner auswerten", width="stretch", key="stat_go"):
                with st.spinner("Zähle …"):
                    _sr = _root_dir()
                    st.session_state.stats = (rel(_sr), extra.stats(_sr))
            if st.session_state.get("stats"):
                _sn, _rows = st.session_state.stats
                _all = {k: sum(r[k] for r in _rows) for k in ("Videos", "Bilder", "MB", "👍", "👎", "⭐")}
                st.caption(f"{_sn}: {len(_rows)} Accounts · {_all['Videos']} Videos · {_all['Bilder']} Bilder · "
                           f"{_all['MB'] / 1024:.1f} GB · 👍 {_all['👍']} · 👎 {_all['👎']} · ⭐ {_all['⭐']}")
                if _rows:
                    st.dataframe(_rows, hide_index=True, width="stretch", column_config={
                        "👍-Quote": st.column_config.ProgressColumn(
                            "👍-Quote", min_value=0, max_value=100, format="%d%%",
                            help="Anteil 👍 an allen mit 👍 oder 👎 bewerteten Medien")})

# Meldung zum Laden von Material (das Laden selbst passiert im Callback load_cb)
_lm = st.session_state.pop("load_msg", None)
if _lm:
    with progress_area:
        if _lm["kind"] == "warn":
            st.warning(_lm["text"])
        elif _lm["kind"] == "error":
            st.error(_lm["text"])
        else:
            _cache: dict = {}
            _marked = sum(1 for p in st.session_state.media_list if core.find_label(p, _cache))
            _np = max(1, -(-len(st.session_state.media_list) // PAGE_SIZE))
            st.success(f"{len(st.session_state.media_list)} Dateien geladen ({_np} Seite{'n' if _np != 1 else ''}), davon {_marked} von dir "
                       "markiert.")

_pm = st.session_state.pop("pick_msg", None)
if _pm:
    with progress_area:
        st.warning(_pm)

for _kind, _msg in st.session_state.pop("report", []):
    with progress_area:
        getattr(st, _kind)(_msg)

# Rückfrage vor Papierkorb und Verschieben
_plan = st.session_state.get("plan")
if _plan and not _plan["go"]:
    with progress_area.container(border=True):
        _n = len(_plan["paths"])
        st.warning(f"**{_n} Dateien in den Papierkorb legen?**" if _plan["how"] == "trash" else
                   f"**{_n} Dateien verschieben nach** {esc(_plan['dest'])} **?**")
        with st.expander("Dateien ansehen"):
            st.code("\n".join(rel(p) for p in _plan["paths"][:300]) + (f"\n… und {_n - 300} weitere" if _n > 300
                                                                       else ""), language=None)
        _y, _x = st.columns(2)
        _y.button("✅ Ja, ausführen", key="plan_yes", type="primary", width="stretch", on_click=plan_go_cb)
        _x.button("Abbrechen", key="plan_no", width="stretch", on_click=plan_cancel_cb)


# ==========================================================================
# Rechte Spalte: Galerie
# ==========================================================================
with col_right:
    with st.container():
        pre_posts = st.session_state.get("gb_pre_posts", []) if source == "Gelbooru" else []
        if pre_posts:
            _gen = st.session_state.get("gb_pre_gen", 0)
            checked = st.session_state.setdefault("gb_pre_checked", set())
            _pc1, _pc2, _pc3 = st.columns([2, 1, 1])
            _pc1.caption(f"**Preload:** {len(pre_posts)} Posts · {len(checked)} angehakt")
            if _pc2.button("Alle", key="gb_chk_all", width="stretch"):
                checked.update(p["id"] for p in pre_posts)
                for p in pre_posts:
                    st.session_state[f"gbchk_{_gen}_{p['id']}"] = True
            if _pc3.button("Keine", key="gb_chk_none", width="stretch"):
                checked.clear()
                for p in pre_posts:
                    st.session_state[f"gbchk_{_gen}_{p['id']}"] = False
            with st.container(height=min(gallery_h, 700), border=True):  # eigener Scrollbereich
                cols = st.columns(GRID_COLS)
                for i, p in enumerate(pre_posts):
                    with cols[i % GRID_COLS]:
                        if p.get("thumb") and Path(p["thumb"]).is_file():
                            st.image(p["thumb"], width="stretch")
                        else:
                            st.caption(f"ID {p['id']} (keine Vorschau)")
                        _k = f"gbchk_{_gen}_{p['id']}"
                        st.session_state.setdefault(_k, p["id"] in checked)
                        if st.checkbox(f"#{p['id']}", key=_k):
                            checked.add(p["id"])
                        else:
                            checked.discard(p["id"])
            if st.button(f"⬇ Angehakte laden ({len(checked)})", type="primary", width="stretch",
                         key="gb_dl_checked"):
                if not checked:
                    st.warning("Bitte mindestens einen Post anhaken.")
                else:
                    # startet den Download direkt (Ablauf unten), Zielordner/Typ werden dort geprüft
                    st.session_state["gb_force_ids"] = [p["id"] for p in pre_posts if p["id"] in checked]
                    go = True
            st.divider()

        f_marked, f_kind, f_props, f_sort, f_stars, f_tags = "Alle", "Alle", [], "Name", 0, []
        if st.session_state.media_list:
            _n_all = len(st.session_state.media_list)
            t1, t3, t2 = st.columns([1, 1, 1], vertical_alignment="center")
            with t1.popover("🔎 Filter & Sortierung", width="stretch"):
                f_marked = st.selectbox("Markierung", ["Alle", "Markiert", "Unmarkiert"], key="flt_marked")
                f_kind = st.selectbox("Typ", ["Alle", "Videos", "Bilder"], key="flt_kind")
                f_sort = st.selectbox("Sortierung", core.FILTER_SORTS, key="flt_sort")
                f_props = st.multiselect("Eigenschaften (alle müssen zutreffen)", list(core.FILTER_PROPS),
                                         key="flt_props", placeholder="Eigenschaft wählen …")
                f_stars = st.selectbox("Mindestens Sterne", list(range(6)), key="flt_stars",
                                       format_func=lambda n: "★" * n or "egal")
                f_tags = st.multiselect("Eigene Tags (alle müssen zutreffen)", SAVED.get("my_tags", []), key="flt_tags",
                                        placeholder="Tag wählen …")
                st.caption("Filter und Sortierung betreffen nur die Anzeige.")
            st.session_state.media_shown = core.filter_media(
                st.session_state.media_list, f_marked, f_kind, f_props, f_sort, f_stars, f_tags)
            t3.button("⚡ Schnell bewerten", key="qr_start", width="stretch", on_click=quick_start_cb, args=(True,),
                      disabled=not st.session_state.media_shown,
                      help="Ein Medium nach dem anderen, groß und per Tastatur. Zeigt alles Unbewertete passend zu "
                           "den Filtern.")
            if st.session_state.get("view") != "media":
                t2.button("↩ Zur Medienliste", on_click=view_cb, args=("media",), width="stretch")
            else:
                _act = sum(1 for x in (f_marked != "Alle", f_kind != "Alle", bool(f_props), f_stars, bool(f_tags)) if x)
                t2.caption(f"{len(st.session_state.media_shown)} von {_n_all} angezeigt"
                           + (f" · {_act} Filter aktiv" if _act else ""))
        else:
            st.session_state.media_shown = None
        nav_top = st.container()                                # Blättern (wird unten gefüllt)
        gallery_area = st.container(height=gallery_h, border=True)  # eigener Scrollbereich


def show_media():
    """Geladenes Material (gefiltert) seitenweise mit Markierknöpfen."""
    sig = ("media", hash(tuple(st.session_state.media_list)), f_marked, f_kind, tuple(f_props), f_sort,
           f_stars, tuple(f_tags))
    show_page(nav_top, gallery_area, st.session_state.media_shown or [], sig, marks=True,
              empty_msg="Kein Medium passt zu den Filtern. Filter lockern unter '🔎 Filter & Sortierung'.")


@st.fragment
def quick_view():
    """⚡ Ein Medium groß, Bewertung per Knopf oder Taste, dann automatisch das nächste. Als Fragment wird dabei nur
    dieser Bereich neu aufgebaut (schnell, auch bei großen Ordnern)."""
    items, i = st.session_state.get("qr_list", []), st.session_state.get("qr_idx", 0)
    while i < len(items) and not Path(items[i]).is_file():
        i += 1
    if i >= len(items):
        st.success("🎉 Alles durch! Aussortieren kannst du jetzt links unter '🧹 Aufräumen'." if items
                   else "Hier gibt es nichts zu bewerten (alles schon bewertet oder ausgefiltert).")
        c1, c3, c2 = st.columns(3)
        c3.button("🔁 Alle angezeigten", key="qr_all", on_click=quick_start_cb, args=(False,), width="stretch",
                  help="Auch schon Bewertetes noch einmal durchgehen.")
        if items:
            c1.button("◀ Nochmal zurück", key="qr_back", on_click=quick_go_cb, args=(len(items) - 1,), width="stretch")
        if c2.button("↩ Zur Galerie", key="qr_end", on_click=view_cb, args=("media",), width="stretch"):
            st.rerun()
        return
    path = items[i]
    lab = core.find_label(path) or {}
    with st.container(key="quick"):
        core.set_progress(st.progress(0.0), i / len(items), f"{i + 1} von {len(items)} · {esc(Path(path).name)}")
        show_medium(path, f"quick{i}")
        cols = st.columns(5, gap="small")
        man = lab.get("manual")
        for c, k, txt, on, mark in (
                (cols[0], "back", "◀ Zurück", False, None), (cols[1], "down", "👎  ←", man == "down", {"manual": "down"}),
                (cols[2], "up", "👍  →", man == "up", {"manual": "up"}),
                (cols[3], "fav", "⭐  ↑", lab.get("fav"), {"fav": True}), (cols[4], "skip", "Weiter  ↓", False, {})):
            if mark is None:
                c.button(txt, key=f"qr_{k}", on_click=quick_go_cb, args=(i - 1,), disabled=i == 0, width="stretch",
                         help="Rücktaste")
            else:
                c.button(txt, key=f"qr_{k}", on_click=quick_cb, args=(i,), kwargs=mark, width="stretch",
                         type="primary" if on else "secondary")
        cols = st.columns([1, 1, 1, 1, 1, 1, 1], gap="small")
        for n in range(1, 6):
            cols[n - 1].button(f"{n} ★", key=f"qr_s{n}", on_click=quick_cb, args=(i,), kwargs={"stars": n},
                               type="primary" if lab.get("stars") == n else "secondary", width="stretch")
        with cols[5]:
            more_menu(path, lab, "quick")
        if cols[6].button("✕", key="qr_end", on_click=view_cb, args=("media",), width="stretch",
                          help="Schnell-Bewertung beenden"):
            st.rerun()
        st.caption("Tasten: ← 👎 · → 👍 · ↑ ⭐ · 1–5 Sterne · ↓ oder Leertaste weiter · Rücktaste zurück. Jede Bewertung "
                   "springt zum nächsten Medium.")


@st.fragment
def dupes_view():
    """Gruppen gleicher Medien nebeneinander; angehakte wandern nach Rückfrage in den Papierkorb."""
    groups, sel = st.session_state.get("dupes") or [], st.session_state.dup_sel
    if not groups:
        st.success("Keine Duplikate gefunden.")
        return
    n_pages = -(-len(groups) // DUP_PAGE)
    page = min(st.session_state.get("dup_page", 1), n_pages)
    part = groups[(page - 1) * DUP_PAGE: page * DUP_PAGE]
    present = [x["path"] for g in groups for x in g["items"] if x["path"] in sel]
    st.markdown(f"**{count(len(groups), 'Gruppe', 'Gruppen')}** · {count(len(present), 'Datei', 'Dateien')} angehakt")
    exact = [g for g in groups if g["exact"]]
    b1, b2, b3 = st.columns(3, gap="small")
    b1.button(f"☑ Identische ({len(exact)} Gruppen)", key="dup_exact", on_click=dup_suggest_cb, args=(exact,),
              disabled=not exact, width="stretch", help="Hakt in allen Gruppen mit exakt gleichen Dateien alles außer "
                                                        "dem besten Exemplar an.")
    b2.button("☑ Diese Seite", key="dup_page_sel", on_click=dup_suggest_cb, args=(part,), width="stretch",
              help="Hakt in allen Gruppen dieser Seite alles außer dem besten Exemplar an.")
    b3.button("☐ Keine", key="dup_none", on_click=dup_none_cb, width="stretch")
    if st.button(f"🗑 {len(present)} angehakte in den Papierkorb …", key="dup_trash", type="primary", width="stretch",
                 disabled=not present, on_click=plan_cb, args=("trash", present)):
        st.rerun()
    cache: dict = {}
    for gi, g in enumerate(part, (page - 1) * DUP_PAGE + 1):
        with st.container(border=True):
            h1, h2 = st.columns([2, 1], vertical_alignment="center")
            h1.markdown(f"**Gruppe {gi}** · {'identische Dateien' if g['exact'] else 'fast gleich'}")
            h2.button("☑ Alle außer dem besten", key=f"dup_g::{g['items'][0]['path']}", on_click=dup_suggest_cb,
                      args=([g],), width="stretch")
            if all(x["path"] in sel for x in g["items"]):
                st.warning("In dieser Gruppe ist alles angehakt, es bliebe kein Exemplar übrig.")
            for r in range(0, len(g["items"]), GRID_COLS):
                for c, (i, x) in zip(st.columns(GRID_COLS), list(enumerate(g["items"]))[r: r + GRID_COLS]):
                    with c:
                        show_medium(x["path"], f"dup{gi}_{i}")
                        lab = core.find_label(x["path"], cache) or {}
                        marks = {"up": "👍", "down": "👎"}.get(lab.get("manual"), "") + ("⭐" if lab.get("fav") else "") \
                            + "★" * lab.get("stars", 0)
                        st.caption(("🏆 bestes · " if i == 0 else "") + f"{x['w']}×{x['h']} · {x['size'] / 1048576:.1f} MB "
                                   + marks + f"  \n{esc(rel(x['path']))}")
                        k = f"dup::{x['path']}"
                        st.session_state[k] = x["path"] in sel
                        st.checkbox("🗑 Aussortieren", key=k, on_change=dup_toggle_cb, args=(x["path"],))
    if n_pages > 1:
        p1, p2, p3 = st.columns([1, 2, 1])
        p1.button("◀ Zurück", key="dup_prev", on_click=dup_page_cb, args=(page - 1,), disabled=page <= 1,
                  width="stretch")
        p2.markdown(f"<div class='tt-pageinfo'>Seite {page} von {n_pages}</div>", unsafe_allow_html=True)
        p3.button("Weiter ▶", key="dup_next", on_click=dup_page_cb, args=(page + 1,), disabled=page >= n_pages,
                  width="stretch")


CHAN_SHOW = ["Alle", "Mit neuen Videos", "Schon geladene", "Noch nie geladen", "Nicht lesbar"]


def _editor(rows, **kw):
    """Tabelle; leere Felder als '–' (ältere Streamlit-Versionen kennen das nicht)."""
    try:
        return st.data_editor(rows, placeholder="–", **kw)
    except TypeError:
        return st.data_editor(rows, **kw)


def channels_view():
    """Tabelle der Kanäle mit Prüfergebnis; angehakte lassen sich prüfen, laden oder entfernen."""
    root, chs = _root_dir(), chan.channels()
    info = {c["name"]: chan.status(c["name"], root) for c in chs}
    h1, h2 = st.columns([5, 1], vertical_alignment="center")
    h1.markdown(f"### 👥 Meine Kanäle ({len(chs)})")
    if h2.button("✕", key="chan_close", on_click=view_cb, args=("media",), width="stretch", help="Liste schließen"):
        st.rerun()
    if not chs:
        st.info("Noch leer. Links im Reiter '🔔 Neues' über '➕ Kanäle hinzufügen' füllen.")
        return
    f1, f2 = st.columns(2)
    show = f1.selectbox("Anzeigen", CHAN_SHOW, key="chan_filter")
    find = f2.text_input("Suchen", key="chan_find", placeholder="Name …").strip().lower()
    busy = any(j.active and j.spec["source"] == "kanäle" for j in jobs.snapshot())
    if st.session_state.get("chan_preselect") and not busy:  # Prüfung fertig: Kanäle mit Neuem anhaken
        st.session_state.chan_preselect = False
        st.session_state.chan_sel = {n for n, x in info.items() if x["new"] and not x["never"]}
    sel = st.session_state.setdefault("chan_sel", set())
    sel &= set(info)
    part = [c for c in chs if (find in c["name"].lower() or find in c.get("nick", "").lower()) and {
        "Alle": True, "Mit neuen Videos": bool(info[c["name"]]["new"]), "Schon geladene": not info[c["name"]]["never"],
        "Noch nie geladen": info[c["name"]]["never"], "Nicht lesbar": bool(info[c["name"]]["error"])}[show]]
    s1, s2, s3 = st.columns(3)
    if s1.button("☑ Alle angezeigten", key="chan_all", width="stretch"):
        sel |= {c["name"] for c in part}
        st.session_state.chan_gen = st.session_state.get("chan_gen", 0) + 1
    if s2.button("☐ Keine", key="chan_none", width="stretch"):
        sel.clear()
        st.session_state.chan_gen = st.session_state.get("chan_gen", 0) + 1

    def n_new(x):
        return None if not x["checked"] or x["error"] else len(x["new"])

    rows = [{"Kanal": c["name"], "Name": c.get("nick", ""), "Neu": n_new(x), "Ältere fehlen": len(x["older"])
             if n_new(x) is not None else None, "Geladen": x["have"], "Neuestes geladen": x["last"],
             "Stand": x["error"] or ("noch nicht geprüft" if not x["checked"] else "noch nie geladen" if x["never"]
                                     else "neu, evtl. noch mehr" if x["new"] and x["full"] and not x["older"]
                                     and len(x["new"]) >= x["seen"] else "neu" if x["new"] else "aktuell")}
            for c in part for x in [info[c["name"]]]]
    # Ändern sich die Zeilen, beginnt die Tabelle neu und übernimmt die bisherigen Haken
    sig = hash((str(rows), st.session_state.get("chan_gen", 0)))
    if st.session_state.get("chan_sig") != sig:
        st.session_state.chan_sig, st.session_state.chan_base = sig, set(sel)
    base = st.session_state.chan_base
    if rows:
        edited = _editor(
            [{"✓": r["Kanal"] in base, **r} for r in rows], key=f"chan_table_{sig}", hide_index=True, width="stretch",
            height=min(560, 40 + 35 * len(rows)), disabled=list(rows[0]), column_config={
                "✓": st.column_config.CheckboxColumn("✓", width="small"),
                "Neu": st.column_config.NumberColumn(help="Neuer als das neueste Video, das du geladen hast."),
                "Ältere fehlen": st.column_config.NumberColumn(help="Ältere Videos, die du nicht hast."),
                "Neuestes geladen": st.column_config.DatetimeColumn(format="DD.MM.YYYY", help="Datum des neuesten "
                                                                    "Videos, das du von diesem Kanal hast.")})
        for r in edited:
            (sel.add if r["✓"] else sel.discard)(r["Kanal"])
    else:
        st.caption("Kein Kanal passt zur Auswahl.")
    older = st.checkbox("Auch ältere fehlende Videos laden", key="chan_older",
                        help="Aus: nur, was seit dem letzten Download dazugekommen ist. Von Kanälen, die du noch nie "
                             "geladen hast, kommen alle gefundenen Videos.")
    # älteste zuerst laden: Nach einem Stop gelten die restlichen weiterhin als neu
    todo = {n: [v["url"] for v in sorted(info[n]["new"] + (info[n]["older"] if older else []),
                                         key=lambda v: int(v["id"]))] for n in sorted(sel)}
    todo = {n: u for n, u in todo.items() if u}
    total = sum(map(len, todo.values()))
    s3.markdown(f"<div class='tt-pageinfo'>{len(sel)} angehakt</div>", unsafe_allow_html=True)
    st.button("⬇ " + count(total, "Video", "Videos") + " von " + count(len(todo), "Kanal", "Kanälen") + " laden", key="chan_load", type="primary", width="stretch",
              disabled=not total, on_click=chan_load_cb, args=(todo,))
    b1, b2 = st.columns(2)
    b1.button(f"🔍 {len(sel)} angehakte prüfen", key="chan_check_sel", width="stretch", disabled=not sel or busy,
              on_click=chan_check_cb, args=(sorted(sel),))
    b2.button("🗑 Angehakte aus der Liste nehmen", key="chan_rm", width="stretch", disabled=not sel,
              on_click=chan_remove_cb, args=(sorted(sel),), help="Entfernt nur den Eintrag, keine Dateien. Auf TikTok "
                                                                 "folgst du dem Kanal weiter.")
    if todo:
        with st.expander("Welche Videos?"):
            titles = {v["url"]: v for n in todo for v in info[n]["new"] + info[n]["older"]}
            st.dataframe([{"Kanal": n, "Hochgeladen": chan.posted(titles[u]["id"]), "Titel": titles[u]["title"],
                           "Link": u} for n, us in todo.items() for u in us][:1000], hide_index=True, width="stretch",
                         column_config={"Link": st.column_config.LinkColumn("Link", display_text="ansehen"),
                                        "Hochgeladen": st.column_config.DatetimeColumn(format="DD.MM.YYYY HH:mm")})


def live_view():
    """Während eines Downloads (solange kein anderes Material geladen ist): fertige Dateien erscheinen laufend."""
    files = [f for j in jobs.snapshot() if j.download and j.id in st.session_state.live_ids for f in list(j.files)]
    g = Gallery(st.container(), GRID_COLS)
    for f in files[:PAGE_SIZE]:
        g.add(f)
    if len(files) > PAGE_SIZE:
        st.info(f"… und {len(files) - PAGE_SIZE} weitere. Nach dem Download erscheinen alle auf Seiten zu je {PAGE_SIZE}.")
    elif not files:
        st.caption("Hier erscheint jede Datei, sobald sie heruntergeladen wurde.")


def job_row(j, stop_help: str):
    """Ein laufender oder wartender Auftrag mit ✕."""
    a, b = st.columns([7, 1], vertical_alignment="center", gap="small")
    a.markdown(f"**{esc(j.title)}**" if j.state == "läuft" else f"⏳ {esc(j.title)}")
    b.button("✕", key=f"job_stop::{j.id}", on_click=jobs.stop, args=(j.id,), width="stretch", help=stop_help)


def job_files(j):
    """Hinweise und neue Dateien eines Auftrags."""
    for n in j.notes:
        st.caption(f"⚠️ {esc(n)}")
    if j.files:
        st.button("🖼 " + count(len(j.files), "neue Datei", "neue Dateien") + " in der Galerie zeigen",
                  key=f"job_show::{j.id}", on_click=job_show_cb, args=(j.id,), width="stretch")


def job_panel():
    """Laufende, wartende und beendete Aufträge. Aktualisiert sich selbst, solange etwas läuft."""
    ss, todo = st.session_state, jobs.snapshot()
    run, wait = [j for j in todo if j.state == "läuft"], [j for j in todo if j.state == "wartet"]
    for j in run:
        with st.container(border=True):
            job_row(j, "Stoppen")
            st.progress(j.frac, text=esc(j.text) or None)
            st.caption("Wird gestoppt …" if j.stop else esc(j.msg or "Startet …"))
            job_files(j)
    if wait:
        with st.expander("⏳ " + count(len(wait), "Auftrag wartet", "Aufträge warten"), expanded=len(wait) <= 2):
            for j in wait[:20]:
                job_row(j, "Aus der Warteschlange nehmen")
            if len(wait) > 20:
                st.caption(f"… und {len(wait) - 20} weitere")
    if len(run) + len(wait) > 1:
        st.button("⏹ Alles stoppen", key="job_stop_all", on_click=jobs.stop, width="stretch")
    done = [j for j in todo if not j.active][::-1]
    if done:
        last = done[0]
        icon = {"fertig": "✅", "fehler": "❌"}
        with st.expander(f"{icon.get(last.state, '⏹')} {esc(last.title)}: {esc(last.msg[:60])}"
                         + (f" (+{len(done) - 1})" if len(done) > 1 else ""), expanded=last.state == "fehler"):
            for j in done[:10]:
                {"fertig": st.success, "fehler": st.error}.get(j.state, st.warning)(f"**{esc(j.title)}**: {esc(j.msg)}")
                job_files(j)
            st.button("Liste leeren", key="job_clear", on_click=jobs.clear_done, width="stretch")

    # Ergebnisse übernehmen, die außerhalb dieses Bereichs erscheinen
    again = ss.pop("job_rerun", False)
    for j in todo:
        if j.active or j.id not in ss.live_ids or j.download:
            continue
        ss.live_ids.discard(j.id)
        again = True
        if j.result is not None:  # Duplikatsuche
            ss.dupes, ss.dup_sel, ss.dup_page = j.result, set(), 1
            drop_missing()
            if ss.get("view") != "quick":  # nicht mitten aus der Schnell-Bewertung reißen
                ss.view = "dupes"
    net = [j for j in todo if j.download and j.id in ss.live_ids]
    if net and not any(j.active for j in net):
        ss.live_ids -= {j.id for j in net}
        again = True
        if not ss.media_list and ss.get("view") != "channels":  # nichts anderes geladen: neue Dateien gleich zeigen
            show_files_cb([f for j in net for f in j.files])
    if again or ss.get("had_active") and not (run or wait):
        ss.had_active = bool(run or wait)
        st.rerun()
    ss.had_active = bool(run or wait)


def job_show_cb(job_id: int):
    show_files_cb([f for j in jobs.snapshot() if j.id == job_id for f in j.files])
    st.session_state.job_rerun = True


def show_idle():
    """Was die Galerie zeigt."""
    view = st.session_state.get("view")
    if view == "quick":
        with gallery_area:
            quick_view()
    elif view == "channels":
        with gallery_area:
            channels_view()
    elif view == "dupes" and st.session_state.get("dupes") is not None:
        with gallery_area:
            dupes_view()
    elif st.session_state.media_list:
        show_media()
    elif any(j.active and j.download for j in jobs.snapshot()):
        with gallery_area:
            st.fragment(live_view, run_every=4)()
    else:
        with gallery_area:
            st.markdown("#### So geht's los")
            st.markdown("1. **⬇ Download:** Quelle und Ziel wählen, starten. Die Dateien erscheinen hier.\n"
                        "2. **🗂 Medien:** vorhandene Ordner in diese Galerie laden.\n"
                        "3. **⚡ Schnell bewerten** erscheint dann über der Galerie.\n"
                        "4. **🧹 Aufräumen:** Schlechtes und Doppeltes aussortieren.")


# ==========================================================================
# Ablauf
# ==========================================================================
def form_specs() -> list[dict]:
    """Die Eingaben im Reiter Download als Liste von Aufträgen; fehlt etwas, erscheint ein Hinweis."""
    specs, bad = [], []
    with progress_area:
        if source == "TikTok":
            root = resolve_path(out_root or "downloads")
            for n in dict.fromkeys(core.clean_username(x) for x in raw_names.splitlines() if x.strip()):
                specs.append({"source": "tiktok", "label": f"@{n}", "url": n, "target": str(root / n), "videos": True,
                              "images": False, "limit": int(limit)})
            if not specs:
                st.warning("Bitte mindestens einen Account eingeben.")
            return specs
        if not (want_videos or want_images):
            st.warning("Bitte mindestens 🎬 Videos oder 🖼 Bilder auswählen.")
            return []
        found = []  # (URL, Quelle, Ordnername)
        if source == "Gelbooru":
            r = core.build_gelbooru(gb_tags, want_videos, want_images)
            if r:
                found.append((r[0], "gelbooru", r[1]))
        else:
            for line in cd_urls.splitlines():
                r = core.parse_album_url(line) if line.strip() else None
                if r:
                    found.append((r[0], r[2], r[1]))
                elif line.strip():
                    bad.append(line.strip())
        if bad:
            st.warning("Kein gültiger Album-Link (erwartet: https://cyberdrop.xx/a/… oder "
                       "https://turbo.xx/a/… oder https://bunkr.xx/a/…): " + ", ".join(bad))
        elif not found:
            st.warning("Bitte mindestens einen Suchbegriff eingeben." if source == "Gelbooru"
                       else "Bitte mindestens einen Album-Link eingeben.")
        if found and dl_target is None:
            st.warning("Bitte im Reiter '⬇ Download' einen Zielordner wählen, in den geladen werden soll.")
            return []
    return [{"source": src, "label": key, "url": url, "target": str(dl_target), "videos": want_videos,
             "images": want_images, "limit": int(limit)} for url, src, key in found]


def start_downloads() -> None:
    # Auswahl aus dem Preload gilt nur für genau diesen Klick (auch wenn er gleich an einer Prüfung scheitert)
    ids = st.session_state.pop("gb_force_ids", None)
    specs = form_specs()
    if ids and specs:
        url, key = (st.session_state.get("gb_pre_job") or (specs[0]["url"], specs[0]["label"]))[:2]
        specs = [{**specs[0], "url": url, "label": key, "only_ids": ids}]
        st.session_state["gb_pre_checked"] = set()  # Auswahl abhaken; die Vorschau bleibt stehen
        st.session_state["gb_pre_gen"] = st.session_state.get("gb_pre_gen", 0) + 1
    if specs:
        queue_specs(specs)
        st.rerun()


def save_abos() -> None:
    specs = form_specs()
    if specs:
        n = sum(extra.abo_add(x) for x in specs)
        _toast(f"{n} Abo{'s' if n != 1 else ''} gespeichert." if n else "Dieses Abo gibt es schon.", "🔔")
        st.rerun()


def run_plan(plan: dict) -> None:
    """Papierkorb, Kopieren oder Verschieben ausführen (nach der Rückfrage)."""
    st.session_state.plan = None
    paths, ok, errs = plan["paths"], 0, []
    with progress_area:
        bar = st.progress(0.0)
    try:
        for i, p in enumerate(paths):
            core.set_progress(bar, i / len(paths), f"{i + 1} von {len(paths)}: {esc(Path(p).name)}")
            try:
                extra.trash(p) if plan["how"] == "trash" else extra.transfer(p, plan["dest"], plan["how"] == "move")
                ok += 1
            except RuntimeError as e:
                errs.append(esc(f"{Path(p).name}: {e}"))
    finally:  # auch nach Stop: Listen und Bericht stimmen
        drop_missing()
        done = {"trash": "im Papierkorb", "copy": f"kopiert nach {esc(rel(plan['dest']))}",
                "move": f"verschoben nach {esc(rel(plan['dest']))}"}[plan["how"]]
        rep = [("success" if ok else "warning", f"{ok} von {len(paths)} Dateien {done}.")]
        if errs:
            rep.append(("warning", "Nicht verarbeitet:\n\n" + "\n".join(f"- {x}" for x in errs[:10])
                        + (f"\n- … und {len(errs) - 10} weitere" if len(errs) > 10 else "")))
        st.session_state.report = rep
    st.rerun()


def run_chan_fetch() -> None:
    with progress_area:
        status = st.empty()
        status.info("Rufe die Folge-ich-Liste ab …")
        try:
            chan_add(chan.fetch_following(ck, lambda n: status.info(f"{n} Kanäle gefunden …")), "TikTok-Abruf")
        except Exception as e:  # noqa: BLE001  (auch gesperrte Cookie-Datenbank)
            status.error(str(e))
            return
    st.rerun()


with jobs_area:
    st.fragment(job_panel, run_every=1.5 if jobs.active() else None)()

if _plan and _plan["go"]:
    run_plan(_plan)
elif go:
    start_downloads()
elif abo_add:
    save_abos()
elif chan_fetch:
    run_chan_fetch()
show_idle()

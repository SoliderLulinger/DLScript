"""
TikTok Downloader – Oberfläche (Streamlit)
==========================================
Die gesamte Logik steckt in tt_core.py (liegt im selben Ordner).

Aufbau (alle Rubriken sind einklappbar):
  Links:  1 Download · 2 TikTok-Cookies · 3 Medien laden · 4 Download-Verlauf · 5 KI-Server & Screenshots · 6 H3-Prompt
          7 Metadaten · 8 Chat über die Person
  Rechts: Galerie der Videos und Bilder mit eigenen Markierungen (👍 👎 ⭐)

Start:  python -m streamlit run downloader.py   (oder start_downloader.bat / .sh)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import json

import streamlit as st
import streamlit.components.v1 as components

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tt_core as core  # noqa: E402
from tt_core import SAVED, persist, rel, resolve_path  # noqa: E402

DARK_THEME = (
    '[theme]\n'
    'base = "dark"\n'
    'primaryColor = "#7c5cff"\n'
    'backgroundColor = "#0b0f1a"\n'
    'secondaryBackgroundColor = "#141a2b"\n'
    'textColor = "#e6e8ef"\n'
    'font = "sans serif"\n'
)


DARK_EXTRA = r"""
    .stApp { background:
        radial-gradient(900px 500px at 8% -5%, rgba(124,92,255,.22), transparent 60%),
        radial-gradient(800px 500px at 95% 0%, rgba(59,130,246,.18), transparent 60%),
        radial-gradient(700px 500px at 50% 110%, rgba(236,72,153,.10), transparent 60%),
        #0b0f1a; background-attachment: fixed; }
    header[data-testid="stHeader"] { background:transparent; }
    section[data-testid="stSidebar"] { background:rgba(20,26,43,.85); backdrop-filter:blur(14px); }
    .stButton > button, .stDownloadButton > button { border-radius:12px; font-weight:600; color:#e6e8ef;
        background:rgba(255,255,255,.06); border:1px solid var(--tt-line);
        transition:transform .08s ease, box-shadow .15s ease, border-color .15s ease; }
    div[data-baseweb="input"], div[data-baseweb="textarea"], div[data-baseweb="select"] > div {
        border-radius:12px !important; background:rgba(255,255,255,.05) !important;
        border:1px solid var(--tt-line) !important; }
    div[data-baseweb="input"]:focus-within, div[data-baseweb="textarea"]:focus-within {
        border-color:var(--tt-accent) !important; box-shadow:0 0 0 3px rgba(124,92,255,.25); }
    div[data-baseweb="input"] input, div[data-baseweb="textarea"] textarea,
    div[data-baseweb="select"] input { background:transparent !important; }
    div[data-baseweb="select"] { color:#e6e8ef; }
    div[data-testid="stNumberInput"] button { background:rgba(255,255,255,.06) !important; color:#e6e8ef !important; }
    .tt-flow span { color:#cbd5e1; }
"""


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
        cfg.write_text(rest + DARK_THEME, encoding="utf-8")
        return True
    except Exception:
        return False


st.set_page_config(page_title=f"TikTok Downloader v{core.VERSION}", layout="wide")

# Nach einem Update im laufenden Betrieb lädt Streamlit nur diese Datei neu, nicht tt_core.py.
# Dann passen Versionen nicht zusammen -> klare Anweisung statt Fehlermeldung.
_disk_version = core._read_version() if hasattr(core, "_read_version") else core.VERSION
if getattr(core, "CORE_API", 0) < 18:
    st.error("⚠️ Die Datei **tt_core.py** ist älter als **downloader.py** – das Update wurde nicht vollständig "
             f"eingespielt. Geladen wurde: `{getattr(core, '__file__', '?')}`. Bitte das Programm schließen und "
             "`tt_core.py` aus dem aktuellen Update bzw. Komplettpaket in genau diesen Ordner kopieren "
             "(alte Datei ersetzen), danach neu starten.")
    st.stop()
if _disk_version != core.VERSION:
    st.error(f"🔄 Update erkannt (v{core.VERSION} → v{_disk_version}). Bitte das Programm **komplett neu "
             "starten**: Konsolenfenster schließen und start_downloader.bat erneut ausführen.")
    st.stop()

# Videos nur laden/abspielen, solange sie im sichtbaren Bereich sind (Lazy Loading).
# Der Code wird in die Hauptseite eingehängt und beobachtet alle <video>-Elemente:
# außerhalb des Sichtfelds wird die Quelle entfernt (Laden stoppt), beim Zurückscrollen
# wieder gesetzt und das Video startet.
LAZY_VIDEO_JS = """
(function () {
  if (window.__lazyVideoInit) return;
  window.__lazyVideoInit = true;
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      var v = e.target;
      if (e.isIntersecting) {
        if (!v.getAttribute('src') && v.dataset.lazySrc) {
          v.setAttribute('src', v.dataset.lazySrc);
          v.load();
        }
        if (v.hasAttribute('autoplay') || v.autoplay) {
          var p = v.play();
          if (p && p.catch) p.catch(function () {});
        }
      } else {
        v.pause();
        var src = v.getAttribute('src');
        if (src) {
          v.dataset.lazySrc = src;
          v.removeAttribute('src');
          v.load();
        }
      }
    });
  }, { rootMargin: '150px 0px', threshold: 0.01 });
  function attach(v) {
    if (v.__lazy) return;
    v.__lazy = true;
    v.preload = 'none';
    io.observe(v);
  }
  function scan(root) {
    if (root.querySelectorAll) root.querySelectorAll('video').forEach(attach);
  }
  scan(document);
  new MutationObserver(function (muts) {
    muts.forEach(function (m) {
      m.addedNodes.forEach(function (n) {
        if (n.nodeType !== 1) return;
        if (n.tagName === 'VIDEO') attach(n); else scan(n);
      });
    });
  }).observe(document.body, { childList: true, subtree: true });
})();
"""
# Beim Überfahren eines Bildes erscheint es groß in einem festen Fenster
# neben dem Mauszeiger (so wird es nicht vom scrollenden Galeriebereich abgeschnitten).
HOVER_ZOOM_JS = """
(function () {
  if (window.__hoverZoomInit) return;
  window.__hoverZoomInit = true;
  var pop = document.createElement('div');
  pop.style.cssText = 'position:fixed;z-index:99999;pointer-events:none;display:none;' +
    'background:#000;border-radius:8px;padding:2px;box-shadow:0 8px 30px rgba(0,0,0,.55);';
  var im = document.createElement('img');
  im.style.cssText = 'display:block;min-width:360px;max-width:46vw;max-height:82vh;border-radius:6px;';
  pop.appendChild(im);
  document.body.appendChild(pop);
  var last = null;
  function place(e) {
    last = e;
    var w = pop.offsetWidth, h = pop.offsetHeight;
    var x = e.clientX + 24, y = e.clientY - h / 2;
    if (x + w > window.innerWidth - 8) x = e.clientX - w - 24;
    x = Math.max(8, x);
    y = Math.max(8, Math.min(y, window.innerHeight - h - 8));
    pop.style.left = x + 'px';
    pop.style.top = y + 'px';
  }
  im.addEventListener('load', function () { if (last) place(last); });
  document.addEventListener('mouseover', function (e) {
    var t = e.target;
    if (t.tagName === 'IMG' && t.closest && t.closest('[data-testid="stImage"]')) {
      im.src = t.currentSrc || t.src;
      pop.style.display = 'block';
      place(e);
    }
  });
  document.addEventListener('mousemove', function (e) {
    if (pop.style.display === 'block') place(e);
  });
  document.addEventListener('mouseout', function (e) {
    if (e.target.tagName === 'IMG') pop.style.display = 'none';
  });
})();
"""
_INJECT_HTML = (
    "<script>(function(){try{var d=window.parent.document;"
    "if(d.getElementById('lazy-video-js'))return;"
    "var s=d.createElement('script');s.id='lazy-video-js';"
    "s.textContent=" + json.dumps(LAZY_VIDEO_JS + HOVER_ZOOM_JS) + ";d.head.appendChild(s);}catch(e){}})();</script>"
)
try:
    if hasattr(st, "iframe"):  # neuere Streamlit-Versionen (components.html ist dort veraltet)
        st.iframe(_INJECT_HTML, height=1)
    else:
        components.html(_INJECT_HTML, height=0)
except Exception:  # noqa: BLE001  (Lazy Loading ist nur eine Optimierung)
    pass

st.markdown(
    """
    <style>
    :root { --tt-accent:#7c5cff; --tt-accent2:#3b82f6; --tt-radius:16px;
            --tt-glass:rgba(255,255,255,.045); --tt-line:rgba(255,255,255,.09); }
    html, body, [class*="css"] { font-family: "Inter","Segoe UI",system-ui,-apple-system,sans-serif; }
    .block-container { padding-top: 1.6rem; max-width: 1900px; }
    .tt-head { display:flex; align-items:center; gap:.9rem; flex-wrap:wrap; margin-bottom:.2rem; }
    .tt-title { font-size:2rem; font-weight:800; letter-spacing:-.03em; line-height:1.15;
        background:linear-gradient(90deg,#a78bfa,#60a5fa 60%,#34d399); -webkit-background-clip:text;
        background-clip:text; color:transparent; }
    .tt-ver { font-size:.72rem; font-weight:700; padding:.2rem .65rem; border-radius:999px;
        border:1px solid rgba(124,92,255,.6); color:#c4b5fd; background:rgba(124,92,255,.15);
        box-shadow:0 0 14px rgba(124,92,255,.25); }
    .tt-flow { display:flex; gap:.4rem; flex-wrap:wrap; margin:.15rem 0 .6rem 0; }
    .tt-flow span { font-size:.76rem; padding:.16rem .65rem; border-radius:999px;
        background:var(--tt-glass); border:1px solid var(--tt-line); backdrop-filter:blur(8px); }
    div[data-testid="stExpander"] { border:1px solid var(--tt-line); border-radius:var(--tt-radius);
        background:var(--tt-glass); backdrop-filter:blur(12px); overflow:hidden; margin-bottom:.6rem;
        box-shadow:0 8px 28px rgba(0,0,0,.28); transition:border-color .2s ease; }
    div[data-testid="stExpander"]:hover { border-color:rgba(124,92,255,.45); }
    div[data-testid="stExpander"] details summary { padding:.6rem 1rem; }
    div[data-testid="stExpander"] summary p { font-weight:650; }
    div[data-testid="stExpander"] details[open] summary { border-bottom:1px solid var(--tt-line); }
    .stButton > button, .stDownloadButton > button { border-radius:12px; font-weight:600;
        transition:transform .08s ease, box-shadow .15s ease, border-color .15s ease; }
    div[data-baseweb="input"], div[data-baseweb="textarea"], div[data-baseweb="select"] > div {
        border-radius:12px !important; }
    .stButton > button:hover, .stDownloadButton > button:hover { transform:translateY(-1px);
        box-shadow:0 6px 18px rgba(124,92,255,.3); border-color:var(--tt-accent); color:#fff; }
    .stButton > button[kind="primary"] { background:linear-gradient(135deg,var(--tt-accent),var(--tt-accent2));
        border:none; color:#fff; box-shadow:0 4px 16px rgba(124,92,255,.35); }
    .stButton > button[kind="primary"]:hover { box-shadow:0 8px 24px rgba(124,92,255,.55); }
        div[data-testid="stAlert"] { border-radius:12px; border:1px solid var(--tt-line); }
    div[data-testid="stProgress"] > div > div { border-radius:999px; }
    div[data-testid="stProgress"] div[role="progressbar"] > div {
        background:linear-gradient(90deg,var(--tt-accent),var(--tt-accent2)); }
    div[data-testid="stVideo"] video {
        height: 210px; width: 100%; object-fit: cover;
        border-radius: 14px; background: #000; box-shadow:0 6px 20px rgba(0,0,0,.45); }
    div[data-testid="stImage"] img { border-radius:14px; box-shadow:0 6px 20px rgba(0,0,0,.45); }
    div[data-testid="stVerticalBlockBorderWrapper"] { border-radius:var(--tt-radius); }
    h3 { letter-spacing:-.01em; }
    ::-webkit-scrollbar { width:10px; height:10px; }
    ::-webkit-scrollbar-thumb { background:rgba(255,255,255,.14); border-radius:999px; }
    ::-webkit-scrollbar-thumb:hover { background:rgba(124,92,255,.6); }
    ::-webkit-scrollbar-track { background:transparent; }
    </style>
    """,
    unsafe_allow_html=True,
)

if st.get_option("theme.base") == "dark":
    st.markdown("<style>\n"+DARK_EXTRA+"</style>", unsafe_allow_html=True)

if ensure_theme():
    st.info("🌙 Dunkles Design wurde eingetragen – bitte das Programm einmal neu starten, dann ist es aktiv.")



def show_video(path: str, key: str):
    """Video stumm, automatisch und in Schleife. Ein eindeutiger Alt-Text macht jedes Element
    unverwechselbar (identische Dateien würden sonst in neuem Streamlit einen Fehler auslösen)."""
    base = {"autoplay": True, "muted": True, "loop": True}
    for kwargs in ({**base, "alt": f"{Path(path).name} [{key}]"}, base, {}):
        try:
            st.video(path, **kwargs)
            return
        except TypeError:  # ältere Streamlit-Version kennt einzelne Optionen nicht
            continue


# ==========================================================================
# Galerie (rechte Spalte)
# ==========================================================================
def manual_cb(path: str, action: str):
    """👍 / 👎 / ⭐ unter einem Medium: Markierung speichern (markierungen.json im Ordner)."""
    if not core.set_manual(path, action):
        _toast("Markierung konnte nicht gespeichert werden (Ordner schreibgeschützt?).", "⚠️")


def toggle_shot_sel(path: str):
    """Haken unter einem Video gesetzt/entfernt."""
    sel = list(st.session_state.shot_sel)
    if st.session_state.get(f"shotsel::{path}"):
        if path not in sel:
            sel.append(path)
    elif path in sel:
        sel.remove(path)
    st.session_state.shot_sel = sel


def shot_select_cb(mode: str):
    """'Alle angezeigten' / 'Alle geladenen' Videos wählen oder 'Keine'."""
    if mode == "none":
        st.session_state.shot_sel = []
        return
    shown = st.session_state.get("media_shown")
    src = st.session_state.media_list if (mode == "all" or shown is None) else shown
    vids = [p for p in src if core.media_kind(p) == "video"]
    st.session_state.shot_sel = list(dict.fromkeys(list(st.session_state.shot_sel) + vids))


def is_ref(path: str) -> bool:
    return any(r["path"] == path for r in st.session_state.p_refs)


def toggle_ref(path: str, key: str):
    """Haken '🎬 Für Prompt' (Galerie) oder bei einem Screenshot (Rubrik 6) gesetzt/entfernt."""
    refs = [r for r in st.session_state.p_refs if r["path"] != path]
    if st.session_state.get(key):
        refs.append({"path": path, "kind": core.media_kind(path)})
    st.session_state.p_refs = refs


def ref_move(i: int, d: int):
    refs = list(st.session_state.p_refs)
    j = i + d
    if 0 <= j < len(refs):
        refs[i], refs[j] = refs[j], refs[i]
        st.session_state.p_refs = refs


def ref_remove(i: int):
    refs = list(st.session_state.p_refs)
    if 0 <= i < len(refs):
        refs.pop(i)
        st.session_state.p_refs = refs


def ana_edit(path: str, role: str, model: str, key: str):
    """Analyse von Hand geändert: so speichern, dass sie beim Prompt verwendet wird."""
    core.set_analysis(path, role, model, st.session_state.get(key, ""))


def _ana_key(path: str, role: str, model: str) -> str:
    return f"pana::{path}::{role}::{model}"


def ref_clear():
    st.session_state.p_refs = []


def toggle_chat(path: str, *_old):
    """Knopf '💬 Für Chat' unter einem Bild: in den Chat nehmen bzw. wieder herausnehmen.
    (*_old: verträgt auch noch den Aufruf des früheren Hakens, falls nach einem Update die alte Seite offen war.)"""
    imgs = list(st.session_state.chat_imgs)
    if path in imgs:
        imgs.remove(path)
    elif len(imgs) < core.CHAT_MAX_IMAGES:
        imgs.append(path)
    else:
        _toast(f"Höchstens {core.CHAT_MAX_IMAGES} Bilder im Chat.", "⚠️")
    st.session_state.chat_imgs = imgs


def chat_remove_cb(path: str):
    st.session_state.chat_imgs = [p for p in st.session_state.chat_imgs if p != path]


def chat_reset_cb(images: bool):
    """Neues Gespräch (Verlauf leeren); mit images=True auch die Bilder entfernen."""
    st.session_state.chat_hist = []
    st.session_state.chat_err = ""
    st.session_state.pop("chat_id", None)
    if images:
        st.session_state.chat_imgs = []


def chat_ana_edit(path: str, model: str, key: str):
    core.chat_set_analysis(path, model, st.session_state.get(key, ""))


def _chat_ana_key(path: str, model: str) -> str:
    return f"cana::{path}::{model}"


def ai_test_cb(backend: str, host: str, key: str):
    ok, msg, names = core.ai_test_connection(backend, host, key)
    st.session_state.ai_models = names
    st.session_state.ai_test_msg = (ok, msg)


class Gallery:
    def __init__(self, container, cols: int, record: bool = True, marks: bool = False):
        self.container, self.grid, self.record, self.marks = container, cols, record, marks
        self.count, self.cols, self._cache = 0, None, {}
        if record:  # neue Galerie: Liste der Einträge zurücksetzen
            st.session_state["gallery_items"] = []
            st.session_state["view"] = "gallery"

    def add(self, path: str):
        if self.record:
            st.session_state["gallery_items"].append(path)
        if self.count % self.grid == 0:
            self.cols = self.container.columns(self.grid)
        col = self.cols[self.count % self.grid]
        uid = f"gal{self.count}"
        with col:
            if Path(path).suffix.lower() in core.IMAGE_EXTS:
                st.image(path, use_container_width=True)
            else:
                show_video(path, f"{uid}::video")
            if self.marks:  # während eines Downloads keine Knöpfe (ein Klick würde ihn abbrechen)
                self._manual_buttons(core.find_label(path, self._cache) or {}, path)
                if core.media_kind(path) == "video":
                    _k = f"shotsel::{path}"
                    st.session_state[_k] = path in st.session_state.shot_sel
                    st.checkbox("📸 Screenshots", key=_k, on_change=toggle_shot_sel, args=(path,),
                                help="Video für '5 · KI-Server & Screenshots' auswählen.")
                _pk = f"pref::{path}"
                st.session_state[_pk] = is_ref(path)
                st.checkbox("🎬 Für Prompt", key=_pk, on_change=toggle_ref, args=(path, _pk),
                            help="Als Referenz für '6 · H3-Prompt' verwenden (Reihenfolge = Reihenfolge der Haken).")
                if core.media_kind(path) == "image":
                    _on = path in st.session_state.chat_imgs
                    st.button("✅ Im Chat" if _on else "💬 Für Chat", key=f"chatbtn::{path}", on_click=toggle_chat,
                              args=(path,), type="primary" if _on else "secondary", use_container_width=True,
                              help="Nur diese Bilder verwendet '8 · Chat über die Person'. Nochmal klicken nimmt "
                                   "das Bild wieder heraus.")
            name = Path(path).name
            st.caption(name if len(name) <= 38 else name[:35] + "…")
        self.count += 1

    @staticmethod
    def _manual_buttons(label: dict, path: str):
        """Eigenes Urteil: 👍 gut, 👎 schlecht, ⭐ Favorit (zum Filtern und Sortieren)."""
        m1, m2, m3 = st.columns(3)
        for col, act, icon, tip in ((m1, "up", "👍", "Gut"),
                                    (m2, "down", "👎", "Schlecht"),
                                    (m3, "fav", "⭐", "Favorit")):
            on = bool(label.get("fav")) if act == "fav" else label.get("manual") == act
            col.button(icon, key=f"man::{act}::{path}", type="primary" if on else "secondary",
                       on_click=manual_cb, args=(path, act), help=tip, use_container_width=True)


# ==========================================================================
# Geladenes Material (Auswahl, Laden, Umschalten)
# ==========================================================================
st.session_state.setdefault("media_list", [])      # das geladene Material (Pfade)
st.session_state.setdefault("media_src", [])       # Ordner, aus denen geladen wurde
st.session_state.setdefault("media_marked_only", False)
st.session_state.setdefault("incl_sub", False)
st.session_state.setdefault("shot_sel", [])         # für Screenshots angehakte Videos (Pfade)
st.session_state.setdefault("ai_models", [])        # Ergebnis des letzten Verbindungstests
st.session_state.setdefault("h3_err", "")
st.session_state.setdefault("p_refs", [])           # Referenzen für den H3-Prompt: {"path", "kind"} in Reihenfolge
st.session_state.setdefault("chat_imgs", [])        # Bilder für den Chat (Rubrik 8), in Reihenfolge
st.session_state.setdefault("chat_hist", [])        # Gesprächsverlauf: {"role": "user"|"assistant", "content"}
st.session_state.setdefault("chat_err", "")


def refresh_media():
    """Liste des geladenen Materials aus den gemerkten Ordnern neu aufbauen."""
    if not st.session_state.media_src:
        return
    files = core.collect_media([Path(f) for f in st.session_state.media_src],
                               st.session_state.incl_sub, st.session_state.media_marked_only)
    st.session_state.media_list = [str(p) for p in files]
    st.session_state.view = "media"


def load_media(folders, only_marked: bool):
    st.session_state.media_src = [str(f) for f in folders]
    st.session_state.media_marked_only = only_marked
    refresh_media()


def meta_read_cb(folders: list):
    """7 · Metadaten: alle Dateien der angehakten Ordner (sonst das geladene Material) auslesen."""
    if folders:
        files = [str(p) for p in core.collect_media([Path(f) for f in folders], st.session_state.incl_sub, False)]
    else:
        files = list(st.session_state.media_list)
    if not files:
        st.session_state.meta_msg = ("warn", "Bitte unter '3 · Medien laden' Ordner anhaken oder Material laden.")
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
    st.session_state.media_src = []
    st.session_state.view = "media"


def load_cb(folders: list, only_marked: bool):
    """Klick auf 'Medien laden': läuft VOR dem Neuaufbau der Seite, damit Person-Auswahl, Galerie
    und Knöpfe sofort das neue Material kennen."""
    if not folders:
        st.session_state.load_msg = {"kind": "warn",
                                     "text": "Bitte unter '3 · Medien laden' mindestens einen Ordner wählen."}
        return
    old = (list(st.session_state.media_list), list(st.session_state.media_src),
           st.session_state.media_marked_only)
    load_media([Path(f) for f in folders], only_marked)
    if not st.session_state.media_list:
        (st.session_state.media_list, st.session_state.media_src, st.session_state.media_marked_only) = old
        st.session_state.load_msg = {"kind": "error", "text": (
            "Kein markiertes Material gefunden. Markiere Medien mit 👍 👎 ⭐ oder wähle andere Ordner."
            if only_marked else "In den gewählten Ordnern liegen keine Videos oder Bilder.")}
    else:
        st.session_state.load_msg = {"kind": "ok"}


def adopt_gallery():
    """Frisch heruntergeladenes Material gilt danach als geladenes Material."""
    items = list(st.session_state.get("gallery_items", []))
    if items:
        st.session_state.media_list = items
        st.session_state.media_src = []
        st.session_state.view = "media"


def toggle_sub():
    st.session_state.incl_sub = not st.session_state.incl_sub
    refresh_media()


def show_media_view():
    st.session_state.view = "media"


def render_media(container):
    """Das geladene Material mit deinen Markierungen (👍 👎 ⭐)."""
    g = Gallery(container, GRID_COLS, record=False, marks=True)
    shown = st.session_state.get("media_shown")
    shown = st.session_state.media_list if shown is None else shown
    if not shown:
        with container:
            st.info("Kein Medium passt zu den Filtern. Filter lockern unter '🔎 Filter & Sortierung'.")
    for p in shown:
        g.add(p)


def _toast(msg: str, icon: str = "✅"):
    try:
        st.toast(msg, icon=icon)
    except Exception:  # noqa: BLE001
        pass


def redo_cb(idx: int):
    hist = core.history_load()
    if 0 <= idx < len(hist):
        st.session_state.redo_job = hist[idx]


def folder_tree(root: Path, with_pics: bool = False) -> list[tuple[Path, int]]:
    """Ordner unterhalb von root als Liste (Ordner, Tiefe); Tool-Ordner werden ausgeblendet.
    'pics'- und Screenshot-Ordner nur mit with_pics (als eigene, anhakbare Ordner)."""
    hidden = {core.PICS_DIRNAME} if not with_pics else set()
    out: list[tuple[Path, int]] = []

    def walk(folder: Path, depth: int):
        out.append((folder, depth))
        try:
            subs = sorted(p for p in folder.iterdir() if p.is_dir() and p.name not in hidden
                          and not core.is_hidden_dir(p.name) and not p.name.startswith(".")
                          and (with_pics or not core.is_shots_dir(p.name)))
        except OSError:
            subs = []
        for sub in subs:
            walk(sub, depth + 1)

    walk(root, 0)
    return out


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
        st.session_state.dl_target = str(new)
        st.session_state.dl_newname = ""
    except OSError as e:
        st.session_state.dl_new_err = str(e)


def create_dl_root(root: str):
    try:
        Path(root).mkdir(parents=True, exist_ok=True)
        st.session_state.dl_target = root
    except OSError as e:
        st.session_state.dl_new_err = str(e)


# ==========================================================================
# Kopfbereich: Spaltenbreite
# ==========================================================================
st.markdown(
    f"<div class='tt-head'><span class='tt-title'>TikTok Downloader</span>"
    f"<span class='tt-ver'>Version {core.VERSION}</span></div>"
    "<div class='tt-flow'><span>1 Quelle laden</span><span>3 Medien laden</span>"
    "<span>👍 👎 ⭐ markieren</span><span>4 Verlauf</span><span>5 Screenshots</span><span>6 H3-Prompt</span><span>8 Chat</span></div>",
    unsafe_allow_html=True)
_s1, _s2, _ = st.columns([1, 1, 1])
with _s1:
    col_pct = st.slider(
        "↔ Breite der linken Spalte", 20, 70, int(SAVED.get("col_pct", 38)), format="%d%%",
        help="Verbreitert die linke Spalte, um mehr Text zu lesen. Wird gespeichert.",
    )
persist(col_pct=col_pct)
with _s2:
    gallery_h = st.slider(
        "↕ Höhe der Galerie (px)", 400, 2000, int(SAVED.get("gallery_h", 1000)), step=50,
        help="Die Galerie rechts bekommt eine eigene Scrollleiste und scrollt getrennt von der "
        "Seite. Bei 1000 px erscheint sie ab etwa 8 Videos (bei 4 Spalten). Wird gespeichert.",
    )
persist(gallery_h=gallery_h)
_right = 100 - col_pct
GRID_COLS = 4 if _right >= 60 else 3 if _right >= 45 else 2

col_left, col_right = st.columns([col_pct, _right], gap="large")

# ==========================================================================
# Linke Spalte
# ==========================================================================
with col_left:
    stop = st.button("⏹ Stop", use_container_width=True,
                     help="Bricht den laufenden Download ab.")
    progress_area = st.container()

    # ---- 1 Download --------------------------------------------------------
    SOURCES = ["TikTok", "Cyberdrop / Turbo / Bunkr", "Gelbooru"]
    with st.expander("1 · Download", expanded=True):
        _saved_src = SAVED.get("source", "TikTok")
        source = st.selectbox(
            "Quelle", SOURCES, index=SOURCES.index(_saved_src) if _saved_src in SOURCES else 0,
            help="Wähle, woher geladen wird. Darunter erscheinen die passenden Felder.",
        )
        persist(source=source)

        raw_names = cd_urls = gb_tags = gb_user = gb_key = ""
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
                                   placeholder="https://cyberdrop.cr/a/abc123\nhttps://turbo.cr/a/xyz789\nhttps://bunkr.cr/a/def456")
        else:
            gb_tags = st.text_input(
                "Suchbegriffe (Tags, mit Leerzeichen) oder Gelbooru-Link",
                value=SAVED.get("gb_tags", ""), placeholder="dancing 1girl",
                help="Tags ausschließen mit Minus davor, z. B. '-black_hair' (Material mit diesem Tag wird "
                     "nicht geladen). Nur Videos: Tag 'video' wird ergänzt. Nur Bilder: '-video' "
                     "schließt Videos aus. Geladen wird immer die Originaldatei in voller Auflösung.",
            )
            gb_user = st.text_input("Gelbooru User-ID (optional)", value=SAVED.get("gb_user", ""))
            gb_key = st.text_input("Gelbooru API-Key (optional)", value=SAVED.get("gb_key", ""),
                                   type="password",
                                   help="Nicht nötig: ohne Konto und ohne Key lädt das Tool über die normalen "
                                   "Webseiten. Nur ausfüllen, wenn du die API nutzen willst. "
                                   "Wird in settings.json gespeichert.")
            persist(gb_tags=gb_tags.strip(), gb_user=gb_user.strip(), gb_key=gb_key.strip())

        out_root = st.text_input(
            "Zielordner (relativ zu downloader.py)", value=SAVED.get("out_root", "downloads")
        )
        persist(out_root=out_root.strip())
        if source == "TikTok":
            limit = st.number_input("Max. Videos pro Account (0 = alle)", 0, value=0, step=10)
            want_videos, want_images = True, False
        else:
            limit = st.number_input("Max. Dateien pro Link/Suche (0 = alle)", 0,
                                    value=int(SAVED.get("limit_other", 50)), step=10)
            persist(limit_other=int(limit))
            st.markdown("**Was soll geladen werden?**")
            _c1, _c2 = st.columns(2)
            want_videos = _c1.checkbox("🎬 Videos", value=bool(SAVED.get("dl_videos", True)))
            want_images = _c2.checkbox("🖼 Bilder", value=bool(SAVED.get("dl_images", False)))
            persist(dl_videos=want_videos, dl_images=want_images)
        dl_target: Path | None = None
        if source != "TikTok":
            # Zielordner: Struktur anzeigen, Haken setzen = dort hinein wird geladen
            st.markdown("**Wohin soll geladen werden?**")
            _root = resolve_path(out_root or "downloads")
            if not _root.is_dir():
                st.caption(f"Den Ordner '{rel(_root)}' gibt es noch nicht.")
                st.button("Ordner anlegen", on_click=create_dl_root, args=(str(_root),),
                          key="dl_make_root")
            else:
                st.session_state.setdefault("dl_target", SAVED.get("dl_target", ""))
                _tree = folder_tree(_root)
                if not any(str(f) == st.session_state.dl_target for f, _ in _tree):
                    st.session_state.dl_target = ""  # gewählter Ordner existiert nicht mehr
                with st.container(height=220, border=True):
                    for _f, _d in _tree:
                        _k = f"dlt::{_f}"
                        st.session_state[_k] = (str(_f) == st.session_state.dl_target)
                        _txt = f"📁 {_f.name if _d else _f.name + ' (Hauptordner)'}"
                        if _d:
                            _, _cell = st.columns([_d, 12])
                            with _cell:
                                st.checkbox(_txt, key=_k, on_change=pick_dl_target, args=(str(_f),))
                        else:
                            st.checkbox(_txt, key=_k, on_change=pick_dl_target, args=(str(_f),))
                if st.session_state.dl_target:
                    dl_target = Path(st.session_state.dl_target)
                    persist(dl_target=st.session_state.dl_target)
                    st.caption(f"Geladen wird nach: **{rel(dl_target)}**")
                else:
                    st.caption("⬆ Setze einen Haken bei dem Ordner, in den geladen werden soll.")
                _n1, _n2 = st.columns([3, 2])
                _n1.text_input("Neuer Unterordner", key="dl_newname", placeholder="z. B. anna",
                               label_visibility="collapsed")
                _n2.button("➕ Ordner anlegen", on_click=create_dl_folder,
                           args=(str(dl_target or _root),), key="dl_make_folder", use_container_width=True,
                           help="Legt einen neuen Ordner unter dem angehakten Ordner an und wählt ihn aus.")
                if st.session_state.get("dl_new_err"):
                    st.warning(st.session_state.pop("dl_new_err"))
        sleep = st.slider("Pause zwischen Downloads (Sek.)", 0, 10, int(SAVED.get("sleep", 2)),
                          help="TikTok, Cyberdrop/Turbo/Bunkr: Pause nach jeder Datei. Gelbooru: Pause nur "
                               "zwischen den Trefferseiten, die Dateien selbst laden parallel.")
        persist(sleep=sleep)

        # ---- Gelbooru Preload ----
        if source == "Gelbooru":
            st.markdown("---")
            st.markdown("**Preload (auswählen vor dem Download)**")
            pre_pages = st.number_input("Seiten vorladen (nur ungesehene)", 1, 20, 2, key="gb_pre_pages")
            c_pre, c_clear = st.columns(2)
            _pre_job = core.build_gelbooru(gb_tags, want_videos, want_images)
            if c_pre.button("🔍 Preload starten", use_container_width=True, key="gb_preload"):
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
            if c_clear.button("🗑 Preload löschen (wieder anzeigen)", use_container_width=True, key="gb_clear"):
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

        go = st.button("⬇ Download starten", type="primary", use_container_width=True)
        start = go and source == "TikTok"
        cd_btn = go and source != "TikTok"

    # ---- 2 Cookies ---------------------------------------------------------
    with st.expander("2 · TikTok-Cookies (Anmeldung vom Browser)", expanded=False):
        st.caption(
            "Das Tool nutzt die Cookies deines Browsers (darin steckt auch der msToken). "
            "Du musst nichts kopieren, nur in diesem Browser bei tiktok.com angemeldet sein."
        )
        modes = {"Keine": "none", "Aus Browser lesen": "browser", "cookies.txt-Datei": "file"}
        mode_label = st.radio(
            "Cookie-Quelle", list(modes), horizontal=True,
            index=list(modes.values()).index(SAVED.get("cookie_mode", "none")),
        )
        ck = {"mode": modes[mode_label], "browser": SAVED.get("cookie_browser", "brave"),
              "profile": SAVED.get("cookie_profile", ""), "file": SAVED.get("cookie_file", "cookies.txt")}
        if ck["mode"] == "browser":
            ck["browser"] = st.selectbox(
                "Browser", core.BROWSERS,
                index=core.BROWSERS.index(ck["browser"]) if ck["browser"] in core.BROWSERS else 0,
                help="Den Browser vorher schließen, sonst ist die Cookie-Datenbank gesperrt.",
            )
            ck["profile"] = st.text_input(
                "Profil (optional)", value=ck["profile"],
                help="Nur nötig, wenn du in Brave mehrere Profile nutzt, z. B. 'Profile 1'.",
            )
        elif ck["mode"] == "file":
            ck["file"] = st.text_input(
                "Pfad zur cookies.txt (relativ zu downloader.py)", value=ck["file"],
                help="Export z. B. mit der Browser-Erweiterung 'Get cookies.txt LOCALLY'. "
                "Der sicherste Weg, falls das direkte Auslesen nicht klappt.",
            )
        persist(cookie_mode=ck["mode"], cookie_browser=ck["browser"],
                cookie_profile=ck["profile"], cookie_file=ck["file"])

        if ck["mode"] != "none" and st.button("🍪 Cookies testen", use_container_width=True):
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

    # ---- 3 Medien laden ------------------------------------------------------
    selected_folders: list[Path] = []
    with st.expander("3 · Medien laden", expanded=False):
        root_dir = resolve_path(out_root or "downloads")
        tree: list[tuple[Path, int]] = []

        if not root_dir.is_dir():
            st.caption(f"Der Ordner '{rel(root_dir)}' existiert noch nicht.")
        else:
            tree = folder_tree(root_dir, with_pics=True)
            keys = {f: f"sel::{f}" for f, _ in tree}

            def set_all_folders(value: bool):
                for k in keys.values():
                    st.session_state[k] = value

            f1, f2 = st.columns(2)
            f1.button("Alle Ordner", on_click=set_all_folders, args=(True,), use_container_width=True)
            f2.button("Keine Ordner", on_click=set_all_folders, args=(False,), use_container_width=True)
            with st.container(height=240, border=True):
                for folder, depth in tree:
                    n = len(core.list_media(folder, False))
                    name = folder.name if depth else f"{folder.name} (Hauptordner)"
                    _icon = ("🖼" if folder.name == core.PICS_DIRNAME else
                             "📸" if core.is_shots_dir(folder.name) else "📁")
                    text = f"{_icon} {name} · {n} Dateien"
                    if depth:
                        _, cell = st.columns([depth, 12])
                        with cell:
                            checked = st.checkbox(text, key=keys[folder])
                    else:
                        checked = st.checkbox(text, key=keys[folder])
                    if checked:
                        selected_folders.append(folder)
            st.caption(f"{len(selected_folders)} Ordner gewählt. Markiere danach rechts direkt an den "
                       "Bildern und Videos mit 👍 👎 ⭐.")

        incl = st.session_state.incl_sub
        st.button(("✅ Unterordner einbezogen (klicken zum Ausschalten)" if incl
                   else "📂 Auch Unterordner wählen"),
                  key="sub_left", on_click=toggle_sub, use_container_width=True,
                  help="Aus: nur Dateien direkt in den angehakten Ordnern ('pics' nur, wenn der Ordner "
                       "selbst angehakt ist). An: alle Videos und Bilder in allen Unterordnern.")
        st.button("🗂 Alle Medien der gewählten Ordner laden", type="primary", use_container_width=True,
                  on_click=load_cb, args=([str(f) for f in selected_folders], False))
        st.button(
            "📂 Nur markiertes Material laden", use_container_width=True,
            on_click=load_cb, args=([str(f) for f in selected_folders] or [str(f) for f, _ in tree], True),
            help="Lädt nur Videos und Bilder, die du mit 👍 👎 oder ⭐ markiert hast. Ist kein Ordner "
            "gewählt, werden alle Ordner unterhalb des Zielordners durchsucht.",
        )

    # ---- 4 Download-Verlauf ------------------------------------------------
    with st.expander("4 · Download-Verlauf", expanded=False):
        _hist = core.history_load()
        if not _hist:
            st.caption("Noch keine Downloads seit dem Start. Jeder Download erscheint hier mit Datum, Ziel und Anzahl "
                       "(nur im Arbeitsspeicher, es wird keine Datei angelegt).")
        else:
            _rows = [{"Zeit": h.get("time", "").replace("T", " ")[:16], "Quelle": h.get("source", ""),
                      "Link / Account": h.get("label", ""), "Ziel": rel(Path(h["target"])) if h.get("target") else "",
                      "Neu": h.get("new", 0), "Schon da": h.get("skipped", 0),
                      "Status": "✅" if h.get("ok", True) else "⚠️ " + str(h.get("error", ""))[:60]}
                     for h in _hist[:30]]
            st.dataframe(_rows, hide_index=True, use_container_width=True, height=min(240, 45 + 35 * len(_rows)))
            _hi = st.selectbox("Eintrag", list(range(len(_rows))), key="hist_pick",
                               format_func=lambda i: f"{_rows[i]['Zeit']} · {_rows[i]['Quelle']} · {_rows[i]['Link / Account']}")
            _h1, _h2 = st.columns([3, 2])
            _h1.button("↻ Nur Neues nachladen", on_click=redo_cb, args=(_hi,), use_container_width=True,
                       key="hist_redo", help="Startet den Download erneut mit den aktuellen Einstellungen "
                       "(Max. Dateien, Pause). Schon vorhandene Dateien werden übersprungen.")
            _h2.button("🧹 Verlauf leeren", on_click=core.history_clear, use_container_width=True, key="hist_clear")

    # ---- 5 KI-Server & Screenshots -----------------------------------------
    shots_go = False
    shot_videos: list[str] = []
    with st.expander("5 · KI-Server & Screenshots", expanded=False):
        st.markdown("**KI-Server**")
        _bk = list(core.AI_BACKENDS)
        _sb = SAVED.get("ai_backend", _bk[0])
        ai_backend = st.selectbox(
            "Anbindung", _bk, index=_bk.index(_sb) if _sb in _bk else 0, key="ai_backend_sel",
            help="Lokaler Ollama- oder LM-Studio-Server, oder ein Dienst mit API-Key (OpenAI-kompatibel, "
                 "Adresse frei änderbar).")
        _bi = _bk.index(ai_backend)
        _bcfg = core.AI_BACKENDS[ai_backend]
        ai_host = st.text_input("Adresse", value=SAVED.get(f"ai_host::{ai_backend}", _bcfg["host"]),
                                key=f"ai_host_in_{_bi}",
                                help="Ollama: http://localhost:11434 · LM Studio: http://localhost:1234 · "
                                     "OpenRouter: https://openrouter.ai/api/v1 · andere Dienste: Basisadresse inkl. /v1")
        ai_key = ""
        if _bcfg["key"]:
            ai_key = st.text_input("API-Key", value=SAVED.get(f"ai_key::{ai_backend}", SAVED.get("ai_key", "")),
                                   type="password", key=f"ai_key_in_{_bi}",
                                   help=("OpenRouter: Key unter openrouter.ai/keys erstellen. " if ai_backend == core.OPENROUTER
                                         else "") + "Wird im Klartext in settings.json gespeichert (wie der Gelbooru-Key).")
        st.button("🔌 Verbindung testen", on_click=ai_test_cb, args=(ai_backend, ai_host, ai_key),
                  key="ai_test_btn", use_container_width=True,
                  help="Fragt nur die Modellliste ab. Es werden keine Bilder oder Medien gesendet.")
        _tm = st.session_state.get("ai_test_msg")
        if _tm:
            (st.success if _tm[0] else st.error)(_tm[1])
        _models = st.session_state.ai_models
        _sm = SAVED.get("ai_model", "")
        if _models:
            ai_model = st.selectbox("Modell", _models, index=_models.index(_sm) if _sm in _models else 0,
                                    key="ai_model_sel")
        else:
            ai_model = st.text_input("Modell (nach dem Verbindungstest wählbar)", value=_sm, key="ai_model_in")
        persist(ai_backend=ai_backend, **{f"ai_host::{ai_backend}": ai_host.strip()}, ai_model=ai_model.strip(),
                **({f"ai_key::{ai_backend}": ai_key.strip()} if _bcfg["key"] else {}))
        _caps = core.model_caps(ai_model)
        if _caps:
            st.caption(f"Modell versteht: Bilder {'✅' if 'image' in _caps else '❌'} · "
                       f"ganze Videos {'✅' if 'video' in _caps else '❌ (Videos werden als Einzelbilder analysiert)'}")
        st.caption("Gesendet wird nur in Rubrik 6: die dort gewählten Bilder und Videos zur Analyse und Idee.")

        st.markdown("**Screenshots aus Videos**")
        shots_n = st.number_input(
            "Anzahl Screenshots pro Video", 1, 200, int(SAVED.get("shots_n", 10)), step=1, key="shots_n_in",
            help="Gleichmäßig über das Video verteilt. Beispiel: 10 Bilder bei 20 Sekunden = alle 2 Sekunden "
                 "eines (jeweils in der Mitte ihres Abschnitts, also nie das allererste/letzte Bild).")
        persist(shots_n=int(shots_n))
        shots_over = st.checkbox("Vorhandene Screenshots neu erzeugen", value=False, key="shots_over",
                                 help="Aus: Videos, die schon genau diese Anzahl Screenshots haben, werden übersprungen.")
        _ml = set(st.session_state.media_list)
        shot_videos = [p for p in st.session_state.shot_sel if p in _ml]
        if not st.session_state.media_list:
            st.caption("Lade zuerst Medien unter '3 · Medien laden'. Danach setzt du in der Galerie unter jedem "
                       "Video den Haken '📸 Screenshots'.")
        else:
            _a1, _a2, _a3 = st.columns(3)
            _a1.button("Alle angezeigten", on_click=shot_select_cb, args=("shown",), key="shot_all_shown",
                       use_container_width=True, help="Alle Videos, die rechts (nach den Filtern) angezeigt werden.")
            _a2.button("Alle geladenen", on_click=shot_select_cb, args=("all",), key="shot_all_loaded",
                       use_container_width=True, help="Alle geladenen Videos, auch wenn sie gefiltert sind.")
            _a3.button("Keine", on_click=shot_select_cb, args=("none",), key="shot_none",
                       use_container_width=True)
            st.caption(f"{len(shot_videos)} Videos gewählt.")
            if shot_videos:
                _outs = sorted({rel(core.shots_folder(p)) for p in shot_videos})
                st.caption("Ablage: " + " · ".join(_outs[:4]) + (f" · … (+{len(_outs) - 4})" if len(_outs) > 4 else ""))
        if not core.find_ffmpeg():
            st.warning("ffmpeg wurde nicht gefunden. Das Paket 'imageio-ffmpeg' wird beim Start aus "
                       "requirements.txt installiert (Programm neu starten) oder ffmpeg im PATH einrichten.")
        shots_go = st.button("📸 Screenshots extrahieren", type="primary", use_container_width=True,
                             key="shots_go", disabled=not shot_videos)

    # ---- 6 H3-Prompt (I2V / Ref2Video) -----------------------------------------
    with st.expander("6 · H3-Prompt (I2V / Ref2Video)", expanded=False):
        st.caption("Das Modell aus Rubrik 5 analysiert zuerst jedes gewählte Bild und Video und schreibt dann daraus "
                   "einen Prompt für MiniMax H3 (DaSiWa MiniMaxH3 Director), immer für 10 Sekunden. Das Modell muss "
                   "Bilder verstehen können.")
        _modes = {"I2V (Startbild → Video)": "i2v", "Ref2Video (Referenzen)": "ref"}
        _sm6 = SAVED.get("h3_mode", "ref")
        h3_mode = _modes[st.radio("Modus", list(_modes), horizontal=True, key="h3_mode_sel",
                                  index=list(_modes.values()).index(_sm6) if _sm6 in _modes.values() else 1)]
        persist(h3_mode=h3_mode)
        h3_idea = st.text_area("Idee", value=SAVED.get("h3_idea", ""), height=120, key="h3_idea_in",
                               placeholder="z. B. Sie hält das Produkt in die Kamera, lächelt, dreht sich zur Seite "
                                           "und zeigt auf das Logo. Helles Studio, ruhige Kamera.",
                               help="Darf auf Deutsch sein, der Prompt wird auf Englisch geschrieben.")
        persist(h3_idea=h3_idea)

        # Screenshots auswählen
        _vids_shots = [p for p in st.session_state.media_list
                       if core.media_kind(p) == "video" and core.list_shots(p)]
        st.markdown("**Screenshots auswählen**")
        if not _vids_shots:
            st.caption("Noch keine Screenshots: in Rubrik 5 erzeugen. Videos und Bilder hakst du in der Galerie "
                       "mit '🎬 Für Prompt' an.")
        else:
            _pv = st.selectbox("Video", _vids_shots, key="h3_shot_video", format_func=lambda p: Path(p).name)
            _shots = core.list_shots(_pv)
            with st.container(height=260, border=True):
                for _r in range(0, len(_shots), 4):
                    _cs = st.columns(4)
                    for _c, _sp in zip(_cs, _shots[_r:_r + 4]):
                        with _c:
                            st.image(str(_sp), use_container_width=True)
                            _sk = f"pshot::{_sp}"
                            st.session_state[_sk] = is_ref(str(_sp))
                            st.checkbox(_sp.stem.rsplit("_", 1)[-1], key=_sk, on_change=toggle_ref,
                                        args=(str(_sp), _sk))

        # Gewählte Referenzen: Reihenfolge, Rolle, Hinweis
        _refs = st.session_state.p_refs
        _pics = [r for r in _refs if r["kind"] == "image"]
        _vds = [r for r in _refs if r["kind"] == "video"]
        st.markdown(f"**Referenzen** ({len(_pics)} Bilder, {len(_vds)} Videos)")
        if not _refs:
            st.caption("Noch nichts gewählt.")
        _pn = _vn = 0
        for _i, _r in enumerate(_refs):
            _isv = _r["kind"] == "video"
            if _isv:
                _vn += 1
                _lab = f"<Video {_vn}>" if h3_mode == "ref" else f"Bewegungsvorlage {_vn}"
                _roles = list(core.H3_VID_ROLES)
            else:
                _pn += 1
                _lab = (f"<Picture {_pn}>" if (h3_mode == "ref" or _pn == 1) else f"Zusatzbild {_pn - 1}")
                if h3_mode == "i2v" and _pn == 1:
                    _lab += " = Startbild"
                _roles = list(core.H3_PIC_ROLES)
            with st.container(border=True):
                _c1, _c2 = st.columns([1, 3])
                with _c1:
                    if _isv:
                        st.caption("🎬 Video")
                    else:
                        st.image(_r["path"], use_container_width=True)
                with _c2:
                    st.markdown(f"**{_lab}** · {Path(_r['path']).name}")
                    st.selectbox("Rolle", _roles, key=f"prole::{_r['path']}", label_visibility="collapsed")
                    st.text_input("Hinweis", key=f"pnote::{_r['path']}", label_visibility="collapsed",
                                  placeholder="Hinweis (optional), z. B. 'Logo genau übernehmen'")
                    _b1, _b2, _b3 = st.columns(3)
                    _b1.button("⬆", key=f"pup::{_i}", on_click=ref_move, args=(_i, -1), use_container_width=True)
                    _b2.button("⬇", key=f"pdn::{_i}", on_click=ref_move, args=(_i, 1), use_container_width=True)
                    _b3.button("✕", key=f"prm::{_i}", on_click=ref_remove, args=(_i,), use_container_width=True)
                _role = st.session_state.get(f"prole::{_r['path']}") or _roles[0]
                if h3_mode == "i2v" and not _isv and _pn == 1:
                    _role = "Startbild (erstes Bild)"
                _ak = _ana_key(_r["path"], _role, ai_model)
                st.session_state.setdefault(_ak, core.get_analysis(_r["path"], _role, ai_model))
                st.text_area("Analyse", key=_ak, height=110, on_change=ana_edit,
                             args=(_r["path"], _role, ai_model, _ak),
                             placeholder="Noch nicht analysiert – '🔍 Material analysieren' oder direkt "
                                         "'✨ Prompt erstellen'. Hier änderbar, Änderungen werden verwendet.")
        if _refs:
            st.button("Alle Referenzen entfernen", on_click=ref_clear, key="pclear", use_container_width=True)

        st.markdown("**Optionen**")
        _o1, _o2 = st.columns(2)
        h3_shots = _o1.selectbox("Schnitte", ["Auto", "1", "2", "3", "4", "5"], key="h3_shots",
                                 help="Auto: eine durchgehende Einstellung, außer die Idee verlangt Schnitte.")
        h3_ctx = _o2.number_input("Kontextlänge (Tokens)", 4096, 131072, int(SAVED.get("h3_ctx", 16384)),
                                  step=4096, key="h3_ctx_in",
                                  help="Muss zum geladenen Modell passen (bei LM Studio die dort eingestellte Länge).")
        persist(h3_ctx=int(h3_ctx))
        _o3, _o4 = st.columns(2)
        h3_music = _o3.checkbox("Hintergrundmusik", value=bool(SAVED.get("h3_music", True)), key="h3_music")
        h3_dialog = _o4.checkbox("Gesprochener Text", value=bool(SAVED.get("h3_dialog", False)), key="h3_dialog",
                                 help="Nur wenn die Idee den Text enthält, z. B. Sie sagt: \"Jetzt neu!\"")
        persist(h3_music=h3_music, h3_dialog=h3_dialog)
        h3_imgs = st.checkbox("Bilder beim Schreiben zusätzlich mitsenden", value=bool(SAVED.get("h3_imgs", True)),
                              key="h3_imgs", help="Aus: das Modell schreibt nur aus den Analysen (günstiger bei OpenRouter).")
        persist(h3_imgs=h3_imgs)
        for _e in core.h3_check(h3_mode, _pics, _vds):
            st.warning(_e)

        def _refs_payload():
            out_p, out_v = [], []
            for _n, r in enumerate(_pics + _vds):
                _ro = st.session_state.get(f"prole::{r['path']}") or (
                    list(core.H3_VID_ROLES)[0] if r["kind"] == "video" else list(core.H3_PIC_ROLES)[0])
                if h3_mode == "i2v" and r is (_pics[0] if _pics else None):
                    _ro = "Startbild (erstes Bild)"
                d = {"path": r["path"], "role": _ro, "note": st.session_state.get(f"pnote::{r['path']}", ""),
                     "analysis": st.session_state.get(_ana_key(r["path"], _ro, ai_model), "")}
                (out_v if r["kind"] == "video" else out_p).append(d)
            return out_p, out_v

        _ai = {"backend": ai_backend, "host": ai_host, "key": ai_key, "model": ai_model, "ctx": int(h3_ctx)}
        _blocked = bool(core.h3_check(h3_mode, _pics, _vds))
        _g1, _g2 = st.columns(2)
        h3_ana = _g1.button("🔍 Material analysieren", use_container_width=True, key="h3_ana",
                            disabled=not _refs, help="Lässt jedes gewählte Bild/Video einzeln vom Modell beschreiben. "
                            "Bereits analysierte werden übersprungen.")
        h3_reana = _g2.checkbox("Analysen neu erstellen", value=False, key="h3_reana")
        h3_go = st.button("✨ Prompt erstellen", type="primary", use_container_width=True, key="h3_go",
                          disabled=_blocked or not h3_idea.strip(),
                          help="Analysiert zuerst alles noch nicht Analysierte und schreibt dann den Prompt.")
        if h3_ana or h3_go:
            _P, _V = _refs_payload()
            _bar = st.progress(0.0)
            _prog = lambda f, t: core.set_progress(_bar, f, t)  # noqa: E731
            st.session_state.h3_err = ""
            try:
                if h3_ana or h3_reana:
                    _all = _P + _V
                    for _n, _r in enumerate(_all):
                        _prog(_n / len(_all), f"Analysiere {_n + 1}/{len(_all)}: {Path(_r['path']).name}")
                        if h3_reana or not _r["analysis"].strip():
                            _r["analysis"], _ = core.analyze_reference(_r, _ai, force=h3_reana)
                    _prog(1.0, "Analyse fertig")
                if h3_go:
                    _res = core.build_h3_prompt(h3_mode, h3_idea, _P, _V, _ai, shots=h3_shots, music=h3_music,
                                                dialogue=h3_dialog, send_images=h3_imgs, progress=_prog)
                    _res["file"] = str(core.save_h3_prompt(h3_mode, h3_idea, _res))
                    _res["mode"] = h3_mode
                    st.session_state.h3_result = _res
                    st.session_state.pop("h3_out", None)
                    st.session_state.h3_out_new = _res["prompt"]
            except RuntimeError as e:
                st.session_state.h3_err = str(e)
            # Analysefelder mit den neuen Ergebnissen füllen
            for _r in _P + _V:
                st.session_state.pop(_ana_key(_r["path"], _r["role"], ai_model), None)
            st.rerun()
        if st.session_state.h3_err:
            st.error(st.session_state.h3_err)
        _res = st.session_state.get("h3_result")
        if _res:
            st.markdown("**Ergebnis**")
            if "h3_out_new" in st.session_state:
                st.session_state.h3_out = st.session_state.pop("h3_out_new")
            st.text_area("Prompt", key="h3_out", height=360,
                         help="Kann hier noch bearbeitet werden. Gespeichert ist die Fassung des Modells.")
            for _w in _res["warnings"]:
                st.warning(_w)
            st.download_button("⬇ Prompt als .txt", st.session_state.get("h3_out", _res["prompt"]),
                               file_name=Path(_res["file"]).name, use_container_width=True, key="h3_dl")
            st.caption("Gespeichert: " + rel(_res["file"]) + " (dazu eine Datei mit der Referenz-Reihenfolge)")
            _how = ", ".join(f"{Path(a['path']).name}: {a['how']}" for a in _res.get("analyses", []))
            if _how:
                st.caption("Analysiert: " + _how)
            st.markdown("**In dieser Reihenfolge in DaSiWa laden:**")
            st.markdown("\n".join(f"- `{_l}` {Path(_p).name}" for _l, _p in _res["refs"]))

    # ---- 7 Metadaten -------------------------------------------------------
    with st.expander("7 · Metadaten (Tags auslesen & kategorisieren)", expanded=False):
        st.caption("Liest alle Metadaten der unter '3 · Medien laden' angehakten Ordner (Unterordner je nach "
                   "Schalter dort); ist nichts angehakt, das geladene Material. Quellen: `tags.json`, in die "
                   "Datei eingebettete Stichwörter (XMP / Video-Metadaten), Auflösung, Dauer, Größe.")
        _m1, _m2 = st.columns(2)
        _m1.button("🔍 Metadaten auslesen", type="primary", use_container_width=True, key="meta_read",
                   on_click=meta_read_cb, args=([str(f) for f in selected_folders],))
        _metas = st.session_state.get("meta_list", [])
        _m2.button("🏷 Fehlende Kategorien ergänzen", use_container_width=True, key="meta_fill",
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
                                     use_container_width=True, height=min(260, 40 + 35 * len(_ov[_c])))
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
            st.button(f"🖼 {len(_hits)} Treffer in der Galerie zeigen", use_container_width=True,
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
            st.dataframe(_rows, hide_index=True, use_container_width=True, height=min(320, 40 + 35 * len(_rows)),
                         column_config={"Link": st.column_config.LinkColumn("Link", display_text="öffnen")})
            if _hits:
                _pick = st.selectbox("Alle Metadaten einer Datei", list(range(len(_hits))), key="meta_pick",
                                     format_func=lambda i: _hits[i]["name"])
                st.json(_hits[_pick], expanded=False)
                import csv as _csv
                import io as _io
                _buf = _io.StringIO()
                _w = _csv.DictWriter(_buf, fieldnames=list(_rows[0]), delimiter=";")
                _w.writeheader()
                _w.writerows(_rows)
                _d1, _d2 = st.columns(2)
                _d1.download_button("⬇ Tabelle (.csv)", _buf.getvalue().encode("utf-8-sig"), "metadaten.csv",
                                    use_container_width=True, key="meta_csv")
                _d2.download_button("⬇ Alles (.json)", json.dumps(_hits, ensure_ascii=False, indent=1),
                                    "metadaten.json", use_container_width=True, key="meta_json")

    # ---- 8 Chat über die Person ------------------------------------------
    with st.expander("8 · Chat über die Person", expanded=False):
        st.caption("Das Modell aus Rubrik 5 analysiert die mit '💬 Für Chat' gewählten Bilder einmal (eigene "
                   "Analyse, unabhängig von Rubrik 6) und behält sie für das ganze Gespräch. Danach kannst du dich "
                   "mit ihm über die Person unterhalten und nach seiner Meinung fragen. Das Modell muss Bilder "
                   "verstehen können.")
        _ai8 = {"backend": ai_backend, "host": ai_host, "key": ai_key, "model": ai_model, "ctx": int(h3_ctx)}
        _cm = st.session_state.pop("chat_msg", None)
        if _cm:
            st.info(_cm)
        if not st.session_state.chat_imgs:
            st.caption("Lade Medien unter '3 · Medien laden' (Screenshots: 📸-Ordner anhaken) und klicke in der "
                       "Galerie unter den Bildern auf '💬 Für Chat'. Nur diese Bilder verwendet der Chat.")
        _ci = [p for p in st.session_state.chat_imgs if Path(p).is_file()]
        st.session_state.chat_imgs = _ci
        st.markdown(f"**Bilder im Chat** ({len(_ci)})")
        _ana8 = {}
        for _i, _p in enumerate(_ci, start=1):
            _ak = _chat_ana_key(_p, ai_model)
            st.session_state.setdefault(_ak, core.chat_get_analysis(_p, ai_model))
            _ana8[_p] = st.session_state.get(_ak, "")
        if _ci:
            with st.container(height=300, border=True):
                for _i, _p in enumerate(_ci, start=1):
                    _c1, _c2 = st.columns([1, 3])
                    with _c1:
                        st.image(_p, use_container_width=True)
                        st.button("✕", key=f"chat_rm::{_p}", on_click=chat_remove_cb, args=(_p,),
                                  use_container_width=True, help="Aus dem Chat nehmen")
                    with _c2:
                        _ak = _chat_ana_key(_p, ai_model)
                        st.text_area(f"Bild {_i} · {Path(_p).name}", key=_ak, height=110, on_change=chat_ana_edit,
                                     args=(_p, ai_model, _ak),
                                     placeholder="Noch nicht analysiert – passiert automatisch bei der ersten "
                                                 "Nachricht oder mit '🔍 Bilder analysieren'. Hier änderbar.")
        _n_missing = sum(1 for _p in _ci if not _ana8[_p].strip())
        _e1, _e2 = st.columns(2)
        chat_ana = _e1.button(f"🔍 Bilder analysieren ({_n_missing} offen)", use_container_width=True,
                              key="chat_ana", disabled=not _ci)
        chat_reana = _e2.checkbox("Analysen neu erstellen", value=False, key="chat_reana")
        chat_imgs_send = st.checkbox("Bilder zusätzlich mitsenden", value=bool(SAVED.get("chat_send_imgs", False)),
                                     key="chat_send_imgs",
                                     help="Schickt die Bilder bei jeder Frage mit (genauer, aber langsamer und bei "
                                          "OpenRouter teurer). Aus: das Modell kennt die Bilder nur über die Analysen.")
        persist(chat_send_imgs=chat_imgs_send)

        st.markdown("**Gespräch**")
        _hist = st.session_state.chat_hist
        with st.container(height=420, border=True):
            if not _hist:
                st.caption("Noch keine Nachrichten. Beispiel: 'Beschreib mir die Person.' · 'Wie findest du sie?' · "
                           "'Welches Outfit wirkt am besten?' · 'Was unterscheidet Bild 2 und Bild 5?'")
            for _m in _hist:
                with st.chat_message("user" if _m["role"] == "user" else "assistant"):
                    st.markdown(_m["content"])
        with st.form("chat_form", clear_on_submit=True, border=False):
            _txt = st.text_area("Nachricht", key="chat_in", height=90, label_visibility="collapsed",
                                placeholder="Schreib etwas über die Person …")
            _s1, _s2 = st.columns([3, 2])
            chat_send = _s1.form_submit_button("💬 Senden", type="primary", use_container_width=True,
                                               disabled=not _ci)
            chat_op = _s2.form_submit_button("🤔 Deine Meinung?", use_container_width=True, disabled=not _ci,
                                             help="Fragt den Bot nach seiner ehrlichen Meinung zur Person.")
        if chat_op:
            _txt, chat_send = (_txt.strip() + "\n\n" if _txt.strip() else "") + core.CHAT_OPINION_ASK, True
        if (chat_send and _txt.strip()) or chat_ana:
            _bar8 = st.progress(0.0)
            st.session_state.chat_err = ""
            try:
                _todo = [p for p in _ci if chat_reana or not _ana8[p].strip()]
                for _n, _p in enumerate(_todo):
                    core.set_progress(_bar8, _n / len(_todo), f"Analysiere {_n + 1}/{len(_todo)}: {Path(_p).name}")
                    _ana8[_p], _ = core.chat_analyze(_p, _ai8, force=chat_reana)
                    st.session_state.pop(_chat_ana_key(_p, ai_model), None)
                if chat_send and _txt.strip():
                    core.set_progress(_bar8, 0.95, "Warte auf Antwort …")
                    _hist.append({"role": "user", "content": _txt.strip()})
                    try:
                        _hist.append({"role": "assistant", "content": core.chat_reply(
                            _ci, _ana8, _hist, _ai8, send_images=chat_imgs_send)})
                    except RuntimeError:
                        _hist.pop()  # Frage nicht verlieren: zurück ins Eingabefeld
                        st.session_state.chat_retry = _txt.strip()
                        raise
                    st.session_state.chat_hist = _hist
                    _cid = st.session_state.setdefault("chat_id", core.datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))
                    core.save_chat(_cid, _ci, _ana8, _hist)
            except RuntimeError as e:
                st.session_state.chat_err = str(e)
            st.rerun()
        if st.session_state.get("chat_retry"):
            st.caption("Nicht gesendet: " + st.session_state.pop("chat_retry"))
        if st.session_state.chat_err:
            st.error(st.session_state.chat_err)
        _f1, _f2, _f3 = st.columns(3)
        _f1.button("🆕 Neues Gespräch", on_click=chat_reset_cb, args=(False,), key="chat_new",
                   use_container_width=True, help="Verlauf leeren, Bilder und Analysen bleiben.")
        _f2.button("🧹 Alles leeren", on_click=chat_reset_cb, args=(True,), key="chat_clear",
                   use_container_width=True)
        _f3.download_button("⬇ Gespräch (.txt)", core.chat_transcript(_ci, _ana8, _hist), key="chat_dl",
                            file_name=f"chat_{st.session_state.get('chat_id', 'neu')}.txt",
                            use_container_width=True, disabled=not _hist)
        if st.session_state.get("chat_id"):
            st.caption(f"Gespeichert: {rel(core.CHAT_DIR / ('chat_' + st.session_state.chat_id + '.txt'))}")

# Meldung zum Laden von Material (das Laden selbst passiert im Callback load_cb)
_lm = st.session_state.pop("load_msg", None)
if _lm:
    if _lm["kind"] == "warn":
        with progress_area:
            st.warning(_lm["text"])
    elif _lm["kind"] == "error":
        with progress_area:
            st.error(_lm["text"])
    else:
        _cache: dict = {}
        _marked = sum(1 for p in st.session_state.media_list if core.find_label(p, _cache))
        with progress_area:
            st.success(f"{len(st.session_state.media_list)} Dateien geladen, davon {_marked} von dir markiert.")

# ==========================================================================
# Rechte Spalte
# ==========================================================================
with col_right:
    st.subheader("Galerie")
    pre_posts = st.session_state.get("gb_pre_posts", []) if source == "Gelbooru" else []
    if pre_posts:
        _gen = st.session_state.get("gb_pre_gen", 0)
        checked = st.session_state.setdefault("gb_pre_checked", set())
        _pc1, _pc2, _pc3 = st.columns([2, 1, 1])
        _pc1.caption(f"Preload: {len(pre_posts)} Posts · {len(checked)} angehakt")
        if _pc2.button("Alle", key="gb_chk_all", use_container_width=True):
            checked.update(p["id"] for p in pre_posts)
            for p in pre_posts:
                st.session_state[f"gbchk_{_gen}_{p['id']}"] = True
        if _pc3.button("Keine", key="gb_chk_none", use_container_width=True):
            checked.clear()
            for p in pre_posts:
                st.session_state[f"gbchk_{_gen}_{p['id']}"] = False
        with st.container(height=min(gallery_h, 700), border=True):  # eigener Scrollbereich
            cols = st.columns(GRID_COLS)
            for i, p in enumerate(pre_posts):
                with cols[i % GRID_COLS]:
                    if p.get("thumb") and Path(p["thumb"]).is_file():
                        st.image(p["thumb"], use_container_width=True)
                    else:
                        st.caption(f"ID {p['id']} (keine Vorschau)")
                    _k = f"gbchk_{_gen}_{p['id']}"
                    st.session_state.setdefault(_k, p["id"] in checked)
                    if st.checkbox(f"#{p['id']}", key=_k):
                        checked.add(p["id"])
                    else:
                        checked.discard(p["id"])
        if st.button(f"⬇ Download checked ({len(checked)})", type="primary", use_container_width=True,
                     key="gb_dl_checked"):
            if not checked:
                st.warning("Bitte mindestens einen Post anhaken.")
            else:
                # startet den Download direkt (Ablauf unten), Zielordner/Typ werden dort geprüft
                st.session_state["gb_force_ids"] = [p["id"] for p in pre_posts if p["id"] in checked]
                cd_btn = True
        st.markdown("---")
    if st.session_state.media_list:
        _n_all = len(st.session_state.media_list)
        t1, t2 = st.columns([3, 2])
        t1.button("✅ Mit Unterordnern" if st.session_state.incl_sub else "📂 Auch Unterordner wählen",
                  key="sub_right", on_click=toggle_sub, use_container_width=True,
                  help="Nimmt alle Videos und Bilder aus allen Unterordnern der gewählten Ordner dazu.")
        with st.expander("🔎 Filter & Sortierung", expanded=False):
            fa, fb, fc = st.columns(3)
            f_marked = fa.selectbox("Markierung", ["Alle", "Markiert", "Unmarkiert"], key="flt_marked")
            f_kind = fb.selectbox("Typ", ["Alle", "Videos", "Bilder"], key="flt_kind")
            f_sort = fc.selectbox("Sortierung", core.FILTER_SORTS, key="flt_sort")
            f_props = st.multiselect("Eigenschaften (alle müssen zutreffen)", list(core.FILTER_PROPS),
                                     key="flt_props", placeholder="Eigenschaft wählen …")
            st.caption("Filter und Sortierung betreffen nur die Anzeige.")
        st.session_state.media_shown = core.filter_media(
            st.session_state.media_list, f_marked, f_kind, f_props, f_sort)
        if st.session_state.get("view") != "media":
            t2.button("↩ Medienliste", on_click=show_media_view, use_container_width=True)
        else:
            t2.caption(f"{len(st.session_state.media_shown)} von {_n_all} angezeigt")
    gallery_area = st.container(height=gallery_h, border=True)  # eigener Scrollbereich

# ==========================================================================
# Ablauf
# ==========================================================================
_redo = st.session_state.pop("redo_job", None)  # Klick auf 'Nur Neues nachladen' (einmalig)
if _redo:
    if _redo.get("source") == "tiktok":
        start = True
    else:
        cd_btn = True

if stop:
    with progress_area:
        st.warning("Gestoppt. Bereits geladene Videos bleiben erhalten, "
                   "beim nächsten Start geht es dort weiter.")
    with gallery_area:
        st.caption("Gestoppt.")

elif cd_btn:
    jobs, bad = [], []  # (URL, Quelle, Ordnername)
    _tgt, _wv, _wi = dl_target, want_videos, want_images
    _is_gb = source == "Gelbooru"
    # Auswahl aus dem Preload gilt nur für genau diesen Lauf (auch wenn er gleich an einer Prüfung scheitert)
    _force = None if _redo else st.session_state.pop("gb_force_ids", None)
    if _redo:
        jobs = [(_redo["url"], _redo["source"], _redo["label"])]
        _tgt, _wv, _wi = Path(_redo["target"]), bool(_redo.get("videos", True)), bool(_redo.get("images", False))
        _is_gb = _redo["source"] == "gelbooru"
    elif source == "Gelbooru":
        r = (st.session_state.get("gb_pre_job") if _force
             else core.build_gelbooru(gb_tags, want_videos, want_images))
        if r:
            jobs.append((r[0], "gelbooru", r[1]))
    else:
        for line in cd_urls.splitlines():
            if line.strip():
                r = core.parse_album_url(line)
                if r:
                    jobs.append((r[0], r[2], r[1]))
                else:
                    bad.append(line.strip())
    _had_jobs = bool(jobs)
    if not (_wv or _wi):
        jobs = []
        with progress_area:
            st.warning("Bitte mindestens 🎬 Videos oder 🖼 Bilder auswählen.")
    elif _tgt is None and jobs:
        jobs = []
        with progress_area:
            st.warning("Bitte unter '1 · Download' einen Zielordner anhaken, in den geladen werden soll.")
    with progress_area:
        if bad:
            st.warning("Kein gültiger Album-Link (erwartet: https://cyberdrop.xx/a/… oder "
                       "https://turbo.xx/a/… oder https://bunkr.xx/a/…): " + ", ".join(bad))
        if not _had_jobs and not bad and (_wv or _wi):
            st.warning("Bitte mindestens einen Suchbegriff eingeben." if source == "Gelbooru"
                       else "Bitte mindestens einen Album-Link eingeben.")
    if jobs:
        gallery = Gallery(gallery_area, GRID_COLS)
        extra = ({"user-id": (gb_user or SAVED.get("gb_user", "")).strip(),
                  "api-key": (gb_key or SAVED.get("gb_key", "")).strip()} if _is_gb else {})
        for url, src, key in jobs:
            with progress_area:
                st.markdown(f"**{src} · {key}**")
                bar, status, note = st.progress(0.0), st.empty(), st.empty()
            try:
                only = _force if src == "gelbooru" else None
                if only:  # erledigte Auswahl abhaken; die Vorschau bleibt für weitere Downloads stehen
                    st.session_state["gb_pre_checked"] = set()
                    st.session_state["gb_pre_gen"] = st.session_state.get("gb_pre_gen", 0) + 1
                done, folder, state = core.download_gallerydl(
                    url, src, key, out_root, _wv, _wi, sleep, int(limit), extra,
                    bar, status, note, gallery, target_dir=_tgt, only_ids=only)
                core.history_add({"source": src, "label": key, "url": url, "target": str(folder),
                                  "new": done, "skipped": state["skipped"], "ok": True,
                                  "videos": _wv, "images": _wi})
                core.set_progress(bar, 1.0, f"{done} Dateien geladen")
                adopt_gallery()
                msg = (f"Fertig: {done} neue Dateien, {state['skipped']} schon vorhanden. "
                       f"Ordner: {rel(folder)}")
                if state.get("excluded"):
                    msg += f" {state['excluded']} wegen ausgeschlossener Tags übersprungen."
                if state.get("wrongtype"):
                    msg += f" {state['wrongtype']} übersprungen (Typ nicht gewählt: Videos/Bilder)."
                if state.get("nofile") and only:
                    msg += f" {state['nofile']} ohne ladbare Originaldatei."
                status.success(msg)
                if state.get("lowres"):
                    note.warning("Achtung: Bei diesen Bildern passt die Auflösung nicht zur Angabe der "
                                 "Seite: " + ", ".join(state["lowres"][:10]))
            except Exception as e:  # noqa: BLE001
                core.history_add({"source": src, "label": key, "url": url, "target": str(_tgt or ""),
                                  "new": 0, "skipped": 0, "ok": False, "error": str(e)[:200],
                                  "videos": _wv, "images": _wi})
                status.error(f"Fehler bei {src} · {key}: {e}")

elif shots_go:
    _vids = list(shot_videos)
    with progress_area:
        st.markdown(f"**📸 Screenshots · {len(_vids)} Videos × {int(shots_n)}**")
        bar, status = st.progress(0.0), st.empty()
    _made, _done, _errs = 0, 0, []
    for _i, _v in enumerate(_vids):
        core.set_progress(bar, _i / len(_vids), f"{_i + 1}/{len(_vids)}: {Path(_v).name}")
        try:
            _made += len(core.extract_screenshots(_v, int(shots_n), overwrite=bool(shots_over)))
            _done += 1
        except RuntimeError as e:
            _errs.append(f"{Path(_v).name}: {e}")
            if "ffmpeg nicht gefunden" in str(e):
                break
    core.set_progress(bar, 1.0, f"{_done} von {len(_vids)} Videos fertig")
    _dirs = sorted({rel(core.shots_folder(p)) for p in _vids})
    with progress_area:
        if _done:
            status.success(f"Fertig: {_done} Videos, {_made} Screenshots. Ordner: " + ", ".join(_dirs[:4])
                           + (" …" if len(_dirs) > 4 else ""))
        else:
            status.error("Es wurden keine Screenshots erzeugt.")
        if _errs:
            st.warning("Nicht verarbeitet:\n\n" + "\n".join(f"- {x}" for x in _errs[:10]))
    if st.session_state.media_list:
        render_media(gallery_area)

elif start:
    names = ([core.clean_username(_redo["url"])] if _redo else
             [core.clean_username(n) for n in raw_names.splitlines() if n.strip()])
    if not names:
        with progress_area:
            st.warning("Bitte mindestens einen Account eingeben.")
    gallery = Gallery(gallery_area, GRID_COLS) if names else None
    for name in names:
        with progress_area:
            st.markdown(f"**@{name}**")
            bar, status, note = st.progress(0.0), st.empty(), st.empty()
        try:
            total, done, folder, state = core.download_account(
                name, out_root, ck, int(limit), sleep, bar, status, note, gallery
            )
            core.set_progress(bar, 1.0, f"{done} von {total} Videos geladen")
            adopt_gallery()
            core.history_add({"source": "tiktok", "label": f"@{name}", "url": name, "target": str(folder),
                              "new": done, "skipped": max(0, total - done), "ok": True,
                              "videos": True, "images": False})
            msg = f"Fertig: {done} neue Videos (von {total} gefunden). Ordner: {rel(folder)}"
            status.success(msg)
        except Exception as e:  # noqa: BLE001
            core.history_add({"source": "tiktok", "label": f"@{name}", "url": name,
                              "target": str(core.resolve_path(out_root) / name), "new": 0, "skipped": 0,
                              "ok": False, "error": str(e)[:200], "videos": True, "images": False})
            status.error(f"Fehler bei @{name}: {e}")
elif st.session_state.get("view") == "media" and st.session_state.media_list:
    render_media(gallery_area)
elif st.session_state.get("gallery_items"):
    _replay = Gallery(gallery_area, GRID_COLS, record=False)
    for _p in st.session_state["gallery_items"]:
        _replay.add(_p)
else:
    with gallery_area:
        st.caption("Hier erscheint jedes Video, sobald es heruntergeladen wurde. Oder lade vorhandene "
                   "Medien über '3 · Medien laden' und markiere sie mit 👍 👎 ⭐.")

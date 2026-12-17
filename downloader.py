"""
TikTok Downloader – Oberfläche (Streamlit)
==========================================
Die gesamte Logik steckt in tt_core.py (liegt im selben Ordner).

Aufbau:
  Links (Reiter):  ⬇ Download   – Quelle, Zielordner, TikTok-Cookies, Gelbooru-Preload, Download-Verlauf
                   🗂 Medien     – Medien laden, Screenshots aus Videos, Metadaten
  Rechts:          🖼 Galerie    – Videos und Bilder auf Seiten zu je 50, mit eigenen Markierungen (👍 👎 ⭐)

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
if getattr(core, "CORE_API", 0) < 23:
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
# Beim Wechsel der Galerie-Seite den Scrollbereich wieder nach oben setzen (Marker mit data-page).
PAGE_TOP_JS = """
(function () {
  if (window.__ttPageInit) return;
  window.__ttPageInit = true;
  var last = null;
  setInterval(function () {
    var m = document.querySelector('.tt-page-marker');
    if (!m) return;
    var p = m.getAttribute('data-page');
    if (last !== null && p !== last) {
      var el = m.parentElement;
      while (el && el !== document.body) {
        var cs = getComputedStyle(el);
        if ((cs.overflowY === 'auto' || cs.overflowY === 'scroll') && el.scrollHeight > el.clientHeight) {
          el.scrollTop = 0; break;
        }
        el = el.parentElement;
      }
    }
    last = p;
  }, 400);
})();
"""
_INJECT_HTML = (
    "<script>(function(){try{var d=window.parent.document;"
    "if(d.getElementById('lazy-video-js'))return;"
    "var s=d.createElement('script');s.id='lazy-video-js';"
    "s.textContent=" + json.dumps(LAZY_VIDEO_JS + HOVER_ZOOM_JS + PAGE_TOP_JS) + ";d.head.appendChild(s);}catch(e){}})();</script>"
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
    /* Dicke, gut greifbare Scrollleisten (Galerie, Listen). Chrome/Edge ignorieren die ::-webkit-Regeln,
       sobald scrollbar-width/-color gesetzt ist (macht Streamlit teils) -> dort zuruecksetzen. */
    * { scrollbar-width:auto !important; scrollbar-color:auto !important; }
    ::-webkit-scrollbar { width:18px; height:18px; }
    ::-webkit-scrollbar-thumb { background-color:rgba(124,92,255,.55); border-radius:999px; min-height:56px;
        border:3px solid transparent; background-clip:padding-box; }
    ::-webkit-scrollbar-thumb:hover { background-color:rgba(124,92,255,.9); }
    ::-webkit-scrollbar-track { background:rgba(255,255,255,.05); border-radius:999px; }
    @supports (-moz-appearance:none) {   /* nur Firefox: kennt keine ::-webkit-Regeln */
        * { scrollbar-width:auto !important; scrollbar-color:rgba(124,92,255,.7) rgba(255,255,255,.06) !important; }
    }
    .tt-pageinfo { text-align:center; font-size:.85rem; opacity:.8; padding-top:.45rem; }
    div[data-testid="stTabs"] button[role="tab"] p { font-weight:650; font-size:.95rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

if st.get_option("theme.base") == "dark":
    st.markdown("<style>\n"+DARK_EXTRA+"</style>", unsafe_allow_html=True)

if ensure_theme():
    st.info("🌙 Dunkles Design wurde eingetragen – bitte das Programm einmal neu starten, dann ist es aktiv.")



PAGE_SIZE = 50  # Medien pro Galerie-Seite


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


def _reset_later(key: str):
    """Einmal-Schalter (z. B. 'Vorhandene Screenshots neu erzeugen') beim nächsten Neuaufbau wieder ausschalten, damit er nicht
    unbemerkt für alle weiteren Aktionen aktiv bleibt."""
    st.session_state[f"_reset::{key}"] = True


def _apply_reset(key: str):
    """Vor dem Anlegen des Schalters aufrufen."""
    if st.session_state.pop(f"_reset::{key}", False):
        st.session_state[key] = False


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
        _toast("Markierung konnte nicht gespeichert werden (Ordner schreibgeschützt?).", "⚠️")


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
    """Raster aus Videos/Bildern. record=True: neue Galerie eines Downloads (Einträge werden gemerkt).
    marks=True: Knöpfe 👍 👎 ⭐ und Auswahl für Screenshots. show_max: höchstens so viele
    anzeigen (beim Download), der Rest wird nur gezählt und erscheint danach auf den Seiten."""

    def __init__(self, container, cols: int, record: bool = True, marks: bool = False, show_max: int | None = None):
        self.container, self.grid, self.record, self.marks = container, cols, record, marks
        self.count, self.cols, self._cache = 0, None, {}
        self.show_max, self.hidden, self.more = show_max, 0, None
        if record:  # neue Galerie: Liste der Einträge zurücksetzen
            st.session_state["gallery_items"] = []
            st.session_state["view"] = "gallery"

    def add(self, path: str):
        if self.record:
            st.session_state["gallery_items"].append(path)
        if self.show_max is not None and self.count >= self.show_max:
            self.hidden += 1
            if self.more is None:
                self.more = self.container.empty()
            self.more.info(f"… und {self.hidden} weitere. Nach dem Download erscheinen alle in der Galerie "
                           f"auf Seiten zu je {PAGE_SIZE}.")
            return
        if self.count % self.grid == 0:
            self.cols = self.container.columns(self.grid)
        col = self.cols[self.count % self.grid]
        uid = f"gal{self.count}"
        with col:
            if Path(path).suffix.lower() in core.IMAGE_EXTS:
                st.image(path, width="stretch")
            else:
                show_video(path, f"{uid}::video")
            if self.marks:  # während eines Downloads keine Knöpfe (ein Klick würde ihn abbrechen)
                self._manual_buttons(core.find_label(path, self._cache) or {}, path)
                if core.media_kind(path) == "video":
                    _k = f"shotsel::{path}"
                    st.session_state[_k] = path in st.session_state.shot_sel
                    st.checkbox("📸 Screenshots", key=_k, on_change=toggle_shot_sel, args=(path,),
                                help="Video für '🗂 Medien → Screenshots aus Videos' auswählen.")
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
                       on_click=manual_cb, args=(path, act), help=tip, width="stretch")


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
    g = Gallery(container, GRID_COLS, record=False, marks=marks)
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


def load_media(folders, only_marked: bool):
    st.session_state.media_src = [str(f) for f in folders]
    st.session_state.media_marked_only = only_marked
    refresh_media()


def meta_read_cb(folders: list):
    """Metadaten: alle Dateien der angehakten Ordner (sonst das geladene Material) auslesen."""
    if folders:
        files = [str(p) for p in core.collect_media([Path(f) for f in folders], st.session_state.incl_sub, False)]
    else:
        files = list(st.session_state.media_list)
    if not files:
        st.session_state.meta_msg = ("warn", "Bitte unter 'Medien laden' Ordner anhaken oder Material laden.")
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


def adopt_gallery():
    """Frisch heruntergeladenes Material gilt danach als geladenes Material."""
    items = list(st.session_state.get("gallery_items", []))
    if items:
        st.session_state.media_list = items
        st.session_state.shot_sel = []
        st.session_state.media_src = []
        st.session_state.view = "media"
    elif st.session_state.media_list:  # nichts Neues geladen: wieder das bisherige Material zeigen
        st.session_state.view = "media"


def toggle_sub():
    st.session_state.incl_sub = not st.session_state.incl_sub
    refresh_media()


def show_media_view():
    st.session_state.view = "media"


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
    f"<span class='tt-ver'>Version {core.VERSION}</span></div>"
    "<div class='tt-flow'><span>⬇ Download</span><span>🗂 Medien laden</span>"
    "<span>👍 👎 ⭐ markieren</span><span>📸 Screenshots</span></div>",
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
persist(col_pct=col_pct, gallery_h=gallery_h)
_right = 100 - col_pct
GRID_COLS = 4 if _right >= 60 else 3 if _right >= 45 else 2

col_left, col_right = st.columns([col_pct, _right], gap="large")

# Standardwerte, falls ein Bereich gerade nicht angezeigt wird (z. B. 'Nur Neues nachladen' für eine andere Quelle)
raw_names = cd_urls = gb_tags = ""
gb_user, gb_key = SAVED.get("gb_user", ""), SAVED.get("gb_key", "")
ck = {"mode": SAVED.get("cookie_mode", "none"), "browser": SAVED.get("cookie_browser", "brave"),
      "profile": SAVED.get("cookie_profile", ""), "file": SAVED.get("cookie_file", "cookies.txt")}
limit_tt = int(SAVED.get("limit_tt", 0))
limit_other = int(SAVED.get("limit_other", 50))

# ==========================================================================
# Linke Spalte
# ==========================================================================
with col_left:
    stop = st.button("⏹ Stop", width="stretch",
                     help="Bricht den laufenden Download ab.")
    progress_area = st.container()
    tab_dl, tab_media = _tabs(["⬇ Download", "🗂 Medien"], key="left_tab")

    # ======================================================================
    # Reiter: Download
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
            _g1, _g2 = st.columns(2)
            gb_user = _g1.text_input("Gelbooru User-ID (optional)", value=SAVED.get("gb_user", ""))
            gb_key = _g2.text_input("Gelbooru API-Key (optional)", value=SAVED.get("gb_key", ""),
                                    type="password",
                                    help="Nicht nötig: ohne Konto und ohne Key lädt das Tool über die normalen "
                                         "Webseiten. Nur ausfüllen, wenn du die API nutzen willst. "
                                         "Wird in settings.json gespeichert.")
            persist(gb_tags=gb_tags.strip(), gb_user=gb_user.strip(), gb_key=gb_key.strip())

        out_root = st.text_input(
            "Hauptordner für Downloads (relativ zu downloader.py)", value=SAVED.get("out_root", "downloads"),
            help="TikTok legt darin je Account einen Ordner an. Bei den anderen Quellen wählst du darunter den "
                 "genauen Zielordner. 'Medien laden' zeigt die Ordner dieses Hauptordners.")
        persist(out_root=out_root.strip())

        if source == "TikTok":
            limit_tt = st.number_input("Max. Videos pro Account (0 = alle)", 0, value=limit_tt, step=10)
            persist(limit_tt=int(limit_tt))
            limit = limit_tt
            want_videos, want_images = True, False
        else:
            limit_other = st.number_input("Max. Dateien pro Link/Suche (0 = alle)", 0, value=limit_other, step=10,
                                          help="Zählt neue und schon vorhandene Dateien.")
            persist(limit_other=int(limit_other))
            limit = limit_other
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
                st.button("Ordner anlegen", on_click=create_dl_root, args=(str(_root),), key="dl_make_root")
            else:
                st.session_state.setdefault("dl_target", SAVED.get("dl_target", ""))
                _tree = folder_tree(_root)
                if not any(str(f) == st.session_state.dl_target for f, _ in _tree):
                    st.session_state.dl_target = ""  # gewählter Ordner existiert nicht mehr
                with st.container(height=200, border=True):
                    for _f, _d in _tree:
                        _k = f"dlt::{_f}"
                        st.session_state[_k] = (str(_f) == st.session_state.dl_target)
                        _tree_checkbox(f"📁 {_f.name if _d else _f.name + ' (Hauptordner)'}", _k, _d,
                                       on_change=pick_dl_target, args=(str(_f),))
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
                           args=(str(dl_target or _root),), key="dl_make_folder", width="stretch",
                           help="Legt einen neuen Ordner unter dem angehakten Ordner an und wählt ihn aus.")
                if st.session_state.get("dl_new_err"):
                    st.warning(st.session_state.pop("dl_new_err"))

        sleep = st.slider("Pause zwischen Downloads (Sek.)", 0, 10, int(SAVED.get("sleep", 2)),
                          help="TikTok, Cyberdrop/Turbo/Bunkr: Pause nach jeder Datei. Gelbooru: Pause nur "
                               "zwischen den Trefferseiten, die Dateien selbst laden parallel; zusätzlich "
                               f"automatisch {core.GB_PAUSE_SECS} s Pause nach je {core.GB_PAUSE_EVERY} "
                               "Downloads.")
        persist(sleep=sleep)
        if source == "Gelbooru":
            st.caption(f"⏸ Gelbooru pausiert automatisch {core.GB_PAUSE_SECS} Sekunden nach je "
                       f"{core.GB_PAUSE_EVERY} geladenen Dateien.")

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
                           "'⬇ Download checked' klicken.")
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

        go = st.button("⬇ Download starten", type="primary", width="stretch")
        start = go and source == "TikTok"
        cd_btn = go and source != "TikTok"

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
                                   format_func=lambda i: f"{_rows[i]['Zeit']} · {_rows[i]['Quelle']} · "
                                                         f"{_rows[i]['Link / Account']}")
                _h1, _h2 = st.columns([3, 2])
                _h1.button("↻ Nur Neues nachladen", on_click=redo_cb, args=(_hi,), width="stretch",
                           key="hist_redo", help="Startet den Download erneut (gespeichertes Ziel und Typ, aktuelle "
                           "Pause und Max.-Anzahl der jeweiligen Quelle). Vorhandene Dateien werden übersprungen.")
                _h2.button("🧹 Verlauf leeren", on_click=core.history_clear, width="stretch",
                           key="hist_clear")

    # ======================================================================
    # Reiter: Medien
    # ======================================================================
    selected_folders: list[Path] = []
    tree: list[tuple[Path, int]] = []
    shots_go = False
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
                        n = len(core.list_media(folder, False))
                        name = folder.name if depth else f"{folder.name} (Hauptordner)"
                        _icon = ("🖼" if folder.name == core.PICS_DIRNAME else
                                 "📸" if core.is_shots_dir(folder.name) else "📁")
                        if _tree_checkbox(f"{_icon} {name} · {n} Dateien", keys[folder], depth):
                            selected_folders.append(folder)
                st.caption(f"{len(selected_folders)} Ordner gewählt. Danach rechts in der Galerie mit 👍 👎 ⭐ "
                           "markieren.")
            incl = st.session_state.incl_sub
            st.button(("✅ Unterordner einbezogen (klicken zum Ausschalten)" if incl
                       else "📂 Auch Unterordner einbeziehen"),
                      key="sub_left", on_click=toggle_sub, width="stretch",
                      help="Aus: nur Dateien direkt in den angehakten Ordnern ('pics' nur, wenn der Ordner "
                           "selbst angehakt ist). An: alle Videos und Bilder in allen Unterordnern. Gilt sofort "
                           "für das geladene Material.")
            _l1, _l2 = st.columns(2)
            _l1.button("🗂 Gewählte Ordner laden", type="primary", width="stretch",
                       on_click=load_cb, args=([str(f) for f in selected_folders], False))
            _l2.button(
                "⭐ Nur Markiertes laden", width="stretch",
                on_click=load_cb, args=([str(f) for f in selected_folders] or [str(f) for f, _ in tree], True),
                help="Lädt nur Videos und Bilder, die du mit 👍 👎 oder ⭐ markiert hast. Ist kein Ordner "
                     "gewählt, werden alle Ordner unterhalb des Hauptordners durchsucht.")

        # ---- Screenshots ----
        with st.expander("📸 Screenshots aus Videos", expanded=False):
            shots_n = st.number_input(
                "Anzahl Screenshots pro Video", 1, 200, int(SAVED.get("shots_n", 10)), step=1, key="shots_n_in",
                help="Gleichmäßig über das Video verteilt. Beispiel: 10 Bilder bei 20 Sekunden = alle 2 Sekunden "
                     "eines (jeweils in der Mitte ihres Abschnitts, also nie das allererste/letzte Bild).")
            persist(shots_n=int(shots_n))
            _apply_reset("shots_over")
            shots_over = st.checkbox("Vorhandene Screenshots neu erzeugen", key="shots_over",
                                     help="Gilt nur für den nächsten Lauf (wird danach wieder ausgeschaltet). Aus: "
                                          "Videos, die schon genau diese Anzahl Screenshots haben, werden "
                                          "übersprungen.")
            _ml = set(st.session_state.media_list)
            shot_videos = [p for p in st.session_state.shot_sel if p in _ml]
            if not st.session_state.media_list:
                st.caption("Lade zuerst Medien (oben). Danach setzt du in der Galerie unter jedem Video den Haken "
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
                            _v1.caption(f"🎬 {rel(_v)}")
                            _v2.button("✕", key=f"shot_rm::{_v}", on_click=shot_remove_cb, args=(_v,),
                                       width="stretch", help="Haken entfernen")
                    _outs = sorted({rel(core.shots_folder(p)) for p in shot_videos})
                    st.caption("Ablage: " + " · ".join(_outs[:4]) + (f" · … (+{len(_outs) - 4})"
                                                                     if len(_outs) > 4 else ""))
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
            if not core.find_ffmpeg():
                st.warning("ffmpeg wurde nicht gefunden. Das Paket 'imageio-ffmpeg' wird beim Start aus "
                           "requirements.txt installiert (Programm neu starten) oder ffmpeg im PATH einrichten.")
            shots_go = st.button(f"📸 Screenshots für {len(shot_videos)} markierte Videos extrahieren",
                                 type="primary", width="stretch",
                                 key="shots_go", disabled=not shot_videos)

        # ---- Metadaten ----
        with st.expander("🏷 Metadaten (Tags auslesen & kategorisieren)", expanded=False):
            st.caption("Liest alle Metadaten der oben unter 'Medien laden' angehakten Ordner (Unterordner je nach "
                       "Schalter dort); ist nichts angehakt, das geladene Material. Quellen: `tags.json`, in die "
                       "Datei eingebettete Stichwörter (XMP / Video-Metadaten), Auflösung, Dauer, Größe.")
            _m1, _m2 = st.columns(2)
            _m1.button("🔍 Metadaten auslesen", type="primary", width="stretch", key="meta_read",
                       on_click=meta_read_cb, args=([str(f) for f in selected_folders],))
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
                    import csv as _csv
                    import io as _io
                    _buf = _io.StringIO()
                    _w = _csv.DictWriter(_buf, fieldnames=list(_rows[0]), delimiter=";")
                    _w.writeheader()
                    _w.writerows(_rows)
                    _d1, _d2 = st.columns(2)
                    _d1.download_button("⬇ Tabelle (.csv)", _buf.getvalue().encode("utf-8-sig"), "metadaten.csv",
                                        width="stretch", key="meta_csv")
                    _d2.download_button("⬇ Alles (.json)", json.dumps(_hits, ensure_ascii=False, indent=1),
                                        "metadaten.json", width="stretch", key="meta_json")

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
            st.success(f"{len(st.session_state.media_list)} Dateien geladen ({_np} Seiten), davon {_marked} von dir "
                       "markiert.")

for _kind, _msg in st.session_state.pop("shots_report", []) or []:
    with progress_area:
        getattr(st, _kind)(_msg)

# 'Nur Neues nachladen' (einmalig) – schon hier, damit die Galerie weiß, dass gleich ein Download läuft
_redo = st.session_state.pop("redo_job", None)
if _redo:
    if _redo.get("source") == "tiktok":
        start = True
    else:
        cd_btn = True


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
            if st.button(f"⬇ Download checked ({len(checked)})", type="primary", width="stretch",
                         key="gb_dl_checked"):
                if not checked:
                    st.warning("Bitte mindestens einen Post anhaken.")
                else:
                    # startet den Download direkt (Ablauf unten), Zielordner/Typ werden dort geprüft
                    st.session_state["gb_force_ids"] = [p["id"] for p in pre_posts if p["id"] in checked]
                    cd_btn = True
            st.divider()

        _busy = bool(cd_btn or start)
        f_marked, f_kind, f_props, f_sort = "Alle", "Alle", [], "Name"
        if st.session_state.media_list:
            _n_all = len(st.session_state.media_list)
            t1, t2 = st.columns([1, 1], vertical_alignment="center")
            with t1.popover("🔎 Filter & Sortierung", width="stretch"):
                f_marked = st.selectbox("Markierung", ["Alle", "Markiert", "Unmarkiert"], key="flt_marked")
                f_kind = st.selectbox("Typ", ["Alle", "Videos", "Bilder"], key="flt_kind")
                f_sort = st.selectbox("Sortierung", core.FILTER_SORTS, key="flt_sort")
                f_props = st.multiselect("Eigenschaften (alle müssen zutreffen)", list(core.FILTER_PROPS),
                                         key="flt_props", placeholder="Eigenschaft wählen …")
                st.caption("Filter und Sortierung betreffen nur die Anzeige.")
            st.session_state.media_shown = core.filter_media(
                st.session_state.media_list, f_marked, f_kind, f_props, f_sort)
            if st.session_state.get("view") != "media" and not _busy:
                t2.button("↩ Zur Medienliste", on_click=show_media_view, width="stretch")
            else:
                _act = sum(1 for x in (f_marked != "Alle", f_kind != "Alle", bool(f_props)) if x)
                t2.caption(f"{len(st.session_state.media_shown)} von {_n_all} angezeigt"
                           + (f" · {_act} Filter aktiv" if _act else ""))
        else:
            st.session_state.media_shown = None
        nav_top = st.container()                                # Blättern (wird unten gefüllt)
        gallery_area = st.container(height=gallery_h, border=True)  # eigener Scrollbereich


def show_media():
    """Geladenes Material (gefiltert) seitenweise mit Markierknöpfen."""
    sig = ("media", hash(tuple(st.session_state.media_list)), f_marked, f_kind, tuple(f_props), f_sort)
    show_page(nav_top, gallery_area, st.session_state.media_shown or [], sig, marks=True,
              empty_msg="Kein Medium passt zu den Filtern. Filter lockern unter '🔎 Filter & Sortierung'.")


def show_idle():
    """Was die Galerie zeigt, wenn gerade nichts läuft."""
    if st.session_state.get("view") == "media" and st.session_state.media_list:
        show_media()
    elif st.session_state.get("gallery_items"):  # abgebrochener Download: zuletzt geladene Dateien
        _items = list(st.session_state["gallery_items"])
        show_page(nav_top, gallery_area, _items, ("dl", hash(tuple(_items))), marks=False, empty_msg="")
    elif st.session_state.media_list:
        show_media()
    else:
        with gallery_area:
            st.caption("Hier erscheint jedes Video, sobald es heruntergeladen wurde. Oder lade vorhandene "
                       "Medien über '🗂 Medien → Medien laden' und markiere sie mit 👍 👎 ⭐.")


# ==========================================================================
# Ablauf
# ==========================================================================
def run_album_downloads() -> bool:
    """Cyberdrop/Turbo/Bunkr/Gelbooru. Rückgabe: True, wenn ein Download lief (Galerie zeigt ihn)."""
    jobs, bad = [], []  # (URL, Quelle, Ordnername)
    _tgt, _wv, _wi, _lim = dl_target, want_videos, want_images, limit
    _is_gb = source == "Gelbooru"
    # Auswahl aus dem Preload gilt nur für genau diesen Lauf (auch wenn er gleich an einer Prüfung scheitert)
    _force = None if _redo else st.session_state.pop("gb_force_ids", None)
    if _redo:
        jobs = [(_redo["url"], _redo["source"], _redo["label"])]
        _tgt, _wv, _wi = Path(_redo["target"]), bool(_redo.get("videos", True)), bool(_redo.get("images", False))
        _is_gb = _redo["source"] == "gelbooru"
        _lim = limit_other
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
    with progress_area:
        if not (_wv or _wi):
            jobs = []
            st.warning("Bitte mindestens 🎬 Videos oder 🖼 Bilder auswählen.")
        elif _tgt is None and jobs:
            jobs = []
            st.warning("Bitte im Reiter '⬇ Download' einen Zielordner anhaken, in den geladen werden soll.")
        if bad:
            st.warning("Kein gültiger Album-Link (erwartet: https://cyberdrop.xx/a/… oder "
                       "https://turbo.xx/a/… oder https://bunkr.xx/a/…): " + ", ".join(bad))
        if not _had_jobs and not bad and (_wv or _wi):
            st.warning("Bitte mindestens einen Suchbegriff eingeben." if source == "Gelbooru"
                       else "Bitte mindestens einen Album-Link eingeben.")
    if not jobs:
        return False
    gallery = Gallery(gallery_area, GRID_COLS, show_max=PAGE_SIZE)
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
                url, src, key, out_root, _wv, _wi, sleep, int(_lim), extra,
                bar, status, note, gallery, target_dir=_tgt, only_ids=only)
            core.history_add({"source": src, "label": key, "url": url, "target": str(folder),
                              "new": done, "skipped": state["skipped"], "ok": True,
                              "videos": _wv, "images": _wi})
            core.set_progress(bar, 1.0, f"{done} Dateien geladen")
            adopt_gallery()
            msg = f"Fertig: {done} neue Dateien, {state['skipped']} schon vorhanden. Ordner: {rel(folder)}."
            if state.get("excluded"):
                msg += f" {state['excluded']} wegen ausgeschlossener Tags übersprungen."
            if state.get("wrongtype"):
                msg += f" {state['wrongtype']} übersprungen (Typ nicht gewählt: Videos/Bilder)."
            if state.get("nofile"):
                msg += f" {state['nofile']} ohne ladbare Originaldatei."
            if state.get("errors"):
                msg += f" {state['errors']} Fehler beim Laden (Netzwerk?)."
            if state.get("pauses"):
                msg += f" {state['pauses']}× automatisch {core.GB_PAUSE_SECS} s pausiert."
            status.success(msg)
            if state.get("lowres"):
                note.warning("Achtung: Bei diesen Bildern passt die Auflösung nicht zur Angabe der "
                             "Seite: " + ", ".join(state["lowres"][:10]))
        except Exception as e:  # noqa: BLE001
            core.history_add({"source": src, "label": key, "url": url, "target": str(_tgt or ""),
                              "new": 0, "skipped": 0, "ok": False, "error": str(e)[:200],
                              "videos": _wv, "images": _wi})
            status.error(f"Fehler bei {src} · {key}: {e}")
            adopt_gallery()  # bis dahin geladene Dateien trotzdem übernehmen
    return True


def run_tiktok() -> bool:
    names = ([core.clean_username(_redo["url"])] if _redo else
             [core.clean_username(n) for n in raw_names.splitlines() if n.strip()])
    if not names:
        with progress_area:
            st.warning("Bitte mindestens einen Account eingeben.")
        return False
    _lim = limit_tt
    gallery = Gallery(gallery_area, GRID_COLS, show_max=PAGE_SIZE)
    for name in names:
        with progress_area:
            st.markdown(f"**@{name}**")
            bar, status, note = st.progress(0.0), st.empty(), st.empty()
        try:
            total, done, folder, state = core.download_account(
                name, out_root, ck, int(_lim), sleep, bar, status, note, gallery
            )
            core.set_progress(bar, 1.0, f"{done} von {total} Videos geladen")
            adopt_gallery()
            core.history_add({"source": "tiktok", "label": f"@{name}", "url": name, "target": str(folder),
                              "new": done, "skipped": max(0, total - done), "ok": True,
                              "videos": True, "images": False})
            status.success(f"Fertig: {done} neue Videos (von {total} gefunden). Ordner: {rel(folder)}")
        except Exception as e:  # noqa: BLE001
            core.history_add({"source": "tiktok", "label": f"@{name}", "url": name,
                              "target": str(core.resolve_path(out_root) / name), "new": 0, "skipped": 0,
                              "ok": False, "error": str(e)[:200], "videos": True, "images": False})
            status.error(f"Fehler bei @{name}: {e}")
            adopt_gallery()
    return True


def run_screenshots() -> None:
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
    report = []
    if _done:
        report.append(("success", f"Screenshots fertig: {_done} Videos, {_made} Bilder. Ordner: "
                       + ", ".join(_dirs[:4]) + (" …" if len(_dirs) > 4 else "")
                       + " – zum Ansehen den 📸-Ordner unter 'Medien laden' anhaken."))
    else:
        report.append(("error", "Es wurden keine Screenshots erzeugt."))
    if _errs:
        report.append(("warning", "Nicht verarbeitet:\n\n" + "\n".join(f"- {x}" for x in _errs[:10])))
    if shots_over:  # Einmal-Schalter zurücksetzen; Ergebnis nach dem Neuaufbau anzeigen
        _reset_later("shots_over")
        st.session_state.shots_report = report
        st.rerun()
    with progress_area:
        status.empty()
        for kind, msg in report:
            getattr(st, kind)(msg)


_shown_live = False
if stop:
    with progress_area:
        st.warning("Gestoppt. Bereits geladene Dateien bleiben erhalten, beim nächsten Start geht es dort weiter.")
elif cd_btn:
    _shown_live = run_album_downloads()
elif start:
    _shown_live = run_tiktok()
elif shots_go:
    run_screenshots()
if not _shown_live:
    show_idle()

"""
tt_style.py – Aussehen der Oberfläche: Farben, CSS und kleine Skripte für die Seite (Lazy Loading, Bild-Zoom,
Tastatur der Schnell-Bewertung)
"""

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
"""

CSS = """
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
    div[data-testid="stProgressBarTrack"] > div,
    div[data-testid="stProgress"] div[role="progressbar"] > div:not([data-testid]) > div > div {
        background:linear-gradient(90deg,var(--tt-accent),var(--tt-accent2)); }
    div[data-testid="stVideo"] video {
        height: 210px; width: 100%; object-fit: cover;
        border-radius: 14px; background: #000; box-shadow:0 6px 20px rgba(0,0,0,.45); }
    .st-key-quick div[data-testid="stVideo"] video, .st-key-quick div[data-testid="stImage"] img {
        height:62vh; width:100%; object-fit:contain; background:#000; }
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
"""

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
    if (t.tagName === 'IMG' && t.closest && t.closest('[data-testid="stImage"]') &&
        !t.closest('.st-key-quick')) {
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
# Tastatur für die Schnell-Bewertung: drückt die passenden Knöpfe (nicht beim Tippen in Feldern).
QUICK_KEYS_JS = """
(function () {
  if (window.__ttQuickInit) return;
  window.__ttQuickInit = true;
  var map = { ArrowLeft: 'down', ArrowRight: 'up', ArrowUp: 'fav', ArrowDown: 'skip', ' ': 'skip', Backspace: 'back',
              '1': 's1', '2': 's2', '3': 's3', '4': 's4', '5': 's5' };
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.altKey || e.metaKey || !map[e.key] || !document.querySelector('.st-key-quick')) return;
    var t = e.target;
    if (t.isContentEditable || /^(TEXTAREA|SELECT)$/.test(t.tagName) ||
        (t.tagName === 'INPUT' && t.type !== 'checkbox') ||
        (t.closest && t.closest('[role="slider"],[role="dialog"],[data-testid="stPopoverBody"]'))) return;
    e.preventDefault(); e.stopPropagation();
    if (e.repeat) return;
    var b = document.querySelector('.st-key-qr_' + map[e.key] + ' button');
    if (b && !b.disabled) b.click();
  }, true);
})();
"""

PAGE_JS = LAZY_VIDEO_JS + HOVER_ZOOM_JS + PAGE_TOP_JS + QUICK_KEYS_JS

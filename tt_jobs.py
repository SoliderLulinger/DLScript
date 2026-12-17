"""
tt_jobs.py – Aufträge im Hintergrund: Downloads, Kanal-Prüfung, Screenshots, Duplikatsuche

Die Oberfläche reiht Aufträge ein (enqueue) und liest den Stand (snapshot). Ein Klick in der Oberfläche bricht
deshalb nichts ab. Es gibt zwei Spuren, die gleichzeitig arbeiten: 'netz' (Downloads, Prüfung) und 'lokal'
(Screenshots, Duplikate); in jeder Spur läuft ein Auftrag nach dem anderen. Alles liegt nur im Arbeitsspeicher.

Auftrag (dict): immer source, label, url, target. Je nach source zusätzlich
  Download     videos, images, limit, optional only_ids (Preload), only_urls (Meine Kanäle), abo (Abo-ID)
  kanäle       names, depth
  screenshots  paths, n, overwrite, out_root
  duplikate    paths, level
"""

from __future__ import annotations

import atexit
import itertools
import threading
from pathlib import Path

import tt_channels
import tt_core as core
import tt_extra

LOCAL = {"screenshots", "duplikate"}
NO_DOWNLOAD = LOCAL | {"kanäle"}


class JobStopped(BaseException):
    """Stop. Absichtlich keine Exception: 'except Exception' im Download-Code darf den Abbruch nicht schlucken."""


class Job:
    _ids = itertools.count(1)

    def __init__(self, spec: dict):
        self.id, self.spec = next(Job._ids), dict(spec)
        self.state = "wartet"  # wartet | läuft | fertig | fehler | gestoppt
        self.frac, self.text, self.msg = 0.0, "", ""
        self.notes: list[str] = []
        self.files: list[str] = []
        self.stop = False
        self.proc = None
        self.result = None
        self.lane = "lokal" if spec["source"] in LOCAL else "netz"
        self.download = spec["source"] not in NO_DOWNLOAD

    @property
    def title(self) -> str:
        src = {"tiktok": "TikTok"}.get(self.spec["source"], self.spec["source"].capitalize())
        return f"{src} · {self.spec['label']}" if self.download else self.spec["label"]

    @property
    def active(self) -> bool:
        return self.state in ("wartet", "läuft")

    def check(self):
        if self.stop:
            raise JobStopped()

    def request_stop(self):
        self.stop = True
        p = self.proc
        if p is not None and p.poll() is None:
            p.terminate()


class _Sink:
    """Steht für Fortschrittsbalken, Statuszeile, Hinweis und Galerie, in die tt_core schreibt."""

    def __init__(self, job: Job, note: bool = False):
        self.job, self.note = job, note

    def progress(self, frac, text=""):
        self.job.check()
        self.job.frac, self.job.text = frac, text

    def _msg(self, text):
        self.job.check()
        if self.note:
            self.job.notes.append(str(text))
        else:
            self.job.msg = str(text)

    info = success = warning = error = _msg

    def attach_proc(self, proc):
        self.job.proc = proc
        if self.job.stop:
            proc.terminate()

    def check(self):
        self.job.check()

    def add(self, path):
        self.job.files.append(str(path))
        self.job.check()


_JOBS: list[Job] = []
_COND = threading.Condition()
_THREADS: dict[str, threading.Thread] = {}
KEEP_DONE = 30


def snapshot() -> list[Job]:
    with _COND:
        return list(_JOBS)


def active() -> bool:
    return any(j.active for j in snapshot())


def enqueue(spec: dict) -> int:
    """Reiht einen Auftrag ein und gibt seine Nummer zurück. 0, wenn genau dieser Download schon wartet oder läuft."""
    key = lambda s: (s["source"], s["url"], str(s["target"]), tuple(s.get("only_ids") or s.get("only_urls") or ()))  # noqa: E731
    with _COND:
        if any(j.active and not j.stop and key(j.spec) == key(spec) for j in _JOBS):
            return 0
        job = Job(spec)
        _JOBS.append(job)
        done = [j for j in _JOBS if not j.active]
        for j in done[:-KEEP_DONE]:
            _JOBS.remove(j)
        if job.lane not in _THREADS or not _THREADS[job.lane].is_alive():
            _THREADS[job.lane] = threading.Thread(target=_work, args=(job.lane,), name=job.lane, daemon=True)
            _THREADS[job.lane].start()
        _COND.notify_all()
    return job.id


def stop(job_id: int | None = None) -> None:
    """Einen Auftrag oder (ohne Angabe) alles stoppen."""
    with _COND:
        mine = [j for j in _JOBS if j.active and job_id in (None, j.id)]
        _JOBS[:] = [j for j in _JOBS if not (j in mine and j.state == "wartet")]  # Wartende verschwinden einfach
        for j in mine:
            j.request_stop()


def clear_done() -> None:
    with _COND:
        _JOBS[:] = [j for j in _JOBS if j.active]


atexit.register(stop)  # Programm beendet: gallery-dl nicht allein weiterlaufen lassen


def _work(lane: str) -> None:
    while True:
        with _COND:
            while not (job := next((j for j in _JOBS if j.state == "wartet" and j.lane == lane), None)):
                _COND.wait()
            job.state = "läuft"
        try:
            _run(job)
        except BaseException as e:  # noqa: BLE001  (ein Auftrag darf nie auf 'läuft' hängen bleiben)
            job.msg, job.state = str(e) or type(e).__name__, "fehler"


def _finish(job: Job, done: int, skipped: int, error: str = "") -> None:
    s = job.spec
    if not job.download:
        return
    core.history_add({"source": s["source"], "label": s["label"], "url": s["url"], "target": str(s["target"]),
                      "new": done, "skipped": skipped, "ok": not error, "error": error[:200],
                      "videos": s["videos"], "images": s["images"]})
    if s.get("abo"):
        tt_extra.abo_result(s["abo"], done, error)


def _screenshots(job: Job, out: _Sink) -> None:
    s = job.spec
    done, errs, dirs = 0, [], set()
    for i, v in enumerate(s["paths"]):
        out.progress(i / len(s["paths"]), f"{i + 1} von {len(s['paths'])}: {Path(v).name}")
        try:
            made = core.extract_screenshots(v, s["n"], s["overwrite"], s["out_root"], out.check)
        except (RuntimeError, OSError) as e:
            errs.append(f"{Path(v).name}: {e}")
            if "ffmpeg nicht gefunden" in str(e):
                break
            continue
        done += 1
        job.files += [str(p) for p in made]
        dirs.add(core.rel(made[0].parent))
    if errs:
        job.notes.append("Nicht verarbeitet: " + " · ".join(errs[:10])
                         + (f" · und {len(errs) - 10} weitere" if len(errs) > 10 else ""))
    places = sorted(dirs)
    job.frac = 1.0
    job.msg = (f"{done} Videos, {len(job.files)} Bilder. Ordner: " + ", ".join(places[:3])
               + (" …" if len(places) > 3 else "")) if done else "Keine Screenshots erzeugt."
    job.state = "fertig" if done else "fehler"


def _run(job: Job) -> None:
    s = job.spec
    out = _Sink(job)
    note = _Sink(job, note=True)
    cfg = core.SAVED
    ck = {"mode": cfg.get("cookie_mode", "none"), "browser": cfg.get("cookie_browser", "brave"),
          "profile": cfg.get("cookie_profile", ""), "file": cfg.get("cookie_file", "cookies.txt")}
    target, sleep, limit = Path(s["target"]), int(cfg.get("sleep", 2)), int(s.get("limit") or 0)
    try:
        if s["source"] == "screenshots":
            _screenshots(job, out)
            return
        if s["source"] == "duplikate":
            out.info("Vergleiche Medien …")
            job.result = tt_extra.find_duplicates(s["paths"], s["level"], out.progress)
            n = len(job.result)
            job.frac, job.msg, job.state = 1.0, f"{n} Gruppe{'n' if n != 1 else ''} gefunden.", "fertig"
            return
        if s["source"] == "kanäle":
            ok, bad = tt_channels.check(s["names"], s["depth"], ck, sleep, out, note)
            job.check()
            found = [tt_channels.status(n, target) for n in s["names"]]
            fresh = [len(x["new"]) for x in found if x["new"] and not x["never"]]
            never = sum(bool(x["new"]) and x["never"] for x in found)
            job.msg = (f"{sum(fresh)} neue Videos, Kanäle mit Neuem: {len(fresh)}. "
                       + (f"Noch nie geladen: {never}. " if never else "") + f"{ok} geprüft"
                       + (f", {bad} nicht lesbar." if bad else "."))
            job.frac, job.state = 1.0, "fertig"
            return
        if s["source"] == "tiktok":
            only = s.get("only_urls")
            total, done, folder, _ = core.download_account(s["url"], str(target.parent), ck, limit, sleep, out, out,
                                                           note, out, only_urls=only)
            skipped, msg = max(0, total - done), f"{done} neue Videos (von {total} gefunden)."
            if only:
                miss = tt_channels.note_failed(folder, only)
                skipped, msg = 0, f"{total - miss} von {total} neuen Videos geladen."
                if miss:
                    msg += f" {miss} nicht ladbar (z. B. Foto-Beiträge)."
        else:
            extra = ({"user-id": cfg.get("gb_user", "").strip(), "api-key": cfg.get("gb_key", "").strip()}
                     if s["source"] == "gelbooru" else {})
            done, folder, st = core.download_gallerydl(
                s["url"], s["source"], s["label"], str(target.parent), s["videos"], s["images"], sleep, limit, extra,
                out, out, note, out, target_dir=target, only_ids=s.get("only_ids"))
            skipped = st["skipped"]
            msg = f"{done} neue Dateien, {skipped} schon vorhanden."
            for k, txt in (("excluded", "wegen ausgeschlossener Tags übersprungen"),
                           ("wrongtype", "übersprungen (Typ nicht gewählt: Videos/Bilder)"),
                           ("nofile", "ohne ladbare Originaldatei"), ("errors", "Fehler beim Laden (Netzwerk?)")):
                if st.get(k):
                    msg += f" {st[k]} {txt}."
            if st.get("pauses"):
                msg += f" {st['pauses']}× automatisch {core.GB_PAUSE_SECS} s pausiert."
            if st.get("lowres"):
                job.notes.append("Bei diesen Bildern passt die Auflösung nicht zur Angabe der Seite: "
                                 + ", ".join(st["lowres"][:10]))
        job.check()
        _finish(job, done, skipped)
        job.frac, job.msg, job.state = 1.0, f"{msg} Ordner: {core.rel(folder)}", "fertig"
    except BaseException as e:  # noqa: BLE001  (der Thread muss für die nächsten Aufträge weiterlaufen)
        if job.stop:  # auch wenn gallery-dl beim Beenden einen Fehler meldet
            _finish(job, len(job.files), 0, "gestoppt")
            job.msg = ("Gestoppt." if not job.download else
                       f"Gestoppt, {len(job.files)} Dateien geladen. Sie bleiben erhalten.")
            job.state = "gestoppt"
        else:
            _finish(job, len(job.files), 0, str(e) or type(e).__name__)
            job.msg, job.state = str(e) or type(e).__name__, "fehler"

"""
update.py – spielt neue Dateien in das Tool ein.

So geht's:
  1. Neue Dateien (oder eine .zip mit Dateien) in den Ordner  update/  legen.
  2. update.bat doppelklicken (oder:  python update.py).

Was passiert:
  - Alle Dateien aus update/ (auch aus .zip-Dateien, auch aus Unterordnern) werden an die
    passende Stelle im Tool-Ordner kopiert. Gleichnamige alte Dateien landen vorher in
    backup/<datum>/ , nichts geht verloren.
  - Geschützt (wird nie überschrieben): settings.json, cookies.txt, update.bat, sowie die
    Ordner venv, downloads, backup, update, .streamlit.
  - Erlaubt sind nur Dateien vom Typ .py .bat .sh .txt .md .toml .json .cfg .ini
  - Wurde requirements.txt geändert, werden die Pakete automatisch nachinstalliert.
  - Verarbeitete Dateien wandern nach update/applied/<datum>/.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

BASE = Path(__file__).resolve().parent
UPDATE_DIR = BASE / "update"
APPLIED_DIR = UPDATE_DIR / "applied"
BACKUP_DIR = BASE / "backup"

ALLOWED_EXT = {".py", ".bat", ".sh", ".txt", ".md", ".toml", ".json", ".cfg", ".ini"}
PROTECTED_DIRS = {"venv", ".venv", "downloads", "backup", "update", ".streamlit",
                  "__pycache__", ".git", "h3_prompts"}
PROTECTED_FILES = {"settings.json", "cookies.txt", "update.bat"}
IGNORE_IN_UPDATE = {"liesmich.txt", "readme_update.txt"}

STAMP = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
report: list[str] = []


def say(msg: str) -> None:
    print(msg)
    report.append(msg)


def safe_rel(name: str) -> Path | None:
    """Relativer Zielpfad innerhalb des Tool-Ordners, sonst None (Schutz vor '..' und absoluten Pfaden)."""
    p = PurePosixPath(name.replace("\\", "/"))
    if p.is_absolute() or not p.parts or any(part in ("..", "") for part in p.parts):
        return None
    if ":" in p.parts[0]:  # Laufwerksbuchstabe
        return None
    return Path(*p.parts)


def _order(f: Path):
    """Mehrere Update-Zips werden nach der enthaltenen Version angewendet (alt -> neu),
    damit nie eine ältere Datei eine neuere überschreibt. Lose Dateien kommen zuletzt."""
    if f.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(f) as z:
                for n in z.namelist():
                    if n.replace("\\", "/").split("/")[-1] == "version.txt":
                        nums = tuple(int(x) for x in re.findall(r"\d+", z.read(n).decode("utf-8", "ignore")))
                        return (0, nums, f.name)
        except (zipfile.BadZipFile, OSError):
            pass
        return (0, (0,), f.name)
    return (1, (), str(f))


def collect() -> tuple[list[tuple[str, str, bytes]], list[Path]]:
    """Liefert (Quelle, relativer Pfad, Inhalt) und die Quelldateien zum späteren Verschieben."""
    items: list[tuple[str, str, bytes]] = []
    sources: list[Path] = []
    if not UPDATE_DIR.is_dir():
        return items, sources
    for f in sorted(UPDATE_DIR.rglob("*"), key=_order):
        if not f.is_file() or APPLIED_DIR in f.parents or f.name.lower() in IGNORE_IN_UPDATE:
            continue
        sources.append(f)
        if f.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(f) as z:
                    names = [n for n in z.namelist()
                             if not n.endswith("/") and not n.startswith("__MACOSX")]
                    tops = {n.replace("\\", "/").split("/")[0] for n in names}
                    strip = len(tops) == 1 and all("/" in n.replace("\\", "/") for n in names)
                    for n in names:
                        rel = n.replace("\\", "/")
                        if strip:
                            rel = rel.split("/", 1)[1]
                        items.append((f.name, rel, z.read(n)))
            except zipfile.BadZipFile:
                say(f"✗ {f.name}: keine gültige ZIP-Datei – übersprungen")
        else:
            items.append((f.name, f.relative_to(UPDATE_DIR).as_posix(), f.read_bytes()))
    return items, sources


def apply(src: str, rel_name: str, data: bytes) -> str:
    rel = safe_rel(rel_name)
    if rel is None:
        say(f"✗ {src}: unzulässiger Pfad '{rel_name}' – übersprungen")
        return "skipped"
    if rel.parts[0] in PROTECTED_DIRS or rel.name in PROTECTED_FILES:
        note = " (bitte manuell ersetzen)" if rel.name == "update.bat" else ""
        say(f"– {rel.as_posix()}: geschützt, nicht überschrieben{note}")
        return "skipped"
    if rel.suffix.lower() not in ALLOWED_EXT:
        say(f"✗ {rel.as_posix()}: Dateityp nicht erlaubt – übersprungen")
        return "skipped"

    target = BASE / rel
    if target.exists():
        if target.read_bytes() == data:
            say(f"= {rel.as_posix()}: unverändert")
            return "same"
        backup = BACKUP_DIR / STAMP / rel
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, backup)
        action = "aktualisiert"
    else:
        action = "neu"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    if rel.suffix == ".sh":
        target.chmod(0o755)
    say(f"✓ {rel.as_posix()}: {action}")
    return action


def main() -> int:
    UPDATE_DIR.mkdir(exist_ok=True)
    items, sources = collect()
    if not items:
        print("Keine Update-Dateien gefunden.")
        print(f"Lege neue Dateien (oder eine .zip) in diesen Ordner und starte dann erneut:\n  {UPDATE_DIR}")
        return 0

    say(f"Update vom {datetime.now():%d.%m.%Y %H:%M}")
    changed: set[str] = set()
    for src, rel_name, data in items:
        if apply(src, rel_name, data) in ("aktualisiert", "neu"):
            changed.add(PurePosixPath(rel_name.replace("\\", "/")).name)

    # Pakete nachinstallieren, wenn requirements.txt neu ist (nur innerhalb einer venv)
    if "requirements.txt" in changed and (BASE / "requirements.txt").is_file():
        if sys.prefix != getattr(sys, "base_prefix", sys.prefix):
            say("… requirements.txt hat sich geändert, installiere Pakete nach")
            r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r",
                                str(BASE / "requirements.txt")])
            say("✓ Pakete aktuell" if r.returncode == 0 else
                "✗ Paketinstallation fehlgeschlagen (Internet?) – wird beim nächsten Start erneut versucht")
        else:
            say("ℹ requirements.txt geändert: Pakete werden beim nächsten Start installiert")

    # Verarbeitete Update-Dateien wegsortieren, damit sie nicht doppelt angewendet werden
    dest = APPLIED_DIR / STAMP
    for f in sources:
        try:
            target = dest / f.relative_to(UPDATE_DIR)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(target))
        except OSError as e:
            say(f"ℹ {f.name} konnte nicht verschoben werden: {e}")

    print(f"\nFertig. Alte Versionen liegen in backup/{STAMP}/ (falls etwas ersetzt wurde).")
    try:
        print("Installierte Version: " + (BASE / "version.txt").read_text(encoding="utf-8").strip())
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

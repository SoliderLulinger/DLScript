#!/usr/bin/env bash
# Start-Skript für macOS / Linux:  bash start_downloader.sh
cd "$(dirname "$0")" || exit 1

[ -f downloader.py ] || { echo "FEHLER: downloader.py nicht gefunden."; exit 1; }
[ -f requirements.txt ] || { echo "FEHLER: requirements.txt nicht gefunden."; exit 1; }

# Python finden
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
[ -n "$PY" ] || { echo "FEHLER: Python nicht gefunden. Bitte Python 3.9+ installieren."; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)' \
  || { echo "FEHLER: Python 3.9 oder neuer wird benötigt."; exit 1; }

# Defekte oder von einem anderen Rechner kopierte venv neu erstellen
if [ -d venv ] && ! venv/bin/python -c 'import sys' >/dev/null 2>&1; then
  echo "Virtuelle Umgebung ist defekt oder stammt von einem anderen Rechner. Erstelle sie neu..."
  rm -rf venv
fi
if [ ! -d venv ]; then
  echo "Erster Start auf diesem Rechner: Erstelle virtuelle Umgebung..."
  "$PY" -m venv venv || { echo "FEHLER beim Erstellen der venv."; exit 1; }
fi
# shellcheck disable=SC1091
source venv/bin/activate

# Streamlit: keine Statistik, keine E-Mail-Abfrage beim ersten Start
if [ ! -f .streamlit/config.toml ]; then
  mkdir -p .streamlit
  printf '[browser]\ngatherUsageStats = false\n' > .streamlit/config.toml
fi
grep -q '^\[theme\]' .streamlit/config.toml 2>/dev/null || printf '\n[theme]\nbase = "dark"\nprimaryColor = "#7c5cff"\nbackgroundColor = "#0b0f1a"\nsecondaryBackgroundColor = "#141a2b"\ntextColor = "#e6e8ef"\nfont = "sans serif"\n' >> .streamlit/config.toml
if [ ! -f "$HOME/.streamlit/credentials.toml" ]; then
  mkdir -p "$HOME/.streamlit"
  printf '[general]\nemail = ""\n' > "$HOME/.streamlit/credentials.toml"
fi

echo "Prüfe Pakete..."
python -m pip install -q -r requirements.txt || { echo "FEHLER bei der Paketinstallation (Internet?)."; exit 1; }
python -m pip install -q -U yt-dlp gallery-dl >/dev/null 2>&1 || true

echo
echo "Starte TikTok Downloader Version $(cat version.txt 2>/dev/null || echo unbekannt). Dieses Fenster offen lassen, solange das Tool läuft."
python -m streamlit run downloader.py

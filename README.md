# TikTok Downloader (Version 1.8.1-beta)

Lädt Videos von TikTok-Accounts (yt-dlp) sowie Alben und Suchen von Cyberdrop, Turbo, Bunkr
und Gelbooru (gallery-dl) herunter, zeigt sie in einer Galerie und lässt dich sie selbst mit
👍 (gut), 👎 (schlecht) und ⭐ (Favorit) markieren, filtern und sortieren.

**KI:** Unter "🤖 KI" lässt sich ein KI-Server (Ollama, LM Studio, OpenRouter oder anderer API-Key) einbinden und
testen. Der H3-Prompt schickt die von dir gewählten Bilder und Videos an dieses Modell, lässt sie zuerst analysieren und
schreibt daraus samt Idee einen MiniMax-H3-Prompt (I2V oder Ref2Video). Im Reiter "💬 Chat" (rechts neben der Galerie)
unterhältst du dich mit dem Modell über die Person auf den mit "💬 Für Chat" gewählten Bildern. Sonst wird nichts
gesendet.

## Aufbau der Oberfläche

```
Links (Reiter)                                  Rechts (Reiter)
⬇ Download  Quelle, Felder, Zielordner,         🖼 Galerie  geladene Medien, Seiten zu je 50,
            TikTok-Cookies, Gelbooru-Preload,               👍 👎 ⭐, Filter & Sortierung
            Download-Verlauf                    💬 Chat     Gespräch über die Person
🗂 Medien   Medien laden, Screenshots, Metadaten
🤖 KI       KI-Server & Modell, H3-Prompt
```
"⚙ Ansicht" oben rechts: Breite der linken Spalte und Höhe von Galerie/Chat (wird gespeichert).

## Schnellstart

**Windows:** Doppelklick auf `start_downloader.bat`

**macOS / Linux:** `bash start_downloader.sh`

Beim **ersten Start** auf einem Rechner wird automatisch eine virtuelle Umgebung (`venv`) angelegt
und alles aus `requirements.txt` installiert (ca. 1-3 Minuten, Internet nötig). Danach öffnet sich
der Browser mit dem Tool. Das Konsolenfenster muss offen bleiben, solange das Tool läuft.

Voraussetzung: **Python 3.9 oder neuer** (unter Windows den Haken "Add python.exe to PATH" setzen).

## Ordner

```
tiktok-tool/
├── downloader.py          Oberfläche (Streamlit)
├── tt_core.py             Logik (Downloads, Cookies, Markierungen) – muss im selben Ordner liegen
├── version.txt            Versionsnummer (wird in Konsole und Oberfläche angezeigt)
├── requirements.txt       Benötigte Pakete
├── start_downloader.bat   Starter (Windows)   ·   start_downloader.sh (macOS/Linux)
├── update.py / update.bat Einspielen von Updates (siehe unten)
├── h3_prompts/            Erstellte H3-Prompts, wird nie überschrieben
├── chats/                 Gespräche (chat_<datum>.txt) und Bildanalysen (analysen.json) aus dem Chat
├── settings.json          Wird automatisch angelegt (Zielordner, Spaltenbreite, Cookies …)
├── .streamlit/config.toml Dunkles Design
├── venv/                  Wird automatisch angelegt (NICHT kopieren)
└── downloads/             Wird automatisch angelegt
    └── <username>/
        ├── <username>_<datum>_<id>.mp4
        ├── <username>_beschreibung.txt, <username>_profilbild.jpg
        ├── <username>_Screenshots/    Screenshots (<Videoname>_01.jpg …)
        └── markierungen.json      deine 👍 👎 ⭐ (nur wenn du etwas markiert hast)
    └── gelbooru/<suche>/
        ├── <suche>_<id>.jpg|png|mp4 …   Originaldateien, Tags als Stichwörter eingebettet (JPEG/PNG; Videos mit ffmpeg)
        └── tags.json              alle Tags je Datei mit Kategorie, Rating, Quelle, Link
```

Alle Pfade sind relativ zum Ordner, in dem `downloader.py` liegt. Der Zielordner lässt sich in
der App ändern. Das Tool legt keine Protokoll- oder Log-Dateien an.

## Bedienung

**⬇ Download**
- Quelle wählen (TikTok, Cyberdrop/Turbo/Bunkr, Gelbooru), Accounts bzw. Album-Links/Suchbegriffe eintragen, bei den
  Album-Quellen den Zielordner anhaken, "Download starten". Schon geladene Dateien werden übersprungen. Album-Quellen
  nur für Material, das du nutzen darfst.
- **TikTok-Anmeldung:** erscheint nur bei TikTok – Cookies aus dem Browser lesen oder eine `cookies.txt` verwenden.
- **Gelbooru:** Dateien laden zu viert parallel; nach je **200 geladenen Dateien pausiert der Download automatisch
  30 Sekunden** (Countdown in der Statuszeile, ⏹ Stop greift auch dort). Mit "🔍 Preload" vorab Vorschaubilder
  ungesehener Posts laden, rechts anhaken und nur diese laden.
- **Download-Verlauf:** Liste der Downloads seit dem Start (nur im Arbeitsspeicher). "Nur Neues nachladen" wiederholt
  einen Download.

**🗂 Medien**
- **Medien laden:** Ordner anhaken und laden (Screenshot-Ordner erscheinen mit 📸). Rechts erscheinen Videos und Bilder
  **auf Seiten zu je 50** (Blättern oben per Auswahl, unten am Ende der Galerie per Zurück/Weiter) mit den Knöpfen
  👍 👎 ⭐ (nochmal klicken nimmt die Markierung zurück). "Nur Markiertes laden" zeigt nur, was du markiert hast. Unter
  "🔎 Filter & Sortierung" filterst du nach Markierung, Typ und Eigenschaft und sortierst, z. B. Favoriten zuerst.
- **Screenshots aus Videos:** Anzahl n festlegen, in der Galerie unter den Videos "📸 Screenshots" anhaken (oder
  "☑ Mehrere Videos auf einmal anhaken") und "Screenshots extrahieren". Pro Video entstehen n Bilder in gleichem zeitlichem
  Abstand (20-s-Video, n=10: alle 2 s) in `<Ordnername>_Screenshots/` im Ordner des Videos.
- **Metadaten:** Die angehakten Ordner (sonst das geladene Material) auslesen: Auflösung, Dauer, Größe, alle Tags nach
  Kategorie, Rating, Quelle, Link. Filter nach Tags, Treffer in der Galerie zeigen, CSV/JSON herunterladen.

**🤖 KI**
- **KI-Server & Modell:** Anbindung wählen, Adresse eintragen, "Verbindung testen", Modell und Kontextlänge festlegen
  (gilt für H3-Prompt und Chat).
- **H3-Prompt:** Modus (I2V oder Ref2Video), Idee, Referenzen ("🎬 Für Prompt" in der Galerie oder Screenshots direkt
  dort), Reihenfolge und Rolle festlegen, "Prompt erstellen". Erst wird jedes Bild/Video analysiert (bearbeitbar), dann
  der Prompt geschrieben und in `h3_prompts/` gespeichert, dazu die Reihenfolge für DaSiWa. Das Modell muss Bilder
  verstehen (z. B. Qwen2.5-VL, Gemma 3).

**💬 Chat (rechts)**
- In der Galerie unter den Bildern "💬 Für Chat" klicken (höchstens 24). Jedes Bild wird einmal analysiert (eigener
  Speicher `chats/analysen.json`, unter "Bilder im Chat & Analysen" bearbeitbar).
- **Mit wem schreibst du?**
  - **🤖 Assistent:** spricht *über* die Person auf den Bildern, beantwortet Fragen, gibt auf Wunsch ("🤔 Deine
    Meinung?") eine ehrliche Einschätzung.
  - **🎭 Persona:** eine *erfundene* Person hinter den Bildern (z. B. für Marketing). Name, Alter (ab 18), Schreibstil
    und Beschreibung (Beruf, Region, Hobbys, Charakter) eintragen – oder mit "🪄 Passend zu den Bildern vorschlagen"
    entwerfen lassen. Die analysierten Bilder gelten als ihre eigenen Fotos; sie schreibt in der Ich-Form wie in einem
    privaten Chat. Grenzen: immer erwachsen, keine sexuellen Inhalte, gibt sich nicht als echte Person aus, und auf
    die ernst gemeinte Frage "Bist du eine KI?" antwortet sie ehrlich. Die Persona wird gespeichert.
  - **Videos von der Persona:** Bittest du sie um ein Video von ihr ("schick mir mal das Video von dir im
    Einkaufszentrum", auch indirekt: "und jetzt eins vom Strand?") oder klickst "🎬 Video wünschen", antwortet sie wie
    beim Verschicken, und unter ihrer Nachricht erscheint eine Video-Karte: Szene, die passenden Fotos als
    Referenzen in DaSiWa-Reihenfolge (`<Picture 1>` …) und ein fertiger **H3-Ref2Video-Prompt** zum Kopieren,
    Herunterladen oder "➡ In H3-Prompt öffnen". Gespeichert in `h3_prompts/`. Einstellbar im Persona-Bereich: an/aus,
    "Spricht in die Kamera", "Hintergrundmusik". Die Bildanalysen aus dem Chat werden wiederverwendet (keine
    zusätzlichen Analysen); nur alltagstaugliche, nicht-sexuelle Szenen.
  - Ein Wechsel des Modus beginnt ein neues Gespräch.
- Der Chat geht auf deine jeweils letzte Nachricht ein und kennt den Verlauf: Die letzten 16 Nachrichten gehen
  wörtlich mit, ältere werden automatisch zu einem kurzen **Gedächtnis** zusammengefasst (unter dem Gespräch
  einsehbar).
- Optional die Bilder selbst mitsenden. Gespräche werden in `chats/` gespeichert; "Neues Gespräch" leert Verlauf und
  Gedächtnis.
- "Analysen neu erstellen" gilt jeweils nur für die nächste Aktion und schaltet sich danach wieder aus (ebenso beim
  H3-Prompt und "Vorhandene Screenshots neu erzeugen").

Videos laden und spielen nur, solange sie im sichtbaren Bereich sind.

## Aus älteren Versionen

- Deine 👍 👎 ⭐ aus der alten Bewertungsdatei (`screenshots_ai_checked/ratings.json`) werden beim
  ersten Markieren in `markierungen.json` übernommen. Alle anderen Daten der KI-Bewertung werden nicht
  mehr verwendet.
- Alte Ordner `screenshots_ai_checked` und `ref2video_auswahl` bleiben liegen (nichts wird gelöscht),
  werden aber in der App ausgeblendet und nicht als Material angezeigt. Du kannst sie von Hand löschen.
- `prompts.json` wird von `update.py` ins Backup verschoben. Alte Einstellungen zu Server, Modell,
  Tags und Ideen werden aus `settings.json` entfernt.

## Versionen und Updates

Die Version steht in `version.txt` und erscheint in der Konsole und oben links in der Oberfläche.
Updates (einzelne Dateien oder eine `.zip`) kommen in den Ordner `update/`, danach `update.bat`
doppelklicken. Alte Dateien werden vorher in `backup/` gesichert. `settings.json`, `cookies.txt`,
`downloads/` und `venv/` werden nie angefasst. Liegen mehrere Zips im Ordner, werden sie nach Version
sortiert (alt → neu) angewendet. **Nach jedem Update das Programm einmal neu starten.**
Siehe `CHANGELOG.md`.

## Design

Das Programm nutzt ein dunkles Design. Es steht in `.streamlit/config.toml` unter `[theme]`
(Farben dort anpassbar). Nach der ersten Aktivierung einmal neu starten.

## Fehlersuche

- **Cookies nicht lesbar:** Browser komplett schließen oder die Option "cookies.txt-Datei" verwenden.
- **Download schlägt fehl:** gallery-dl und yt-dlp werden bei jedem Start aktualisiert; ein Neustart
  hilft oft. Gelbooru lädt auch ohne Konto und API-Key (die Felder sind optional).

# TikTok Downloader (Version 1.5.2-beta)

Lädt Videos von TikTok-Accounts (yt-dlp) sowie Alben und Suchen von Cyberdrop, Turbo, Bunkr
und Gelbooru (gallery-dl) herunter, zeigt sie in einer Galerie und lässt dich sie selbst mit
👍 (gut), 👎 (schlecht) und ⭐ (Favorit) markieren, filtern und sortieren.

**KI:** In Rubrik 5 lässt sich ein KI-Server (Ollama, LM Studio, OpenRouter oder anderer API-Key) einbinden und testen;
Rubrik 5 extrahiert außerdem Screenshots aus Videos. Rubrik 6 schickt die von dir gewählten Bilder und Videos an dieses
Modell, lässt sie zuerst analysieren und daraus samt Idee einen MiniMax-H3-Prompt (I2V oder Ref2Video) schreiben. Sonst wird nichts
gesendet.
Rubrik 8 analysiert die mit "💬 Für Chat" angehakten Bilder und lässt dich danach mit dem Modell über die Person auf
den Bildern chatten und nach seiner Meinung fragen; die Analysen bleiben für das ganze Gespräch im Kontext.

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
├── h3_prompts/            Erstellte H3-Prompts (Rubrik 6), wird nie überschrieben
├── chats/                 Gespräche (chat_<datum>.txt) und Bildanalysen (analysen.json) aus Rubrik 8
├── settings.json          Wird automatisch angelegt (Zielordner, Spaltenbreite, Cookies …)
├── .streamlit/config.toml Dunkles Design
├── venv/                  Wird automatisch angelegt (NICHT kopieren)
└── downloads/             Wird automatisch angelegt
    └── <username>/
        ├── <username>_<datum>_<id>.mp4
        ├── <username>_beschreibung.txt, <username>_profilbild.jpg
        ├── <username>_Screenshots/    Screenshots aus Rubrik 5 (<Videoname>_01.jpg …)
        └── markierungen.json      deine 👍 👎 ⭐ (nur wenn du etwas markiert hast)
    └── gelbooru/<suche>/
        ├── <suche>_<id>.jpg|png|mp4 …   Originaldateien, Tags als Stichwörter eingebettet (JPEG/PNG; Videos mit ffmpeg)
        └── tags.json              alle Tags je Datei mit Kategorie, Rating, Quelle, Link
```

Alle Pfade sind relativ zum Ordner, in dem `downloader.py` liegt. Der Zielordner lässt sich in
der App ändern. Das Tool legt keine Protokoll- oder Log-Dateien an.

## Bedienung

1. **Download:** Quelle wählen (TikTok, Cyberdrop/Turbo/Bunkr, Gelbooru), Accounts bzw. Album-Links
   eintragen, bei den Album-Quellen den Zielordner anhaken, "Download starten". Schon geladene Dateien
   werden übersprungen. Album-Quellen nur für Material, das du nutzen darfst.
2. **TikTok-Cookies:** Anmeldung aus dem Browser lesen oder eine `cookies.txt` verwenden.
3. **Medien laden:** Ordner anhaken und laden (Screenshot-Ordner erscheinen mit 📸 und lassen sich ebenfalls laden). Rechts erscheinen Videos und Bilder mit den Knöpfen
   👍 👎 ⭐ (nochmal klicken nimmt die Markierung zurück). "Nur markiertes Material laden" zeigt nur,
   was du markiert hast. Unter "🔎 Filter & Sortierung" filterst du nach Markierung, Typ und
   Eigenschaft (⭐, 👍, 👎, ohne 👎) und sortierst, z. B. Favoriten zuerst.
4. **Download-Verlauf:** Liste der Downloads seit dem Start (nur im Arbeitsspeicher). "Nur Neues
   nachladen" wiederholt einen Download.

5. **KI-Server & Screenshots:** Anbindung (Ollama / LM Studio / OpenRouter / API-Key) wählen, Adresse eintragen, "Verbindung
   testen". Darunter die Anzahl Screenshots n festlegen, in der Galerie unter den Videos "📸 Screenshots" anhaken
   (oder "Alle angezeigten / Alle geladenen") und "Screenshots extrahieren" klicken. Pro Video entstehen n Bilder
   in gleichem zeitlichem Abstand (20-s-Video, n=10: alle 2 s) in `<Ordnername>_Screenshots/` im Ordner des Videos,
   benannt `<Videoname>_01.jpg` …
6. **H3-Prompt:** Modus wählen (I2V oder Ref2Video), Idee schreiben, Referenzen anhaken ("🎬 Für Prompt" in der
   Galerie oder Screenshots direkt in Rubrik 6), Reihenfolge und Rolle festlegen, "Prompt erstellen". Zuerst wird jedes Bild und Video analysiert
   (Analyse unter jeder Referenz, bearbeitbar), dann der Prompt daraus geschrieben. Das Modell
   muss Bilder verstehen (z. B. Qwen2.5-VL, Gemma 3). Der Prompt wird in `h3_prompts/` gespeichert, dazu die
   Reihenfolge, in der die Referenzen in DaSiWa geladen werden müssen.
7. **Metadaten:** Die unter 3 angehakten Ordner (sonst das geladene Material) auslesen: Auflösung, Dauer, Größe,
   alle Tags, aufgeteilt in Künstler, Charakter, Copyright/Serie, Allgemein und Meta, dazu Rating, Quelle und Link.
   Tags je Kategorie mit Anzahl, Filter nach Tags (alle / mindestens einer), Treffer in der Galerie zeigen, Tabelle als
   CSV oder alles als JSON herunterladen. "Fehlende Kategorien ergänzen" holt die Kategorien für ältere Dateien nach.
8. **Chat über die Person:** In der Galerie unter den Bildern auf "💬 Für Chat" klicken (wird zu "✅ Im Chat", nochmal
   klicken nimmt es heraus; höchstens 24); nur diese Bilder verwendet der Chat. Screenshots: unter 3 den 📸-Ordner anhaken. Jedes Bild wird einmal analysiert, unabhängig von den Analysen aus Rubrik 6 (eigener Speicher
   `chats/analysen.json`, Analyse unter dem Bild bearbeitbar). Danach Nachricht schreiben und "Senden": Analysen und
   der ganze Verlauf gehen jedes Mal mit, das Modell behält also den Zusammenhang. "🤔 Deine Meinung?" fragt den Bot
   nach seiner ehrlichen Meinung zur Person. Optional die Bilder selbst mitsenden. Das Modell spekuliert nicht über
   Identität, Wohnort oder andere private Daten. Gespräche werden in `chats/` gespeichert und lassen sich als .txt
   herunterladen; "Neues Gespräch" leert den Verlauf.

Die Regler "Breite der linken Spalte" und "Höhe der Galerie" werden gespeichert. Videos laden und
spielen nur, solange sie im sichtbaren Bereich sind.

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

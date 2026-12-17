# Änderungsprotokoll

## 2.2-beta (2026-12-17)
- **Datenverlust behoben:** War `markierungen.json`, `tags.json` oder `settings.json` beschädigt oder gerade gesperrt
  (OneDrive, Virenscanner), überschrieb das nächste Speichern alles Bisherige. Jetzt wird Beschädigtes als
  `….kaputt-<Zeit>` aufgehoben, Gesperrtes nie überschrieben.
- **Neue Gliederung:** eigener Reiter „🔔 Neues“ mit TikTok-Kanälen und Abos. Reiter Download kürzer: Quelle, Ziel, Start;
  Seltenes unter „⚙ Einstellungen“. Laufende Aufträge stehen oben und lassen sich dort stoppen, der feste Stop-Knopf
  entfällt. Viele wartende Aufträge werden zusammengefasst.
- **Screenshots und Duplikatsuche laufen im Hintergrund**, auch neben einem Download. Klicken bricht sie nicht mehr ab.
- **Schneller bei großen Sammlungen:** Ordner werden nur neu gelesen, wenn sich etwas geändert hat (Test mit 300 Ordnern
  und 30.000 Medien: 0,5 statt 1,8 Sekunden je Klick). Neu: Medien pro Seite einstellbar (⚙ Ansicht).
- **📁 Anderen Ordner laden:** Medien auch außerhalb des Hauptordners in die Galerie laden.
- Namen mit Sonderzeichen (`_ * [ ] $ ~`) werden richtig angezeigt, Ordner mit `$` am Anfang nicht mehr ausgeblendet.
- Beim Beenden des Programms wird ein laufender gallery-dl-Download mitbeendet. Ein fehlerhafter Auftrag kann die
  Warteschlange nicht mehr blockieren.
- Aufgeräumt: ungenutzte Funktionen entfernt, Aussehen in eigener Datei `tt_style.py`.

## 2.1-beta (2026-12-17)
- **👥 Meine TikTok-Kanäle:** Liste der Kanäle, denen du folgst, mit Prüfung auf Neues. Geladen wird nur, was fehlt.
  - Liste füllen: direkt von TikTok (mit Anmeldung, wird von TikTok manchmal gesperrt), aus dem TikTok-Datenexport
    (.zip/.json/.txt), aus schon geladenen Accounts oder aus einer .txt mit einem Namen pro Zeile.
  - Prüfen lädt nichts herunter. Die Tabelle zeigt je Kanal: neu seit dem letzten Download, ältere fehlende Videos,
    Anzahl geladener Videos, Stand. Kanäle mit Neuem sind danach angehakt, ein Klick lädt genau diese Videos.
  - Gelöschte oder verschobene Videos gelten weiter als geladen. Was zweimal nicht ladbar war (z. B. Foto-Beiträge),
    wird nicht mehr als neu gemeldet.
- Neue Datei: `tt_channels.py`.

## 2.0-beta (2026-12-17)
- **⚡ Schnell-Bewertung:** Ein Medium nach dem anderen, groß, per Tastatur: ← 👎, → 👍, ↑ ⭐, 1–5 Sterne, ↓/Leertaste
  weiter, Rücktaste zurück. Nach jeder Bewertung kommt automatisch das nächste.
- **🧹 Aufräumen nach Bewertung** (neuer Reiter): in den Papierkorb legen, kopieren oder verschieben. Papierkorb und
  Verschieben nur nach Rückfrage; nie endgültig gelöscht, vorhandene Dateien werden nie überschrieben. Markierungen und
  Tags wandern mit. Laufwerke ohne Papierkorb (Netzlaufwerk, USB-Stick) werden abgelehnt. Aussortierte Gelbooru-Dateien
  werden nicht erneut geladen (außer du hakst sie im Preload an).
- **👯 Duplikate finden:** gleiche und fast gleiche Bilder und Videos (andere Auflösung, Komprimierung) nebeneinander.
- **Downloads im Hintergrund mit Warteschlange:** Klicken und Bewerten bricht keinen Download mehr ab. Mehrere Downloads
  laufen nacheinander, jeder einzeln mit ✕ stoppbar.
- **🔔 Abos:** Accounts, Alben und Suchen speichern und mit einem Klick überall nur Neues laden (bleibt nach Neustart).
- **1–5 Sterne und eigene Tags** unter jedem Medium, mit Filter und Sortierung.
- **🕘 Zuletzt benutzte Ordner** neben jeder Ordnerauswahl, **📂 Im Explorer zeigen** im Menü „⋯“ jedes Mediums.
- **📊 Statistik je Account:** Anzahl, Speicherplatz, Bewertungen, 👍-Quote.
- Behoben: Der Fortschrittsbalken wirkte immer voll.
- Neue Dateien: `tt_jobs.py`, `tt_extra.py`. Neues Paket: Send2Trash (wird beim Start automatisch installiert).

## 1.10-beta (2026-12-17)
- **Neu: Ordner frei im Explorer wählen.** Knöpfe öffnen die normale Ordnerauswahl (macOS: Finder); der Ordner darf
  überall liegen, auch auf einem anderen Laufwerk:
  - **Download:** Hauptordner (alle Quellen) und Zielordner (Cyberdrop/Turbo/Bunkr, Gelbooru). Der Ordnerbaum bleibt.
  - **Screenshots:** Ordner mit Videos (wird geladen, alle Videos werden angehakt) und Speicherort. Im Speicherort
    entsteht je Videoordner ein Ordner `<Ordnername>_Screenshots`; gleichnamige Videoordner bekommen getrennte Ordner
    (`_2_Screenshots`), damit sich Bilder nie überschreiben. Die Datei `.quelle.txt` darin merkt sich die Zuordnung.
  - **Metadaten:** eigener Ordner, unabhängig von „Medien laden“.
- Der Schalter „Unterordner“ steht jetzt auch bei Screenshots und Metadaten.
- Der Ordnerbaum zeigt höchstens 1000 Ordner (falls ein ganzes Laufwerk gewählt wird); gesperrte Systemordner stören
  nicht mehr.

## 1.9-beta (2026-12-17)
- **Alle KI-Funktionen entfernt:** KI-Server und Modelle, H3-Prompt, Bild- und Videoanalyse, Chat, Persona und
  Persona-Videos samt allen Anweisungstexten. Es werden keine Medien mehr an ein Modell gesendet.
- KI-Einstellungen samt gespeicherter API-Keys werden beim Start aus `settings.json` gelöscht. Die Ordner `h3_prompts/`
  und `chats/` werden nicht mehr verwendet, aber nicht gelöscht.
- Bleibt: Downloads, Preload, Galerie mit Markierungen und Filtern, Screenshots, Metadaten, Update-System.

## 1.8.1-beta (2026-11-30)
- **Altersprüfungen markiert:** Jede Stelle in `tt_core.py` und `downloader.py`, die das Alter prüft, erzwingt oder dem
  Modell vorgibt, trägt den Kommentar `age_verfy` (Suche: `age_verfy`). Mindestalter zentral als
  `PERSONA_MIN_AGE = 18` in `tt_core.py`.
- Zusätzlich abgesichert: Persona-Vorschlag und Video-Prompt prüfen das Mindestalter jetzt auch selbst in `tt_core.py`
  (bisher nur über die Oberfläche): Video-Prompts nur für eine gültige Persona ab 18, an das Modell geht nie ein Alter
  unter 18.

## 1.8-beta (2026-11-30)
- **Neu: Videos von der Persona als H3-Ref2Video-Prompt.** Bittest du die Persona im Chat um ein Video von ihr
  („schick mir mal das Video von dir im Einkaufszentrum“ – auch indirekt, sie erkennt es aus dem Zusammenhang), antwortet
  sie in ihrer Rolle wie beim Verschicken. Darunter erscheint eine Video-Karte mit der Szene, den passenden Fotos als
  Referenzen (die Persona wählt sie selbst, z. B. das Foto mit dem passenden Look; höchstens 4, Rolle Identität) in
  DaSiWa-Reihenfolge und dem fertigen MiniMax-H3-Ref2Video-Prompt zum Kopieren, als .txt oder per „➡ In H3-Prompt öffnen“
  im Reiter 🤖 KI. Gespeichert wie jeder H3-Prompt in `h3_prompts/` (mit Referenz-Reihenfolge).
- Neuer Knopf „🎬 Video wünschen“ (schickt deine Nachricht als Video-Wunsch, ohne Text: „Schick mir mal ein Video von
  dir“). Im Persona-Bereich: Video-Wünsche an/aus, „Spricht in die Kamera“ (kurzer Satz auf Deutsch), „Hintergrundmusik“.
- Die Persona weiß im weiteren Gespräch, welches Video sie geschickt hat (auch im Gedächtnis). Die Chat-Analysen der
  Bilder werden für den Prompt wiederverwendet – keine zusätzlichen Analyse-Anfragen. Nur alltagstaugliche,
  nicht-sexuelle Szenen. Schlägt der Prompt fehl, bleibt die Antwort stehen und ein Hinweis erscheint darunter.
- Das Gesprächsprotokoll (.txt) enthält die Video-Prompts samt Referenzen.

## 1.7-beta (2026-11-30)
- **Neu: Persona im Chat.** Umschalter „Mit wem schreibst du?“: 🤖 Assistent (spricht über die Person) oder
  🎭 Persona – eine erfundene Person hinter den Bildern, z. B. für Marketing. Name, Alter (ab 18), Schreibstil und
  Beschreibung eintragen oder mit „🪄 Passend zu den Bildern vorschlagen“ entwerfen lassen. Die analysierten Bilder gelten
  als ihre eigenen Fotos; sie schreibt in der Ich-Form, bleibt konsistent zu dem, was sie früher erzählt hat (auch über
  das Gedächtnis), nennt keine Bildnummern. Grenzen: erwachsen, keine sexuellen Inhalte, keine echte Person, ehrliche
  Antwort auf die ernst gemeinte Frage, ob man mit einer KI schreibt. Persona wird in settings.json gespeichert,
  Gespräche mit Persona-Angaben in chats/. Ein Moduswechsel beginnt ein neues Gespräch.
- **Kompletter Review – behoben:**
  - **Einmal-Schalter blieben aktiv:** „Analysen neu erstellen“ (Chat und H3-Prompt) blieb angehakt, danach analysierte
    *jede* weitere Nachricht bzw. jeder Prompt wieder alle Bilder neu (langsam, bei OpenRouter teuer). „Vorhandene
    Screenshots neu erzeugen“ blieb ebenfalls an und überschrieb bei jedem Lauf. Alle drei schalten sich jetzt nach
    einmaliger Verwendung wieder aus.
  - **Absturz bei doppelten Videos:** Lagen zwei inhaltlich identische Videos auf einer Galerie-Seite, brach die Galerie
    mit Streamlit-Versionen vor ~1.59 ab („unique key … video element“). Jetzt erscheint ein Hinweis „Duplikat“.
  - **Langsamkeit bei großen Ordnern:** Der H3-Prompt durchsuchte bei jedem Klick für jedes geladene Video den
    Screenshot-Ordner; jetzt wird jeder Ordner einmal gelesen.
  - Nach einem Download ohne neue Dateien oder mit Fehler blieb die Galerie im Download-Modus hängen; jetzt erscheint
    wieder das geladene Material, bei Fehlern inkl. der bis dahin geladenen Dateien.
  - „Persona:“/„KI:“-Präfixe vor Antworten werden entfernt.

## 1.6.1-beta (2026-11-30)
- **Screenshots nur noch von den markierten Videos:** Die Auswahl war unsichtbar und blieb hängen – ein Klick auf
  „Diese Seite / Gefilterte / Alle“ (die *alle* Videos anhaken) galt weiter, auch nach dem Laden anderer Ordner und auf
  Galerie-Seiten, die man gerade nicht sieht. Jetzt: Beim Laden neuen Materials werden die Haken zurückgesetzt; unter
  „Screenshots aus Videos“ steht die Liste der markierten Videos (mit ✕ zum Entfernen); der Knopf nennt die Anzahl
  („Screenshots für N markierte Videos extrahieren“); das Anhaken vieler Videos auf einmal steckt in einem eigenen,
  eindeutig beschrifteten Menü.

## 1.6-beta (2026-11-30)
- **Neue Gliederung der Oberfläche:** Statt acht nummerierter Rubriken gibt es links drei Reiter – **⬇ Download**
  (inkl. TikTok-Anmeldung, die nur noch bei TikTok erscheint, Gelbooru-Preload und Download-Verlauf), **🗂 Medien**
  (Medien laden, Screenshots, Metadaten) und **🤖 KI** (KI-Server & Modell, H3-Prompt). „KI-Server“ und „Screenshots“
  sind getrennt; die Kontextlänge sitzt jetzt beim KI-Server (galt schon immer auch für den Chat). Der **Chat** ist als
  eigener Reiter neben die Galerie gewandert und hat dort die volle Breite. Spaltenbreite und Galeriehöhe stecken in
  „⚙ Ansicht“ oben rechts, Filter & Sortierung in einem Aufklappmenü über der Galerie.
- **Galerie auf Seiten:** Höchstens 50 Medien pro Seite; Blättern oben (Seitenauswahl) und am Ende der Galerie
  (Zurück/Weiter). Beim Seitenwechsel springt die Galerie nach oben; bei neuem Material oder geänderten Filtern geht es
  zurück auf Seite 1. Während eines Downloads werden live höchstens 50 Dateien gezeigt (der Rest wird gezählt und
  erscheint danach auf den Seiten). Screenshots lassen sich für „Diese Seite“ wählen.
- **Dickere Scrollleisten** (18 px, gut sichtbar in Lila) für Galerie, Chat und Listen – auch in Chrome/Edge, wo die
  Leiste bisher durch Streamlit dünn blieb, und in Firefox.
- **Chat mit Gedächtnis und echtem Gesprächsfluss:** Der Bot antwortet auf die jeweils letzte Nachricht, löst
  Rückbezüge aus dem Verlauf auf und beschreibt/bewertet die Bilder nicht mehr bei jeder Antwort ungefragt (die Analysen
  sind nur Hintergrundwissen). Die letzten 16 Nachrichten gehen wörtlich mit, ältere werden automatisch zusammengefasst
  (Gedächtnis, einsehbar). Vorangestellte „KI:“-Etiketten werden entfernt. Schlägt das Senden fehl, steht die Nachricht
  wieder im Eingabefeld.
- **Gelbooru: automatische Pause** von 30 Sekunden nach je 200 geladenen Dateien (Countdown in der Statuszeile, auch
  beim Laden einer Preload-Auswahl). Die Fertig-Meldung nennt die Anzahl der Pausen.
- **Fehler behoben:** Bei Gelbooru wurden Dateien des falschen Typs (Videos/Bilder) im normalen Download nicht gezählt
  und Ladefehler nicht gemeldet. „Nur Neues nachladen“ für TikTok nutzte die Max.-Anzahl der anderen Quellen. Bei einer
  Eingabeprüfung (z. B. kein Zielordner) verschwand die Galerie. Mehrere veraltete Hinweistexte (z. B. „gesendet wird nur
  in Rubrik 6“, obwohl auch der Chat sendet) korrigiert. Doppelter Unterordner-Schalter über der Galerie entfernt.
- **Zukunftssicher:** `use_container_width` (wird von Streamlit entfernt) durch `width="stretch"` ersetzt; benötigt
  jetzt Streamlit 1.49 oder neuer (wird beim Start automatisch aktualisiert).

## 1.5.2-beta (2026-11-29)
- **Absturz behoben** beim Klick auf „Für Chat“ (`TypeError: toggle_chat() takes 1 positional argument but 2 were
  given`), wenn nach dem Update noch die alte Seite mit dem Haken offen war. Der Knopf hat jetzt einen eigenen Schlüssel.

## 1.5.1-beta (2026-11-29)
- **„💬 Für Chat“ ist jetzt ein Knopf** unter jedem Bild der Galerie (gewählt: „✅ Im Chat“, nochmal klicken nimmt es
  heraus). Der Stand von 1.5-beta auf GitHub enthielt den Haken und die eigenen Chat-Analysen noch nicht – ist nachgeholt.
- **Screenshots laden:** Screenshot-Ordner (`<Ordner>_Screenshots`) erscheinen unter „3 · Medien laden“ als eigener
  📸-Ordner und lassen sich laden (auch über „Auch Unterordner wählen“). So kannst du Screenshots markieren und für
  den Chat wählen. Als Download-Ziel werden sie weiterhin nicht angeboten.

## 1.5-beta (2026-11-29)
- **Neue Rubrik 8 · Chat über die Person:** In der Galerie unter jedem Bild der Haken „💬 Für Chat“; nur diese Bilder
  (max. 24) verwendet der Chat. Das Modell aus Rubrik 5 analysiert sie einmal – eigene Analyse, unabhängig von den
  I2V-/Ref2Video-Analysen aus Rubrik 6 (eigener Speicher `chats/analysen.json`), bearbeitbar. Danach chattest du mit dem
  Modell über die Person: Analysen und ganzer Gesprächsverlauf gehen bei jeder Nachricht mit, Bilder optional
  zusätzlich. „🤔 Deine Meinung?“ fragt nach der ehrlichen Meinung des Bots; er antwortet dann mit eigener Einschätzung
  statt auszuweichen. Das Modell versucht nicht, die Person zu identifizieren, und spekuliert nicht über private Daten.
  Gespräche landen in `chats/chat_<datum>.txt` und lassen sich herunterladen.
- Intern: `ai_chat_messages()` für Anfragen mit Verlauf (Ollama, LM Studio, OpenRouter, OpenAI-kompatibel).

## 1.4-beta (2026-11-22)
- **Gelbooru-Preload:** Vor dem Download Seiten mit *ungesehenen* Posts als Vorschau laden, anhaken und nur die
  angehakten laden. Gesehene Posts liegen in `gb_seen.json` (nicht mehr in settings.json), die Position wird pro
  Suche gemerkt. Cookie `fringeBenefits` zeigt auch Posts hinter „Display all site content“.
- **Preload-Fehler behoben:** Ohne Konto blätterte der Preload nur um einen Beitrag statt um eine Seite weiter
  (fast nur Duplikate); wurde das Ziel mitten auf einer Seite erreicht, gingen deren restliche Posts verloren; die
  Position galt für alle Suchen gemeinsam; Fehler wurden verschluckt. Download der Auswahl mit API-Key lud nichts
  (fehlender Datei-Link) und startet jetzt direkt per Knopf; eine nicht genutzte Auswahl hängt sich nicht mehr an den
  nächsten normalen Download.
- **Gelbooru deutlich schneller:** Bisher hat gallery-dl nach *jeder* Datei die eingestellte Pause gemacht (Standard 2 s,
  bei 100 Dateien also über 3 Minuten nur Warten) und alles nacheinander geladen. Jetzt eigener Gelbooru-Client:
  Mit User-ID + API-Key liefert eine API-Anfrage 100 Beiträge samt Datei-Link und Tags; die Dateien laden zu viert
  parallel, die Pause gilt nur noch zwischen den Trefferseiten. Ohne Key genauso, nur über die Webseiten. Schon
  vorhandene Dateien werden erkannt (auch die von gallery-dl aus älteren Versionen), ohne die Seite abzurufen.
  Ist nur User-ID *oder* API-Key ausgefüllt, gibt es einen Hinweis (dann läuft der langsamere Weg ohne Konto).
- **Tags mit Kategorie:** Künstler, Charakter, Copyright/Serie, Allgemein, Meta (wie auf Gelbooru). In `tags.json`
  zusätzlich Rating, Quelle, Beitragslink, Größe, Score, Datum, MD5. In JPEG/PNG als XMP-Stichwörter
  (`dc:subject`) und hierarchisch (`Gelbooru|Charakter|…`, lesbar z. B. in Lightroom, digiKam, XnView);
  Videos: `keywords`, `comment` (nach Kategorie), `description` (Link). Fremde XMP-Daten werden nie überschrieben.
- **Neue Rubrik 7 · Metadaten:** alle Metadaten auslesen, Tags nach Kategorie mit Anzahl, Filtern nach Tags,
  Treffer in der Galerie zeigen, CSV/JSON herunterladen, fehlende Kategorien für ältere Dateien ergänzen.

## 1.3.3-beta (2026-11-22)
- **Gelbooru: alle Tags des Beitrags werden in den Metadaten hinterlegt** (alle Tags, die auf der Gelbooru-Seite
  stehen, auch Künstler/Charakter/Copyright). Bei JPEG und PNG als XMP-Stichwörter direkt in der Datei, ohne
  Neu-Kodierung (Pixel bleiben unverändert); bei Videos per ffmpeg (`keywords`/`comment`, ohne Neu-Kodierung), falls
  ffmpeg installiert ist. Zusätzlich je Ordner `tags.json` (Dateiname → Tags) für alle Formate (WebP, GIF, Videos
  ohne ffmpeg). Gilt mit und ohne API-Key.

## 1.3.2-beta (2026-11-22)
- **Gelbooru: Tags ausschließen** mit Minus, z. B. `-black_hair`. Gelbooru filtert serverseitig; beim Laden ohne
  API-Key wird zusätzlich auf der Beitragsseite geprüft und Material mit ausgeschlossenem Tag übersprungen.
  `-video` zusammen mit „Nur Videos" ergänzt kein `video` mehr.
- **Immer volle Auflösung:** Ohne API-Key wird nur der Link „Original image" bzw. die Video-Quelle genommen,
  nie Vorschau/Sample (Beiträge, die nur ein Sample anbieten, werden übersprungen). Bei Bildern wird die echte
  Größe mit der Angabe der Seite verglichen; Abweichungen werden nach dem Download gemeldet.

## 1.3.1-beta (2026-11-22)
- **Gelbooru ohne Konto, ohne API-Key, ohne Cookies:** Die Gelbooru-API verlangt serverseitig einen Key (HTTP 401).
  Sind User-ID/API-Key leer, lädt das Tool jetzt über die normalen Webseiten (Trefferliste → Beitrag →
  Originaldatei), mit Limit, Pause, Überspringen vorhandener Dateien und Video/Bild-Filter. Mit Key läuft weiter gallery-dl.
- TikTok (Cookie-Modus „keine“ ist Standard) und Cyberdrop/Turbo/Bunkr brauchten schon vorher nichts davon.

## 1.3-beta (2026-11-21)
- **OpenRouter** als eigene Anbindung in Rubrik 5 (Adresse `https://openrouter.ai/api/v1`, API-Key). Der Key wird
  geprüft, die Modellliste zeigt nur Modelle mit Bildverständnis, und unter dem Modell steht, ob es Bilder und ganze
  Videos versteht. Adresse und Key werden je Anbindung getrennt gespeichert.
- **Rubrik 6 analysiert das Material selbst, bevor der Prompt geschrieben wird:**
  - Jedes gewählte Bild und Video wird einzeln für seine Rolle beschrieben (Person, Produkt, Outfit, Ort, Pose, Stil;
    bei Videos zusätzlich Ablauf mit Zeitangaben und Kamera/Schnitte).
  - Videos gehen als ganzes Video an Modelle, die das können (z. B. bei OpenRouter, bis 20 MB), sonst als 8
    gleichmäßig verteilte Einzelbilder mit Zeitangaben.
  - Die Analyse steht unter jeder Referenz, ist bearbeitbar und wird gespeichert (`h3_prompts/analysen.json`),
    damit nichts doppelt analysiert wird. "🔍 Material analysieren" oder direkt "✨ Prompt erstellen"; "Analysen neu
    erstellen" erzwingt eine neue Analyse.
  - Der Prompt wird aus Idee und Analysen geschrieben; die Bilder können zusätzlich mitgeschickt werden (abschaltbar,
    spart Kosten). Die Analysen stehen auch in der `_referenzen.txt`.

## 1.2-beta (2026-11-21)
- **Neue Rubrik 6 · H3-Prompt (I2V / Ref2Video):** Idee formulieren, Referenzen wählen, das Modell aus Rubrik 5 schreibt
  einen Prompt für MiniMax H3 (DaSiWa MiniMaxH3 Director), immer für 10 Sekunden.
  - Format nach den offiziellen MiniMax-Guides, auf die die DaSiWa-Anleitung verweist: I2VA mit Ausrichtungszeile
    und `integrated_multimodal_description` / `overall_soundscape` / `non_diegetic_music`; REF2VA mit den sechs
    Abschnitten, `<Subject N>`, `<Picture N>`, `<Video N>`, Retention-Markern und `[Shot N] At MM:SS.mmm`.
  - Referenzen: Haken "🎬 Für Prompt" unter Bildern und Videos in der Galerie, dazu Screenshots aus Rubrik 5 direkt
    in Rubrik 6 anhaken. Reihenfolge per ⬆ ⬇ (= Nummer `<Picture N>`), Rolle je Referenz (Person, Produkt/Logo,
    Outfit, Ort, Pose, Stil, Startbild; bei Videos Bewegung, Kamera/Tempo, Person) und optionaler Hinweis.
  - Das Modell bekommt die Bilder (verkleinert) und je Video drei Bilder daraus.
  - Prüfung: Grenzen (max. 9 Bilder, 3 Videos, 12 Dateien), Videolängen (2–15 s, zusammen 15 s), fehlende Felder,
    ungültige Schnittzeiten, unbekannte Labels. Hinweise für die VBVR-Reasoning-LoRA (klare, physikalisch plausible
    Abläufe) sind in der Anweisung an das Modell enthalten.
  - Ergebnis bearbeitbar, als .txt herunterladbar und gespeichert in `h3_prompts/` samt Referenz-Reihenfolge.

## 1.1-beta (2026-11-21)
- **Neue Rubrik 5 · KI-Server & Screenshots.**
  - KI-Server einbinden: lokaler Ollama, lokaler LM Studio oder ein Dienst mit API-Key (OpenAI-kompatibel, Adresse frei
    wählbar). "Verbindung testen" listet die Modelle; Auswahl und Adresse werden gespeichert (der API-Key im Klartext in
    `settings.json`). Es werden noch keine Bilder an ein Modell gesendet.
  - Screenshots aus Videos: Unter jedem Video in der Galerie gibt es den Haken "📸 Screenshots" (zusätzlich "Alle
    angezeigten", "Alle geladenen", "Keine"). Pro Video werden n Bilder gleichmäßig über die Länge verteilt (Beispiel:
    n=10 bei 20 s = alle 2 s, jeweils in der Mitte ihres Abschnitts).
  - Ablage: im Ordner jedes Videos in `<Ordnername>_Screenshots/`, flach als `<Videoname>_01.jpg`, `_02.jpg` …
    Schon vorhandene Screenshots mit gleicher Anzahl werden übersprungen (oder mit Haken neu erzeugt).
  - `<Ordnername>_Screenshots` wird in der Ordnerliste und bei "Auch Unterordner" ausgeblendet.
- Neues Paket `imageio-ffmpeg` (liefert ffmpeg, falls es nicht im PATH liegt).

## 1.0-beta (2026-11-17)
- **Alle KI-Funktionen entfernt:** KI-Server und Modelle, automatische Bewertung (I2V, Ref2Video, Ganzkörper,
  Bewegung, Identität), Tags, Screenshots, Ref2Video-Prompt und Ideen, Aussehens-Zusammenfassung, Chat über die
  Person, `prompts.json` samt Sicherheitsregeln. Es werden keine Daten mehr an ein Modell gesendet.
- Bleibt: Downloads (TikTok, Cyberdrop/Turbo/Bunkr, Gelbooru), Zielordner-Auswahl, Cookies, Download-Verlauf,
  Galerie mit verzögertem Laden der Videos, dunkles Design, Update-System, Versionsanzeige.
- **Eigene Markierungen:** 👍 👎 ⭐ gehen jetzt bei jedem Video und Bild (nicht nur bei KI-bewertetem), gespeichert in
  `markierungen.json` je Ordner. Filter (Markiert/Unmarkiert, Typ, ⭐/👍/👎/ohne 👎) und Sortierung (Favoriten
  zuerst, Neueste, Ohne Markierung zuerst). "Nur markiertes Material laden".
- Rubriken neu nummeriert: 1 Download · 2 Cookies · 3 Medien laden · 4 Download-Verlauf.
- Aus älteren Versionen werden deine 👍 👎 ⭐ übernommen; alte Ordner `screenshots_ai_checked` und `ref2video_auswahl`
  bleiben unangetastet, werden aber ausgeblendet. `update.py` verschiebt `prompts.json` ins Backup, alte KI-Einstellungen
  fallen aus `settings.json` heraus.
- `opencv-python-headless` wird nicht mehr gebraucht (Installation schlanker).
- Mehrere Update-Zips werden nach Version (alt → neu) angewendet.

## 0.12.1-beta (2026-11-13)
- **Ein Video ist immer dabei (für die Bewegung):** Bei der Auswahl zur Idee wird immer mindestens ein Video vorgeschlagen.
- Geladene und angehakte Videos, die noch **nicht bewertet** sind, werden jetzt mitgeprüft (das Modell sieht drei Bilder daraus) und können vorgeschlagen werden. Früher wurden sie übersprungen.
- Enthält die gewählte Quelle kein Video (z. B. nur Bilder manuell bewertet), nimmt das Programm ein Video aus dem übrigen geladenen Material derselben Person und weist darauf hin. 👎-Videos werden nie genommen.
- Gibt es überhaupt kein Video, erscheint eine deutliche Warnung.

## 0.12-beta (2026-11-13)
- **Identität zuerst:** Die Auswahl für den Ref2Video-Prompt enthält jetzt immer mindestens 2 Bilder mit klar erkennbarem Gesicht (`face_clear`), bevorzugt aus verschiedenen Videos. Sie stehen vorn (= `<Picture 1>` und `<Picture 2>`). Die Kandidatenliste wird dafür gezielt um Gesichtsbilder ergänzt, auch wenn sie nicht zur Idee passen.
- Gibt es im gewählten Material weniger als 2 solche Bilder, erscheint eine deutliche Warnung (mit Anzahl) statt einer stillen Auswahl ohne Gesicht.

## 0.11.4-beta (2026-11-13)
- update.py: Liegen mehrere Update-Zips im Ordner `update`, werden sie jetzt nach der enthaltenen Version angewendet (alt → neu), sodass nie eine ältere Datei eine neuere überschreibt. Eigene `zusatzregeln` in prompts.json bleiben erhalten.
- Gesamtprüfung: Komplettpaket frisch entpackt und gestartet, Update-Ablauf mit mehreren Zips simuliert, alle Tests grün.

## 0.11.3-beta (2026-11-13)
- Schutz gegen unvollständige Updates: Ist `tt_core.py` älter als `downloader.py` (z. B. Fehler "generate_ref2video_prompt() takes from 3 to 4 positional arguments"), zeigt das Programm jetzt einen klaren Hinweis samt Pfad der geladenen Datei statt einer Fehlermeldung mitten im Ablauf.

## 0.11.2-beta (2026-11-13)
- Fix: Spielt man ein Update ein, während das Programm läuft, lädt Streamlit nur `downloader.py` neu, nicht `tt_core.py`. Das führte zu Fehlern wie `module 'tt_core' has no attribute 'BEST_SOURCES'`. Jetzt erkennt das Programm den Versionsunterschied und zeigt die Anweisung "komplett neu starten" statt eines Fehlers. Update-Regel: **nach jedem Update das Programm einmal neu starten.**

## 0.11.1-beta (2026-11-13)
- Rubrik 7: Auswahl "Material für die Idee" – es gilt immer genau EINE Quelle: ✋ von mir manuell bewertet (👍/⭐), 🤖 von der KI bewertet (Standard) oder ✔ aktuell zum Analysieren ausgewählt. Darunter steht, wie viele Dateien die Quelle enthält. Die Wahl wird gespeichert. 👎-Dateien werden weiterhin nie vorgeschlagen.

## 0.11-beta (2026-11-13)
- **Ref2Video-Prompt im MiniMax-H3-Format (REF2VA):** Der Prompt aus der Idee wird jetzt genau in den sechs Abschnitten ausgegeben: `subject_definitions`, `summary`, `retention_analysis`, `detailed_description`, `overall_soundscape`, `non_diegetic_music`. Referenzen heißen `<Picture N>` (die gezeigten Bilder von links nach rechts) und `<Video N>`; die Person ist `<Subject 1>`. Schnitte als `[Shot 2] At 00:04.500 – …`.
- `subject_definitions` und `retention_analysis` schreibt das Programm selbst aus den ausgewählten Referenzen (Gesicht/Ganzkörper → `fully_preserved`/`partially_preserved`, Videos → `weak_reference`); das Modell liefert Zusammenfassung, Shots, Geräusche und Musik (nur auf Wunsch, sonst `none`). Ungültige Schnittzeiten werden automatisch korrigiert.
- Neu in Rubrik 7: "Länge des Zielvideos (Sekunden)" für die Schnittzeiten. Kein negativer Prompt mehr (H3 kennt ihn nicht).
- `prompts.json`: `prompt_template` neu (zusätzliche Platzhalter {pictures} {videos} {duration}). Beim Update bleiben eigene `zusatzregeln` erhalten; die alte Datei liegt im Update-Backup.
- **Erneut bewerten:** Nur die angehakten Dateien werden neu bewertet und nur ihre alte Bewertung ersetzt. Die alten Screenshots genau dieses Videos werden gelöscht, alle anderen Dateien bleiben unberührt. Scheitert die Neubewertung (z. B. Serverfehler), bleibt die alte Bewertung erhalten. 👍/👎/⭐ bleiben erhalten.

## 0.10.3-beta (2026-11-13)
- Fix: Unlesbare Schrift und weiße Felder, solange das dunkle Design noch nicht aktiv war (Programm nach dem Update nicht neu gestartet). Die dunklen Farben werden jetzt nur noch angewendet, wenn das dunkle Theme wirklich läuft; sonst bleibt die Oberfläche hell und gut lesbar.
- Eingabefelder, Zahlenfelder und Auswahlfelder im dunklen Design vollständig dunkel.

## 0.10.2-beta (2026-11-13)
- Neues dunkles, modernes Design (Violett/Blau-Verlauf, Glas-Karten, leuchtende Buttons, dunkle Eingabefelder) statt Standard-Weiß.
- Das Design wird in `.streamlit/config.toml` eingetragen (Start-Skripte und – bei Updates – das Programm selbst). Nach dem ersten Start mit dieser Version erscheint einmalig der Hinweis, das Programm **einmal neu zu starten**.
- Wer wieder hell möchte: den Block `[theme]` in `.streamlit/config.toml` löschen und `base = "light"` eintragen.

## 0.10.1-beta (2026-11-13)
- Token-Budget für alle KI-Aufrufe: Eine zentrale "Kontextlänge (Tokens)" unter "3 · KI-Server" (Standard 16384, gilt auch für den Chat). Die Antwortlänge (max_tokens) wird je Aufruf so berechnet, dass Anweisung, Bilder und Antwort sicher in den Kontext passen.
- Bei LM Studio liest das Tool die tatsächlich geladene Kontextlänge aus und rechnet nie mit mehr; "Modell-Test" zeigt beides und warnt bei Abweichung.
- Antwortlimits deutlich höher: Bildbewertung 1200, Auswahl nach Idee 700, Aussehen 1500, Prompt-Erzeugung 2000, Chat 2500. Denkmodus an: mindestens 6000 für die Gedanken (soweit der Kontext reicht).
- Ollama: `num_ctx` und `num_predict` werden mitgeschickt (sonst gilt dort ein kleiner Standardkontext).
- Zu viele Bilder für den Kontext (Video-Passung): automatisch Wiederholung mit nur einem Bild.

## 0.10-beta (2026-11-13)
- Manuelle Korrektur: unter jedem bewerteten Medium der Galerie 👍 (gut), 👎 (schlecht) und ⭐ (Favorit). Nochmal klicken nimmt es zurück.
- 👎-Medien werden bei "Passende Ref2Video-Beispiele" nie vorgeschlagen; 👍 und ⭐ werden bevorzugt (⭐ stärker). Das Urteil gilt für die ganze Datei.
- Filter: "⭐ Favorit", "👍 Gut", "👎 Schlecht", "Ohne 👎". Sortierung "Bewertung" berücksichtigt das Urteil.
- Die Urteile stehen in `ratings.json` und bleiben bei Neubewertung erhalten.

## 0.9.2-beta (2026-11-13)
- Keine Protokolldateien mehr: entfernt wurden `ref2video_prompts.txt`, `update_log.txt` und `bewertung.txt`. Der Download-Verlauf liegt nur noch im Arbeitsspeicher (keine `download_verlauf.json`).

## 0.9.1-beta (2026-11-13) – Fehlerbehebung
- Behoben: Nach "Medien laden" blieben Person-Auswahl und "Passende Ref2Video-Beispiele" bis zum nächsten Klick veraltet bzw. gesperrt. Laden läuft jetzt vor dem Neuaufbau der Seite.
- Behoben: Zähler und Button "N ausgewählte Medien bewerten" hinkten beim Ankreuzen einen Klick hinterher bzw. blieben gesperrt.
- Behoben: "Auswahl speichern" war nach dem Finden der Beispiele erst nach einem weiteren Klick aktiv. Die Knöpfe zeigen jetzt stattdessen einen Hinweis, wenn etwas fehlt.
- Die Personenliste in Rubrik 7 ergibt sich aus den Ordnern der geladenen Dateien (nicht aus Bewertungen) und ist damit nie veraltet.
- Robuster: beschädigte oder falsch aufgebaute `download_verlauf.json` / `ref2video_ideen.json` stürzen die App nicht mehr ab; Konsolenausgabe stürzt auch bei exotischer Windows-Codepage nie ab.
- Geprüft: fehlende/kaputte `prompts.json` (klare Fehlermeldung bei Bewerten, Auswahl, Chat), leere/fehlende Ordner, Dateinamen mit Leerzeichen und Umlauten, kaputte `ratings.json`, Filter ohne Treffer, Ideen mit fehlenden Dateien.

## 0.9-beta (2026-11-13)
- Neue GUI: Karten-Optik, Farbverlauf-Titel mit Versions-Badge, Ablauf-Chips, moderne Buttons, Eingaben und Fortschrittsbalken, Akzentfarbe Indigo (Theme wird von den Start-Skripten in `.streamlit/config.toml` ergänzt).
- Galerie: "🔎 Filter & Sortierung" (Bewertung, Typ, Eigenschaften, Tag; Sortierung nach Bewertung, Neueste, Unbewertete zuerst). "Alle auswählen" und "Nur unbewertete" gelten für die angezeigten Medien.
- Gespeicherte Ideen (Rubrik 7): Idee, gefundene Bilder/Videos und Prompt mit Namen speichern, laden, löschen (`ref2video_ideen.json` im Zielordner).
- Rubrik 8 "Download-Verlauf": alle Downloads mit Datum, Ziel, Anzahl; "Nur Neues nachladen" mit einem Klick.
- prompts.json-Status: in Rubrik 3 steht je Anweisung Wortzahl und Status.

## 0.8.2-beta (2026-11-13)
- Alle KI-Anweisungen (Bewertung, Chat, Aussehen, Ref2Video-Prompt, Auswahl nach Idee) stehen vollständig in `prompts.json`, nicht mehr im Code. Als Zeilenlisten, gut lesbar.
- Prüfung beim Start und bei Änderung: Meldung in Konsole und GUI; fehlende/fehlerhafte Datei oder fehlende Platzhalter führen zu einer klaren Fehlermeldung.
- Im Code bleibt nur der kurze Grundregel-Block, der immer angehängt wird.

## 0.8.1-beta (2026-11-13)
- Schon bewertete Dateien werden beim Bewerten übersprungen (kein KI-Aufruf), solange "Bereits bewertete Dateien neu bewerten" aus ist. Kennt eine Bewertung neue Tags noch nicht, gibt es einen Hinweis.
- Der Ordner `pics` wird nicht mehr automatisch mitgenommen: er erscheint als eigener Ordner (🖼) in Rubrik 6 und wird nur bewertet/geladen, wenn er angehakt ist (oder "Auch Unterordner wählen" aktiv ist). Gilt auch für `scan_and_rate`.

## 0.8-beta (2026-11-13)
- Versionsnummer: Datei `version.txt`, Anzeige in Konsole und oben links in der GUI.
- Download-Zielordner per Ordnerstruktur (alle Quellen außer TikTok).
- Beste Ref2Video-Beispiele nach Idee statt nach Tags (Modell prüft Kandidaten gegen die Idee).
- Anpassung an Reasoning-Modelle (Qwen3): Denkmodus aus, `<think>`-Bereinigung, Modell-Test.
- Anpassbare KI-Anweisungen in `prompts.json` (feste Grundregeln bleiben im Code).

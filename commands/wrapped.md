---
description: Dein Jahr mit Claude Code als Reel (MP4, 9:16) – Claude schreibt das Drehbuch
argument-hint: "[jahr|all] [--lang en] [--music datei.mp3] [--out pfad.mp4]"
allowed-tools: Bash(python3:*), Bash(python:*), Bash(py:*), Bash(ffmpeg:*), Bash(ffprobe:*), Bash(mkdir:*), Bash(ls:*), Bash(find:*), Read, Write
---

# /wrapped – Jahres-Reel

Erstelle ein vertikales Reel (1080×1920, MP4) über das Claude-Code-Jahr des Nutzers.
Argumente: `$ARGUMENTS` (Jahr, Standard = aktuelles Jahr; `all` = alle Jahre; `--lang de|en` erzwingt die Sprache;
`--music <datei>` legt Musik darunter; `--out <pfad>` für den Zielpfad, Standard `./wrapped-<jahr>.mp4`).

Plugin-Ordner: `${CLAUDE_PLUGIN_ROOT}`. Falls diese Variable leer ist oder nicht ersetzt wurde, finde den
Ordner mit `find ~/.claude/plugins -name render_reel.py -path "*claude-wrapped*"` und nimm dessen übergeordneten
Ordner von `scripts/`.

## Ablauf

`python3` steht unten für den Python-Befehl des Systems. Unter Windows ist das meist `python` oder `py -3`:
der `python3`-Alias aus dem Microsoft Store öffnet nur den Store. Prüfe mit `--version`, welcher Befehl läuft.

1. **Voraussetzungen prüfen**: `python3 -c "import PIL"` und `ffmpeg -version`. Fehlt Pillow, frag, ob du
   `python3 -m pip install --user pillow` ausführen sollst. Fehlt ffmpeg, nenne den Befehl
   (macOS: `brew install ffmpeg`, Windows: `winget install Gyan.FFmpeg`, Linux: `apt install ffmpeg`) und stoppe.

2. **Statistik sammeln** (alles lokal):
   ```
   mkdir -p ~/.claude/wrapped/<jahr>
   python3 <plugin>/scripts/collect_stats.py --year <jahr> --out ~/.claude/wrapped/<jahr>/stats.json
   ```

3. **stats.json lesen** und daraus das Drehbuch `~/.claude/wrapped/<jahr>/script.json` schreiben
   (Schema unten). Das ist der kreative Teil – hier entsteht der Unterschied zu einem reinen Zähler:
   - 9–11 Szenen, insgesamt ca. 35–50 Sekunden. Beginne mit `intro`, ende mit `outro`.
   - Erzähle eine Geschichte: grosse Zahl → Kalender → Uhrzeit → Tools → Projekte → Prompt des Jahres →
     Coding-Typ → Fazit. Variiere die Reihenfolge, wenn die Daten etwas Spannenderes hergeben.
   - Kurze, witzige, leicht freche Texte (Spotify-Wrapped-Ton). Titel max. ~6 Wörter, Captions max. ~20 Wörter.
   - Nutze nur echte Zahlen aus stats.json. Rechne Vergleiche selbst aus (pro Tag, Anteil Cache usw.).
   - `prompt_samples` zeigen, woran gearbeitet wurde: leite Themen, Running Gags und den „Prompt des Jahres“
     daraus ab. Der zitierte Prompt muss harmlos sein: **keine** Passwörter, Tokens, E-Mail-Adressen,
     Kundennamen, Pfade mit Benutzernamen oder privaten Inhalte. Im Zweifel umschreiben oder weglassen –
     das Video wird geteilt.
   - Der Coding-Typ (persona) soll zur Datenlage passen (Uhrzeiten, Wochentage, Tools, Streak, Projekte).
   - Sprache: die Sprache, in der der Nutzer mit dir schreibt (Deutsch → `"lang": "de"`, sonst `"lang": "en"`
     und alle Texte auf Englisch). `--lang` hat Vorrang.

4. **Vorschau prüfen**:
   ```
   python3 <plugin>/scripts/render_reel.py --stats .../stats.json --script .../script.json --preview ~/.claude/wrapped/<jahr>/preview
   ```
   Schau dir mit Read 3–4 der PNGs an (v. a. Szenen mit langen Texten). Läuft Text aus dem Bild oder
   überlappt, kürze die Texte und wiederhole.

5. **Rendern** (dauert ca. 30–60 s):
   ```
   python3 <plugin>/scripts/render_reel.py --stats .../stats.json --script .../script.json --out <ziel.mp4> [--music <datei>]
   ```

6. Melde kurz: Pfad zum Video, Länge, und 2–3 Highlights aus dem Drehbuch. Tipp: Musik lieber in
   Instagram/TikTok hinzufügen (lizenzierte Bibliothek). Erwähne beim Teilen gern `#ClaudeWrapped`.

## Drehbuch-Schema (script.json)

```json
{ "lang": "de", "scenes": [ { "type": "...", ... } ] }
```
Jede Szene kann optional `"duration"` (Sekunden) und `"palette"` (0–5, Farbschema) haben.
Alle Texte sind optional, ausser wo anders angegeben.

| type | Felder | Hinweis |
|---|---|---|
| `intro` | `kicker`, `title` (z. B. "2026"), `subtitle` | grosse Zahl/Wort, zoomt rein |
| `stat` | `kicker`, `value` (Zahl, Pflicht), `label`, `caption`, `compact` (bool: "685,5 Mio."), `decimals`, `suffix` (z. B. " h"), `display` (fester Endtext statt Formatierung) | zählt hoch |
| `heatmap` | `kicker`, `title`, `caption`, `year` | Monatskalender aus `daily_counts` |
| `bars` | `data`: `hours` \| `weekdays` \| `tools` \| `projects` \| `models`, `kicker`, `title`, `caption`, `limit` (max. Zeilen, Std. 6) | Daten kommen automatisch aus stats.json |
| `quote` | `kicker`, `text` (Pflicht), `footer`, `caption` | „Prompt des Jahres“ o. ä. |
| `persona` | `kicker`, `title` (Pflicht), `text` | Coding-Typ mit Ringen |
| `text` | `kicker`, `title`, `text` | freie Textszene (Fun Fact, Roast) |
| `outro` | `kicker`, `title`, `tiles` (2–6× `{"value": "4’318", "label": "Prompts"}`), `text`, `footer` | Zusammenfassung; unten steht immer das Wasserzeichen `@sebaconstrip/claude-wrapped` |

Formatiere Zahlen in `tiles`, `title` und `caption` selbst (Deutsch: `4’318`, `686 Mio.`).
Modellnamen in `bars`/`models` erscheinen roh (z. B. `claude-opus-4-8`); nutze diese Szene nur, wenn sie
etwas erzählt.

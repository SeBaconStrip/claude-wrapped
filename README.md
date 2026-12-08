# wrapped-reel

Ein Claude-Code-Plugin: `/wrapped` macht aus deinem Claude-Code-Verlauf ein vertikales Reel
(1080×1920 MP4, ca. 40 s) im Stil von Spotify Wrapped. Die Zahlen kommen aus einem Skript,
das Drehbuch (Titel, Witze, Coding-Typ, „Prompt des Jahres“) schreibt Claude selbst.

## Voraussetzungen

- Python 3.9+ mit Pillow (`python3 -m pip install --user pillow`)
- ffmpeg (`brew install ffmpeg`, `winget install Gyan.FFmpeg` bzw. `apt install ffmpeg`)

Unter Windows heisst der Python-Befehl meist `python` statt `python3`.

## Installation

In Claude Code:

```
/plugin marketplace add SeBaconStrip/wrapped-reel
/plugin install wrapped-reel@wrapped-reel-marketplace
```

Zum schnellen Testen ohne Installation: `claude --plugin-dir /pfad/zu/wrapped-reel`

## Nutzung

```
/wrapped                 # aktuelles Jahr
/wrapped 2025
/wrapped all --lang en
/wrapped --music ~/Music/beat.mp3 --out ~/Desktop/wrapped.mp4
```

## Ohne Claude (nur Skripte)

```
python3 scripts/collect_stats.py --year 2026 --out stats.json
python3 scripts/render_reel.py --stats stats.json --auto --out wrapped.mp4
```

`--auto` nutzt ein eingebautes Standard-Drehbuch. `--preview ordner/` rendert statt des Videos
ein Standbild pro Szene.

## Datenschutz

Alles läuft lokal. `collect_stats.py` liest `~/.claude/projects/**/*.jsonl` und schreibt nur Zählwerte
plus bis zu 80 gekürzte Beispiel-Prompts in `stats.json` (damit Claude Themen erkennen kann).
Gezählt werden nur Prompts, die du selbst geschrieben hast: automatische Nachrichten (geplante Aufgaben,
Task-Meldungen, Nachrichten anderer Sessions) bleiben draussen.
Mit `--no-samples` bleiben die Prompts draussen. Prüfe das fertige Video vor dem Teilen.

## Lizenzen

Code: MIT. Schrift: Inter (SIL Open Font License 1.1), siehe `fonts/LICENSE-Inter.txt`.

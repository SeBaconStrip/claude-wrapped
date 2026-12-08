# Wrapped for Claude Code

**Your year with Claude Code as a 9:16 video reel, Spotify-Wrapped style.**
One command, about a minute, an MP4 ready for Instagram, TikTok, LinkedIn or X.

<p align="center">
  <img src="docs/demo.gif" width="300" alt="Wrapped for Claude Code – demo reel">
</p>

The numbers come from your local Claude Code history. The script – titles, jokes, your
"prompt of the year" and your coding type – is written by Claude itself, so every reel is different.

## Install

In Claude Code:

```
/plugin marketplace add SeBaconStrip/claude-wrapped
/plugin install wrapped-reel@sebaconstrip
```

Then:

```
/wrapped
```

You need Python 3.9+ with Pillow (`pip install pillow`) and ffmpeg
(`brew install ffmpeg` · `winget install Gyan.FFmpeg` · `apt install ffmpeg`).
Claude checks both and tells you what is missing.

## What's in your reel

<p align="center">
  <img src="docs/scenes.png" alt="Scenes: prompts, calendar heatmap, tokens, hours, tools, projects, prompt of the year, coding type">
</p>

- **Prompts, sessions, tokens, tool calls** – counted up like a slot machine
- **Calendar heatmap** – every active day, plus your longest streak
- **Your clock and your week** – when you really code
- **Top tools and projects** – Bash, probably
- **Prompt of the year** – picked by Claude, harmless by design
- **Your coding type** – Night Shift? Conductor? Weekend Warrior?

## Options

```
/wrapped                      # current year
/wrapped 2025                 # a given year
/wrapped all                  # everything
/wrapped --lang en            # force a language (default: the language of your prompts)
/wrapped --music beat.mp3     # lay music under it
/wrapped --out ~/Desktop/wrapped.mp4
```

Without Claude, straight from the scripts (with a built-in default script):

```
python3 scripts/collect_stats.py --year 2026 --out stats.json
python3 scripts/render_reel.py --stats stats.json --auto --out wrapped.mp4
```

`--preview folder/` renders one still per scene instead of the video.

## Privacy

Everything runs on your machine. Nothing is uploaded.

`collect_stats.py` reads `~/.claude/projects/**/*.jsonl` and writes counts plus up to 80 shortened
sample prompts into `stats.json`, so Claude can find your themes. Only prompts you typed yourself
count – scheduled tasks, task notifications and messages from other sessions are left out.
Use `--no-samples` to keep prompts out entirely. **Watch the video before you share it**: project
names show up in the projects chart.

## Share it

Post your reel with **#ClaudeWrapped**. The last scene carries a small
`@sebaconstrip/claude-wrapped` so others can find the plugin.

## Auf Deutsch

`/wrapped` schreibt das Drehbuch in der Sprache, in der du deine Prompts meistens schreibst – bei dir
also auf Deutsch, mit Zahlen wie `4’561` und `19,6 Mrd.`. Erzwingen mit `--lang de` bzw. `--lang en`.

## License

Code: MIT. Font: [Inter](https://github.com/rsms/inter) (SIL Open Font License 1.1), see
`fonts/LICENSE-Inter.txt`. The reel in this README uses made-up demo data (`demo/`).

Wrapped for Claude Code is a community project, not affiliated with Anthropic or Spotify.

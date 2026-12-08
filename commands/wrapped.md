---
description: Your year with Claude Code as a 9:16 video reel (MP4) – Claude writes the script
argument-hint: "[year|all] [--lang de|en] [--music file.mp3] [--out path.mp4]"
allowed-tools: Bash(python3:*), Bash(python:*), Bash(py:*), Bash(ffmpeg:*), Bash(ffprobe:*), Bash(mkdir:*), Bash(ls:*), Bash(find:*), Read, Write
---

# /wrapped – year-in-review reel

Create a vertical reel (1080×1920, MP4) about the user's year with Claude Code.
Arguments: `$ARGUMENTS` (year, default = current year; `all` = all years; `--lang <code>` forces the language;
`--music <file>` lays music under it; `--out <path>` sets the target, default `./wrapped-<year>.mp4`).

Plugin folder: `${CLAUDE_PLUGIN_ROOT}`. If that variable is empty or was not replaced, find the folder with
`find ~/.claude/plugins -name render_reel.py -path "*wrapped-reel*"` and take the parent of `scripts/`.

## Language

Decide the language once, before writing anything, in this order:
1. `--lang <code>` in the arguments.
2. Otherwise the language the user mostly writes their prompts in: judge it from `prompt_samples` in
   stats.json (step 2), not from this command file.
3. If there are no samples (`--no-samples`) or they are too mixed to tell, the language of the current
   conversation; if there is none yet, English.

Write every scene text in that language and talk to the user in it. Set `"lang"` in script.json to `"de"`
for German and `"en"` for everything else: it only controls number and month formatting
(`4’561` / `Okt` vs. `4,561` / `Oct`).

## Steps

`python3` below means the system's Python command. On Windows that is usually `python` or `py -3`:
the `python3` alias from the Microsoft Store only opens the Store. Check with `--version` which one works.

1. **Check requirements**: `python3 -c "import PIL"` and `ffmpeg -version`. If Pillow is missing, ask whether
   to run `python3 -m pip install --user pillow`. If ffmpeg is missing, give the command
   (macOS: `brew install ffmpeg`, Windows: `winget install Gyan.FFmpeg`, Linux: `apt install ffmpeg`) and stop.

2. **Collect the numbers** (all local):
   ```
   mkdir -p ~/.claude/wrapped/<year>
   python3 <plugin>/scripts/collect_stats.py --year <year> --out ~/.claude/wrapped/<year>/stats.json
   ```

3. **Read stats.json** and write the script `~/.claude/wrapped/<year>/script.json` (schema below).
   This is the creative part – it is what makes the reel more than a counter:
   - 9–11 scenes, about 35–50 seconds in total. Start with `intro`, end with `outro`.
   - Tell a story: big number → calendar → hours → tools → projects → prompt of the year → coding type →
     wrap-up. Change the order if the data has something better to tell.
   - Short, funny, slightly cheeky texts (Spotify Wrapped tone). Titles at most ~6 words, captions ~20 words.
   - Use only real numbers from stats.json. Work out comparisons yourself (per day, cache share, …).
   - `prompt_samples` show what the user worked on: find themes, running gags and the "prompt of the year".
     The quoted prompt must be harmless: **no** passwords, tokens, e-mail addresses, client names, paths
     with user names or private content. When in doubt, paraphrase or leave it out – the video gets shared.
   - The coding type (persona) must fit the data (hours, weekdays, tools, streak, projects).

4. **Check a preview**:
   ```
   python3 <plugin>/scripts/render_reel.py --stats .../stats.json --script .../script.json --preview ~/.claude/wrapped/<year>/preview
   ```
   Look at 3–4 of the PNGs with Read (especially scenes with long texts). If text runs off the frame or
   overlaps, shorten it and repeat.

5. **Render** (takes about 30–60 s):
   ```
   python3 <plugin>/scripts/render_reel.py --stats .../stats.json --script .../script.json --out <target.mp4> [--music <file>]
   ```

6. Report briefly: path to the video, length, and 2–3 highlights from the script. Tips: add music in
   Instagram/TikTok (licensed library); project names are visible in the projects chart, so watch the video
   before sharing; `#ClaudeWrapped` helps others find it.

## Script schema (script.json)

```json
{ "lang": "en", "scenes": [ { "type": "...", ... } ] }
```
Every scene can have an optional `"duration"` (seconds) and `"palette"` (0–5, color scheme).
All texts are optional unless marked required.

| type | fields | note |
|---|---|---|
| `intro` | `kicker`, `title` (e.g. "2026"), `subtitle` | big number/word, zooms in |
| `stat` | `kicker`, `value` (number, required), `label`, `caption`, `compact` (bool: "685.5M"), `decimals`, `suffix` (e.g. " h"), `display` (fixed final text instead of formatting) | counts up |
| `heatmap` | `kicker`, `title`, `caption`, `year` | month calendar from `daily_counts` |
| `bars` | `data`: `hours` \| `weekdays` \| `tools` \| `projects` \| `models`, `kicker`, `title`, `caption`, `limit` (max rows, default 6, weekdays 7) | data comes from stats.json automatically |
| `quote` | `kicker`, `text` (required), `footer`, `caption` | "prompt of the year" etc. |
| `persona` | `kicker`, `title` (required), `text` | coding type with rings |
| `text` | `kicker`, `title`, `text` | free text scene (fun fact, roast) |
| `outro` | `kicker`, `title`, `tiles` (2–6× `{"value": "4,318", "label": "prompts"}`), `text`, `footer` | summary; the watermark `@sebaconstrip/claude-wrapped` is always added at the bottom |

Format numbers in `tiles`, `title` and `caption` yourself, in the reel's language
(German: `4’318`, `686 Mio.`; English: `4,318`, `686M`).
Model names in `bars`/`models` show up raw (e.g. `claude-opus-4-8`); use that scene only if it tells something.

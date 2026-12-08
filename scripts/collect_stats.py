#!/usr/bin/env python3
"""Aggregate Claude Code history (~/.claude/projects/**/*.jsonl) into stats.json.

Only local files are read; nothing is sent anywhere. The output contains counts
plus a small, truncated sample of your own prompts so the reel's script can
reference what you worked on. Use --no-samples to leave the prompts out.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, date
from pathlib import Path

WEEKDAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
SESSION_GAP = timedelta(minutes=30)  # a longer pause ends a working block
# user records that were written by the app, not typed by a person
MACHINE_PREFIXES = ("<command-", "<local-command", "<system-reminder", "Caveat:",
                    "[Request interrupted", "<task-notification", "<scheduled-task",
                    "<artifact-content-authored-by-others", "<side-sessions-event",
                    "<cross-session-message", "<ci-monitor-event", "<webhook-payload",
                    "This session is being continued from a previous conversation")


def is_human(rec):
    """Newer Claude Code versions mark who started a turn; trust that when present."""
    origin = rec.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "human"):
        return False
    return rec.get("turnOrigin") in (None, "human")


def tool_label(name):
    """mcp__server__tool -> tool, so long MCP names fit on a bar."""
    if name.startswith("mcp__"):
        return name.split("__")[-1] or name
    return name


def longest_block(stamps):
    """Longest stretch of activity without a pause longer than SESSION_GAP."""
    stamps = sorted(stamps)
    best = timedelta(0)
    start = prev = stamps[0]
    for ts in stamps[1:]:
        if ts - prev > SESSION_GAP:
            start = ts
        best = max(best, ts - start)
        prev = ts
    return best


def parse_ts(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone()  # local time of the machine running the script
    except ValueError:
        return None


def prompt_text(msg):
    """Return the text of a real human prompt, or None for tool results / meta."""
    content = msg.get("content")
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        if any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
            return None
        text = " ".join(c.get("text", "") for c in content
                        if isinstance(c, dict) and c.get("type") == "text")
    else:
        return None
    text = text.strip()
    if not text:
        return None
    if text.startswith(MACHINE_PREFIXES):
        return None
    return text


def project_name(cwd, folder):
    if cwd:
        return Path(cwd).name or cwd
    # folder names look like -Users-me-code-myproject
    return folder.strip("-").split("-")[-1] or folder


def longest_streak(days):
    if not days:
        return 0, None, None
    days = sorted(days)
    best = (1, days[0], days[0])
    start = prev = days[0]
    run = 1
    for d in days[1:]:
        if d - prev == timedelta(days=1):
            run += 1
        else:
            run, start = 1, d
        if run > best[0]:
            best = (run, start, d)
        prev = d
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", default=str(date.today().year),
                    help="year (e.g. 2026) or 'all'")
    ap.add_argument("--projects-dir", default=str(Path.home() / ".claude" / "projects"))
    ap.add_argument("--out", default="stats.json")
    ap.add_argument("--no-samples", action="store_true")
    args = ap.parse_args()

    root = Path(os.path.expanduser(args.projects_dir))
    if not root.exists():
        sys.exit(f"Kein Verlauf gefunden unter {root}")
    year = None if args.year == "all" else int(args.year)

    prompts = 0
    sessions = set()
    session_days = defaultdict(set)
    session_stamps = defaultdict(list)
    active_days = Counter()
    hours = Counter()
    weekdays = Counter()
    tools = Counter()
    models = Counter()
    projects = Counter()
    tokens = Counter()
    seen_msg_ids = set()
    samples = []
    late_night = 0
    longest_prompt = 0
    first_ts = last_ts = None

    for f in root.rglob("*.jsonl"):
        folder = f.relative_to(root).parts[0]
        try:
            lines = f.open(encoding="utf-8", errors="replace")
        except OSError:
            continue
        with lines:
            for line in lines:
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("type") not in ("user", "assistant"):
                    continue
                ts = parse_ts(rec.get("timestamp"))
                if ts is None or (year and ts.year != year):
                    continue
                sid = rec.get("sessionId") or f.stem
                msg = rec.get("message") or {}
                proj = project_name(rec.get("cwd"), folder)

                session_stamps[sid].append(ts)
                first_ts = ts if not first_ts or ts < first_ts else first_ts
                last_ts = ts if not last_ts or ts > last_ts else last_ts

                if rec["type"] == "user":
                    if rec.get("isMeta") or rec.get("isSidechain") or not is_human(rec):
                        continue
                    text = prompt_text(msg)
                    if text is None:
                        continue
                    prompts += 1
                    sessions.add(sid)
                    day = ts.date()
                    active_days[day] += 1
                    hours[ts.hour] += 1
                    weekdays[ts.weekday()] += 1
                    projects[proj] += 1
                    if 0 <= ts.hour < 5:
                        late_night += 1
                    longest_prompt = max(longest_prompt, len(text))
                    if not args.no_samples:
                        clean = re.sub(r"\s+", " ", text)[:160]
                        samples.append((ts.isoformat(), proj, clean))
                else:
                    key = msg.get("id") or rec.get("requestId") or rec.get("uuid")
                    first_time = key not in seen_msg_ids
                    seen_msg_ids.add(key)
                    if first_time:
                        model = msg.get("model")
                        if model and model != "<synthetic>":
                            models[model] += 1
                        usage = msg.get("usage") or {}
                        for k in ("input_tokens", "output_tokens",
                                  "cache_creation_input_tokens", "cache_read_input_tokens"):
                            v = usage.get(k)
                            if isinstance(v, int):
                                tokens[k] += v
                    for c in msg.get("content") or []:
                        if isinstance(c, dict) and c.get("type") == "tool_use":
                            tools[tool_label(c.get("name", "?"))] += 1

    if prompts == 0:
        sys.exit("Keine Prompts im gewählten Zeitraum gefunden.")

    streak, s_start, s_end = longest_streak(list(active_days))
    durations = [longest_block(st).total_seconds() / 3600 for st in session_stamps.values()]
    longest_session = max(durations) if durations else 0
    busiest_day, busiest_count = active_days.most_common(1)[0]
    total_tokens = sum(tokens.values())

    # evenly spread prompt samples across the year (max 80)
    samples.sort()
    if len(samples) > 80:
        step = len(samples) / 80
        samples = [samples[int(i * step)] for i in range(80)]

    stats = {
        "period": "Alle Jahre" if year is None else str(year),
        "first_activity": first_ts.date().isoformat() if first_ts else None,
        "last_activity": last_ts.date().isoformat() if last_ts else None,
        "prompts": prompts,
        "sessions": len(sessions),
        "active_days": len(active_days),
        "projects_count": len(projects),
        "tokens": {**tokens, "total": total_tokens},
        "tool_calls": sum(tools.values()),
        "top_tools": tools.most_common(8),
        "top_models": models.most_common(5),
        "top_projects": projects.most_common(6),
        "hour_histogram": [hours.get(h, 0) for h in range(24)],
        "weekday_histogram": [[WEEKDAYS[d], weekdays.get(d, 0)] for d in range(7)],
        "peak_hour": max(range(24), key=lambda h: hours.get(h, 0)),
        "late_night_prompts": late_night,
        "longest_streak_days": streak,
        "longest_streak_range": [s_start.isoformat(), s_end.isoformat()] if s_start else None,
        "busiest_day": busiest_day.isoformat(),
        "busiest_day_prompts": busiest_count,
        "longest_session_hours": round(longest_session, 1),
        "longest_prompt_chars": longest_prompt,
        "daily_counts": {d.isoformat(): n for d, n in sorted(active_days.items())},
        "prompt_samples": [{"time": t, "project": p, "text": x} for t, p, x in samples],
    }
    Path(args.out).write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK: {prompts} Prompts, {len(sessions)} Sessions, {len(active_days)} aktive Tage "
          f"-> {args.out}")


if __name__ == "__main__":
    main()

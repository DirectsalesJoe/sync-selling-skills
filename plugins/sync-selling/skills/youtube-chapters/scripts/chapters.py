#!/usr/bin/env python3
"""YouTube chapters for a finished video, with every time read off the words that are said.

  words  <video> [--out DIR] [--language en]   listen to the finished video on this computer and write
                                                DIR/words.json. Skip it if the video editor's check
                                                already left <work folder>/check/words.json
  lines  <words.json>                           the transcript by sentence, each with its time, to read
  find   <words.json> <chapters.txt>            turn "first words | Chapter title" lines into a timed block
  check  <block.txt> --duration SECONDS         check a chapter block you already have

chapters.txt holds one chapter a line: the first few words said where the chapter starts, a bar,
then the chapter's title. The first line has no words before the bar and starts at 0:00:

    | Why most quotes go quiet
    first is the | 1. Ask what happens if they do nothing
    next is the root | 2. Find the real cause

YouTube's rules for chapters: the first one at 0:00, at least three of them, each at least 10
seconds long, times rising. A list that breaks one of these shows no chapters at all and gives no
warning, so `find` and `check` stop with an error when one is broken.

Nothing is uploaded. The listening is done by the video editor's own transcriber.
"""
import json
import re
import subprocess
import sys
from pathlib import Path


def norm(t):
    return re.sub(r"[^a-z0-9']", "", (t or "").lower().replace("’", "'"))


def load_words(path):
    """Words and their start times, from the video editor's words.json or any list shaped like it."""
    d = json.load(open(path, encoding="utf-8"))
    ws = d.get("words", d) if isinstance(d, dict) else d
    out = []
    for w in ws:
        text = w.get("w", w.get("text", w.get("word", "")))
        start = w.get("s", w.get("start"))
        if text and start is not None:
            out.append((text.strip(), float(start)))
    dur = d.get("duration") if isinstance(d, dict) else None
    return out, dur


def stamp(t):
    t = int(t)
    h, m, s = t // 3600, (t % 3600) // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def secs(s):
    parts = [int(p) for p in s.split(":")]
    return sum(p * 60 ** i for i, p in enumerate(reversed(parts)))


def problems(entries, duration=None):
    """entries is [(seconds, title)]. Returns what YouTube would reject, in plain words."""
    bad = []
    if not entries or entries[0][0] != 0:
        bad.append("the first chapter must start at 0:00")
    if len(entries) < 3:
        bad.append(f"YouTube needs at least three chapters, and this has {len(entries)}")
    for (a, ta), (b, tb) in zip(entries, entries[1:]):
        if b <= a:
            bad.append(f"times must rise: {stamp(b)} {tb} comes after {stamp(a)} {ta}")
        elif b - a < 10:
            bad.append(f'"{ta}" runs {b - a:.0f} seconds, and every chapter needs at least 10')
    if duration and entries and duration - entries[-1][0] < 10:
        bad.append(f"the last chapter starts under 10 seconds before the video ends at {stamp(duration)}")
    for _, t in entries:
        if len(t) > 100:
            bad.append(f"a title is over 100 characters: {t[:40]}...")
        if not t:
            bad.append("a chapter has no title")
    return bad


def cmd_words(video, out, language):
    video = Path(video).expanduser()
    if not video.exists():
        sys.exit(f"Can't find the video at {video}")
    out = Path(out).expanduser() if out else video.with_name(video.stem + "-chapters")
    here = Path(__file__).resolve()
    transcribe = next((p for p in (here.parents[2] / "video-editor" / "scripts" / "transcribe.py",
                                   here.parent / "transcribe.py") if p.exists()), None)
    if transcribe is None:
        sys.exit("This uses the video editor skill to listen to the video, and it isn't beside this skill. "
                 "Download the video-editor folder from the same place as this one, into the same parent folder, "
                 "and run its setup.py once.")
    cmd = [sys.executable, str(transcribe), str(video), str(out), "--check"]
    if language:
        cmd += ["--language", language]
    if subprocess.call(cmd) != 0:
        sys.exit(1)
    print(out / "words.json")


def cmd_lines(path):
    ws, _ = load_words(path)
    line, t0 = [], None
    for k, (text, s) in enumerate(ws):
        if t0 is None:
            t0 = s
        line.append(text)
        pause = ws[k + 1][1] - s > 1.2 if k + 1 < len(ws) else True
        if (text.endswith((".", "?", "!")) and len(line) > 3) or len(line) >= 30 or (pause and len(line) > 3):
            print(stamp(t0), " ".join(line))
            line, t0 = [], None
    if line:
        print(stamp(t0), " ".join(line))


def cmd_find(path, spec, duration=None):
    ws, dur = load_words(path)
    duration = duration or dur or (ws[-1][1] if ws else None)
    keys = [norm(t) for t, _ in ws]
    entries, after, missing = [], -1.0, []
    for raw in Path(spec).read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        phrase, _, title = raw.partition("|")
        phrase, title = phrase.strip(), title.strip()
        if not phrase:
            entries.append((0, title))
            after = 0
            continue
        p = [norm(x) for x in phrase.split() if norm(x)]
        hit = None
        for i in range(len(keys) - len(p) + 1):
            if ws[i][1] > after and keys[i:i + len(p)] == p:
                hit = ws[i][1]
                break
        if hit is None:
            missing.append(phrase)
            continue
        entries.append((int(hit), title))
        after = hit
    for t, title in entries:
        print(f"{stamp(t)} {title}")
    for m in missing:
        print(f'NOT FOUND after the chapter before it: "{m}". Copy the words exactly from the `lines` output.', file=sys.stderr)
    bad = problems(entries, duration)
    for b in bad:
        print(f"PROBLEM: {b}", file=sys.stderr)
    sys.exit(1 if bad or missing else 0)


def cmd_check(block, duration):
    entries = []
    for raw in Path(block).read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*((?:\d+:)?\d+:\d{2})\s+(.+)", raw)
        if m:
            entries.append((secs(m.group(1)), m.group(2).strip()))
    bad = problems(entries, duration)
    print("\n".join(f"PROBLEM: {b}" for b in bad) or f"{len(entries)} chapters, all inside YouTube's rules")
    sys.exit(1 if bad else 0)


def take(args, flag, cast=str):
    if flag in args:
        i = args.index(flag)
        if i + 1 >= len(args):
            sys.exit(f"{flag} needs a value after it")
        value = cast(args[i + 1])
        del args[i:i + 2]
        return value
    return None


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    dur, out, language = take(a, "--duration", float), take(a, "--out"), take(a, "--language")
    mode, rest = a[0], a[1:]
    need = {"words": 1, "lines": 1, "find": 2, "check": 1}
    if mode not in need or len(rest) < need[mode]:
        print(__doc__)
        sys.exit(2)
    if mode == "words":
        cmd_words(rest[0], out, language)
    elif mode == "lines":
        cmd_lines(rest[0])
    elif mode == "find":
        cmd_find(rest[0], rest[1], dur)
    else:
        cmd_check(rest[0], dur)

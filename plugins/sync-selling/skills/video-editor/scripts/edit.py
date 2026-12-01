#!/usr/bin/env python3
"""Step 2: cut the recording to the plan, tighten the pauses, add captions, level the sound.

    python3 edit.py <video> <work folder> [--captions] [--accent "#FFD400"] [--out <file.mp4>]
                    [--punch] [--vertical] [--title "..."] [--music <file>] [--clean-voice] [--speed 1.1]

It reads words.json and plan.json from the work folder (transcribe.py wrote both) and writes:
  final.mp4        the finished video
  check.jpg        four frames from it, to look at before saying it's done
  edit-report.md   what was cut, how long it is now, and the sound level
  cut_words.json   the words on the finished video's timeline

What it does, in order:
  1. Keeps only the words inside the plan's "keep" entries.
  2. Finds where the sound really starts and stops around each kept run, so no word is clipped.
  3. Shortens any pause longer than --tighten seconds between kept words.
  4. With --captions, burns in captions a few words at a time, with the word being said in the
     accent colour and a small pop as each caption appears.
  5. Sets the loudness to -14 LUFS with one flat volume change, which is what YouTube and the
     social apps expect, and never lets a peak clip.

Everything below is off unless it's asked for, so a plain run is still straight cuts:
  --punch        hides the jump at a cut with a small zoom that changes at each new sentence
  --vertical     crops a wide recording to a tall one, 1080 by 1920
  --title        puts opening words on screen for the first few seconds
  --music        lays a music file under the voice at one flat level
  --clean-voice  takes out low rumble and hiss and evens out the voice
  --speed        plays the finished video a little faster, voice pitch unchanged
  "moves" in plan.json: a transition at a join (dissolve, dip, slide, wipe, whip, zoom), a punch
  in on one line, a slow push in, or a heading on screen. references/transitions.md has the list.

The recording itself is never changed. Run it again with different options as often as you like.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env  # noqa: E402

_env.hop()

import argparse  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
from fractions import Fraction  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("work")
ap.add_argument("--plan", help="the plan to cut to (default: plan.json in the work folder)")
ap.add_argument("--out", help="where to write the finished video (default: final.mp4 in the work folder)")
ap.add_argument("--captions", action="store_true", help="burn captions into the picture")
ap.add_argument("--accent", default="#FFD400", help="the colour of the word being said, as a hex code")
ap.add_argument("--caption-y", type=float, help="how far down the frame the captions sit, 0 (top) to 1 (bottom)")
ap.add_argument("--caption-words", type=int, help="the most words in one caption")
ap.add_argument("--caption-size", type=float, default=1.0, help="1.0 is the normal size; 1.2 is a fifth bigger")
ap.add_argument("--font-file", help="a .ttf or .otf font to use in place of the plain one")
ap.add_argument("--font-name", help="that font's family name, as the font itself reports it")
ap.add_argument("--no-pop", action="store_true", help="captions appear with no pop")
ap.add_argument("--tighten", type=float, default=0.5, help="pauses longer than this many seconds are shortened")
ap.add_argument("--lead", type=float, default=0.08, help="seconds kept before the first sound of each piece")
ap.add_argument("--tail", type=float, default=0.12, help="seconds kept after the last sound of each piece")
ap.add_argument("--loudness", type=float, default=-14.0, help="target loudness in LUFS")
ap.add_argument("--no-loudness", action="store_true", help="leave the volume as recorded")
ap.add_argument("--max-side", type=int, default=1080, help="shrink the picture if its short side is bigger than this")
ap.add_argument("--crf", type=int, default=18, help="picture quality: lower is better and bigger; 18 is very good")
ap.add_argument("--keep-parts", action="store_true", help="keep the temporary pieces, for fault finding")
ap.add_argument("--punch", action="store_true", help="hide jump cuts: zoom in a little, or back out, at each new sentence after a cut")
ap.add_argument("--punch-zoom", type=float, default=1.1, help="how far a punch zooms in; 1.1 is 10 percent")
ap.add_argument("--punch-y", type=float, default=0.35, help="where a zoom holds on to, 0 (top of frame) to 1 (bottom); the eyes are usually about 0.35")
ap.add_argument("--vertical", action="store_true", help="crop a wide recording to a tall 9:16 one")
ap.add_argument("--crop-x", type=float, default=0.5, help="with --vertical: where the tall crop sits across the wide frame, 0 (left) to 1 (right)")
ap.add_argument("--title", help="opening words on screen")
ap.add_argument("--title-seconds", type=float, default=3.0, help="how long the opening words stay up")
ap.add_argument("--title-y", type=float, help="how far down the frame the top of the opening words and headings sits, 0 (top) to 1 (bottom)")
ap.add_argument("--music", help="a music file to lay under the voice")
ap.add_argument("--music-under", type=float, default=22.0, help="how far under the voice the music sits, in LU")
ap.add_argument("--clean-voice", action="store_true", help="take out low rumble and hiss, and even out the voice")
ap.add_argument("--speed", type=float, default=1.0, help="play the finished video faster or slower, 0.8 to 1.5")
a = ap.parse_args()

src = Path(a.src).expanduser().resolve()
work = Path(a.work).expanduser().resolve()
if not src.exists():
    sys.exit(f"Can't find the recording at {src}")
for need in ("words.json",):
    if not (work / need).exists():
        sys.exit(f"{work / need} is missing. Run transcribe.py first.")
plan_path = Path(a.plan).expanduser().resolve() if a.plan else work / "plan.json"
if not plan_path.exists():
    sys.exit(f"Can't find the plan at {plan_path}")
out = Path(a.out).expanduser().resolve() if a.out else work / "final.mp4"
cfg = _env.config()
FF = cfg["ffmpeg"]
if a.captions and not cfg.get("captions"):
    sys.exit("This copy of ffmpeg can't burn in captions. Run setup.py again and follow what it says, "
             "or run this without --captions.")
if not re.fullmatch(r"#?[0-9a-fA-F]{6}", a.accent):
    sys.exit('--accent needs a six-figure hex colour, like "#FFD400"')
if not 0.8 <= a.speed <= 1.5:
    sys.exit("--speed needs a number from 0.8 to 1.5. 1.1 is a tenth faster.")
if not 1.0 < a.punch_zoom <= 1.5:
    sys.exit("--punch-zoom needs a number above 1 and no more than 1.5. 1.1 is the usual.")
music = None
if a.music:
    music = Path(a.music).expanduser().resolve()
    if not music.exists():
        sys.exit(f"Can't find the music at {music}")

# A transition's name here, the name ffmpeg knows it by, and how long it runs unless the plan says.
TRANSITIONS = {"dissolve": ("fade", 0.4), "dip-black": ("fadeblack", 0.5), "dip-white": ("fadewhite", 0.5),
               "slide-left": ("slideleft", 0.3), "slide-right": ("slideright", 0.3), "slide-up": ("slideup", 0.3),
               "wipe": ("wipeleft", 0.35), "whip": ("hblur", 0.25), "zoom": ("zoomin", 0.3)}
OTHER_MOVES = ("punch", "wide", "push", "heading")

words = json.load(open(work / "words.json", encoding="utf-8"))["words"]
plan_all = json.load(open(plan_path, encoding="utf-8"))
plan = plan_all.get("keep") or []
cuts = plan_all.get("cut") or []
moves = plan_all.get("moves") or []
for m in moves:
    if not isinstance(m, dict) or "at" not in m or m.get("type") not in list(TRANSITIONS) + list(OTHER_MOVES):
        sys.exit(f'A "moves" entry in the plan needs "at" (a second in the recording) and a "type" from this list: '
                 f'{", ".join(list(TRANSITIONS) + list(OTHER_MOVES))}. This one doesn\'t: {json.dumps(m)}')
    if m["type"] == "heading" and not str(m.get("text", "")).strip():
        sys.exit(f'A heading in "moves" needs "text": {json.dumps(m)}')
if (a.title or any(m["type"] == "heading" for m in moves)) and not cfg.get("captions"):
    sys.exit("This copy of ffmpeg can't put words on the picture. Run setup.py again and follow what it says, "
             "or run this without --title and without headings in the plan.")
spans = sorted((float(p["start"]), float(p["end"])) if isinstance(p, dict) else (float(p[0]), float(p[1])) for p in plan)
if not spans:
    sys.exit('The plan keeps nothing. Add at least one entry to "keep" in plan.json.')

# ---------------------------------------------------------------- the recording's shape
shape = _env.probe(src)
if not shape["video"]:
    sys.exit("That file has no picture in it. This edits video recordings.")
if not shape["audio"]:
    sys.exit("That file has no sound in it, so there's nothing to cut by.")
rate = Fraction(shape["fps"] or 30).limit_denominator(1001)
hdr = shape["hdr"]

STANDARD = [Fraction(24000, 1001), Fraction(24), Fraction(25), Fraction(30000, 1001), Fraction(30),
            Fraction(50), Fraction(60000, 1001), Fraction(60)]
fps = min(STANDARD, key=lambda f: abs(float(f) - float(rate)))
if abs(float(fps) - float(rate)) / float(rate) > 0.03:
    fps = Fraction(round(float(rate) * 100), 100)
if fps > 60:
    fps = Fraction(60)
FPS = float(fps)
FPS_ARG = f"{fps.numerator}/{fps.denominator}"

png = subprocess.run([FF, "-v", "error", "-i", str(src), "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                     capture_output=True).stdout
if len(png) < 24:
    sys.exit("Couldn't read a frame from that recording. Is it a video file?")
W, H = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
# BW by BH is the part of the frame that's used: all of it, or a tall slice of a wide recording.
vertical = bool(a.vertical and W > H)
if a.vertical and not vertical:
    print("That recording is already tall, so --vertical has nothing to crop.", flush=True)
if vertical:
    BW, BH = int(H * 9 / 16) // 2 * 2, H
    BX = int(round((W - BW) * min(max(a.crop_x, 0.0), 1.0)))
    OW, OH = 1080, 1920
else:
    BW, BH, BX = W, H, 0
    short = min(W, H)
    scale = a.max_side / short if short > a.max_side else 1.0
    OW, OH = int(round(W * scale / 2) * 2), int(round(H * scale / 2) * 2)

# ---------------------------------------------------------------- where the sound is
HOP = 0.01
x = _env.read_audio(src)
duration = len(x) / 16000.0
n = len(x) // 160
db = 20 * np.log10(np.sqrt((x[: n * 160].reshape(n, 160) ** 2).mean(axis=1)) + 1e-9)
speech, floor = float(np.percentile(db, 95)), float(np.percentile(db, 10))
THR = min(floor + 0.3 * (speech - floor), speech - 12)
quiet = db < THR


def quiet_after(t, limit):
    """The first moment at or after t where it has gone quiet (three frames running), up to limit."""
    i, end = max(0, int(t / HOP)), min(n - 3, int(limit / HOP))
    while i <= end:
        if quiet[i] and quiet[i + 1] and quiet[i + 2]:
            return i * HOP
        i += 1
    return None


def quiet_before(t, limit):
    """The last moment at or before t where it was still quiet (three frames running), back to limit."""
    i, start = min(n - 1, int(t / HOP)), max(2, int(limit / HOP))
    while i >= start:
        if quiet[i] and quiet[i - 1] and quiet[i - 2]:
            return (i + 1) * HOP
        i -= 1
    return None


# ---------------------------------------------------------------- which words stay, and the pieces
def kept(w):
    mid = (w["s"] + w["e"]) / 2
    return any(s - 0.01 <= mid <= e + 0.01 for s, e in spans)


keep = [kept(w) for w in words]


def norm(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


# "cut" entries name a phrase to take out, by its words. Find each one in the recording.
letters = [norm(w["w"]) for w in words]
blob = "".join(letters)
word_at, pos = {}, 0            # where each word starts in the run of letters
for i, t in enumerate(letters):
    if t:
        word_at[pos] = i
    pos += len(t)
ends = {p + len(letters[i]): i for p, i in word_at.items()}
for c in cuts:
    text, near = (c.get("text", ""), c.get("near")) if isinstance(c, dict) else (str(c), None)
    want = norm(text)
    if not want:
        continue
    hits, at = [], blob.find(want)
    while at != -1:
        if at in word_at and at + len(want) in ends:
            hits.append((word_at[at], ends[at + len(want)]))
        at = blob.find(want, at + 1)
    if not hits:
        sys.exit(f'A "cut" entry in the plan isn\'t in the recording, word for word: "{text}". '
                 "Copy the words exactly from transcript.md.")
    if len(hits) > 1 and near is None:
        times = ", ".join(f"{words[h[0]]['s']:.1f}" for h in hits)
        sys.exit(f'"{text}" is said {len(hits)} times, at {times} seconds. Add "near": <seconds> to that cut entry '
                 "to say which one comes out.")
    first, last = min(hits, key=lambda h: abs(words[h[0]]["s"] - float(near))) if near is not None else hits[0]
    for i in range(first, last + 1):
        keep[i] = False
if not any(keep):
    sys.exit("No words fall inside the plan's times. Check the start and end times in plan.json against transcript.md.")


def word_at_or_after(t):
    """The first kept word that starts at or after second t of the recording."""
    return next((i for i, w in enumerate(words) if keep[i] and w["s"] >= t - 0.05), None)


for m in moves:
    m["word"] = word_at_or_after(float(m["at"]))
    if m["word"] is None:
        sys.exit(f'A "moves" entry is set after the last kept word, at {m["at"]} seconds: {json.dumps(m)}')
split_at = {m["word"] for m in moves if m["type"] != "heading"}

runs, cur = [], []
for i, w in enumerate(words):
    if not keep[i]:
        if cur:
            runs.append(cur)
        cur = []
        continue
    if cur and (i in split_at or w["s"] - words[cur[-1]]["e"] > a.tighten):
        runs.append(cur)
        cur = []
    cur.append(i)
if cur:
    runs.append(cur)

pauses = [(words[b[0]]["s"] - words[a_[-1]]["e"]) for a_, b in zip(runs, runs[1:]) if b[0] == a_[-1] + 1]



def unbroken(i):
    """True when kept word i follows the kept word before it with no pause worth shortening."""
    return i > 0 and keep[i - 1] and words[i]["s"] - words[i - 1]["e"] <= a.tighten


pieces = []
for r in runs:
    first, last = words[r[0]], words[r[-1]]
    lo = words[r[0] - 1]["e"] + 0.02 if r[0] > 0 else 0.0
    hi = words[r[-1] + 1]["s"] - 0.02 if r[-1] + 1 < len(words) else duration
    lo, hi = min(lo, first["s"]), max(hi, last["e"])
    q = quiet_before(first["s"] + 0.05, max(lo, first["s"] - 0.3))
    start = max((min(q, first["s"]) if q is not None else first["s"]) - a.lead, lo, 0.0)
    q = quiet_after(last["e"] - 0.05, min(hi, last["e"] + 0.3))
    end = min((max(q, last["e"]) if q is not None else last["e"]) + a.tail, hi, duration)
    # a piece that a move starts in the middle of unbroken speech meets its neighbour exactly
    if r[0] in split_at and unbroken(r[0]):
        start = (words[r[0] - 1]["e"] + first["s"]) / 2
    if r[-1] + 1 in split_at and unbroken(r[-1] + 1):
        end = (last["e"] + words[r[-1] + 1]["s"]) / 2
    if end - start > 0.05:
        pieces.append([start, end, r[0]])
pieces.sort()
merged = [pieces[0]]
for s, e, w0 in pieces[1:]:
    if s - merged[-1][1] < 0.04 and w0 not in split_at:
        merged[-1][1] = max(merged[-1][1], e)
    else:
        merged.append([s, e, w0])

# snap every piece to whole frames, so sound and picture stay the same length
segs, last_f = [], 0
for s, e, w0 in merged:
    sf, ef = max(last_f, int(round(s * FPS))), int(round(e * FPS))
    if ef - sf < 2:
        continue
    segs.append({"f0": sf, "n": ef - sf, "start": sf / FPS, "dur": (ef - sf) / FPS, "word": w0})
    last_f = ef
if not segs:
    sys.exit("Nothing was left to keep after the cut. Check plan.json.")
offset = 0.0
for g in segs:
    g["offset"] = offset
    offset += g["dur"]
total = offset

cut_words = []
for i, w in enumerate(words):
    if not keep[i]:
        continue
    mid = (w["s"] + w["e"]) / 2
    g = next((g for g in segs if g["start"] - 0.02 <= mid <= g["start"] + g["dur"] + 0.02), None)
    if g is None:
        continue
    s = g["offset"] + min(max(w["s"] - g["start"], 0.0), g["dur"])
    e = g["offset"] + min(max(w["e"] - g["start"], 0.0), g["dur"])
    if cut_words and s < cut_words[-1]["s"] + 0.01:
        s = cut_words[-1]["s"] + 0.01
    cut_words.append({"w": w["w"], "s": round(s, 3), "e": round(max(e, s + 0.01), 3), "i": i})
out_time = {w.pop("i"): w["s"] for w in cut_words}      # recording word number -> its second in the finished video
json.dump({"duration": total, "words": cut_words}, open(work / "cut_words.json", "w", encoding="utf-8"), indent=1)

# ---------------------------------------------------------------- the moves: transitions, punches, pushes
notes = []                      # anything a move couldn't do, for the report
seg_of = {g["word"]: k for k, g in enumerate(segs)}
for g in segs:
    g.update(zoom=1.0, push=None, trans=None, head=0, tail=0)
by_seg = {}
for m in moves:
    if m["type"] == "heading":
        continue
    k = seg_of.get(m["word"])
    if k is None:
        k = next((j for j, g in enumerate(segs) if g["word"] > m["word"]), len(segs)) - 1
    by_seg.setdefault(max(k, 0), []).append(m)

zoom, since = 1.0, 0.0
for k, g in enumerate(segs):
    explicit = False
    for m in by_seg.get(k, []):
        t = m["type"]
        if t == "punch":
            zoom, explicit = float(m.get("zoom", a.punch_zoom)), True
        elif t == "wide":
            zoom, explicit = 1.0, True
        elif t == "push":
            g["push"] = (min(max(float(m.get("amount", 0.06)), 0.01), 0.3),
                         min(float(m.get("seconds", g["dur"])), g["dur"]))
        elif k == 0:
            notes.append(f"The {t} at {m['at']} seconds was left out, because it's at the very start of the video.")
        else:
            g["trans"] = (t, float(m.get("seconds", TRANSITIONS[t][1])))
    if a.punch and not explicit and k > 0 and g["offset"] - since >= 2.0:
        # only where a new thought starts: after a full stop, a real pause, or something that was cut out
        j = g["word"]
        before = next((i for i in range(j - 1, -1, -1) if keep[i]), None)
        if before is not None and (words[before]["w"][-1:] in ".?!" or before != j - 1
                                   or words[j]["s"] - words[before]["e"] >= 0.6):
            zoom, explicit = (a.punch_zoom if zoom == 1.0 else 1.0), True
    if explicit:
        since = g["offset"]
    g["zoom"] = zoom

# A transition borrows the same number of frames from the piece before it and the piece after it,
# so the sound doesn't move. The picture runs on a few frames past each cut to cover the overlap.
for k, g in enumerate(segs):
    if not g["trans"]:
        continue
    t, secs = g["trans"]
    prev = segs[k - 1]
    h = int(round(secs * FPS / 2))
    h = min(h, (g["n"] - 2) // 2, prev["n"] - prev["head"] - 2, g["f0"],
            int(duration * FPS) - (prev["f0"] + prev["n"]))
    if h < 2:
        notes.append(f"The {t} at {g['start']:.1f} seconds became a straight cut, because the pieces either side are too short for it.")
        g["trans"] = None
        continue
    if 2 * h / FPS < secs - 0.05:
        notes.append(f"The {t} at {g['start']:.1f} seconds runs {2 * h / FPS:.2f} seconds, shorter than asked, to fit the pieces either side.")
    g["head"], prev["tail"], g["trans"] = h, h, (t, 2 * h / FPS)


def look(g):
    """The filters that turn the recording's frames into one piece's picture, before any words go on."""
    vf = []
    if vertical:
        vf.append(f"crop={BW}:{BH}:{BX}:0")
    if g["zoom"] > 1.0:
        z = g["zoom"]
        vf.append(f"crop=trunc(iw/{z:.4f}/2)*2:trunc(ih/{z:.4f}/2)*2:(iw-ow)/2:(ih-oh)*{a.punch_y:.3f}")
    vf.append(f"scale={OW}:{OH}")
    if g["push"]:
        amount, secs = g["push"]
        grow = f"(1+{amount:.4f}*min(t/{secs:.4f}\\,1))"
        vf += [f"scale=w='trunc({OW}*{grow}/2)*2':h='trunc({OH}*{grow}/2)*2':eval=frame",
               f"crop={OW}:{OH}:(iw-{OW})/2:(ih-{OH})*{a.punch_y:.3f}"]
    vf += [f"fps={FPS_ARG}", "format=yuv420p", "setsar=1"]
    return vf


# ---------------------------------------------------------------- words on screen
portrait = OH > OW
vf_caption = None
headings = [m for m in moves if m["type"] == "heading"]
font_name, bold, events, extra_styles = "Arial", -1, [], ""
if a.captions or a.title or headings:
    def find_font():
        if a.font_file:
            p = Path(a.font_file).expanduser()
            if not p.exists():
                sys.exit(f"Can't find the font at {p}")
            if not a.font_name:
                sys.exit("--font-file needs --font-name too: the family name the font reports, like \"Georgia\"")
            return p, a.font_name, 0
        if sys.platform == "darwin":
            cands = [("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "Arial"),
                     ("/Library/Fonts/Arial Bold.ttf", "Arial"),
                     ("/System/Library/Fonts/Supplemental/Verdana Bold.ttf", "Verdana")]
        elif os.name == "nt":
            win = os.environ.get("WINDIR", r"C:\Windows")
            cands = [(win + r"\Fonts\arialbd.ttf", "Arial"), (win + r"\Fonts\segoeuib.ttf", "Segoe UI")]
        else:
            cands = [("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVu Sans"),
                     ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "Liberation Sans"),
                     ("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", "DejaVu Sans"),
                     ("/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf", "Liberation Sans")]
        for path, name in cands:
            if Path(path).exists():
                return Path(path), name, -1
        return None, "Arial", -1

    font_path, font_name, bold = find_font()
    fonts = work / "fonts"
    if fonts.exists():
        shutil.rmtree(fonts)
    fonts.mkdir()
    if font_path:
        shutil.copy(font_path, fonts / font_path.name)

    def ts(t):
        cs = int(round(max(t, 0.0) * 100))
        return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"

    size = round((OW * 0.075 if portrait else OH * 0.062) * a.caption_size)
    big = round(size * 1.15)
    # a tall video keeps words out of the top 15 percent, which the feeds crop off
    top_y = round(OH * (a.title_y if a.title_y is not None else (0.17 if portrait else 0.07)))

    def wrap(text, per_line):
        lines, cur = [], ""
        for word in re.sub(r"[{}\\]", "", text).split():
            if cur and len(cur) + 1 + len(word) > per_line:
                lines.append(cur)
                cur = word
            else:
                cur = (cur + " " + word).strip()
        return "\\N".join(lines + [cur]) if cur else ""

    per_line = max(10, int((OW * 0.86) / (big * 0.56)))
    shown = []
    if a.title:
        shown.append((0.0, min(a.title_seconds, total), a.title))
    for m in headings:
        t0 = out_time.get(m["word"], 0.0)
        shown.append((t0, min(t0 + float(m.get("seconds", 2.5)), total), str(m["text"])))
    for t0, t1, text in shown:
        events.append(f"Dialogue: 1,{ts(t0)},{ts(t1)},Title,,0,0,0,,{{\\an8\\pos({OW // 2},{top_y})\\fad(120,200)}}{wrap(text, per_line)}")
    extra_styles = (f"Style: Title,{font_name},{big},&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,{bold},0,0,0,100,100,0,0,1,"
                    f"{max(2, round(big * 0.08))},{max(1, round(big * 0.03))},8,40,40,40,1\n")

if a.captions:
    y = round(OH * (a.caption_y if a.caption_y is not None else (0.72 if portrait else 0.86)))
    max_words = a.caption_words or (3 if portrait else 5)
    max_chars = max(10, int((OW * 0.86) / (size * 0.56)))
    hexc = a.accent.lstrip("#")
    accent = f"&H{hexc[4:6]}{hexc[2:4]}{hexc[0:2]}&".upper()

    chunks, cur = [], []
    for w in cut_words:
        text = " ".join(c["w"] for c in cur + [w])
        if cur and (len(cur) >= max_words or len(text) > max_chars or w["s"] - cur[-1]["e"] > 0.35
                    or cur[-1]["w"][-1:] in ".,!?;:"):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)

    def show(w):
        t = re.sub(r"[{}\\]", "", w["w"]).rstrip(".,;:")
        return t or w["w"]

    for ci, c in enumerate(chunks):
        c_end = min(chunks[ci + 1][0]["s"], c[-1]["e"] + 0.6) if ci + 1 < len(chunks) else min(c[-1]["e"] + 0.4, total)
        shown = False
        for j, w in enumerate(c):
            s = w["s"]
            e = c[j + 1]["s"] if j + 1 < len(c) else c_end
            if e - s < 0.02:
                continue
            head = f"\\an5\\pos({OW // 2},{y})"
            first, shown = not shown, True
            if first and not a.no_pop:
                head += "\\fscx86\\fscy86\\t(0,90,\\fscx100\\fscy100)"
            parts = [f"{{\\1c{accent}}}{show(x)}{{\\1c&HFFFFFF&}}" if k == j else show(x) for k, x in enumerate(c)]
            events.append(f"Dialogue: 0,{ts(s)},{ts(e)},Cap,,0,0,0,,{{{head}}}{' '.join(parts)}")

if events:
    size = round((OW * 0.075 if portrait else OH * 0.062) * a.caption_size)
    ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {OW}
PlayResY: {OH}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font_name},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,{bold},0,0,0,100,100,0,0,1,{max(2, round(size * 0.08))},{max(1, round(size * 0.03))},5,40,40,40,1
{extra_styles}
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(events) + "\n"
    (work / "captions.ass").write_text(ass, encoding="utf-8")
    vf_caption = "subtitles=captions.ass:fontsdir=fonts"

# ---------------------------------------------------------------- cut the pieces
parts = work / "parts"
if parts.exists():
    shutil.rmtree(parts)
parts.mkdir()
def length(t):
    return f"{t:.1f} seconds" if t < 120 else f"{t / 60:.1f} minutes"


def words_on(offset):
    """Burn the words in at the right moment: move the piece to its place in the video, draw, move it back."""
    return [f"setpts=PTS+{offset:.6f}/TB", vf_caption, "setpts=PTS-STARTPTS"] if vf_caption else []


ENC = ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(a.crf), "-pix_fmt", "yuv420p", "-r", FPS_ARG]
n_trans = sum(1 for g in segs if g["trans"])
print(f"Cutting it into {len(segs)} pieces: {length(duration)} down to {length(total)}"
      + (f", with {n_trans} transitions" if n_trans else "") + "...", flush=True)
# The sound is cut wherever the recording was cut. Pieces that sit side by side in the recording
# (a move in the middle of unbroken speech) keep their sound in one length, so nothing is heard there.
sound, audio_list = [], []
for g in segs:
    if sound and sound[-1]["f0"] + sound[-1]["n"] == g["f0"]:
        sound[-1]["n"] += g["n"]
    else:
        sound.append({"f0": g["f0"], "n": g["n"]})
for k, g in enumerate(sound):
    start, dur = g["f0"] / FPS, g["n"] / FPS
    fade = min(0.012, dur / 4)
    af = f"afade=t=in:st=0:d={fade:.4f},afade=t=out:st={dur - fade:.6f}:d={fade:.4f},apad=whole_dur={dur:.6f}"
    _env.run([FF, "-v", "error", "-y", "-ss", f"{start:.6f}", "-t", f"{dur + 0.5:.6f}", "-i", str(src),
              "-map", "0:a:0", "-vn", "-af", af, "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
              "-t", f"{dur:.6f}", f"parts/a{k:04d}.wav"], cwd=str(work))
    audio_list.append(f"a{k:04d}.wav")

video_list, joins = [], []
for k, g in enumerate(segs):
    # a transition into this piece: a short clip that blends the end of the last piece into the start of this one
    if g["trans"]:
        name, secs = g["trans"]
        h, prev = g["head"], segs[k - 1]
        t_a, t_b = (prev["f0"] + prev["n"] - h) / FPS, (g["f0"] - h) / FPS
        graph = (f"[0:v]{','.join(look(prev))}[a];[1:v]{','.join(look(g))}[b];"
                 f"[a][b]xfade=transition={TRANSITIONS[name][0]}:duration={secs:.6f}:offset=0"
                 + "".join("," + f for f in words_on(g["offset"] - h / FPS)) + "[v]")
        _env.run([FF, "-v", "error", "-y", "-ss", f"{t_a:.6f}", "-t", f"{secs + 0.5:.6f}", "-i", str(src),
                  "-ss", f"{t_b:.6f}", "-t", f"{secs + 0.5:.6f}", "-i", str(src),
                  "-filter_complex", graph, "-map", "[v]", *ENC, "-frames:v", str(2 * h), f"parts/t{k:04d}.mov"],
                 cwd=str(work))
        video_list.append(f"t{k:04d}.mov")
    if k > 0:
        joins.append({"at": round(g["offset"], 3), "source": round(g["start"], 3),
                      "type": g["trans"][0] if g["trans"] else ("punch" if g["zoom"] != segs[k - 1]["zoom"] else "push" if g["push"] else "cut"),
                      "seconds": round(g["trans"][1], 3) if g["trans"] else 0})
    # the picture of the piece, less any frames a transition has borrowed from either end
    body = g["n"] - g["head"] - g["tail"]
    _env.run([FF, "-v", "error", "-y", "-ss", f"{(g['f0'] + g['head']) / FPS:.6f}", "-t", f"{body / FPS + 0.5:.6f}",
              "-i", str(src), "-map", "0:v:0", "-vf", ",".join(look(g) + words_on(g["offset"] + g["head"] / FPS)),
              *ENC, "-frames:v", str(body), f"parts/v{k:04d}.mov"], cwd=str(work))
    video_list.append(f"v{k:04d}.mov")
    if (k + 1) % 20 == 0 or k + 1 == len(segs):
        print(f"  {k + 1} of {len(segs)}", flush=True)
(parts / "video.txt").write_text("".join(f"file '{v}'\n" for v in video_list), encoding="utf-8")
(parts / "audio.txt").write_text("".join(f"file '{f}'\n" for f in audio_list), encoding="utf-8")

# ---------------------------------------------------------------- level the sound, join it up
CLEAN = "highpass=f=70,afftdn=nr=10:nf=-40,acompressor=threshold=-24dB:ratio=3:attack=8:release=150:knee=4:makeup=1"


def loudness_of(inputs, chain=None):
    """How loud something is, in LUFS, and its highest peak, by ffmpeg's own meter."""
    err = _env.run([FF, "-hide_banner", "-nostats", *inputs, "-vn",
                    "-af", (chain + "," if chain else "") + f"loudnorm=I={a.loudness}:TP=-1:LRA=11:print_format=json",
                    "-f", "null", "-"], cwd=str(work), check=False)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.S)
    try:
        j = json.loads(m.group(0))
        return float(j["input_i"]), float(j["input_tp"])
    except (AttributeError, ValueError, KeyError):
        return None, None


VOICE_IN = ["-f", "concat", "-safe", "0", "-i", "parts/audio.txt"]
gain, measured, peak = 0.0, None, None
if not a.no_loudness:
    measured, peak = loudness_of(VOICE_IN, CLEAN if a.clean_voice else None)
    if measured is not None and measured > -70:
        gain = max(min(a.loudness - measured, -1.0 - peak, 30.0), -30.0)
    else:
        measured = None
final_total = total / a.speed
voice = ([CLEAN] if a.clean_voice else []) + [f"volume={gain:.2f}dB"] + ([f"atempo={a.speed:.4f}"] if a.speed != 1.0 else [])
cmd = [FF, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "parts/video.txt", *VOICE_IN]
graph, music_note = f"[1:a]{','.join(voice)}[voice]", None
if music:
    m_in = ["-t", "90", "-i", str(music)]
    m_level, _ = loudness_of(m_in)
    if m_level is None or m_level < -70:
        sys.exit("Couldn't read any sound from that music file. Is it an audio file?")
    voice_level = (measured + gain) if measured is not None else a.loudness
    m_gain = (voice_level - a.music_under) - m_level
    tail = min(0.8, final_total / 4)
    cmd += ["-stream_loop", "-1", "-i", str(music)]
    graph += (f";[2:a]aresample=48000,aformat=channel_layouts=stereo,volume={m_gain:.2f}dB,"
              f"atrim=0:{final_total:.4f},afade=t=out:st={final_total - tail:.4f}:d={tail:.4f}[bed];"
              "[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89:level=disabled[sound]")
    music_note = (f"- Music: {music.name}, held {a.music_under:.0f} LU under the voice at one level "
                  f"(moved by {m_gain:+.1f} dB), faded out over the last {tail:.1f} seconds.")
else:
    graph += ";[voice]anull[sound]"
if a.speed != 1.0:
    graph += f";[0:v]setpts=PTS/{a.speed:.4f},fps={FPS_ARG}[picture]"
    video_out = ["-map", "[picture]", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(a.crf), "-pix_fmt", "yuv420p"]
else:
    video_out = ["-map", "0:v:0", "-c:v", "copy"]
out.parent.mkdir(parents=True, exist_ok=True)
_env.run(cmd + ["-filter_complex", graph, *video_out, "-map", "[sound]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-t", f"{final_total:.4f}", "-movflags", "+faststart", str(out)], cwd=str(work))
if not a.keep_parts:
    shutil.rmtree(parts, ignore_errors=True)
for j in joins:
    j["at"] = round(j["at"] / a.speed, 3)
json.dump({"video": str(out), "duration": round(final_total, 3), "fps": FPS, "width": OW, "height": OH,
           "vertical": vertical, "captions": bool(a.captions), "title": a.title or "",
           "caption_y": (a.caption_y if a.caption_y is not None else (0.72 if portrait else 0.86)) if a.captions else None,
           "loudness_target": a.loudness, "music": bool(music), "speed": a.speed, "joins": joins},
          open(work / "edit.json", "w", encoding="utf-8"), indent=1)

# ---------------------------------------------------------------- four frames to look at
marks = [total * f for f in (0.1, 0.37, 0.63, 0.9)]
if a.captions and cut_words:
    marks = [min(cut_words, key=lambda w: abs(w["s"] - t))["s"] + 0.15 for t in marks]
if a.title:
    marks[0] = min(1.0, total / 2)
marks = [min(max(t, 0.0), max(total - 0.1, 0.0)) / a.speed for t in marks]
cmd = [FF, "-v", "error", "-y"]
for t in marks:
    cmd += ["-ss", f"{t:.3f}", "-i", str(out)]
tile_w = 420 if portrait else 800
graph = "".join(f"[{i}:v]scale={tile_w}:-2[t{i}];" for i in range(4))
graph += "[t0][t1][t2][t3]hstack=inputs=4" if portrait else "[t0][t1]hstack[a];[t2][t3]hstack[b];[a][b]vstack"
_env.run(cmd + ["-filter_complex", graph, "-frames:v", "1", "-q:v", "3", str(work / "check.jpg")], check=False)

# ---------------------------------------------------------------- the report
removed = duration - total
lines = [f"# Edit report for {src.name}", "",
         f"- Recording: {length(duration)}, {W}x{H}, {FPS:.2f} frames a second.",
         f"- Finished video: {length(final_total)}, {OW}x{OH}. {removed:.1f} seconds came out, in {len(segs) - 1} joins.",
         f"- Words kept: {len(cut_words)} of {len(words)}.",
         f"- Pauses shortened: {len(pauses)}" + (f", the longest of them {max(pauses):.1f} seconds before the cut." if pauses else "."),
         f"- Captions: {'on, accent ' + a.accent if a.captions else 'off'}."]
if measured is not None:
    lines.append(f"- Sound: recorded at {measured:.1f} LUFS, moved by {gain:+.1f} dB to about {measured + gain:.1f} LUFS "
                 f"(peak {peak + gain:.1f} dBTP).")
    if abs((measured + gain) - a.loudness) > 1.0:
        lines.append(f"  It stops short of {a.loudness:.0f} LUFS because going louder would have distorted the loudest moment. "
                     "That's normal, and nothing needs fixing.")
kinds = {}
for j in joins:
    kinds[j["type"]] = kinds.get(j["type"], 0) + 1
if set(kinds) - {"cut"}:
    lines.append("- Joins: " + ", ".join(f"{n} {t}" for t, n in sorted(kinds.items())) + ".")
pushes = sum(1 for g in segs if g["push"])
if pushes:
    lines.append(f"- Slow push in: {pushes}.")
if vertical:
    lines.append(f"- Tall crop: a {BW}x{BH} slice of the {W}x{H} recording, made {OH / BH:.2f} times bigger to fill 1080x1920."
                 + (" That's enough to look soft. A recording filmed in 4K, or filmed tall, stays sharp." if OH / BH > 1.5 else ""))
if a.title:
    lines.append(f"- Opening words: \"{a.title}\", for {min(a.title_seconds, total):.1f} seconds.")
if music_note:
    lines.append(music_note)
if a.clean_voice:
    lines.append("- Voice cleaned: low rumble and hiss taken out, and the loud and quiet parts brought closer together.")
if a.speed != 1.0:
    lines.append(f"- Speed: {a.speed:g} times, with the pitch of the voice unchanged.")
lines += [f"- Note: {n}" for n in notes]
if hdr:
    lines.append("- The recording was filmed in HDR. The colours can look flat in the finished video. "
                 "See references/when-it-goes-wrong.md.")
takes = work / "takes.json"
if takes.exists():
    t = json.load(open(takes, encoding="utf-8"))
    cut_lines = [ln for ln in t["lines"] if not any(s - 0.01 <= (ln["start"] + ln["end"]) / 2 <= e + 0.01 for s, e in spans)]
    if cut_lines or cuts:
        lines += ["", "## What came out", ""]
        lines += [f"- Whole line, {ln['start']:.1f} to {ln['end']:.1f}: {ln['text']}" for ln in cut_lines]
        lines += [f"- Phrase: {c.get('text') if isinstance(c, dict) else c}" for c in cuts]
lines += ["", f"The finished video is at `{out}`. `check.jpg` holds four frames from it, taken at four points along the video."]
(work / "edit-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

print(f"Done: {out}")
print(f"{length(duration)} down to {length(final_total)}, {len(segs) - 1} joins, {len(pauses)} pauses shortened" +
      (", captions on" if a.captions else "") +
      (f", sound at about {measured + gain:.1f} LUFS" if measured is not None else "") + ".")
if hdr:
    print("Note: this was filmed in HDR, so check the colours. See references/when-it-goes-wrong.md.")
for n in notes:
    print("Note: " + n)
print(f"Look at {work / 'check.jpg'} before you say it's done, and read {work / 'edit-report.md'}.")

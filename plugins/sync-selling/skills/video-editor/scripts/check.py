#!/usr/bin/env python3
"""Step 5: check the finished video before anyone is told it's done.

    python3 check.py <work folder> [--no-listen]

It reads edit.json, cut_words.json and the finished video that edit.py left in the work folder,
and writes:
  joins.jpg         the frame before and the frame after every join, and the middle of every
                    transition, to look at
  check-report.md   each check with PASS, LOOK or FAIL against it

What it measures:
  1. The sound level and the highest peak of the finished file.
  2. That the picture and the sound are the same length.
  3. Any silence longer than a second and a half that is still in it.
  4. Any stretch of black picture that isn't a dip to black the plan asked for.
  5. Where the words on screen sit, against the part of a tall video the feeds crop off.
  6. It listens to the finished video again and compares the words it hears with the words the
     plan kept: a word said twice across a join, a word that went missing, a word that came back.
     --no-listen skips this one, which is the slow one.

PASS means measured and fine. LOOK means a person or the agent has to look or listen and decide.
FAIL means fix it and cut again. It ends with exit code 1 if anything failed.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env  # noqa: E402

_env.hop()

import argparse  # noqa: E402
import difflib  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
from pathlib import Path  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("work")
ap.add_argument("--no-listen", action="store_true", help="skip listening to the finished video again")
ap.add_argument("--model", default="small", help="the speech model to listen with")
ap.add_argument("--language", default=None, help="the language spoken, if it isn't the one the recording was transcribed in")
a = ap.parse_args()

work = Path(a.work).expanduser().resolve()
if not (work / "edit.json").exists():
    sys.exit(f"{work / 'edit.json'} is missing. Run edit.py first.")
ed = json.load(open(work / "edit.json", encoding="utf-8"))
video = Path(ed["video"])
if not video.exists():
    sys.exit(f"Can't find the finished video at {video}")
FF = _env.ffmpeg()
FPS, total, joins = float(ed["fps"]), float(ed["duration"]), ed.get("joins", [])
results = []          # (PASS | LOOK | FAIL, what, detail)


def stamp(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def ff(args):
    p = subprocess.run([FF, "-hide_banner", "-nostats", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.stderr.decode("utf-8", "replace")


# ---------------------------------------------------------------- 1. the sound level
err = ff(["-i", str(video), "-vn", "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-"])
m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.S)
if m:
    j = json.loads(m.group(0))
    level, peak, target = float(j["input_i"]), float(j["input_tp"]), float(ed.get("loudness_target", -14))
    if peak > -0.5:
        results.append(("FAIL", "Sound peak", f"The highest peak is {peak:.1f} dBTP, which can distort. It should be -1 or lower."))
    else:
        results.append(("PASS", "Sound peak", f"The highest peak is {peak:.1f} dBTP."))
    if abs(level - target) <= 1.0:
        results.append(("PASS", "Sound level", f"{level:.1f} LUFS, against a target of {target:.0f}."))
    elif level < target and peak >= -1.6:
        results.append(("PASS", "Sound level", f"{level:.1f} LUFS. It stops short of {target:.0f} because one loud moment "
                        "is already at the peak limit, and that's normal."))
    else:
        results.append(("LOOK", "Sound level", f"{level:.1f} LUFS, against a target of {target:.0f}. Listen to it beside "
                        "another video on the same app before it goes out."))
else:
    results.append(("LOOK", "Sound level", "Couldn't measure it. Play the video and listen."))


# ---------------------------------------------------------------- 2. picture and sound the same length
def stream_seconds(which):
    err = ff(["-i", str(video), "-map", f"0:{which}:0", "-c", "copy", "-f", "null", "-"])
    hits = re.findall(r"time=(\d+):(\d+):([\d.]+)", err)
    if not hits:
        return None
    h, mi, s = hits[-1]
    return int(h) * 3600 + int(mi) * 60 + float(s)


v_len, a_len = stream_seconds("v"), stream_seconds("a")
if v_len is None or a_len is None:
    results.append(("LOOK", "Picture and sound", "Couldn't measure both lengths. Watch the last few seconds for lip sync."))
elif abs(v_len - a_len) > 2.5 / FPS:
    results.append(("FAIL", "Picture and sound", f"The picture runs {v_len:.2f} seconds and the sound {a_len:.2f}. "
                    "They should match to within two frames."))
else:
    results.append(("PASS", "Picture and sound", f"Both run {v_len:.2f} seconds, to within two frames."))

# ---------------------------------------------------------------- 3. silences left in
err = ff(["-i", str(video), "-vn", "-af", "silencedetect=noise=-38dB:d=1.5", "-f", "null", "-"])
gaps = [(float(s), float(d)) for s, d in zip(re.findall(r"silence_start: ([\d.]+)", err),
                                               re.findall(r"silence_duration: ([\d.]+)", err))]
gaps = [(s, d) for s, d in gaps if s > 0.2 and s + d < total - 0.2]
if gaps:
    results.append(("LOOK", "Silences", "Still in the video: " + ", ".join(f"{d:.1f} seconds at {stamp(s)}" for s, d in gaps)
                    + ". Leave one in only if the speaker meant it."))
else:
    results.append(("PASS", "Silences", "No silence longer than a second and a half is left inside the video."))

# ---------------------------------------------------------------- 4. black picture
err = ff(["-i", str(video), "-an", "-vf", "blackdetect=d=0.15:pix_th=0.08", "-f", "null", "-"])
blacks = [(float(s), float(d)) for s, d in re.findall(r"black_start:([\d.]+).*?black_duration:([\d.]+)", err)]
dips = [j["at"] for j in joins if j["type"] == "dip-black"]
stray = [(s, d) for s, d in blacks if not any(abs(s + d / 2 - t) < 0.6 for t in dips)]
if stray:
    results.append(("FAIL", "Black picture", "Black where the plan didn't ask for it: "
                    + ", ".join(f"{d:.2f} seconds at {stamp(s)}" for s, d in stray) + "."))
else:
    results.append(("PASS", "Black picture", "No black picture, apart from any dip to black the plan asked for."))

# ---------------------------------------------------------------- 5. where the words sit
if ed.get("captions") or ed.get("title"):
    tall = ed["height"] > ed["width"]
    y = ed.get("caption_y")
    if tall and y is not None and not 0.17 <= y <= 0.8:
        results.append(("FAIL", "Words on screen", f"The captions sit {y:.0%} of the way down a tall video. The feeds crop off the top "
                        "and bottom 15 percent and cover the lower part with their own buttons, so keep them between 17 and 80 percent."))
    elif tall:
        results.append(("LOOK", "Words on screen", "They're inside the part of a tall video the feeds don't crop. Look at joins.jpg "
                        "and check.jpg: no word should sit on the speaker's face."))
    else:
        results.append(("LOOK", "Words on screen", "Look at joins.jpg and check.jpg: every word should be easy to read and clear of the speaker's face."))

# ---------------------------------------------------------------- the frames either side of every join
shots = work / "check-frames"
if shots.exists():
    shutil.rmtree(shots)
shots.mkdir()
want = []          # (second, label)
for j in joins[:40]:
    f = int(round(j["at"] * FPS))                 # the first frame after the join
    if j["seconds"]:
        h = int(round(j["seconds"] * FPS / 2))
        want += [(f - h - 1, f"before {j['type']}"), (f, f"middle of {j['type']}"), (f + h, f"after {j['type']}")]
    else:
        # a change of speed moves a join by up to a frame, so stand one frame further back each side
        wide = 1 if float(ed.get("speed", 1.0)) != 1.0 else 0
        want += [(f - 1 - wide, f"before {j['type']}"), (f + wide, f"after {j['type']}")]
# asking for half a frame early is what lands on the frame itself
want = [(min(max((f - 0.5) / FPS, 0.0), max(total - 1 / FPS, 0.0)), label) for f, label in want]
if want:
    for n, (t, label) in enumerate(want):
        subprocess.run([FF, "-v", "error", "-y", "-ss", f"{t:.4f}", "-i", str(video), "-frames:v", "1",
                        "-vf", "scale=480:-2" if ed["width"] >= ed["height"] else "scale=-2:480",
                        "-q:v", "4", str(shots / f"f{n:03d}.jpg")])
    got = sorted(shots.glob("f*.jpg"))
    if got:
        cols = 6 if any(j["seconds"] for j in joins) else 4
        cols = min(cols, len(got))
        rows = -(-len(got) // cols)
        subprocess.run([FF, "-v", "error", "-y", "-framerate", "1", "-i", str(shots / "f%03d.jpg"),
                        "-vf", f"tile={cols}x{rows}:padding=6:color=white", "-frames:v", "1", "-q:v", "3", str(work / "joins.jpg")])
        results.append(("LOOK", "Joins", f"joins.jpg holds {len(got)} frames, in order, reading across: "
                        + "; ".join(f"{stamp(j['at'])} {j['type']}" for j in joins[:40])
                        + ". At a straight cut the head shouldn't jump sideways. At a transition the middle frame should "
                        "show both pictures, and the frame after it should be clean."))
shutil.rmtree(shots, ignore_errors=True)

# ---------------------------------------------------------------- 6. listen again, and compare the words
if not a.no_listen and (work / "cut_words.json").exists():
    lang = a.language
    if not lang and (work / "words.json").exists():
        lang = json.load(open(work / "words.json", encoding="utf-8")).get("language")
    transcribe = Path(__file__).with_name("transcribe.py")
    cmd = [sys.executable, str(transcribe), str(video), str(work / "check"), "--check", "--model", a.model]
    if lang:
        cmd += ["--language", lang]
    print("Listening to the finished video again...", flush=True)
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode != 0 or not (work / "check" / "words.json").exists():
        results.append(("LOOK", "Words", "Couldn't listen to the finished video again. Watch it through once and listen to every join."))
    else:
        def tok(w):
            return re.sub(r"[^a-z0-9]", "", w.lower())

        planned = [w for w in json.load(open(work / "cut_words.json", encoding="utf-8"))["words"] if tok(w["w"])]
        heard = [w for w in json.load(open(work / "check" / "words.json", encoding="utf-8"))["words"] if tok(w["w"])]
        speed = float(ed.get("speed", 1.0))
        sm = difflib.SequenceMatcher(None, [tok(w["w"]) for w in planned], [tok(w["w"]) for w in heard], autojunk=False)
        slips = []
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                continue
            was = " ".join(w["w"] for w in planned[i1:i2])
            now = " ".join(w["w"] for w in heard[j1:j2])
            t = heard[j1]["s"] if j1 < len(heard) else (planned[i1]["s"] / speed if i1 < len(planned) else total)
            near = any(abs(t - j["at"]) < 0.8 for j in joins)
            if op == "delete":
                slips.append((t, near, f'"{was}" was kept in the plan and isn\'t heard'))
            elif op == "insert":
                slips.append((t, near, f'"{now}" is heard and wasn\'t in the plan'))
            else:
                slips.append((t, near, f'the plan has "{was}" and it\'s heard as "{now}"'))
        doubles = [(b["s"], f'"{b["w"]}" is heard twice in a row') for x, b in zip(heard, heard[1:])
                   if tok(x["w"]) == tok(b["w"]) and len(tok(b["w"])) > 1 and any(abs(b["s"] - j["at"]) < 0.8 for j in joins)]
        at_join = [(t, s) for t, near, s in slips if near] + doubles
        elsewhere = [(t, s) for t, near, s in slips if not near]
        if at_join:
            results.append(("LOOK", "Words at the joins", "Listen to each of these, because a join may have clipped or doubled a word: "
                            + "; ".join(f"{stamp(t)} {s}" for t, s in sorted(at_join)) + "."))
        else:
            results.append(("PASS", "Words at the joins", f"All {len(planned)} words the plan kept are heard, in order, with nothing doubled at a join."))
        if elsewhere:
            results.append(("LOOK", "Words elsewhere", "Heard differently the second time, away from any join, which is usually the speech "
                            "model and not the edit: " + "; ".join(f"{stamp(t)} {s}" for t, s in sorted(elsewhere)[:12]) + "."))

# ---------------------------------------------------------------- the report
order = {"FAIL": 0, "LOOK": 1, "PASS": 2}
results.sort(key=lambda r: order[r[0]])
fails = [r for r in results if r[0] == "FAIL"]
looks = [r for r in results if r[0] == "LOOK"]
lines = [f"# Check report for {video.name}", "",
         f"{len(fails)} to fix, {len(looks)} to look at or listen to, {len(results) - len(fails) - len(looks)} measured and fine.", ""]
lines += [f"- **{state}. {what}.** {detail}" for state, what, detail in results]
lines += ["", "A video is done when nothing says FAIL and every LOOK has been looked at or listened to, and the answer written down."]
(work / "check-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(f"{state}  {what}: {detail}" for state, what, detail in results))
print(f"\nRead {work / 'check-report.md'}" + (f" and look at {work / 'joins.jpg'}." if (work / "joins.jpg").exists() else "."))
sys.exit(1 if fails else 0)

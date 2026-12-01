# Editing best practice

This is what a good edit of one person talking looks and sounds like, and how you tell that yours is one. Use it when you settle the plan in step 3, and again at the check in step 5.

The test for the whole edit is that the viewer never notices it. They never hear a stitch, never read anything twice, and never wonder where a sentence was going.

## Which take you keep

- **The last complete take wins.** People repeat a line until they're happy with it. Keep the final one unless you can see a fault in its words.
- **Cut from the words as they were said.** A stumble is cut by its exact words, copied from the transcript. Never tidy the transcript first and cut from the tidy copy, because the times won't match.
- **A word that seems to last far too long is hiding something.** The speech model sometimes swallows a restart into one long word. If a short word runs for a second, read the words around it for a retake.
- **Their own way of talking stays.** A phrase they repeat on purpose, or a lift in the voice at the end of a statement, is them. Only stumbles come out.

## Where a cut lands

- **In the quiet, or not at all.** A cut goes in the gap between two words. If two words run together with no gap, cutting between them clips one. Move the cut a word earlier or later, or leave the stumble in.
- **A breath belongs to the pause, so cut before it.** A piece that ends on half a breath sounds chopped. Either the whole breath stays or none of it does.
- **Every line finishes.** A piece that ends on "and", "but", "so" or "because" leaves the viewer waiting for the rest. So does one that ends with the voice still rising. End on a word where the voice falls, or keep the words that finish the thought.
- **The first and last half second are clean.** No breath, click or shuffle before the first word or after the last.
- **If a join sounds clipped, give it room** with `--lead 0.15 --tail 0.2` before you change the plan.

The editor finds the quiet by measuring the sound, and it never trusts the transcript's word times on their own, because they can be a fifth of a second out. That's why a cut it makes is usually clean, and why the place to look when one isn't is two words run together.

## Pauses and pace

- **A pause inside a thought is a tenth to a fifth of a second.** At a full stop it can be up to a third of a second. The editor shortens anything longer than half a second unless you change `--tighten`.
- **A pause they meant stays.** A beat before a punchline, or the silence after a question, is part of the telling. If the editor shortened one, raise `--tighten` or tell them it's there.
- **Tight, and still them.** If it sounds breathless, it's too tight. Raise `--tighten` to 0.7.
- **Speed comes last.** A video that drags is fixed by cutting first. If it still drags, `--speed 1.1` is hard to notice, and 1.2 is the most a talking head takes before it sounds rushed.

## Keeping the picture alive

A single shot of one person holds for a few seconds before the eye wants something to change.

- **In a tall short, change something every three to five seconds.** A cut with a punch counts, and so do a heading and a transition. Captions changing don't count on their own.
- **In a long wide video, the pace is slower.** A change of shot size at each new thought is enough, and a heading at each new section.
- **One thing at a time.** A punch, a heading and a transition on the same beat fight each other.
- **The speaker's face is the picture.** Nothing covers a line they say straight to the viewer.

## The first three seconds and the last three

- **The first frame is the cover.** The apps show it before anyone presses play, so the speaker should be in it and looking at the lens. If the opening words are on, they're on the first frame too.
- **The opening words are a question or a claim, never a label.** "How much does a loft conversion cost?" works with the sound off. "Pricing" doesn't. Keep them to two short lines.
- **Start on the first real word.** The settling in before it ("right, okay") always comes out.
- **End on the ask, and stop.** The video ends on the last word they say, with no frozen frame and no silence after it.

## Captions

- **Two to five words at a time.** Three on a tall video, five on a wide one, which are the defaults. A full sentence on screen gets read ahead of the voice.
- **Word for word.** A caption says what was said. Fix a word the speech model misheard, and never rewrite a sentence in the captions.
- **Never on the face.** Look at `check.jpg`. If the captions touch the chin or the mouth, move them with `--caption-y`. Make them smaller only as a last resort, because small captions don't get read on a phone.
- **On a tall video, keep words out of the top and bottom 15 percent.** Instagram and Facebook show a tall video cropped to a squarer shape in the feed and lose both strips, and the apps put their own buttons over the lower third. The defaults sit inside the safe part, and the check fails a caption placed outside it.
- **One thing to read at a time.** While a heading is up, the captions are still running, so keep a heading to three or four words.
- **One accent colour.** The word being said shows in it, and nothing else does.

## Sound

- **The voice goes out at -14 LUFS**, with its highest peak at -1 or lower. That's the level YouTube and the social apps play at, so the video is neither turned down nor quiet beside the next one. The editor sets it, and the report says where it landed.
- **Music sits far under the voice, at one level.** 22 LU under is the default, and it sounds too quiet when you play the music alone. Music that dips when the speaker talks and swells when they stop is more tiring than no music. If the first seconds of a track are a slow build, trim it before you hand it to the editor.
- **Music is optional.** A clear voice with no music is better than a voice with the wrong music.
- **`--clean-voice` is for a recording with a hum, a hiss or a voice that goes loud and quiet.** On a clean recording, leave it off.
- **Sound effects are left out.** One on every cut is the fastest way to make a video tiring.

## What done means

A video is done when all of this is true. The first six are measured by `check.py`. The rest are yours.

1. The sound is at the target level and its highest peak is at -1 or lower.
2. The picture and the sound are the same length.
3. No silence longer than a second and a half is left in, unless the speaker meant it.
4. There's no black picture the plan didn't ask for.
5. Every word the plan kept is heard in the finished video, in order, and nothing is said twice across a join.
6. On a tall video, the words sit inside the part the feeds don't crop.
7. You've looked at the frames either side of every join in `joins.jpg`, and no head jumps.
8. You've looked at `check.jpg`, and no word sits on the speaker's face.
9. You've read the finished transcript through, and every sentence is whole.
10. Every word on screen is spelt the way they'd spell it, names and trade words included.
11. Nothing they meant to say is missing, and they've been told about anything you took out that wasn't a plain retake.

Two more checks are worth a minute each, and only a person can do them: watch it once with the sound off, to see whether the words on screen carry it, and listen once with the eyes shut, to hear every join.

## What usually suits each kind of video

| The video | Usually gets |
|---|---|
| A short for the social apps | `--vertical`, `--captions`, `--punch`, `--title` with the hook, a tighter `--tighten 0.35`, and no transitions or one |
| A long video for YouTube | `--captions` only if they want them, `--punch`, a `heading` and a `dissolve` at each new section, and chapters from the YouTube chapters skill |
| An answer to a buyer's question, for a web page or an email | The plain edit with captions, and nothing else |
| A training video for their own team | The plain edit, a `heading` at each step, and `--speed 1.1` if it runs long |

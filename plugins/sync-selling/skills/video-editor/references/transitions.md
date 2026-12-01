# Transitions and moves

Read this before you add anything to `moves` in `plan.json`. It lists every move the editor can make, what each one tells the viewer, and when to leave it out.

## Start from a straight cut

A straight cut is the right join almost every time. When a retake or a pause comes out, the viewer shouldn't notice anything happened, and a transition there tells them something did.

A transition means one thing to a viewer: the subject has changed. So you use one where the speaker moves from one question to the next, or from the teaching to the ask, and nowhere else.

Three rules cover most of it:

- **Use one or two in a short video.** In a long one, use one at each change of section. Six in forty seconds looks like a demo of the software.
- **Put it on a beat in the words.** It goes at the start of the sentence that opens the new subject. Never put one in the middle of a sentence.
- **Pick one kind and keep to it.** A video that dissolves once, slides once and wipes once looks like three editors made it.

## You hide the jump at a cut with a punch

When you cut a retake out of one continuous shot, the speaker's head jumps a little at the join. The oldest fix is to change the size of the shot at the cut, so the jump reads as a change of camera.

`--punch` does this for the whole video. Each time a new thought starts after a cut, the picture zooms in by a tenth, or goes back out, and it never changes more often than every two seconds. It only does it where a new thought starts: after a full stop, after a real pause, or where something was cut out.

Use it on any video with more than a handful of cuts. Leave it off when the speaker is framed so tightly that a tenth more would crop their chin or the top of their head. If `check.jpg` shows that, lower it with `--punch-zoom 1.06`.

`--punch-y` says which part of the picture the zoom holds on to. It's 0.35 unless you change it, which is about where the eyes are in most framings. If the speaker's eyes are lower in the frame, raise it.

## The moves you can place by hand

Each one goes in `moves` with `at`, the second in the recording where its first word starts.

| Move | What the viewer sees | Use it for | Runs for |
|---|---|---|---|
| `punch` | The shot is tighter from this word on | The one line that matters most. People lean in when they mean it, and this does it for them | Until a `wide` |
| `wide` | The shot goes back to the full frame | The line after the important one | |
| `push` | A slow drift in across one piece, by 6 percent | A longer stretch with no cuts in it, so the picture isn't still. Add `"amount": 0.1` for more | The length of the piece |
| `dissolve` | One picture melts into the next | A change of subject in a calm video. The safest one | 0.4 seconds |
| `dip-black` | The picture fades to black and back | Time passing, or the end of the teaching before the ask | 0.5 seconds |
| `dip-white` | The picture fades to white and back | The same job in a bright, light video | 0.5 seconds |
| `slide-left`, `slide-right`, `slide-up` | The new picture pushes the old one off | The next item in a list. Use the same direction every time | 0.3 seconds |
| `wipe` | The new picture is drawn across the old one | The next item in a list, quieter than a slide | 0.35 seconds |
| `whip` | A fast sideways blur between the two pictures | A turn in the argument, such as "but that's where it goes wrong". Once in a video | 0.25 seconds |
| `zoom` | The old picture rushes at the viewer and the new one is behind it | A jump forward: "so, three months later". Once in a video | 0.3 seconds |
| `heading` | Words at the top of the frame, fading in and out | Naming the section that's starting, in three or four words | 2.5 seconds |

Add `"seconds"` to a transition to change how long it runs. Faster than a quarter of a second is hard to see, and slower than three quarters starts to feel like a slideshow.

## What a transition does to the sound

Nothing. The sound is cut exactly where it would be with a straight cut, and the picture overlaps for a few frames either side to cover the blend. That means a transition can't make a word late or early.

It also means a transition needs a little picture to spare on both sides of the join. If a piece is too short to lend it, the editor shortens the transition or makes it a straight cut, and says so in the report.

## When a move does harm

- **In the first two seconds.** The viewer is deciding whether to stay, and they need to see a face and hear the point. The editor leaves out a transition at the very start for this reason.
- **Over the line that matters.** A transition pulls the eye to itself. The speaker's strongest line gets a clean frame, or a `punch`, and nothing else.
- **At a retake join.** It draws attention to the one place you want nobody to look.
- **With a heading on the same beat as a caption that says the same words.** The viewer can only read one thing at a time. If the heading and the first caption say the same thing, shorten the heading to a label ("2. Timing").
- **To cover a bad join.** If a word is clipped, a dissolve won't hide it, because the sound still cuts. Move the cut.

## Moves this editor doesn't make

These need a program that draws graphics frame by frame, which this isn't: the speaker shrinking into a corner over a slide, a second picture beside them, animated text that builds a word at a time, and anything where the background moves and the speaker doesn't. If they ask for one, say it's outside what this does.

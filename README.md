# finiteTimeline

**Direct a film by pointing at it.**

finiteTimeline is a review page for films that are made with code. You play the film, click
the part of the picture you mean, and type what you want. An AI assistant reads your notes
and changes the code. You can also edit the captions yourself, on the picture.

It was written for films made with [Bloodshot](https://github.com/anomalyco/bloodshot), a
film studio written in the [Blood](https://github.com/anomalyco/blood) language. The notes
work with any MP4.

This is an independent project. It is not affiliated with Bloodshot, Blood or Anomaly, and it
contains none of their code.

## Try it

```bash
brew install ffmpeg
```

```bash
./demo.sh
```

This opens a 7 second film for you to play with. It works on a copy in a folder called
`my-demo`. Delete that folder to start again.

How much you can do depends on what you have installed:

| You have | You can |
|---|---|
| Python 3.9 or later, and ffmpeg | Play the film, leave notes, edit and move captions |
| [Bloodshot](https://github.com/anomalyco/bloodshot) as well | Preview scenes and render the film |
| [Claude Code](https://code.claude.com/docs) as well, signed in to your own account | Have your notes turned into changes |

The demo needs Bloodshot's source folder. The ready-made `bloodshot` command is not enough on its
own. On a Mac with Apple Silicon and macOS 15 or later, install Apple's command line tools, then:

```bash
git clone https://github.com/anomalyco/bloodshot.git ~/bloodshot
```

```bash
cd ~/bloodshot && ./scripts/bloodshot setup
```

`demo.sh` looks for Bloodshot in `~/bloodshot`, and in a `bloodshot` folder next to this one. If
yours is somewhere else, run `BLOODSHOT=/path/to/bloodshot ./demo.sh`.

The page opens in your browser. It only accepts connections from your own computer, and
nothing is uploaded.

## Leaving notes

Pause and click the picture to mark a spot, then type. For a note about sound or timing, type
without clicking. Each note is saved with its time, frame, scene and spot.

"Change this" asks for something different. "Keep this" protects a part you like, so that it
is not altered while something else is being fixed.

When you have finished, press "Make these changes" and Claude Code does the work. That needs
some setup, which is described [below](#letting-claude-code-make-the-changes). Without it, press
"Copy request for your assistant" and paste the request to any assistant that can edit your
film's code. [AGENTS.md](AGENTS.md) tells it how to use the notes. Replies appear on the page.

| Key | What it does |
|---|---|
| Space | Play or pause |
| Left, right | Move one frame |
| Shift + left, right | Move one second |
| N | Start a note |
| Cmd or Ctrl + Enter | Save the note |

## Editing captions

Click a caption to change its words. Drag it to move it. While you are typing, drag the dotted
handle beside it instead. A caption catches gently on the middle of the picture, and three
buttons align it left, centre or right. With a caption selected, the arrow keys move it one
point at a time, or ten with Shift.

This needs two extra files, because a caption that is already part of the video cannot be
edited:

1. a JSON file that both the film and the page read the captions from
2. a copy of the film rendered without captions

The page plays the copy and draws the captions over it. Your changes are in the JSON file, so
the film gets them the next time you render it.
[examples/captions.blood](examples/captions.blood) shows how a Bloodshot film reads the file.

## Rendering from the page

The page can start a render if you give it a script that knows how to render your film:

```bash
python3 finitetimeline.py film.mp4 --render render.sh
```

"Preview this scene" renders a quick copy of the scene you are looking at and puts it in the
caption-free copy. "Render whole film" makes the finished film, with captions. You choose whether
to save it under a new name or replace the film you are reviewing. The old film is kept until the
new one has rendered without errors. Progress shows on the picture and along the timeline.

A render uses the film's code as it is now. If your notes ask for changes that nobody has made
yet, the page asks about them first.

`demo.sh` sets this up for the demo, where a preview takes about 20 seconds. The demo's code is
copied into your Bloodshot folder, under `src/examples/studies/finitetimeline_demo`.

For your own film, start from [examples/bloodshot-render.sh](examples/bloodshot-render.sh).
The script is only ever taken from the command line. Do not run one you have not read.

## Letting Claude Code make the changes

Install [Claude Code](https://code.claude.com/docs) and sign in once with `claude auth login`.
Then start the page with `--render`, and with `--code` naming the folder that holds your film's
code.

"Make these changes" sends Claude Code your open notes and a still from each one. It edits the
code. The page renders the scenes that changed and shows Claude the result, so that it can
correct itself. If the code no longer builds, Claude gets the error and tries again. It stops
after four rounds. If it fails or you cancel, the code and the preview go back to how they were.
"Undo the last changes" does the same after a success, until you close the page's program.

Claude Code uses your own account, and its usage counts towards your own plan. Your notes, the
stills and the code it reads are sent to Anthropic.

Claude can only read and edit files in the folder you name. It cannot run commands or use the
web, and it cannot change your render script. The code it writes does run when the scene is
rendered. Read the notes before you press the button if the notes file came from somebody else.
Do not edit the code yourself while it is working, because a cancelled run puts the old code back.

## The files

Everything is stored beside the film. For `film.mp4`, the notes file is `film.review.json`:

```json
{
  "captions_file": "film.captions.json",
  "preview_film": "film_clean.mp4",
  "scenes": [{"name": "Sunrise", "from": 30, "to": 35.6, "source": "dawn.blood"}],
  "notes": []
}
```

All four entries are optional. Scene times are in seconds, and paths are relative to the notes
file. The caption format is in [examples/demo.captions.json](examples/demo.captions.json).

## Limits

- It does not render anything itself. It starts your script, and Bloodshot does the work.
- If a change moves a scene to a different time, preview the scenes on both sides of it too.
- It is for one person on one computer. There are no accounts and no sharing.
- Scenes are listed by hand or by your assistant. The page does not detect them.
- The preview draws captions in your system font, so other fonts will look different there.
- It has only been used on a Mac so far.

## Next

Placing your own images and sounds on the timeline is the next thing to build. After that:
dragging caption times, and importing and exporting `.srt` files.

## Test

```bash
python3 test_finitetimeline.py
```

## Licence

[MIT](LICENSE)

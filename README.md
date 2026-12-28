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

You need Python 3.9 or later and ffmpeg. There is nothing else to install.

```bash
brew install ffmpeg
```

```bash
python3 finitetimeline.py examples/demo.mp4
```

The page opens in your browser. It only accepts connections from your own computer, and
nothing is uploaded.

## Leaving notes

Pause and click the picture to mark a spot, then type. For a note about sound or timing, type
without clicking. Each note is saved with its time, frame, scene and spot.

"Change this" asks for something different. "Keep this" protects a part you like, so that it
is not altered while something else is being fixed.

When you have finished, open your assistant in this folder and say "Act on my review notes".
[AGENTS.md](AGENTS.md) tells it how. Its replies appear on the page.

| Key | What it does |
|---|---|
| Space | Play or pause |
| Left, right | Move one frame |
| Shift + left, right | Move one second |
| N | Start a note |
| Cmd or Ctrl + Enter | Save the note |

## Editing captions

Click a caption to change its words. Drag it to move it. It catches gently on the middle of
the picture, and three buttons align it left, centre or right. With a caption selected, the
arrow keys move it one point at a time, or ten with Shift.

This needs two extra files, because a caption that is already part of the video cannot be
edited:

1. a JSON file that both the film and the page read the captions from
2. a copy of the film rendered without captions

The page plays the copy and draws the captions over it. Your changes are in the JSON file, so
the film gets them the next time you render it.
[examples/captions.blood](examples/captions.blood) shows how a Bloodshot film reads the file.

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

- It does not render anything. Rendering happens in Bloodshot, or in whatever made your film.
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

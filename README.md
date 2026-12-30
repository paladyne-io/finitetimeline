# Finite Timeline

**Describe a short film, then change it by leaving notes on the scene.**

Finite Timeline makes films with code. Describe what you want and
get a first version. Then play it, click the part of the scene and type what you want. An AI assistant reads your notes
and changes the code. You can also edit the captions yourself, on each scene.

It was written for films made with [Bloodshot](https://github.com/anomalyco/bloodshot), a
film studio written in the [Blood](https://github.com/anomalyco/blood) language.

This is an independent project. It is not affiliated with Bloodshot, Blood or Anomaly.

## How it works

The film is a program, not a recording. Code describes every scene: where the sun is at 3 seconds in, or
how brightly the text glows. Bloodshot runs that code on your Mac and draws 60 pictures for each
second of film. So "make the year bolder" can be a small edit to the code.

Finite Timeline runs in your browser with a small Python program behind it. It keeps a preview of the
film, your notes, the captions and the film's code. The captions are drawn on top of the preview, so you can edit them
without rendering anything.

When you press "Make these changes":

1. Claude Code gets your notes, a still from the film for each one, and the film's code. It edits the code.
2. Bloodshot renders a preview of the scenes that changed. If only the sound of a slow scene changed, its pictures are kept.
3. Claude looks at new stills and corrects its work if needed. If the code does not build, it gets the error and tries again.
4. If it still fails, or you cancel, the film goes back to how it was.

"Render whole film" makes the finished MP4 at full size, with the captions. A fast render makes only the scenes that changed
since last time and uses the others again. A full render makes every scene again, which can take a long time.

## Start

### With Claude

This is the easiest way. Open Claude Code on your Mac and paste this:

> Clone https://github.com/paladyne-io/finitetimeline into ~/finitetimeline, then read
> .claude/skills/setup/SKILL.md in it and follow it to set up Finite Timeline on this computer.

Claude checks what is installed, explains what each part is for, and asks before it installs or
updates anything. If you have everything already, it says so. Then it opens the welcome page, where
you can try an 11 second demo or create a new movie.

| Where you paste it | Does it work? |
|---|---|
| The Claude desktop app, in the Code tab, with a folder on your Mac | Yes |
| Claude Code in Terminal | Yes |
| claude.ai in a web browser | No. It runs on Anthropic's computers, so it cannot set up yours. |

If you have the folder already, open it in Claude Code and type `/setup`.

### Without Claude

Use Terminal:

```bash
git clone https://github.com/paladyne-io/finitetimeline.git ~/finitetimeline
```

```bash
~/finitetimeline/start.command
```

### What you need

| You have | You can |
|---|---|
| Python 3.9 or later, and ffmpeg | Play films, leave notes, edit captions, plan a new movie |
| [Bloodshot](https://github.com/anomalyco/bloodshot) as well | Preview scenes and render films |
| [Claude Code](https://code.claude.com/docs) as well, with the `claude` command, signed in to your own account | Have films written, and your notes turned into changes |

You need a Mac with Apple silicon and macOS 15 or later to render, and about 1 GB of disk space for
Bloodshot. Bloodshot itself also runs on Linux, and has experimental support for Windows. The limit
is here: the films Finite Timeline makes are drawn with Metal, Apple's graphics language, and
Finite Timeline has only been tested on a Mac. Playing films, leaving notes and editing captions may
work on Linux.

The setup downloads its source folder, because the ready-made `bloodshot` command is not enough
here. It also finds a copy in `~/bloodshot`, or in a `bloodshot` folder next to this one. If yours
is somewhere else, set `BLOODSHOT` to its path.

**Do not update Bloodshot yourself.** This version of Finite Timeline was developed with Bloodshot
`0d3bc83`, of 28 December 2026, and the setup installs that version. Bloodshot changes quickly.
Another version is likely to break Finite Timeline and films you have made. A later version of
Finite Timeline will be able to update it for you.

To check for other updates later, run `./start.command --setup`. To only see what is installed, run
`./start.command --check`.

### Is there a server?

Yes, but only a small one on your own computer. A web page cannot read your films or start a
render by itself, so a Python program does that behind the page. It runs in the Terminal window
that `start.command` opens. Keep that window open while you work, and press Ctrl + C in it to stop. After
an update, double-click `start.command` again. It replaces a copy that is still running, unless that is working on a film.

There is nothing to rent, host or sign up for. The program only accepts connections from your own
computer. If it stops, the page says so, and carries on when you start it again.

### Which browser?

A recent version of Safari, Chrome, Edge or Firefox. The page checks the browser when it opens. If
something is missing, it says what will not work and offers the other browsers you have installed.
To change your choice, run `./start.command --browser "Google Chrome"`.

## Creating a movie

Give it a title and say what it is about. You can start from a greeting, an announcement, a short
story or a single scene. Then choose a look, and set what happens in each scene, the words on
screen and the seconds it lasts. For music, use your own file or ask Claude to compose something.

You can also add up to 20 pictures, such as screenshots, photos, drawings or a logo. Each one has a switch:

- **Reference** is the usual choice. Claude looks at the picture and draws its own version, in the colours and style of the film.
- **Prop** puts the picture itself in the film. Use it when the picture has to be exact, such as a logo or a real screenshot.

Say what each picture is and which scene it is for. The pictures are sent to Claude when it works on the film, so leave out
anything private.

"Create movie" makes a storyboard: your words, timing and music on a plain background, without pictures. It takes a few
seconds and needs neither Bloodshot nor Claude. Your descriptions become the first notes.

"Make the first version" has Claude Code write the real film from those notes. A 6
second film with two scenes should take about five minutes. You can cancel it, and
undo it afterwards. After that, you change the film by leaving more notes.

Films are kept in `Movies/finiteTimeline`, one folder for each film.

## Adding a scene at the end

"Add a scene at the end", under the timeline, makes the film longer. Say what happens in the scene, how long
it lasts, and which words appear, if any. The new scene holds the last picture at first, and your description
becomes a note. Press "Make these changes" to have it made. Until then the scene is not in the film's code.

If you choose your own music file, it will be cut to the film's first length, so a new scene is silent. Adding a
scene also means that earlier changes can no longer be undone with "Undo the last changes".

Adding and deleting scenes works for the demo and for movies made on the welcome page. For a film you opened yourself, the program does
not know how its code stores the length.

## Deleting a scene

Click the scene in the timeline, then press Delete, or the "Delete" button under the timeline. The page asks
first, because this cannot be undone. The scene's notes and captions go with it, and what follows starts earlier.

The page's copy of the film is cut at once. The scene is still in the film's code, though, so a new note
asks Claude to take it out. Press "Make these changes" before you preview or render again. A scene that you added and
Claude has not made yet is not in the code, so that needs no note. Music from your own file is cut to the new length.

## Leaving notes

Pause and click the picture to mark a spot, then type. For a note about sound or timing, type
without clicking. Each note is saved with its time, frame, scene and spot.

"Change this" asks for something different. "Keep this" protects a part you like, so that it
is not altered while something else is being fixed.

In the demo and in movies made on the welcome page, "Attach a picture" adds a picture to the note. It has the same
Reference and Prop switch. The film's pictures are listed under the notes. A picture that the film shows cannot be removed
until Claude has taken it out of the film.

When you have finished, press "Make these changes" and Claude Code does the work. Without Claude Code, press
"Copy request for your assistant" and paste the request to any assistant that can edit your
film's code. [AGENTS.md](AGENTS.md) tells it how to use the notes. Replies appear on the page.

| Key | What it does |
|---|---|
| Space | Play or pause |
| Left, right | Move one frame |
| Shift + left, right | Move one second |
| Home (Fn + left on a small Mac keyboard) | Return to the start of the film |
| N | Start a note |
| Cmd or Ctrl + Enter | Save the note |

## Editing captions

Click a caption to select it, and click it again to change its words. Press Delete to delete it. Drag it to move it. While you are typing, drag the dotted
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

## Previewing and rendering

"Preview this scene" renders a small copy of the scene you are looking at and puts it in the
caption-free copy. If a scene is slow to render and only its sound has changed, its pictures are kept. "Render whole film" makes the finished film, with captions. You choose whether
to save it under a new name or replace the film you are reviewing. The old film is kept until the
new one has rendered without errors. Progress shows on the picture and along the timeline.

"Render whole film" offers two ways:

- A fast render keeps every finished scene and renders only the ones that changed. The sound is always made again,
  which takes seconds. So the first render of a slow film takes as long as ever, but a change to its music does not.
- A full render makes every scene again. This can take a long time. Choose it if something looks wrong after a fast one.

To find what changed, a fast render first draws the whole film small and at low quality, and compares every
picture with last time. For a 40 second film with 3D scenes this took about two minutes, and the full
render took 40. It can miss a difference that does not show at half the finished film's width and height.

A film that renders in less than 45 seconds is always rendered whole, because that is quicker than looking for changes.
A cancelled render keeps the scenes it had finished for the next fast one. The scenes are in a
hidden folder beside the film, such as `.preview.scenes`. It takes about as much space as the finished film, and
you can delete it. The next render then makes every scene again.

A render uses the film's code as it is now. If your notes ask for changes that nobody has made
yet, the page asks about them first.

Bloodshot can only build films inside its own folder. So a film's code is copied there each time, to
`src/examples/studies`. Change the code in the film's own folder, not in that copy.

## Using it with a film you already have

The notes work with any MP4, and nothing needs setting up:

```bash
python3 finitetimeline.py film.mp4
```

The page can also start a render if you give it a script that knows how to render your film. For a
Bloodshot film, start from [examples/bloodshot-render.sh](examples/bloodshot-render.sh). If you copied that
script before fast renders were added, copy it again to get them. Your old one still works, and renders the whole film each time. Add `--code`
with the folder that holds the film's code to have Claude Code make the changes:

```bash
python3 finitetimeline.py film.mp4 --render render.sh --code code
```

A script you name here runs as a program, so do not use one you have not read.

## Letting Claude Code make the changes

"Make these changes" sends Claude Code your open notes and a still from each one. It edits the
code. The page renders the scenes that changed and shows Claude the result, so that it can
correct itself. If the code no longer builds, Claude gets the error and tries again. It stops
after four rounds, or eight for a new film. If it fails or you cancel, the code and the preview go
back to how they were. "Undo the last changes" does the same after a success, until you close the page's program.

Claude Code uses your own account, and its usage counts towards your own plan. Your notes, the
stills and the code it reads are sent to Anthropic. For a Bloodshot film, Claude also gets a copy of
Bloodshot's guide and source to read.

Claude can only read and edit files in the film's code folder. It cannot run commands or use the
web, and it cannot change your render script. The code it writes does run when the scene is
rendered. So do not render a film folder that came from somebody you do not trust, and read its
notes before you press the button.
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

- It does not render anything itself. Bloodshot does the work.
- You can delete any scene, but add scenes only at the end, up to 12 scenes and three minutes in all. Changing
  the length or order of scenes later means editing the film's code and its notes file.
- A new movie is wide, 16 by 9, and up to three minutes long.
- If a change moves a scene to a different time, preview the scenes on both sides of it too.
- It is for one person on one computer. There are no accounts and no sharing.
- For your own MP4, scenes are listed by hand or by your assistant. The page does not detect them.
- The preview draws captions in your system font, so other fonts will look different there.
- It has only been used on a Mac so far. "What you need" says why.

## Next

Placing your own images and sounds on the timeline is the next thing to build. After that: updating
Bloodshot from the page, changing the length and order of scenes, dragging caption times, and importing and exporting `.srt` files.

## Test

```bash
python3 test_finitetimeline.py
```

## Licence

[MIT](LICENSE)

# Finite Timeline

**Describe a short film, then change it by leaving notes on the scene.**

### [Watch the demo and see examples at finitetimeline.com](https://finitetimeline.com)

[![A film of a neon sailing boat in Finite Timeline, with two notes beside it](docs/media/review.jpg)](https://finitetimeline.com)

## Get started with Claude

You need a Mac with Apple silicon and your own Claude account. Open Claude Code on your Mac and paste this:

> Clone https://github.com/paladyne-io/finitetimeline into ~/finitetimeline, then read
> .claude/skills/setup/SKILL.md in it and follow it to set up Finite Timeline on this computer.

Claude checks what is installed and asks before it installs anything. Then it opens the app in your browser, where you
can try the demo or create a new movie.

This is early software, so do not rely on it for important work yet.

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

## More

- [Guide](docs/guide.md): setting it up without Claude, making and changing films, and the limits
- [MIT licence](LICENSE)

Finite Timeline makes its films with [Bloodshot](https://github.com/anomalyco/bloodshot), which is written in the
[Blood](https://github.com/anomalyco/blood) language. It is an independent project, not affiliated with Bloodshot, Blood or
Anomaly.

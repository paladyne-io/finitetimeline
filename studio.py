"""The welcome page: opens the demo, makes new films, and lists the films already made.

start.py runs this. Films are kept in ~/Movies/finiteTimeline, one folder each:
    preview.mp4            what the page plays
    preview.captions.json  the captions
    preview.review.json    the scenes and notes
    brief.json             what the person asked for
    code/                  the film's code
    music.wav              the music, if any, cut to the film's length
"""
import json
import os
import platform
import re
import secrets
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

import finitetimeline as ft

HERE = Path(__file__).resolve().parent
FILMS = Path(os.environ.get("FINITETIMELINE_FILMS") or Path.home() / "Movies" / "finiteTimeline")
DEMO = Path(os.environ.get("FINITETIMELINE_DEMO") or HERE / "my-demo")
SETTINGS = Path(os.environ.get("FINITETIMELINE_SETTINGS") or HERE / "settings.json")
MUSIC_LIMIT = 300 * 1024 * 1024
LONGEST = 180  # seconds

# back, middle, glow and ink, and how it should feel.
THEMES = {
    "neon": ("Neon night", "#05060f", "#0a1c4a", "#1e7bff", "#f3f5fa", "Neon light on a dark night. Glowing lines, reflections, deep blue shadows."),
    "sunrise": ("Sunrise", "#1a2450", "#a8431f", "#ff8a3c", "#fff4e6", "A warm sunrise. Long soft light, orange and rose against deep blue."),
    "paper": ("Paper and ink", "#f4efe4", "#e6dcc8", "#d8452e", "#1c1a17", "Printed paper. Flat shapes, ink black, one strong red, lots of space."),
    "forest": ("Forest", "#0c1a14", "#1d4a35", "#9ccf6a", "#f1f6e8", "Quiet and natural. Mossy greens, mist, sunlight through leaves."),
    "clean": ("Clean and bright", "#ffffff", "#e7eef7", "#3f8cff", "#142033", "Clean and modern. White space, soft shadows, one clear blue."),
    "party": ("Party", "#2a0b3f", "#7a1f7d", "#ffc531", "#fff7e0", "Joyful and loud. Purple and gold, confetti, quick movement."),
}


def settings():
    try:
        return json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        return {}


def remember(**changes):
    ft.write(SETTINGS, {**settings(), **changes})


def extend_path():
    """A program started from Finder may not know where Homebrew and Claude Code are."""
    known = os.environ.get("PATH", "").split(os.pathsep)
    more = [p for p in ("/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local/bin")) if p not in known and os.path.isdir(p)]
    os.environ["PATH"] = os.pathsep.join(known + more)


def find_bloodshot():
    for folder in (os.environ.get("BLOODSHOT"), settings().get("bloodshot"), Path.home() / "bloodshot", HERE.parent / "bloodshot"):
        if folder and os.access(Path(folder) / "scripts" / "bloodshot", os.X_OK):
            return Path(folder).resolve()
    return None


def bloodshot_ready(folder):
    return bool(folder) and any((folder / ".toolchain").glob("blood-*"))


def text(value, limit, name, needed=False):
    value = value.strip() if isinstance(value, str) else ""
    if len(value) > limit:
        raise ValueError(f"{name} can have up to {limit} characters.")
    if needed and not value:
        raise ValueError(f"{name} is missing.")
    return value


def parts(colour):
    return [int(colour[i:i + 2], 16) for i in (1, 3, 5)]


def shade(colour):
    """A web colour as a shader writes it."""
    return ", ".join(f"{c / 255:.4f}f" for c in parts(colour))


class Studio:
    def __init__(self):
        self.temp = Path(tempfile.mkdtemp(prefix="finitetimeline-studio-"))
        self.music = {}
        self.open_film = None

    def folders(self):
        """Every film by its id. The demo is made from the original the first time it is opened."""
        found = {p.parent.name: p.parent for p in FILMS.glob("*/preview.mp4") if (p.parent / "brief.json").is_file()}
        return dict(sorted(found.items(), key=lambda x: -(x[1] / "preview.review.json").stat().st_mtime if (x[1] / "preview.review.json").exists() else 0))

    def state(self):
        films = []
        for name, folder in self.folders().items():
            try:
                data = json.loads((folder / "preview.review.json").read_text())
                films.append({"id": name, "title": data["title"], "duration": data["duration"], "scenes": len(data["scenes"]),
                              "first": bool(data.get("first")), "version": (folder / "preview.mp4").stat().st_mtime_ns // 1000000})
            except (OSError, ValueError, KeyError):
                continue  # one damaged folder must not hide the other films
        bloodshot = find_bloodshot()
        return {"films": films, "folder": str(FILMS), "demo_used": DEMO.is_dir(), "longest": LONGEST,
                "render": bloodshot_ready(bloodshot), "claude": bool(shutil.which("claude")),
                "mac": platform.system() == "Darwin" and platform.machine() == "arm64",
                "setup": f"{shlex.quote(str(HERE / 'start.command'))} --setup",
                "themes": [{"id": k, "name": t[0], "back": t[1], "middle": t[2], "glow": t[3], "ink": t[4], "mood": t[5]} for k, t in THEMES.items()]}

    def busy(self):
        return bool(ft.Handler.assistant and ft.Handler.assistant.running()
                    or ft.Handler.render and ft.Handler.render.status["state"] == "running")

    def close(self):
        if self.busy():
            raise ValueError("The film is still being worked on. Wait for it to finish, or cancel it first.")
        ft.Handler.review = ft.Handler.render = ft.Handler.assistant = self.open_film = None

    def open(self, name):
        if name == self.open_film and ft.Handler.review:
            return
        self.close()
        if name == "demo":
            if not DEMO.is_dir():
                shutil.copytree(HERE / "examples", DEMO, ignore=shutil.ignore_patterns("demo_*.mp4"))
            film, script, code, env = DEMO / "demo.mp4", DEMO / "demo/render.sh", DEMO / "demo", {}
        else:
            folder = self.folders().get(name)
            if not folder:
                raise ValueError("That film is no longer there.")
            # The script is always this program's own, never one that came with a film.
            film, script, code, env = folder / "preview.mp4", HERE / "template/render.sh", folder / "code", {"FILM": str(folder)}
        review = ft.Review(film.resolve(), ft.probe(film))
        bloodshot = find_bloodshot()
        if bloodshot_ready(bloodshot):
            env["BLOODSHOT"] = str(bloodshot)
            ft.Handler.render = ft.Render(review, script.resolve(), env)
            if shutil.which("claude"):
                ft.Handler.assistant = ft.Assistant(review, ft.Handler.render, code.resolve(), bloodshot)
        self.open_film = name
        ft.Handler.review = review

    def cover(self, name):
        folder = DEMO if name == "demo" and DEMO.is_dir() else HERE / "examples" if name == "demo" else self.folders().get(name)
        if not folder:
            raise IndexError
        film = folder / ("demo.mp4" if name == "demo" else "preview.mp4")
        path = self.temp / f"{name}-{film.stat().st_mtime_ns}.jpg"
        if not path.exists():
            middle = ft.probe(film)["duration"] * (0.8 if name == "demo" else 0.4)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(middle), "-i", str(film), "-frames:v", "1", "-vf", "scale=640:-2", str(path)], check=True)
        return path

    def add_music(self, source, size, name):
        """Takes a sound file from the page. Returns how the page should refer to it."""
        if not 0 < size <= MUSIC_LIMIT:
            raise ValueError("Choose a sound file of up to 300 MB.")
        token = secrets.token_hex(8)
        path = self.temp / f"music-{token}"
        with path.open("wb") as f:
            while size > 0 and (chunk := source.read(min(size, 1 << 18))):
                f.write(chunk)
                size -= len(chunk)
        # The file is only ever read as sound. Formats that can point at other files are refused.
        found = subprocess.run(["ffprobe", "-v", "error", "-format_whitelist", "mp3,wav,flac,ogg,aac,aiff,mov,caf,matroska",
                                "-select_streams", "a:0", "-show_entries", "stream=codec_name:format=duration", "-of", "json", str(path)],
                               capture_output=True, text=True)
        data = json.loads(found.stdout or "{}")
        if size or found.returncode or not data.get("streams") or not data.get("format", {}).get("duration"):
            path.unlink()
            raise ValueError("That file could not be read as music. Try an MP3, M4A or WAV file.")
        for old in self.music.values():
            old["path"].unlink(missing_ok=True)
        self.music = {token: {"path": path, "name": Path(name).name[:200]}}
        return {"music": token, "seconds": round(float(data["format"]["duration"]), 1)}

    def brief(self, body):
        """Checks what the page sent, so that only plain, sensible values are used."""
        theme = body.get("theme")
        if theme not in THEMES:
            raise ValueError("Choose a look.")
        scenes, names = [], set()
        if not isinstance(body.get("scenes"), list) or not 1 <= len(body["scenes"]) <= 12:
            raise ValueError("A film needs between 1 and 12 scenes.")
        for i, s in enumerate(body["scenes"], 1):
            name = text(s.get("name"), 60, "A scene's name") or f"Scene {i}"
            while name in names:
                name += f" ({i})"
            names.add(name)
            seconds = round(ft.number(s.get("seconds"), 60) * 2) / 2
            if seconds < 1:
                raise ValueError(f"“{name}” needs to last at least one second.")
            scenes.append({"name": name, "about": text(s.get("about"), 2000, "A scene's description"),
                           "words": ft.tidy(text(s.get("words"), 200, "The words on screen")), "seconds": seconds})
        about = text(body.get("about"), 2500, "The description")
        if not about and not any(s["about"] for s in scenes):
            raise ValueError("Say what the movie is about, or describe at least one scene.")
        if sum(s["seconds"] for s in scenes) > LONGEST:
            raise ValueError(f"The film can be up to {LONGEST} seconds long for now.")
        if body.get("sound") not in ("none", "file", "compose"):
            raise ValueError("Choose what to do about music.")
        if body["sound"] == "file" and body.get("music") not in self.music:
            raise ValueError("Choose the music file again.")
        return {"title": text(body.get("title"), 80, "The title", needed=True), "about": about, "theme": THEMES[theme][0],
                "mood": THEMES[theme][5], "look": text(body.get("look"), 500, "The look"), "sound": body["sound"], "scenes": scenes}, THEMES[theme]

    def create(self, body):
        brief, (_, back, middle, glow, ink, _) = self.brief(body)
        slug = re.sub(r"[^a-z0-9]+", "_", brief["title"].lower()).strip("_")[:40].rstrip("_")
        slug = slug if re.match(r"[a-z]", slug) else f"film_{slug}".rstrip("_")
        FILMS.mkdir(parents=True, exist_ok=True)
        base, n = slug, 2
        while slug == "demo" or (FILMS / slug).exists():
            slug, n = f"{base}_{n}", n + 1
        work = Path(tempfile.mkdtemp(prefix=".making-", dir=FILMS))
        try:
            total, starts = 0.0, []
            for s in brief["scenes"]:
                starts.append(total)
                total += s["seconds"]
            if brief["sound"] == "file":
                fade = min(1.5, total / 4)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.music[body["music"]]["path"]), "-map", "0:a:0", "-af",
                                f"apad,atrim=0:{total},afade=t=out:st={total - fade}:d={fade}", "-ar", "48000", "-ac", "2",
                                "-c:a", "pcm_s16le", str(work / "music.wav")], check=True, capture_output=True, text=True)
            self.storyboard(work, brief["scenes"], total, (back, middle))
            shutil.copytree(HERE / "template", work / "code", ignore=shutil.ignore_patterns("render.sh"))
            values = {"FILM_MS": round(total * 1000), "COUNT": len(starts), "STARTS": ", ".join(str(round(x * 1000)) for x in starts),
                      "BACK": shade(back), "MIDDLE": shade(middle), "GLOW": shade(glow),
                      "BACK_BYTES": ", ".join(f"{c}u8" for c in parts(back))}
            for path in (work / "code").glob("*.blood"):
                path.write_text(re.sub(r"@([A-Z_]+)@", lambda m: str(values[m[1]]), path.read_text()))
            ft.write(work / "brief.json", brief)
            ft.write(work / "preview.captions.json", {"width": 960, "height": 540, "captions": [
                {"id": f"scene{i}", "text": s["words"], "from_ms": round(at * 1000), "to_ms": round((at + s["seconds"]) * 1000),
                 "x": 480.0, "y": 430.0, "size": 34, "weight": 600, "ink": parts(ink), "align": "center"}
                for i, (s, at) in enumerate(zip(brief["scenes"], starts), 1)]})
            ft.write(work / "preview.review.json", {"title": brief["title"], "first": True, "captions_file": "preview.captions.json",
                     "preview_film": "preview.mp4", "scenes": [{"name": s["name"], "from": at, "to": at + s["seconds"], "source": "code/main.blood"}
                                                               for s, at in zip(brief["scenes"], starts)]})
            review = ft.Review(work / "preview.mp4", ft.probe(work / "preview.mp4"))
            whole = [brief["about"], f"The look: {brief['mood']} {brief['look']}".strip()]
            if brief["sound"] == "compose":
                whole.append("Compose background music that suits it.")
            review.add({"text": "The whole film. " + " ".join(x for x in whole if x), "kind": "change", "scope": "scene", "t": 0})
            for s, at in zip(brief["scenes"], starts):
                if s["about"]:
                    review.add({"text": s["about"], "kind": "change", "scope": "scene", "t": at + s["seconds"] / 2})
            work.chmod(0o755)
            os.rename(work, FILMS / slug)
        except subprocess.CalledProcessError as e:
            raise ValueError("The storyboard could not be made: " + (e.stderr or str(e)).strip()[-300:])
        finally:
            shutil.rmtree(work, ignore_errors=True)
        self.open(slug)
        return {"id": slug}

    def storyboard(self, folder, scenes, total, colours):
        """A stand-in film in the chosen colours, so there is something to play at once. It always
        has a sound track, because the parts rendered later may have sound."""
        inputs, back, middle = [], *(c.replace("#", "0x") for c in colours)
        for i, s in enumerate(scenes):
            a, b = ((back, middle), (middle, back))[i % 2]
            inputs += ["-f", "lavfi", "-i", f"gradients=s=960x540:r=60:d={s['seconds']}:n=2:c0={a}:c1={b}:x0=0:y0=0:x1=960:y1=540:speed=0.004,format=yuv420p"]
        music = folder / "music.wav"
        inputs += ["-i", str(music)] if music.exists() else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        n = len(scenes)
        subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", "".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]",
                        "-map", "[v]", "-map", f"{n}:a", "-t", str(total), "-c:v", "libx264", "-crf", "16", "-preset", "veryfast",
                        "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(folder / "preview.mp4")], check=True, capture_output=True, text=True)

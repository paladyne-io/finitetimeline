"""The welcome page: opens the demo, makes new films, and lists the films already made.

start.py runs this. Films are kept in ~/Movies/finiteTimeline, one folder each:
    preview.mp4            what the page plays
    preview.captions.json  the captions
    preview.review.json    the scenes and notes
    brief.json             what the person asked for
    code/                  the film's code
    music.wav              the music, if any, cut to the film's length
    pictures/              pictures the person added for Claude, if any
"""
import hashlib
import json
import os
import platform
import re
import secrets
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import finitetimeline as ft

HERE = Path(__file__).resolve().parent
FILMS = Path(os.environ.get("FINITETIMELINE_FILMS") or Path.home() / "Movies" / "finiteTimeline")
DEMO = Path(os.environ.get("FINITETIMELINE_DEMO") or HERE / "my-demo")
SETTINGS = Path(os.environ.get("FINITETIMELINE_SETTINGS") or HERE / "settings.json")
# What this program was when it started. start.py compares it with the files, to see if a running copy is out of date.
VERSION = hashlib.sha256(b"".join((HERE / f).read_bytes() for f in ("finitetimeline.py", "start.py", "studio.py"))).hexdigest()[:12]
MUSIC_LIMIT = 300 * 1024 * 1024
PICTURE_LIMIT = 40 * 1024 * 1024
MOST_PICTURES = 20
LONGEST = 180  # seconds
MOST_SCENES = 12
LENGTH = re.compile(r"(const FILM_MS: u64 = )([\d_]+)")  # the film's length in its code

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
        self.music, self.pictures = {}, {}
        self.open_film = self.code = None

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
        return {"films": films, "folder": str(FILMS), "demo_used": DEMO.is_dir(), "program": {"folder": str(HERE), "version": VERSION, "busy": self.busy()},
                "longest": LONGEST,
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
            shutil.copy2(HERE / "examples/demo/render.sh", DEMO / "demo/render.sh")  # a copy made earlier may have an older one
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
        self.open_film, self.code = name, code.resolve()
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

    def take(self, source, size, kind):
        """Stores a file the page sends. Returns a token for it, its path, and whether all of it arrived."""
        token = secrets.token_hex(8)
        path = self.temp / f"{kind}-{token}"
        with path.open("wb") as f:
            while size > 0 and (chunk := source.read(min(size, 1 << 18))):
                f.write(chunk)
                size -= len(chunk)
        return token, path, not size

    def add_picture(self, source, size):
        """Takes a picture from the page, which has already made it a PNG. It belongs to no film until it is kept."""
        if not 0 < size <= PICTURE_LIMIT:
            raise ValueError("That picture is too large.")
        token, path, whole = self.take(source, size, "picture")
        # A picture that cannot be read would stop every later render, so read all of it now.
        found = subprocess.run(["ffprobe", "-v", "error", "-f", "png_pipe", "-count_frames", "-show_entries", "stream=codec_name,width,height,nb_read_frames",
                                "-of", "json", str(path)], capture_output=True, text=True)
        stream = (json.loads(found.stdout or "{}").get("streams") or [{}])[0]
        if not whole or found.returncode or found.stderr or stream.get("codec_name") != "png" or stream.get("nb_read_frames") != "1" \
                or not 0 < max(stream["width"], stream["height"]) <= 1920:
            path.unlink()
            raise ValueError("That file could not be read as a picture.")
        self.pictures[token] = {"path": path, "width": stream["width"], "height": stream["height"]}
        return {"picture": token}

    def wanted_picture(self, item):
        """Checks what the page says about a picture it sent."""
        token = item.get("picture")
        if not isinstance(token, str) or token not in self.pictures:
            raise ValueError("Choose the pictures again.")
        if item.get("use") not in ("reference", "prop"):
            raise ValueError("Choose whether the picture is a reference or a prop.")
        return {"token": token, "name": text(item.get("name"), 300, "A picture's name"), "use": item["use"], "about": text(item.get("about"), 500, "What you say about a picture")}

    def keep_picture(self, folder, item, others):
        """Copies a picture into a film's folder, under a plain name that no other picture there has."""
        base = re.sub(r"[^a-z0-9]+", "-", Path(item["name"]).stem.lower()).strip("-")[:40].strip("-") or "picture"
        (folder / "pictures").mkdir(exist_ok=True)
        name, n = f"{base}.png", 2
        while name in [p["file"] for p in others] or (folder / "pictures" / name).exists():
            name, n = f"{base}-{n}.png", n + 1
        found = self.pictures[item["token"]]
        shutil.copy(found["path"], folder / "pictures" / name)
        return {"file": name, "use": item["use"], "about": item["about"], "width": found["width"], "height": found["height"]}

    def attach(self, body):
        """Adds a picture to the open film."""
        review, item = ft.Handler.review, self.wanted_picture(body)
        with ft.LOCK:
            data = review.load()
            pictures = data.setdefault("pictures", [])
            if len(pictures) >= MOST_PICTURES:
                raise ValueError(f"A film can have up to {MOST_PICTURES} pictures.")
            pictures.append(self.keep_picture(review.path.parent, item, pictures))
            review.save(data)
        return {"file": pictures[-1]["file"]}

    def detach(self, body):
        """Takes a picture out of the open film, unless the film's code still shows it. Rendering would fail then."""
        review, name, helper = ft.Handler.review, body.get("file"), ft.Handler.assistant
        with ft.LOCK:
            data = self.idle()
            if name not in [p["file"] for p in data.get("pictures", [])]:
                raise ValueError("That picture is no longer there.")
            shows = lambda sources: any(f"/{name}".encode() in s for s in sources)
            if shows(p.read_bytes() for p in self.code.rglob("*.blood")):
                raise ValueError(f"The film shows “{name}”. Leave a note asking to take it out, have that done, and then remove it here.")
            if helper and helper.last and shows(helper.last["before"].values()):
                helper.forget()  # Undo would bring back code that shows it
            data["pictures"] = [p for p in data["pictures"] if p["file"] != name]
            for n in data["notes"]:
                if n.get("picture") == name:
                    del n["picture"]
            review.save(data)
            (review.path.parent / "pictures" / name).unlink(missing_ok=True)
        return {}

    def add_music(self, source, size, name):
        """Takes a sound file from the page. Returns how the page should refer to it."""
        if not 0 < size <= MUSIC_LIMIT:
            raise ValueError("Choose a sound file of up to 300 MB.")
        token, path, whole = self.take(source, size, "music")
        # The file is only ever read as sound. Formats that can point at other files are refused.
        found = subprocess.run(["ffprobe", "-v", "error", "-format_whitelist", "mp3,wav,flac,ogg,aac,aiff,mov,caf,matroska",
                                "-select_streams", "a:0", "-show_entries", "stream=codec_name:format=duration", "-of", "json", str(path)],
                               capture_output=True, text=True)
        data = json.loads(found.stdout or "{}")
        if not whole or found.returncode or not data.get("streams") or not data.get("format", {}).get("duration"):
            path.unlink()
            raise ValueError("That file could not be read as music. Try an MP3, M4A or WAV file.")
        for old in self.music.values():
            old["path"].unlink(missing_ok=True)
        self.music = {token: {"path": path, "name": Path(name).name[:200]}}
        return {"music": token, "seconds": round(float(data["format"]["duration"]), 1)}

    def scene(self, s, name):
        seconds = round(ft.number(s.get("seconds"), 60) * 2) / 2
        if seconds < 1:
            raise ValueError(f"“{name}” needs to last at least one second.")
        return {"name": name, "about": text(s.get("about"), 2000, "A scene's description"),
                "words": ft.tidy(text(s.get("words"), 200, "The words on screen")), "seconds": seconds}

    def brief(self, body):
        """Checks what the page sent, so that only plain, sensible values are used."""
        theme = body.get("theme")
        if theme not in THEMES:
            raise ValueError("Choose a look.")
        scenes, names = [], set()
        if not isinstance(body.get("scenes"), list) or not 1 <= len(body["scenes"]) <= MOST_SCENES:
            raise ValueError(f"A film needs between 1 and {MOST_SCENES} scenes.")
        for i, s in enumerate(body["scenes"], 1):
            name = text(s.get("name"), 60, "A scene's name") or f"Scene {i}"
            while name in names:
                name += f" ({i})"
            names.add(name)
            scenes.append({**self.scene(s, name), "name": name})
        about = text(body.get("about"), 2500, "The description")
        if not about and not any(s["about"] for s in scenes):
            raise ValueError("Say what the movie is about, or describe at least one scene.")
        if sum(s["seconds"] for s in scenes) > LONGEST:
            raise ValueError(f"The film can be up to {LONGEST} seconds long for now.")
        if body.get("sound") not in ("none", "file", "compose"):
            raise ValueError("Choose what to do about music.")
        if body["sound"] == "file" and body.get("music") not in self.music:
            raise ValueError("Choose the music file again.")
        pictures = body.get("pictures") or []
        if not isinstance(pictures, list) or len(pictures) > MOST_PICTURES:
            raise ValueError(f"A film can have up to {MOST_PICTURES} pictures.")
        pictures = [self.wanted_picture(p) for p in pictures]
        return {"title": text(body.get("title"), 80, "The title", needed=True), "about": about, "theme": THEMES[theme][0],
                "mood": THEMES[theme][5], "look": text(body.get("look"), 500, "The look"), "sound": body["sound"], "scenes": scenes}, THEMES[theme], pictures

    def create(self, body):
        brief, (_, back, middle, glow, ink, _), wanted = self.brief(body)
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
                self.fit_music(self.music[body["music"]]["path"], total, work / "music.wav")
            self.storyboard(work, brief["scenes"], total, (back, middle))
            shutil.copytree(HERE / "template", work / "code", ignore=shutil.ignore_patterns("render.sh"))
            values = {"FILM_MS": round(total * 1000), "COUNT": len(starts), "STARTS": ", ".join(str(round(x * 1000)) for x in starts),
                      "BACK": shade(back), "MIDDLE": shade(middle), "GLOW": shade(glow),
                      "BACK_BYTES": ", ".join(f"{c}u8" for c in parts(back))}
            for path in (work / "code").glob("*.blood"):
                path.write_text(re.sub(r"@([A-Z_]+)@", lambda m: str(values[m[1]]), path.read_text()))
            pictures = []
            for item in wanted:
                pictures.append(self.keep_picture(work, item, pictures))
            ft.write(work / "brief.json", {**brief, "pictures": pictures})
            ft.write(work / "preview.captions.json", {"width": 960, "height": 540, "captions": [
                {"id": f"scene{i}", "text": s["words"], "from_ms": round(at * 1000), "to_ms": round((at + s["seconds"]) * 1000),
                 "x": 480.0, "y": 430.0, "size": 34, "weight": 600, "ink": parts(ink), "align": "center"}
                for i, (s, at) in enumerate(zip(brief["scenes"], starts), 1)]})
            ft.write(work / "preview.review.json", {"title": brief["title"], "first": True, "captions_file": "preview.captions.json",
                     "preview_film": "preview.mp4", "pictures": pictures, "scenes": [{"name": s["name"], "from": at, "to": at + s["seconds"], "source": "code/main.blood"}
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

    def add_scene(self, body):
        """Makes the open film longer, with a scene at the end that holds the last picture until its code is written."""
        review = ft.Handler.review
        with ft.LOCK:
            data = self.idle()
            scenes, start = data["scenes"], data["scenes"][-1]["to"]
            name = base = text(body.get("name"), 60, "The scene's name") or f"Scene {len(scenes) + 1}"
            n = 2
            while name in [s["name"] for s in scenes]:
                name, n = f"{base} ({n})", n + 1
            scene = self.scene(body, name)
            text(body.get("about"), 2000, "What happens in the scene", needed=True)
            end = start + scene["seconds"]
            if len(scenes) >= MOST_SCENES:
                raise ValueError(f"A film can have up to {MOST_SCENES} scenes.")
            if end > LONGEST:
                raise ValueError(f"The film can be up to {LONGEST} seconds long for now.")
            self.stretch(end)
            before = self.code_length(lambda ms: max(ms, round(end * 1000)))
            scenes.append({"name": name, "from": start, "to": end, "source": scenes[-1].get("source", ""), "new": {"film_ms": before}})
            if path := review.linked("captions_file"):
                titles = json.loads(path.read_text())
                known, n = [c["id"] for c in titles["captions"]], len(scenes)
                while f"scene{n}" in known:
                    n += 1
                like = titles["captions"][-1] if titles["captions"] else {"x": 480.0, "y": 430.0, "size": 34, "weight": 600, "ink": [240, 245, 250], "align": "center"}
                titles["captions"].append({**like, "id": f"scene{n}", "text": scene["words"], "from_ms": round(start * 1000), "to_ms": round(end * 1000)})
                ft.write(path, titles)
            review.save(data)
            self.rewrite_brief(lambda all: all.append(scene))
        review.add({"text": scene["about"], "kind": "change", "scope": "scene", "t": start + scene["seconds"] / 2})
        return {"name": name, "from": start, "silent": (review.path.parent / "music.wav").exists()}

    def remove_scene(self, body):
        """Cuts a scene out of the open film, with its notes and captions. What follows moves earlier. The page's copy is cut
        at once. The code keeps the scene until Claude takes it out, so a note asks for that, and `cut` says what is left to do."""
        review = ft.Handler.review
        with ft.LOCK:
            data = self.idle()
            scenes, index = data["scenes"], body.get("scene")
            if type(index) is not int or not 0 <= index < len(scenes) or scenes[index]["name"] != body.get("name"):
                raise ValueError("That scene is no longer in the film.")
            if len(scenes) == 1:
                raise ValueError("A film needs at least one scene.")
            scene = scenes.pop(index)
            start, gone = scene["from"], scene["to"] - scene["from"]
            moved = lambda t: t if t <= start else max(start, round(t - gone, 6))
            self.cut(start, scene["to"])
            for s in scenes[index:]:
                s["from"], s["to"] = moved(s["from"]), moved(s["to"])
            end = scenes[-1]["to"]
            asked = {c["note"] for c in data.get("cut", [])}  # these still have to be done, whichever scene they are on
            data["notes"] = [n for n in data["notes"] if n["scene"] != scene["name"] or n["id"] in asked]
            at = lambda t: next((s["name"] for s in reversed(scenes) if t >= s["from"]), scenes[0]["name"])
            for n in data["notes"]:
                n["t"] = moved(n["t"])
                n["frame"] = int(n["t"] * review.info["fps"] + 1e-6)
                if n["scene"] == scene["name"]:
                    n["scene"] = at(n["t"])
            if "new" in scene and all("new" in s for s in scenes[index:]):
                # The code has nothing of this scene yet. Only its length was raised.
                before = scene["new"].get("film_ms")
                if before:
                    self.code_length(lambda ms: max(before, round(end * 1000)))
                    for s in scenes[index:]:
                        s["new"]["film_ms"] = max(before, round(s["from"] * 1000))
            else:
                note = None
                if not data.get("first"):
                    note = max((n["id"] for n in data["notes"]), default=0) + 1
                    data["notes"].append({"id": note, "status": "open", "kind": "change", "scope": "moment", "scene": at(start), "t": round(start, 3),
                                          "frame": int(start * review.info["fps"] + 1e-6), "spot": None, "created": time.strftime("%Y-%m-%d %H:%M"),
                                          "text": f"The scene “{scene['name']}” was deleted here. Take it out of the film's code too."})
                data.setdefault("cut", []).append({"name": scene["name"], "from": start, "to": scene["to"], "note": note})
            if path := review.linked("captions_file"):
                titles = json.loads(path.read_text())
                for c in titles["captions"]:
                    c["from_ms"], c["to_ms"] = (round(moved(c[k] / 1000) * 1000) for k in ("from_ms", "to_ms"))
                titles["captions"] = [c for c in titles["captions"] if c["to_ms"] - c["from_ms"] >= 100]
                ft.write(path, titles)
            review.save(data)
            self.rewrite_brief(lambda all: all.__setitem__(slice(None), [s for s in all if s["name"] != scene["name"]]))
            music = review.path.parent / "music.wav"
            if music.exists() and ft.probe_seconds(music) > end:
                shorter = music.with_name("music.new.wav")
                self.fit_music(music, end, shorter)
                os.replace(shorter, music)
        return {"name": scene["name"]}

    def idle(self):
        """The open film's notes file, if its length may be changed now."""
        if self.busy():
            raise ValueError("The film is still being worked on. Wait for it to finish, or cancel it first.")
        return ft.Handler.review.load()

    def rewrite_brief(self, change):
        path = ft.Handler.review.path.parent / "brief.json"
        if path.is_file():
            brief = json.loads(path.read_text())
            change(brief["scenes"])
            ft.write(path, brief)

    def code_length(self, change):
        """Changes the film's length in its code, in milliseconds, and returns what it was. None if the code does not say."""
        for path in sorted(self.code.rglob("*.blood")):
            source = path.read_text()
            if found := LENGTH.search(source):
                before = int(found[2].replace("_", ""))
                path.write_text(source[:found.start(2)] + str(change(before)) + source[found.end(2):])
                return before
        return None

    def stretch(self, seconds):
        """Makes the page's copy of the film longer, by holding the last picture."""
        self.reshape(lambda sound: ["-vf", "tpad=stop=-1:stop_mode=clone", *(["-af", "apad"] if sound else []), "-t", str(seconds)])

    def cut(self, start, end):
        """Takes a part out of the page's copy of the film."""
        fps = ft.Handler.review.info["fps"]
        total = round(ft.Handler.review.info["duration"] * fps)
        parts = [(a, b) for a, b in ((0, round(start * fps)), (round(end * fps), total)) if b > a]

        def graph(sound):
            lines = [f"[0:v]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS[v{i}]" for i, (a, b) in enumerate(parts)]
            lines += [f"[0:a]atrim={a / fps}:{b / fps},asetpts=PTS-STARTPTS[a{i}]" for i, (a, b) in enumerate(parts) if sound]
            pads = "".join(f"[v{i}]" + (f"[a{i}]" if sound else "") for i in range(len(parts)))
            lines.append(f"{pads}concat=n={len(parts)}:v=1:a={int(sound)}[v]" + ("[a]" if sound else ""))
            return ["-filter_complex", ";".join(lines), "-map", "[v]", *(["-map", "[a]"] if sound else [])]
        self.reshape(graph)

    def reshape(self, how):
        """Replaces the page's copy of the film with a longer or shorter one. `how` gives the options for ffmpeg."""
        review = ft.Handler.review
        film = review.film
        sound = bool(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(film)],
                                    capture_output=True, text=True).stdout.strip())
        folder = Path(tempfile.mkdtemp(prefix="render-", dir=film.parent))
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(film), *how(sound), *(["-c:a", "aac", "-b:a", "256k"] if sound else []),
                            "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(folder / "new.mp4")],
                           check=True, capture_output=True, text=True)
            info = ft.probe(folder / "new.mp4")
            os.replace(folder / "new.mp4", film)
        except subprocess.CalledProcessError as e:
            raise ValueError("The film's length could not be changed: " + (e.stderr or str(e)).strip()[-300:])
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        review.info = info
        if ft.Handler.assistant:
            ft.Handler.assistant.forget()

    def fit_music(self, source, total, to):
        """Cuts music to the film's length, with a short fade at the end."""
        fade = min(1.5, total / 4)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-map", "0:a:0", "-af",
                        f"apad,atrim=0:{total},afade=t=out:st={total - fade}:d={fade}", "-ar", "48000", "-ac", "2",
                        "-c:a", "pcm_s16le", str(to)], check=True, capture_output=True, text=True)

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

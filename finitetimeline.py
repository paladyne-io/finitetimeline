#!/usr/bin/env python3
"""finiteTimeline: review a film in the browser and save notes that an AI assistant can act on.

    python3 finitetimeline.py film.mp4 [--render SCRIPT] [--port 8127] [--no-open]

Notes are saved next to the film, in film.review.json. Python standard library only;
ffprobe and ffmpeg must be installed. The page is only reachable from this computer.

Two optional entries in the notes file make captions editable on the picture. Paths are
relative to the notes file:
    "captions_file"  JSON the film reads its captions from
    "preview_film"   a copy of the film rendered without captions

--render names a program that renders your film, which turns on the render buttons. It is
called as  SCRIPT preview|film FIRST END OUT  and writes frames FIRST up to END to OUT.
"preview" is a quick copy without captions, and "film" is the finished film with them. It is
only ever taken from the command line, because a notes file may come from somebody else.
"""
import argparse
import json
import math
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
LOCK = threading.Lock()


def probe(film):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "json", "-show_entries",
         "stream=width,height,avg_frame_rate:format=duration", str(film)],
        check=True, capture_output=True, text=True).stdout
    data = json.loads(out)
    stream = data["streams"][0]
    num, den = stream["avg_frame_rate"].split("/")
    return {"fps": int(num) / int(den), "duration": float(data["format"]["duration"]),
            "width": stream["width"], "height": stream["height"]}


class Review:
    """The film and its notes file. The file is read again for every request, so edits made
    by an assistant or by hand appear in the page and are never overwritten by an old copy."""

    def __init__(self, film, info):
        self.film, self.info = Path(film), info
        self.path = self.film.with_suffix(".review.json")
        self.thumbs = Path(tempfile.mkdtemp(prefix="film-review-"))

    def load(self):
        data = json.loads(self.path.read_text()) if self.path.exists() else {}
        data.setdefault("scenes", [{"name": "Whole film", "from": 0, "to": self.info["duration"]}])
        data.setdefault("notes", [])
        return data

    def save(self, data):
        write(self.path, {"film": self.film.name, **self.info, **{k: v for k, v in data.items() if k not in self.info and k != "film"}})

    def linked(self, key):
        name = self.load().get(key)
        path = self.path.parent / name if name else None
        return path if path and path.is_file() else None

    def captions(self):
        """Captions are only editable when there is a caption-free copy to draw them on."""
        path = self.linked("captions_file") if self.linked("preview_film") else None
        return json.loads(path.read_text()) if path else {"width": 960, "height": 540, "captions": []}

    def playing(self):
        return self.linked("preview_film") if self.captions()["captions"] else self.film

    def state(self):
        data = self.load()
        return {"film": self.film.name, **self.info, "version": self.playing().stat().st_mtime_ns // 1000000,
                "path": str(self.path), "can_preview": bool(self.linked("preview_film")),
                "scenes": data["scenes"], "notes": data["notes"], "titles": self.captions()}

    def caption(self, body):
        """Changes a caption's text, position or alignment. Anything not sent stays as it is."""
        new = {k: body[k] for k in ("text", "x", "y", "align") if k in body}
        if "text" in new:
            if not isinstance(new["text"], str) or len(new["text"]) > 200:
                raise ValueError("A caption can have up to 200 characters.")
            new["text"] = " ".join(new["text"].split())
        if new.get("align", "left") not in ("left", "center", "right"):
            raise ValueError("Unknown alignment.")
        with LOCK:
            path = self.linked("captions_file")
            data = json.loads(path.read_text()) if path else {"captions": []}
            found = next((c for c in data["captions"] if c["id"] == body.get("id")), None)
            if found is None:
                raise ValueError("That caption is no longer in the film.")
            for key, top in (("x", "width"), ("y", "height")):
                if key in new:
                    new[key] = round(number(new[key], data[top]), 1)
            found.update(new)
            write(path, data)
        return found

    def add(self, body):
        text = body.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            raise ValueError("A note needs some text, up to 4,000 characters.")
        if body.get("kind") not in ("change", "keep") or body.get("scope") not in ("moment", "scene"):
            raise ValueError("Unknown kind of note.")
        t = number(body.get("t"), self.info["duration"])
        spot = body.get("spot")
        if spot is not None:
            spot = {"x": round(number(spot.get("x"), 1), 4), "y": round(number(spot.get("y"), 1), 4)}
        with LOCK:
            data = self.load()
            scene = next((s["name"] for s in reversed(data["scenes"]) if t >= s["from"]), "")
            note = {"id": max((n["id"] for n in data["notes"]), default=0) + 1, "status": "open",
                    "kind": body["kind"], "scope": body["scope"], "scene": scene, "t": round(t, 3),
                    "frame": int(t * self.info["fps"] + 1e-6), "spot": spot, "text": text.strip(),
                    "created": time.strftime("%Y-%m-%d %H:%M")}
            data["notes"].append(note)
            self.save(data)
        return note

    def change(self, note_id, status):
        """Sets a note to open or done. A status of None removes it."""
        if status not in ("open", "done", None):
            raise ValueError("Unknown status.")
        with LOCK:
            data = self.load()
            note = next((n for n in data["notes"] if n["id"] == note_id), None)
            if note is None:
                raise ValueError("That note is no longer in the file.")
            if status:
                note["status"] = status
            else:
                data["notes"].remove(note)
            self.save(data)
        return note

    def thumb(self, index):
        scene = self.load()["scenes"][index]
        middle = (scene["from"] + scene["to"]) / 2
        film = self.playing()
        path = self.thumbs / f"{film.stat().st_mtime_ns}-{middle:.3f}.jpg"
        if not path.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(middle), "-i", str(film),
                            "-frames:v", "1", "-vf", "scale=480:-2", str(path)], check=True)
        return path


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def number(value, top):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Expected a number.")
    return min(max(float(value), 0.0), float(top))


def byte_range(header, size):
    """Returns (first, last) for a Range header, None for the whole file."""
    if not header or not header.startswith("bytes=") or "," in header:
        return None
    first, _, last = header[6:].partition("-")
    try:
        if first:
            span = int(first), min(int(last), size - 1) if last else size - 1
        else:
            span = max(size - int(last), 0), size - 1
    except ValueError:
        return None
    if span[0] > span[1]:
        raise IndexError
    return span


class Render:
    """Runs one render at a time and reports how far it has got."""

    def __init__(self, review, script):
        self.review, self.script = review, script
        self.process, self.status = None, {"state": "idle"}

    def state(self):
        status = dict(self.status)
        if status["state"] == "running":
            status["seconds"] = int(time.time() - status.pop("began"))
        return status

    def start(self, what, index=None):
        film = self.review
        with LOCK:
            if self.status["state"] == "running":
                raise ValueError("A render is already running.")
            total = round(film.info["duration"] * film.info["fps"])
            if what == "scene":
                scenes = film.load()["scenes"]
                if not isinstance(index, int) or not 0 <= index < len(scenes):
                    raise ValueError("That scene is no longer in the film.")
                if not film.linked("preview_film"):
                    raise ValueError("A scene preview needs a caption-free copy of the film.")
                name = scenes[index]["name"]
                first, end = (min(round(scenes[index][k] * film.info["fps"]), total) for k in ("from", "to"))
            elif what == "film":
                name, first, end = "the whole film", 0, total
            else:
                raise ValueError("Unknown kind of render.")
            self.status = {"state": "running", "what": what, "name": name, "percent": 0, "began": time.time()}
        threading.Thread(target=self.run, args=(what, first, end, total), daemon=True).start()

    def run(self, what, first, end, total):
        folder = Path(tempfile.mkdtemp(prefix="render-", dir=self.review.film.parent))
        out, last = folder / "out.mp4", ""
        try:
            command = [str(self.script), "preview" if what == "scene" else "film", str(first), str(end), str(out)]
            self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                            errors="replace", start_new_session=True)
            for line in self.process.stdout:
                last = line.strip() or last
                if found := re.search(r"(\d+)/(\d+)", line):
                    done = min(99, int(100 * int(found[1]) / max(int(found[2]), 1)))
                    self.status["percent"] = max(self.status["percent"], done)
            if self.process.wait() or not out.is_file():
                raise ValueError(last or "The render script wrote no film.")
            if what == "scene":
                self.splice(folder, out, first, end, total)
                message = "The preview is up to date."
            else:
                film = self.review.film
                path = film.with_name(f"{film.stem}_{time.strftime('%Y%m%d-%H%M%S')}.mp4")
                os.replace(out, path)
                message = f"Saved as {path.name}, next to the film you are reviewing."
            self.status = {**self.status, "state": "done", "message": message}
        except (OSError, ValueError, subprocess.CalledProcessError) as e:
            if self.status["state"] == "running":
                detail = (getattr(e, "stderr", None) or str(e)).strip()
                self.status = {**self.status, "state": "failed", "message": detail[-400:]}
        finally:
            self.process = None
            shutil.rmtree(folder, ignore_errors=True)

    def splice(self, folder, part, first, end, total):
        """Puts freshly rendered frames into the preview copy, picture and sound."""
        film, fps = self.review.linked("preview_film"), self.review.info["fps"]
        sound = all(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                    "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.strip() for f in (film, part))
        size = probe(film)
        shape = f"scale={size['width']}:{size['height']},setsar=1,fps={fps},format=yuv420p"
        graph, pads, n = [], "", 0
        for source, a, b in ((0, 0, first), (1, 0, end - first), (0, end, total)):
            if b > a:
                graph.append(f"[{source}:v]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS,{shape}[v{n}]")
                pads += f"[v{n}]"
                if sound:
                    graph.append(f"[{source}:a]atrim={a / fps}:{b / fps},asetpts=PTS-STARTPTS[a{n}]")
                    pads += f"[a{n}]"
                n += 1
        graph.append(f"{pads}concat=n={n}:v=1:a={int(sound)}[v]" + ("[a]" if sound else ""))
        joined = folder / "joined.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(film), "-i", str(part), "-filter_complex", ";".join(graph),
                        "-map", "[v]", *(["-map", "[a]", "-c:a", "aac", "-b:a", "256k"] if sound else []),
                        "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-movflags", "+faststart", str(joined)],
                       check=True, capture_output=True, text=True)
        os.replace(joined, film)

    def cancel(self):
        process = self.process
        if process and self.status["state"] == "running":
            self.status = {**self.status, "state": "cancelled", "message": "The render was cancelled. Nothing was changed."}
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    review = None
    render = None

    def log_message(self, *args):
        pass

    def reply(self, code, body, kind="application/json", cache="no-store"):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        """Other websites must not be able to read or write notes through this server."""
        port = self.server.server_address[1]
        hosts = (f"localhost:{port}", f"127.0.0.1:{port}")
        origin = self.headers.get("Origin")
        if self.headers.get("Host") in hosts and (origin is None or origin in ["http://" + h for h in hosts]):
            return True
        self.close_connection = True
        self.reply(403, {"error": "Only this computer can use the review page."})
        return False

    def do_GET(self):
        if not self.local():
            return
        path = urlsplit(self.path).path
        try:
            if path == "/":
                self.reply(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif path == "/api/review":
                self.reply(200, {**self.review.state(), "render": self.render.state() if self.render else None})
            elif path == "/film":
                self.send_film()
            elif path.startswith("/thumb/") and path[7:].isdigit():
                self.reply(200, self.review.thumb(int(path[7:])).read_bytes(), "image/jpeg", "max-age=86400")
            else:
                self.reply(404, {"error": "Not found."})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except IndexError:
            self.reply(404, {"error": "Not found."})
        except (ValueError, KeyError) as e:
            self.reply(500, {"error": f"The notes file could not be read: {e}"})

    def do_POST(self):
        if not self.local():
            return
        size = int(self.headers.get("Content-Length") or 0)
        if size > 65536 or self.headers.get("Content-Type") != "application/json":
            self.close_connection = True
            return self.reply(400, {"error": "Bad request."})
        try:
            body = json.loads(self.rfile.read(size))
            path = urlsplit(self.path).path
            if path == "/api/add":
                self.reply(200, self.review.add(body))
            elif path == "/api/change":
                self.reply(200, self.review.change(body.get("id"), body.get("status")))
            elif path == "/api/render" and self.render:
                self.render.start(body.get("what"), body.get("scene"))
                self.reply(200, {})
            elif path == "/api/cancel" and self.render:
                self.render.cancel()
                self.reply(200, {})
            elif path == "/api/caption":
                self.reply(200, self.review.caption(body))
            else:
                self.reply(404, {"error": "Not found."})
        except (ValueError, AttributeError, KeyError) as e:
            self.reply(400, {"error": str(e)})

    def send_film(self):
        film = self.review.playing()
        size = film.stat().st_size
        try:
            span = byte_range(self.headers.get("Range"), size)
        except IndexError:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        first, last = span or (0, size - 1)
        self.send_response(206 if span else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(last - first + 1))
        if span:
            self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        self.end_headers()
        with film.open("rb") as f:
            f.seek(first)
            left = last - first + 1
            while left > 0 and (chunk := f.read(min(left, 1 << 18))):
                self.wfile.write(chunk)
                left -= len(chunk)


def main():
    ap = argparse.ArgumentParser(description="Review a film and save notes next to it.")
    ap.add_argument("film", type=Path)
    ap.add_argument("--render", type=Path, metavar="SCRIPT", help="a program that renders your film")
    ap.add_argument("--port", type=int, default=8127)
    ap.add_argument("--no-open", action="store_true", help="do not open the browser")
    args = ap.parse_args()
    if not args.film.is_file():
        ap.error(f"no such film: {args.film}")
    if args.render and not os.access(args.render, os.X_OK):
        ap.error(f"the render script is missing or is not executable: {args.render}")
    for tool in ("ffprobe", "ffmpeg"):
        if not shutil.which(tool):
            ap.error(f"{tool} was not found. On a Mac, install it with: brew install ffmpeg")
    Handler.review = Review(args.film.resolve(), probe(args.film))
    if args.render:
        Handler.render = Render(Handler.review, args.render.resolve())
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Review page: http://localhost:{args.port}\nNotes file:  {Handler.review.path}", flush=True)
    if not args.no_open:
        webbrowser.open(f"http://localhost:{args.port}")
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if Handler.render:
            Handler.render.cancel()


if __name__ == "__main__":
    main()

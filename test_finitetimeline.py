"""Run with: python3 test_finitetimeline.py"""
import json
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import finitetimeline


def call(url, body=None, **headers):
    data = json.dumps(body).encode() if body is not None else None
    if data:
        headers.setdefault("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers)) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


with tempfile.TemporaryDirectory() as folder:
    film = Path(folder) / "film.mp4"
    film.write_bytes(bytes(range(256)))
    r = finitetimeline.Review(film, {"fps": 60.0, "duration": 10.0, "width": 16, "height": 9})
    r.path.write_text(json.dumps({"scenes": [{"name": "A", "from": 0, "to": 4}, {"name": "B", "from": 4, "to": 10}], "mine": 1}))
    finitetimeline.Handler.review = r
    server = ThreadingHTTPServer(("127.0.0.1", 0), finitetimeline.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://localhost:{server.server_address[1]}"

    # Seeking needs byte ranges.
    assert call(base + "/film") == (200, bytes(range(256)))
    assert call(base + "/film", Range="bytes=10-12") == (206, bytes([10, 11, 12]))
    assert call(base + "/film", Range="bytes=-2") == (206, bytes([254, 255]))
    assert call(base + "/film", Range="bytes=250-") == (206, bytes(range(250, 256)))
    assert call(base + "/film", Range="bytes=999-")[0] == 416

    # A note gets its scene and frame, and other content in the file is kept.
    note = {"text": " hi ", "kind": "change", "scope": "moment", "t": 4.5, "spot": {"x": 0.25, "y": 2}}
    code, body = call(base + "/api/add", note)
    saved = json.loads(body)
    assert code == 200 and (saved["scene"], saved["frame"], saved["text"], saved["spot"]) == ("B", 270, "hi", {"x": 0.25, "y": 1.0})
    assert json.loads(r.path.read_text())["mine"] == 1
    assert call(base + "/api/change", {"id": 1, "status": "done"})[0] == 200
    assert r.load()["notes"][0]["status"] == "done"

    # Bad input and other websites are refused.
    for bad in ({**note, "text": " "}, {**note, "t": None}, {**note, "kind": "x"}, {**note, "spot": 3}, []):
        assert call(base + "/api/add", bad)[0] == 400, bad
    assert call(base + "/api/add", note, Origin="https://example.com")[0] == 403
    assert call(base + "/api/review", Host="example.com")[0] == 403
    assert len(r.load()["notes"]) == 1

    assert call(base + "/api/change", {"id": 1, "status": None})[0] == 200
    assert r.load()["notes"] == []

    # Captions are shared with the film, and shown only over a caption-free copy.
    words = Path(folder) / "words.json"
    words.write_text(json.dumps({"width": 960, "height": 540, "captions": [{"id": "a", "text": "old", "x": 1}]}))
    assert r.state()["titles"]["captions"] == [] and r.playing() == film
    (Path(folder) / "clean.mp4").write_bytes(b"clean")
    r.path.write_text(json.dumps({**r.load(), "captions_file": "words.json", "preview_film": "clean.mp4"}))
    assert call(base + "/film")[1] == b"clean"
    assert call(base + "/api/caption", {"id": "a", "text": " new\n words "})[0] == 200
    assert json.loads(words.read_text())["captions"] == [{"id": "a", "text": "new words", "x": 1}]
    assert call(base + "/api/caption", {"id": "a", "x": 480.04, "y": 9999, "align": "center"})[0] == 200
    assert json.loads(words.read_text())["captions"] == [{"id": "a", "text": "new words", "x": 480.0, "y": 540.0, "align": "center"}]
    assert call(base + "/api/caption", {"id": "a", "align": "middle"})[0] == 400
    assert call(base + "/api/caption", {"id": "a", "x": "1"})[0] == 400
    assert call(base + "/api/caption", {"id": "zzz", "text": "x"})[0] == 400
    assert call(base + "/api/caption", {"id": "a", "text": 5})[0] == 400

# Rendering, with a real (tiny) film and a stand-in render script that paints frames red.
def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def wait(render):
    while render.state()["state"] == "running":
        time.sleep(0.05)
    return render.state()


with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    film = folder / "film.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=blue:s=64x36:r=30:d=2", "-f", "lavfi", "-i", "sine=d=2", "-pix_fmt", "yuv420p", film)
    (folder / "clean.mp4").write_bytes(film.read_bytes())
    script = folder / "render.sh"
    script.write_text("""#!/bin/sh
echo "frame 1/2"
n=$(($3 - $2))
ffmpeg -v error -y -f lavfi -i color=red:s=64x36:r=30 -f lavfi -i sine -frames:v $n -shortest -pix_fmt yuv420p "$4"
""")
    script.chmod(0o755)
    r = finitetimeline.Review(film, finitetimeline.probe(film))
    r.path.write_text(json.dumps({"preview_film": "clean.mp4", "scenes": [
        {"name": "A", "from": 0, "to": 0.5}, {"name": "B", "from": 0.5, "to": 1.5}, {"name": "C", "from": 1.5, "to": 2}]}))
    render = finitetimeline.Render(r, script)
    render.start("scene", 1)
    assert wait(render)["state"] == "done", render.state()
    clean = folder / "clean.mp4"
    assert abs(finitetimeline.probe(clean)["duration"] - 2) < 0.05
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", clean, "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         check=True, capture_output=True).stdout
    assert ["R" if raw[i] > 128 else "B" for i in range(0, len(raw), 3)] == ["B"] * 15 + ["R"] * 30 + ["B"] * 15
    render.start("film")
    assert wait(render)["state"] == "done" and len(list(folder.glob("film_*.mp4"))) == 1

    # A failing script says why, and cancelling changes nothing.
    script.write_text("#!/bin/sh\necho no such scene\nexit 1\n")
    render.start("scene", 0)
    assert wait(render)["state"] == "failed" and render.state()["message"] == "no such scene"
    script.write_text("#!/bin/sh\nsleep 30\n")
    before = clean.read_bytes()
    render.start("scene", 0)
    time.sleep(0.3)
    render.cancel()
    assert render.state()["state"] == "cancelled" and clean.read_bytes() == before
    time.sleep(0.3)
    assert not list(folder.glob("render-*"))
print("ok")

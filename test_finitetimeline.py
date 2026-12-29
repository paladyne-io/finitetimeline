"""Run with: python3 test_finitetimeline.py"""
import json
import os
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import finitetimeline
import start
import studio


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
    assert call(base + "/api/caption", {"id": "a", "text": " new\n word\u2019s "})[0] == 200
    assert json.loads(words.read_text())["captions"] == [{"id": "a", "text": "new word's", "x": 1}]
    assert call(base + "/api/caption", {"id": "a", "x": 480.04, "y": 9999, "align": "center"})[0] == 200
    assert json.loads(words.read_text())["captions"] == [{"id": "a", "text": "new word's", "x": 480.0, "y": 540.0, "align": "center"}]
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
    # A finished film gets a new name, or replaces the old one only when asked to.
    before = film.read_bytes()
    assert render.output()["name"] == "film_v2.mp4" and render.output()["can_replace"]
    render.start("film", name="film_v2")
    assert wait(render)["state"] == "done" and (folder / "film_v2.mp4").exists() and film.read_bytes() == before
    assert render.output()["name"] == "film_v3.mp4"
    for bad in ("film_v2.mp4", "FILM.mp4" if (folder / "FILM.mp4").exists() else "film.mp4", "../x", "a/b.mp4", ".hidden", "", None):
        try:
            render.start("film", name=bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    render.start("film", replace=True)
    assert wait(render)["state"] == "done" and film.read_bytes() != before
    saved = r.path.read_text()
    r.path.write_text(saved.replace("clean.mp4", "film.mp4"))
    assert not render.output()["can_replace"]
    try:
        render.start("film", replace=True)
        raise AssertionError("replaced the caption-free copy")
    except ValueError:
        r.path.write_text(saved)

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

# "Make these changes", with a stand-in for Claude Code that follows a plan written by the test.
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder).resolve()
    code, tools = folder / "code", folder / "bin"
    code.mkdir()
    tools.mkdir()
    film, clean = folder / "film.mp4", folder / "clean.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=blue:s=64x36:r=30:d=2", "-pix_fmt", "yuv420p", film)
    clean.write_bytes(film.read_bytes())
    (code / "colour.txt").write_text("blue")
    script = code / "render.sh"
    script.write_text("""#!/bin/sh
c=$(cat "$(dirname "$0")/colour.txt")
[ "$c" != broken ] || { echo "colour.txt: unknown colour"; exit 1; }
ffmpeg -v error -y -f lavfi -i color=$c:s=64x36:r=30 -frames:v $(($3 - $2)) -pix_fmt yuv420p "$4"
""")
    script.chmod(0o755)
    (tools / "claude").write_text(f"""#!{os.sys.executable}
import json, os, sys, time
from pathlib import Path
here = Path({str(folder)!r})
if sys.argv[1] == "auth":
    print(json.dumps({{"loggedIn": not (here / "signed-out").exists()}})); sys.exit()
with (here / "asked").open("a") as f:
    f.write(json.dumps([sys.argv[1:], sys.stdin.read()]) + "\\n")
plan = json.loads((here / "plan").read_text())
step = plan.pop(0) if plan else {{}}
(here / "plan").write_text(json.dumps(plan))
for name, text in step.get("write", {{}}).items():
    Path(name).write_text(text)
time.sleep(step.get("sleep", 0))
print(json.dumps({{"type": "assistant", "message": {{"content": [{{"type": "tool_use", "name": "Edit", "input": {{"file_path": "/x/colour.txt"}}}}]}}}}))
print(json.dumps({{"type": "result", "is_error": "error" in step, "result": step.get("error", ""), "session_id": "s1",
                   "structured_output": {{"notes": [{{"id": 1, "done": step.get("done", True), "reply": "It is red now."}}], "scenes": step.get("scenes", [])}}}}))
""")
    (tools / "claude").chmod(0o755)
    os.environ["PATH"] = f"{tools}:{os.environ['PATH']}"
    r = finitetimeline.Review(film, finitetimeline.probe(film))
    r.path.write_text(json.dumps({"preview_film": "clean.mp4", "scenes": [{"name": "A", "from": 0, "to": 1}, {"name": "B", "from": 1, "to": 2}]}))
    r.add({"text": "Make it red", "kind": "change", "scope": "moment", "t": 1.5})
    helper = finitetimeline.Assistant(r, finitetimeline.Render(r, script), code)
    original, first_code, first_script = clean.read_bytes(), helper.files(), script.read_text()

    def act(*plan, wanted=None):
        (folder / "asked").write_text("")
        (folder / "plan").write_text(json.dumps(plan))
        helper.start(wanted)
        return wait(helper)

    asked = lambda: [json.loads(line) for line in (folder / "asked").read_text().splitlines()]
    untouched = lambda: helper.files() == first_code and clean.read_bytes() == original and r.load()["notes"][0]["status"] == "open"

    # A change that breaks the build is sent back once, then previewed and checked. The script is protected.
    state = act({"write": {"colour.txt": "broken"}}, {"write": {"colour.txt": "red", "render.sh": "#!/bin/sh\nexit 9\n"}, "scenes": ["A", "B"]}, {})
    assert state["state"] == "done" and state["can_undo"] and "colour.txt" in state["message"], state
    assert len(asked()) == 3 and "Make it red" in asked()[0][1] and "unknown colour" in asked()[1][1] and "--resume" in asked()[1][0]
    assert "--restricted" in asked()[0][0] and "Bash" not in " ".join(asked()[0][0])
    assert (code / "colour.txt").read_text() == "red" and script.read_text() == first_script
    note = r.load()["notes"][0]
    assert note["status"] == "done" and note["reply"] == "It is red now." and clean.read_bytes() != original
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", clean, "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         check=True, capture_output=True).stdout
    assert min(raw[::3]) > 128, "both scenes named in the answer should have been rendered again"

    # Undo refuses to lose later work, then puts everything back.
    (code / "colour.txt").write_text("green")
    try:
        helper.undo()
        raise AssertionError("undid over later work")
    except ValueError:
        (code / "colour.txt").write_text("red")
    helper.undo()
    assert untouched() and "reply" not in r.load()["notes"][0] and not helper.state()["can_undo"]

    # The scene the person asked to preview is rendered too, even when the notes are about another.
    act({"write": {"colour.txt": "red"}}, {}, wanted=0)
    first = subprocess.run(["ffmpeg", "-v", "error", "-i", clean, "-frames:v", "1", "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           check=True, capture_output=True).stdout
    assert first[0] > 128
    helper.undo()
    assert untouched()

    # Failing, refusing and cancelling all leave the film as it was.
    broken = {"write": {"colour.txt": "broken", "new.txt": "x"}}
    assert act(broken, {"write": {"new.txt": "y"}}, {"write": {"new.txt": "z"}}, {"write": {"new.txt": "w"}})["state"] == "failed" and untouched()
    assert "unknown colour" in helper.state()["message"]
    assert act({"error": "Usage limit reached"})["state"] == "failed" and "Usage limit" in helper.state()["message"] and untouched()
    state = act({"done": False})
    assert state["state"] == "done" and "Nothing was changed" in state["message"] and untouched() and r.load()["notes"][0]["reply"]
    (folder / "plan").write_text(json.dumps([{"write": {"colour.txt": "red"}, "sleep": 30}]))
    helper.start()
    time.sleep(1)
    helper.cancel()
    assert wait(helper)["state"] == "cancelled" and untouched()
    (folder / "signed-out").touch()
    try:
        helper.start()
        raise AssertionError("started while signed out")
    except ValueError as e:
        assert "claude auth login" in str(e)

# The welcome page: making, opening and closing films, without Bloodshot.
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder).resolve()
    studio.FILMS, studio.DEMO, studio.SETTINGS = folder / "films", folder / "demo", folder / "settings.json"
    studio.find_bloodshot = lambda: None
    H = finitetimeline.Handler
    H.review = H.render = H.assistant = None
    H.studio = studio.Studio()
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://localhost:{server.server_address[1]}"
    post = lambda path, body: call(base + path, body)

    assert b"Create a new movie" in call(base + "/")[1] and call(base + "/check.js")[0] == 200
    assert call(base + "/api/review")[0] == 409 and post("/api/add", {})[0] == 409
    assert json.loads(call(base + "/api/studio")[1])["films"] == []

    # Music is read, and other files are refused.
    tune = folder / "tune.wav"
    ffmpeg("-f", "lavfi", "-i", "sine=d=9", tune)
    raw = {"Content-Type": "application/octet-stream", "X-Name": "tune.wav"}
    send = lambda data: urllib.request.urlopen(urllib.request.Request(base + "/api/music", data, raw))
    music = json.load(send(tune.read_bytes()))
    assert music["seconds"] == 9
    for junk in (b"not music", b"ffconcat version 1.0\nfile /etc/hosts\n", b""):
        try:
            send(junk)
            raise AssertionError("took junk as music")
        except urllib.error.HTTPError as e:
            assert e.code == 400

    wish = {"title": "\u6625 Spring!", "about": "", "look": "", "theme": "paper", "sound": "file", "music": music["music"], "scenes": [
        {"name": "Same", "about": "A bud @COUNT@ opens \"now\"", "words": "Hello", "seconds": 1}, {"name": "Same", "about": "", "words": "", "seconds": 1.6}]}
    for bad in ({"title": " "}, {"theme": "x"}, {"scenes": []}, {"scenes": [{"seconds": 0, "about": "x"}]}, {"scenes": [{"seconds": "9", "about": "x"}]},
                {"scenes": [{"about": "", "seconds": 5}]}, {"sound": "file", "music": "../x"}, {"sound": "loud"}, {"scenes": [{"about": "x", "seconds": 60}] * 4}):
        assert post("/api/create", {**wish, **bad})[0] == 400, bad
    assert not studio.FILMS.exists() or not list(studio.FILMS.iterdir())
    code, body = post("/api/create", wish)
    assert code == 200, body
    home = studio.FILMS / json.loads(body)["id"]
    assert home.name == "spring" and (home / "music.wav").exists()
    seen = json.loads(call(base + "/api/review")[1])
    assert seen["title"] == wish["title"] and seen["first"] and seen["render"] is None and abs(seen["duration"] - 2.5) < 0.05
    assert [(s["name"], s["from"], s["to"]) for s in seen["scenes"]] == [("Same", 0, 1), ("Same (2)", 1, 2.5)]
    assert [n["scene"] for n in seen["notes"]] == ["Same", "Same"] and "@COUNT@" in seen["notes"][1]["text"]
    assert seen["titles"]["captions"][0]["text"] == "Hello"
    source = (home / "code/main.blood").read_text() + (home / "code/shaders.blood").read_text()
    assert "FILM_MS: u64 = 2500" in source and "[u64; 2] = [0, 1000]" in source and "@" not in source and "bud" not in source

    # A second film with the same title does not touch the first. Finished films get the film's name.
    assert json.loads(post("/api/create", {**wish, "sound": "none"})[1])["id"] == "spring_2"
    assert finitetimeline.Render(H.review, "x").output()["name"] == "spring_2.mp4"
    assert post("/api/close", {})[0] == 200 and call(base + "/api/review")[0] == 409
    assert [f["id"] for f in json.loads(call(base + "/api/studio")[1])["films"]] == ["spring_2", "spring"]
    assert call(base + "/cover/spring")[0] == 200 and call(base + "/cover/..")[0] == 404
    assert post("/api/open", {"id": "../demo"})[0] == 400
    assert post("/api/open", {"id": "demo"})[0] == 200 and studio.DEMO.is_dir()
    shown = json.loads(call(base + "/api/review")[1])
    assert shown["demo"] and len(shown["scenes"]) == 2 and shown["titles"]["captions"]

# Setup compares versions by number, not by letter.
assert start.older("2.1.9", "2.1.10") and not start.older("10.0", "9.9") and not start.older("", "1.0")
have = lambda *states: [{"state": s} for s in states]
assert start.summary(have("ok", "ok")) == "No installations or updates are required."
assert "1 update is available" in start.summary(have("ok", "old")) and not start.summary(have("old", "missing"))
print("ok")

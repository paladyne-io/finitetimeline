"""Run with: python3 app/test_finitetimeline.py"""
import json
import os
import shutil
import subprocess
import sys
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

# Fast renders. This stand-in draws each frame in the colour written for it, and notes what it was asked to do.
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder).resolve()
    film, clean, script, asked = folder / "it's.mp4", folder / "clean.mp4", folder / "render.py", folder / "asked"
    ffmpeg("-f", "lavfi", "-i", "color=black:s=64x36:r=30:d=2", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest", "-pix_fmt", "yuv420p", film)
    clean.write_bytes(film.read_bytes())
    script.write_text(f"""#!{sys.executable}
import hashlib, os, subprocess, sys
from pathlib import Path
what, first, end, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]  # knows check-preview
here = Path(__file__).parent
with (here / "asked").open("a") as f:
    f.write(f"{{what}} {{first}}-{{end}} {{'built' if os.environ.get('ALREADY_BUILT') else 'build'}}\\n")
levels = [int(x) for x in (here / "levels").read_text().split()][first:end]
if what == "sound":
    pitch = (here / "pitch").read_text()
    if pitch == "none":
        sys.exit("--audio-out: film has no audio tracks")
    sys.exit(subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={{pitch}}:d=2", out]).returncode)
if what.startswith("check"):
    for look in range(2):
        for n, level in enumerate(levels):
            print("frame-sha256", first + n, "repeat" if n and levels[n - 1] == level else hashlib.sha256(bytes([look, level])).hexdigest())
if what == "part" and (here / "stop").exists() and first:
    sys.exit("stopped")
raw = b"".join(bytes([level]) * 64 * 36 for level in levels)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "64x36", "-r", "30", "-i", "-", "-pix_fmt", "yuv420p", out], input=raw, check=True)
""")
    script.chmod(0o755)
    level = lambda a=40, b=120, c=200: (folder / "levels").write_text(" ".join(map(str, [a] * 15 + [b] * 30 + [c] * 15)))
    level()
    (folder / "pitch").write_text("300")
    r = finitetimeline.Review(film, finitetimeline.probe(film))
    r.path.write_text(json.dumps({"preview_film": "clean.mp4", "captions_file": "captions.json", "scenes": [
        {"name": "A", "from": 0, "to": 0.5}, {"name": "B", "from": 0.5, "to": 1.5}, {"name": "C", "from": 1.5, "to": 2}]}))
    words = {"id": "a", "text": "Hi", "x": 5, "y": 5, "from_ms": 600, "to_ms": 1400}
    (folder / "captions.json").write_text(json.dumps({"width": 64, "height": 36, "captions": [words]}))
    render = finitetimeline.Render(r, script)
    render.QUICK = 0  # treat this as a slow film

    def did(*args, state="done", **how):
        asked.write_text("")
        render.start(*args, **how).join()
        assert render.state()["state"] == state, render.state()
        return [line.split()[0] + " " + line.split()[1] for line in asked.read_text().splitlines()]

    def shades(path):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], check=True, capture_output=True).stdout
        assert len(raw) == 60
        return [round(raw[n] / 10) * 10 for n in (0, 14, 15, 44, 45, 59)]

    def crossings(path, start):
        """Tells how high the sound is, from how often it changes sign in half a second."""
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", "0.4", "-i", path, "-vn", "-ac", "1", "-f", "s16le", "-"], check=True, capture_output=True).stdout
        up = [raw[i + 1] < 128 for i in range(0, len(raw), 2)]
        return sum(a != b for a, b in zip(up, up[1:])) / 0.8

    everything = ["check 0-60", "sound 0-60", "part 0-15", "part 15-45", "part 45-60"]
    assert not render.output()["kept"] and render.output()["can_be_fast"]
    assert did("film", name="one") == everything and shades(folder / "one.mp4") == [40, 40, 120, 120, 200, 200]
    assert [line.split()[2] for line in asked.read_text().splitlines()] == ["build"] + ["built"] * 4
    assert render.output()["kept"] and "again" not in render.state()["message"]
    # Only what changed is rendered: nothing, the sound, one scene, a caption, or everything when asked.
    (folder / "pitch").write_text("900")
    assert did("film", name="two") == everything[:2] and shades(folder / "two.mp4") == shades(folder / "one.mp4")
    assert "No scene had changed" in render.state()["message"]
    assert abs(crossings(folder / "one.mp4", 1) - 300) < 30 and abs(crossings(folder / "two.mp4", 1) - 900) < 60
    level(b=80)
    assert did("film", name="three") == everything[:2] + ["part 15-45"] and shades(folder / "three.mp4") == [40, 40, 80, 80, 200, 200]
    assert "1 of 3 scenes" in render.state()["message"]
    words["x"] += .1
    (folder / "captions.json").write_text(json.dumps({"width": 64, "height": 36, "captions": [words]}))
    assert did("film", name="four") == everything[:2] + ["part 15-45"]
    assert did("film", name="five", full=True) == everything and len(list(render.kept.glob("*.mp4"))) == 3
    # A scene that moved is found again. The old scenes stay until the film is finished, and finished ones survive a failure.
    data = json.loads(r.path.read_text())
    data["scenes"] = [{"name": "C", "from": 0, "to": 0.5}, {"name": "B", "from": 0.5, "to": 1.5}, {"name": "A", "from": 1.5, "to": 2}]
    r.path.write_text(json.dumps(data))
    level(200, 80, 40)
    assert did("film", name="six") == everything[:2] and shades(folder / "six.mp4") == [200, 200, 80, 80, 40, 40]
    level(10, 20, 30)
    (folder / "stop").touch()
    assert did("film", name="seven", state="failed") == everything[:4] and not (folder / "seven.mp4").exists()
    (folder / "stop").unlink()
    assert did("film", name="seven") == everything[:2] + everything[3:]

    # A preview renders its scene, unless only the sound is different. It never believes notes about another copy of the film.
    old = clean.read_bytes()
    assert did("scene", 1) == ["preview 15-45", "check-preview 15-45"] and shades(clean) == [0, 0, 20, 20, 0, 0]
    (folder / "pitch").write_text("300")
    assert did("scene", 1) == ["check-preview 15-45", "sound 0-60"] and shades(clean) == [0, 0, 20, 20, 0, 0]
    assert abs(crossings(clean, .6) - 300) < 30 and crossings(clean, 1.55) < 30 and "only its sound" in render.state()["message"]
    level(10, 220, 30)
    assert did("scene", 1) == ["check-preview 15-45", "preview 15-45"] and shades(clean)[2:4] == [220, 220]
    clean.write_bytes(old)
    assert did("scene", 1) == ["preview 15-45", "check-preview 15-45"] and shades(clean)[2:4] == [220, 220]
    # A film without sound works too.
    (folder / "pitch").write_text("none")
    assert did("film", name="silent") == everything[:2] + ["part 15-45"] and crossings(folder / "silent.mp4", 1) == 0
    assert did("scene", 1)[-1] == "sound 0-60"
    # A quick film is always rendered whole.
    del render.QUICK
    assert render.output()["quick"] and did("film", name="quick") == ["film 0-60"] and did("scene", 0) == ["preview 0-15"]

# Every render script that comes with the program knows all the words.
for path in ("template/render.sh", "examples/demo/render.sh", "examples/bloodshot-render.sh"):
    text = (studio.HERE / path).read_text()
    assert all(word in text for word in ("preview)", "film)", "part)", "sound)", "check|check-preview)", "ALREADY_BUILT")), path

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
    # A still shows the note's own frame, and a note at the very end, past the last frame, shows the last one.
    numbered = folder / "numbered.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=black:s=64x36:r=30:d=2,geq=lum='16+N*3':cb=128:cr=128", "-pix_fmt", "yuv420p", "-qp", "0", numbered)
    stills = finitetimeline.Review(numbered, finitetimeline.probe(numbered))
    stills.path.write_text(json.dumps({"preview_film": "numbered.mp4"}))
    finitetimeline.Assistant(stills, None, code).shoot([{"id": n, "frame": n} for n in (0, 1, 29, 30, 31, 45, 59, 60)], folder)
    grey = lambda name: subprocess.run(["ffmpeg", "-v", "error", "-i", folder / name, "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                                       check=True, capture_output=True).stdout[0]
    for number in (0, 1, 29, 30, 31, 45, 59, 60):
        ffmpeg("-i", numbered, "-vf", f"select=eq(n\\,{min(number, 59)}),scale=960:-2", "-frames:v", "1", "-update", "1", folder / "right.jpg")
        assert abs(grey(f"note-{number}.jpg") - grey("right.jpg")) < 2, number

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

    # Notes and captions can be changed while Claude works. A new note stays open, even with the number of one that was removed.
    captions = code / "captions.json"
    captions.write_text(json.dumps({"width": 960, "height": 540, "captions": [{"id": "a", "text": "Old", "x": 1, "y": 1, "align": "left"}]}))
    saved = r.load()
    r.save({**saved, "captions_file": "code/captions.json"})
    caption = lambda: r.captions()["captions"][0]["text"]

    def meanwhile(step, change):
        (folder / "plan").write_text(json.dumps([{**step, "sleep": 2}]))
        helper.start()
        time.sleep(1)
        change()
        return wait(helper)["state"]

    # A scene counts as made when its note is done, and as new again after Undo.
    r.save({**saved, "scenes": [saved["scenes"][0], {**saved["scenes"][1], "new": {"film_ms": 1000}}]})
    assert act({"write": {"colour.txt": "red"}}, {})["state"] == "done" and "new" not in r.load()["scenes"][1]
    assert "A scene with `new`" in asked()[0][1]
    helper.undo()
    assert r.load()["scenes"][1]["new"] == {"film_ms": 1000}
    # Claude is told about deleted scenes, everything after them is rendered again, and Undo brings the task back.
    cut = [{"name": "Gone", "from": 0.5, "to": 0.7, "note": 1}, {"name": "Also gone", "from": 0.5, "to": 0.6, "note": 9}]
    r.save({**saved, "cut": cut})
    assert act({"write": {"colour.txt": "red"}}, {})["state"] == "done" and r.load()["cut"] == []
    assert "Also gone" in asked()[0][1] and "deleted from the film" in asked()[0][1]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", clean, "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], check=True, capture_output=True).stdout
    assert min(raw[::3]) > 128
    helper.undo()
    assert r.load()["cut"] == cut
    r.save({**saved, "captions_file": "code/captions.json"})

    def swap():
        r.change(1, None)
        assert r.add({"text": "Something else", "kind": "change", "scope": "moment", "t": 1.5})["id"] == 1
        r.caption({"id": "a", "text": "New"})

    assert meanwhile({"write": {"colour.txt": "red"}}, swap) == "done"
    note = r.load()["notes"][0]
    assert note["text"] == "Something else" and note["status"] == "open" and "reply" not in note and caption() == "New", note
    r.caption({"id": "a", "text": "Newer"})
    helper.undo()
    assert caption() == "Newer"
    # The captions are in the code folder here, and a failure puts back the code but not them.
    assert meanwhile({"write": {"colour.txt": "red"}, "error": "Usage limit"}, lambda: r.caption({"id": "a", "text": "Newest"})) == "failed"
    assert caption() == "Newest"
    r.save(saved)
    captions.unlink()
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

    # Pictures are checked, stored under plain names, and served only when the film has them.
    ffmpeg("-f", "lavfi", "-i", "color=red:s=64x40", "-frames:v", "1", folder / "red.png")
    red = (folder / "red.png").read_bytes()
    ffmpeg("-f", "lavfi", "-i", "color=red:s=2000x40", "-frames:v", "1", folder / "wide.png")
    ffmpeg("-f", "lavfi", "-i", "color=red:s=64x40", "-frames:v", "1", folder / "red.jpg")
    def picture(data):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(base + "/api/picture", data, raw)))["picture"]
        except urllib.error.HTTPError as e:
            assert e.code == 400
    for junk in (b"", b"not a picture", red[:len(red) // 2], (folder / "wide.png").read_bytes(), (folder / "red.jpg").read_bytes()):
        assert picture(junk) is None
    prop = {"picture": picture(red), "name": "../../My Screen.PNG", "use": "prop", "about": "The app"}
    for bad in ({"use": "show"}, {"picture": "../x"}, {"picture": None}, {"about": "x" * 501}):
        assert post("/api/open", {"id": "spring"})[0] == 200 and post("/api/add-picture", {**prop, **bad})[0] == 400, bad
        assert post("/api/create", {**wish, "pictures": [{**prop, **bad}]})[0] == 400, bad
    assert post("/api/open", {"id": "spring"})[0] == 200
    assert json.loads(post("/api/add-picture", prop)[1])["file"] == "my-screen.png"
    assert json.loads(post("/api/add-picture", {**prop, "name": "\u6625.png", "use": "reference"})[1])["file"] == "picture.png"
    assert json.loads(post("/api/add-picture", prop)[1])["file"] == "my-screen-2.png"
    assert call(base + "/picture/my-screen.png")[1] == red == (home / "pictures/my-screen.png").read_bytes()
    for path in ("../music.wav", "..%2Fmusic.wav", "nothing.png"):
        assert call(base + "/picture/" + path)[0] == 404, path
    note = {"text": "Use it", "kind": "change", "scope": "moment", "t": 0}
    assert json.loads(post("/api/add", {**note, "picture": "my-screen.png"})[1])["picture"] == "my-screen.png"
    assert "picture" not in json.loads(post("/api/add", {**note, "picture": "nothing.png"})[1])
    # One that the code shows cannot be removed, because the film would not render.
    main = home / "code/main.blood"
    source = main.read_text()
    main.write_text(source + '// "/my-screen.png"')
    assert post("/api/remove-picture", {"file": "my-screen.png"})[0] == 400 and post("/api/remove-picture", {"file": "../music.wav"})[0] == 400
    main.write_text(source)
    assert post("/api/remove-picture", {"file": "my-screen.png"})[0] == 200 and not (home / "pictures/my-screen.png").exists()
    seen = json.loads(call(base + "/api/review")[1])
    assert [p["file"] for p in seen["pictures"]] == ["picture.png", "my-screen-2.png"] and not any("picture" in n for n in seen["notes"])

    # A second film with the same title does not touch the first. Finished films get the film's name.
    assert json.loads(post("/api/create", {**wish, "sound": "none", "pictures": [prop]})[1])["id"] == "spring_2"
    assert (studio.FILMS / "spring_2/pictures/my-screen.png").read_bytes() == red and json.loads(call(base + "/api/review")[1])["pictures"][0]["use"] == "prop"
    assert finitetimeline.Render(H.review, studio.HERE / "template/render.sh").output()["name"] == "spring_2.mp4"

    # A scene added at the end makes the film, its code, its captions and its brief longer. Removing it puts them back.
    folder = studio.FILMS / "spring_2"
    look = lambda: json.loads(call(base + "/api/review")[1])
    length = lambda: finitetimeline.probe(folder / "preview.mp4")["duration"]
    stored = lambda: ((folder / "code/main.blood").read_text(), json.loads((folder / "brief.json").read_text()), look()["scenes"], look()["notes"], look()["titles"])
    before = stored()
    for bad in ({"seconds": 5}, {"about": "x"}, {"about": "x", "seconds": 0}, {"about": "x", "seconds": "5"}, {"about": "x" * 2001, "seconds": 5}):
        assert post("/api/add-scene", bad)[0] == 400, bad
    drop = lambda i, name=None: post("/api/remove-scene", {"scene": i, "name": name or look()["scenes"][i]["name"]})[0]
    assert stored() == before and post("/api/remove-scene", {})[0] == 400 and drop(0, "Other") == 400 and drop(1.0, "Same (2)") == 400
    code, body = post("/api/add-scene", {"name": "Same", "about": "It ends.", "words": "Bye", "seconds": 1.5})
    assert code == 200 and json.loads(body)["name"] == "Same (3)", body
    seen = look()
    assert abs(length() - 4) < 0.05 and abs(seen["duration"] - 4) < 0.05 and "FILM_MS: u64 = 4000" in stored()[0]
    assert [(s["from"], s["to"], "new" in s) for s in seen["scenes"]] == [(0, 1, False), (1, 2.5, False), (2.5, 4, True)]
    assert (seen["notes"][-1]["text"], seen["notes"][-1]["scene"], seen["notes"][-1]["status"]) == ("It ends.", "Same (3)", "open")
    last = seen["titles"]["captions"][-1]
    assert (last["text"], last["from_ms"], last["to_ms"]) == ("Bye", 2500, 4000) and len(stored()[1]["scenes"]) == 3
    assert len({c["id"] for c in seen["titles"]["captions"]}) == 3
    # Opening the film again finds the same length, and a second new scene follows the first.
    assert post("/api/close", {})[0] == 200 and post("/api/open", {"id": "spring_2"})[0] == 200 and abs(look()["duration"] - 4) < 0.05
    assert post("/api/add-scene", {"about": "More", "seconds": 1})[0] == 200 and abs(length() - 5) < 0.05
    assert post("/api/add-scene", {"about": "Too long", "seconds": 60})[0] == 200 and post("/api/add-scene", {"about": "x", "seconds": 60})[0] == 200
    assert post("/api/add-scene", {"about": "x", "seconds": 60})[0] == 400
    # Scenes that are not in the code yet go without a trace, in any order.
    for index, left in ((4, 65), (3, 64), (2, 62.5), (2, 2.5)):
        assert drop(index) == 200 and abs(length() - left) < 0.05
    assert stored() == before and "cut" not in json.loads((folder / "preview.review.json").read_text())

    # Deleting a scene that is in the code moves what follows, and leaves a note until the code is changed too.
    saved = json.loads((folder / "preview.review.json").read_text())
    saved.pop("first")
    saved["scenes"] = [{"name": n, "from": a, "to": b} for n, a, b in (("A", 0, 1), ("B", 1, 1.5), ("C", 1.5, 2.5))]
    saved["notes"] = [{"id": i, "status": "open", "kind": "change", "scope": "moment", "scene": s, "t": t, "frame": int(t * 60), "spot": None, "text": s} for i, s, t in ((1, "A", 0.5), (2, "B", 1.2), (3, "C", 2))]
    (folder / "preview.review.json").write_text(json.dumps(saved))
    titles = json.loads((folder / "preview.captions.json").read_text())
    titles["captions"] = [{**titles["captions"][0], "id": i, "from_ms": a, "to_ms": b} for i, a, b in (("a", 0, 1000), ("b", 1000, 1500), ("over", 800, 2000), ("c", 1500, 2500))]
    (folder / "preview.captions.json").write_text(json.dumps(titles))
    code = stored()[0]
    assert drop(1) == 200 and abs(length() - 2) < 0.05
    seen = look()
    assert [(s["name"], s["from"], s["to"]) for s in seen["scenes"]] == [("A", 0, 1), ("C", 1, 2)]
    assert [(c["id"], c["from_ms"], c["to_ms"]) for c in seen["titles"]["captions"]] == [("a", 0, 1000), ("over", 800, 1500), ("c", 1000, 2000)]
    assert [(n["id"], n["scene"], n["t"], n["frame"]) for n in seen["notes"]] == [(1, "A", 0.5, 30), (3, "C", 1.5, 90), (4, "C", 1, 60)] and "deleted here" in seen["notes"][2]["text"]
    assert stored()[0] == code and [s["name"] for s in stored()[1]["scenes"]] == ["Same", "Same (2)"]
    # The note about B outlives the scene it was on.
    assert drop(1) == 200 and [(n["id"], n["scene"]) for n in look()["notes"]] == [(1, "A"), (4, "A"), (5, "A")]
    assert [(c["name"], c["from"], c["to"], c["note"]) for c in json.loads((folder / "preview.review.json").read_text())["cut"]] == [("B", 1, 1.5, 4), ("C", 1, 2, 5)]
    assert drop(0) == 400 and abs(length() - 1) < 0.05

    assert post("/api/close", {})[0] == 200 and call(base + "/api/review")[0] == 409
    assert [f["id"] for f in json.loads(call(base + "/api/studio")[1])["films"]] == ["spring_2", "spring"]
    assert call(base + "/cover/spring")[0] == 200 and call(base + "/cover/..")[0] == 404
    assert post("/api/open", {"id": "../demo"})[0] == 400
    assert post("/api/open", {"id": "demo"})[0] == 200 and studio.DEMO.is_dir()
    shown = json.loads(call(base + "/api/review")[1])
    assert shown["demo"] and len(shown["scenes"]) == 3 and shown["title"] == "Demo" and shown["titles"]["captions"] and not shown["notes"]

# Setup compares versions by number, not by letter.
assert start.older("2.1.9", "2.1.10") and not start.older("10.0", "9.9") and not start.older("", "1.0")
have = lambda *states: [{"state": s} for s in states]
assert start.summary(have("ok", "ok")) == "No installations or updates are required."
assert "1 update is available" in start.summary(have("ok", "old")) and not start.summary(have("old", "missing"))
assert not start.summary(have("ok", "untested"))

# Setup installs the tested version of Bloodshot, never offers a newer one, and points out any other version.
assert start.TESTED[:7] in (finitetimeline.HERE / "docs/guide.md").read_text()
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder).resolve()
    git = lambda *a: subprocess.run(["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "one")
    studio.find_bloodshot, studio.bloodshot_ready, tested = lambda: folder, lambda f: True, start.TESTED
    start.MAC, start.platform = True, type("Mac", (), {"machine": lambda: "arm64", "mac_ver": lambda: ("26.0",)})
    other = start.check_bloodshot(True)
    assert other["state"] == "untested" and f"git checkout --quiet {tested}" in other["fix"] and "pull" not in other["fix"], other
    start.TESTED = git("rev-parse", "HEAD")
    same = start.check_bloodshot(True)
    assert same["state"] == "ok" and "Do not update" in same["note"] and "fix" not in same, same
    start.TESTED, studio.find_bloodshot = tested, lambda: None
    assert f"git checkout --quiet {tested}" in start.check_bloodshot(True)["fix"]

# Starting it again opens the copy that runs, replaces it if the program has changed since, and leaves other folders' copies alone.
with tempfile.TemporaryDirectory() as folder:
    folder, began = Path(folder).resolve(), []
    for name in ("one", "two"):
        (folder / name / "app").mkdir(parents=True)
        for f in ("start.py", "studio.py", "finitetimeline.py", "welcome.html", "index.html", "check.js"):
            shutil.copy(finitetimeline.APP / f, folder / name / "app")
    env = {**os.environ, "FINITETIMELINE_FILMS": str(folder / "films"), "FINITETIMELINE_DEMO": str(folder / "demo")}
    env.pop("FINITETIMELINE_SETTINGS", None)

    def begin(name):
        began.append(subprocess.Popen([os.sys.executable, "-u", "app/start.py", "--no-open", "--port", "8370"], cwd=folder / name, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True))
        said = ""
        while "running at" not in said:
            said += began[-1].stdout.readline() or "(ended) running at"
        return said

    try:
        assert "8370" in begin("one")
        assert "already running at http://localhost:8370" in begin("one") and began[1].wait(10) == 0
        assert "http://localhost:8371" in begin("two")
        with (folder / "one/app/studio.py").open("a") as f:
            f.write("# changed\n")
        said = begin("one")
        assert "takes its place" in said and "http://localhost:8370" in said, said
        assert began[0].wait(10) == 0 and began[2].poll() is None and began[3].poll() is None
    finally:
        for p in began:
            p.kill()
            p.communicate()
print("ok")

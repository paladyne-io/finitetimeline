#!/usr/bin/env python3
"""Checks what finiteTimeline needs, offers to install or update it, and opens the welcome page.

Start it with ./start.command, which finds a suitable Python first.
"""
import argparse
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path

import finitetimeline as ft
import studio

MAC = sys.platform == "darwin"
SOURCE = "https://github.com/anomalyco/bloodshot.git"


def out(*command, timeout=60, **more):
    """What a command prints, or None if it is missing, fails or hangs."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, **more)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def version(text):
    found = re.search(r"\d+(\.\d+)+", text or "")
    return found[0] if found else ""


def older(a, b):
    return bool(a and b) and [int(x) for x in a.split(".")] < [int(x) for x in b.split(".")]


def brew_outdated(name):
    """Homebrew ends with an error code when it does find something, so only its words count."""
    done = subprocess.run(["brew", "outdated", "--quiet", name], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return name in done.stdout.split()


def brew(verb, name):
    return f"brew {verb} {name}" if shutil.which("brew") else None


def check_python(updates):
    item = {"name": "Python", "state": "ok", "detail": platform.python_version()}
    found = re.search(r"/Cellar/(python@[\d.]+)/", os.path.realpath(sys.executable))
    if updates and found and shutil.which("brew") and brew_outdated(found[1]):
        item.update(state="old", fix=f"brew upgrade {found[1]}")
    return item


def check_ffmpeg(updates):
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return {"name": "ffmpeg", "state": "missing", "needed": True, "gives": "It plays, cuts and joins film files.",
                "fix": brew("install", "ffmpeg"), "note": None if shutil.which("brew") else
                "Install Homebrew from https://brew.sh first, then run this again." if MAC else "Install ffmpeg with your system's package manager."}
    item = {"name": "ffmpeg", "state": "ok", "detail": version(out("ffmpeg", "-version"))}
    if updates and shutil.which("brew") and brew_outdated("ffmpeg"):
        item.update(state="old", fix="brew upgrade ffmpeg")
    return item


def check_bloodshot(updates):
    item = {"name": "Bloodshot", "gives": "It draws the film. Without it you can play films, leave notes and edit captions, but not render."}
    if MAC and (platform.machine() != "arm64" or older(platform.mac_ver()[0], "15.0")):
        return {**item, "state": "unsupported", "note": "On a Mac, Bloodshot needs Apple silicon and macOS 15 or later."}
    folder = studio.find_bloodshot()
    if not folder and not MAC:
        return {**item, "state": "unsupported", "note": "Bloodshot also runs on Linux, but the films made here are drawn with Metal, Apple's graphics language. "
                "So finiteTimeline only supports rendering on a Mac."}
    if not folder:
        room = shutil.disk_usage(Path.home()).free / 1e9
        return {**item, "state": "missing", "fix": f"git clone {SOURCE} ~/bloodshot && cd ~/bloodshot && ./scripts/bloodshot setup" if room > 3 else None,
                "note": "Uses about 1 GB. Goes in the bloodshot folder in your home folder." if room > 3 else "It needs 3 GB of free disk space, and there is less than that."}
    where = shlex.quote(str(folder))
    if not studio.bloodshot_ready(folder):
        return {**item, "state": "missing", "detail": f"{folder}, not set up yet", "fix": f"cd {where} && ./scripts/bloodshot setup"}
    item.update(state="ok", detail=str(folder))
    if updates and out("git", "-C", str(folder), "fetch", "--quiet", timeout=30) is not None:
        behind = out("git", "-C", str(folder), "rev-list", "--count", "HEAD..@{upstream}")
        if behind and int(behind):
            item.update(state="old", detail=f"{folder}, {behind} changes behind", fix=f"cd {where} && git pull --ff-only && ./scripts/bloodshot setup",
                        note="Bloodshot is new and changes quickly. Films made with the present version may need fixing after an update.")
    return item


def check_claude(updates):
    item = {"name": "Claude Code", "gives": "It turns your descriptions and notes into the film. It needs your own Claude account, and its use counts towards your plan."}
    if not shutil.which("claude"):
        return {**item, "state": "missing", "fix": brew("install --cask", "claude-code"),
                "note": None if shutil.which("brew") else "Install it from https://code.claude.com/docs, then run this again."}
    now = version(out("claude", "--version"))
    status = subprocess.run(["claude", "auth", "status"], capture_output=True, text=True, env=ft.Assistant.environment(), stdin=subprocess.DEVNULL)
    if re.search(r'"loggedIn":\s*false', status.stdout):
        return {**item, "state": "signed out", "detail": now, "fix": "claude auth login", "yours": True, "note": "Your browser opens so that you can sign in."}
    item.update(state="ok", detail=f"{now}, signed in")
    if updates:
        try:
            with urllib.request.urlopen("https://registry.npmjs.org/@anthropic-ai/claude-code/latest", timeout=8) as r:
                newest = json.load(r)["version"]
        except (OSError, ValueError, KeyError):
            newest = ""
        if older(now, newest):
            item.update(state="old", detail=f"{now}, newest is {newest}", fix="claude update")
    return item


CHECKS = (check_python, check_ffmpeg, check_bloodshot, check_claude)


def check(updates=True):
    with ThreadPoolExecutor() as pool:
        return list(pool.map(lambda c: c(updates), CHECKS))


MARKS = {"ok": "✓", "old": "↑", "missing": "✗", "signed out": "✗", "unsupported": "–"}
WORDS = {"ok": "", "old": "update available", "missing": "missing", "signed out": "not signed in", "unsupported": "not supported here"}


def report(items):
    for i in items:
        print(f"  {MARKS[i['state']]} {i['name']:<12} {', '.join(x for x in (WORDS[i['state']], i.get('detail')) if x)}")


def summary(items):
    """One line that says whether anything has to be done."""
    old = sum(i["state"] == "old" for i in items)
    if any(i["state"] in ("missing", "signed out", "unsupported") for i in items):
        return ""
    if not old:
        return "No installations or updates are required."
    return f"No installations are required. {old} {'update is' if old == 1 else 'updates are'} available, and you can leave {'it' if old == 1 else 'them'} for later."


def yes(question):
    try:
        return input(question + " [y/N] ").strip().lower().startswith("y")
    except EOFError:
        return False


def offer(items):
    """Asks about each thing that is missing or old. Nothing is installed without a yes."""
    updates = any(i["state"] == "old" for i in items) and yes("\nGo through the updates now?")
    for index, i in enumerate(items):
        if i["state"] == "ok" or i["state"] == "old" and not updates:
            continue
        print(f"\n{i['name']}: {WORDS[i['state']]}.")
        for line in (i.get("gives") if i["state"] != "old" else None, i.get("note")):
            if line:
                print("  " + line)
        if not i.get("fix"):
            continue
        print(f"  Command: {i['fix']}")
        if yes({"old": "  Update it now?", "signed out": "  Sign in now?"}.get(i["state"], "  Install it now?")):
            if subprocess.run(i["fix"], shell=True).returncode:
                print(f"  That did not work. The messages above say why. {i['name']} is as the command left it.")
            studio.extend_path()
            again = CHECKS[index](False)
            if again["state"] == "signed out" and i["state"] == "missing":
                print("\nClaude Code: not signed in.")
                if yes("  Sign in now? Your browser opens."):
                    subprocess.run(again["fix"], shell=True)
                    again = CHECKS[index](False)
            items[index] = again


def choose_browser():
    found = ft.browsers()
    if len(found) < 2:
        return found[0] if found else None
    print("\nWhich browser should open the page?")
    for n, b in enumerate(found, 1):
        print(f"  {n}. {b}{' (your usual one)' if n == 1 else ''}")
    try:
        answer = input("Number, or Return for your usual one: ").strip()
    except EOFError:
        answer = ""
    return found[int(answer) - 1] if answer.isdigit() and 0 < int(answer) <= len(found) else found[0]


def already_running(port):
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/api/studio", timeout=2) as r:
            return "themes" in json.load(r)
    except (OSError, ValueError):
        return False


def launch(port, browser, quiet):
    for number in range(port, port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", number), ft.Handler)
            break
        except OSError:
            if already_running(number):
                print(f"finiteTimeline is already running at http://localhost:{number}")
                if not quiet:
                    ft.show(f"http://localhost:{number}", browser)
                return
    else:
        sys.exit("No free port was found. Close some other programs and try again.")
    ft.Handler.studio = studio.Studio()
    print(f"""
finiteTimeline is running at http://localhost:{number}

  This window is the small program behind the page. It reads and saves your
  films, and starts the renders. Keep it open while you work. Only this
  computer can reach it, and you do not need a server or an account for it.

  To stop: press Ctrl + C or close this window. Your films are kept in
  {studio.FILMS}
""", flush=True)
    ft.serve(server, None if quiet else lambda url: ft.show(url, browser))


def main():
    ap = argparse.ArgumentParser(prog="start.command", description="Sets up and starts finiteTimeline.")
    ap.add_argument("--setup", action="store_true", help="check everything again, and offer installs and updates")
    ap.add_argument("--check", action="store_true", help="only report what is installed")
    ap.add_argument("--json", action="store_true", help="with --check, report as JSON")
    ap.add_argument("--browser", metavar="NAME", help="open the page in this browser from now on")
    ap.add_argument("--port", type=int, default=8128)
    ap.add_argument("--no-open", action="store_true", help="do not open the browser")
    args = ap.parse_args()
    studio.extend_path()
    if args.browser:
        if args.browser not in ft.browsers():
            ap.error(f"--browser can be: {', '.join(ft.browsers()) or 'nothing on this system, which uses your default browser'}")
        studio.remember(browser=args.browser)
    if args.check:
        items = check()
        if args.browser:  # the setup skill ends with this, so the first start need not ask it all again
            studio.remember(checked=time.strftime("%Y-%m-%d"))
        print(json.dumps({"summary": summary(items), "items": items, "browsers": ft.browsers(), "browser": studio.settings().get("browser")}, indent=1)) if args.json else report(items)
        return
    first = "checked" not in studio.settings()
    if (first or args.setup) and sys.stdin.isatty():
        print("Welcome to finiteTimeline.\n\nChecking what is installed. This can take half a minute.\n" if first else "Checking what is installed.\n", flush=True)
        items = check()
        report(items)
        if summary(items):
            print("\n" + summary(items))
        offer(items)
        studio.remember(checked=time.strftime("%Y-%m-%d"))
        if not args.browser:
            studio.remember(browser=choose_browser())
    missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
    if missing:
        item = check_ffmpeg(False)
        sys.exit(f"\nffmpeg is needed before finiteTimeline can start. {item['note'] or 'Run: ' + item['fix']}")
    launch(args.port, studio.settings().get("browser"), args.no_open)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()

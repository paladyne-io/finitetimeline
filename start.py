#!/usr/bin/env python3
"""Checks what Finite Timeline needs, offers to install or update it, and opens the welcome page.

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
# The Bloodshot version Finite Timeline is developed and tested with. Bloodshot has no numbered releases, so this is a commit.
# Before changing it, render the demo and a new movie with the new version.
TESTED, TESTED_DATE = "0d3bc83e672e6f339665e9eed7bf8fc44d911255", "28 December 2026"
CAUTION = (f"Do not update Bloodshot yourself. This version of Finite Timeline was developed with Bloodshot {TESTED[:7]}, of {TESTED_DATE}. "
           "Bloodshot changes quickly, and another version is likely to break Finite Timeline and films you have made. "
           "A later version of Finite Timeline will be able to update it for you.")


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
                "So Finite Timeline only supports rendering on a Mac."}
    if not folder:
        room = shutil.disk_usage(Path.home()).free / 1e9
        return {**item, "state": "missing", "fix": f"git clone {SOURCE} ~/bloodshot && cd ~/bloodshot && git checkout --quiet {TESTED} && ./scripts/bloodshot setup" if room > 3 else None,
                "note": "Uses about 1 GB. Goes in the bloodshot folder in your home folder. " + CAUTION if room > 3 else "It needs 3 GB of free disk space, and there is less than that."}
    where = shlex.quote(str(folder))
    # Only a folder that is a Git checkout itself counts, not one inside another project.
    now = out("git", "-C", str(folder), "rev-parse", "HEAD") if (folder / ".git").exists() else None
    switch = f"git fetch origin {TESTED} && git checkout --quiet {TESTED} && " if now and now != TESTED else ""
    fix = f"cd {where} && {switch}./scripts/bloodshot setup"
    if not studio.bloodshot_ready(folder):
        return {**item, "state": "missing", "detail": f"{folder}, not set up yet", "fix": fix, "note": CAUTION}
    if switch:
        return {**item, "state": "untested", "detail": f"{folder}, version {now[:7]}", "fix": fix,
                "note": f"Finite Timeline was developed with Bloodshot {TESTED[:7]}, of {TESTED_DATE}. Yours is another version, so rendering may fail. "
                        "The command changes your copy to the tested version. Films you made with your version may then need fixing."}
    return {**item, "state": "ok", "detail": f"{folder}, version {now[:7]}" if now else str(folder), "note": CAUTION}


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


MARKS = {"ok": "✓", "old": "↑", "untested": "!", "missing": "✗", "signed out": "✗", "unsupported": "–"}
WORDS = {"ok": "", "old": "update available", "untested": "not the tested version", "missing": "missing", "signed out": "not signed in", "unsupported": "not supported here"}


def report(items):
    for i in items:
        print(f"  {MARKS[i['state']]} {i['name']:<12} {', '.join(x for x in (WORDS[i['state']], i.get('detail')) if x)}")
    for i in items:
        if i["state"] == "ok" and i.get("note"):
            print(f"\n  {i['note']}")


def summary(items):
    """One line that says whether anything has to be done."""
    old = sum(i["state"] == "old" for i in items)
    if any(i["state"] in ("missing", "untested", "signed out", "unsupported") for i in items):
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
        for line in (i.get("gives") if i["state"] not in ("old", "untested") else None, i.get("note")):
            if line:
                print("  " + line)
        if not i.get("fix"):
            continue
        print(f"  Command: {i['fix']}")
        if yes({"old": "  Update it now?", "untested": "  Change to the tested version now?", "signed out": "  Sign in now?"}.get(i["state"], "  Install it now?")):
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


def running(port):
    """What the copy of Finite Timeline on this port says about itself, or None if it is something else."""
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/api/studio", timeout=2) as r:
            return json.load(r).get("program")
    except (OSError, ValueError, AttributeError):
        return None


def listen(port):
    try:
        return ThreadingHTTPServer(("127.0.0.1", port), ft.Handler)
    except OSError:
        return None


def replace(port):
    """Stops an outdated copy and takes its place."""
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://localhost:{port}/api/stop", b"{}", {"Content-Type": "application/json"}), timeout=5).close()
    except OSError:
        return None  # it started some work just now
    for _ in range(50):
        if server := listen(port):
            return server
        time.sleep(0.2)
    return None


def launch(port, browser, quiet):
    for number in range(port, port + 20):
        if server := listen(number):
            break
        other = running(number)
        if not other or other["folder"] != str(studio.HERE):
            continue  # another program, or Finite Timeline in another folder
        if other["version"] != studio.VERSION:
            if not other["busy"] and (server := replace(number)):
                print("An older version was still running. It has been stopped, and this one takes its place.")
                break
            print("An older version is still running, because it is working on a film. When that is done, start Finite Timeline again.")
        print(f"Finite Timeline is already running at http://localhost:{number}")
        if not quiet:
            ft.show(f"http://localhost:{number}", browser)
        return
    else:
        sys.exit("No free port was found. Close some other programs and try again.")
    ft.Handler.studio = studio.Studio()
    print(f"""
Finite Timeline is running at http://localhost:{number}

  This window is the small program behind the page. It reads and saves your
  films, and starts the renders. Keep it open while you work. Only this
  computer can reach it, and you do not need a server or an account for it.

  To stop: press Ctrl + C or close this window. Your films are kept in
  {studio.FILMS}
""", flush=True)
    ft.serve(server, None if quiet else lambda url: ft.show(url, browser))


def main():
    ap = argparse.ArgumentParser(prog="start.command", description="Sets up and starts Finite Timeline.")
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
        print("Welcome to Finite Timeline.\n\nChecking what is installed. This can take half a minute.\n" if first else "Checking what is installed.\n", flush=True)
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
        sys.exit(f"\nffmpeg is needed before Finite Timeline can start. {item['note'] or 'Run: ' + item['fix']}")
    launch(args.port, studio.settings().get("browser"), args.no_open)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()

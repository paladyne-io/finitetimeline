---
name: setup
description: Set up Finite Timeline on this computer, or repair and update an existing setup. Use when the person asks to install, set up, start or update Finite Timeline, or says that rendering or "Make these changes" is not available.
---

# Set up Finite Timeline

The person may never have used Terminal. Use plain words, do one thing at a time, and say how long
each step takes. Work in the folder that holds `start.command`.

## 1. Check

Run `xcode-select -p` first on a Mac. If it fails, Apple's command line tools are missing: explain
that they include Python and Git, ask, run `xcode-select --install`, and wait until the person says
the installer has finished.

Then run `./start.command --check --json`. It changes nothing. It looks online for newer versions, so it can
take half a minute. Each item has a `state` (`ok`, `old`, `untested`, `missing`, `signed out`, `unsupported`),
what it `gives`, a `note`, and the `fix` command.

If `summary` has text, nothing is missing. Say that sentence to the person and list what is
installed. If there are updates, name them and ask one question: leave them for later (recommended)
or go through them. Unless they want the updates, skip step 3. Still do steps 4 and 5, so that the
person sees the welcome page.

**Never update Bloodshot, and never suggest it.** This version of Finite Timeline was developed with one
version of Bloodshot, which `TESTED` in `app/start.py` names. Bloodshot changes quickly, and another version is
likely to break Finite Timeline and the person's films. Tell them this in every setup, with the version
from the `note`, and add that a later version of Finite Timeline will be able to update it. Do not run
`git pull` in the Bloodshot folder, even if it says that it is behind.

## 2. Explain

Show a short table: what is installed, what is missing or old, and what the person cannot do
without it. Only ffmpeg is required. Bloodshot is needed to render, and Claude Code to have films
written and changed.

Explain the server in two or three sentences. Finite Timeline is a page in the browser and a small
program behind it, which reads the films and starts the renders. The program runs in a Terminal
window on this computer, and only this computer can reach it. There is nothing to rent, host or
sign up for. Films stay on the computer. When Claude makes changes, the notes, some stills and the
film's code are sent to Anthropic under the person's own Claude account.

## 3. Install and update

Ask which of the missing items to install, and separately which updates to make. Recommend the
missing ones. Pass on every `note`. The Bloodshot command installs the tested version.

If Bloodshot is `untested`, the person has another version. Its `fix` changes their copy to the tested one.
Ask first, and recommend it unless they use that copy for other work or have films made with it. First run
`git status` in the Bloodshot folder and write down the present commit, so that it can be put back. If Git
refuses because of the person's own changes, stop and tell them. Never discard those changes.

Run only the `fix` commands from the check, and only the ones the person agreed to. If there is no
`fix`, give the person the `note`. Do not install Homebrew yourself. Its installer asks for a
password, so send the person to https://brew.sh.

`claude auth login` is the person's own sign-in. Ask them to run it in Terminal, and never ask for
a password or a code. If a command fails, show the last lines and say what they mean before trying anything else.

Run the check again to confirm.

## 4. Choose a browser

The check lists the installed `browsers`, with the person's usual one first. Ask which one to use.

## 5. Start

On a Mac, run `open -a Terminal start.command` after saving the choice with
`./start.command --browser "NAME" --check`. That starts it in its own Terminal window, so that it keeps running when this
session ends. On other systems, ask the person to run `./start.command`.

Tell the person that the welcome page opens in their browser, where they can try the demo or create
a new movie. The page warns them if the browser cannot run it, and offers another one.
Next time, they only need to double-click `start.command`.

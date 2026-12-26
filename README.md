# Mac AI Agent

[![Tests](https://github.com/ameen-ahmed-asaad/mac-ai-agent/actions/workflows/test.yml/badge.svg)](https://github.com/ameen-ahmed-asaad/mac-ai-agent/actions/workflows/test.yml)

A learning project: an AI agent that controls a Mac through tools. You type or say a request, a language model picks the tools, and the agent runs them step by step.

It runs on your Mac, but it sends your requests, tool results and screenshots to the OpenAI API.

## What it can do

- Open and quit apps, and open web pages
- List, read, write, move, copy and delete files
- Run shell commands
- Take a screenshot and look at it
- Click, type and press keyboard shortcuts
- Listen to a spoken request and answer out loud

## How it stays safe

- It asks before it quits an app, overwrites, moves, copies or deletes a file, clicks, or types.
- Only simple read-only commands, such as `ls` and `date`, run without asking. Every other shell command needs you to type `APPROVE`.
- It stops after 16 steps for one request.

It can read any file your account can read without asking, so don't point it at private files.

## Run it

You need macOS, Python 3.11 or newer, and an OpenAI API key.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Put your key in `.env`, then start it:

```bash
python3 app.py
```

For voice, run `python3 voice_app.py`. It records for 8 seconds each time you press Enter.

macOS will ask for Microphone, Screen Recording and Accessibility permission when a tool needs it.

## Tests

```bash
pip install pytest
python3 -m pytest
```

The tests need no API key, because they use a fake model. GitHub Actions runs them on Linux and on a real Mac, where they also open and close an app, take a screenshot, use the clipboard and check every AppleScript command.

They do not cover real clicks and typing, the microphone, or replies from the OpenAI API.

## Limits

- Left click only
- Early version, built with AI-assisted coding

## Files

| File | What it does |
|---|---|
| `agent.py` | Talks to the model and runs the tool loop |
| `tools.py` | The tools and the approval rules |
| `app.py` | Text mode |
| `voice_app.py`, `voice.py` | Voice mode |
| `tests/` | Tests |

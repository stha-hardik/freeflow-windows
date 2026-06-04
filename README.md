<p align="center">
  <img src="src/freeflow/ui/assets/icon_idle.png" width="96" height="96" alt="FreeFlow icon">
</p>

<h1 align="center">FreeFlow for Windows</h1>

<p align="center">
  Push-to-talk AI dictation for Windows — a faithful port of <a href="https://github.com/zachlatta/freeflow">zachlatta/freeflow</a>
</p>

<p align="center">
  <a href="https://github.com/stha-hardik/freeflow-windows/releases/latest">
    <img src="https://img.shields.io/github/v/release/stha-hardik/freeflow-windows?label=download&style=for-the-badge" alt="Latest release">
  </a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-blue?style=for-the-badge" alt="Windows 10/11">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue?style=for-the-badge" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/license-MIT-green?style=for-the-badge" alt="MIT license">
</p>

---

## A note from the builder

I came across [FreeFlow](https://github.com/zachlatta/freeflow) while looking for a way to get fast, AI-powered push-to-talk dictation without a subscription. Zach Latta's app is exactly that — hold a key, speak, release, and your words appear wherever your cursor is, cleaned up and context-aware. It runs on Groq's free API, so there's no ongoing cost.

The problem: it was Mac-only.

A lot of great tools get built for Mac and never make it to Windows. I didn't want to wait around for a port, so I decided to build one myself — with Claude's help. This project is an honest, direct replica of the original FreeFlow, rebuilt for Windows using Python and PyQt6. The pipeline, the system prompts, and the core idea are all Zach's work. I just made it run on Windows.

I've tested it thoroughly, but this is still a work in progress. Some features may not be fully polished yet, and I'm continuing to improve it. If you try it out and something doesn't work the way you'd expect — or if you have ideas for what to improve — I'd genuinely love to hear from you. Open an issue or leave a comment.

**I'm committed to keeping this updated and making every feature work as intended.**

---

Hold a key, speak, release. Your words appear — cleaned up and context-aware — wherever your cursor is.

---

## Quick start

**1. Download and run**

Grab `FreeFlow.exe` from the [latest release](https://github.com/stha-hardik/freeflow-windows/releases/latest). No installer needed — just run it. A tray icon appears in the system tray.

**2. Get a free Groq API key**

Go to [console.groq.com/keys](https://console.groq.com/keys) and create a free API key.

**3. Paste your key into Settings**

Right-click the tray icon → **Settings…** → paste your key → **Save**.

**4. Start dictating**

Hold **Right Ctrl** and speak. Release to paste.

---

## Features

| Feature | Description |
|---------|-------------|
| **Hold-to-talk** | Hold a key to record, release to transcribe and paste |
| **Toggle-to-talk** | Tap a key to start, tap again to stop |
| **Latch mode** | Start holding, add a modifier key mid-recording to switch to toggle without stopping |
| **Combo hotkeys** | Any key or combination: `right ctrl`, `right ctrl + shift`, `f9`, `caps lock` |
| **Screenshot context** | Vision LLM reads your screen to understand what you're typing into |
| **Context-aware cleanup** | Names, terms, and phrases are corrected based on the active window |
| **Edit Mode** | Select text, hold hotkey, speak an instruction — transforms the selection |
| **"Press enter" command** | End your dictation with "press enter" to submit the field |
| **Voice macros** | Map spoken phrases to text snippets |
| **Custom vocabulary** | Words and names that should never be mis-spelled |
| **Custom prompts** | Replace the default cleanup system prompt with your own |
| **Output language** | Translate your dictation on the fly |
| **Any OpenAI-compatible API** | Use Groq (default), OpenRouter, a local Ollama server, or any compatible provider |
| **Launch at login** | Optionally start with Windows |
| **System tray** | Minimal footprint — lives quietly in your taskbar tray |
| **Animated overlay** | Aurora-styled floating pill shows recording / processing state near the top of your screen |
| **No subscription** | Groq's free tier is more than enough for typical personal use |

---

## What's working and what isn't

This is a beta port. The core pipeline — record, transcribe, clean up, paste — works reliably. Features I've tested thoroughly and that work well:

- Hold-to-talk and toggle-to-talk with single keys and combos
- Groq Whisper transcription and LLaMA cleanup
- Screenshot context (window-aware correction)
- Edit Mode (voice-transform selected text)
- Settings persistence and launch at login
- The animated overlay and tray icon states

Known rough edges:

- Realtime streaming dictation is not yet implemented
- Edit Mode manual modifier key is not wired to the UI (automatic detection only)
- Multi-monitor overlay positioning is not adaptive (always anchors to the primary screen)
- `transcription_language` exists in storage but is not exposed in the Settings UI
- No auto-update — you'll need to download new releases manually

If you hit something that's broken or behaves unexpectedly, please [open an issue](https://github.com/stha-hardik/freeflow-windows/issues).

---

## System requirements

- Windows 10 or Windows 11 (64-bit)
- A microphone
- A free [Groq API key](https://console.groq.com/keys)

---

## Hotkeys

By default FreeFlow uses **Right Ctrl** as the hold-to-talk key. You can change it in Settings.

Supported formats — use key names from the list below, separated by `+` for combinations:

```
right ctrl          right shift         right alt
left ctrl           left shift          left alt
f1 – f12            caps lock           insert
tab                 space               pause
print screen        scroll lock         num lock

# Combinations
right ctrl + shift
right alt + f9
ctrl + alt + insert
```

Key names are case-insensitive. Spaces around `+` are optional.

---

## Settings reference

| Setting | Default | Description |
|---------|---------|-------------|
| Groq API Key | — | Your Groq API key (stored in settings.json) |
| Hold-to-talk | `right ctrl` | Hold this key to record |
| Toggle-to-talk | *(empty)* | Tap to start / stop |
| Paste Again | *(empty)* | Re-paste the last transcript |
| Start Delay | `0 ms` | Delay between key press and recording start |
| Output Language | Same as spoken | Translate output to this language |
| Edit Mode | Off | Transform selected text with a spoken instruction |
| Preserve clipboard | On | Restore your clipboard content after pasting |
| "Press enter" command | On | Saying "press enter" at the end submits the field |
| Alert sounds | On | System sounds for record start / success / error |
| Transcription Model | `whisper-large-v3` | Whisper model for transcription |
| Post-Processing Model | `meta-llama/llama-4-scout-17b-16e-instruct` | LLM for cleanup and edit mode |
| Context Model | same | LLM for screenshot context inference |
| Timeouts | `180 s` | Per-request timeout (raise this for slow/local models) |
| Context enabled | On | Read active window + screenshot for context-aware cleanup |
| Custom vocabulary | *(empty)* | Comma/newline-separated words to preserve |
| System prompt | *(default)* | Replace the cleanup prompt entirely |
| Launch at login | Off | Start FreeFlow automatically with Windows |

Settings are stored at `%APPDATA%\freeflow\settings.json`.  
Logs are written to `%APPDATA%\freeflow\freeflow.log` (2 MB rotating).

---

## Using a local or alternative provider

FreeFlow works with any OpenAI-compatible API. In Settings → Models:

- **API Base URL** — e.g. `http://localhost:11434/v1` for Ollama
- **Transcription API URL** — set separately if your transcription backend differs from your LLM backend
- **Models** — set model names to match your provider

Increase the timeout spinboxes if your local model is slow to respond.

---

## Edit Mode

Enable Edit Mode in Settings. When active, FreeFlow detects whether you have text selected when you press the hotkey:

- **No selection** → normal dictation, cleaned up and pasted
- **Text selected** → your spoken words become an editing instruction applied to the selection (e.g. "make this more formal", "turn this into a bullet list", "translate to French")

Set Mode to **Manual** if you want to control edit mode with a modifier key rather than auto-detecting selection.

---

## Custom cleanup prompt

The default cleanup prompt preserves your words faithfully and only corrects transcription errors. If you prefer a simpler prompt:

<details>
<summary>Simple post-processing prompt</summary>

```
You are a dictation post-processor. You receive raw speech-to-text output and return clean text ready to be typed into an application.

Your job:
- Remove filler words (um, uh, you know, like) unless they carry meaning.
- Fix spelling, grammar, and punctuation errors.
- Preserve the speaker's intent, tone, and meaning exactly.

Output rules:
- Return ONLY the cleaned transcript text, nothing else.
- If the transcription is empty, return exactly: EMPTY
- Do not add words or content that are not in the transcription.
```

</details>

---

## Building from source

**Prerequisites**

```
Python 3.11 or higher
pip
```

**Install**

```powershell
git clone https://github.com/stha-hardik/freeflow-windows.git
cd freeflow-windows
pip install -e ".[dev]"
```

**Run in development**

```powershell
python -m freeflow
```

**Run tests**

```powershell
pytest
```

Set `GROQ_API_KEY` in your environment to also run the live API integration tests.

**Build the EXE**

```powershell
pip install pyinstaller
python build.py
# → dist/FreeFlow.exe (~57 MB, single file, no installer needed)
```

---

## Project structure

```
src/freeflow/
├── app.py               # Central orchestrator — wires all services together
├── audio_service.py     # Microphone recording → WAV bytes (sounddevice)
├── context_service.py   # Active window metadata + PIL screenshot capture
├── groq_client.py       # Groq API: Whisper transcription, LLaMA cleanup, vision context
├── hotkey_service.py    # Global hotkeys (single keys + combos) via keyboard library
├── paste_service.py     # Clipboard snapshot → write → SendInput Ctrl+V → restore
├── settings.py          # JSON settings with load/save (platformdirs)
├── main.py              # Entry point
└── ui/
    ├── tray.py          # System tray icon and menu
    ├── overlay.py       # Floating recording/processing pill overlay
    └── settings_window.py  # Settings dialog (PyQt6)

tests/                   # pytest test suite (48 tests)
build.py                 # PyInstaller build script → dist/FreeFlow.exe
```

---

## Privacy

FreeFlow has no server. The only data that leaves your machine are:

1. Your audio (sent to your configured transcription provider — Groq by default)
2. A screenshot and window metadata (sent to the context LLM — same provider, only when context is enabled)
3. The raw transcript (sent to the cleanup LLM)

Disable **Context enabled** in Settings to stop screenshot/metadata collection entirely.

---

## Credits

FreeFlow for Windows is a direct port of [zachlatta/freeflow](https://github.com/zachlatta/freeflow) — an open-source macOS push-to-talk dictation app by [Zach Latta](https://github.com/zachlatta). The original idea, Swift implementation, system prompts, and pipeline design are all his work. This project would not exist without it.

The Windows port was built by [Hardik Shrestha](https://github.com/stha-hardik) using Python, PyQt6, and the keyboard/pywin32/sounddevice ecosystem.

---

## License

MIT — see [LICENSE](LICENSE).

The original [zachlatta/freeflow](https://github.com/zachlatta/freeflow) is also MIT licensed. Copyright (c) 2026 Zach Latta.

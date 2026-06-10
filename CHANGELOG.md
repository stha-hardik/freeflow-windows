# Changelog

All notable changes to FreeFlow for Windows will be documented here.

## [Unreleased]

### New: AI Mode — dictate an instruction, get generated content
- Say **"Write me a mail to … saying …"** (or *draft*, *compose*, *create a*, *summarize*, *translate this to*, *turn this into a list*) at the start of your dictation and FreeFlow switches from transcript cleanup to **content generation** — it formats and structures what you said instead of just cleaning it
- The model only works from what you actually spoke — it never invents facts, names, or details
- Optional dedicated **AI Mode hotkey** (Settings → General → Dictation Shortcuts → AI Mode): hold it instead of the normal hotkey and *everything* you say is treated as an instruction + content, no trigger phrase needed
- The overlay shows **"AI Mode…"** with mint/sky waveform bars (instead of lavender) so you always know which mode you're in
- Normal dictation is completely unchanged — no trigger phrase, no AI key → plain cleanup as before

### Fixed: paste sometimes inserted your OLD clipboard content instead of the transcript
- Root cause: FreeFlow restored your previous clipboard only 50 ms after pressing Ctrl+V — slow apps read the clipboard after that window and pasted the old content
- The restore now waits 400 ms, the clipboard write retries up to 8× when another app (clipboard history, cloud sync) holds the clipboard lock, and the transcript is verified to be on the clipboard before Ctrl+V is sent
- FreeFlow also waits for hotkey modifier keys (Shift/Ctrl) to be physically released so the paste can't turn into Ctrl+Shift+V
- A failed paste now shows a tray notification instead of silently losing your dictation

### New: transcript history + one-click Paste Again
- **Left-click the tray icon** to instantly paste your last transcript — no more right-click → menu → Paste Again
- New **Recent Transcripts** submenu in the tray menu keeps your last 10 transcripts; click any entry to paste it
- History survives app restarts (stored in settings.json), so your last dictation is recoverable even after a reboot

### Aurora UI redesign
- Recording overlay pill now shows animated **aurora waveform bars** (lavender → periwinkle gradient, four bars pulsing at staggered phases) instead of a plain red dot
- Processing arc changed from grey to periwinkle; pill background gets a subtle aurora gradient (lavender → periwinkle → sky) with matching border
- Bars+label and arc+label groups are centered as a unit within the pill so text sits balanced at all DPI scales
- Settings sidebar selected row uses an aurora gradient fill with a periwinkle left-edge accent
- Checked checkboxes use a solid aurora periwinkle (`#7487C8`) with a bundled white checkmark PNG
- Primary button (Save) uses the aurora gradient (`#8B6EB8 → #7487C8 → #5E8DB5`)
- Group box titles, input focus rings, and aurora selection all use the periwinkle/lavender brand palette
- `checkmark.png` white checkmark asset added to the bundle

### Settings UX improvements
- All combo boxes and spinboxes now have a `_WheelGuard` event filter — scroll wheel **never** changes a value accidentally; you must open the dropdown and click
- Settings window opens at 880 × 600 (minimum 820 px wide) so content is never clipped on first open
- Default timeouts raised from 20 s to **180 s (3 min)** for transcription, post-processing, and context

### Transcript preamble fix
- Strengthened system prompt: model is now explicitly forbidden from any opener such as "Here is the transcript:", "Cleaned transcript:", "Output:", etc.
- Added `_PREAMBLE_RE` code-level stripper in `_sanitize_cleanup` as a hard safety net — any preamble the model generates is stripped before the text reaches your cursor

## [0.1.0-beta] — 2026-06-02

Initial public beta release — a complete Windows port of [zachlatta/freeflow](https://github.com/zachlatta/freeflow).

### What's included

**Core pipeline**
- Hold-to-talk and toggle-to-talk via global keyboard hooks
- Groq Whisper transcription (`whisper-large-v3` by default)
- LLaMA post-processing with the same system prompt as the original macOS app
- Full screenshot context: PIL captures the screen, a vision LLM produces a 2-sentence activity summary, and that summary is passed as context to the cleanup LLM — so names, apps, and recipients are resolved correctly
- Transcription and context inference run concurrently to minimise latency
- Clipboard snapshot → SendInput Ctrl+V → restore pipeline (40-byte `_INPUT` struct, 64-bit correct)

**Hotkeys**
- Single keys (`right ctrl`, `f9`, `caps lock`) and combinations (`right ctrl + shift`, `right alt + f9`)
- Hold-to-talk, toggle-to-talk, paste-again shortcut
- Latch: start holding, press the toggle modifier mid-recording to switch to toggle mode without stopping
- `suppress=False` throughout — Caps Lock, Shift, scroll and all other keys are never affected

**UI**
- System tray icon with three states (idle / recording / processing)
- Animated floating pill overlay (pulsing red dot while recording, spinning arc while processing)
- Settings window with General / Models / Prompts tabs
- Timeout spinboxes accept any positive value — no artificial 20-second cap

**Settings**
- Persisted to `%APPDATA%\freeflow\settings.json`
- Logs to `%APPDATA%\freeflow\freeflow.log` (2 MB rotating)
- Launch at login via Windows registry (`HKCU\...\Run`)

**Context**
- UIAutomation (primary) + Win32 fallback for active window metadata
- Clipboard Ctrl+C round-trip for selected text in apps UIAutomation can't read (browsers, Notepad)
- Screenshot capped at 1024 px max dimension, JPEG compressed, discarded if > 500 KB after compression

**Other features**
- Edit Mode: voice commands transform selected text
- "Press enter" voice command submits forms after paste
- Voice macros: exact spoken phrase → predefined text snippet
- Custom vocabulary, custom system prompt, custom context prompt
- Output language translation
- Any OpenAI-compatible provider (Groq, OpenRouter, local Ollama/LM Studio)
- First-run: Settings opens automatically when no API key is configured
- Friendly tray balloon notifications for API errors, mic failures, invalid key

**Build**
- Single-file `dist/FreeFlow.exe` (~57 MB) produced by PyInstaller
- `build.py` script handles `.ico` generation and ML library exclusions

**Tests**
- 48 tests across audio, context, groq client, hotkeys, paste, and settings
- Live API tests gated on `GROQ_API_KEY` environment variable

### Known limitations (beta)

- Realtime streaming dictation not yet implemented (infrastructure placeholder exists)
- No auto-update mechanism — download new releases manually
- Edit Mode manual modifier key is not yet wired to the UI (always uses automatic detection)
- The animated overlay is positioned at the top-centre of the primary screen; multi-monitor positioning is not yet adaptive
- `transcription_language` setting exists in storage but is not exposed in the Settings UI

### Credits

Port by Hardik Shrestha. Original macOS app by [Zach Latta](https://github.com/zachlatta/freeflow).

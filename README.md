# OpenCode Live

A floating, click-through orb for **OpenCode Desktop** plus hands-free voice.
Hold **F** to talk, the agent answers aloud in Ukrainian, and the orb shows what
it is doing right now.

![OpenCode Live orb showing a running terminal command](docs/orb.png)

- 🎙️ **Hold F to talk** — a quick tap still types `f`, so normal typing is untouched.
- 🗣️ **Spoken answers** over `edge-tts` (Ukrainian voice by default).
- 🫧 **Live orb** — Слухаю → Думаю → Читання / Термінал / Запис … → Говорю.
- 🧵 **Dedicated voice session** — voice prompts never pollute the chat you are typing in.
- 🖱️ **Never steals focus** — the orb is click-through, always-on-top and not focusable.

> Windows-only for now: the bridge uses a low-level keyboard hook, `winsound`
> and MCI playback.

## Repository layout

```
opencode-live/
├─ plugin/                 OpenCode GUI plugin (Electron main + Solid UI bits)
│  ├─ src/gui.tsx          orb window, voice session poller, bridge client
│  ├─ dist/                built bundle loaded by OpenCode Desktop
│  └─ package.json
├─ bridge/                 native helper (Python, JSON lines over stdio)
│  ├─ bridge.py            protocol, hold-to-talk, STT/TTS
│  ├─ hotkeys.py           safe hold-to-talk keyboard hook
│  ├─ live.py              recorder, Google STT, edge-tts playback
│  └─ config.example.json
└─ README.md
```

The plugin owns everything OpenCode-related (session, prompt, state, orb). The
Python bridge owns only what Electron cannot do portably: the keyboard hook,
the microphone, speech recognition and speech playback. They talk newline
delimited JSON over stdin/stdout.

## Requirements

- OpenCode Desktop **2.5.1+** (GUI plugin API: `./gui-experimental`)
- Node 20+ and npm (only to rebuild the plugin)
- Python 3.10+ with the packages from [`bridge/requirements.txt`](bridge/requirements.txt)

```bash
pip install -r bridge/requirements.txt
```

## Install

1. Put this repository somewhere stable, e.g. `%USERPROFILE%\Documents\opencode-live`.
2. Create `bridge/config.json` from the example (optional, defaults are fine):

   ```powershell
   Copy-Item bridge\config.example.json bridge\config.json
   ```

3. Register the plugin in your **global** `opencode.jsonc`
   (`%USERPROFILE%\.config\opencode\opencode.jsonc` on Windows):

   ```jsonc
   {
     "$schema": "https://opencode.ai/config.json",
     "plugins": [
       {
         "package": "C:/Users/you/Documents/opencode-live/plugin",
         "options": {
           "python": "C:/Users/you/AppData/Local/Python/pythoncore-3.15-64/pythonw.exe",
           "bridge": "C:/Users/you/Documents/opencode-live/bridge/bridge.py"
         }
       }
     ]
   }
   ```

   `options` is optional. Without it the plugin looks for `pythonw.exe` in the
   usual `%LOCALAPPDATA%\Python\pythoncore-*` folders and for
   `%USERPROFILE%\Documents\OpenCodeLive\bridge.py`.

4. Restart OpenCode Desktop. You should see a **Live** pill in the titlebar and
   the orb near the bottom-right corner.

## Build the plugin

```bash
cd plugin
npm install
npm run build
```

This writes `plugin/dist/gui-experimental.cjs` — the only file OpenCode loads.
The built bundle is committed so the repo works without a build step.

## Usage

| Action | Result |
| --- | --- |
| Hold **F** (~0.65 s) | orb: **Слухаю…**, speak, release to send |
| Tap **F** | types `f` as usual |
| Orb pill | shows current state: Думаю / Термінал / Говорю … |
| Titlebar **Live** pill | mirrors the same state |
| Palette command | “OpenCode Live” toggles/focuses the voice session |

Voice prompts go to a dedicated session titled **OpenCode Live** in the current
project, so your normal chats stay clean.

## Configuration

`bridge/config.json` (see `config.example.json`):

| Key | Default | Meaning |
| --- | --- | --- |
| `talk_key` | `F` | hold-to-talk key |
| `hold_ms` | `650` | how long to hold before recording starts |
| `voice` | `uk-UA-OstapNeural` | edge-tts voice |
| `stt_lang` | `uk-UA` | speech recognition language |
| `tts` | `true` | speak answers |
| `max_speech_chars` | `260` | cap for spoken text |

## Troubleshooting

- **F does nothing** — check the bridge log at `bridge/live.log`; the first line
  after `bridge start` should be `audio deps preloaded` and `hook installed`.
- **No microphone / no sound** — verify `sounddevice` and `edge-tts` are
  installed in the same Python that `options.python` points to.
- **Two hooks / double beeps** — only one bridge may run. The plugin respawns
  the bridge if it dies; kill stray `pythonw.exe ... bridge.py` processes.
- **Orb missing** — OpenCode Desktop older than 2.5.1 has no `gui-experimental`
  plugin support.

## Privacy

Audio is sent to Google speech recognition and text to Microsoft edge-tts;
nothing else leaves your machine. The bridge talks only to the local OpenCode
API through the plugin.

## License

MIT — see [LICENSE](LICENSE).

# bridge

Python helper spawned by the plugin. It owns the low-level hold-to-talk hook,
the microphone, Google speech recognition and edge-tts playback, and speaks
newline-delimited JSON over stdio.

- `bridge.py` — protocol, state machine, hold-to-talk, STT/TTS workers
- `hotkeys.py` — safe hold key: swallow, hold to talk, replay quick taps
- `live.py` — recorder, speech recognition, speech playback (also used by the
  original standalone prototype orb)
- `config.example.json` — copy to `config.json`

```bash
pip install -r requirements.txt
python bridge.py   # prints {"type":"ready",...} and waits for JSON commands
```

Protocol quick reference:

```
stdout: ready / state / level / heard / speech-start / speech-end / error
stdin:  {"cmd":"speak","text":"..."} / {"cmd":"stop"} / {"cmd":"mute","on":true} / {"cmd":"quit"}
```

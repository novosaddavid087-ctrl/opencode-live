# -*- coding: utf-8 -*-
"""OpenCode Live bridge.

The OpenCode Live GUI plugin owns the orb, the voice session and the chat.
This small helper owns only what Electron cannot do portably: the low-level
hold-to-talk hook, the microphone, Google STT and edge-tts playback.

Protocol (one JSON object per line):

  stdout
    {"type": "ready", "key": "F", "hold_ms": 650}
    {"type": "state", "state": "listening"}     # recording started
    {"type": "state", "state": "thinking"}      # recording stopped, STT runs
    {"type": "level", "value": 0.42}            # mic peak while recording
    {"type": "heard", "text": "привіт як справи"}
    {"type": "speech-start"}
    {"type": "speech-end"}
    {"type": "error", "message": "..."}

  stdin
    {"cmd": "speak", "text": "..."}
    {"cmd": "stop"}                             # cut the current answer short
    {"cmd": "mute", "on": true}
    {"cmd": "quit"}
"""
import json
import os
import queue
import sys
import threading
import time
import traceback

from live import (Recorder, load_cfg, log, stop_playback, synth_and_play,
                  wav_to_text)
from hotkeys import KeyboardHook

OUT_LOCK = threading.Lock()


def emit(obj):
    try:
        with OUT_LOCK:
            sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    except Exception:
        pass


def beep(freq, ms=45):
    def go():
        try:
            import winsound
            winsound.Beep(freq, ms)
        except Exception:
            pass
    threading.Thread(target=go, daemon=True).start()


class Bridge:
    def __init__(self):
        self.cfg = load_cfg()
        self.q = queue.Queue()
        self.events = queue.Queue()
        self.tts_q = queue.Queue()
        self.rec = Recorder(self.cfg, self.q)
        self.rec.on_limit = lambda: self.events.put("talk-stop")
        self.muted = not bool(self.cfg.get("tts", True))
        self.stopped = False
        self.last_level = 0.0

        self.kb = KeyboardHook(
            self.cfg["talk_key"],
            int(self.cfg.get("hold_ms", 350)),
            lambda: self.events.put("talk-start"),
            lambda: self.events.put("talk-stop"),
            log=log,
        )

    # -- speech ------------------------------------------------------------- #
    def speak_worker(self):
        while True:
            text = self.tts_q.get()
            if text is None:
                return
            if self.muted or not text:
                continue
            out = os.path.join(os.environ.get("TEMP", "."), "ocv_tts.mp3")
            try:
                emit({"type": "speech-start"})
                log("bridge say", text[:90])
                synth_and_play(text, self.cfg["voice"], out)
            except Exception as e:
                log("bridge tts error", repr(e)[:300])
                emit({"type": "error", "message": "Не вдалося озвучити"})
            finally:
                emit({"type": "speech-end"})

    # -- talk --------------------------------------------------------------- #
    def start_talk(self):
        stop_playback()
        beep(1040)
        log("bridge talk start")
        try:
            self.rec.start()
            log("bridge rec started")
            emit({"type": "state", "state": "listening"})
        except Exception as e:
            log("bridge rec start", repr(e)[:300])
            emit({"type": "error", "message": "Мікрофон недоступний"})

    def finish_talk(self):
        if not self.rec.recording:
            return
        path = self.rec.stop()
        beep(660)
        log("bridge talk stop", path)
        emit({"type": "level", "value": 0.0})
        if not path:
            emit({"type": "state", "state": "idle"})
            return
        emit({"type": "state", "state": "thinking"})
        threading.Thread(target=self.transcribe, args=(path,), daemon=True).start()

    def transcribe(self, path):
        try:
            text = wav_to_text(path, self.cfg["stt_lang"])
            text = (text or "").strip()
        except Exception as e:
            log("bridge stt", repr(e)[:300])
            text = ""
        if not text:
            emit({"type": "error", "message": "Не розчув"})
            emit({"type": "state", "state": "idle"})
            return
        log("bridge heard:", text)
        emit({"type": "heard", "text": text})

    def toggle_mute(self, on):
        self.muted = bool(on)
        if not self.muted:
            stop_playback()
        log("bridge mute", self.muted)

    # -- pipes -------------------------------------------------------------- #
    def stdin_worker(self):
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except Exception:
                continue
            cmd = msg.get("cmd")
            if cmd == "speak":
                self.tts_q.put(str(msg.get("text") or ""))
            elif cmd == "stop":
                stop_playback()
            elif cmd == "mute":
                self.toggle_mute(msg.get("on"))
            elif cmd == "quit":
                self.shutdown()
                return
        # the plugin exited: do not linger
        self.shutdown()

    def shutdown(self):
        if self.stopped:
            return
        self.stopped = True
        try:
            self.rec.stop()
        except Exception:
            pass
        stop_playback()
        self.tts_q.put(None)
        time.sleep(0.05)
        os._exit(0)

    def pump(self):
        while not self.stopped:
            try:
                item = self.events.get(timeout=0.05)
            except queue.Empty:
                item = None
            if item == "talk-start":
                self.start_talk()
            elif item == "talk-stop":
                self.finish_talk()

            now = time.time()
            try:
                while True:
                    kind, val = self.q.get_nowait()
                    if kind == "level" and now - self.last_level > 0.05:
                        self.last_level = now
                        if self.rec.recording:
                            emit({"type": "level", "value": round(float(val), 3)})
            except queue.Empty:
                pass

    def run(self):
        emit({
            "type": "ready",
            "key": self.cfg["talk_key"],
            "hold_ms": int(self.cfg.get("hold_ms", 350)),
        })
        threading.Thread(target=self.stdin_worker, daemon=True).start()
        threading.Thread(target=self.speak_worker, daemon=True).start()
        self.kb.start()
        self.pump()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    log("--- bridge start ---")
    try:
        # Preload heavy audio deps before the keyboard hook exists: importing
        # numpy/sounddevice lazily inside the first talk-start can deadlock
        # with thread startup on Windows.
        import numpy  # noqa: F401
        import sounddevice  # noqa: F401
        log("audio deps preloaded")
    except Exception as e:
        log("audio preload failed", repr(e)[:300])
    Bridge().run()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("bridge FATAL", traceback.format_exc())
        raise

# -*- coding: utf-8 -*-
"""OpenCode Live -- a floating orb that listens, talks and shows what the
agent is doing right now.

* press F8            -> talk (records, auto-stops on silence, sends prompt)
* Ctrl+Alt+S          -> mute / unmute the voice
* Ctrl+Alt+Q          -> quit

Nothing is clicked or typed into other apps: the orb is click-through and
never takes focus; prompts are sent through the local OpenCode API.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import wave

import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, 'config.json')
LOG_PATH = os.path.join(HERE, 'live.log')
SESSION_PATH = os.path.join(HERE, 'live_session.json')

DEFAULTS = {
    'talk_key': 'F',
    'hold_ms': 650,
    'voice_title': 'OpenCode Live',
    'voice_hint': 'Відповідай 1–2 короткими реченнями, без markdown і списків — тебе озвучують вголос.',
    'mute_key': 'Ctrl+Alt+S',
    'quit_key': 'Ctrl+Alt+Q',
    'voice': 'uk-UA-OstapNeural',
    'tts': True,
    'stt_lang': 'uk-UA',
    'size': 170,
    'margin_right': 46,
    'margin_bottom': 80,
    'poll_running': 0.8,
    'poll_idle': 2.5,
    'max_speech_chars': 260,
}

BG = '#010203'          # transparent key colour
INK = '#05070a'

TOOL_STATES = {
    'read': ('Читання', '#34d399'),
    'shell': ('Shell', '#f59e0b'),
    'glob': ('Glob', '#60a5fa'),
    'grep': ('Grep', '#a78bfa'),
    'write': ('Запис', '#ef4444'),
    'edit': ('Правка', '#fb923c'),
    'webfetch': ('Мережа', '#38bdf8'),
    'websearch': ('Пошук', '#38bdf8'),
    'question': ('Питання', '#facc15'),
    'task': ('Субагент', '#ec4899'),
    'todowrite': ('План', '#94a3b8'),
    'skill': ('Скіл', '#c084fc'),
    'codesearch': ('Код', '#22d3ee'),
}
BASE_STATES = {
    'idle': ('', '#334155'),
    'thinking': ('Думаю…', '#8b5cf6'),
    'listening': ('Слухаю…', '#22d3ee'),
    'speaking': ('Говорю…', '#3b82f6'),
    'working': ('Працюю…', '#f59e0b'),
    'error': ('Помилка', '#ef4444'),
    'offline': ('Немає сесії', '#475569'),
    'muted': ('Без голосу', '#64748b'),
}


def log(*a):
    try:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%H:%M:%S ') +
                    ' '.join(str(x) for x in a) + '\n')
    except Exception:
        pass


def load_cfg():
    cfg = dict(DEFAULTS)
    try:
        with open(CFG_PATH, 'r', encoding='utf-8') as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


# --------------------------------------------------------------------------- #
#  helpers: key names, opencode cli, speech
# --------------------------------------------------------------------------- #
VK = {
    'F1': 0x70, 'F2': 0x71, 'F3': 0x72, 'F4': 0x73, 'F5': 0x74, 'F6': 0x75,
    'F7': 0x76, 'F8': 0x77, 'F9': 0x78, 'F10': 0x79, 'F11': 0x7A, 'F12': 0x7B,
    'SPACE': 0x20, 'INSERT': 0x2D, 'HOME': 0x24, 'END': 0x23,
    'SCROLLLOCK': 0x91, 'PAUSE': 0x13, 'CAPSLOCK': 0x14,
}
MOD = {'ALT': 0x0001, 'CTRL': 0x0002, 'SHIFT': 0x0004, 'WIN': 0x0008}
MOD_NOREPEAT = 0x4000


def parse_hotkey(s):
    mods = 0
    vk = None
    for part in s.split('+'):
        p = part.strip().upper()
        if p in MOD:
            mods |= MOD[p]
        elif p in VK:
            vk = VK[p]
        elif len(p) == 1 and p.isalnum():
            vk = ord(p)
    if vk is None:
        raise ValueError('bad hotkey %r' % s)
    return mods | MOD_NOREPEAT, vk


def find_cli():
    base = os.path.join(os.environ.get('APPDATA', ''),
                        'ai.opencode.desktop', 'cli')
    best = None
    if os.path.isdir(base):
        for name in sorted(os.listdir(base)):
            p = os.path.join(base, name, 'opencode-cli.exe')
            if os.path.isfile(p):
                best = p
    return best


class Api:
    def __init__(self, cli):
        self.cli = cli
        self.lock = threading.Lock()

    def call(self, method, path, data=None, timeout=20):
        if not self.cli:
            return None
        cmd = [self.cli, 'api', method, path]
        if data is not None:
            cmd += ['--data', json.dumps(data, ensure_ascii=False)]
        with self.lock:
            try:
                p = subprocess.run(cmd, capture_output=True, timeout=timeout,
                                   creationflags=0x08000000)
            except Exception as e:
                log('cli error', e)
                return None
        out = p.stdout.decode('utf-8', 'replace').strip()
        if not out:
            log('cli empty', method, path,
                p.stderr.decode('utf-8', 'replace')[:200])
            return None
        try:
            return json.loads(out)
        except Exception:
            return out

    def active(self):
        r = self.call('get', '/api/session/active')
        if isinstance(r, dict) and isinstance(r.get('data'), dict):
            ids = list(r['data'].keys())
            if ids:
                return ids[0]
        return None

    def messages(self, sid, limit=2):
        r = self.call('get', '/api/session/%s/message?limit=%d&order=desc'
                      % (sid, limit))
        if isinstance(r, dict) and isinstance(r.get('data'), list):
            return r['data']
        return []

    def prompt(self, sid, text):
        return self.call('post', '/api/session/%s/prompt' % sid,
                         {'text': text})

    def session(self, sid):
        r = self.call('get', '/api/session/%s' % sid)
        if isinstance(r, dict) and isinstance(r.get('data'), dict):
            return r['data']
        return None

    def sessions(self):
        r = self.call('get', '/api/session')
        if isinstance(r, dict) and isinstance(r.get('data'), list):
            return r['data']
        return []

    def create_session(self, body):
        r = self.call('post', '/api/session', body)
        if isinstance(r, dict) and isinstance(r.get('data'), dict):
            return r['data'].get('id')
        return None


CLEAN = [(re.compile(r'```.*?```', re.S), ' '),
         (re.compile(r'`([^`]*)`'), r'\1'),
         (re.compile(r'!\[[^\]]*\]\([^)]*\)'), ' '),
         (re.compile(r'\[([^\]]*)\]\([^)]*\)'), r'\1'),
         (re.compile(r'https?://\S+'), ' '),
         (re.compile(r'[*_#>|]+'), ' '),
         (re.compile(r'^\s*[-–—]\s*', re.M), ' '),
         (re.compile(r'\s+'), ' ')]


def speakable(text, limit):
    t = text or ''
    for rx, rep in CLEAN:
        t = rx.sub(rep, t)
    t = t.strip()
    if len(t) > limit:
        cut = t[:limit]
        dot = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
        t = cut[:dot + 1] if dot > limit * 0.4 else cut
        t += ' …далі в чаті.'
    return t


def wav_to_text(path, lang):
    import speech_recognition as sr
    r = sr.Recognizer()
    with sr.AudioFile(path) as src:
        audio = r.record(src)
    return r.recognize_google(audio, language=lang)


PLAY = {'alias': None}


def stop_playback():
    """Cut the current mp3 short (used when the user starts talking)."""
    alias = PLAY.get('alias')
    if alias:
        ctypes.windll.winmm.mciSendStringW('stop %s' % alias, None, 0, None)


def synth_and_play(text, voice, out_path):
    import asyncio
    import edge_tts

    async def go():
        await edge_tts.Communicate(text, voice).save(out_path)

    asyncio.run(go())
    mci = ctypes.windll.winmm.mciSendStringW
    alias = 'ocv%d' % (int(time.time() * 1000) % 100000)
    mci('open "%s" type mpegvideo alias %s' % (out_path, alias), None, 0, None)
    PLAY['alias'] = alias
    try:
        mci('play %s wait' % alias, None, 0, None)
    finally:
        PLAY['alias'] = None
        mci('close %s' % alias, None, 0, None)


# --------------------------------------------------------------------------- #
#  overlay
# --------------------------------------------------------------------------- #
class Orb(tk.Tk):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.size = int(cfg['size'])
        self.pad_top = 12
        self.label_h = 28
        self.W = self.size + 18
        self.H = self.size + self.label_h + self.pad_top + 4

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = sw - self.W - int(cfg['margin_right'])
        y = sh - self.H - int(cfg['margin_bottom'])

        self.overrideredirect(True)
        self.attributes('-topmost', True)
        self.attributes('-transparentcolor', BG)
        self.configure(bg=BG)
        self.geometry('%dx%d+%d+%d' % (self.W, self.H, x, y))

        self.cv = tk.Canvas(self, width=self.W, height=self.H, bg=BG,
                            highlightthickness=0, bd=0)
        self.cv.pack()

        self.state = 'offline'
        self.label = ''
        self.level = 0.0
        self.phase = 0.0
        self.spin = 0.0
        self.tts_on = bool(cfg['tts'])

        self.q = queue.Queue()
        self.speaking = False
        self.tts_queue = queue.Queue()

        self.make_click_through()
        self.after(30, self.tick)
        self.after(150, self.apply_click_through)

    # -- window plumbing ---------------------------------------------------- #
    def make_click_through(self):
        self.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
        if not hwnd:
            hwnd = self.winfo_id()
        self.hwnd = hwnd
        user32 = ctypes.windll.user32
        style = user32.GetWindowLongW(hwnd, -20)
        style |= 0x00000020 | 0x08000000 | 0x00000080
        user32.SetWindowLongW(hwnd, -20, style)

    def apply_click_through(self):
        try:
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(self.hwnd, -20)
            user32.SetWindowLongW(self.hwnd, -20,
                                  style | 0x00000020 | 0x08000000 |
                                  0x00000080)
        except Exception:
            pass

    def set_state(self, state, label=None):
        self.state = state
        if label is not None:
            self.label = label
        elif state in TOOL_STATES:
            self.label = TOOL_STATES[state][0]
        elif state in BASE_STATES:
            self.label = BASE_STATES[state][0]

    def colour(self):
        if self.state in TOOL_STATES:
            return TOOL_STATES[self.state][1]
        return BASE_STATES.get(self.state, BASE_STATES['idle'])[1]

    # -- drawing ------------------------------------------------------------ #
    @staticmethod
    def mix(c1, c2, t):
        a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
        return '#%02x%02x%02x' % tuple(int(a[i] + (b[i] - a[i]) * t)
                                       for i in range(3))

    def tick(self):
        try:
            self.phase += 0.06
            self.spin = (self.spin + 3.2) % 360
            busy = (self.state in ('thinking', 'working', 'speaking') or
                    self.state in TOOL_STATES)
            self.draw(busy)
        except Exception:
            log('draw error', traceback.format_exc()[:800])
        self.after(33, self.tick)

    def draw(self, busy):
        import math
        cv = self.cv
        cv.delete('all')
        cx = self.W / 2
        cy = self.pad_top + self.size / 2
        r = self.size / 2 - 5
        col = self.colour()

        pulse = 0.5 + 0.5 * math.sin(self.phase * (2.2 if busy else 1.1))
        if self.state == 'listening':
            pulse = 0.35 + 0.65 * min(1.0, self.level * 6)

        for i in (2, 1):
            rr = r + i * 2.5
            cv.create_oval(cx - rr, cy - rr, cx + rr, cy + rr,
                           fill=self.mix(BG, col, 0.05 * i), outline='')

        steps = 14
        for i in range(steps):
            f = i / (steps - 1.0)
            rr = r * (1.0 - 0.90 * f)
            shade = self.mix('#161a21', INK, f)
            tint = (0.10 + 0.28 * pulse) if busy else 0.10
            cv.create_oval(cx - rr, cy - rr, cx + rr, cy + rr,
                           fill=self.mix(shade, col, tint * (1 - f) ** 2),
                           outline='')

        cv.create_oval(cx - r, cy - r, cx + r, cy + r,
                       outline=self.mix(BG, col, 0.55 + 0.35 * pulse),
                       width=3 if not busy else 4)

        if busy:
            for k in range(3):
                cv.create_arc(cx - r - 3, cy - r - 3, cx + r + 3, cy + r + 3,
                              start=self.spin + k * 120, extent=66,
                              style='arc', outline=col, width=3)

        hr = r * 0.18
        hx, hy = cx - r * 0.38, cy - r * 0.44
        cv.create_oval(hx - hr, hy - hr, hx + hr, hy + hr,
                       fill=self.mix('#ffffff', col, 0.25), outline='')

        if self.state == 'listening':
            n = 7
            base_y = cy + r * 0.46
            amp = min(1.0, self.level * 7)
            for i in range(n):
                h = 4 + 24 * amp * (0.35 + 0.65 *
                                    abs(math.sin(self.phase * 3 + i)))
                x = cx + (i - (n - 1) / 2) * (r * 0.16)
                cv.create_line(x, base_y - h / 2, x, base_y + h / 2,
                               fill=col, width=3, capstyle='round')

        if self.label:
            cv.create_text(cx, cy + r + 15, text=self.label,
                           fill=self.mix(BG, col, 0.92),
                           font=('Segoe UI Semibold', 10))

    # -- background workers ------------------------------------------------- #
    def speak(self, text):
        if not self.tts_on or not text:
            return
        self.tts_queue.put(text)

    def tts_worker(self):
        while True:
            text = self.tts_queue.get()
            if text is None:
                return
            try:
                self.speaking = True
                self.q.put(('state', 'speaking'))
                log('say', text[:90])
                out = os.path.join(tempfile.gettempdir(), 'ocv_tts.mp3')
                synth_and_play(text, self.cfg['voice'], out)
            except Exception as e:
                log('tts error', e)
            finally:
                self.speaking = False
                self.q.put(('state', 'idle'))

    # -- main pump ---------------------------------------------------------- #
    def pump(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == 'state':
                    if self.speaking and val not in ('speaking', 'listening'):
                        continue
                    self.set_state(val)
                elif kind == 'label':
                    self.label = val
                elif kind == 'set':
                    st, lb = val
                    self.set_state(st, lb)
                elif kind == 'level':
                    self.level = val
                elif kind == 'mistake':
                    self.set_state('error', val)
                    self.after(2200, lambda: self.set_state('idle'))
        except queue.Empty:
            pass
        self.after(60, self.pump)


# --------------------------------------------------------------------------- #
#  hotkeys
# --------------------------------------------------------------------------- #
class Hotkeys(threading.Thread):
    def __init__(self, spec, out):
        super().__init__(daemon=True)
        self.spec = spec
        self.out = out
        self.ids = {}

    def run(self):
        user32 = ctypes.windll.user32
        for i, (name, (mods, vk)) in enumerate(self.spec.items(), start=1):
            if not user32.RegisterHotKey(None, i, mods, vk):
                log('hotkey failed', name)
            else:
                self.ids[int(i)] = name
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == 0x0312:
                name = self.ids.get(int(msg.wParam))
                if name:
                    self.out(name)


# --------------------------------------------------------------------------- #
#  voice capture
# --------------------------------------------------------------------------- #
class Recorder:
    def __init__(self, cfg, q):
        self.cfg = cfg
        self.q = q
        self.lock = threading.Lock()
        self.recording = False
        self.frames = []
        self.t_start = 0.0
        self.t_last_voice = 0.0
        self.stream = None
        self.on_limit = None

    def start(self):
        import sounddevice as sd
        with self.lock:
            if self.recording:
                return
            self.frames = []
            self.recording = True
            self.t_start = time.time()
            self.t_last_voice = 0.0

        def cb(indata, frames, time_info, status):
            with self.lock:
                if not self.recording:
                    return
                self.frames.append(indata.copy())
                peak = float(abs(indata).max()) / 32768.0
                if peak > 0.02:
                    self.t_last_voice = time.time()
                self.q.put(('level', peak))

        self.stream = sd.InputStream(samplerate=16000, channels=1,
                                     dtype='int16', blocksize=800,
                                     callback=cb)
        self.stream.start()
        self.q.put(('state', 'listening'))
        threading.Thread(target=self.watch, daemon=True).start()

    def watch(self):
        while True:
            time.sleep(0.1)
            with self.lock:
                if not self.recording:
                    return
                elapsed = time.time() - self.t_start
            if elapsed > 30:
                # push-to-talk: only the hard limit stops us, the release does
                cb = self.on_limit
                if cb:
                    cb()
                return

    def stop(self):
        with self.lock:
            if not self.recording:
                return None
            self.recording = False
            frames = self.frames
            self.frames = []
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:
            pass
        self.stream = None
        if not frames:
            return None
        import numpy as np
        data = np.concatenate(frames, axis=0)
        path = os.path.join(tempfile.gettempdir(), 'ocv_in.wav')
        with wave.open(path, 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(data.tobytes())
        return path


# --------------------------------------------------------------------------- #
#  app
# --------------------------------------------------------------------------- #
class Live:
    def __init__(self):
        self.cfg = load_cfg()
        self.orb = Orb(self.cfg)
        self.api = Api(find_cli())
        self.sid = None
        self.voice_sid = None
        self.last_text_id = None
        self.rec = Recorder(self.cfg, self.orb.q)
        self.state_name = 'offline'

        self.hk_q = queue.Queue()
        self.rec.on_limit = lambda: self.hk_q.put('talk-stop')
        spec = {}
        for name, key in (('mute', 'mute_key'), ('quit', 'quit_key')):
            try:
                spec[name] = parse_hotkey(self.cfg[key])
            except Exception as e:
                log('hotkey', name, e)
        Hotkeys(spec, self.hk_q.put).start()

        from hotkeys import KeyboardHook
        self.kb = KeyboardHook(self.cfg['talk_key'],
                               int(self.cfg.get('hold_ms', 350)),
                               lambda: self.hk_q.put('talk-start'),
                               lambda: self.hk_q.put('talk-stop'),
                               log=log)
        self.kb.start()

        threading.Thread(target=self.orb.tts_worker, daemon=True).start()
        threading.Thread(target=self.poller, daemon=True).start()
        self.orb.after(60, self.orb.pump)
        self.orb.after(80, self.hotkey_pump)

    # -- hotkeys ------------------------------------------------------------ #
    def hotkey_pump(self):
        try:
            while True:
                name = self.hk_q.get_nowait()
                if name == 'talk-start':
                    self.start_talk()
                elif name == 'talk-stop':
                    self.finish_talk()
                elif name == 'mute':
                    self.toggle_mute()
                elif name == 'quit':
                    log('quit by hotkey')
                    self.orb.destroy()
                    return
        except queue.Empty:
            pass
        self.orb.after(80, self.hotkey_pump)

    @staticmethod
    def beep(freq, ms=55):
        def go():
            try:
                import winsound
                winsound.Beep(freq, ms)
            except Exception:
                pass
        threading.Thread(target=go, daemon=True).start()

    def start_talk(self):
        stop_playback()
        self.beep(1040, 45)
        log('talk start')
        try:
            self.rec.start()
        except Exception as e:
            log('rec start', e)
            self.orb.q.put(('mistake', 'Мікрофон?'))
            return
        # the TTS worker may push 'idle' right after we were cut off
        self.orb.after(150, self._assert_listening)

    def _assert_listening(self):
        if self.rec.recording:
            self.orb.set_state('listening')

    def finish_talk(self):
        if not self.rec.recording:
            return
        path = self.rec.stop()
        self.beep(660, 45)
        log('talk stop', path)
        self.orb.q.put(('level', 0.0))
        if not path:
            self.orb.q.put(('state', 'idle'))
            return
        self.orb.q.put(('state', 'thinking'))
        threading.Thread(target=self.transcribe, args=(path,),
                         daemon=True).start()

    def toggle_mute(self):
        self.orb.tts_on = not self.orb.tts_on
        if self.orb.tts_on:
            self.orb.q.put(('set', ('idle', '')))
        else:
            self.orb.q.put(('set', ('muted', 'Без голосу')))
        self.orb.after(1600, lambda: self.orb.set_state('idle'))

    def transcribe(self, path):
        try:
            text = wav_to_text(path, self.cfg['stt_lang'])
            text = (text or '').strip()
        except Exception as e:
            log('stt', repr(e)[:300])
            text = ''
        if not text:
            self.orb.q.put(('mistake', 'Не розчув'))
            return
        log('heard:', text)
        self.orb.q.put(('set', ('thinking', text[:26])))
        sid = self.voice_sid or self.ensure_voice_session()
        if not sid:
            self.orb.q.put(('mistake', 'Немає сесії'))
            return
        if self.api.prompt(sid, '%s\n\n(%s)' % (text, self.cfg['voice_hint'])) is None:
            self.orb.q.put(('mistake', 'Не надіслалось'))

    # -- the dedicated voice session ---------------------------------------- #
    def save_voice_session(self):
        try:
            with open(SESSION_PATH, 'w', encoding='utf-8') as f:
                json.dump({'id': self.voice_sid}, f)
        except Exception:
            pass

    def ensure_voice_session(self):
        """Reuse (or create) a session that only voice commands go to, so the
        chat you are typing in stays clean."""
        title = self.cfg.get('voice_title') or 'OpenCode Live'
        if self.voice_sid and self.api.session(self.voice_sid):
            return self.voice_sid
        try:
            with open(SESSION_PATH, 'r', encoding='utf-8') as f:
                saved = (json.load(f) or {}).get('id')
            if saved and self.api.session(saved):
                self.voice_sid = saved
                log('voice session', saved)
                return saved
        except Exception:
            pass
        for s in self.api.sessions():
            if (s.get('title') or '').strip() == title:
                self.voice_sid = s.get('id')
                if self.voice_sid:
                    self.save_voice_session()
                    log('voice session', self.voice_sid)
                    return self.voice_sid
        body = {'title': title}
        active = self.api.active()
        src = self.api.session(active) if active else None
        if src:
            if src.get('agent'):
                body['agent'] = src['agent']
            if isinstance(src.get('model'), dict):
                body['model'] = src['model']
            directory = (src.get('location') or {}).get('directory')
            if directory:
                body['location'] = {'directory': directory}
        sid = self.api.create_session(body)
        if sid:
            self.voice_sid = sid
            self.save_voice_session()
            log('voice session', sid, 'created')
        return sid

    # -- polling ------------------------------------------------------------ #
    def poller(self):
        last_check = 0.0
        while True:
            try:
                now = time.time()
                if not self.voice_sid or now - last_check > 20.0:
                    self.ensure_voice_session()
                    last_check = now
                sid = self.voice_sid
                if not sid:
                    self.orb.q.put(('state', 'offline'))
                    time.sleep(1.5)
                    continue
                self.consume(self.api.messages(sid, limit=3))
            except Exception:
                log('poll', traceback.format_exc()[:600])
            time.sleep(float(self.cfg['poll_running'])
                       if self.state_name != 'idle'
                       else float(self.cfg['poll_idle']))

    def consume(self, msgs):
        if not msgs or self.rec.recording:
            return
        last = msgs[0]
        mtype = last.get('type')
        parts = last.get('content') or []
        done = bool((last.get('time') or {}).get('completed'))

        # ---- speech: newest finished answer of the voice session ---------- #
        answer = None
        for m in msgs:
            if (m.get('type') == 'assistant' and
                    (m.get('time') or {}).get('completed')):
                answer = m
                break
        if answer and answer.get('id') != self.last_text_id:
            first = self.last_text_id is None
            self.last_text_id = answer.get('id')
            aparts = answer.get('content') or []
            # a message that carries tool calls is progress chatter, not an
            # answer -- never read that out loud
            if not first and not any(p.get('type') == 'tool' for p in aparts):
                text = '\n'.join(p.get('text', '') for p in aparts
                                 if p.get('type') == 'text')
                say = speakable(text, int(self.cfg['max_speech_chars']))
                if say:
                    self.orb.speak(say)

        # ---- orb state ---------------------------------------------------- #
        if mtype == 'idle':
            if self.state_name != 'idle':
                self.state_name = 'idle'
                self.orb.q.put(('state', 'idle'))
            return
        if mtype == 'user':
            self.state_name = 'thinking'
            self.orb.q.put(('state', 'thinking'))
            return
        if mtype != 'assistant':
            return

        running = None
        for p in parts:
            if p.get('type') == 'tool':
                if (p.get('state') or {}).get('status') in ('running',
                                                            'pending'):
                    running = p.get('name') or 'tool'

        if running:
            key = running if running in TOOL_STATES else 'working'
            self.state_name = key
            if key == 'working':
                self.orb.q.put(('set', ('working', running[:16])))
            else:
                self.orb.q.put(('state', key))
        elif not done:
            self.state_name = 'thinking'
            self.orb.q.put(('state', 'thinking'))
        elif self.state_name != 'idle':
            self.state_name = 'idle'
            self.orb.q.put(('state', 'idle'))


def main():
    log('--- start ---')
    app = Live()
    app.orb.mainloop()


if __name__ == '__main__':
    try:
        main()
    except Exception:
        log('FATAL', traceback.format_exc())
        raise

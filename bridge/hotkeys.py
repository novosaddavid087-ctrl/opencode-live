# -*- coding: utf-8 -*-
"""Global keyboard hook for a *safe* talk key.

A plain letter key (F) cannot be grabbed blindly: it has to keep typing
normally. So the hook works like this:

  * key pressed  -> swallowed, timer starts
  * released < hold_ms  -> the key is replayed, so it types as usual
  * held >= hold_ms     -> "talk-start" fires; releasing sends "talk-stop"

Modifier combinations (Ctrl/Alt/Shift/Win + key) are never intercepted.
"""
import ctypes
import ctypes.wintypes as wt
import os
import threading
import time

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105

VK = {'F1': 0x70, 'F2': 0x71, 'F3': 0x72, 'F4': 0x73, 'F5': 0x74, 'F6': 0x75,
      'F7': 0x76, 'F8': 0x77, 'F9': 0x78, 'F10': 0x79, 'F11': 0x7A,
      'F12': 0x7B, 'SPACE': 0x20, 'INSERT': 0x2D, 'HOME': 0x24, 'END': 0x23,
      'SCROLLLOCK': 0x91, 'PAUSE': 0x13, 'CAPSLOCK': 0x14, 'TAB': 0x09,
      '`': 0xC0, '-': 0xBD, '=': 0xBB, '[': 0xDB, ']': 0xDD, ';': 0xBA,
      ',': 0xBC, '.': 0xBE, '/': 0xBF, '\\': 0xDC}


def vk_of(name):
    n = name.strip().upper()
    if n in VK:
        return VK[n]
    if len(n) == 1 and n.isalnum():
        return ord(n)
    raise ValueError('unknown key %r' % name)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [('vkCode', wt.DWORD), ('scanCode', wt.DWORD),
                ('flags', wt.DWORD), ('time', wt.DWORD),
                ('dwExtraInfo', ctypes.c_void_p)]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM,
                              wt.LPARAM)
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MAGIC = 0x4F43564C      # 'OCVL' stamped on our replay keystrokes
MODIFIER_VKS = (0x11, 0x12, 0x10, 0x5B, 0x5C)   # ctrl alt shift lwin rwin

# 64-bit safe prototypes: without these ctypes truncates LPARAM to 32 bits
# and every hook call blows up with OverflowError.
_U32 = ctypes.windll.user32
_U32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM,
                                wt.LPARAM]
_U32.CallNextHookEx.restype = ctypes.c_ssize_t
_U32.SetWindowsHookExW.restype = ctypes.c_void_p
_U32.SendInput.argtypes = [wt.UINT, ctypes.c_void_p, ctypes.c_int]
_U32.SendInput.restype = wt.UINT
_U32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]


class KeyboardHook(threading.Thread):
    """Calls on_start() once the talk key is held, on_stop() on release."""

    def __init__(self, talk_key, hold_ms, on_start, on_stop, log=None):
        super().__init__(daemon=True)
        self.vk = vk_of(talk_key)
        self.hold = max(0.12, hold_ms / 1000.0)
        self.on_start = on_start
        self.on_stop = on_stop
        self.log = log or (lambda *a: None)
        self.down = False
        self.grabbed = False
        self.t0 = 0.0
        self.talking = False
        self._st = threading.Lock()
        self._cv = threading.Condition()
        self._deadline = 0.0
        self._proc = HOOKPROC(self._cb)
        self.hook = None

    # -- hook --------------------------------------------------------------- #
    def _cb(self, nCode, wParam, lParam):
        if nCode != 0:
            return ctypes.windll.user32.CallNextHookEx(None, nCode, wParam,
                                                       lParam)
        kb = KBDLLHOOKSTRUCT.from_address(int(lParam))
        user32 = ctypes.windll.user32
        if kb.vkCode != self.vk:
            return user32.CallNextHookEx(None, nCode, wParam, lParam)
        if kb.dwExtraInfo == MAGIC:
            # our own replay: let it through even in the injected test mode
            return user32.CallNextHookEx(None, nCode, wParam, lParam)
        if kb.flags & 0x10 and os.environ.get('OCV_ALLOW_INJECTED') != '1':
            # LLKHF_INJECTED -> input from another program, leave it alone
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        if wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
            if any(user32.GetAsyncKeyState(v) & 0x8000
                   for v in MODIFIER_VKS):
                # Ctrl+F, Alt+F ... leave them alone
                return user32.CallNextHookEx(None, nCode, wParam, lParam)
            arm = False
            with self._st:
                if not self.down:
                    self.down = True
                    self.grabbed = True
                    self.t0 = time.time()
                    self.talking = False
                    arm = True
            # Never spawn threads inside a low-level hook callback: it can
            # deadlock with an in-flight numpy/sounddevice import. Wake the
            # persistent hold worker instead. Auto-repeat keydowns must not
            # push the deadline forward, so arm it only on the first press.
            if arm:
                with self._cv:
                    self._deadline = self.t0 + self.hold
                    self._cv.notify()
            return 1
        if wParam in (WM_KEYUP, WM_SYSKEYUP):
            with self._st:
                if not self.grabbed:
                    # we never swallowed the matching keydown
                    return user32.CallNextHookEx(None, nCode, wParam,
                                                 lParam)
                self.grabbed = False
                self.down = False
                was_talking = self.talking
                self.talking = False
                held = time.time() - self.t0
            with self._cv:
                self._deadline = 0.0
                self._cv.notify()
            if was_talking:
                self.on_stop()
            elif held < self.hold:
                self._replay()
            return 1
        return user32.CallNextHookEx(None, nCode, wParam, lParam)

    def _maybe_start(self):
        with self._st:
            if not self.down or self.talking:
                return
            left = self.hold - (time.time() - self.t0)
            if left > 0.005:
                with self._cv:
                    self._deadline = time.time() + left
                    self._cv.notify()
                return
            self.talking = True
        self.on_start()

    def _hold_loop(self):
        """Fires on_start once the key has been held long enough."""
        while True:
            with self._cv:
                while self._deadline == 0.0:
                    self._cv.wait()
                delay = self._deadline - time.time()
                if delay > 0:
                    self._cv.wait(delay)
                    continue
                self._deadline = 0.0
            self._maybe_start()

    def _replay(self):
        """Type the key the user actually pressed."""
        user32 = ctypes.windll.user32
        user32.SendInput.argtypes = [wt.UINT, ctypes.c_void_p, ctypes.c_int]
        user32.SendInput.restype = wt.UINT
        scan = user32.MapVirtualKeyW(self.vk, 0)
        inp = (INPUT * 2)()
        for i, flags in enumerate((0, KEYEVENTF_KEYUP)):
            inp[i].type = INPUT_KEYBOARD
            inp[i].ki.wVk = self.vk
            inp[i].ki.wScan = scan
            inp[i].ki.dwFlags = flags
            inp[i].ki.dwExtraInfo = ctypes.c_void_p(MAGIC)
        n = user32.SendInput(2, ctypes.byref(inp), ctypes.sizeof(INPUT))
        if n != 2:
            self.log('replay failed', n, ctypes.get_last_error())

    # -- thread ------------------------------------------------------------- #
    def run(self):
        user32 = ctypes.windll.user32
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        self.hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, None,
                                             0)
        if not self.hook:
            self.log('hook install failed', ctypes.GetLastError())
            return
        self.log('hook installed for vk=%d hold=%.2fs' % (self.vk, self.hold))
        threading.Thread(target=self._hold_loop, daemon=True).start()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wt.WORD), ('wScan', wt.WORD), ('dwFlags', wt.DWORD),
                ('time', wt.DWORD), ('dwExtraInfo', ctypes.c_void_p)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wt.LONG), ('dy', wt.LONG), ('mouseData', wt.DWORD),
                ('dwFlags', wt.DWORD), ('time', wt.DWORD),
                ('dwExtraInfo', ctypes.c_void_p)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [('uMsg', wt.DWORD), ('wParamL', wt.WORD),
                ('wParamH', wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [('ki', KEYBDINPUT), ('mi', MOUSEINPUT), ('hi', HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ('u',)
    _fields_ = [('type', wt.DWORD), ('u', _INPUTUNION)]

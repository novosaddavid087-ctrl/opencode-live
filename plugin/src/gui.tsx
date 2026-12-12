// OpenCode Live -- floating orb overlay for OpenCode Desktop.
//
// `main` runs in the Electron main process: it owns the always-on-top,
// click-through orb window, keeps a dedicated "OpenCode Live" voice session
// and mirrors that session's state into the orb and the titlebar pill.
// `setup` runs in every app window and contributes the titlebar pill and
// commands.
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process"
import { existsSync } from "node:fs"
import { dirname } from "node:path"
import { Schema } from "effect"
import { BrowserWindow, screen } from "electron"
import { Command, Ipc, Plugin, TitlebarItem } from "@opencode/plugin/gui"

const ORB_W = 210
const ORB_H = 232
const ORB_SIZE = 190

const VOICE_TITLE = "OpenCode Live"
const VOICE_HINT =
  "Відповідай 1–2 короткими реченнями, без markdown і списків — тебе озвучують вголос."

type Snapshot = { state: string; label: string }

const Live = Ipc.define({
  id: "opencode-live.state",
  state: Schema.Struct({ state: Schema.String, label: Schema.String }),
  methods: { toggle: {} },
})

const TOOL_STATES: Record<string, Snapshot> = {
  read: { state: "read", label: "Читання" },
  shell: { state: "shell", label: "Термінал" },
  terminal: { state: "terminal", label: "Термінал" },
  glob: { state: "glob", label: "Glob" },
  grep: { state: "grep", label: "Grep" },
  write: { state: "write", label: "Запис" },
  edit: { state: "edit", label: "Редагування" },
  webfetch: { state: "webfetch", label: "Мережа" },
  websearch: { state: "websearch", label: "Пошук" },
  question: { state: "question", label: "Питання" },
  task: { state: "task", label: "Підзадача" },
  todowrite: { state: "todowrite", label: "План" },
  skill: { state: "skill", label: "Скіл" },
  codesearch: { state: "codesearch", label: "Код" },
}

const BASE_STATES: Record<string, Snapshot> = {
  idle: { state: "idle", label: "" },
  thinking: { state: "thinking", label: "Думаю…" },
  listening: { state: "listening", label: "Слухаю…" },
  speaking: { state: "speaking", label: "Говорю…" },
  working: { state: "working", label: "Працюю…" },
  error: { state: "error", label: "Помилка" },
  offline: { state: "offline", label: "Немає звʼязку" },
  muted: { state: "muted", label: "Без голосу" },
}

function base(name: keyof typeof BASE_STATES): Snapshot {
  return BASE_STATES[name]
}

function speakable(text: string, max = 260): string {
  const clean = text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`[^`]*`/g, " ")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/[#>*_~|]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
  if (clean.length <= max) return clean
  const cut = clean.slice(0, max)
  const dot = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf("! "), cut.lastIndexOf("? "))
  return dot > 40 ? cut.slice(0, dot + 1) : cut + "…"
}

const ORB_HTML = String.raw`<!doctype html>
<html><head><meta charset="utf-8"><style>
  html,body{margin:0;padding:0;background:transparent;overflow:hidden;
            font-family:'Segoe UI',system-ui,sans-serif;cursor:default;
            user-select:none;-webkit-user-select:none}
  #c{display:block;width:100%;height:100%}
</style></head><body><canvas id="c"></canvas>
<script>
  const cv = document.getElementById('c')
  const ctx = cv.getContext('2d')
  const DPR = window.devicePixelRatio || 1
  const W = __W__, H = __H__, S = __S__
  cv.width = W * DPR; cv.height = H * DPR
  cv.style.width = W + 'px'; cv.style.height = H + 'px'
  ctx.scale(DPR, DPR)

  const TOOL = {
    read: ['Читання', '#34d399'], shell: ['Термінал', '#f59e0b'],
    terminal: ['Термінал', '#f59e0b'],
    glob: ['Glob', '#60a5fa'], grep: ['Grep', '#a78bfa'],
    write: ['Запис', '#ef4444'], edit: ['Редагування', '#fb923c'],
    webfetch: ['Мережа', '#38bdf8'], websearch: ['Пошук', '#38bdf8'],
    question: ['Питання', '#facc15'], task: ['Підзадача', '#ec4899'],
    todowrite: ['План', '#94a3b8'], skill: ['Скіл', '#c084fc'],
    codesearch: ['Код', '#22d3ee']
  }
  const BASE = {
    idle: ['', '#334155'], thinking: ['Думаю…', '#8b5cf6'],
    listening: ['Слухаю…', '#22d3ee'], speaking: ['Говорю…', '#3b82f6'],
    working: ['Працюю…', '#f59e0b'], error: ['Помилка', '#ef4444'],
    offline: ['Немає звʼязку', '#475569'], muted: ['Без голосу', '#64748b']
  }

  let snap = { state: 'offline', label: 'Немає звʼязку' }
  let level = 0
  window.__live = (next) => { if (next && next.state) snap = next }
  window.__liveLevel = (value) => { level = Number(value) || 0 }

  const TOOL_KEYS = Object.keys(TOOL)
  let phase = 0, spin = 0

  function mix(a, b, k) {
    return a.map((v, i) => Math.round(v + (b[i] - v) * k))
  }
  function hex(c) {
    return [parseInt(c.slice(1, 3), 16), parseInt(c.slice(3, 5), 16),
            parseInt(c.slice(5, 7), 16)]
  }
  function rgb(c) { return 'rgb(' + c[0] + ',' + c[1] + ',' + c[2] + ')' }

  function stateInfo(s) {
    if (TOOL[s]) return { label: TOOL[s][0], col: hex(TOOL[s][1]) }
    const b = BASE[s] || BASE.idle
    return { label: b[0], col: hex(b[1]) }
  }

  function draw() {
    phase += 0.06
    spin = (spin + 3.2) % 360
    ctx.clearRect(0, 0, W, H)

    const cx = S / 2, cy = S / 2 + 6, r = S / 2 - 12
    const info = stateInfo(snap.state)
    const col = info.col
    const busy = snap.state === 'thinking' || snap.state === 'working' ||
                 snap.state === 'speaking' || !!TOOL[snap.state]
    const listening = snap.state === 'listening'

    const pulse = 0.5 + 0.5 * Math.sin(phase * (2.2 * (busy ? 1 : 0.5)))
    const breathe = listening ? 0.5 + 0.5 * Math.sin(phase * 2.6) : pulse

    for (let i = 2; i >= 1; i--) {
      const rr = r + i * 2.5
      ctx.beginPath(); ctx.arc(cx, cy, rr, 0, Math.PI * 2)
      ctx.fillStyle = rgb(mix([10, 12, 16], col, 0.05 * i))
      ctx.fill()
    }

    const steps = 14
    for (let i = 0; i < steps; i++) {
      const f = i / (steps - 1)
      const rr = r * (1 - 0.9 * f)
      const shade = mix([22, 26, 33], [5, 7, 10], f)
      const tint = (busy || listening) ? 0.10 + 0.26 * breathe : 0.10
      ctx.beginPath(); ctx.arc(cx, cy, rr, 0, Math.PI * 2)
      ctx.fillStyle = rgb(mix(shade, col, tint * Math.pow(1 - f, 2)))
      ctx.fill()
    }

    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2)
    ctx.strokeStyle = rgb(mix([10, 12, 16], col, 0.55 + 0.35 * (busy ? pulse : 0.4)))
    ctx.lineWidth = busy ? 4 : 3
    ctx.stroke()

    if (busy) {
      for (let k = 0; k < 3; k++) {
        ctx.beginPath()
        ctx.arc(cx, cy, r + 3, (spin + k * 120) * Math.PI / 180,
                (spin + k * 120 + 66) * Math.PI / 180)
        ctx.strokeStyle = rgb(col)
        ctx.lineWidth = 3
        ctx.stroke()
      }
    }

    if (listening) {
      const n = 7, baseY = cy + r * 0.46
      const amp = Math.max(0.18, Math.min(1, level * 6))
      for (let i = 0; i < n; i++) {
        const h = 4 + 22 * amp * (0.35 + 0.65 * Math.abs(Math.sin(phase * 3 + i)))
        const x = cx + (i - (n - 1) / 2) * (r * 0.16)
        ctx.beginPath(); ctx.moveTo(x, baseY - h / 2); ctx.lineTo(x, baseY + h / 2)
        ctx.strokeStyle = rgb(col); ctx.lineWidth = 3
        ctx.lineCap = 'round'; ctx.stroke()
      }
    }

    const hr = r * 0.18
    ctx.beginPath(); ctx.arc(cx - r * 0.38, cy - r * 0.44, hr, 0, Math.PI * 2)
    ctx.fillStyle = rgb(mix([255, 255, 255], col, 0.25))
    ctx.fill()

    if (snap.label) {
      ctx.font = '600 11px "Segoe UI", system-ui, sans-serif'
      ctx.textAlign = 'center'
      ctx.fillStyle = rgb(mix([10, 12, 16], col, 0.95))
      ctx.fillText(snap.label, W / 2, H - 10)
    }

    requestAnimationFrame(draw)
  }
  draw()
</script></body></html>`

let orb: BrowserWindow | null = null
let shown: Snapshot = base("offline")
let agentState: Snapshot = base("offline")
let voiceState: Snapshot | null = null
let notice: { snap: Snapshot; until: number } | null = null

function effective(): Snapshot {
  if (notice && notice.until > Date.now()) return notice.snap
  return voiceState ?? agentState
}

function pushOrb(next: Snapshot) {
  if (!orb || orb.isDestroyed()) return
  void orb.webContents
    .executeJavaScript(
      `window.__live && window.__live(${JSON.stringify(next)})`,
    )
    .catch(() => undefined)
}

function render(force = false) {
  const next = effective()
  if (!force && shown.state === next.state && shown.label === next.label) {
    return
  }
  shown = next
  pushOrb(next)
  provider?.changed()
}

function flash(snap: Snapshot, ms = 2200) {
  notice = { snap, until: Date.now() + ms }
  render()
  setTimeout(() => {
    notice = null
    render()
  }, ms + 20)
}

function makeOrb(): BrowserWindow | null {
  if (orb && !orb.isDestroyed()) return orb
  const area = screen.getPrimaryDisplay().workArea
  orb = new BrowserWindow({
    width: ORB_W,
    height: ORB_H,
    x: Math.round(area.x + area.width - ORB_W - 34),
    y: Math.round(area.y + area.height - ORB_H - 58),
    transparent: true,
    backgroundColor: "#00000000",
    frame: false,
    resizable: false,
    movable: false,
    minimizable: false,
    maximizable: false,
    fullscreenable: false,
    skipTaskbar: true,
    focusable: false,
    hasShadow: false,
    alwaysOnTop: true,
    webPreferences: {
      backgroundThrottling: false,
    },
  })
  orb.setAlwaysOnTop(true, "screen-saver")
  orb.setIgnoreMouseEvents(true)
  orb.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true })
  const html = ORB_HTML
    .replace("__W__", String(ORB_W))
    .replace("__H__", String(ORB_H))
    .replace("__S__", String(ORB_SIZE))
  void orb
    .loadURL("data:text/html;charset=utf-8," + encodeURIComponent(html))
    .catch(() => undefined)
  orb.webContents.on("did-finish-load", () => {
    pushOrb(shown)
    orb?.showInactive()
  })
  orb.once("ready-to-show", () => orb?.showInactive())
  orb.on("closed", () => {
    orb = null
  })
  return orb
}

let provider: { changed(window?: number): void } | undefined

export default Plugin.define({
  i18n: {
    en: {
      "command.toggle": "OpenCode Live: show or hide the orb",
      "titlebar.live": "OpenCode Live",
    },
    uk: {
      "command.toggle": "OpenCode Live: показати або сховати орб",
      "titlebar.live": "OpenCode Live",
    },
  },

  main(ctx) {
    // The Ipc is what the titlebar pill reads; the orb window is owned here.
    let hidden = false
    provider = ctx.provide(Live, {
      state: () => ({ state: shown.state, label: shown.label }),
      toggle: () => {
        hidden = !hidden
        const win = makeOrb()
        if (!win) return
        if (hidden) win.hide()
        else win.showInactive()
        return undefined
      },
    })

    const voice = ctx.storage.store("voiceSession", {
      schema: Schema.String,
      initial: "",
    })

    let sid = ""
    let lastSpoken: string | null = null
    let timer: ReturnType<typeof setTimeout> | undefined
    let stopped = false

    ctx.onCleanup(() => {
      stopped = true
      if (timer) clearTimeout(timer)
      stopBridge()
      if (orb && !orb.isDestroyed()) orb.destroy()
      orb = null
    })

    const client = ctx.client

    // ---- native bridge: hold-to-talk, STT and TTS live in Python ---------- //
    let bridge: ChildProcessWithoutNullStreams | null = null
    let bridgeBuf = ""
    let bridgeRestarts = 0

    function sendBridge(msg: unknown): boolean {
      if (!bridge || bridge.killed) return false
      try {
        bridge.stdin.write(JSON.stringify(msg) + "\n")
        return true
      } catch {
        return false
      }
    }

    function stopBridge() {
      const proc = bridge
      if (!proc) return
      bridge = null
      sendBridgeRaw(proc, { cmd: "quit" })
      setTimeout(() => {
        try {
          proc.kill()
        } catch {
          // already gone
        }
      }, 700)
    }

    function sendBridgeRaw(proc: ChildProcessWithoutNullStreams, msg: unknown) {
      try {
        proc.stdin.write(JSON.stringify(msg) + "\n")
      } catch {
        // pipe closed
      }
    }

    function onBridgeLine(line: string) {
      let msg: any
      try {
        msg = JSON.parse(line)
      } catch {
        return
      }
      switch (msg.type) {
        case "ready":
          bridgeRestarts = 0
          ctx.log.write("info", "opencode-live: bridge ready", { key: msg.key })
          break
        case "state":
          if (msg.state === "listening") voiceState = base("listening")
          else if (msg.state === "thinking") voiceState = base("thinking")
          else if (msg.state === "idle") voiceState = null
          render()
          break
        case "level":
          if (orb && !orb.isDestroyed()) {
            const value = Number(msg.value) || 0
            void orb.webContents
              .executeJavaScript(`window.__liveLevel && window.__liveLevel(${value})`)
              .catch(() => undefined)
          }
          break
        case "heard":
          void onHeard(String(msg.text || ""))
          break
        case "speech-start":
          voiceState = base("speaking")
          render()
          break
        case "speech-end":
          voiceState = null
          render()
          break
        case "error":
          flash({
            state: "error",
            label: String(msg.message || "Помилка").slice(0, 20),
          })
          break
      }
    }

    function defaultPython(): string {
      const local = process.env.LOCALAPPDATA
      if (local) {
        const candidates = [
          `${local}\\Python\\pythoncore-3.15-64\\pythonw.exe`,
          `${local}\\Programs\\Python\\Python315\\pythonw.exe`,
          `${local}\\Programs\\Python\\Python314\\pythonw.exe`,
          `${local}\\Programs\\Python\\Python313\\pythonw.exe`,
          `${local}\\Programs\\Python\\Python312\\pythonw.exe`,
        ]
        const hit = candidates.find((p) => existsSync(p))
        if (hit) return hit
      }
      return "pythonw"
    }

    function startBridge() {
      const opt = (ctx.options ?? {}) as Record<string, unknown>
      const python =
        typeof opt.python === "string" && opt.python ? opt.python : defaultPython()
      const script =
        typeof opt.bridge === "string" && opt.bridge
          ? opt.bridge
          : `${process.env.USERPROFILE}\\Documents\\OpenCodeLive\\bridge.py`
      if (!existsSync(script)) {
        ctx.log.write("warn", "opencode-live: bridge script not found", { script })
        return
      }
      try {
        bridge = spawn(python, [script], {
          cwd: dirname(script),
          stdio: ["pipe", "pipe", "pipe"],
          windowsHide: true,
        })
      } catch (err) {
        ctx.log.write("warn", "opencode-live: bridge spawn failed", {
          error: String(err),
        })
        return
      }
      bridge.stdout.setEncoding("utf-8")
      bridge.stdout.on("data", (chunk: string) => {
        bridgeBuf += chunk
        let idx = bridgeBuf.indexOf("\n")
        while (idx >= 0) {
          const line = bridgeBuf.slice(0, idx).trim()
          bridgeBuf = bridgeBuf.slice(idx + 1)
          if (line) onBridgeLine(line)
          idx = bridgeBuf.indexOf("\n")
        }
      })
      bridge.stderr.setEncoding("utf-8")
      bridge.stderr.on("data", (chunk: string) => {
        ctx.log.write("debug", "opencode-live: bridge stderr", {
          text: String(chunk).slice(0, 400),
        })
      })
      bridge.on("error", (err) => {
        ctx.log.write("warn", "opencode-live: bridge error", {
          error: String(err),
        })
        bridge = null
        if (voiceState) {
          voiceState = null
          render()
        }
      })
      bridge.on("exit", (code) => {
        bridge = null
        if (voiceState) {
          voiceState = null
          render()
        }
        ctx.log.write("info", "opencode-live: bridge exited", { code })
        // Keep the voice hotkey alive if the helper dies on its own.
        if (!stopped && bridgeRestarts < 10) {
          bridgeRestarts += 1
          setTimeout(() => {
            if (!stopped && !bridge) startBridge()
          }, 1500)
        }
      })
      ctx.log.write("info", "opencode-live: bridge spawned", { python, script })
    }

    async function onHeard(text: string) {
      if (!text) return
      try {
        if (!sid) sid = await ensureVoice()
        agentState = base("thinking")
        voiceState = null
        render()
        await client.session.prompt({
          sessionID: sid,
          text: `${text}\n\n(${VOICE_HINT})`,
        })
      } catch (err) {
        ctx.log.write("warn", "opencode-live: prompt failed", {
          error: String(err),
        })
        flash({ state: "error", label: "Не надіслалось" })
      }
    }

    async function ensureVoice(): Promise<string> {
      const cached = voice.value
      if (cached) {
        try {
          await client.session.get({ sessionID: cached })
          return cached
        } catch {
          // deleted session -- fall through and make another
        }
      }

      let activeID: string | undefined
      try {
        const active = await client.session.active()
        activeID = Object.keys(active)[0]
      } catch {
        // no active session: still create a clean voice session
      }

      let src: Awaited<ReturnType<typeof client.session.get>> | undefined
      if (activeID) {
        src = await client.session.get({ sessionID: activeID }).catch(() => undefined)
      }

      const directory = src?.location?.directory
      if (directory) {
        const list = await client.session.list({ limit: 50, directory })
        const found = list.data.find(
          (s) => s.title === VOICE_TITLE && s.location.directory === directory,
        )
        if (found) {
          voice.set(found.id)
          return found.id
        }
      }

      const created = await client.session.create({
        title: VOICE_TITLE,
        agent: src?.agent,
        model: src?.model,
        location: directory ? { directory } : undefined,
      })
      voice.set(created.id)
      return created.id
    }

    function consume(messages: any[]) {
      if (!messages.length) return
      const newest = messages[0]

      // Speak only the newest finished assistant message that carries no tool
      // parts. Skip the one already in history on startup.
      const answer = messages.find(
        (m) => m.type === "assistant" && m.time && m.time.completed,
      )
      if (answer && answer.id !== lastSpoken) {
        const first = lastSpoken === null
        lastSpoken = answer.id
        const parts = answer.content || []
        const hasTool = parts.some((p: any) => p.type === "tool")
        if (!first && !hasTool) {
          const text = parts
            .filter((p: any) => p.type === "text")
            .map((p: any) => p.text)
            .join("\n")
          const say = speakable(text)
          if (say) {
            ctx.log.write("info", "opencode-live: speech", {
              text: say.slice(0, 160),
            })
            if (!sendBridge({ cmd: "speak", text: say })) {
              ctx.log.write("info", "opencode-live: no bridge for speech")
            }
          }
        }
      }

      if (newest.type === "idle") {
        agentState = base("idle")
        return render()
      }
      if (newest.type === "user") {
        agentState = base("thinking")
        return render()
      }
      if (newest.type !== "assistant") return

      const parts = newest.content || []
      let running: string | undefined
      for (const p of parts) {
        if (p.type !== "tool") continue
        const status = p.state?.status
        if (status === "running" || status === "streaming" || status === "pending") {
          running = p.name || "tool"
        }
      }

      if (running) {
        const known = TOOL_STATES[running]
        agentState = known
          ? known
          : {
              state: "working",
              label: running.length > 16 ? running.slice(0, 16) + "…" : running,
            }
        return render()
      }

      if (!newest.time?.completed) {
        agentState = base("thinking")
        return render()
      }
      agentState = base("idle")
      render()
    }

    async function tick() {
      if (stopped) return
      try {
        if (!sid) sid = await ensureVoice()
        const list = await client.message.list({
          sessionID: sid,
          limit: 3,
          order: "desc",
        })
        consume(list.data as any[])
      } catch (err) {
        ctx.log.write("debug", "opencode-live: poll failed", {
          error: String(err),
        })
        if (agentState.state !== "offline") {
          agentState = base("offline")
          render()
        }
      }
      if (!stopped) {
        const busy = effective().state !== "idle" && effective().state !== "offline"
        timer = setTimeout(tick, busy ? 700 : 1600)
      }
    }

    makeOrb()
    agentState = base("offline")
    render(true)
    startBridge()
    void tick()
    ctx.log.write("info", "opencode-live: main started")
  },

  setup(ctx) {
    const live = ctx.main(Live)

    ctx.add(TitlebarItem, () => {
      const s = live.state()
      const name = s?.state ?? "offline"
      const labels: Record<string, string> = {
        idle: "Live",
        thinking: "Думаю",
        listening: "Слухаю",
        speaking: "Говорю",
        working: "Працюю",
        read: "Читання",
        shell: "Термінал",
        terminal: "Термінал",
        glob: "Glob",
        grep: "Grep",
        write: "Запис",
        edit: "Редагування",
        error: "Помилка",
        offline: "Live",
      }
      const icon: "waveform" | "outline-audio" =
        name === "listening" || name === "speaking" ? "waveform" : "outline-audio"
      return {
        id: "live",
        label: labels[name] ?? s?.label ?? "Live",
        title: ctx.t("titlebar.live"),
        icon,
        pressed: name === "listening",
        busy: name === "thinking" || name === "working",
        run: () => {
          void live.toggle({ signal: ctx.signal }).catch(() => undefined)
        },
      }
    })

    ctx.add(Command, () => ({
      id: "toggle-orb",
      title: ctx.t("command.toggle"),
      group: "OpenCode Live",
      keywords: "orb voice голос орб live",
      run: () => {
        void live.toggle({ signal: ctx.signal }).catch(() => undefined)
      },
    }))
  },
})

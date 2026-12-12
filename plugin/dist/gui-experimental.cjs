"use strict";Object.defineProperties(exports,{__esModule:{value:!0},[Symbol.toStringTag]:{value:"Module"}});const ee=require("node:child_process"),W=require("node:fs"),te=require("node:path"),O=require("effect"),H=require("electron"),P=require("@opencode/plugin/gui");var $=Object.freeze,ne=Object.defineProperty,ie=(t,s)=>$(ne(t,"raw",{value:$(t.slice())})),q;const C=210,D=232,se=190,N="OpenCode Live",oe="Відповідай 1–2 короткими реченнями, без markdown і списків — тебе озвучують вголос.",j=P.Ipc.define({id:"opencode-live.state",state:O.Schema.Struct({state:O.Schema.String,label:O.Schema.String}),methods:{toggle:{}}}),re={read:{state:"read",label:"Читання"},shell:{state:"shell",label:"Термінал"},terminal:{state:"terminal",label:"Термінал"},glob:{state:"glob",label:"Glob"},grep:{state:"grep",label:"Grep"},write:{state:"write",label:"Запис"},edit:{state:"edit",label:"Редагування"},webfetch:{state:"webfetch",label:"Мережа"},websearch:{state:"websearch",label:"Пошук"},question:{state:"question",label:"Питання"},task:{state:"task",label:"Підзадача"},todowrite:{state:"todowrite",label:"План"},skill:{state:"skill",label:"Скіл"},codesearch:{state:"codesearch",label:"Код"}},le={idle:{state:"idle",label:""},thinking:{state:"thinking",label:"Думаю…"},listening:{state:"listening",label:"Слухаю…"},speaking:{state:"speaking",label:"Говорю…"},working:{state:"working",label:"Працюю…"},error:{state:"error",label:"Помилка"},offline:{state:"offline",label:"Немає звʼязку"},muted:{state:"muted",label:"Без голосу"}};function u(t){return le[t]}function ae(t,s=260){const p=t.replace(/```[\s\S]*?```/g," ").replace(/`[^`]*`/g," ").replace(/!\[[^\]]*\]\([^)]*\)/g," ").replace(/\[([^\]]*)\]\([^)]*\)/g,"$1").replace(/[#>*_~|]+/g," ").replace(/\s+/g," ").trim();if(p.length<=s)return p;const r=p.slice(0,s),w=Math.max(r.lastIndexOf(". "),r.lastIndexOf("! "),r.lastIndexOf("? "));return w>40?r.slice(0,w+1):r+"…"}const ce=String.raw(q||(q=ie([`<!doctype html>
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
<\/script></body></html>`])));let i=null,m=u("offline"),b=u("offline"),g=null,S=null;function E(){return S&&S.until>Date.now()?S.snap:g??b}function z(t){!i||i.isDestroyed()||i.webContents.executeJavaScript(`window.__live && window.__live(${JSON.stringify(t)})`).catch(()=>{})}function d(t=!1){const s=E();!t&&m.state===s.state&&m.label===s.label||(m=s,z(s),U?.changed())}function G(t,s=2200){S={snap:t,until:Date.now()+s},d(),setTimeout(()=>{S=null,d()},s+20)}function J(){if(i&&!i.isDestroyed())return i;const t=H.screen.getPrimaryDisplay().workArea;i=new H.BrowserWindow({width:C,height:D,x:Math.round(t.x+t.width-C-34),y:Math.round(t.y+t.height-D-58),transparent:!0,backgroundColor:"#00000000",frame:!1,resizable:!1,movable:!1,minimizable:!1,maximizable:!1,fullscreenable:!1,skipTaskbar:!0,focusable:!1,hasShadow:!1,alwaysOnTop:!0,webPreferences:{backgroundThrottling:!1}}),i.setAlwaysOnTop(!0,"screen-saver"),i.setIgnoreMouseEvents(!0),i.setVisibleOnAllWorkspaces(!0,{visibleOnFullScreen:!0});const s=ce.replace("__W__",String(C)).replace("__H__",String(D)).replace("__S__",String(se));return i.loadURL("data:text/html;charset=utf-8,"+encodeURIComponent(s)).catch(()=>{}),i.webContents.on("did-finish-load",()=>{z(m),i?.showInactive()}),i.once("ready-to-show",()=>i?.showInactive()),i.on("closed",()=>{i=null}),i}let U;const de=P.Plugin.define({i18n:{en:{"command.toggle":"OpenCode Live: show or hide the orb","titlebar.live":"OpenCode Live"},uk:{"command.toggle":"OpenCode Live: показати або сховати орб","titlebar.live":"OpenCode Live"}},main(t){let s=!1;U=t.provide(j,{state:()=>({state:m.state,label:m.label}),toggle:()=>{s=!s;const e=J();e&&(s?e.hide():e.showInactive())}});const p=t.storage.store("voiceSession",{schema:O.Schema.String,initial:""});let r="",w=null,x,k=!1;t.onCleanup(()=>{k=!0,x&&clearTimeout(x),Y(),i&&!i.isDestroyed()&&i.destroy(),i=null});const y=t.client;let c=null,v="",I=0;function V(e){if(!c||c.killed)return!1;try{return c.stdin.write(JSON.stringify(e)+`
`),!0}catch{return!1}}function Y(){const e=c;e&&(c=null,F(e,{cmd:"quit"}),setTimeout(()=>{try{e.kill()}catch{}},700))}function F(e,n){try{e.stdin.write(JSON.stringify(n)+`
`)}catch{}}function K(e){let n;try{n=JSON.parse(e)}catch{return}switch(n.type){case"ready":I=0,t.log.write("info","opencode-live: bridge ready",{key:n.key});break;case"state":n.state==="listening"?g=u("listening"):n.state==="thinking"?g=u("thinking"):n.state==="idle"&&(g=null),d();break;case"level":if(i&&!i.isDestroyed()){const o=Number(n.value)||0;i.webContents.executeJavaScript(`window.__liveLevel && window.__liveLevel(${o})`).catch(()=>{})}break;case"heard":Q(String(n.text||""));break;case"speech-start":g=u("speaking"),d();break;case"speech-end":g=null,d();break;case"error":G({state:"error",label:String(n.message||"Помилка").slice(0,20)});break}}function Z(){const e=process.env.LOCALAPPDATA;if(e){const o=[`${e}\\Python\\pythoncore-3.15-64\\pythonw.exe`,`${e}\\Programs\\Python\\Python315\\pythonw.exe`,`${e}\\Programs\\Python\\Python314\\pythonw.exe`,`${e}\\Programs\\Python\\Python313\\pythonw.exe`,`${e}\\Programs\\Python\\Python312\\pythonw.exe`].find(l=>W.existsSync(l));if(o)return o}return"pythonw"}function R(){const e=t.options??{},n=typeof e.python=="string"&&e.python?e.python:Z(),o=typeof e.bridge=="string"&&e.bridge?e.bridge:`${process.env.USERPROFILE}\\Documents\\OpenCodeLive\\bridge.py`;if(!W.existsSync(o)){t.log.write("warn","opencode-live: bridge script not found",{script:o});return}try{c=ee.spawn(n,[o],{cwd:te.dirname(o),stdio:["pipe","pipe","pipe"],windowsHide:!0})}catch(l){t.log.write("warn","opencode-live: bridge spawn failed",{error:String(l)});return}c.stdout.setEncoding("utf-8"),c.stdout.on("data",l=>{v+=l;let f=v.indexOf(`
`);for(;f>=0;){const a=v.slice(0,f).trim();v=v.slice(f+1),a&&K(a),f=v.indexOf(`
`)}}),c.stderr.setEncoding("utf-8"),c.stderr.on("data",l=>{t.log.write("debug","opencode-live: bridge stderr",{text:String(l).slice(0,400)})}),c.on("error",l=>{t.log.write("warn","opencode-live: bridge error",{error:String(l)}),c=null,g&&(g=null,d())}),c.on("exit",l=>{c=null,g&&(g=null,d()),t.log.write("info","opencode-live: bridge exited",{code:l}),!k&&I<10&&(I+=1,setTimeout(()=>{!k&&!c&&R()},1500))}),t.log.write("info","opencode-live: bridge spawned",{python:n,script:o})}async function Q(e){if(e)try{r||(r=await B()),b=u("thinking"),g=null,d(),await y.session.prompt({sessionID:r,text:`${e}

(${oe})`})}catch(n){t.log.write("warn","opencode-live: prompt failed",{error:String(n)}),G({state:"error",label:"Не надіслалось"})}}async function B(){const e=p.value;if(e)try{return await y.session.get({sessionID:e}),e}catch{}let n;try{const a=await y.session.active();n=Object.keys(a)[0]}catch{}let o;n&&(o=await y.session.get({sessionID:n}).catch(()=>{}));const l=o?.location?.directory;if(l){const h=(await y.session.list({limit:50,directory:l})).data.find(_=>_.title===N&&_.location.directory===l);if(h)return p.set(h.id),h.id}const f=await y.session.create({title:N,agent:o?.agent,model:o?.model,location:l?{directory:l}:void 0});return p.set(f.id),f.id}function X(e){if(!e.length)return;const n=e[0],o=e.find(a=>a.type==="assistant"&&a.time&&a.time.completed);if(o&&o.id!==w){const a=w===null;w=o.id;const h=o.content||[],_=h.some(T=>T.type==="tool");if(!a&&!_){const T=h.filter(M=>M.type==="text").map(M=>M.text).join(`
`),L=ae(T);L&&(t.log.write("info","opencode-live: speech",{text:L.slice(0,160)}),V({cmd:"speak",text:L})||t.log.write("info","opencode-live: no bridge for speech"))}}if(n.type==="idle")return b=u("idle"),d();if(n.type==="user")return b=u("thinking"),d();if(n.type!=="assistant")return;const l=n.content||[];let f;for(const a of l){if(a.type!=="tool")continue;const h=a.state?.status;(h==="running"||h==="streaming"||h==="pending")&&(f=a.name||"tool")}if(f){const a=re[f];return b=a||{state:"working",label:f.length>16?f.slice(0,16)+"…":f},d()}if(!n.time?.completed)return b=u("thinking"),d();b=u("idle"),d()}async function A(){if(!k){try{r||(r=await B());const e=await y.message.list({sessionID:r,limit:3,order:"desc"});X(e.data)}catch(e){t.log.write("debug","opencode-live: poll failed",{error:String(e)}),b.state!=="offline"&&(b=u("offline"),d())}if(!k){const e=E().state!=="idle"&&E().state!=="offline";x=setTimeout(A,e?700:1600)}}}J(),b=u("offline"),d(!0),R(),A(),t.log.write("info","opencode-live: main started")},setup(t){const s=t.main(j);t.add(P.TitlebarItem,()=>{const p=s.state(),r=p?.state??"offline",w={idle:"Live",thinking:"Думаю",listening:"Слухаю",speaking:"Говорю",working:"Працюю",read:"Читання",shell:"Термінал",terminal:"Термінал",glob:"Glob",grep:"Grep",write:"Запис",edit:"Редагування",error:"Помилка",offline:"Live"},x=r==="listening"||r==="speaking"?"waveform":"outline-audio";return{id:"live",label:w[r]??p?.label??"Live",title:t.t("titlebar.live"),icon:x,pressed:r==="listening",busy:r==="thinking"||r==="working",run:()=>{s.toggle({signal:t.signal}).catch(()=>{})}}}),t.add(P.Command,()=>({id:"toggle-orb",title:t.t("command.toggle"),group:"OpenCode Live",keywords:"orb voice голос орб live",run:()=>{s.toggle({signal:t.signal}).catch(()=>{})}}))}});exports.default=de;

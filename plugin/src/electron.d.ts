// Minimal Electron surface used by the plugin's main process. The desktop app
// provides the real module at runtime; this only keeps `tsc` honest.
declare module "electron" {
  export interface WebContents {
    send(channel: string, ...args: unknown[]): void
    executeJavaScript(code: string): Promise<unknown>
    on(event: string, listener: (...args: any[]) => void): void
  }

  export interface BrowserWindow {
    readonly webContents: WebContents
    isDestroyed(): boolean
    loadURL(url: string): Promise<void>
    showInactive(): void
    hide(): void
    destroy(): void
    setAlwaysOnTop(flag: boolean, level?: string): void
    setIgnoreMouseEvents(ignore: boolean): void
    setVisibleOnAllWorkspaces(
      visible: boolean,
      options?: { visibleOnFullScreen?: boolean },
    ): void
    once(event: "ready-to-show" | "closed", listener: () => void): void
    on(event: "closed", listener: () => void): void
  }

  export interface BrowserWindowOptions {
    width?: number
    height?: number
    x?: number
    y?: number
    transparent?: boolean
    backgroundColor?: string
    frame?: boolean
    resizable?: boolean
    movable?: boolean
    minimizable?: boolean
    maximizable?: boolean
    fullscreenable?: boolean
    skipTaskbar?: boolean
    focusable?: boolean
    hasShadow?: boolean
    alwaysOnTop?: boolean
    webPreferences?: Record<string, unknown>
  }

  export const BrowserWindow: {
    new (options?: BrowserWindowOptions): BrowserWindow
  }

  export const screen: {
    getPrimaryDisplay(): {
      workArea: { x: number; y: number; width: number; height: number }
    }
  }
}

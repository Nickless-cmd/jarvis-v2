import { nativeImage, type Tray } from 'electron'
import path from 'node:path'

export type ActivityCounts = { runs: number; autonomous: number; agents: number; uncertain: boolean }
const TRAY_ROT_FRAMES = 40

// Menulinje-/tray-ikon-størrelse pr. platform. Kilde-PNG er 44×44 (HiDPI). macOS-
// menulinjen vil have ~18pt (ellers fylder ikonet alt for meget — Bjørn 2026-06-21);
// Linux-tray ~22px; Windows skalerer selv 44px fint. Uden resize på darwin brugte
// macOS de rå 44pt → kæmpe ikon.
function _traySize(): { width: number; height: number } | null {
  if (process.platform === 'darwin') return { width: 18, height: 18 }
  if (process.platform === 'linux') return { width: 22, height: 22 }
  return null
}

export function trayAsset(name: 'idle' | 'bright' | 'attention') {
  const img = nativeImage.createFromPath(path.join(__dirname, '..', 'assets', `tray-${name}.png`))
  const sz = _traySize()
  return sz ? img.resize(sz) : img
}

function trayRotAsset(frame: number) {
  const n = String(frame % TRAY_ROT_FRAMES).padStart(2, '0')
  const img = nativeImage.createFromPath(path.join(__dirname, '..', 'assets', `tray-rot-${n}.png`))
  const sz = _traySize()
  return sz ? img.resize(sz) : img
}

export function trayPresentation(data: ActivityCounts | null, attention: boolean) {
  const parts: string[] = []
  const count = (n: number, singular: string, plural: string) => {
    if (Number.isSafeInteger(n) && n > 0) parts.push(String(n) + ' ' + (n === 1 ? singular : plural))
  }
  if (data) {
    count(data.runs, 'samtale', 'samtaler')
    count(data.autonomous, 'autonom tur', 'autonome ture')
    count(data.agents, 'agent', 'agenter')
  }
  const spinning = parts.length > 0 && !attention
  if (data?.uncertain) parts.push('status uafklaret')
  const title = attention ? 'J.A.R.V.I.S. vil dig noget' : 'J.A.R.V.I.S.'
  return { spinning, tooltip: [title, ...parts].join(' · ') }
}

/** Counts are strictly presentational. No run id or cancel capability crosses this channel. */
export class TrayActivity {
  private timer: ReturnType<typeof setInterval> | null = null
  private frame = 0
  private counts: ActivityCounts | null = null
  private attention = false
  private frames = new Map<number, ReturnType<typeof trayRotAsset>>()

  constructor(private readonly current: () => Tray | null) {}

  setActivity(counts: ActivityCounts | null) {
    this.counts = counts
    this.refresh()
  }

  setAttention(on: boolean) {
    this.attention = on
    this.refresh()
  }

  reset() {
    this.attention = false
    this.setActivity(null)
  }

  private paintFrame() {
    const tray = this.current()
    if (!tray) return
    const image = this.frames.get(this.frame) ?? trayRotAsset(this.frame)
    this.frames.set(this.frame, image)
    tray.setImage(image)
  }

  refresh() {
    const tray = this.current()
    const { spinning, tooltip } = trayPresentation(this.counts, this.attention)
    if (tray && spinning) {
      // One 1.6 s cycle, in step with the existing Puls animation.
      if (!this.timer) this.timer = setInterval(() => {
        this.frame = (this.frame + 1) % TRAY_ROT_FRAMES
        this.paintFrame()
      }, 40)
      this.paintFrame()
    } else {
      if (this.timer) clearInterval(this.timer)
      this.timer = null
      this.frame = 0
      tray?.setImage(trayAsset(this.attention ? 'attention' : 'idle'))
    }
    tray?.setToolTip(tooltip)
  }
}

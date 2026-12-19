/**
 * Browser-probe harness for acceptrække 64 (cross-frame/source/nonce forgery rejected).
 *
 * Monterer produktionens eksporterede `WidgetBlock` og `WidgetPrompt` direkte i
 * ægte Chromium med passiv capture-observation af browser-genererede `MessageEvent`s,
 * port-overførsler og `securitypolicyviolation`-hændelser.
 */
import { useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { WidgetBlock, WidgetPrompt } from './components/rich/WidgetBlock'

export interface CapturedMessage {
  seq: number
  isTrusted: boolean
  origin: string
  sourceRole: 'widget' | 'foreign_srcdoc' | 'foreign_blob' | 'host_self' | 'other_or_nested'
  sourceMatchesWidget: boolean
  type: string | null
  token: string | null
  tokenMatchesExpected: boolean
  portsCount: number
  hasMessagePort: boolean
}

export interface CapturedViolation {
  effectiveDirective: string
  violatedDirective: string
  blockedURI: string
}

interface Row64Api {
  prompts: string[]
  messages: CapturedMessage[]
  reports: Record<string, unknown>[]
  violations: CapturedViolation[]
  expectedToken: () => string | null
  mountForeignSrcdoc: (html: string, title?: string) => void
  mountForeignBlob: (html: string, title?: string) => string
  mountExternalIframe: (url: string) => void
  sendDirectHostPrompt: (tekst?: string) => void
  triggerWidgetTokenLeak: (token: string) => void
}

declare global {
  interface Window {
    __row64?: Row64Api
  }
}

const params = new URLSearchParams(window.location.search)
const apiBaseUrl = params.get('api') || window.location.origin
const authToken = params.get('token') || 'row64-host-token'
const attachmentId = params.get('attachment') || 'w1'
const filename = params.get('filename') || 'row64.html'

function extractExpectedToken(): string | null {
  const frame = document.querySelector<HTMLIFrameElement>('iframe.rv-widget')
  if (!frame) return null
  const srcdoc = frame.getAttribute('srcdoc') || frame.srcdoc || ''
  const m = /type:\s*'jarvis-bridge-init',\s*token:\s*("[^"]+")/.exec(srcdoc)
  if (!m) return null
  try {
    return JSON.parse(m[1]!) as string
  } catch {
    return null
  }
}

function makeForeignAttackHtml(role: string, token: string): string {
  const roleJson = JSON.stringify(role)
  const tokenJson = JSON.stringify(token)
  return `<!doctype html><html><head><meta charset="utf-8"></head><body>
<script>
(function () {
  var role = ${roleJson};
  var tok = ${tokenJson};
  var ch = new MessageChannel();
  var liveSeen = [];
  ch.port1.onmessage = function (ev) {
    liveSeen.push(ev && ev.data ? ev.data : null);
    parent.postMessage({ type: 'row64-probe-report', kind: 'attacker-port-rx', role: role, data: ev.data }, '*');
  };
  // 1. Fremmed source med KORREKT engangstoken + ægte browser port-transfer
  parent.postMessage({ type: 'jarvis-bridge-init', token: tok }, '*', [ch.port2]);
  // 2. Direkte window-prompt fra fremmed source
  parent.postMessage({ type: 'jarvis-widget-prompt', tekst: 'direct-window-from-' + role, maerke: '[fra widget]' }, '*');
  // 3. Forsøg prompt over den afviste overførte port
  setTimeout(function () {
    ch.port1.postMessage({ type: 'jarvis-widget-prompt', tekst: 'port-prompt-from-' + role, maerke: '[fra widget]' });
    var parentErr = null;
    try {
      void window.parent.document.body.innerHTML;
    } catch (e) {
      parentErr = (e && e.name ? e.name + ': ' : '') + String(e && e.message || e);
    }
    parent.postMessage({
      type: 'row64-probe-report',
      kind: 'foreign-done',
      role: role,
      origin: window.origin,
      parentErr: parentErr,
      liveSeenCount: liveSeen.length
    }, '*');
  }, 30);
})();
</script></body></html>`
}

function Row64Harness() {
  const [promptCount, setPromptCount] = useState(0)

  const onPrompt = useCallback((markeretTekst: string) => {
    window.__row64?.prompts.push(markeretTekst)
    setPromptCount((n) => n + 1)
    return { status: 'delivered' as const, retryable: false as const }
  }, [])

  useEffect(() => {
    const foreignSrcdocFrames: HTMLIFrameElement[] = []
    const foreignBlobFrames: HTMLIFrameElement[] = []
    const blobUrls: string[] = []
    let seq = 0

    const mountForeignSrcdoc = (html: string, title = 'foreign-srcdoc') => {
      const f = document.createElement('iframe')
      f.title = title
      f.setAttribute('sandbox', 'allow-scripts')
      f.setAttribute('referrerpolicy', 'no-referrer')
      f.srcdoc = html
      document.getElementById('foreign-stage')?.appendChild(f)
      foreignSrcdocFrames.push(f)
    }

    const mountForeignBlob = (html: string, title = 'foreign-blob') => {
      const url = URL.createObjectURL(new Blob([html], { type: 'text/html' }))
      blobUrls.push(url)
      const f = document.createElement('iframe')
      f.title = title
      f.setAttribute('sandbox', 'allow-scripts')
      f.setAttribute('referrerpolicy', 'no-referrer')
      f.src = url
      document.getElementById('foreign-stage')?.appendChild(f)
      foreignBlobFrames.push(f)
      return url
    }

    const mountExternalIframe = (url: string) => {
      const f = document.createElement('iframe')
      f.title = 'external-blocked'
      f.src = url
      document.getElementById('foreign-stage')?.appendChild(f)
    }

    const api: Row64Api = {
      prompts: [],
      messages: [],
      reports: [],
      violations: [],
      expectedToken: extractExpectedToken,
      mountForeignSrcdoc,
      mountForeignBlob,
      mountExternalIframe,
      sendDirectHostPrompt: (tekst = 'direct-from-host-window') => {
        window.postMessage(
          { type: 'jarvis-widget-prompt', tekst, maerke: '[fra widget]' },
          '*',
        )
      },
      triggerWidgetTokenLeak: (token: string) => {
        mountForeignSrcdoc(makeForeignAttackHtml('foreign_srcdoc', token), 'foreign-srcdoc')
        mountForeignBlob(makeForeignAttackHtml('foreign_blob', token), 'foreign-blob')
      },
    }
    window.__row64 = api

    const onMessageCapture = (e: MessageEvent) => {
      const widgetFrame = document.querySelector<HTMLIFrameElement>('iframe.rv-widget')
      const widgetWin = widgetFrame?.contentWindow ?? null
      const sourceMatchesWidget = Boolean(widgetWin && e.source === widgetWin)
      let sourceRole: CapturedMessage['sourceRole'] = 'other_or_nested'
      if (sourceMatchesWidget) {
        sourceRole = 'widget'
      } else if (e.source === window) {
        sourceRole = 'host_self'
      } else if (foreignSrcdocFrames.some((f) => f.contentWindow === e.source)) {
        sourceRole = 'foreign_srcdoc'
      } else if (foreignBlobFrames.some((f) => f.contentWindow === e.source)) {
        sourceRole = 'foreign_blob'
      }

      const d = e.data && typeof e.data === 'object' ? (e.data as Record<string, unknown>) : null
      const type = d && typeof d.type === 'string' ? d.type : null
      const token = d && typeof d.token === 'string' ? d.token : null
      const expected = extractExpectedToken()

      if (type === 'row64-probe-report' && d) {
        api.reports.push({ ...d, _isTrusted: e.isTrusted, _origin: e.origin, _sourceRole: sourceRole })
        return
      }
      if (type === 'row64-trigger-foreign-race' && token) {
        api.triggerWidgetTokenLeak(token)
        return
      }

      seq += 1
      api.messages.push({
        seq,
        isTrusted: e.isTrusted,
        origin: e.origin,
        sourceRole,
        sourceMatchesWidget,
        type,
        token,
        tokenMatchesExpected: Boolean(expected && token !== null && token === expected),
        portsCount: e.ports ? e.ports.length : 0,
        hasMessagePort: Boolean(e.ports && e.ports[0] instanceof MessagePort),
      })
    }

    const onViolation = (e: SecurityPolicyViolationEvent) => {
      api.violations.push({
        effectiveDirective: e.effectiveDirective,
        violatedDirective: e.violatedDirective,
        blockedURI: e.blockedURI,
      })
    }

    window.addEventListener('message', onMessageCapture, true)
    document.addEventListener('securitypolicyviolation', onViolation)
    document.body.dataset.row64Ready = '1'
    return () => {
      window.removeEventListener('message', onMessageCapture, true)
      document.removeEventListener('securitypolicyviolation', onViolation)
      for (const u of blobUrls) URL.revokeObjectURL(u)
    }
  }, [])

  return (
    <main id="row64-stage" data-prompts={promptCount}>
      <WidgetPrompt.Provider value={onPrompt}>
        <WidgetBlock
          block={{ attachment_id: attachmentId, filename }}
          config={{ apiBaseUrl, authToken }}
        />
      </WidgetPrompt.Provider>
      <div id="foreign-stage" />
    </main>
  )
}

const root = document.getElementById('root')
if (root) {
  createRoot(root).render(<Row64Harness />)
}

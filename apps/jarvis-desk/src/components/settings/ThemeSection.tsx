import { useState } from 'react'
import { Check } from 'lucide-react'
import {
  ACCENTS, applyTheme, loadAccent, loadTheme, saveAccent, saveTheme,
  type AccentName, type Theme,
} from '../../lib/themeStore'
import { useFigurVist } from '../../lib/figurVist'
import { useFigurSkin, SKIN_VALG } from '../../lib/figurSkin'
import { useChatFlow } from '../../hooks/useChatFlow'

const OPTIONS: { key: Theme; label: string }[] = [
  { key: 'dark', label: 'Mørkt' },
  { key: 'light', label: 'Lyst' },
  { key: 'auto', label: 'Automatisk' },
]

/** Tema-sektion (§4.11). Ren klient — persisteres i localStorage og anvendes
 *  via data-theme på document-root. */
export function ThemeSection() {
  const [theme, setTheme] = useState<Theme>(loadTheme())
  const [accent, setAccent] = useState<AccentName>(loadAccent())
  const pick = (t: Theme) => { setTheme(t); saveTheme(t); applyTheme(t, accent) }
  const pickAccent = (next: AccentName) => {
    setAccent(next)
    saveAccent(next)
    applyTheme(theme, next)
  }
  const [figur, saetFigur] = useFigurVist()
  // Skinnet bor samme sted som til/fra (figur.json i main-processen), så
  // indstillingerne og figur-vinduet altid ser det samme.
  const [skin, saetSkin] = useFigurSkin()
  const chatFlow = useChatFlow()


  return (
    <div className="settings-section theme-section">
      <h3>Tema</h3>
      <div className="theme-options">
        {OPTIONS.map((o) => (
          <button
            key={o.key}
            type="button"
            className={theme === o.key ? 'theme-btn active' : 'theme-btn'}
            onClick={() => pick(o.key)}
          >{o.label}</button>
        ))}
      </div>
      <h4>Farve</h4>
      <div className="accent-options" role="group" aria-label="Accentfarve">
        {ACCENTS.map((option) => (
          <button
            key={option.name}
            type="button"
            className={accent === option.name ? 'accent-btn active' : 'accent-btn'}
            aria-label={option.label}
            aria-pressed={accent === option.name}
            onClick={() => pickAccent(option.name)}
          >
            <span className="accent-swatch" style={{ backgroundColor: option.color }}>
              {accent === option.name ? <Check size={16} strokeWidth={3} /> : null}
            </span>
            <span>{option.label}</span>
          </button>
        ))}
      </div>
      {/* Jarvis-figuren (electron/figur.ts). Kun i desk — i en browser-fane
          findes der intet skrivebord at stå på. */}
      {figur !== null ? (
        <label className="figur-indstilling">
          <input type="checkbox" checked={figur} onChange={(e) => saetFigur(e.target.checked)} />
          <span>
            <strong>Jarvis-figuren på skrivebordet</strong>
            <span className="account-google-hint">Viser hvad han laver, også når vinduet er lukket. Klik for at hoppe, træk for at flytte.</span>
          </span>
        </label>
      ) : null}
      {/* Udseendet (20/9-2026). Vælgeren står også mens figuren er slukket,
          så man kan bestemme sig før man tænker på at tænde den. Skiftet slår
          straks igennem uden genstart: main-processen gemmer valget og sender
          det videre til figur-vinduet, som er en anden renderer. */}
      {skin !== null ? (
        <div className="figur-skin">
          <span className="figur-skin-label">Figurens udseende</span>
          <div className="theme-options">
            {SKIN_VALG.map((s) => (
              <button
                key={s.key}
                type="button"
                className={skin === s.key ? 'theme-btn active' : 'theme-btn'}
                onClick={() => saetSkin(s.key)}
              >{s.label}</button>
            ))}
          </div>
        </div>
      ) : null}
      <fieldset className="settings-mode-group chat-flow-settings">
        <legend><h4>Forslag og reaktioner</h4></legend>
        <label>
          <input type="checkbox" checked={!!chatFlow.state.followups_enabled}
            onChange={(event) => void chatFlow.setFollowupsEnabled(event.target.checked)} />
          Forslag til næste besked under Jarvis’ svar
        </label>
        <label className="figur-indstilling">
          <input type="checkbox" checked={chatFlow.state.message_reactions_enabled}
            onChange={(event) => void chatFlow.setMessageReactionsEnabled(event.target.checked)} />
          <span><strong>Vis emoji-reaktioner</strong><span className="account-google-hint">Vis eller skjul reaktionsmærker og emoji-vælgeren ved beskeder.</span></span>
        </label>
        <label className="figur-indstilling">
          <input type="checkbox" checked={chatFlow.state.reaction_learning_enabled}
            onChange={(event) => void chatFlow.setReactionLearningEnabled(event.target.checked)} />
          <span><strong>Brug mine reaktioner som feedback</strong><span className="account-google-hint">Separat tilvalg. Slået fra som standard; reaktioner indgår ikke i læring, før du slår det til.</span></span>
        </label>
      </fieldset>
    </div>
  )
}

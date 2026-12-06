import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  Blocks,
  Brain,
  Info,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  X,
  type LucideIcon,
} from 'lucide-react'
import type { ApiConfig } from '../../lib/api'
import {
  SETTINGS_CATEGORIES,
  type SettingsCategory,
} from '../../lib/settingsModal'
import { useSettings } from '../../hooks/useSettings'
import { CategoryPage, CategorySection } from '../cowork/CategoryPage'
import { ThemeSection } from './ThemeSection'
import { SprogSection } from './SprogSection'
import { SvarstilSection } from './SvarstilSection'
import { NotificationsSection } from './NotificationsSection'
import { LocationSection } from './LocationSection'
import { AccountSection } from './AccountSection'
import { KvoteSection } from './KvoteSection'
import { TotpSetup } from './TotpSetup'
import { DataPrivacyPanel } from '../DataPrivacyPanel'
import { PermissionsSection } from './PermissionsSection'
import { MemorySection } from './MemorySection'
import { PresenceSection } from './PresenceSection'
import { JarvisSection } from './JarvisSection'
import { MarketplacePane } from '../cowork/MarketplacePane'
import { McpSection } from './McpSection'
import { AppsSection } from './AppsSection'
import { PluginsPanel } from './PluginsPanel'
import { RuntimeSwitchesSection } from './RuntimeSwitchesSection'
import { HooksSection } from './HooksSection'
import { ConnectionSection } from './ConnectionSection'
import { AboutPanel } from '../AboutPanel'
import { KeyboardHelpPanel } from '../KeyboardHelpPanel'
import { INTRO_EVENT, IntroductionButton } from '../help/DeskIntroduction'
import '../../styles/settings-modal.css'

const CATEGORY_ICONS: Record<string, LucideIcon> = {
  Settings,
  ShieldCheck,
  Brain,
  Blocks,
  SlidersHorizontal,
  Info,
}

/**
 * Selvstændig Indstillinger-modal oven på den aktuelle Desk-flade.
 *
 * Samler alle brugerindstillinger, konfigurationsmuligheder, forbindelser samt
 * Om & hjælp på ét sted uden at navigere væk fra Chat, Code eller Arbejde.
 * Genbruger eksisterende settings-sektioner og `CategoryPage`/`CategorySection`
 * så styling, fejlhåndtering og backend-kontrakter bevares 1:1.
 */
export function SettingsModal({
  initialCategory = 'general',
  focusSection,
  role = 'guest',
  config,
  onClose,
}: {
  initialCategory?: SettingsCategory
  focusSection?: string
  role?: 'owner' | 'partner' | 'member' | 'guest'
  config?: ApiConfig
  onClose: () => void
}) {
  const isOwner = role === 'owner'
  const { settings, auth } = useSettings()
  const visibleCategories = SETTINGS_CATEGORIES.filter((c) => isOwner || !c.ownerOnly)
  const safeInitial: SettingsCategory = visibleCategories.some((c) => c.id === initialCategory)
    ? initialCategory
    : 'general'

  const [category, setCategory] = useState<SettingsCategory>(safeInitial)
  const [activeFocus, setActiveFocus] = useState<string | undefined>(focusSection)
  const dialogRef = useRef<HTMLDialogElement>(null)
  const bodyRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const allowed = SETTINGS_CATEGORIES.some(
      (c) => (isOwner || !c.ownerOnly) && c.id === initialCategory,
    )
    setCategory(allowed ? initialCategory : 'general')
    setActiveFocus(focusSection)
  }, [initialCategory, focusSection, isOwner])

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    const dialog = dialogRef.current
    if (dialog?.showModal) dialog.showModal()
    else dialog?.setAttribute('open', '')
    return () => {
      dialog?.close?.()
      previous?.focus()
    }
  }, [])

  // Åbner brugeren introduktionen inde fra modalen, lukkes modalen så der ikke
  // ligger to `<dialog>`-lag oven på hinanden.
  useEffect(() => {
    const closeOnIntro = () => onClose()
    window.addEventListener(INTRO_EVENT, closeOnIntro)
    return () => window.removeEventListener(INTRO_EVENT, closeOnIntro)
  }, [onClose])

  const selectCategory = (next: SettingsCategory) => {
    setCategory(next)
    setActiveFocus(undefined)
    if (bodyRef.current) bodyRef.current.scrollTop = 0
  }

  const renderCategory = (): ReactNode => {
    switch (category) {
      case 'general':
        return (
          <CategoryPage
            title="Generelt"
            description="Tilpas hvordan Desk ser ud, svarer og giver dig besked."
            focusSection={activeFocus}
          >
            <CategorySection id="appearance" title="Udseende">
              <ThemeSection />
            </CategorySection>
            <CategorySection id="sprog" title="Sprog og svarstil">
              <SprogSection config={config} />
              <SvarstilSection config={config} />
            </CategorySection>
            <CategorySection id="notifications" title="Notifikationer">
              <NotificationsSection config={config} />
            </CategorySection>
            <CategorySection
              id="location"
              title="Lokation"
              description="Vælg om Jarvis må kende din omtrentlige eller præcise placering."
            >
              <LocationSection />
            </CategorySection>
          </CategoryPage>
        )

      case 'account':
        return (
          <CategoryPage
            title="Konto og sikkerhed"
            description="Din profil, adgang, enheder og grænser for kontoen."
            focusSection={activeFocus}
          >
            <CategorySection id="konto" title="Profil og enheder">
              <AccountSection config={config} />
            </CategorySection>
            <CategorySection title="Kvote">
              <KvoteSection config={config} />
            </CategorySection>
            <CategorySection title="Ekstra bekræftelse">
              <TotpSetup config={config} ejer={isOwner} />
            </CategorySection>
            <CategorySection id="privacy" title="Privatliv og tilladelser">
              <DataPrivacyPanel config={config} />
              <PermissionsSection config={config} />
            </CategorySection>
          </CategoryPage>
        )

      case 'jarvis':
        return (
          <CategoryPage
            title="Jarvis og hukommelse"
            description="Styr hvad Jarvis husker, og hvordan han er til stede."
            focusSection={activeFocus}
          >
            <CategorySection id="memory" title="Hukommelse">
              <MemorySection config={config} />
            </CategorySection>
            {isOwner && (
              <>
                <CategorySection id="presence" title="Tilstedeværelse">
                  <PresenceSection />
                </CategorySection>
                <CategorySection id="jarvis" title="Jarvis">
                  <JarvisSection config={config} />
                </CategorySection>
              </>
            )}
          </CategoryPage>
        )

      case 'integrations':
        return (
          <CategoryPage
            title="Værktøjer og forbindelser"
            description="Find nye værktøjer og administrer de apps, MCP-servere og plugins Jarvis kan bruge."
            focusSection={activeFocus}
          >
            <CategorySection id="marketplace" title="Find værktøjer">
              <MarketplacePane config={config} />
            </CategorySection>
            <CategorySection id="connections" title="Apps, MCP og plugins">
              {isOwner && <McpSection config={config} />}
              <AppsSection config={config} />
              {isOwner && <PluginsPanel config={config} />}
            </CategorySection>
          </CategoryPage>
        )

      case 'runtime':
        return isOwner ? (
          <CategoryPage
            title="Runtime og hooks"
            description="Globale kontakter og shell-hook-regler for Jarvis' udførelsesmiljø."
            focusSection={activeFocus}
          >
            <CategorySection id="runtimeSwitches" title="Globale runtime-kontakter">
              <RuntimeSwitchesSection config={config} />
            </CategorySection>
            <CategorySection id="toolHooks" title="Tool-hooks">
              <HooksSection config={config} mode="config" />
            </CategorySection>
          </CategoryPage>
        ) : null

      case 'about':
        return (
          <CategoryPage
            title="Forbindelse og om"
            description="Forbindelse, standardmodel, version og tastaturgenveje."
            focusSection={activeFocus}
          >
            <CategorySection id="connection" title="Forbindelse">
              <ConnectionSection />
            </CategorySection>
            <CategorySection title="Kom godt i gang">
              <p className="settings-hint">En kort guide til Chat, Code og Arbejde.</p>
              <IntroductionButton />
            </CategorySection>
            <CategorySection title="Om Desk">
              <AboutPanel
                apiBaseUrl={settings?.apiBaseUrl}
                role={auth?.role}
                model={settings?.defaultModel}
              />
            </CategorySection>
            <CategorySection title="Tastaturgenveje">
              <KeyboardHelpPanel />
            </CategorySection>
          </CategoryPage>
        )
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="settings-modal"
      aria-label="Indstillinger"
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onKeyDown={(event) => {
        // Stop Escape fra at boble til GlobalShortcuts (som ellers stopper en
        // igangværende stream mens brugeren blot lukker Indstillinger).
        if (event.key === 'Escape') {
          event.stopPropagation()
        }
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div className="settings-modal-shell">
        <button
          type="button"
          className="settings-modal-close"
          aria-label="Luk indstillinger"
          onClick={onClose}
        >
          <X size={16} />
        </button>

        <nav className="settings-modal-nav" aria-label="Indstillingskategorier">
          <div className="settings-modal-nav-head">
            <h2 className="settings-modal-nav-title">Indstillinger</h2>
          </div>
          <div className="settings-modal-nav-list">
            {visibleCategories.map((item) => {
              const Icon = CATEGORY_ICONS[item.icon] ?? Settings
              const active = category === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`settings-modal-nav-item${active ? ' active' : ''}`}
                  aria-current={active ? 'page' : undefined}
                  onClick={() => selectCategory(item.id)}
                >
                  <Icon size={15} aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              )
            })}
          </div>
        </nav>

        <div className="settings-modal-main">
          <div ref={bodyRef} className="settings-modal-body">
            {renderCategory()}
          </div>
        </div>
      </div>
    </dialog>
  )
}

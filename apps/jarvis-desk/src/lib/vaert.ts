/**
 * Klientens eget maskinnavn (5/12-2026).
 *
 * Miljø-panelets øverste linje skal svare på «hvor sidder jeg?» — altså den
 * maskine BRUGEREN er ved. Det kan `git.host` ikke: `/chat/git-panel` sætter
 * den til `socket.gethostname()` i API-containeren (hedder «Jarvis») eller til
 * bro-værten når kommandoen kører på Bjørns maskine. Begge er serverens
 * sandhed, ikke klientens.
 *
 * Kun Electron kan læse værtsnavnet. En browser kan det ikke, og en PWA der
 * skrev serverens navn ville lyve om hvilken maskine man sidder ved. Derfor
 * falder den tilbage til en fast etiket — valgt af Bjørn 5/12-2026:
 * «Denne enhed», og «Remote session» når der vises en session der er delt til
 * klienten. Sidstnævnte tages i brug når remote control-knappen bygges.
 *
 * Brugeren kan overskrive navnet i miljø-menuen (5/12-2026). Det navn er en
 * KLIENT-indstilling og hører derfor i browserens eget lager — ikke på
 * serveren, hvor det ville blive delt mellem alle enheder og gøre «Denne
 * enhed» forkert på den næste maskine.
 */

export const PWA_ETIKET = 'Denne enhed'
export const PWA_REMOTE_ETIKET = 'Remote session'

const NAVN_NOEGLE = 'jarvis-desk:enhedsnavn'

type VaertBro = { vaert?: { hostname?: () => Promise<string> } }

function bro(): VaertBro | undefined {
  return (window as unknown as { jarvisDesk?: VaertBro }).jarvisDesk
}

/** Er vi i den installerede Desk (og ikke en browser/PWA)? */
export function erDesk(): boolean {
  return Boolean(bro()?.vaert?.hostname)
}

/** Det navn brugeren selv har sat i miljø-menuen. Tom streng = intet valgt. */
export function laesEnhedsnavn(): string {
  try {
    return String(localStorage.getItem(NAVN_NOEGLE) || '').trim()
  } catch {
    return ''
  }
}

/** Gem brugerens eget navn. Tom streng sletter det, så maskinnavnet bruges. */
export function gemEnhedsnavn(navn: string): void {
  const rent = String(navn || '').trim()
  try {
    if (rent) localStorage.setItem(NAVN_NOEGLE, rent)
    else localStorage.removeItem(NAVN_NOEGLE)
  } catch { /* private mode e.l. — navnet er kosmetisk, ikke kritisk */ }
}

/**
 * Klientens værtsnavn, eller tom streng når klienten ikke kan svare.
 * Kaldes med `fallback` for at få den etiket fladen skal vise i stedet.
 *
 * Rækkefølgen er: brugerens eget navn → Electron-værtsnavnet → fallback.
 */
export async function hentKlientVaert(fallback: string = PWA_ETIKET): Promise<string> {
  const eget = laesEnhedsnavn()
  if (eget) return eget
  const b = bro()?.vaert
  if (!b?.hostname) return fallback
  try {
    const navn = await b.hostname()
    const rent = String(navn ?? '').trim()
    return rent || fallback
  } catch {
    return fallback
  }
}

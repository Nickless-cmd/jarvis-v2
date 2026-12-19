/**
 * Lokal validering af `form`-`input`-felter (arkitektur-gab 3, 19/12/2026).
 *
 * Formen validerede intet: `slider`, `select` og `toggle` har låste værdier,
 * men et fritekstfelt kan skrives forkert, og fejlen ville først vise sig når
 * fladen gemmes eller læses et andet sted. Reglerne håndhæves her i klienten —
 * samme kontrakt i desk og mobil — og guarden afviser de regler den ikke selv
 * kan efterprøve.
 *
 * Returnerer en dansk fejltekst eller '' når værdien er gyldig. Tømte felter
 * uden `required` er gyldige uanset de andre regler: et frivilligt felt der er
 * tomt skal ikke se forkert ud.
 */

export interface FeltRegler {
  required: boolean
  numeric: boolean
  email: boolean
  pattern: string
  minLength: number
  maxLength: number
}

export function validerFelt(vaerdi: string, regler: FeltRegler): string {
  const v = vaerdi.trim()
  if (!v) return regler.required ? 'Feltet er påkrævet' : ''
  if (regler.minLength > 0 && v.length < regler.minLength) return `Mindst ${regler.minLength} tegn`
  if (regler.maxLength > 0 && v.length > regler.maxLength) return `Højst ${regler.maxLength} tegn`
  if (regler.numeric && !/^-?\d+([.,]\d+)?$/.test(v)) return 'Skal være et tal'
  if (regler.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v)) return 'Skal være en e-mailadresse'
  if (regler.pattern) {
    try {
      if (!new RegExp(regler.pattern).test(v)) return 'Matcher ikke mønsteret'
    } catch {
      // Guarden afviser ugyldige mønstre; en håndskrevet flade kan stadig
      // have et. Et mønster der ikke kan kompileres afgør intet.
    }
  }
  return ''
}

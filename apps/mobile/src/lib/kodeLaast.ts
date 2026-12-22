/**
 * Er code mode lukket for det der står på skærmen? (22/12-2026)
 *
 * Enheds-reglen (19/9) lukker code mode for en telefon der ikke er parret. Siden 5/12 styrer ejeren i desk
 * synlighed pr. SESSION (Remote Control), og serveren åbner code mode i netop en delt session for en
 * klient uden registreret enhed (`kode_adgang.kode_tilladt(session_id)`). Mobil-listen i code mode
 * indeholder derfor kun delte sessioner, og en åben session ER en delt session.
 *
 * Låst er altså kun: reglen er tændt, telefonen er ikke parret, OG der er ingen session åben (en ny, tom
 * samtale ville blive oprettet uden for desk og afvist). Parret telefon: aldrig låst.
 */
export function erKodeLaast(opts: {
  kodeTilstand: boolean
  /** Fra `hentKodeAdgang`: reglen er tændt og denne telefon må ikke. `null` = ved ikke. */
  enhedsRegelLukker: boolean
  aktivSessionId: string | null | undefined
}): boolean {
  if (!opts.kodeTilstand || !opts.enhedsRegelLukker) return false
  return !(opts.aktivSessionId && opts.aktivSessionId.trim())
}

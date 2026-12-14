/**
 * Den aktive rundelinje viger for en syntese der skrives — og kun for det.
 *
 * MÅLT 28/11-2026: her sad en symmetrisk 420 ms-tærskel på BEGGE kanter. Den
 * var en tidsmæssig antagelse om at pausen mellem to deltas er kortere end
 * tærsklen. Det holder ikke: går der 500 eller 1.500 ms mellem to deltas,
 * fader linjen ind MIDT i syntesen — og så står den synlig mens teksten stadig
 * skrives. Bjørn: «en midlertidigt indhentet buffer er ikke en afsluttet
 * syntese», og «lad den faktiske livscyklus bestemme synligheden frem for
 * tidsmæssige antagelser».
 *
 * Signalet er derfor ikke et ur men LIVSCYKLUSSEN: `skrives` er sand så længe
 * en syntese er i arbejde. Kalderen afgør det af blokkene, ikke af tiden:
 *
 *   · paceren mangler at indhente kilden — teksten skrives lige nu, eller
 *   · den sidste blok er stadig tekst under streaming — der kan komme flere
 *     deltas til netop den blok, og runtime må gerne være foran klienten.
 *
 * Animationen er urørt: CSS'en fader mellem de to tilstande (`--dur-base` ind,
 * `--fold-varighed` ud). Hooken bestemmer kun HVILKEN tilstand linjen er i —
 * aldrig HVORNÅR den skifter. Derfor er der ingen state og ingen timer: en
 * timer ville være præcis den samme tidsantagelse én gang til.
 */
export function usePacingWorkLine(skrives: boolean): boolean {
  return skrives
}

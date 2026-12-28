import { ptcSummary } from '../lib/observedPtc'
import { Fragment, memo, useEffect, useRef, useState } from 'react'
import { Animated, Easing, LayoutAnimation, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native'
import { ChevronDown, Code2 } from 'lucide-react-native'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'
import { useReducedMotion } from '../lib/useReducedMotion'
import { summarizeRound, summerDiff, type ToolItem } from '../lib/toolGroup'
import { LabelSkift } from './LabelSkift'
import { AnimeretPuls } from './AnimeretPuls'
import { RullendeUr } from './RullendeTal'
import { DiffArk } from './DiffArk'
import { Krop } from './Krop'
import { ThinkingSummary } from './ThinkingSummary'
import { kropForResult, kanTegneKrop } from '../lib/krop'

const subcallNames = new Map([
  ['bash', 'Bash'], ['bash_read', 'Bash'], ['search', 'Søgning'],
  ['find_files', 'Filsøgning'], ['read_file', 'Fillæsning'], ['inbox', 'Indbakke'],
])

/** Tænke-linje der hører til runden — tegnes inde i folden, på sin plads. */
export interface TankeRaekke {
  key: string
  seconds?: number
  text?: string
  live?: boolean
  messageId?: string
  /**
   * Antallet af kald der kom FØR tanken i samme runde.
   *
   * Desk tegner rundens elementer i den rækkefølge de skete — tanken står
   * MELLEM de kald den hørte til, ikke samlet øverst. Udeladt = 0, altså før
   * det første kald.
   */
  foerKald?: number
}

interface Props {
  detailsOnly?: boolean
  items: ToolItem[]
  /**
   * Rundens sætning — «Rettede fejl i login». ERSTATTER den mekaniske tekst
   * (Claude Desktop 1:1, 19/9-2026); før stod den som overskrift over linjen.
   *
   * Skrevet af en lille lokal model på serveren og slået op på kaldets id, så
   * den hæfter sig på DE kald den opsummerer. Kommer live fra streamen og
   * gemt fra beskedens tool_use_summary-blok. Udeladt = den mekaniske tekst.
   */
  etiket?: string
  /** Visningen «Alt»: runden står åben fra start (kan stadig foldes). */
  aabenFraStart?: boolean
  /**
   * Tankerne der hørte til denne runde. Ligger INDE i folden — ikke som en
   * søskenderække efter linjen — på den plads de havde (`foerKald`).
   *
   * Desk gør præcis det: tænke-blokken er et ELEMENT i `rv-arbejdsdetaljer`,
   * under rundens knap (`RaekkeTranskript.tsx:324`), tegnet som en selvstændig
   * foldbar række med `data-tanke`. Bjørn 29/9-2026: «tænke-linjen ind i
   * runde-linjen efter foldet.. det er det tætteste på chatview I desk».
   *
   * Udeladt/tom = runden har ingen tanke, og chevronen følger som før kun
   * antallet af kald.
   */
  tanker?: TankeRaekke[]
  /**
   * Sand mens turen kører. Sammen med `sidste` og `svarBegyndt` bærer den
   * shimmeren gennem hullet mellem to runder — se `visShimmer`.
   */
  streaming?: boolean
  /**
   * Er dette turens SIDSTE arbejdsrunde? Kun den kan stadig være i gang; alt
   * før den er overhalet af noget der kom bagefter.
   */
  sidste?: boolean
  /**
   * Har serveren bekræftet at arbejdsfasen er slut (`final_answer_start`)?
   *
   * Udeladt = nej. Den er ikke «der er kommet tekst efter værktøjet» — se
   * `visShimmer`.
   */
  svarBegyndt?: boolean
  /**
   * Arbejdslinjens sætning — hvad der kører LIGE NU, i Jarvis' stemme.
   *
   * Bygget af `arbejdslinjeTekst(state.workingStep, state.workingAction)`, og
   * den ERSTATTER rundens sætning mens kaldet kører. Kommandoen forsvinder
   * igen når forklaringen lander: ét felt med to tilstande, ikke to linjer der
   * siger næsten det samme (Bjørn 11/10-2026).
   */
  arbejdslinje?: string | null
  /**
   * Turens starttid i ms — hele TURENS tid, ikke rundens.
   *
   * Kommer fra `StreamState.turStart`. Udeladt = ingen klokke, hvilket er
   * tilfældet for runder der ikke er turens sidste.
   */
  turStart?: number | null
  /** Visuel pacing-pause. Komponenten forbliver monteret, så uret fortsætter. */
  pacingSkjult?: boolean
}

/**
 * Hvor meget af et svar der tegnes før det klippes.
 *
 * Et bash-svar kan være hundreder af kB. Uden et loft ville ét kald skubbe
 * resten af runden ud af syne — og det man leder efter er som regel de første
 * linjer. Klippet siges højt i stedet for at fortie resten.
 */
export const SVAR_KLIP = 4000

/**
 * Én sammenfoldet linje for en HEL runde værktøjsarbejde — med Claude
 * Desktops bevægelse, 1:1 med desk (Bjørn 19/9-2026: «det skal være præcis
 * sådan i mobil appen osse»). Tallene er læst i deres CSS/JS; se desk'
 * `LabelSkift.tsx` og ~/cc-tool-linje-prompt-til-claude.md.
 *
 * - **Mærket i spidsen** skifter: PULSEN mens linjen arbejder, `</>` på de
 *   færdige runder. `</>` stod oprindeligt fast foran linjen (Bjørns valg
 *   19/9-2026, som Claude Desktop); den er rundens mærke og kommer tilbage
 *   når arbejdet er slut (Bjørn 11/10-2026). Signalet er `arbejder` — se
 *   `visShimmer`-blokken: `running` alene slukkede pulsen i hullet mellem to
 *   kald, hvor forklaringen lander.
 * - **Labelen** glitrer mens der arbejdes og skifter med kildens overgange.
 * - **Klokken og de tre prikker er flyttet til arbejdslinjen** nederst i
 *   beskeden (Bjørn 30/9-2026). Runden er kort og slukkes undervejs; tal og
 *   bevægelse hører til den linje der lever hele streamen. Her står kun
 *   rundens egen dør tilbage — caret'en.
 * - **Caret'en**: telefonen har ingen hover, så den står altid fremme på en
 *   færdig linje — kildens `[@media(hover:none)]`. Foldet = drejet -90°,
 *   åben = lige (150 ms). Mens runden kører vises den ikke: der er endnu
 *   intet at folde ud.
 * - **Entréen**: kildens 430 ms, hvor de første 30 % er usynlige. Blur og
 *   skala sker i den usynlige del, så det der ses er en forsinket fade — og
 *   den er med. (RN har ingen blur; den ville ikke ses alligevel.)
 * - **Folden**: 200 ms med opacitet; indholdet i en ramme på højst 200 dp,
 *   der selv scroller.
 */
export const InlineToolGroup = memo(function InlineToolGroup({
  items, detailsOnly = false, etiket, aabenFraStart, tanker, streaming = false, sidste = false, svarBegyndt = false,
  arbejdslinje = null, turStart = null, pacingSkjult = false,
}: Props) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const reduced = useReducedMotion()
  const harTanker = !!tanker?.length
  const [open, setOpen] = useState(!!aabenFraStart && (items.length > 1 || harTanker))
  const [vistAendring, setVistAendring] = useState<ToolItem['aendring']>(null)
  // Hvilke kald i runden der har deres SVAR foldet ud. Ét sæt pr. runde, så
  // flere kald kan stå åbne samtidig — man læser typisk to svar mod hinanden.
  const [aabneSvar, setAabneSvar] = useState<Record<number, boolean>>({})
  const running = items.some((i) => i.running)
  // Turens ur. Det TIKKER her og ikke i stream-tilstanden: et ur i tilstanden
  // ville tegne hele træet om hvert kvart sekund, hvor kun denne linje skal
  // skifte. Starttidspunktet kommer udefra (`turStart`), så tallet er turens —
  // ikke linjens egen levetid, som var fejlen da det boede i arbejdslinjen.
  const [, tick] = useState(0)
  useEffect(() => {
    if (turStart == null) return
    const iv = setInterval(() => tick((n) => n + 1), 250)
    return () => clearInterval(iv)
  }, [turStart])
  // «Arbejder lige nu» — ÉT signal til BÅDE shimmeren og mærket i spidsen.
  //
  // Shimmeren skal leve gennem hullet MELLEM runder.
  //
  // Et afsluttet værktøjskald afslutter ikke nødvendigvis Jarvis' runde: han
  // tænker på den næste. `running` alene slukker i samme sekund sidste kald
  // får sit resultat — og præcis dér opstod stilheden (Bjørn 3/10-2026:
  // «shimmer skal fortsætte til første tænke i næste runde, ellers opstår der
  // et par sekunders stilhed hvor du tænker»).
  //
  // Signalet er `svarBegyndt` (serverens `final_answer_start`), IKKE «der er
  // kommet tekst efter værktøjet»: rundeopsummeringen lander med resultatet og
  // ville slukke shimmeren i det vindue den skal dække. Desk fik reglen
  // 3/10 (`RaekkeTranskript.tsx:341`); mobilen havde den ikke.
  //
  // Bjørn 11/10-2026: mærket i spidsen læste `running` alene og faldt til
  // `</>` i netop det hul — «animation vises et split sekund og så skiftes
  // den når forklaring kommer». To signaler til samme tilstand drev fra
  // hinanden. Nu læser begge dette ene, og en test binder dem sammen.
  const arbejder = streaming && sidste && (running || !svarBegyndt)
  const summary = summarizeRound(items)
  const sum = summerDiff(items)

  // Entréen — kun når linjen BEGYNDER at arbejde; en genindlæst tråd skal ikke sende hver linje gennem den.
  // Som desks `rv-runde-glid-ind` (22/12-2026): fade ind og glid de sidste 6 px op, uden død tid. Før stod den usynlig i 129 ms
  // (30 % af 430 ms) — og fordi hovedet bag den forsvandt straks, var rækken tom i det vindue. Gælder den AKTIVE runde
  // (`arbejder`), ikke kun et kald der netop kører: runden kan blive monteret mellem to kald.
  const entre = useRef(new Animated.Value(arbejder && !reduced ? 0 : 1)).current
  const entreGlid = useRef(new Animated.Value(arbejder && !reduced ? 6 : 0)).current
  const pacingSynlighed = useRef(new Animated.Value(1)).current
  useEffect(() => {
    if (!arbejder || reduced) return
    Animated.parallel([
      Animated.timing(entre, { toValue: 1, duration: 220, easing: Easing.out(Easing.ease), useNativeDriver: true }),
      Animated.timing(entreGlid, { toValue: 0, duration: 220, easing: Easing.out(Easing.ease), useNativeDriver: true }),
    ]).start()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    Animated.timing(pacingSynlighed, {
      toValue: pacingSkjult ? 0 : 1,
      duration: reduced ? 0 : pacingSkjult ? 160 : 220,
      easing: pacingSkjult ? Easing.in(Easing.ease) : Easing.out(Easing.ease),
      useNativeDriver: true,
    }).start()
  }, [pacingSkjult, pacingSynlighed, reduced])

  // Caret: drejes -90° når foldet, lige når åben (150 ms).
  const drej = useRef(new Animated.Value(0)).current
  useEffect(() => {
    Animated.timing(drej, { toValue: open ? 1 : 0, duration: reduced ? 0 : 150, useNativeDriver: true }).start()
  }, [open, reduced, drej])

  if (!summary) return null
  // Claude Desktop 1:1 (læst i deres `Tf`: `summary || … || mekanisk`).
  const tekst = etiket ? etiket : summary.replace(/…$/, '')
  // Ét kald har ingen detalje at folde ud — så er caret'en et tomt løfte.
  // MEN bærer runden en tanke, er der noget at folde ud alligevel: tanken.
  const ptc = ptcSummary(items)
  const expandable = items.length > 1 || harTanker || !!ptc
  // ÉT felt med to tilstande: kommandoen mens kaldet kører, rundens sætning når
  // forklaringen lander. `summarizeRound` skriver allerede DATID når intet
  // kører («Redigerede 3 filer»), så skiftet er netop `running` — der skal
  // ikke bygges en datids-tabel ved siden af.
  const hoved = running && arbejdslinje ? arbejdslinje : tekst
  const sek = turStart == null ? 0 : Math.floor((Date.now() - turStart) / 1000)

  const toggle = () => {
    if (!expandable) return
    if (!reduced) LayoutAnimation.configureNext(LayoutAnimation.create(200, 'easeOut', 'opacity'))
    setOpen((v) => !v)
  }

  return (
    <Animated.View
      style={[!detailsOnly && styles.wrap, { opacity: Animated.multiply(entre, pacingSynlighed), transform: [{ translateY: entreGlid }] }]}
      pointerEvents={pacingSkjult ? 'none' : 'auto'}
      accessibilityElementsHidden={pacingSkjult}
      importantForAccessibility={pacingSkjult ? 'no-hide-descendants' : 'auto'}
      testID={streaming && sidste ? 'active-work-line' : undefined}
    >
      {!detailsOnly && <Pressable
        accessibilityRole={expandable ? 'button' : 'text'}
        accessibilityLabel={ptc ? hoved + ', ' + ptc : tekst}
        accessibilityState={expandable ? { expanded: open } : undefined}
        onPress={toggle}
        testID="tool-group"
      >
        <View style={styles.row}>
          {/* Mærket i spidsen skifter (Bjørn 11/10-2026): mens linjen ARBEJDER
              står PULSEN her — samme animerede bevægelse som arbejdslinjen
              havde — og `</>` kommer tilbage på de færdige runder.
              `</>` er rundens mærke, ikke bare et «arbejder nu»-tegn; den
              forsvandt ikke med sammenlægningen.

              Vagt: signalet er `arbejder`, ikke `running`. `running` er sand
              KUN mens et kald udfører, så mærket skiftede til `</>` i hullet
              mellem to kald hvor forklaringen lander — pulsen stod et
              splitsekund. Det er `arbejder` der bærer HELE den aktive linje. */}
          <View style={styles.spark} testID="tool-spark">
            {arbejder
              ? <AnimeretPuls size={15} farve={tokens.color.accent} testID="runde-puls" />
              : <Code2 size={16} color={tokens.color.fg2} strokeWidth={1.8} />}
          </View>
          <LabelSkift tekst={hoved} arbejder={arbejder} style={styles.summary} farve={tokens.color.fg2} fastIkon />
          {ptc ? <Text style={styles.detail} testID="active-ptc">{ptc}</Text> : null}
          {/* Summen i selve linjen — foldet som standard ville tallene ellers
              kun ses af den der folder ud. Et nul vises ikke. */}
          {sum ? (
            <View style={styles.tal}>
              {sum.tilfoejet ? <Text style={[styles.talTekst, styles.plus]}>+{sum.tilfoejet}</Text> : null}
              {sum.fjernet ? <Text style={[styles.talTekst, styles.minus]}>−{sum.fjernet}</Text> : null}
            </View>
          ) : null}
          {/* Turens tid — HELE turen, ikke runden. Den står efter diffen og
              før caret'en (Bjørn 11/10-2026), og den fortsætter uændret når
              runden skifter: det er turen der måles, ikke kaldet. */}
          {turStart != null ? (
            <View style={styles.celle} testID="runde-tid">
              <RullendeUr sek={sek} farve={tokens.color.fg2} tegnFarve={tokens.color.fg3} />
            </View>
          ) : null}
          {/* Caret'en afslutter linjen — også mens runden kører. Før stod den
              kun på færdige runder, fordi prikkerne delte cellen med den. */}
          {expandable || running ? (
            <View style={styles.celle} testID="tool-status-caret">
              <Animated.View style={{ transform: [{ rotate: drej.interpolate({ inputRange: [0, 1], outputRange: ['-90deg', '0deg'] }) }] }}>
                <ChevronDown size={16} color={tokens.color.fg2} strokeWidth={1.8} />
              </Animated.View>
            </View>
          ) : null}
        </View>
      </Pressable>}

      {open || detailsOnly ? (
        <View style={detailsOnly ? undefined : styles.ramme} testID="tool-group-details">
          <ScrollView nestedScrollEnabled style={styles.rammeScroll} contentContainerStyle={detailsOnly ? { gap: 12 } : styles.details}>
            {/* Rundens elementer i den rækkefølge de skete: tanken står MELLEM
                de kald den hørte til — ikke samlet øverst. Desk tegner dem
                sådan (`RaekkeTranskript`), og `foerKald` bærer positionen.
                Tanken har sin egen chevron: den er stadig døren til selve
                teksten, ét tryk længere inde. */}
            {items.map((item, i) => (
              <Fragment key={`${item.label}-${i}`}>
                {(tanker ?? []).filter((t) => (t.foerKald ?? 0) === i).map((t) => (
                  <ThinkingSummary
                    key={t.key}
                    seconds={t.seconds}
                    text={t.text}
                    live={t.live}
                    messageId={t.messageId}
                    indlejret
                    // Visningen «Alt» åbner HELE vejen: runden, og tanken i den.
                    aabenFraStart={aabenFraStart}
                  />
                ))}
              {/* En række der redigerede eller skrev en fil kan trykkes: ændringen
                  åbner i diff-arket (Claude Desktop §9: «Click a filename on an
                  Edited or Wrote row»). */}
              {/* Kaldet kan åbnes. Redigerede kald går til diff-arket (rigere
                  end rå tekst); alle andre folder deres SVAR ud — det er dét
                  der gør runden gennemsigtig i stedet for en liste af
                  etiketter (Bjørn 30/9-2026). */}
              {(() => {
                const svar = (item.result ?? '').trim()
                const harSvar = !item.aendring && svar.length > 0
                const aaben = !!aabneSvar[i]
                const kanAabnes = !!item.aendring || harSvar
                return (
                  <>
                    <Pressable
                      style={styles.detailRaekke}
                      disabled={!kanAabnes}
                      onPress={() => item.aendring
                        ? setVistAendring(item.aendring)
                        : setAabneSvar((v) => ({ ...v, [i]: !v[i] }))}
                      accessibilityRole={kanAabnes ? 'button' : 'text'}
                      accessibilityState={kanAabnes ? { expanded: aaben } : undefined}
                      accessibilityLabel={item.aendring
                        ? `${item.label} — vis ændringen`
                        : harSvar ? `${item.label} — vis svaret` : item.label}
                      testID={item.aendring ? `aendring-${i}` : undefined}
                    >
                      {harSvar && !detailsOnly ? (
                        <ChevronDown
                          size={13}
                          color={tokens.color.fg3}
                          strokeWidth={2}
                          style={{ transform: [{ rotate: aaben ? '0deg' : '-90deg' }] }}
                        />
                      ) : null}
                      <Text style={[styles.detail, item.aendring ? styles.detailLink : null,
                        detailsOnly && { fontSize: 16, lineHeight: 24, color: tokens.color.fg1 }]} numberOfLines={detailsOnly ? 2 : 1}>
                        {detailsOnly && svar === 'ok' ? '✓ ' + item.label.replace(/^Kørte /, '') : item.label}
                      </Text>
                      {item.diff ? (
                        // Grøn/rød pr. kald: `ok` og `error`, ikke accent.
                        <View style={styles.tal}>
                          {item.diff.tilfoejet ? <Text style={[styles.talTekst, styles.plus]}>+{item.diff.tilfoejet}</Text> : null}
                          {item.diff.fjernet ? <Text style={[styles.talTekst, styles.minus]}>−{item.diff.fjernet}</Text> : null}
                        </View>
                      ) : null}
                    </Pressable>
                    {harSvar && aaben ? (
                      (() => {
                        // Krop efter RESULTATETS form, ikke efter værktøjets navn
                        // (Bjørn 30/9-2026: «vi har ingen form visning»). Et
                        // bash-kald og en fil-læsning så ens ud som rå tekst; nu
                        // får de hver sin form. `kropForResult` prøver navnet
                        // først og lader formen fange resten: en liste ER en
                        // liste, uanset hvilket værktøj der sendte den.
                        //
                        // Familien afgøres først HER — når folden åbnes — og kun
                        // hvis kroppen faktisk kan tegne noget (`kanTegneKrop`).
                        // Ellers stod vi med en TOM ramme: `central_query` er
                        // `liste`, men svarer den med ren tekst, har kroppen intet
                        // at vise. Rå tekst er altid bedre end ingenting.
                        const familie = kropForResult(item.tool, item.result)
                        if (kanTegneKrop(familie, item.result, item.input)) {
                          return (
                            <View testID={`svar-${i}`}>
                              <Krop familie={familie} result={item.result} input={item.input} running={item.running} />
                            </View>
                          )
                        }
                        return (
                          <View style={styles.svarRamme} testID={`svar-${i}`}>
                            <Text style={styles.svarTekst} selectable>
                              {svar.length > SVAR_KLIP ? `${svar.slice(0, SVAR_KLIP)}\n… afkortet (${svar.length} tegn)` : svar}
                            </Text>
                          </View>
                        )
                      })()
                    ) : null}
                  </>
                )
              })()}
              {item.ptcChildren?.map(child => {
                const tool = subcallNames.get(child.tool) ?? child.tool
                const status = {running:'kører', done:'færdig', error:'fejl', unknown:'ukendt'}[child.status]
                return <View key={child.id} style={styles.subcall} testID={'subcall-' + child.id}>
                  <Text style={[styles.detail, {color:tokens.color.fg2}]}>{child.seq}. {tool}</Text>
                  <Text style={[styles.detail, child.status === 'error' && styles.minus]}>
                    {status}{child.durationMs != null ? ' · ' + child.durationMs + ' ms' : ''}
                  </Text>
                </View>
              })}
              </Fragment>
            ))}
            {/* Tanker der kom efter det SIDSTE kald i runden. */}
            {(tanker ?? []).filter((t) => (t.foerKald ?? 0) >= items.length).map((t) => (
              <ThinkingSummary
                key={t.key}
                seconds={t.seconds}
                text={t.text}
                live={t.live}
                messageId={t.messageId}
                indlejret
                aabenFraStart={aabenFraStart}
              />
            ))}
          </ScrollView>
        </View>
      ) : null}
      <DiffArk aendring={vistAendring ?? null} onClose={() => setVistAendring(null)} />
    </Animated.View>
  )
})

const makestyles = (tokens: Theme) => StyleSheet.create({
  wrap: { paddingHorizontal: tokens.spacing.lg },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: tokens.spacing.sm,
    paddingVertical: tokens.spacing.sm,
    minWidth: 0
  },
  spark: { width: 20, height: 20, marginRight: 2, alignItems: 'center', justifyContent: 'center', flexShrink: 0 },
  subcall: { flexDirection:'row', justifyContent:'space-between', paddingLeft:18, gap:8, paddingVertical:3 },
  summary: { color: tokens.color.fg2, fontSize: 15 },
  // Alt undtagen etiketten staar FAST. Det er dem der viser at der er mere at
  // se — +/- og chevronen (Bjørn 30/9-2026) — og de maa ikke skubbes ud af
  // skaermen naar etiketten er lang. Teksten er den der viger.
  celle: { minWidth: 16, alignItems: 'center', justifyContent: 'center', flexShrink: 0 },
  // Kildens ramme: ½ dp kant, 8 dp hjørner, 4/10/8 dp margen, højst 200 dp.
  ramme: {
    borderWidth: StyleSheet.hairlineWidth, borderColor: tokens.color.line, borderRadius: 8,
    marginTop: 4, marginHorizontal: 10, marginBottom: 8, maxHeight: 320, overflow: 'hidden',
    backgroundColor: 'rgba(0,0,0,0.25)'
  },
  rammeScroll: { maxHeight: 320 },
  details: { padding: 10, gap: 6 },
  detail: { color: tokens.color.fg3, fontSize: 14, flexShrink: 1, minWidth: 0 },
  // Trykbar: filen åbner i diff-arket. Understreget svagt — ikke en knap-form.
  detailLink: { color: tokens.color.fg2, textDecorationLine: 'underline', textDecorationColor: tokens.color.line },
  // Tallene står LIGE efter teksten, ikke ude ved kanten.
  detailRaekke: { flexDirection: 'row', alignItems: 'center', gap: 6, minWidth: 0 },
  // Kaldets svar: rå tekst i fast bredde. Rammen er svagere end foldens egen,
  // så man kan se hvor svaret begynder og etiketten slutter.
  svarRamme: {
    borderLeftWidth: 2, borderLeftColor: tokens.color.line,
    paddingLeft: 8, marginLeft: 6, marginTop: 2, marginBottom: 2
  },
  svarTekst: {
    color: tokens.color.fg3, fontSize: 12, lineHeight: 17,
    fontFamily: Platform.select({ ios: 'Menlo', android: 'monospace', default: 'monospace' })
  },
  tal: { flexDirection: 'row', gap: 6, flexShrink: 0 },
  talTekst: { fontSize: 12.5, fontWeight: '600', fontVariant: ['tabular-nums'] },
  plus: { color: tokens.color.ok },
  minus: { color: tokens.color.error }
})

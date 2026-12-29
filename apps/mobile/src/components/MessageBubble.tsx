import { NativePasteText } from './NativePasteText'
import { Brain, Check, Copy, MoreHorizontal, Pin, PinOff, Plus, RotateCw, Share2, Square, TextCursorInput, ThumbsDown, ThumbsUp, Volume2, History } from 'lucide-react-native'
import { createContext, memo, useContext, useEffect, useMemo, useState } from 'react'
import Markdown from 'react-native-markdown-display'
import MarkdownIt from 'markdown-it'
import { enforceStructure } from '../lib/enforceStructure'
import { linkifyRefsRule, parseRefHref } from '../lib/linkifyRefs'
import { emitRefAabn } from '../lib/refAabn'
import { delIBlokke } from '../lib/markdownBlokke'
import * as Clipboard from 'expo-clipboard'
import { providerTitle } from '../lib/voicePreferences'
import { readAloud as readAloudText, stopReading } from '../lib/readAloud'
import { useAuthOptional } from '../state/AuthContext'
import { sendMessageFeedback } from '../lib/apiClient'
import { Animated, Linking, Modal, Platform, Pressable, ScrollView, Share, StyleSheet, Text, TextInput, View, useWindowDimensions } from 'react-native'
import { CodeBlock } from './CodeBlock'
import { MermaidBlock } from './MermaidBlock'
import { FladeAckContext, FladeFriskContext, FladeStreamingContext, NativeRichBlock } from './NativeRichBlock'
import { jarvisUiFences, type FladeIdentitet } from '../lib/renderAck'
import { resolveSource, type AckSource } from '../lib/renderAckSource'
import { MessageAttachments } from './MessageAttachments'
import type { ChatMessage } from '../lib/types'
import type { PersistedBlock } from '../lib/persistedBlocks'
import { kilderFraBlokke, kilderPrDomaene, type Kilde, type KildeBlok } from '../lib/kilder'
import { tokens } from '../theme/tokens'
import { useStyles, useTheme, type Theme } from '../theme/ThemeContext'

// breaks:true → enkelt \n bliver et linjeskift (Jarvis emitterer inkonsistente
// newlines; uden dette kollapser markdown dem til mellemrum = én lang smøre).
const markdownItInstance = MarkdownIt({ typographer: true, linkify: true, breaks: true })
// 25/10-2026 (Bjørn): linkify:true autolinker kun prosa — en hash eller URL i
// backticks blev `code_inline` uden link. Reglen konverterer referencen til et
// rigtigt link efter inline-parsingen, så kodeblokke forbliver kode.
markdownItInstance.core.ruler.after('inline', 'linkify_refs', linkifyRefsRule as never)

const MONO = Platform.select({ ios: 'Menlo', android: 'monospace', default: 'monospace' })
const SOURCE_RE = /https?:\/\/([^\s/)\]]+)/gi
const REACTION_OPTIONS: Array<[string, string]> = [
  ['😀','glad'],['😃','smil'],['😄','grin'],['😁','stort smil'],['😆','griner'],['😅','lettet grin'],['😂','griner'],['🤣','ruller af grin'],['😊','venlig'],['🙂','rolig'],['🙃','ironisk'],['😉','blink'],['😍','begejstret'],['🥰','kærlig'],['😋','nam'],['😜','fjollet'],['🤪','skør'],['🤗','omsorg'],['🤭','fniser'],['🤫','hys'],['🤔','tænksom'],['🧐','nysgerrig'],['😐','neutral'],['😶','mundlam'],['😏','skævt smil'],['🙄','suk'],['😬','akavet'],['😔','ked af det'],['😴','søvnig'],['🤯','overrasket'],['🥳','fest'],['😎','cool'],['😕','forvirret'],['🥺','rørt'],['😢','trist'],['😭','græder'],['😱','chokeret'],['😤','frustreret'],['😡','vred'],['🫶','omsorg'],['💖','glimtende hjerte'],['💗','voksende hjerte'],['💕','to hjerter'],['❤️','rødt hjerte'],['🧡','orange hjerte'],['💛','gult hjerte'],['💚','grønt hjerte'],['💙','blåt hjerte'],['💜','lilla hjerte'],['🤍','hvidt hjerte'],['👋','hej'],['👌','okay'],['🤌','præcist'],['🤏','lidt'],['✌️','sejr'],['🤞','krydser fingre'],['🤟','kærlighed'],['🤘','rock'],['👉','derhen'],['👍','enig'],['👎','uenig'],['👊','knuckles'],['👏','klap'],['🙌','hurra'],['🤝','aftale'],['🙏','tak'],['🎉','fejring'],['🎊','konfetti'],['🎈','ballon'],['🎁','gave'],['🏆','trofæ'],['🥇','guldmedalje'],['💯','hundrede'],['💥','bang'],['💫','svimmel'],['🌟','stjerne'],['⭐','stjerne'],['✨','glimmer'],['🚀','raket'],['👨‍💻','udvikler'],['🧠','hjerne'],['🧪','eksperiment'],['🧬','dna'],['🔬','mikroskop'],['🛠️','værktøj'],['⚙️','gear'],['🧰','værktøjskasse'],['💻','computer'],['🖥️','skærm'],['⌨️','tastatur'],['🖱️','mus'],['📱','telefon'],['📡','antenne'],['🔋','batteri'],['💡','idé'],['📈','vækst'],['📉','fald'],['🌈','regnbue'],['☀️','sol'],['🔥','ild'],['💧','dråbe'],['🌊','bølge'],['🌱','spire'],['🍀','firkløver'],['🌸','blomst'],['🌻','solsikke'],['🌹','rose'],['🌍','jordklode'],['🌙','måne'],['💎','diamant'],['☕','kaffe'],['🍕','pizza'],['🥑','avocado'],
]

// Modul-niveau (19/9-2026): reglerne blev bygget som et NYT objekt ved hver
// render, og så kunne ingen markdown-blok memoiseres — alt blev parset forfra.
// Kodeblokke tegnes af CodeBlock (afrundet flade, syntaksfarver, kopiér-knap)
// i stedet for markdown-bibliotekets flade <Text>. Reglerne ligger her frem
// for i `style`, fordi det ikke er en STIL-forskel men en anden komponent.
/** `jarvis-ui`-blok (DIL lag 3+4). Under streaming tegnes en halv blok som delvis flade, og en
 *  flade der ikke kan tegnes falder tilbage til koden — men aldrig over en flade der virkede. */
/** Boblens render-ack-kilde + dens tekst (læses af FladeFence). `md` er den strukturrettede tekst; kun hvis den er uændret har spans en sikker adresse. */
const FladeAckKildeContext = createContext<{ source: AckSource; content: string; md: string } | null>(null)

function FladeFence({ code, language }: { code: string; language?: string }) {
  const streaming = useContext(FladeStreamingContext)
  const ak = useContext(FladeAckKildeContext)
  const renderSource = ak ? resolveSource(ak.source, ak.md, ak.content, code) : undefined
  return (
    <NativeRichBlock
      renderSource={renderSource}
      code={code}
      hostMessageIsStreaming={streaming}
      fallbackNode={streaming ? null : <CodeBlock code={code} language={language} />}
    />
  )
}

const MARKDOWN_REGLER = {
  fence: (node: { key: string; content: string; sourceInfo?: string }) => {
    const lang = String(node.sourceInfo ?? '').trim().toLowerCase()
    if (lang === 'jarvis-ui') {
      return <FladeFence key={node.key} code={node.content} language={node.sourceInfo} />
    }
    if (lang === 'mermaid') {
      // Som desk: et diagram, ikke rå kilde. Mobilen får serverens PNG
      // (lib/mermaid.ts); kan det ikke tegnes, falder blokken selv
      // tilbage til CodeBlock.
      return <MermaidBlock key={node.key} code={node.content} />
    }
    return <CodeBlock key={node.key} code={node.content} language={node.sourceInfo} />
  },
  code_block: (node: { key: string; content: string; sourceInfo?: string }) => (
    <CodeBlock key={node.key} code={node.content} language={node.sourceInfo} />
  ),
  // `textgroup` er den blok biblioteket tegner AL løbende tekst med.
  //
  // Den er med VILJE ikke `selectable`: Androids egen markering kan ikke
  // krydse søskende-elementer, og markdown tegner overskrift, liste og hvert
  // afsnit hver for sig. Var den selectable, fangede hold-inde ét afsnit og
  // nægtede at trække videre — målt hos Bjørn 7/9, og præcis dét der var
  // frustrerende. Hold-inde giver nu i stedet hele beskeden som ét felt.
  textgroup: (
    node: { key: string },
    children: React.ReactNode,
    _parent: unknown,
    mdStyles: Record<string, unknown>
  ) => (
    <Text key={node.key} style={mdStyles.textgroup as never}>
      {children}
    </Text>
  )
}


/** Klik på en reference (27/10-2026).
 *
 * Ligger på modul-niveau af samme grund som `MARKDOWN_REGLER`: `MarkdownBlok`
 * er `memo`'et, og en handler der blev bygget pr. render ville gøre
 * memoiseringen værdiløs for hvert eneste svar.
 *
 * Returnerer `false` for pseudo-hrefs, så markdown-visningen ikke selv prøver
 * at åbne `#ref=…` som en URL. Eksterne links går gennem `Linking` som før.
 */
function haandterLink(url: string): boolean {
  const ref = parseRefHref(url)
  if (ref) {
    emitRefAabn(ref.kind, ref.id)
    return false
  }
  void Linking.openURL(url)
  return false
}

/** Én markdown-blok. En færdig blok er en uforanderlig streng og parses aldrig
 *  igen; under streaming er det kun den sidste blok der ændrer sig (se
 *  lib/markdownBlokke — samme opdeling som desk). */
const MarkdownBlok = memo(function MarkdownBlok({ tekst, stil, streaming = false }: { tekst: string; stil: StyleSheet.NamedStyles<any>; streaming?: boolean }) {
  return (
    <FladeStreamingContext.Provider value={streaming}>
    <Markdown
      markdownit={markdownItInstance}
      style={stil}
      rules={MARKDOWN_REGLER}
      onLinkPress={haandterLink}
    >
      {tekst}
    </Markdown>
    </FladeStreamingContext.Provider>
  )
})

export function sourceDomains(text: string): string[] {
  const seen = new Set<string>()
  for (const match of text.matchAll(SOURCE_RE)) {
    const domain = match[1]?.replace(/^www\./, '').toLowerCase()
    if (domain) seen.add(domain)
  }
  return [...seen].slice(0, 4)
}

export const MessageBubble = memo(function MessageBubble({
  message, gutter,
  ack,
  sessionId,
  kildeBlokke,
  vedhaeftninger,
  onResend,
  onRewind,
  onRegenerate,
  hideActions,
  pinned,
  onTogglePin,
  onSaveMemory,
  reaction,
  onReaction,
  jarvisReaction,
  ackBlockIndex,
  runId,
}: {
  message: ChatMessage
  gutter?: number
  /** Render-ack: strømblokkene boblens tekst stammer fra (kun live-turen). */
  ack?: AckSource
  sessionId?: string | null
  /** Turens strukturerede blokke, så kilderne kan læses af det han faktisk
   *  slog op i stedet for af hvad der tilfældigvis står i svarteksten. */
  kildeBlokke?: KildeBlok[] | null
  /**
   * Jarvis' EGNE filer og billeder — de hører til beskeden.
   *
   * De står under teksten og FØR handlingsrækken (GPT-formen, 27/9-2026). Lå
   * de i en selvstændig række efter boblen, faldt de neden for kopiér/oplæs-
   * ikonerne og så ud som om de kom efter svaret i stedet for at være en del
   * af det — præcis dét Bjørn pegede på fra telefonen.
   *
   * Dine EGNE uploads går ikke her: de har ingen handlingsrække imellem sig
   * og boblen, så de ligger allerede rigtigt over den.
   */
  vedhaeftninger?: PersistedBlock[]
  onResend?: (text: string) => void
  /** Kun dine beskeder: spol samtalen tilbage hertil (Claude Desktop §8). */
  onRewind?: () => void
  /** Menu-ikonet i handlingsrækken. Uden handler er det blot inaktivt. */
  onRegenerate?: () => void
  /** Er beskeden fastgjort? Styrer kun ikonet i menuen. */
  pinned?: boolean
  /** Slå fast/løs. Udeladt → punktet vises ikke. */
  onTogglePin?: () => void
  /** Gem svaret i Jarvis' hukommelse. Udeladt → punktet vises ikke. */
  onSaveMemory?: () => void
  reaction?: string
  onReaction?: (reaction: string) => Promise<boolean> | boolean
  /** Jarvis' udtryk på brugerens besked. Kun visning. */
  jarvisReaction?: string
  /**
   * Skjul handlingsrækken.
   *
   * En tur udfoldes nu i flere afsnit (fortælling → værktøj → fortælling), og
   * uden dette fik HVERT afsnit sin egen kopiér/oplæs-række. ChatGPT viser
   * dem én gang, under turens sidste afsnit — resten er støj.
   */
  hideActions?: boolean
  /**
   * Render-ACK: blokkens OPRINDELIGE strømindeks (stemplet før filtrering,
   * se `medOprindeligtIndeks`), sat kun når rækken er præcis én tekstblok.
   * Sammen med `sessionId` og `runId` er det halvdelen af hver flades
   * identitet; fencens span er den anden. Mangler ét led, kvitteres der
   * ikke — et span alene kan ramme en anden flades tilbud.
   */
  ackBlockIndex?: number
  /** Render-ACK: runnet den levende række hører til. Kun sat sammen med `ackBlockIndex`. */
  runId?: string | null
}) {
  const tokens = useTheme()
  const styles = useStyles(makestyles)
  const { width } = useWindowDimensions()
  const markdownStyles = useStyles(makemarkdownStyles)
  const streaming = message.id.startsWith('stream-')
  // Blokke frem for én stor markdown: under streaming parses kun den sidste
  // blok igen (målt 19/9-2026: 6 parses og ~1.260 tegn pr. delta før).
  // Et færdigt svar skal parses som ét dokument, så referencelinks og andre
  // konstruktioner på tværs af afsnit kan opløses (som i desk).
  const isUser = message.role === 'user'
  // Den samme normalisering bruges til markdown og begge render-kvitteringer.
  // Brugerens tekst håndteres af NativePasteText og skal ikke parses.
  const md = useMemo(() => isUser ? message.content : enforceStructure(message.content),
    [isUser, message.content])
  // Render-ACK-identitet pr. FOREKOMST. Konteksten bærer ikke længere et
  // opslag på fence-kode: to identiske fences delte opslag, og mount af den
  // anden kvitterede den førstes tilbud. I stedet skæres beskeden i
  // segmenter ved de hele `jarvis-ui`-fences, og hver flade pakkes i sin
  // egen provider med sin egen fulde identitet (session, run, blokkens
  // oprindelige indeks, fencens span).
  //
  // Kun når identiteten kan bevises: session + run + oprindeligt indeks
  // kendt, og teksten uændret af enforceStructure (ellers peger span'et
  // ikke længere på det serveren adresserer). Ellers null = den almindelige
  // markdown-vej uden kvittering. En halv fence under streaming er ikke
  // hel, så den bliver i tekstsegmentet og tegnes delvis som før — den
  // kvitteres først når den er lukket og dermed et eget segment.
  const ackSegmenter = useMemo(() => {
    if (ackBlockIndex === undefined || !sessionId || !runId) return null
    if (md !== message.content || !md.includes('jarvis-ui')) return null
    const fences = jarvisUiFences(message.content)
    if (!fences.length) return null
    const segmenter: Array<
      | { kind: 'tekst'; tekst: string }
      | { kind: 'flade'; code: string; identitet: FladeIdentitet }
    > = []
    let pos = 0
    for (const fence of fences) {
      if (fence.start > pos) {
        segmenter.push({ kind: 'tekst', tekst: message.content.slice(pos, fence.start) })
      }
      segmenter.push({
        kind: 'flade',
        code: fence.code,
        identitet: {
          sessionId,
          runId,
          blockIndex: ackBlockIndex,
          start: fence.start,
          end: fence.end,
        },
      })
      pos = fence.end
    }
    if (pos < message.content.length) {
      segmenter.push({ kind: 'tekst', tekst: message.content.slice(pos) })
    }
    return segmenter
  }, [ackBlockIndex, sessionId, runId, message.content, md])
  const blokke = useMemo(() => {
    if (isUser || ackSegmenter) return []
    return streaming ? delIBlokke(md) : [md]
  }, [isUser, ackSegmenter, md, streaming])
  const ackKilde = useMemo(
    () => (ack ? { source: ack, content: message.content, md } : null),
    [ack, message.content, md],
  )
  const { config } = useAuthOptional()
  const [speaking, setSpeaking] = useState(false)
  const [audioSource, setAudioSource] = useState('')
  const [copied, setCopied] = useState(false)
  // Tommelen SENDER nu. Kanalen findes (`/chat/messages/{id}/feedback`), og
  // stemmerne bliver til noget: én gang om måneden vågner Jarvis op til dem og
  // afgør om hver enkelt er en lektie, en overvejelse eller støj.
  //
  // Tilstanden sættes LOKALT først og sendes bagefter. Et tryk der venter på
  // et netværkssvar føles som et tryk der ikke virkede — samme regel som
  // godkendelseskortet.
  const [vote, setVote] = useState<'up' | 'down' | null>(null)
  const stem = (ny: 'up' | 'down') => {
    const naeste = vote === ny ? null : ny
    setVote(naeste)
    setMenuOpen(false)
    if (config) {
      void sendMessageFeedback(config, message.id, naeste ?? '')
        .catch(() => undefined)
    }
  }
  // «...» havde en handler INGEN sendte — knappen har aldrig gjort noget.
  // Den er nu dét den ligner: en menu med de handlinger der ikke er værd at
  // bruge en plads på i den målte seks-ikon-række.
  const [menuOpen, setMenuOpen] = useState(false)
  // Markerings-tilstand. React Natives tekstmarkering kan IKKE krydse
  // søskende-elementer, og markdown tegner hvert afsnit, hver liste og hver
  // kodeblok som sit eget. Derfor kunne kun én linje ad gangen markeres — og
  // netop hans svar, med indrykning og tegn, er dem man vil have HELE.
  //
  // Her byttes den tegnede visning ud med ét enkelt markerbart felt med den
  // rå tekst. Så virker træk hen over alt, indrykningen står som den er, og
  // Android giver selv Markér alt.
  const [markering, setMarkering] = useState(false)
  const [reactionPickerOpen, setReactionPickerOpen] = useState(false)
  const [reactionQuery, setReactionQuery] = useState('')
  // Handlingsrækken findes kun under assistentens færdige svar (se nedenfor) — der bor reaktions-«+» som i desk.
  // Frisk = højst 15 s gammel ved montering: så glider en flade ind når den gemte besked afløser den levende, men en gammel
  // samtale der åbnes (eller en række der scrolles tilbage til) ikke animerer.
  const [recent] = useState(() => Date.now() - Date.parse(String(message.created_at)) < 15000)
  const frisk = !isUser && recent
  const reaktionIRaekken = !!onReaction && !streaming && !isUser && !hideActions
  // Handlingerne er SKJULT til man trykker på beskeden (22/12-2026, Bjørn) — og ligger UDEN FOR boblen.
  const [visHandlinger, setVisHandlinger] = useState(false)
  const skiftHandlinger = () => setVisHandlinger((v) => !v)
  // Kilderne kommer fra hvad han FAKTISK slog op — tool_use-inputs og
  // tool_result-indhold — ikke fra om han tilfældigvis citerede adressen i
  // svaret. Før dette forsvandt de i det sekund streamen stoppede, fordi den
  // persisterede visning kun tegner tool_use og «Kilder» kun læste teksten.
  const sources = useMemo<Kilde[]>(() => {
    if (isUser || (!kildeBlokke?.length && !message.content.includes('://'))) return []
    return kilderPrDomaene(kilderFraBlokke(kildeBlokke, message.content))
  }, [isUser, kildeBlokke, message.content])

  // Et færdigt svar afløser en live-boble med et nyt id. Hvis den får samme
  // mount-animation, blinker hele teksten væk netop når streamen stopper.
  const animateEntrance = streaming || (isUser && recent)
  const [enter] = useState(() => new Animated.Value(animateEntrance ? 0 : 1))
  useEffect(() => {
    if (animateEntrance) {
      Animated.spring(enter, { toValue: 1, useNativeDriver: true, speed: 16, bounciness: 6 }).start()
    }
  }, [enter, animateEntrance])
  const enterScale = useMemo(() => enter.interpolate({ inputRange: [0, 1], outputRange: [0.96, 1] }), [enter])

  // Kun assistentens EGNE filer. Dine uploads har deres egen række over boblen
  // og skal ikke igennem her (se `vedhaeftninger`).
  const vedh = !isUser && vedhaeftninger?.length ? vedhaeftninger : null

  const copy = async () => {
    await Clipboard.setStringAsync(message.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const share = async () => {
    try {
      await Share.share({ message: message.content })
    } catch {
      // Brugeren lukkede dele-arket — ikke en fejl.
    }
  }

  const readAloud = () => {
    if (speaking) {
      stopReading()
      setSpeaking(false)
      return
    }
    setAudioSource('')
    setSpeaking(true)
    // Jarvis' egen stemme, og på RENSET tekst — ikke rå markdown. Se
    // lib/readAloud.ts for hvorfor telefonens stemme kun er rede.
    void readAloudText(config, message.content, () => setSpeaking(false), setAudioSource)
  }

  return (
    <Animated.View
      style={[
        styles.root,
        isUser ? styles.userRod : styles.assistant,
        gutter != null && { marginLeft: gutter, marginRight: gutter },
        gutter != null && isUser && { marginTop: 12, marginBottom: 21, maxWidth: Math.max(0, width - gutter * 2) * 0.88 },
        { opacity: enter, transform: [{ scale: enterScale }] }
      ]}
    >
      {/* Jarvis' egne filer hører til BESKEDEN — ikke til tråden, og de står
          OVER teksten. Det er samme rækkefølge som desk: dér lander
          billedblokken i svaret i den orden den kom, altså før den afsluttende
          tekst, og hele pointen med at sende den live er at den står hvor den
          blev lavet.

          De lå under teksten indtil 27/9-2026 om aftenen (8b36e9e84). Det var
          rigtigt dengang, hvor billedet FØRST fandtes når turen var slut — så
          var det en efterskrift. Nu kommer det midt i strømmen, og så er det
          svaret man læser bagefter. Bjørn bad om de to flader ens. */}
      {!isUser && vedh ? (
        <View style={styles.vedhaeftningOver}>
          <MessageAttachments items={vedh} side="left" kantlos />
        </View>
      ) : null}

      {isUser ? (
        <Pressable
          testID="msg-user-bubble"
          onPress={skiftHandlinger}
          accessibilityLabel="Tryk for at vise handlinger"
          style={styles.user}
        >
          {markering ? (
            <View>
              <Text selectable style={styles.markeringText}>{message.content}</Text>
              <Pressable
                testID="msg-select-done"
                accessibilityRole="button"
                accessibilityLabel="Færdig med at markere"
                onPress={() => setMarkering(false)}
                style={styles.markeringLuk}
              >
                <Text style={styles.markeringLukText}>Færdig</Text>
              </Pressable>
            </View>
          ) : (
            <NativePasteText text={message.content} config={config} style={styles.userText} />
          )}
        </Pressable>
      ) : markering ? (
        <View>
          <Text selectable style={styles.markeringText}>{message.content}</Text>
          <Pressable
            testID="msg-select-done"
            accessibilityRole="button"
            accessibilityLabel="Færdig med at markere"
            onPress={() => setMarkering(false)}
            style={styles.markeringLuk}
          >
            <Text style={styles.markeringLukText}>Færdig</Text>
          </Pressable>
        </View>
      ) : (
        // Tryk = vis/skjul handlinger. Hold inde = markér hele svaret. Den naturlige bevægelse skal gøre
        // det rigtige; menupunktet «Markér tekst» findes stadig som den synlige vej.
        <Pressable
          testID="msg-body"
          onPress={skiftHandlinger}
          onLongPress={() => setMarkering(true)}
          delayLongPress={350}
          accessibilityLabel="Tryk for at vise handlinger. Hold inde for at markere hele svaret"
        >
          {/* Samme blokstruktur-rettelse som desk: modellen skriver tit tabeller
              og overskrifter på én linje (19/9-2026, Bjørns tråd). */}
          <FladeFriskContext.Provider value={frisk}>
            <FladeAckKildeContext.Provider value={ackKilde}>
            <View>
              {ackSegmenter ? (
                ackSegmenter.map((segment, i) => {
                  const sidste = i === ackSegmenter.length - 1
                  if (segment.kind === 'flade') {
                    return (
                      <FladeAckContext.Provider key={i} value={segment.identitet}>
                        <FladeStreamingContext.Provider value={streaming && sidste}>
                          <FladeFence code={segment.code} language="jarvis-ui" />
                        </FladeStreamingContext.Provider>
                      </FladeAckContext.Provider>
                    )
                  }
                  // Tekstsegmenterne går den almindelige vej; kun det sidste
                  // segments sidste blok er levende under streaming.
                  const dele = streaming ? delIBlokke(segment.tekst) : [segment.tekst]
                  return dele.map((b, j) => (
                    <MarkdownBlok
                      key={`${i}-${j}`}
                      tekst={b}
                      stil={markdownStyles}
                      streaming={streaming && sidste && j === dele.length - 1}
                    />
                  ))
                })
              ) : (
                <FladeAckContext.Provider value={null}>{blokke.map((b, i) => <MarkdownBlok key={i} tekst={b} stil={markdownStyles} streaming={streaming && i === blokke.length - 1} />)}</FladeAckContext.Provider>
              )}
            </View>
            </FladeAckKildeContext.Provider>
          </FladeFriskContext.Provider>
        </Pressable>
      )}

      {isUser && jarvisReaction ? (
        <View style={styles.reactionRow}>
          <View accessibilityLabel={`Jarvis reagerede ${jarvisReaction}`} style={styles.reactionBadge}><Text style={styles.reactionBadgeText}>{jarvisReaction}</Text></View>
        </View>
      ) : null}

      {/* Som i desk (22/12-2026): «+» bor i HANDLINGSRÆKKEN under svaret, og den valgte emoji står som en pille nederst til
          højre (tryk skifter den). Kun hvor der ingen handlingsrække er — egne beskeder og skjulte handlinger — bærer
          reaktionsrækken selv «＋»-knappen. */}
      {onReaction && !streaming && (reaction || (!reaktionIRaekken && (!isUser || visHandlinger))) ? (
        <View style={styles.reactionRow}>
          {reaction ? (
            <Pressable
              testID="msg-reaction-badge"
              accessibilityRole="button"
              accessibilityLabel={`Din reaktion ${reaction}. Skift reaktion`}
              onPress={() => setReactionPickerOpen(true)}
              style={styles.reactionBadge}
            >
              <Text style={styles.reactionBadgeText}>{reaction}</Text>
            </Pressable>
          ) : null}
          {!reaction && !reaktionIRaekken && (!isUser || visHandlinger) ? (
            <Pressable
              testID="msg-reaction-open"
              accessibilityRole="button"
              accessibilityLabel="Tilføj reaktion"
              accessibilityState={{ expanded: reactionPickerOpen }}
              onPress={() => setReactionPickerOpen(true)}
              style={styles.reactionButton}
            >
              <Text style={styles.reactionButtonText}>＋</Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}

      {reactionPickerOpen && onReaction ? (
        <Modal transparent animationType="slide" visible onRequestClose={() => setReactionPickerOpen(false)}>
          <View style={styles.reactionModalBackdrop}>
            <Pressable style={StyleSheet.absoluteFill} onPress={() => setReactionPickerOpen(false)} accessibilityLabel="Luk emoji-vælger" />
            <View style={styles.reactionSheet}>
              <Text style={styles.reactionTitle}>Vælg reaktion</Text>
              <TextInput
                testID="msg-reaction-search"
                accessibilityLabel="Søg emoji"
                placeholder="Søg emoji"
                placeholderTextColor={tokens.color.fg3}
                value={reactionQuery}
                onChangeText={setReactionQuery}
                style={styles.reactionSearch}
              />
              <ScrollView keyboardShouldPersistTaps="handled">
                {REACTION_OPTIONS.filter(([emoji, label]) => !reactionQuery || `${emoji} ${label}`.toLowerCase().includes(reactionQuery.toLowerCase())).map(([emoji, label]) => (
                  <Pressable
                    key={emoji}
                    testID={`msg-reaction-${emoji}`}
                    accessibilityRole="button"
                    accessibilityLabel={`Reager med ${label} ${emoji}`}
                    onPress={async () => {
                      const next = emoji === reaction ? '' : emoji
                      if (await onReaction(next) !== false) setReactionPickerOpen(false)
                    }}
                    style={styles.reactionChoice}
                  >
                    <Text style={styles.reactionEmoji}>{emoji}</Text><Text style={styles.reactionChoiceLabel}>{label}</Text>
                  </Pressable>
                ))}
                {reaction ? <Pressable testID="msg-reaction-remove" onPress={async () => {
                  if (await onReaction('') !== false) setReactionPickerOpen(false)
                }} style={styles.reactionChoice}><Text style={styles.reactionChoiceLabel}>Fjern reaktion</Text></Pressable> : null}
              </ScrollView>
            </View>
          </View>
        </Modal>
      ) : null}

      {sources.length ? (
        <View style={styles.sources}>
          <Text style={styles.sourcesLabel}>Kilder</Text>
          <View style={styles.sourceChips}>
            {sources.map((kilde) => (
              <Text
                key={kilde.url}
                style={styles.sourceChip}
                accessibilityRole="link"
                accessibilityLabel={`Åbn ${kilde.url}`}
                onPress={() => { void Linking.openURL(kilde.url) }}
              >
                {kilde.domaene}
              </Text>
            ))}
          </View>
        </View>
      ) : null}

      {/* Handlingsrække — KUN ikoner, og kun under assistentens svar.
          Målt i ChatGPT-appen: en vandret række lysegrå omrids-ikoner
          (kopiér, tommel op/ned, oplæsning, del, menu) uden tidsstempel.
          Tidsstemplet er fjernet bevidst: i referencen står der ingenting
          dér, og hver linje man IKKE skriver, er en linje mindre støj. */}
      {speaking && <Pressable onPress={readAloud} accessibilityRole="button" accessibilityLabel="Afbryd lyd">
        <Text style={{ color: tokens.color.accentText, fontSize: 13, paddingVertical: 8 }} accessibilityLiveRegion="polite">
          {audioSource ? providerTitle(audioSource) + ' · Stop oplæsning' : 'Henter stemmen…'}
        </Text>
      </Pressable>}
      {!streaming && !isUser && !hideActions && visHandlinger ? (
        <View style={styles.actions}>
          {/* Kopiér og tommelfingrene bor under «...» nu. Bjørn bad om det, og
              geometrien giver ham ret: seks ikoner i en række koster seks
              pladser, og de tre man bruger oftest er ikke dem der stod først.
              Det man vælger ÉN gang om måneden skal ikke have en fast plads. */}
          <Pressable accessibilityRole="button" accessibilityLabel={speaking ? 'Stop oplæsning' : 'Læs op'} hitSlop={10} onPress={readAloud}>
            {speaking ? (
              <Square size={ICON} color={tokens.color.fg2} strokeWidth={1.8} />
            ) : (
              <Volume2 size={ICON} color={tokens.color.fg2} strokeWidth={1.8} />
            )}
          </Pressable>
          <Pressable accessibilityLabel="Del" hitSlop={10} onPress={share}>
            <Share2 size={ICON} color={tokens.color.fg2} strokeWidth={1.8} />
          </Pressable>
          {reaktionIRaekken ? (
            <Pressable
              testID="msg-reaction-open"
              accessibilityRole="button"
              accessibilityLabel={reaction ? 'Skift reaktion' : 'Tilføj reaktion'}
              accessibilityState={{ expanded: reactionPickerOpen }}
              hitSlop={10}
              onPress={() => setReactionPickerOpen(true)}
            >
              <Plus size={ICON} color={tokens.color.fg2} strokeWidth={1.8} />
            </Pressable>
          ) : null}
          <Pressable
            accessibilityLabel="Flere handlinger"
            hitSlop={10}
            // Menuen aabner ALTID nu. Foer aabnede den kun hvis der var et
            // fastgoer- eller hukommelses-kald med, og ellers kaldte knappen
            // onRegenerate direkte — saa «Markér tekst», som ikke afhaenger af
            // nogen prop, ville vaere uopnaaelig netop dér.
            onPress={() => setMenuOpen(true)}
          >
            <MoreHorizontal size={ICON} color={tokens.color.fg2} strokeWidth={1.8} />
          </Pressable>
        </View>
      ) : null}

      {menuOpen ? (
        <Modal visible transparent animationType="fade" onRequestClose={() => setMenuOpen(false)}>
          <Pressable style={styles.menuBackdrop} onPress={() => setMenuOpen(false)} accessibilityLabel="Luk" />
          <View style={styles.menuSheet}>
            <Pressable
              testID="msg-copy"
              accessibilityRole="button"
              accessibilityLabel="Kopiér"
              onPress={() => { setMenuOpen(false); void copy() }}
              style={styles.menuRow}
            >
              {copied
                ? <Check size={18} color={tokens.color.fg2} strokeWidth={1.8} />
                : <Copy size={18} color={tokens.color.fg2} strokeWidth={1.8} />}
              <Text style={styles.menuText}>Kopiér</Text>
            </Pressable>
            <Pressable
              testID="msg-vote-up"
              accessibilityRole="button"
              accessibilityLabel="God besvarelse"
              onPress={() => stem('up')}
              style={styles.menuRow}
            >
              <ThumbsUp
                size={18}
                color={vote === 'up' ? tokens.color.accent : tokens.color.fg2}
                strokeWidth={1.8}
              />
              <Text style={styles.menuText}>
                {vote === 'up' ? 'God besvarelse ✓' : 'God besvarelse'}
              </Text>
            </Pressable>
            <Pressable
              testID="msg-vote-down"
              accessibilityRole="button"
              accessibilityLabel="Dårlig besvarelse"
              onPress={() => stem('down')}
              style={styles.menuRow}
            >
              <ThumbsDown
                size={18}
                color={vote === 'down' ? tokens.color.error : tokens.color.fg2}
                strokeWidth={1.8}
              />
              <Text style={styles.menuText}>
                {vote === 'down' ? 'Dårlig besvarelse ✓' : 'Dårlig besvarelse'}
              </Text>
            </Pressable>
            {onTogglePin ? (
              <Pressable
                testID="msg-toggle-pin"
                accessibilityRole="button"
                accessibilityLabel={pinned ? 'Fjern fastgørelse' : 'Fastgør besked'}
                onPress={() => { setMenuOpen(false); onTogglePin() }}
                style={styles.menuRow}
              >
                {pinned
                  ? <PinOff size={18} color={tokens.color.fg2} strokeWidth={1.8} />
                  : <Pin size={18} color={tokens.color.fg2} strokeWidth={1.8} />}
                <Text style={styles.menuText}>{pinned ? 'Fjern fastgørelse' : 'Fastgør besked'}</Text>
              </Pressable>
            ) : null}
            {onSaveMemory ? (
              <Pressable
                testID="msg-save-memory"
                accessibilityRole="button"
                accessibilityLabel="Brug som hukommelse"
                onPress={() => { setMenuOpen(false); onSaveMemory() }}
                style={styles.menuRow}
              >
                <Brain size={18} color={tokens.color.fg2} strokeWidth={1.8} />
                <Text style={styles.menuText}>Brug som hukommelse</Text>
              </Pressable>
            ) : null}
            <Pressable
              testID="msg-select-text"
              accessibilityRole="button"
              accessibilityLabel="Markér tekst"
              onPress={() => { setMenuOpen(false); setMarkering(true) }}
              style={styles.menuRow}
            >
              <TextCursorInput size={18} color={tokens.color.fg2} strokeWidth={1.8} />
              <Text style={styles.menuText}>Markér tekst</Text>
            </Pressable>
            {onRegenerate ? (
              <Pressable
                testID="msg-regenerate"
                accessibilityRole="button"
                accessibilityLabel="Send igen"
                onPress={() => { setMenuOpen(false); onRegenerate() }}
                style={styles.menuRow}
              >
                <RotateCw size={18} color={tokens.color.fg2} strokeWidth={1.8} />
                <Text style={styles.menuText}>Send igen</Text>
              </Pressable>
            ) : null}
          </View>
        </Modal>
      ) : null}
      {!streaming && isUser && (onResend || onRewind) && visHandlinger ? (
        <View style={styles.userActions}>
          {onRewind ? (
            <Pressable
              testID="msg-rewind"
              accessibilityLabel="Spol tilbage hertil"
              hitSlop={10}
              onPress={onRewind}
            >
              <History size={ICON} color={tokens.color.fg2} strokeWidth={1.8} />
            </Pressable>
          ) : null}
          {onResend ? (
            <Pressable
              accessibilityLabel="Send igen"
              hitSlop={10}
              onPress={() => onResend(message.content)}
            >
              <RotateCw size={ICON} color={tokens.color.fg2} strokeWidth={1.8} />
            </Pressable>
          ) : null}
        </View>
      ) : null}
    </Animated.View>
  )
})

/**
 * Boble-geometrien er målt i ChatGPT-appen på enheden 2026-09-02.
 *
 * Den vigtigste enkeltdetalje: ASSISTENTEN HAR INGEN BOBLE. Svaret står som
 * ren tekst på den sorte flade, venstrejusteret, med luft omkring. Kun
 * brugerens besked får en boble — dyb grøn (#14402F), højrejusteret, fuldt
 * afrundet, og aldrig bredere end ~80 % af skærmen.
 *
 * Det er dét der giver ChatGPT-tråden sin ro: én talende part fylder fladen,
 * den anden markerer sig kort. To bobler over for hinanden ville støje.
 */
/** Handlingsrækkens ikoner. Bjørn bad om et nummer mindre end de målte 19. */
const ICON = 17

const makestyles = (tokens: Theme) => StyleSheet.create({
  menuBackdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.45)' },
  reactionRow: { flexDirection: 'row', alignSelf: 'flex-end', alignItems: 'center', gap: 6, marginTop: -4, marginBottom: 4 },
  // Pillen fra desk (`.msg-reaction-cloud`): 36 × 26, tynd kant, afrundet.
  reactionBadge: { minWidth: 36, height: 26, alignItems: 'center', justifyContent: 'center', borderRadius: 13, borderWidth: 1, borderColor: tokens.color.line, backgroundColor: tokens.color.bg2 },
  reactionBadgeText: { fontSize: 15, lineHeight: 18 },
  reactionButton: { minWidth: 32, minHeight: 30, alignItems: 'center', justifyContent: 'center', borderRadius: 16, borderWidth: 1, borderColor: tokens.color.line, backgroundColor: tokens.color.bg2 },
  reactionButtonText: { color: tokens.color.fg1, fontSize: 17 },
  reactionModalBackdrop: { flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(0,0,0,0.48)' },
  reactionSheet: { maxHeight: '72%', backgroundColor: tokens.color.bg1, borderTopLeftRadius: 20, borderTopRightRadius: 20, paddingHorizontal: 18, paddingTop: 16, paddingBottom: 24 },
  reactionTitle: { color: tokens.color.fg1, fontSize: 17, fontWeight: '700', marginBottom: 10 },
  reactionSearch: { color: tokens.color.fg1, borderColor: tokens.color.line, borderWidth: 1, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 9, marginBottom: 8 },
  reactionChoice: { flexDirection: 'row', alignItems: 'center', minHeight: 44, gap: 12, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: tokens.color.line },
  reactionEmoji: { fontSize: 24, width: 36, textAlign: 'center' },
  reactionChoiceLabel: { color: tokens.color.fg1, fontSize: 15 },
  menuSheet: {
    position: 'absolute', left: 0, right: 0, bottom: 0,
    backgroundColor: tokens.color.bg1, borderTopLeftRadius: 18, borderTopRightRadius: 18,
    paddingTop: 10, paddingBottom: 28, paddingHorizontal: 18
  },
  menuRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14 },
  menuText: { color: tokens.color.fg1, fontSize: 15.5 },
  root: {
    marginHorizontal: tokens.spacing.lg,
    marginVertical: tokens.spacing.sm,
    paddingHorizontal: 0,
    paddingVertical: 0
  },
  assistant: {
    marginVertical: 4,
    marginRight: 0,
    backgroundColor: 'transparent'
  },
  // Yderste beholder til brugerens besked: ingen flade, så handlingsrækken kan ligge UDEN FOR boblen.
  userRod: {
    alignSelf: 'flex-end',
    maxWidth: '88%'
  },
  user: {
    alignSelf: 'flex-end',
    backgroundColor: '#14483e',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderRadius: 21,
    borderBottomRightRadius: 5
  },
  userText: { color: '#f2f6f5', fontSize: 16, lineHeight: 24 },
  actions: {
    flexDirection: 'row',
    gap: 26,
    marginTop: tokens.spacing.md
  },
  sources: { marginTop: tokens.spacing.sm, gap: tokens.spacing.xs },
  // Afstanden mellem Jarvis' eget billede og svaret under det.
  // `MessageAttachments` får `kantlos`, så afstanden sættes ÉT sted — her —
  // og ikke to.
  vedhaeftningOver: { marginBottom: tokens.spacing.md },
  sourcesLabel: { color: tokens.color.fg3, fontSize: 11, fontWeight: '800', textTransform: 'uppercase' },
  sourceChips: { flexDirection: 'row', flexWrap: 'wrap', gap: tokens.spacing.xs },
  // Markerings-tilstand: rå tekst, monospace, indrykning bevaret. Den tegnede
  // markdown-visning er til at LÆSE; den her er til at tage fat i.
  markeringText: {
    color: tokens.color.fg1,
    fontFamily: MONO,
    fontSize: 13.5,
    lineHeight: 20
  },
  markeringLuk: {
    alignSelf: 'flex-start',
    marginTop: tokens.spacing.sm,
    paddingVertical: 4,
    paddingHorizontal: 10,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: tokens.color.line
  },
  markeringLukText: { color: tokens.color.fg2, fontSize: 12, fontWeight: '700' },
  sourceChip: {
    color: tokens.color.accentText,
    fontSize: 12,
    fontWeight: '700',
    backgroundColor: tokens.color.accentGhost,
    borderRadius: tokens.radius.pill,
    paddingHorizontal: tokens.spacing.sm,
    paddingVertical: 4,
    overflow: 'hidden'
  },
  userActions: {
    flexDirection: 'row',
    alignSelf: 'flex-end',
    gap: tokens.spacing.lg,
    marginTop: tokens.spacing.xs
  },
  icon: { color: tokens.color.fg2, fontSize: 18 }

})

// Fuld mørk-tema markdown-styling. Uden dette defaulter kode-blokke til lys
// baggrund (= hvid boks med næsten-hvid tekst) og afsnit klistrer sammen.
const makemarkdownStyles = (tokens: Theme) => StyleSheet.create({
  // `body` bliver en View i react-native-markdown-display og kan ikke give
  // linjehøjde videre til Text. Det er textgroup, der faktisk ombryder prosa.
  body: {},
  textgroup: { color: tokens.color.fg1, fontSize: 16, lineHeight: 25, includeFontPadding: false },
  paragraph: { marginTop: 0, marginBottom: 6 },
  text: { color: tokens.color.fg1 },
  strong: { color: tokens.color.fg1, fontWeight: '700' },
  em: { fontStyle: 'italic' },
  link: { color: tokens.color.accentText, textDecorationLine: 'underline' },
  heading1: { color: tokens.color.fg1, fontSize: 22, fontWeight: '700', marginTop: tokens.spacing.sm, marginBottom: tokens.spacing.xs },
  heading2: { color: tokens.color.fg1, fontSize: 19, fontWeight: '700', marginTop: tokens.spacing.sm, marginBottom: tokens.spacing.xs },
  heading3: { color: tokens.color.fg1, fontSize: 17, fontWeight: '700', marginTop: tokens.spacing.sm, marginBottom: tokens.spacing.xs },
  bullet_list: { marginBottom: tokens.spacing.sm },
  ordered_list: { marginBottom: tokens.spacing.sm },
  list_item: { marginBottom: tokens.spacing.xs },
  bullet_list_icon: { color: tokens.color.accentText },
  ordered_list_icon: { color: tokens.color.accentText },
  code_inline: {
    backgroundColor: tokens.color.codeBg,
    color: tokens.color.accentText,
    fontFamily: MONO,
    fontSize: 14,
    borderRadius: tokens.radius.sm,
    paddingHorizontal: 4,
    paddingVertical: 1
  },
  code_block: {
    backgroundColor: tokens.color.codeBg,
    color: tokens.color.fg1,
    fontFamily: MONO,
    fontSize: 14,
    borderRadius: tokens.radius.md,
    borderColor: tokens.color.line,
    borderWidth: 1,
    padding: tokens.spacing.md,
    marginBottom: tokens.spacing.sm
  },
  fence: {
    backgroundColor: tokens.color.codeBg,
    color: tokens.color.fg1,
    fontFamily: MONO,
    fontSize: 14,
    borderRadius: tokens.radius.md,
    borderColor: tokens.color.line,
    borderWidth: 1,
    padding: tokens.spacing.md,
    marginBottom: tokens.spacing.sm
  },
  blockquote: {
    backgroundColor: tokens.color.bg2,
    borderLeftColor: tokens.color.accent,
    borderLeftWidth: 3,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.xs,
    marginBottom: tokens.spacing.sm
  },
  hr: { backgroundColor: tokens.color.line, height: 1, marginVertical: tokens.spacing.sm },
  table: { borderColor: 'transparent', borderWidth: 0, marginBottom: tokens.spacing.sm },
  // 24/10-2026 (Bjørns referencebillede): samme tabel-sprog som desk — ingen
  // rammer, ingen baggrund bag headeren, normalvægtig header og luft i
  // rækkerne. Desk måler 48 px rækkehøjde; her giver 12+20+12 = 44 px, som er
  // skalaens nærmeste trin (xs=4, sm=8, md=12, lg=16) og passer på en smal
  // skærm. Headeren er lys som cellerne, ikke fed — fed tekst fik tabellen til
  // at signalere «rapport».
  thead: { backgroundColor: 'transparent' },
  th: {
    color: tokens.color.fg1,
    paddingVertical: tokens.spacing.md,
    paddingHorizontal: tokens.spacing.md,
    fontWeight: '500'
  },
  td: {
    color: tokens.color.fg1,
    paddingVertical: tokens.spacing.md,
    paddingHorizontal: tokens.spacing.md
  },
  tr: { borderColor: tokens.color.line, borderBottomWidth: 1 }
})

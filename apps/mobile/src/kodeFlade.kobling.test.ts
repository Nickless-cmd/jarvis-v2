import { readFileSync } from 'fs'
import { join } from 'path'

/**
 * Er ringen, menuen og code-fladen FAKTISK koblet på?
 *
 * Hver komponent er prøvet for sig, og hver af dem består. Det beviser at de
 * virker når nogen kalder dem — ikke at nogen gør det. Det hul har kostet
 * dyrt nok i denne kodebase til at fortjene en test: `expire_stale`,
 * `record_action`, `prune`, skill-matcheren. Mekanismen fandtes hver gang;
 * kalderen manglede.
 *
 * Testen læser kilden frem for at rendere App, fordi App trækker push,
 * presence, opdateringstjek og tre udbydere med sig. En test der skal mocke
 * halve appen for at måle én prop bliver slukket næste gang den er i vejen.
 */
const kilde = (sti: string) => readFileSync(join(__dirname, sti), 'utf8')
const chatMedLivscyklus = () => {
  const screen = kilde('screens/ChatScreen.tsx')
  expect(screen).toMatch(/useChatLifecycle\(\{[\s\S]*?sessions, stream, routeIntent/)
  return screen + kilde('screens/useChatLifecycle.ts')
}

it('App fører kontekst-tallet OP i headerens ring', () => {
  const app = kilde('App.tsx')
  expect(app).toMatch(/kontekst=\{/)
  // ... og tallet skal komme fra ChatScreen, ikke fra ingenting.
  expect(app).toMatch(/onKontekst=\{setKontekst\}/)
})

it('App tegner tre-prik menuen og giver headeren en vej til den', () => {
  const app = kilde('App.tsx')
  expect(app).toMatch(/<TopBarMenu/)
  expect(app).toMatch(/onMereMenu=\{/)
})

it('opdatér virker stadig — den bor bare i menuen nu', () => {
  // Flytningen maa ikke have kappet forbindelsen til syncSignal.
  const app = kilde('App.tsx')
  const menu = app.slice(app.indexOf('<TopBarMenu'))
  expect(menu).toMatch(/onSync=\{[^}]*setSyncSignal/s)
})

it('code-fladen kan baade aabnes og forlades', () => {
  const app = kilde('App.tsx')
  expect(app).toContain('onSkiftFlade={setKodeTilstand}')
  // Alle skift går gennem ChatScreen, hvor vedhæftninger beskyttes.
  expect(app).not.toContain('onTilbageTilChat={() => setKodeTilstand(false)}')
  expect(kilde('companion/CompanionStage.tsx')).toContain("['Chat', 'Code']")
  expect(kilde('screens/ChatScreen.tsx')).toMatch(/mode=\{toCode=>\{\s*if \(pendingAttachments.length\)[\s\S]*?onSkiftFlade\?\.\(toCode\)/)
})

it('ChatScreen spørger faktisk serveren om kontekst-fyldet', () => {
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/getContextUsage\(config, sid\)/)
  // Og den melder det op. Et kald uden en modtager er ingen kobling.
  expect(cs).toMatch(/onKontekst\?\.\(brug\)/)
})

it('ChatScreen giver panelet flade-feltet', () => {
  const cs = chatMedLivscyklus()
  const panel = cs.slice(cs.indexOf('<SidePanel'))
  expect(panel).toMatch(/kodeTilstand=\{kodeTilstand\}/)
  expect(panel).toMatch(/onSkiftFlade=\{/)
})

it('komprimér-signalet når helt ud til serveren', () => {
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/compactSignal/)
  expect(cs).toMatch(/compactNow\(config, sessions\.activeId\)/)
})

it('en ny samtale i code-fladen faar BAADE desk\'s navn og arten', () => {
  // Navnet, saa den ser ens ud paa begge enheder. Arten, saa den ogsaa
  // HAVNER i code-listen - et navn alene er ikke en markoer.
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/sessions\.create\(config!, kodeTilstand \? 'Kode-session' : 'Ny samtale', art, \.\.\.activate\)/)
})

it('ALLE veje til en ny samtale gaar gennem ÉN funktion der baerer arten', () => {
  // Bjørn 21/9-2026: «kode mode skal kun oprette ny samtale i kode mode og
  // chat i chat mode». Der var TRE veje: panelets knap, den FOERSTE besked og
  // en VEDHAEFTNING. Kun knappen sendte arten; de to stille veje faldt tilbage
  // til kind='chat' - saa en samtale startet fra kode-fladen havnede i
  // chat-listen uden at nogen havde valgt det. Nu er der én doer, og den
  // husker fladen.
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/const opretSession = [^\n]+\n\s*sessions\.create\(config!, kodeTilstand \? 'Kode-session' : 'Ny samtale', art, \.\.\.activate\)/)
  // De tre kaldesteder maa ikke oprette direkte laengere - de skal gennem doen.
  const direkte = cs.match(/sessions\.create\(/g) || []
  expect(direkte.length).toBe(1)
  const gennemDoeren = cs.match(/opretSession\(/g) || []
  expect(gennemDoeren.length).toBeGreaterThanOrEqual(3)
})

it('Arbejde starter kun Cowork og viser vejen til delte Code-samtaler', () => {
  const ws = kilde('screens/WorkScreen.tsx')
  expect(ws).toContain("task.mode !== 'cowork'")
  expect(ws).toContain("createSession(config, 'Ny opgave', 'chat')")
  expect(ws).toContain("mode: 'cowork'")
  expect(kilde('components/NewWorkTaskSheet.tsx')).toContain('Remote Control')
})

it('ALLE fire hentninger spoerger om samme flade', () => {
  // Fire kaldesteder henter sessioner. Glemmer ét af dem arten, ville en
  // omdoebning i code-fladen hente chat-listen tilbage - og samtalen ville
  // se ud som om den forsvandt.
  const cs = chatMedLivscyklus()
  const kald = cs.match(/sessions\.refresh\(config[^)]*\)/g) || []
  expect(kald.length).toBeGreaterThanOrEqual(4)
  expect(kald.every((k) => k.includes('art'))).toBe(true)
})

it('et fladeskift henter listen OM', () => {
  // Uden det ville man staa i code-fladen med chat-listen foran sig.
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/forrigeArt\.current === art/)
  expect(cs).toMatch(/\}, \[art, config\]\)/)
})

it('ChatScreen henter git-tilstanden — og KUN i code-fladen', () => {
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/getGitStatus\(config, ws\.kind, ws\.root\)/)
  // Et subprocess-kald pr. opslag skal ikke koere i chat, hvor tallet
  // hverken vises eller er relevant.
  expect(cs).toMatch(/if \(!config \|\| !kodeTilstand\) \{ setGit\(null\); return \}/)
})

it('fladen bestemmer mode — ikke «Fuld adgang»-kontakten alene', () => {
  // Målt 24/9-2026 på Bjørns samtale `chat-aa57a6d2…`: kind='code' i
  // databasen, workspace bundet til repoet — og alligevel `mode=chat` på hver
  // besked, fordi mode kom fra `vaerktoejer` (standard 'samtale') og ikke fra
  // fladen. Broen afviste skærmbilledet og hele computer-use-gruppen i en
  // samtale der ellers VAR code.
  //
  // Vagten matcher kilden, fordi koblingen ER i kilden: BEGGE send-veje skal
  // give fladen med. Glemmer én af dem (offline-outbox'en er den stille), kan
  // den sende chat i en code-samtale — og fejlen er usynlig i UI'et.
  const cs = chatMedLivscyklus()
  const kald = cs.match(/tilStreamFelter\(chatCfg[^)]*\)/g) || []
  expect(kald.length).toBeGreaterThanOrEqual(2)
  expect(kald.every((k) => k.includes('kodeTilstand'))).toBe(true)
})

it('der er INGEN diff-badge over komponisten laengere', () => {
  // Bjoern: «i stedet for badge over composer skal +xx -xx flyttes til de
  // inline tool resultater». Tallene bor nu dér hvor arbejdet staar.
  const cs = chatMedLivscyklus()
  expect(cs).not.toMatch(/DiffBadge/)
})

it('code-headeren faar titel og git meldt OP', () => {
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/onKodeKontekst\?\.\(\{ titel: aktivTitel, git \}\)/)
  const app = kilde('App.tsx')
  expect(app).toMatch(/onKodeKontekst=\{setKodeKontekst\}/)
  expect(app).toMatch(/kodeTitel=\{kodeKontekst\.titel\}/)
  expect(app).toMatch(/git=\{kodeKontekst\.git\}/)
})

it('billed-feltet aabner DENNE samtales billeder', () => {
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/onOpenBilleder=\{/)
  expect(cs).toMatch(/<BillederScreen\s+sessionId=\{sessions\.activeId \?\? ''\}/)
})

it('fladen gendannes FOER sessionen', () => {
  // Saetter man sessionen foerst, staar man et oejeblik i chat-fladen med en
  // code-samtale og en chat-liste - praecis den modstrid Bjoern beskrev.
  const cs = chatMedLivscyklus()
  // Ankeret er `loadLastSession(` — ikke `loadLastSession()`: 18/10-2026 fik
  // kaldet et argument (fladen hvis spor skal læses), og et anker der kræver
  // den tomme parentes fældede testen på en ændring der var rigtig. Det er
  // RÆKKEFØLGEN der er pointen, ikke signaturen.
  const start = cs.indexOf('loadLastSession(')
  const blok = cs.slice(start, start + 700)
  expect(start).toBeGreaterThan(-1)
  expect(blok.indexOf('onSkiftFlade?.(plads.kode)')).toBeLessThan(blok.indexOf('sessions.select'))
})

it('fladeskiftet tager den rigtige samtale med — ikke den man kom fra', () => {
  // Bjørn 18/10-2026: «hvis jeg skifter fra code mode til chat mode skifter
  // chatview ikk til enten den sidste aktive session i chat mode eller ny chat
  // skærmen». Effekten hentede kun listen; `activeId` stod urørt.
  const cs = chatMedLivscyklus()
  const start = cs.indexOf('const forrigeArt = useRef(art)')
  expect(start).toBeGreaterThan(-1)
  const blok = cs.slice(start, cs.indexOf('}, [art, config])', start))
  expect(blok).toContain("saveLastSession(forladt, forrige === 'code')")
  expect(blok).toContain("loadLastSession(art === 'code')")
  expect(blok).toContain('sessions.newChat(true)')
  // The detail GET authorizes the target. An old untyped ID still needs list membership.
  expect(blok).toContain('sessions.select(config, plads.id, false, art)')
  expect(blok).toContain('liste.find(s => s.id === plads.id)')
  expect(blok.indexOf('const opening =')).toBeLessThan(blok.indexOf('await sessions.refresh'))
  expect(cs).not.toContain('if (!changing) onSkiftFlade?.(toCode)')
})

it('samtalens art spoerges KUN naar fladen er uvist', () => {
  // Er fladen gemt, er den brugerens eget valg. Skifter man bevidst til chat
  // med en code-samtale aaben og lukker appen, skal den aabne i chat igen -
  // ikke hoppe tilbage til code.
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/if \(plads\.kode === null\) onSkiftFlade\?\.\(s\.kind === 'code'\)/)
  // ... og en gemt flade saettes uden at spoerge.
  expect(cs).toMatch(/if \(plads\.kode !== null && plads\.kode !== kodeTilstand\) onSkiftFlade\?\.\(plads\.kode\)/)
})

it('fladen gemmes ogsaa naar man skifter UDEN at skifte samtale', () => {
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/saveLastSession\(sessions\.activeId, kodeTilstand\)/)
  expect(cs).toMatch(/\}, \[sessions\.activeId, kodeTilstand\]\)/)
})

it('git-tilstanden pulser HURTIGERE mens der streames', () => {
  // Bjoern: badgen skal vises «fra foerste aendring». Arbejdstraeet aendrer
  // sig praecis mens han arbejder og naesten aldrig ellers, saa en fast puls
  // er enten for langsom eller for dyr.
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/setInterval\(hent, arbejder \? 4_000 : 20_000\)/)
})

it('og henter ÉN gang til naar streamen slutter', () => {
  // Det sidste vaerktoejskald kan skrive efter det sidste tick. Hentningen
  // kommer af at `arbejder` staar i afhaengighederne.
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/\}, \[config, kodeTilstand, arbejder, ws\.kind, ws\.root, changing, !!companion\]\)/)
})

it('kontekst-ringen vises KUN i code-fladen', () => {
  // Ringen advarer om at samtalen naermer sig en komprimering - noget man
  // handler paa naar man arbejder, og stoej naar man bare snakker.
  const app = kilde('App.tsx')
  expect(app).toMatch(/kontekst=\{mode === 'snak' && kodeTilstand \? kontekst : null\}/)
  // ... og saa skal den heller ikke HENTES i chat.
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/if \(!config \|\| !sid \|\| !kodeTilstand \|\| changing \|\| sessions\.activeSession\?\.kind === 'chat'\) \{ onKontekst\?\.\(null\); return \}/)
})

it('titlen i headeren AABNER workspace-vaelgeren', () => {
  const app = kilde('App.tsx')
  expect(app).toMatch(/onTrykTitel=\{\(\) => setWorkspaceSignal/)
  expect(app).toMatch(/workspaceSignal=\{workspaceSignal\}/)
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/if \(workspaceSignal > 0\) setWsAaben\(true\)/)
  expect(cs).toMatch(/<WorkspacePicker/)
})

it('et valg gemmes PAA sessionen, ikke kun lokalt', () => {
  // Ellers ville det vaere glemt naeste gang appen aabnede - og desk ville
  // aldrig faa det at vide.
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/saetSessionWorkspace\(config, sessions\.activeId, kind, root\)/)
})

it('sessionens eget workspace vinder ved gendannelse', () => {
  // Uden det ville headeren vise «repo» for en samtale der i virkeligheden
  // koerer paa Bjoerns egen computer.
  const cs = chatMedLivscyklus()
  expect(cs).toMatch(/setWs\(\{ kind: s\.workspace_kind, root: s\.workspace_root \}\)/)
})

it('OGSAA afsluttede runs kan aabnes', () => {
  // Foer fik kun de aktive `onOpen`, saa et faerdigt run var en blindgyde -
  // og det er praecis dem man vil kigge paa bagefter. Nu renderes alle
  // grupper (venter/kører/fejlede/afsluttet) gennem samme kort med
  // `onOpen` ubetinget — kun styre/stop er betinget af gruppen.
  const ws = kilde('screens/WorkScreen.tsx')
  expect(ws).toMatch(/grupper\.map\(\(g\) =>/)
  expect(ws).toMatch(/<WorkTaskCard[\s\S]*?onOpen=\{onOpen\}/)
  expect(ws).not.toMatch(/onOpen=\{g\.gruppe/)
})

it('resumeet staar FOER tidslinjen', () => {
  const t = kilde('screens/TaskThreadScreen.tsx')
  expect(t).toMatch(/<RunResumeCard resume=\{opsummerRun\(/)
  expect(t.indexOf('<RunResumeCard')).toBeLessThan(t.indexOf('steps.length === 0'))
})

it('baggrundsjobs sidder i tre-prik menuen — og bor i Arbejde', () => {
  // Det man vil vide om koerende jobs, vil man vide mens man arbejder.
  // Punktet er i menuen (kun code), men panelet bor i Arbejde-rummet:
  // foer aabnede det inde i Snak, saa samme arbejde fandtes to steder.
  const m = kilde('components/TopBarMenu.tsx')
  expect(m).toMatch(/\{kodeTilstand && onJobs \?/)
  const app = kilde('App.tsx')
  expect(app).toMatch(/onJobs=\{\(\) => \{[\s\S]*?setMode\('arbejde'\)[\s\S]*?setJobsSignal/)
  expect(app).toMatch(/jobsSignal=\{jobsSignal\}/)
  const ws = kilde('screens/WorkScreen.tsx')
  expect(ws).toMatch(/if \(jobsSignal > 0\) setJobsAaben\(true\)/)
  expect(ws).toMatch(/<JobsPanel/)
  // Og IKKE laengere i Snak.
  expect(chatMedLivscyklus()).not.toMatch(/<JobsPanel/)
})

it('koerende vaerktoejer staar INLINE i traaden, ikke som et kort ved siden af', () => {
  // Bjoern: «i stedet for at bruge dem der er inline i chatview». Foerste
  // udgave lavede en NY korttype over komponisten - en ting ved siden af den
  // der allerede fandtes.
  const r = kilde('lib/streamReducer.ts')
  expect(r).toMatch(/foreloebig: \{/)
  expect(r).not.toMatch(/liveSteps/)
  const cs = chatMedLivscyklus()
  expect(cs).not.toMatch(/LiveToolCard/)
  // ... og raekken bruger serverens EGEN etiket.
  const ml = kilde('components/messageRows.ts')
  expect(ml).toMatch(/r\.etiket \|\| describeTool\(/)
})

it('godkendelseskortet ryddes FOER kaldet afventes', () => {
  // /approve koerer vaerktoejet og svarer foerst naar det er faerdigt.
  const sc = readFileSync(join(__dirname, 'state/StreamContext.tsx'), 'utf8')
  // ÉN blok pr. funktion. Foerste udgave soegte i én blok der daekkede begge,
  // og maalte derfor godkend-ryddet mod afvis-kaldet.
  // Ankrene soeges FREM FRA foregaaende fund. `follow: (config` staar OGSAA i
  // interfacet oeverst i filen, saa et raat indexOf gav et anker FOER `deny`
  // og dermed en tom blok - og en tom blok bestaar ingen paastand om
  // raekkefoelge; den fejler paa -1 uden at sige hvorfor.
  const iG = sc.indexOf('approve: async')
  const iA = sc.indexOf('deny: async', iG)
  const godkend = sc.slice(iG, iA)
  const afvis = sc.slice(iA, sc.indexOf('follow: (config', iA))
  expect(godkend.indexOf('setApproval(null)')).toBeLessThan(godkend.indexOf('await approveTool'))
  expect(afvis.indexOf('setApproval(null)')).toBeLessThan(afvis.indexOf('await denyTool'))
})

it('linjetallene kommer fra KALDET, ikke fra et faelles arbejdstrae', () => {
  // Den gamle badge maalte serverens repo, som er FAELLES - enhver bruger
  // kunne dermed se hvad ANDRE havde liggende uafsluttet. Tallene pr. kald
  // kan kun vise hvad DETTE kald gjorde, saa problemet kan ikke opstaa igen.
  const ml = kilde('components/messageRows.ts')
  expect(ml).toMatch(/diff: diffFraResultat\(b\.result\) \?\? toolDiff\(b\.name, b\.partialJson \|\| b\.input\)/)
  const g = kilde('components/InlineToolGroup.tsx')
  expect(g).toMatch(/summerDiff\(items\)/)
})

it('linjetallene pr. vaerktoejskald er MAALT, med argumenterne som faldback', () => {
  // 14/9: serveren maaler nu. Gaettet beholdes fordi et koerende kald ikke
  // HAR et resultat endnu — uden det ville linjen staa tom under arbejdet.
  const ml = kilde('components/messageRows.ts')
  expect(ml).toMatch(/diffFraResultat\(b\.result\)/)
  // `partialJson` FOER `input`: under streaming ligger argumenterne i strengen,
  // og uden den raekkefoelge manglede «+12 −4» netop paa edit-runderne.
  expect(ml).toMatch(/toolDiff\(b\.name, b\.partialJson \|\| b\.input\)/)
  const g = kilde('components/InlineToolGroup.tsx')
  expect(g).toMatch(/item\.diff\.tilfoejet/)
  expect(g).toMatch(/item\.diff\.fjernet/)
})

it('tommelen SENDER faktisk — den er ikke laengere en lokal markering', () => {
  // Kommentaren i MessageBubble sagde det selv: «der er ingen feedback-kanal
  // til serveren endnu, og en knap der lader som om den sender noget, er
  // vaerre end ingen knap». Kanalen findes nu.
  const mb = kilde('components/MessageBubble.tsx')
  expect(mb).toMatch(/sendMessageFeedback\(config, message\.id, naeste \?\? ''\)/)
  // ... og tilstanden saettes FOER kaldet.
  const blok = mb.slice(mb.indexOf('const stem ='), mb.indexOf('const stem =') + 500)
  expect(blok.indexOf('setVote(naeste)')).toBeLessThan(blok.indexOf('sendMessageFeedback'))
})

it('taenkningen og vaerktoejerne OVERLEVER at streamen slutter', () => {
  // Foer blev der lagt en lokal besked med KUN teksten, og `blocks` blev
  // ryddet i samme aandedrag - saa taenkningen og vaerktoejsraekkerne
  // forsvandt i det sekund svaret var faerdigt.
  const sc = readFileSync(join(__dirname, 'state/StreamContext.tsx'), 'utf8')
  expect(sc).toMatch(/content_json: blocksToPersisted\(current\.blocks\)/)
})

it('kun den SIDSTE tankeraekke er i gang', () => {
  // Alt foer den er overhalet af noget der kom bagefter; det er selve beviset
  // for at den er faerdig. Foer pulsede de alle resten af streamen.
  const ml = kilde('components/messageRows.ts')
  expect(ml).toMatch(/if \(sidste\?\.kind === 'thinking'\) sidste\.live = true/)
})

it('lyset glider i BEGGE linjer — de er soeskende', () => {
  // Tool-linjen glitrer gennem LabelSkift (19/9-2026: Claude Desktops label-
  // skift), der selv bruger GlidendeTekst mens der arbejdes.
  expect(kilde('components/ThinkingSummary.tsx')).toMatch(/<GlidendeTekst/)
  expect(kilde('components/InlineToolGroup.tsx')).toMatch(/<LabelSkift/)
  expect(kilde('components/LabelSkift.tsx')).toMatch(/<GlidendeTekst/)
  for (const f of ['components/ThinkingSummary.tsx', 'components/InlineToolGroup.tsx']) {
    // ... og aandedrag-opaciteten er vaek.
    expect(kilde(f)).not.toMatch(/opacity: pulse/)
  }
})

// ─────────────────────────────────────────────────────────────────────────
// Runde-etiketten skal hele vejen ud (14/9-2026)
//
// Serveren regner den, streamen baerer den, reduceren gemmer den — og uden de
// to sidste led bliver den regnet, sendt og gemt uden nogensinde at naa
// skaermen. Det er husets hyppigste fejl, og den her kaede har fem led.
// ─────────────────────────────────────────────────────────────────────────
it('runde-etiketten naar hele vejen fra stream til skaerm', () => {
  // 1. navnet registreret — ellers leverer react-native-sse den ALDRIG
  expect(kilde('lib/streamClient.ts')).toMatch(/'tool_round_label'/)
  // 2. reduceren gemmer den paa tool-id
  expect(kilde('lib/streamReducer.ts')).toMatch(/case 'tool_round_label'/)
  // 3. skaermen giver kortet videre
  expect(kilde('screens/ChatScreen.tsx')).toMatch(/rundeEtiketter=\{stream\.state\.rundeEtiketter\}/)
  // 4. listen slaar op og sender den ind i gruppen
  expect(kilde('components/MessageList.tsx')).toMatch(/etiket=\{etik\}/)
  // 5. gruppen lader sætningen ERSTATTE den mekaniske tekst (Claude Desktop
  //    1:1, 19/9-2026 — før stod den som overskrift over linjen)
  const g = kilde('components/InlineToolGroup.tsx')
  expect(g).toMatch(/const tekst = etiket \? etiket : summary/)
  // 5b. 11/10-2026: linjen bærer nu ÉT felt med to tilstande — kommandoen mens
  //     kaldet kører, rundens sætning når forklaringen lander. Etiketten går
  //     stadig hele vejen ud, blot gennem `hoved`.
  expect(g).toMatch(/<LabelSkift tekst=\{hoved\}/)
  expect(g).not.toMatch(/tool-group-etiket/)
  // 6. den GEMTE vej: listen slår også op i beskedernes tool_use_summary-blokke
  expect(kilde('components/MessageList.tsx')).toMatch(/gemteEtiketter\(messages\)/)
})

// ─────────────────────────────────────────────────────────────────────────
// Tallene og etiketterne skal OVERLEVE streamen (14/9-2026)
//
// Bjoern: «+/- persister ikke efter streaming».
//
// Den gemte gren bygger allerede `live-tool`-raekker ud af beskedens blokke —
// den udelod bare `id` og `diff`. Derfor forsvandt BAADE linjetallene og
// runde-etiketterne i det oejeblik turen var faerdig: uden `id` kan etiketten
// ikke slaas op, og uden `diff` er der ingen tal at summere.
//
// Blokkene HAR det der skal til. `types.ts` siger det selv: «Har beskeden
// blokke, er de sandheden.»
// ─────────────────────────────────────────────────────────────────────────
it('den gemte visning baerer id og linjetal videre', () => {
  const ml = kilde('components/MessageList.tsx')
  // Ankeret er selve noeglen paa den gemte raekke; vinduet loeber FREM derfra.
  // Foerste udgave regnede 300 tegn BAGUD og landede i en helt anden gren —
  // en vagt der maaler det forkerte sted er lige saa blind som ingen vagt.
  const i = ml.indexOf('`${m.id}-t${bi}`')
  expect(i).toBeGreaterThan(0)
  // Vinduet loeber til raekkens EGEN slutning (`running: false`) i stedet for
  // et fast antal tegn. Et fast tal knækkede 30/9-2026, da raekken fik et felt
  // mere (`result`) og skubbede `diffFraResultat` ud over kanten — vagten
  // maalte saa det forkerte sted, praecis som den første udgave advarede om.
  const slut = ml.indexOf('running: false', i)
  const gemt = ml.slice(i, slut > i ? slut : i + 700)
  expect(gemt).toMatch(/id: b\.id/)
  expect(gemt).toMatch(/diffFraResultat\(b\.result\)/)
  expect(gemt).toMatch(/toolDiff\(/)
  // Raekken baerer ogsaa kaldets SVAR videre — ellers er folden tom for
  // indhold naar traaden genindlaeses fra disken (Bjørn 30/9-2026).
  expect(gemt).toMatch(/result: typeof b\.result === 'string'/)
})

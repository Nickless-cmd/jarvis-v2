import { apiFetch, type ApiConfig } from './api'

/**
 * Jarvis' flaggede sideopgaver (server: core.services.side_tasks, ruterne
 * /cowork/side-tasks). Serveren er eneste sandhed — desk holder ingen kopi
 * af status, den spørger bare igen.
 */
export interface SideTask {
  side_task_id: string
  title: string
  prompt: string
  tldr: string
  /** `completed`/`dismissed` optræder kun i `scope=all` — kortet viser de åbne. */
  status: 'pending' | 'queued' | 'activated' | 'running' | 'paused' | 'blocked' | 'failed' | 'completed' | 'dismissed'
  session_id: string
  created_at: string
  /** Sat når opgaven er SKJULT i chatkortet (8/10-2026). Opgaven er stadig
   *  ÅBEN — den vises bare ikke over samtalen. Modsat `dismissed`, som er
   *  terminal: skjult kan vises igen med `setSideTaskSkjult(…, false)`. */
  skjult_i_chat?: boolean
  /** Sat når opgaven er lukket. */
  resolved_at?: string
  /** Hvem der lukkede den — fx `desk`, `jarvis` eller `auto:stilstand 42min`. */
  lukket_af?: string
  /** BEVISET for en `completed`-lukning: hvad der faktisk blev gjort
   *  (16/10-2026). Serveren afviser en lukning uden det. */
  bevis?: string
  /** Grunden til en `dismissed`-lukning: hvorfor den ikke skal løses. */
  dismiss_reason?: string
  /** Samtalen der løser/løste opgaven. */
  arbejds_session?: string
  arbejds_run_id?: string
  agent_id?: string
  assignment_id?: string
  state_reason?: string
  current_step?: string
  last_progress_at?: string
  finding_key?: string
  evidence?: string
  /** Hvor meget opgaven må gøre af sig selv (25/10-2026). `none` = påmindelse. */
  autonomy_mode?: AutonomiMode
  /** 5–60 minutter — kun brugt når autonomi er slået til. */
  max_minutes?: number
  /** 3–40 værktøjskald — kun brugt når autonomi er slået til. */
  max_tool_calls?: number
  /** Sat når opgaven er redigeret efter oprettelsen. */
  redigeret_at?: string
}

export type SideTaskAfslutning = 'queued' | 'activated' | 'running' | 'paused' | 'blocked' | 'failed' | 'completed' | 'dismissed'

/**
 * Hvor meget opgaven må gøre af sig selv — hvis nogen giver den lov.
 *
 * `none` er en PÅMINDELSE: den står i køen og i Jarvis' prompt, men den kan
 * ikke starte et run. `inspect` må læse og måle. `local_write` må skrive
 * filer. Sidstnævnte er en autorisation, ikke en indstilling — derfor står
 * betydningen i UI'et og ikke kun værdien.
 */
export type AutonomiMode = 'none' | 'inspect' | 'local_write'

/** Felterne en sideopgave kan bære ud over titel og beskrivelse. */
export interface SideTaskRegler {
  tldr?: string
  autonomy_mode?: AutonomiMode
  /** 5–60 minutter. Serveren klemmer til grænsen. */
  max_minutes?: number
  /** 3–40 værktøjskald. Serveren klemmer til grænsen. */
  max_tool_calls?: number
  /** ISO-tidsstempel: opgaven må ikke tages op før da. Tom = straks. */
  not_before?: string
}

export async function getSideTasks(config: ApiConfig): Promise<SideTask[]> {
  const d = await apiFetch<{ side_tasks?: SideTask[] }>(config, '/cowork/side-tasks', { retries: 0 })
  return d.side_tasks ?? []
}

/**
 * ALLE opgaver, også de lukkede. Bjørn 3/10-2026: «desk har ikk noget panel der
 * viser opgaver der er flagged selv om jeg har trykket dem væk». Kortet i
 * chatten viser kun de åbne — så en lukket opgave forsvandt sporløst, og man
 * kunne ikke se forskel på «lukket» og «blev den nogensinde gemt?».
 */
export async function getAlleSideTasks(config: ApiConfig): Promise<SideTask[]> {
  const d = await apiFetch<{ side_tasks?: SideTask[] }>(
    config, '/cowork/side-tasks?scope=all', { retries: 0 },
  )
  return d.side_tasks ?? []
}

export async function setSideTaskStatus(
  config: ApiConfig,
  id: string,
  status: SideTaskAfslutning,
  opts: { session?: string; run_id?: string; bevis?: string; reason?: string } = {},
): Promise<void> {
  // `session` er samtalen der LØSER opgaven. Uden den kan serveren ikke knytte
  // turen til opgaven, og så er der ingen der kan lukke den (Bjørn 3/10: «måtte
  // jeg minde ham om at markere den flaggede opgave færdig»).
  //
  // `bevis`/`reason` (16/10-2026): serveren AFVISER en lukning uden sin grund —
  // `completed` kræver hvad der faktisk blev gjort, `dismissed` hvorfor den ikke
  // skal løses. Bjørn: «Krav ved completed — men dismissed med begrundelse er
  // altid en vej ud». Derfor er begge felter med her: uden dem virker knapperne
  // i panelet ikke, og en lukning ville igen kunne efterlade en MEMORY-sektion
  // der kalder afsluttet arbejde «stadig åben».
  const body: Record<string, string> = { status }
  if (opts.session) body.session = opts.session
  if (opts.run_id) body.run_id = opts.run_id
  if (opts.bevis) body.bevis = opts.bevis
  if (opts.reason) body.reason = opts.reason
  const r = await apiFetch<{ status?: string; error?: string; side_task_id?: string; new_status?: string }>(
    config, `/cowork/side-tasks/${encodeURIComponent(id)}/status`,
    { method: 'POST', body },
  )
  // Serveren svarer 200 med {status:'error'} for en ukendt eller allerede
  // afsluttet opgave. Det er en fejl for brugeren, ikke en succes.
  if (r?.status === 'error') throw new Error(r.error || 'Kunne ikke opdatere sideopgaven')
  if ((status === 'completed' || status === 'dismissed') &&
      (r?.status !== 'ok' || r.side_task_id !== id || r.new_status !== status)) {
    throw new Error('Lukningen kunne ikke bekræftes. Kontrollér opgavens status.')
  }
}

/**
 * Skjul (eller vis) en sideopgave i chatkortet — uden at lukke den.
 *
 * Bjørn 8/10-2026: «sørg for X'et ikk sletter dem men bare fjerner dem fra
 * chatview». Før kaldte krydset `setSideTaskStatus(…, 'dismissed')`, og det er
 * TERMINALT: opgaven kunne ikke genåbnes, og fire klik i et hjørne afskrev
 * fire opgaver permanent. Skjult er den bløde, reversible modsætning —
 * opgaven forbliver åben og står i panelet; den vises bare ikke i kortet.
 */
export async function setSideTaskSkjult(
  config: ApiConfig, id: string, skjult = true,
): Promise<void> {
  const r = await apiFetch<{ status?: string; error?: string }>(
    config, `/cowork/side-tasks/${encodeURIComponent(id)}/skjul`,
    { method: 'POST', body: { skjult } },
  )
  if (r?.status === 'error') throw new Error(r.error || 'Kunne ikke skjule sideopgaven')
}

/**
 * Opret en sideopgave fra Desk.
 *
 * Bjørn 15/10-2026: «jeg mangler et sted i desk jeg kan oprette side-opgaver
 * selv». Indtil nu kunne KUN Jarvis flagge en (`flag_side_task`), så en ting
 * han selv bemærkede midt i noget andet måtte igennem en samtale for at blive
 * skrevet ned — og det er præcis den omvej sideopgaven findes for at undgå.
 *
 * `title` og `prompt` er begge påkrævet; serveren svarer 400 hvis en mangler.
 * Returnerer opgavens id, så kalderen kan vise den nye opgave med det samme
 * i stedet for at vente på panelets 8-sekunders poll.
 */
export async function opretSideTask(
  config: ApiConfig, title: string, prompt: string, tldr = '',
  regler: SideTaskRegler = {},
): Promise<string> {
  const body: Record<string, unknown> = { title, prompt, ...regler }
  if (tldr) body.tldr = tldr
  // `none` er default i serveren — vi sender den ikke, saa en oprettelse uden
  // regler er byte-identisk med den gamle anmodning.
  if (regler.autonomy_mode === 'none') delete body.autonomy_mode
  const r = await apiFetch<{ status?: string; side_task_id?: string; error?: string }>(
    config, '/cowork/side-tasks',
    { method: 'POST', body: body as Record<string, string> },
  )
  if (r?.status !== 'ok' || !r.side_task_id) {
    throw new Error(r?.error || 'Kunne ikke oprette sideopgaven')
  }
  return r.side_task_id
}

/**
 * Redigér en sideopgave der endnu ikke er taget op.
 *
 * Bjørn 25/10-2026: «jeg har ikke mulighed for at redigere en eksisterende
 * opgave eller sætte regler eller autonomi». Foer denne fandtes kun opret og
 * luk — en tastefejl kostede en ny opgave og en gammel der skulle ryddes op.
 *
 * Serveren afviser med 409 naar opgaven er `activated` (et run laeser den lige
 * nu) og med 400 for ukendte felter. Begge bliver til en synlig fejl her; en
 * redigering der tavst ikke skete er vaerre end en der siger hvorfor.
 */
/**
 * Tildel en åben sideopgave til en agent.
 *
 * Serveren går gennem `agent_task_facade.execute`, som er den eneste vej der
 * bærer `side_task_id` videre til `kobl_agent`. Den booker samtidig en vækning
 * til Jarvis, så han ved at arbejdet er sat i gang — ikke kun at en kolonne i
 * en tabel blev sat.
 *
 * `session` er påkrævet: uden den kan vækningen ikke leveres tilbage til den
 * samtale opgaven kom fra, og så er beskeden tabt.
 */
export async function tildelAgent(
  config: ApiConfig, id: string, subagentType: string, model: string, session: string,
): Promise<{ agent_id: string; assignment_id: string; role: string; run_id: string }> {
  const r = await apiFetch<{
    status?: string; error?: string; agent_id?: string
    assignment_id?: string; role?: string; run_id?: string
  }>(
    config, `/cowork/side-tasks/${encodeURIComponent(id)}/tildel`,
    { method: 'POST', body: { subagent_type: subagentType, model, session } },
  )
  if (r?.status !== 'ok' || !r?.agent_id) {
    throw new Error(r?.error || 'Kunne ikke tildele opgaven til en agent')
  }
  return {
    agent_id: r.agent_id, assignment_id: r.assignment_id || '',
    role: r.role || subagentType, run_id: r.run_id || '',
  }
}

export async function opdaterSideTask(
  config: ApiConfig, id: string, aendringer: Partial<SideTaskRegler & {
    title: string; prompt: string;
  }>,
): Promise<void> {
  const r = await apiFetch<{ status?: string; error?: string }>(
    config, `/cowork/side-tasks/${encodeURIComponent(id)}/rediger`,
    { method: 'POST', body: aendringer as Record<string, string> },
  )
  if (r?.status !== 'ok') {
    throw new Error(r?.error || 'Kunne ikke redigere sideopgaven')
  }
}

/** Én kommentar i opgavens tråd — samme lager som Nexus-handlerne skriver til. */
export interface SideTaskKommentar {
  comment_id: string
  side_task_id: string
  principal_id: string
  body: string
  kind: string
  created_at: string
  reply_to?: string
}

/**
 * Kommentartråden på én sideopgave.
 *
 * Bjørn 6/12-2026: «side opgave modal som du bygget mangler mulighed for at
 * læse og redigere eller commentere på opgaven». Ruten har eksisteret siden
 * 3/12 — den blev skrevet af eksterne partnere gennem Nexus, men der fandtes
 * ingen flade hvor han kunne SE den. Dette er den flade.
 *
 * Lageret er det SAMME som Nexus skriver til: én tråd, én historik, uanset
 * hvem der skrev. En kommentar kan ikke ændre opgavens status eller mandat —
 * der findes ingen kodesti fra kommentar-tabellen til opgave-recorden.
 */
export async function getKommentarer(
  config: ApiConfig, id: string, limit = 100,
): Promise<SideTaskKommentar[]> {
  const r = await apiFetch<{ kommentarer?: SideTaskKommentar[]; error?: string }>(
    config, `/cowork/side-tasks/${encodeURIComponent(id)}/kommentarer?limit=${limit}`,
  )
  return Array.isArray(r?.kommentarer) ? r.kommentarer : []
}

/**
 * Skriv i tråden.
 *
 * `som` er kun de to kendte afsendere — serveren verificerer identiteten selv
 * og falder tilbage til den indloggede ejer for en ukendt værdi, så et felt i
 * payloaden kan ikke opfinde en principal.
 */
export async function sendKommentar(
  config: ApiConfig, id: string, body: string, som?: 'jarvis',
): Promise<SideTaskKommentar> {
  const r = await apiFetch<{ status?: string; kommentar?: SideTaskKommentar; error?: string }>(
    config, `/cowork/side-tasks/${encodeURIComponent(id)}/kommentarer`,
    { method: 'POST', body: som ? { body, som } : { body } },
  )
  if (r?.status !== 'ok' || !r?.kommentar) {
    throw new Error(r?.error || 'Kunne ikke skrive kommentaren')
  }
  return r.kommentar
}

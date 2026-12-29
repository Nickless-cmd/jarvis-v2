import { matchToolIndex } from './toolRoundMatch'
import { restoredPtc } from './observedPtc'
import { erKendtKatalogVersion } from './uiKatalog'
import type { ContentBlock } from './sseProtocol'

/** Folder kanoniske tool_result-blokke ind på deres tool_use (via tool_use_id) og
 *  fjerner tool_result-blokkene, så resultatet er den render-ContentBlock[] som
 *  MessageView allerede forstår.
 *
 *  Et tool_result UDEN match droppes ikke længere (18/9-2026). Det blev det
 *  stille, og så var der ingen måde at se at noget i beskeden ikke hang
 *  sammen. Nu bliver det sin egen blok, markeret `anomali: 'uden-kald'`, og
 *  står alene i tråden. */
export function foldToolResults(blocks: Array<Record<string, unknown>>, trustedCards = false): ContentBlock[] {
  const out: ContentBlock[] = []
  const idxById = new Map<string, number[]>()
  for (const b of blocks || []) {
    if (b.type === 'routine_pause_approval' && trustedCards
      && typeof b.approval_id === 'string' && /^rpa-[0-9a-f]{32}$/.test(b.approval_id)
      && b.revision === 1 && typeof b.name === 'string' && b.name.length > 0 && b.name.length <= 160) {
      out.push({ type: 'routine_pause_approval', approvalId: b.approval_id, revision: 1, name: b.name })
    } else if (b.type === 'registered_presentation' && trustedCards
      && typeof b.id === 'string' && /^card-[0-9a-f]{32}$/.test(b.id)
      && typeof b.name === 'string' && /^[a-z][a-z0-9_]{0,63}$/.test(b.name)
      && typeof b.label === 'string' && b.label.length > 0 && b.label.length <= 60
      // Kontroltegnene er hele pointen: etiketten maa ikke baere dem.
      // eslint-disable-next-line no-control-regex
      && b.label.trim() === b.label && !/[<>\u0000-\u001f]/.test(b.label)
      && typeof b.result === 'string' && b.result.length <= 4000) {
      if (!erKendtKatalogVersion(b.catalog_version)) {
        out.push({ type: 'text', text: b.result })
      } else {
        out.push({ type: 'tool_use', id: b.id, name: b.name, input: {}, status: 'done',
          result: b.result, registeredPresentation: true, presentationLabel: b.label })
      }
    } else if (b.type === 'tool_use') {
      const indices = idxById.get(String(b.id))
      if (indices) indices.push(out.length)
      else idxById.set(String(b.id), [out.length])
      out.push({ type: 'tool_use', id: String(b.id), name: String(b.name ?? ''), input: (b.input as Record<string, unknown>) ?? {}, status: 'running', ...(typeof b.round_key === 'string' && b.round_key ? { roundKey: b.round_key } : {}) })
    } else if (b.type === 'tool_result') {
      const id = String(b.tool_use_id ?? '')
      const at = matchToolIndex(out, id, b.round_key, idxById.get(id) ?? [])
      if (at == null) {
        out.push({
          type: 'tool_use',
          id: String(b.tool_use_id || `uden-kald-${out.length}`),
          name: String(b.name || 'ukendt værktøj'),
          input: {},
          status: b.status === 'error' || b.is_error ? 'error' : 'done',
          result: String(b.content ?? ''),
          anomali: 'uden-kald',
          ...(typeof b.round_key === 'string' && b.round_key ? { roundKey: b.round_key } : {}),
        })
        continue
      }
      const tu = out[at] as Extract<ContentBlock, { type: 'tool_use' }>
      const ptcChildren = tu.name === 'run_code' && tu.roundKey && b.round_key === tu.roundKey
        && b.tool_use_id === tu.id && !tu.ptcChildren ? restoredPtc(tu.id, b.ptc_children) : undefined
      const status = b.status === 'error' || b.is_error ? 'error' : 'done'
      // Serveren sender kun begyndelsen af et langt resultat (20/9-2026);
      // markeringen skal med, ellers tror kortet at det har det hele.
      out[at] = {
        ...tu, status, result: String(b.content ?? ''),
        ...(ptcChildren ? { ptcChildren } : {}),
        ...(b.truncated ? { resultAfkortet: true, resultTegnIAlt: Number(b.total_chars) || undefined } : {}),
      }
    } else if (b.type === 'tool_use_summary' && (String(b.summary ?? '').trim() || String(b.thinking_summary ?? '').trim())) {
      // Rundens sætning (19/9-2026). Før blev den kun streamet og var væk
      // efter en genindlæsning; nu gemmer serveren den, og den må ikke falde
      // ud her som en ukendt type.
      out.push({
        type: 'tool_use_summary',
        ...(typeof b.round_key === 'string' && b.round_key ? {roundKey: b.round_key} : {}),
        summary: String(b.summary ?? ''),
        // Tanke-resuméet gemmes af serveren og læses af `resumeerFraBlokke`.
        // Blev det ikke båret med her, forsvandt det ved genindlæsning.
        ...(typeof b.thinking_summary === 'string' && b.thinking_summary ? { thinking_summary: b.thinking_summary } : {}),
        preceding_tool_use_ids: Array.isArray(b.preceding_tool_use_ids)
          ? (b.preceding_tool_use_ids as unknown[]).map(String) : [],
      })
    } else if (b.type === 'text') {
      const phase = b.phase === 'commentary' || b.phase === 'final_answer'
        ? b.phase : undefined
      // Fladernes identitet følger blokken gennem genindlæsning.
      const fladeBindinger = Array.isArray(b.flade_bindinger)
        ? (b.flade_bindinger as Array<{ surface_id?: unknown; revision?: unknown }>).flatMap((f) =>
          typeof f?.surface_id === 'string' && typeof f.revision === 'number'
            ? [{ surfaceId: f.surface_id, revision: f.revision }] : [])
        : []
      out.push({ type: 'text', text: String(b.text ?? ''), ...(phase ? { phase } : {}),
        ...(fladeBindinger.length ? { fladeBindinger } : {}),
        ...(b.delivery === 'terminal' ? { delivery: 'terminal' } : {}),
        ...(b.code_answer_start === true ? { code_answer_start: true } : {}),
        ...(b.code_answer_protocol === 1 ? { code_answer_protocol: 1 } : {}),
        // Blokkens identitet fra produktionskæden (`blok_id`, stemplet af serveren ved
        // fødslen og gemt på blokken). Uden den får en genindlæst blok en nøgle der er
        // bygget på plads, og en rettelse kan ikke adressere den.
        ...(typeof b.blok_id === 'string' && b.blok_id ? { blokId: b.blok_id } : {}),
        ...(typeof b.round_key === 'string' && b.round_key ? { roundKey: b.round_key } : {}) })
    } else if (b.type === 'thinking') {
      // Gemte tanke-blokke hedder `text`, ikke `thinking` (visible_turn_blocks).
      // Kun `thinking` blev læst, så en tanke var ALTID tom efter reload.
      out.push({
        type: 'thinking',
        thinking: String(b.thinking ?? b.text ?? ''),
        ...(typeof b.seconds === 'number' ? { seconds: b.seconds } : {}),
        ...(typeof b.round_key === 'string' && b.round_key ? { roundKey: b.round_key } : {}),
      })
    } else if (b.type === 'skill_surface' && Array.isArray(b.matches)) {
      // Skills runtimen lagde i prompten (gemt først i turen).
      const matches = (b.matches as unknown[]).flatMap((m) => {
        const mm = m as { name?: unknown; score?: unknown; primary?: unknown }
        return typeof mm?.name === 'string' && typeof mm.score === 'number'
          ? [{ name: mm.name, score: mm.score, primary: !!mm.primary }]
          : []
      })
      if (matches.length) out.push({ type: 'skill_surface', matches, primary: !!b.primary || matches.some((m) => m.primary) })
    } else if (b.type === 'image') {
      // PERSISTERET billede: en REFERENCE, ikke en src. Går urørt videre, så
      // `AttachmentBlock` kan hente det med token ved visning. Før faldt
      // typen ud af denne kæde, og et billede der levede i beskeden forsvandt
      // fra tråden efter reload.
      out.push({
        type: 'image',
        ...(b.delivery === 'terminal' || b.delivery === 'published' ? { delivery: b.delivery } : {}),
        ...(trustedCards && typeof b.attachment_id === 'string' ? { scopedReference: true as const } : {}),
        src: b.src != null ? String(b.src) : undefined,
        alt: b.alt != null ? String(b.alt) : undefined,
        attachment_id: b.attachment_id != null ? String(b.attachment_id) : undefined,
        url: b.url != null ? String(b.url) : undefined,
        filename: b.filename != null ? String(b.filename) : undefined,
        mime_type: b.mime_type != null ? String(b.mime_type) : undefined,
        kilde: b.kilde != null ? String(b.kilde) : undefined,
        tool_use_id: b.tool_use_id != null ? String(b.tool_use_id) : undefined,
      })
    } else if (b.type === 'video') {
      // Samme behandling som `image`: en reference gaar uroert videre, saa
      // `VideoBlock` kan hente den med token ved visning.
      out.push({
        type: 'video',
        ...(b.delivery === 'terminal' || b.delivery === 'published' ? { delivery: b.delivery } : {}),
        src: b.src != null ? String(b.src) : undefined,
        alt: b.alt != null ? String(b.alt) : undefined,
        attachment_id: b.attachment_id != null ? String(b.attachment_id) : undefined,
        url: b.url != null ? String(b.url) : undefined,
        filename: b.filename != null ? String(b.filename) : undefined,
        mime_type: b.mime_type != null ? String(b.mime_type) : undefined,
        size_bytes: typeof b.size_bytes === 'number' ? b.size_bytes : undefined,
        kilde: b.kilde != null ? String(b.kilde) : undefined,
        tool_use_id: b.tool_use_id != null ? String(b.tool_use_id) : undefined,
      })
    } else if (b.type === 'file') {
      // UDGIVET fil eller vedhæftning. Uden denne gren droppede normaliseringen
      // den, og filen Jarvis lagde ud nåede aldrig skærmen (målt 15/9-2026).
      out.push({
        type: 'file',
        ...(b.delivery === 'terminal' || b.delivery === 'published' ? { delivery: b.delivery } : {}),
        filename: String(b.filename ?? 'fil'),
        url: b.url != null ? String(b.url) : undefined,
        attachment_id: b.attachment_id != null ? String(b.attachment_id) : undefined,
        mime_type: b.mime_type != null ? String(b.mime_type) : undefined,
        size_bytes: typeof b.size_bytes === 'number' ? b.size_bytes : undefined,
        kilde: b.kilde != null ? String(b.kilde) : undefined,
      })
    } else if (b.type === 'progress') {
      // Fladt progress-element (spec 2026-07-09) — bevares urørt så forløbs-
      // sporet kan rendres. parent_tool_use_id er null i v1.
      const st = b.status === 'error' ? 'error' : b.status === 'running' ? 'running' : 'done'
      out.push({
        type: 'progress',
        tool_use_id: String(b.tool_use_id ?? ''),
        parent_tool_use_id: b.parent_tool_use_id != null ? String(b.parent_tool_use_id) : null,
        message: String(b.message ?? ''),
        status: st,
      })
    }
  }
  return out
}

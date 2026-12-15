import * as FileSystem from 'expo-file-system/legacy'
import * as IntentLauncher from 'expo-intent-launcher'
import type { ApiConfig } from './types'
import { hentBeskyttetMedie, protectedMediaGeneration } from './protectedMediaCache'

const GRANT_READ_URI_PERMISSION = 1

/**
 * Åbn en fil Jarvis har udgivet — hentet MED token, vist fra telefonen.
 *
 * ## Hvorfor den ikke bare er et link
 *
 * `/files/{navn}` kræver godkendelse: målt 12/9-2026 svarer både
 * `localhost:8080` og den udadvendte adresse 401 uden `Authorization`. Et
 * almindeligt browser-tryk ville derfor give «unauthorized» på en fil der
 * findes og er ens egen.
 *
 * Appen har token'et. Så den henter filen selv, lægger den i telefonens eget
 * lager og beder systemet vise DEN kopi. Så virker det for alle filtyper uden
 * at token'et skal ud i en browser eller ind i en URL.
 *
 * Hentningen bruger native no-redirect-transport; systemviseren får en
 * content-URI til den private kopi.
 */
export async function aabnUdgivetFil(
  config: ApiConfig,
  url: string,
  filnavn: string,
  mime = '',
): Promise<void> {
  const generation = protectedMediaGeneration()
  const downloaded = await hentBeskyttetMedie(config, url, filnavn)
  const contentUri = await FileSystem.getContentUriAsync(downloaded)
  if (generation !== protectedMediaGeneration()) {
    await FileSystem.deleteAsync(downloaded, { idempotent: true }).catch(() => undefined)
    throw new Error('Hentning af beskyttet medie blev afvist')
  }
  await IntentLauncher.startActivityAsync('android.intent.action.VIEW', {
    data: contentUri,
    flags: GRANT_READ_URI_PERMISSION,
    // Uden en type gætter systemet ud fra endelsen, og en HTML uden endelse
    // ender i en tekst-editor. Med typen rammer den browseren.
    type: mime || undefined,
  })
}

/**
 * Hvilken adresse hører blokken til?
 *
 * En UDGIVET fil bærer sin egen `url` og hentes over `/files/{navn}`. En
 * VEDHÆFTNING bærer et `attachment_id` og hentes over det bruger-scopede
 * `/attachments/...`. De to har hver sin rute, og en blok der blander dem ville
 * hente det forkerte sted — derfor afgøres det ét sted frem for i hver
 * komponent der viser en fil.
 */
export function blokUrl(
  blok: { url?: string; attachment_id?: string; type?: string },
  apiBaseUrl: string,
): string {
  const direkte = String(blok.url || '').trim()
  if (direkte) {
    // Serveren kan have gemt en absolut adresse (public_base_url) eller en
    // relativ. Begge skal ende som noget klienten kan hente.
    return /^https?:\/\//i.test(direkte)
      ? direkte
      : new URL(direkte, apiBaseUrl).toString()
  }
  const id = String(blok.attachment_id || '').trim()
  if (!id) return ''
  // KUN `image` har sin egen rute. ALT andet — video, fil, widget — hentes over
  // `/media/`, der slaar op i DB'en og overlever en genstart.
  //
  // `/attachments/{id}` er IKKE et alternativ (maalt 7/10-2026): den læser en
  // in-memory registry OG kraever et `session_id`-parameter, som ingen klient
  // sender. Mobilen hentede et widget-dokument 101 gange ad den vej og fik 422
  // hver gang, mens desk hentede samme fil over `/media/` og fik 200. En
  // `file`-blok uden `url` — altsaa enhver genereret fil — kunne derfor ikke
  // hentes paa telefonen overhovedet.
  //
  // `/media/` saetter `media_type` fra raekkens egen mime, saa den er ikke
  // billed-specifik trods navnet; den er den durable, user-scopede vej.
  const sti = blok.type === 'image'
    ? `/attachments/image/${encodeURIComponent(id)}`
    : `/attachments/media/${encodeURIComponent(id)}`
  return new URL(sti, apiBaseUrl).toString()
}

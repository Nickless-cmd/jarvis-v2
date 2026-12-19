import { blokUrl } from './aabnFil'

// En UDGIVET fil baerer sin egen url og hentes over /files/{navn}. En
// VEDHAEFTNING baerer et attachment_id og hentes over det bruger-scopede
// /attachments/. De to har hver sin rute; en blok der blandede dem ville hente
// det forkerte sted.

describe('blokUrl', () => {
  const base = 'https://api.example.dk'

  it('udgivet fil med absolut url bruges som den er', () => {
    expect(blokUrl({ url: 'https://api.example.dk/files/a.html' }, base))
      .toBe('https://api.example.dk/files/a.html')
  })

  it('udgivet fil med relativ url foldes ud mod api-basen', () => {
    expect(blokUrl({ url: '/files/a.html' }, base))
      .toBe('https://api.example.dk/files/a.html')
  })

  it('vedhaeftet BILLEDE gaar til billed-ruten', () => {
    expect(blokUrl({ attachment_id: 'abc', type: 'image' }, base))
      .toBe('https://api.example.dk/attachments/image/abc')
  })

  it('vedhaeftet FIL gaar til media-ruten', () => {
    // `/attachments/media/`, ikke `/attachments/{id}` (maalt 7/10-2026): den
    // generiske rute laeser en in-memory registry OG kraever `session_id`, som
    // ingen klient sender — mobilen fik 422 hver gang. Se `blokUrl`s kommentar.
    expect(blokUrl({ attachment_id: 'abc', type: 'file' }, base))
      .toBe('https://api.example.dk/attachments/media/abc')
  })

  it('url vinder over attachment_id', () => {
    // En udgivet fil kan ogsaa have et id med; adressen skal foelge kilden.
    expect(blokUrl({ url: '/files/a.html', attachment_id: 'abc' }, base))
      .toBe('https://api.example.dk/files/a.html')
  })

  it('hverken url eller id giver tom streng, ikke en halv adresse', () => {
    // Kontrolarm: en halv adresse ville faa komponenten til at tegne et kort
    // der aabner ingenting.
    expect(blokUrl({}, base)).toBe('')
  })

  it('id med specialtegn bliver encodet', () => {
    expect(blokUrl({ attachment_id: 'a b/c', type: 'file' }, base))
      .toBe('https://api.example.dk/attachments/media/a%20b%2Fc')
  })
})

it('never sends a bearer to an external file URL', async () => {
  const FileSystem = require('expo-file-system/legacy')
  const { aabnUdgivetFil } = require('./aabnFil')
  FileSystem.createDownloadResumable.mockClear()
  await expect(aabnUdgivetFil({ apiBaseUrl: 'https://api.example.dk/', authToken: 'secret' }, 'https://evil.example/steal', 'x.txt')).rejects.toThrow()
  expect(FileSystem.createDownloadResumable).not.toHaveBeenCalled()
})

it('does not open a file finishing after logout', async () => {
  const { NativeModules, Platform } = require('react-native')
  const fs = require('expo-file-system/legacy')
  const intent = require('expo-intent-launcher')
  const { aabnUdgivetFil } = require('./aabnFil')
  const { rydBeskyttedeMedier } = require('./protectedMediaCache')
  jest.replaceProperty(Platform, 'OS', 'android')
  let release!: (path: string) => void
  NativeModules.ProtectedMediaTransport = { download: jest.fn(() => new Promise((resolve) => { release = resolve })) }
  intent.startActivityAsync.mockClear()
  fs.deleteAsync.mockClear()
  const pending = aabnUdgivetFil({ apiBaseUrl: 'https://api.example.dk/', authToken: 'fixture' }, '/files/x', 'x.txt')  // noqa: literal-credential
  await rydBeskyttedeMedier()
  release('file:///cache/late')
  await expect(pending).rejects.toThrow()
  expect(intent.startActivityAsync).not.toHaveBeenCalled()
  expect(fs.deleteAsync).toHaveBeenCalledWith('file:///cache/late', { idempotent: true })
})

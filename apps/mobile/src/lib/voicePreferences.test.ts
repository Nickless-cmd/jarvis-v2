import { audioChoices, saveAudioChoices, defaultAudio } from './voicePreferences'

jest.mock('expo-secure-store', () => {
  const data = new Map<string,string>()
  return {
    getItemAsync: async (key: string) => data.get(key),
    setItemAsync: async (key: string, value: string) => { data.set(key, value) },
  }
})

it('gemmer tilvalget for samme konto og server, aldrig på tværs af dem', async () => {
  const account = { apiBaseUrl: 'https://jarvis.test/', authToken: 'tok', localUserId: 'first' }
  const enabled = { voice:'elevenlabs', input:'auto', live:true, fullTools:true } as const
  expect((await audioChoices(account)).input).toBe('local')
  await saveAudioChoices(account, enabled)
  expect(await audioChoices(account)).toEqual(enabled)
  expect(await audioChoices({...account})).toEqual(enabled)
  expect(await audioChoices({...account, localUserId:'second'})).toEqual(defaultAudio)
  expect(await audioChoices({...account, apiBaseUrl:'https://other.test/'})).toEqual(defaultAudio)
})

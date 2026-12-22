import { erLevendeAfloest } from './levendeAfloest'

const bro = { role: 'assistant', clientStatus: 'server_missing_keep_stream' }

it.each([
  ['turen er slut og bro-kopien står sidst → de levende blokke er en dublet', [{ role: 'user' }, bro], 'done', true],
  ['afbrudt tur med bro-kopi', [bro], 'interrupted', true],
  ['turen KØRER stadig → altid levende, selv om en ældre bro-kopi står sidst', [bro], 'working', false],
  ['genopretter forbindelsen → levende', [bro], 'reconnecting', false],
  ['serverens bekræftede besked står sidst → ingen bro at afløse med', [{ role: 'assistant', clientStatus: 'server_confirmed' }], 'done', false],
  ['sidste besked er brugerens → intet at afløse med', [bro, { role: 'user' }], 'done', false],
  ['ingen beskeder', [], 'done', false],
])('%s', (_navn, beskeder, status, ventet) => {
  // MUTATION: returnér altid false → svaret står to gange et billede ved turens slut → fejler.
  expect(erLevendeAfloest(beskeder as never, status)).toBe(ventet)
})

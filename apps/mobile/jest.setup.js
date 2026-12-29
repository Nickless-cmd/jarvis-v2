// Globale mocks for native push-moduler, så komponenter der importerer dem
// (ChatScreen, App) kan loades i jest uden native bro.
jest.mock('@notifee/react-native', () => ({
  __esModule: true,
  default: {
    createChannel: jest.fn(async () => 'jarvis'),
    displayNotification: jest.fn(async () => undefined),
    onForegroundEvent: jest.fn(() => () => undefined),
    getInitialNotification: jest.fn(async () => null),
  },
  AndroidImportance: { HIGH: 4 },
  AndroidStyle: { BIGTEXT: 1 },
  EventType: { PRESS: 1, DISMISSED: 0, ACTION_PRESS: 2 },
}))

jest.mock('@react-native-firebase/messaging', () => ({
  __esModule: true,
  default: () => ({
    requestPermission: jest.fn(async () => 1),
    getToken: jest.fn(async () => 'mock-token'),
    onTokenRefresh: jest.fn(() => () => undefined),
    onMessage: jest.fn(() => () => undefined),
    setBackgroundMessageHandler: jest.fn(),
  }),
}))

jest.mock('@react-native-community/netinfo', () => ({
  __esModule: true,
  default: {
    addEventListener: jest.fn(() => () => undefined),
    fetch: jest.fn(async () => ({ type: 'wifi' })),
  },
}))

jest.mock('expo-application', () => ({
  __esModule: true,
  nativeBuildVersion: '28',
}))

jest.mock('expo-file-system/legacy', () => ({
  __esModule: true,
  documentDirectory: 'file:///doc/',
  cacheDirectory: 'file:///cache/',
  // `hentTilCache` spørger ALTID om filen findes før den henter. Uden svaret
  // kastede den i hver eneste test der rendrede et billede — og fejlen blev
  // slugt af AuthImage, så testene var grønne af den forkerte grund.
  getInfoAsync: jest.fn(async () => ({ exists: false, size: 0 })),
  makeDirectoryAsync: jest.fn(async () => undefined),
  readDirectoryAsync: jest.fn(async () => []),
  readAsStringAsync: jest.fn(async () => ''),
  deleteAsync: jest.fn(async () => undefined),
  createDownloadResumable: jest.fn(() => ({
    downloadAsync: jest.fn(async () => ({ uri: 'file:///doc/app.apk', status: 200 })),
  })),
  getContentUriAsync: jest.fn(async () => 'content://app.apk'),
}))

jest.mock('expo-crypto', () => {
  const crypto = require('crypto')
  return { randomUUID: () => '00000000-0000-4000-8000-000000000000', CryptoDigestAlgorithm: { SHA256: 'sha256' },
    digestStringAsync: async (_algorithm, value) => crypto.createHash('sha256').update(value).digest('hex') }
})

// Video-afspilleren. Native modul — uden en mock kaster enhver test der
// rendrer en video-blok. Spilleren er et tomt objekt: testene måler at
// elementet er der og peger på den rigtige kilde, ikke at pixels bevæger sig.
jest.mock('expo-video', () => {
  const React = require('react')
  return {
    __esModule: true,
    useVideoPlayer: jest.fn((kilde) => ({ kilde, loop: false, play: jest.fn(), pause: jest.fn() })),
    VideoView: ({ testID, player }) =>
      React.createElement('VideoView', { testID, 'data-kilde': player?.kilde ?? null }),
  }
})

// Galleriet. Bruges af «gem billedet» i fuldskærms-visningen og af AttachMenu,
// som overskriver denne mock lokalt med sit eget svar.
jest.mock('expo-media-library/legacy', () => ({
  __esModule: true,
  getPermissionsAsync: jest.fn(async () => ({ granted: true })),
  requestPermissionsAsync: jest.fn(async () => ({ granted: true })),
  getAssetsAsync: jest.fn(async () => ({ assets: [] })),
  saveToLibraryAsync: jest.fn(async () => undefined),
}))

// expo-file-system (ny API). Lyd-uploadet går NATIVT gennem File.upload —
// ikke gennem fetch — fordi Expos fetch ikke kan læse en fil-uri i FormData.
jest.mock('expo-file-system', () => ({
  __esModule: true,
  UploadType: { BINARY_CONTENT: 0, MULTIPART: 1 },
  File: jest.fn().mockImplementation((uri) => ({
    uri,
    upload: jest.fn(async () => ({ status: 200, body: '{"status":"ok","text":"hej"}', headers: {} })),
  })),
}))

jest.mock('expo-intent-launcher', () => ({
  __esModule: true,
  startActivityAsync: jest.fn(async () => undefined),
}))

jest.mock('expo-image-picker', () => ({
  __esModule: true,
  requestMediaLibraryPermissionsAsync: jest.fn(async () => ({ granted: true })),
  launchImageLibraryAsync: jest.fn(async () => ({ canceled: true, assets: [] })),
}))

jest.mock('expo-location', () => ({
  __esModule: true,
  Accuracy: { Balanced: 3, High: 4 },
  requestForegroundPermissionsAsync: jest.fn(async () => ({ status: 'granted' })),
  requestBackgroundPermissionsAsync: jest.fn(async () => ({ status: 'granted' })),
  getForegroundPermissionsAsync: jest.fn(async () => ({ status: 'granted' })),
  getCurrentPositionAsync: jest.fn(async () => ({ coords: { latitude: 55.86, longitude: 10.39 } })),
  getLastKnownPositionAsync: jest.fn(async () => null),
  hasStartedLocationUpdatesAsync: jest.fn(async () => false),
  startLocationUpdatesAsync: jest.fn(async () => undefined),
  stopLocationUpdatesAsync: jest.fn(async () => undefined),
}))

jest.mock('expo-task-manager', () => ({
  __esModule: true,
  defineTask: jest.fn(),
}))

jest.mock('expo-audio', () => ({
  __esModule: true,
  RecordingPresets: { HIGH_QUALITY: {} },
  // getStatus() er dér niveauet FAKTISK kommer fra. Status-tilbagekaldet på
  // useAudioRecorder bærer ikke metering — det fyrer først når optagelsen
  // slutter — og hænderfri var bygget på det, så den stoppede aldrig selv.
  useAudioRecorder: jest.fn(() => ({
    uri: null,
    prepareToRecordAsync: jest.fn(async () => undefined),
    record: jest.fn(),
    stop: jest.fn(async () => undefined),
    getStatus: jest.fn(() => ({ isRecording: true, metering: -160, url: null })),
  })),
  // Afspilleren skal MELDE at lyden er færdig. Uden det kan en kø af replikker
  // aldrig komme videre til den næste, og en test af strømmende oplæsning ville
  // se ud som en fejl i køen frem for i mocken.
  createAudioPlayer: jest.fn(() => {
    const listeners = []
    return {
      addListener: jest.fn((_evt, cb) => { listeners.push(cb) }),
      pause: jest.fn(),
      play: jest.fn(() => {
        setTimeout(() => listeners.forEach((cb) => cb({ didJustFinish: true })), 0)
      }),
      remove: jest.fn(),
    }
  }),
  getRecordingPermissionsAsync: jest.fn(async () => ({ granted: false, canAskAgain: true })),
  requestRecordingPermissionsAsync: jest.fn(async () => ({ granted: true })),
  setAudioModeAsync: jest.fn(async () => undefined),
}))

// react-native-svg som Proxy, ikke som en håndholdt liste. Listen manglede
// `Ellipse`, og det viste sig først da kuglen skulle rendres i en test — som
// «Element type is invalid» et helt andet sted. En Proxy kan ikke komme bagud
// i forhold til hvilke figurer komponenterne faktisk bruger.
jest.mock('react-native-svg', () => {
  const React = require('react')
  const mk = (name) => {
    const C = React.forwardRef((props, ref) => React.createElement(name === 'G' ? require('react-native').View : String(name), { ...props, ref }, props.children))
    C.displayName = String(name)
    return C
  }
  const cache = {}
  return new Proxy(
    {},
    {
      get: (_t, name) => {
        if (name === '__esModule') return true
        const key = name === 'default' ? 'Svg' : String(name)
        cache[key] = cache[key] || mk(key)
        return cache[key]
      }
    }
  )
})

// lucide-react-native udgiver ESM (.mjs) som Jest ikke kan parse — uden denne
// mock fejler ENHVER testfil der transitivt importerer et ikon med
// «Unexpected token 'export'». Tests har ikke brug for de rigtige SVG-baner;
// de har brug for at komponenttræet kan renderes. Appen bruger uændret de
// ægte ikoner via Metro.
jest.mock('lucide-react-native', () => {
  const React = require('react')
  const { View } = require('react-native')
  return new Proxy(
    {},
    {
      get: (_target, name) => {
        if (name === '__esModule') return true
        const Icon = (props) => React.createElement(View, { ...props, testID: `icon-${String(name)}` })
        Icon.displayName = String(name)
        return Icon
      }
    }
  )
})

// react-native-webview kraever en native modul (`RNCWebViewModule`) der ikke
// findes i jest. Uden denne mock braekker ENHVER test der indirekte importerer
// `WidgetFlade` — foerst og fremmest `MessageAttachments`, som nu har en
// widget-gren. Mocken hoerer her og ikke i de enkelte tests: det er et forhold
// ved miljoeet, ikke ved den enkelte test, og den naeste der tilfoejer en
// WebView et nyt sted skal ikke opdage det samme forfra.
jest.mock('react-native-webview', () => {
  const React = require('react')
  return {
    // forwardRef: `postMessage` er en jest.fn pr. testID i `global.__webViewPost`,
    // saa en test kan paastaa paa ARGUMENTET der blev sendt ind i dokumentet.
    WebView: React.forwardRef((props, ref) => {
      React.useImperativeHandle(ref, () => ({
        postMessage: (s) => {
          global.__webViewPost = global.__webViewPost || {}
          ;(global.__webViewPost[props.testID] = global.__webViewPost[props.testID] || []).push(s)
        },
      }))
      return React.createElement('WebViewMock', props)
    }),
  }
})

// WebSocket findes som GLOBAL i Node 22, men ikke i Node 20 — og CI kører 20.
// (målt 25/10-2026: `node -e "typeof WebSocket"` → "function" på v22.23.4,
// "undefined" på v20.20.2.) `broKlient.ts` falder tilbage på den globale når
// testen ikke giver sin egen `lavSocket`, så tre App-tests kastede
// «ReferenceError: WebSocket is not defined» i CI men var grønne lokalt.
//
// Det er et forhold ved MILJØET, ikke ved den enkelte test — derfor hører den
// her og ikke i testfilerne. Stubben kaster hvis nogen faktisk prøver at
// forbinde: en test der vil have en socket skal give sin egen `lavSocket`
// (se `broKlient.test.ts`), og en tavs no-op-stub ville gøre en glemt
// injektion til en grøn test af ingenting.
if (typeof global.WebSocket === 'undefined') {
  global.WebSocket = class WebSocketStub {
    constructor(url) {
      throw new Error(
        `WebSocket blev brugt i en test uden en fake socket (url: ${url}). ` +
        'Giv `lavSocket` i opsætningen — se broKlient.test.ts.',
      )
    }
  }
}

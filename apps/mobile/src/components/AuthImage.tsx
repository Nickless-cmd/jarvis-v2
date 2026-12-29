import { useEffect, useRef, useState } from 'react'
import {
  Animated,
  Easing,
  Image,
  Pressable,
  Text,
  StyleSheet,
  View,
  type ImageResizeMode,
  type ImageStyle,
  type StyleProp,
  type ViewStyle,
} from 'react-native'
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg'
import { hentBeskyttetMedie } from '../lib/protectedMediaCache'
import { useProtectedMedia } from '../lib/useProtectedMedia'
import type { ApiConfig } from '../lib/types'
import { useReducedMotion } from '../lib/useReducedMotion'
import { useTheme } from '../theme/ThemeContext'

/**
 * Et billede bag en beskyttet rute.
 *
 * ## Hvorfor ikke bare `<Image source={{uri, headers}}>`
 *
 * Fordi den ikke virker. MÅLT 12/9-2026 på telefonen: gitteret hentede fire
 * billeder, og serveren svarede 401 på alle fire med
 * «missing or invalid bearer token» — mens listningen af de SAMME billeder,
 * med det SAMME token, gik igennem. React Natives billed-loader sendte
 * anmodningen uden headeren.
 *
 * Det er ikke en ny fejl. `MessageAttachments` har haft præcis samme mønster,
 * så billeder i tråden har været tomme felter på samme måde.
 *
 * Android henter via den aktive kontos native kø. React Native modtager kun
 * en midlertidig lokal adresse. Et nyt forsøg gentager aldrig uploaden.
 */
export function AuthImage({
  config, url, navn, style, resizeMode = 'cover', testID,
}: {
  config: ApiConfig
  url: string
  /** Stabilt navn til den lokale kopi — normalt attachment-id'et. */
  navn: string
  style?: StyleProp<ImageStyle>
  resizeMode?: ImageResizeMode
  testID?: string
}) {
  const { local: lokal, failed, retry, onDecodeError } = useProtectedMedia(config, url, navn, hentTilCache)

  if (failed) return (
    <Pressable testID={testID} accessibilityRole="button" accessibilityLabel="Hent billedet igen"
      onPress={e => { e?.stopPropagation?.(); retry() }}
      style={[style as StyleProp<ViewStyle>, {backgroundColor:'#172122', alignItems:'center', justifyContent:'center', overflow:'hidden'}]}>
      <Text style={{color:'#84ecd0',fontSize:14,textAlign:'center'}} numberOfLines={2}>Prøv igen</Text>
    </Pressable>
  )
  if (!lokal) return <BilledePlads stil={style} testID={testID} />
  return <Image key={lokal} onError={onDecodeError} source={{ uri: lokal }} style={style} resizeMode={resizeMode} testID={testID} />
}

/**
 * Pladsen mens billedet hentes.
 *
 * ## Hvorfor ikke bare et tomt felt
 *
 * Før stod der `<Image source={{ uri: '' }}>` — et felt uden indhold. Det
 * sagde hverken «der kommer noget» eller «noget gik i stykker», og på et
 * genereret billede, hvor ventetiden er 20-60 s, stod hullet længe nok til at
 * man troede det var en fejl. Bjørn pegede på det 27/9-2026 med ChatGPT-appen
 * som facit: dér ANIMERER pladsen mens billedet laves.
 *
 * Nu står der en flade i SAMME størrelse med et bånd der glider hen over.
 * Formen siger «her lander det», bevægelsen siger «det tager tid» — samme
 * sprog som resten af tråden (`StreamIndicator`, `Prikker`).
 *
 * ## Hvorfor bredden måles
 *
 * Båndet skal glide præcis sin egen bredde, så loop-resettet sker mens det er
 * uden for kanten (ellers ser man et hak hver 1,4 s). Størrelsen kommer fra
 * kalderens stil — 240×240 i tråden, andet i fuldskærm — så vi kan ikke kende
 * den på forhånd. `onLayout` giver den, og indtil da tegnes kun fladen.
 *
 * «Reducer bevægelse» respekteres: så står fladen helt stille.
 */
function BilledePlads({ stil, testID }: { stil?: StyleProp<ImageStyle>; testID?: string }) {
  const tokens = useTheme()
  const reduced = useReducedMotion()
  const glid = useRef(new Animated.Value(0)).current
  const [maal, setMaal] = useState({ b: 0, h: 0 })

  useEffect(() => {
    if (reduced || maal.b <= 0) {
      glid.stopAnimation()
      glid.setValue(0)
      return
    }
    glid.setValue(0)
    const loop = Animated.loop(
      Animated.timing(glid, {
        toValue: 1,
        duration: 1400,
        easing: Easing.inOut(Easing.ease),
        useNativeDriver: true,
      }),
    )
    loop.start()
    return () => loop.stop()
  }, [glid, maal.b, reduced])

  // -B → +B: ved begge yderpunkter er det B-brede bånd helt uden for fladen,
  // så resettet er usynligt. Ved reduceret bevægelse står `glid` på 0, altså
  // helt til venstre — fladen er ren.
  const translateX = maal.b > 0
    ? glid.interpolate({ inputRange: [0, 1], outputRange: [-maal.b, maal.b] })
    : 0

  return (
    <View
      testID={testID}
      accessibilityLabel="Henter billede"
      onLayout={(e) => {
        const b = Math.round(e.nativeEvent.layout.width)
        const h = Math.round(e.nativeEvent.layout.height)
        if (b > 0 && (b !== maal.b || h !== maal.h)) setMaal({ b, h })
      }}
      // Kalderens stil bærer størrelse, radius og baggrund — den skal med, så
      // pladsen optager præcis den plads billedet får. `overflow: hidden` er
      // vores egen: uden den tegner båndet hen over naboerne i tråden.
      style={[stil as unknown as StyleProp<ViewStyle>, stilPlads.plads]}
    >
      {maal.b > 0 && maal.h > 0 ? (
        <Animated.View style={{ width: maal.b, transform: [{ translateX }] }}>
          <Svg width={maal.b} height={maal.h}>
            <Defs>
              <LinearGradient id="billedeplads" x1="0" y1="0" x2="1" y2="0">
                <Stop offset="0" stopColor={tokens.color.fg3} stopOpacity="0" />
                <Stop offset="0.5" stopColor={tokens.color.fg3} stopOpacity="0.28" />
                <Stop offset="1" stopColor={tokens.color.fg3} stopOpacity="0" />
              </LinearGradient>
            </Defs>
            <Rect width={maal.b} height={maal.h} fill="url(#billedeplads)" />
          </Svg>
        </Animated.View>
      ) : null}
    </View>
  )
}

const stilPlads = StyleSheet.create({
  plads: { overflow: 'hidden' },
})

export async function hentTilCache(
  config: ApiConfig, url: string, navn: string, praefiks = 'img-',
): Promise<string> {
  return hentBeskyttetMedie(config, url, navn, praefiks)
}

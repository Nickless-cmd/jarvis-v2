import { useContext, useEffect, useRef, useState } from 'react'
import { Image, StyleSheet, Text, View } from 'react-native'
import { CodeBlock } from './CodeBlock'
import { FladeStreamingContext } from './NativeRichBlock'
import { cachetMermaid, fjernDefektMermaid, hentMermaid, mermaidViewScope, type MermaidBillede } from '../lib/mermaid'
import { useAuthOptional } from '../state/AuthContext'
import { useStyles, type Theme } from '../theme/ThemeContext'

/**
 * Mermaid-diagram på mobilen — spejler desks MermaidBlock i adfærd,
 * ikke i teknik: desk tegner SVG klient-side, mobilen viser serverens
 * PNG (se lib/mermaid.ts for hvorfor).
 *
 * Samme tre tilstande som desk:
 *  - under streaming: placeholder, aldrig et halvt diagram der skifter
 *    form midt i turen;
 *  - tegnet: billedet, tilpasset spaltens bredde med sandt forhold;
 *  - kan ikke tegnes (ugyldig kilde, ingen server-chromium, offline):
 *    rå kodeblok. Et dårligt diagram bliver kode, ikke en tom rude.
 */
export function MermaidBlock({ code }: { code: string }) {
  const streaming = useContext(FladeStreamingContext)
  const { config } = useAuthOptional()
  const styles = useStyles(makestyles)
  // Visning er bundet til aktuel kilde+konfiguration: skift A→B må
  // aldrig vise A's billede, mens B tegnes (pending straks).
  // mermaidViewScope bærer cache-epoch, så logout/genlogin på samme
  // konto også nulstiller en fejlet tilstand og henter igen.
  const noegle = `${mermaidViewScope(config)}\0${code}`
  const [tilstand, setTilstand] = useState<{
    noegle: string
    billede: MermaidBillede | null
    fejlet: boolean
  }>(() => {
    const cachet = cachetMermaid(config, code)
    return { noegle, billede: cachet ?? null, fejlet: cachet === null }
  })
  const aktuel = tilstand.noegle === noegle
  const billede = aktuel ? tilstand.billede : null
  const fejlet = aktuel ? tilstand.fejlet : false

  const configRef = useRef(config)
  configRef.current = config
  useEffect(() => {
    if (streaming) return
    const config = configRef.current
    const cachet = cachetMermaid(config, code)
    if (cachet !== undefined) {
      setTilstand((prev) => prev.noegle === noegle && prev.billede === cachet ? prev : { noegle, billede: cachet, fejlet: cachet === null })
      return
    }
    if (!config) {
      // Uden config kan vi ikke spørge serveren. Det er en fejltilstand,
      // ikke en ventetilstand — vis koden frem for at stå og tegne evigt.
      setTilstand((prev) => prev.noegle === noegle && prev.fejlet ? prev : { noegle, billede: null, fejlet: true })
      return
    }
    let alive = true
    void hentMermaid(config, code).then((b) => {
      if (!alive) return
      setTilstand({ noegle, billede: b, fejlet: b === null })
    })
    return () => {
      alive = false
    }
  }, [code, streaming, noegle])

  if (streaming || (!billede && !fejlet)) {
    return (
      <View style={styles.pending} testID="mermaid-pending">
        <Text style={styles.pendingTekst}>diagram tegnes…</Text>
      </View>
    )
  }

  if (fejlet || !billede) return <CodeBlock code={code} language="mermaid" />

  const forhold =
    billede.bredde > 0 && billede.hoejde > 0 ? billede.bredde / billede.hoejde : 4 / 3
  return (
    <View style={styles.wrap} testID="mermaid-block">
      <Image
        source={{ uri: billede.uri }}
        style={[styles.billede, { aspectRatio: forhold }]}
        resizeMode="contain"
        onError={() => {
          // Native afkodningsfejl: vis kilden for DETTE billede i stedet
          // for en tom rude. Guard på nøglen, så en sen fejl fra et
          // forældet billede ikke vælter den aktuelle tilstand.
          // Fjern præcis den defekte cachepost, så genmontering
          // henter igen i stedet for at genbruge afviste bytes.
          fjernDefektMermaid(config, code, billede)
          setTilstand((prev) =>
            prev.noegle === noegle && prev.billede === billede
              ? { noegle, billede: null, fejlet: true }
              : prev,
          )
        }}
        accessibilityLabel="Mermaid-diagram"
      />
    </View>
  )
}

const makestyles = (tokens: Theme) =>
  StyleSheet.create({
    wrap: {
      // Samme mørke flade som serveren rasteriserer på (#0d1117), så
      // billedets kant ikke står som et fremmed felt i tråden.
      backgroundColor: '#0d1117',
      borderRadius: tokens.radius.lg,
      marginVertical: tokens.spacing.sm,
      overflow: 'hidden',
      alignSelf: 'stretch',
      width: '100%',
    },
    billede: {
      width: '100%',
      // Et lodret diagram er allerede højdeloftet server-side; loftet her
      // er kun mod at ét diagram æder hele skærmen i tråden.
      maxHeight: 560,
    },
    pending: {
      backgroundColor: tokens.color.codeBg,
      borderRadius: tokens.radius.lg,
      marginVertical: tokens.spacing.sm,
      paddingHorizontal: tokens.spacing.md,
      paddingVertical: tokens.spacing.md,
      alignSelf: 'stretch',
      width: '100%',
    },
    pendingTekst: { color: tokens.color.fg3, fontSize: 13 },
  })

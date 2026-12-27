import { useContext, useEffect, useState } from 'react'
import { Image, StyleSheet, Text, View } from 'react-native'
import { CodeBlock } from './CodeBlock'
import { FladeStreamingContext } from './NativeRichBlock'
import { cachetMermaid, hentMermaid, type MermaidBillede } from '../lib/mermaid'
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
  const [billede, setBillede] = useState<MermaidBillede | null>(
    () => cachetMermaid(config, code) ?? null,
  )
  const [fejlet, setFejlet] = useState(() => cachetMermaid(config, code) === null)

  useEffect(() => {
    if (streaming) return
    const cachet = cachetMermaid(config, code)
    if (cachet !== undefined) {
      setBillede(cachet)
      setFejlet(cachet === null)
      return
    }
    if (!config) {
      // Uden config kan vi ikke spørge serveren. Det er en fejltilstand,
      // ikke en ventetilstand — vis koden frem for at stå og tegne evigt.
      setFejlet(true)
      return
    }
    let alive = true
    void hentMermaid(config, code).then((b) => {
      if (!alive) return
      setBillede(b)
      setFejlet(b === null)
    })
    return () => {
      alive = false
    }
  }, [code, streaming, config])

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

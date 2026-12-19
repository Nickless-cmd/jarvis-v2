import { StyleSheet } from 'react-native'
import type { Theme } from '../theme/ThemeContext'

export const makestyles = (tokens: Theme) => StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: tokens.color.bg0
  },
  flex: {
    flex: 1
  },
  floatSearch: {
    position: 'absolute',
    left: 0,
    right: 0,
    zIndex: 5
  },
  floatBottom: {
    position: 'absolute',
    left: 0,
    right: 0,
    // INGEN polstring her — se `komponistIndhold` nedenfor. Faden fylder
    // denne boks, og polstring ville efterlade den nederste stribe umalet.
    zIndex: 5,
    // INGEN baggrundsfarve her. Den halvgennemsigtige flade ligger i
    // <KantFade> som en GRADIENT — transparent foroven, fuld scrim forneden.
    // Bunden er dermed stadig dækket (tråden må ikke lække ud i gestus-zonen
    // nedenfor), men overkanten toner ud i stedet for at begynde ved en streg.
    // Som en flad farve gav den en skarp kant, fordi baggrunden selv er sort:
    // 72 % sort oven på sort er stadig sort. Bjørn 28/9-2026.
  },
  // Under komponisten ligger enhedens gestus-zone. Uden en bund her lyste en
  // smal stribe tråd igennem dernede — teksten rullede korrekt bagved, men
  // fortsatte forbi den flade der skulle dække den. Bunden bor derfor her,
  // ét niveau inde, saa <KantFade> kan gaa helt ned til skaermens kant.
  komponistIndhold: { paddingBottom: 16 }
})

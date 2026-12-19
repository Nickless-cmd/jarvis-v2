# DIL-egenskabstabellen — udtrukket af `dil_widgets.bin` (målt 19/12-2026)

Kilde: `~/rea/dil/dil_widgets.bin` (1.856.456 bytes) på CheifOne.
Metode: strengtabellen i Valdi-bytecoden. Hvert `getPropertyValue*`-kald
efterfølges i strengtabellen af den længdepræfikserede streng der er
prop-navnet. Længdepræfikset er 2×tegnlængde (`0x14` = 20 = 2×10 for
«properties»).

**Hvad dette er:** de props hver renderer læser via `getPropertyValue` —
målt, ikke udledt. 36 props fordelt på 21 moduler.

**Hvad dette IKKE er:** en fuld egenskabstabel. 21 af 121 widget-moduler
læser props ad denne vej; resten bruger property-lister
(`DIL_COMPONENT_PROPERTIES`, `DIL_FLEX_CONTAINER_PROPERTIES`,
`DIL_V2_STACK_PROPERTIES`) eller den delte strengtabel i filens hale.
Og DIL's `propertiesSchema` er payload-drevet (fra serveren), ikke statisk
pr. elementtype — jf. `DIL_SKEMA_UDTRUKKET.md` §4.

## Tabellen

| Modul | Props (getter-type) |
|---|---|
| `AnimateWidgetRenderer` | `children` (any), `kind` (boolean) |
| `BadgeWidgetRenderer` | `size` (string), `interactive` (boolean) |
| `BaseCarouselItemWidgetRenderer` | `theme` (any) |
| `BaseCarouselMediaItemWidgetRenderer` | `style` (any) |
| `BaseCarouselWidgetRenderer` | `flush` (any) |
| `BoxWidgetRenderer` | `theme` (any) |
| `CardWidgetRenderer` | `padding` (any), `selectable` (boolean) |
| `ChartWebWidgetRenderer` | `action` (any) |
| `DILCopyContentRenderer` | `label` (any), `category` (string), `isLoading` (boolean) |
| `DILFlexContainerAutoSpacing` | `gap` (any), `align` (string) |
| `DILFlexContainerWidgetRenderer` | `flush` (boolean), `theme` (any), `align` (string), `width` (string/number) |
| `FaviconWidgetRenderer` | `inline` (boolean) |
| `FlowWidgetRenderer` | `galleryImages` (array), `galleryLightboxSource` (string) |
| `IconWidgetRenderer` | `inline` (boolean) |
| `ImageWidgetRenderer` | `style` (any) |
| `ListWidgetRenderer` | `ordered` (boolean), `gap` (string/number), `items` (any) |
| `PopoverWidgetRenderer` | `controlledOpen` (boolean), `content` (number), `auto` (string/number) |
| `PressableWidgetRenderer` | `inline` (boolean), `role` (any) |
| `SegmentedControlWidgetRenderer` | `variant` (any) |
| `SpeechSynthesizerWidgetRenderer` | `theme` (string) |
| `TableWidgetRenderer` | `align` (string) |

Getter-typen er den metode bytecoden kalder (`getPropertyValueAsString`,
`getPropertyValueAsBoolean`, `getPropertyValueAsNumber`,
`getPropertyValueAsArray`, `getPropertyValueAsStringOrNumber`) eller
`any` for den upræcise `getPropertyValue`.

## Sådan er det målt

```python
import re
data = open('dil_widgets.bin','rb').read()
for m in re.finditer(rb'getPropertyValue[A-Za-z]*', data):
    b = data[m.end()]
    if b == 0 or b & 1: continue          # længdepræfiks er lige
    s = data[m.end()+1 : m.end()+1+(b>>1)]
    if all(32 <= c < 127 for c in s):
        print(m.group().decode(), '->', s.decode())
```

Filtret fjerner metode-navne (`getPropertyValueAsBoolean` …) og
type-navne (`PopoverContentPresentation`, `isDILTransparentWidgetRenderer`),
som også står i tabellen efter et getter-navn.

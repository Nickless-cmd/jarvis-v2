"""Pak model-skrevet HTML med en restriktiv CSP til en klient-sandkasse.

Trin 3 af «visuelle svar» (Bjoern 6/10-2026). Det er den foerste gang
model-skrevet markup renderes i en af hans klienter, og husets hidtidige regel
har vaeret et klart NEJ: `MermaidBlock`s egen kommentar siger at
`dangerouslySetInnerHTML` sidder paa «bibliotekets tilsigtede API, ikke
model-HTML», og ANSI-renderen bygger React-spans netop saa «et fjendtligt
vaerktoejsresultat ikke kan smugle markup ind».

Reglen bliver ikke droppet — den faar en graense i stedet. **To uafhaengige lag:**

1. **Her:** HTML'en pakkes med `default-src 'none'`, som blokerer almindelige
   ressource- og forbindelseskald. Det blokerer ikke iframe-selvnavigation i
   Chromium; komplet netvaerksisolation er derfor ikke dokumenteret.
2. **I klienten:** dokumentet renderes i en sandkasse med en ugennemsigtig
   origin — iframe `sandbox="allow-scripts"` i desk, WebView i mobilen. Den
   har dermed ingen adgang til desks DOM, hans token eller nogen storage.

Laget her ligger paa SERVEREN med vilje: begge klienter faar samme dokument,
saa de ikke kan drive fra hinanden. En CSP glemt i én klient ville ellers vaere
et hul kun paa den flade — praecis moenstret fra
[[reference_tool_text_two_copies]].

**Der sanitiseres IKKE.** En ugennemsigtig origin er ikke en netvaerksbarriere.
`allow-same-origin` maa ALDRIG staa sammen med
`allow-scripts`: tilsammen ophaever de sandkassen.
"""

from __future__ import annotations

import json as _json

#: Et dokument er en visning, ikke en applikation. 256 KB er rigeligt til en
#: tabel, et diagram eller en lille beregner — og lille nok til at en
#: loebsk generering ikke fylder hans vedhaeftninger.
MAX_HTML_BYTES = 256 * 1024

#: Ressourcekald begraenses. `data:` tillader indlejrede billeder og fonte.
#: `unsafe-inline` muliggør widgets med stil og script, men scriptet kan ogsaa
#: navigere sin egen iframe; denne CSP afskaerer ikke den netvaerksvej.
CSP = (
    "default-src 'none'; "
    "style-src 'unsafe-inline'; "
    "script-src 'unsafe-inline'; "
    "img-src data:; "
    # Video og lyd (3/12-2026, Bjoern): «dil+HTML skal have integreret billede
    # og video tools i dine tegninger». Maalt: `img-src data:` var der, saa et
    # genereret billede kunne baeres — men `media-src` var slet ikke naevnt, og
    # uden den falder `<video>`/`<audio>` tilbage paa `default-src 'none'` og
    # bliver blokeret. En tegning kunne altsaa vise et stillbillede men ikke en
    # optagelse, selv om begge vaerktoejer fandtes.
    #
    # `data:` er indholdet selv, indlejret i dokumentet. Selvnavigation er en
    # separat netvaerksvej og kraever en haandhaevet barriere i klienten.
    "media-src data:; "
    "font-src data:; "
    "form-action 'none'; "
    "base-uri 'none'"
)


#: Hvad en widget-initieret besked maerkes med.
#:
#: Staaende regel (Bjoern 3/10-2026): «alt der ikk er mig der har skrevet fra
#: composer skal mærkes som fra systemet». Hans begrundelse var konkret: umaerket
#: injiceret tekst startede runder i hans navn, fordi Jarvis troede beskederne
#: var hans.
#:
#: Memoryen navngiver tre fejl i den note der udloeste reglen, og maerket her
#: undgaar alle tre: det er MAERKET (praefikset siger hvem der skrev), det er
#: IKKE i jeg-form (det er en kilde-angivelse, ikke en stemme), og det baerer
#: INGEN invitation (ingen «sig til, saa…» der paa naeste runde laeses som om
#: nogen har sagt til).
#:
#: Teksten bygges HER paa serveren og bages ind i dokumentet, saa desk og mobil
#: kun saetter den foran. Et format skrevet i to klienter driver fra hinanden —
#: det er praecis `tool_text_two_copies`.
def maerke(titel: str = "") -> str:
    # `<` og `>` fjernes som i <title>-elementet. Ikke for sikkerhedens skyld —
    # JSON-indbagningen i scriptet daekker det — men fordi maerket ender som
    # praefiks paa en besked i HANS chat, og HTML-skrald dér er stoej.
    t = (titel or "").replace("<", "").replace(">", "").strip()
    return f"[fra widget «{t}»]" if t else "[fra widget]"


class WidgetFejl(ValueError):
    """En HTML vi ikke vil pakke. Beskeden gaar tilbage til Jarvis."""


#: Body-reglen for en selvstaendig widget: luft og en graa grundfarve.
_BODY_LUFT = "color:#8a8a8a; padding:12px;"

#: Body-reglen for en `html`-flade inde i en besked: ingen luft, arvet farve.
#: Fragmentet ejer sin egen indpakning, og hoejde-scriptet laegger derfor 0 til.
_BODY_UDEN_LUFT = "color:var(--fg); padding:0;"

#: Dokumentets palet. `color:inherit` i en sandkasset iframe arver fra
#: dokumentets EGET `<html>`, aldrig fra klienten — saa dokumentet ejer
#: variablerne (med disse fallbacks) og klienten sender de valgte vaerdier ind
#: via postMessage efter load. Fallbacks = Desks standardpalette (moerkt tema,
#: gron accent) fra `apps/jarvis-desk/src/styles/tokens.css`; en test sammenligner
#: dem med filen, saa server og klient ikke kan drive fra hinanden.
PALET_FALLBACK: dict[str, str] = {
    "--accent": "#6ee7a8",
    "--accent-text": "#6ee7a8",
    "--on-accent": "#111111",
    "--fg": "#f0efec",
    "--fg-2": "#c3c2b7",
    "--bg": "#111111",
    "--bg-2": "#1a1a19",
    "--line": "#292929",
    "--radius": "8px",
}

#: Nogler klienten maa sende. `--radius` er et mal, ikke en farve, og sendes ikke.
PALET_NOEGLER: tuple[str, ...] = tuple(k for k in PALET_FALLBACK if k != "--radius")


def _palet_css() -> str:
    return " ".join(f"{k}:{v};" for k, v in PALET_FALLBACK.items())


#: Lytteren. Hard validering: kun kendte noegler, kun farvestrenge — en
#: kompromitteret side maa ikke kunne skrive vilkaarlig CSS via beskeden.
_PALET_JS_TMPL = """
(function () {
  var NOEGLER = %s;
  var HEX = /^#[0-9a-fA-F]{3,8}$/;
  var FUNK = /^(rgb|rgba|hsl|hsla)\\([0-9a-zA-Z.,%%\\s\\/+-]*\\)$/;
  function ok(v) { return typeof v === 'string' && v.length <= 64 && (HEX.test(v) || FUNK.test(v)); }
  function paa(e) {
    var d = e && e.data;
    // Mobilens WebView.postMessage leverer en STRENG; Desks iframe et objekt.
    if (typeof d === 'string') { try { d = JSON.parse(d); } catch (x) { return; } }
    if (!d || typeof d !== 'object' || d.type !== 'jarvis-palet') return;
    var v = d.vaerdier;
    if (!v || typeof v !== 'object') return;
    for (var i = 0; i < NOEGLER.length; i++) {
      var k = NOEGLER[i];
      if (Object.prototype.hasOwnProperty.call(v, k) && ok(v[k])) {
        document.documentElement.style.setProperty(k, v[k]);
      }
    }
  }
  window.addEventListener('message', paa);
  // Aeldre Android-WebView leverer beskeden paa document, ikke window.
  document.addEventListener('message', paa);
})();
"""


#: Det doku­ment-hoved `pak` altid skriver FOER model-indhold: doctype, charset,
#: viewport og CSP'en som foerste `<meta>` i `<head>`. Guarden genkender «vores»
#: pakning paa dette praefiks — ikke paa at noget starter med `<!doctype`, for
#: det kan en model skrive selv (og dermed springe CSP'en over).
DOKUMENT_PRAEFIKS = (
    '<!doctype html>\n<html><head><meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width, initial-scale=1, '
    'maximum-scale=5, user-scalable=yes">\n'
    f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n'
)


def er_vores_pakning(dokument: str) -> bool:
    """Sandt kun for et dokument der begynder med serverens eget hoved + CSP."""
    return isinstance(dokument, str) and dokument.startswith(DOKUMENT_PRAEFIKS)


def _data_tag(data: object) -> str:
    """Autoritative data som DATA — ikke som tekst i eksekverbar HTML.

    Kontrakten (8/12-2026, Bjoern): et tool-resultat maa aldrig indsaettes
    direkte i dokumentets markup eller JS. Det er forskellen paa at behandle
    data som data og at blande det sammen med kode — og den forskel er hele
    sikkerhedsmodellen, ikke en formalitet.

    Derfor: data rejser som `application/json`, hvilket browsere IKKE
    eksekverer. Widget'ens egen JS laeser den med `JSON.parse` og faar et
    objekt. En HTML-streng i dataene bliver dermed en HTML-streng i et objekt,
    aldrig markup i dokumentet.

    Escaperingen er ikke kosmetik: `</script` inde i en JSON-streng lukker
    script-tagget i en HTML-parser, uanset at JSON selv er ligeglad. `ensure_ascii`
    tager resten (U+2028/2029 er gyldige i JSON men linjeskift i JS).
    """
    if data is None:
        return ""
    tekst = _json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    # `<` escaperes til `\u003c` — GYLDIG JSON, og det daekker baade `</script`
    # og `<!--` i ét traek.
    #
    # Den tidligere form skrev `</` → `<\/` og `<!--` → `<\!--`. `\/` er gyldig
    # JSON, men `\!` er det IKKE: JSON kender kun \" \\ \/ \b \f \n \r \t og
    # \uXXXX. Saa snart dataene indeholdt en HTML-kommentar-start, blev hele
    # script-tagget ugyldigt og `JSON.parse` kastede i klienten — fladen stod
    # tom uden at nogen kunne se hvorfor. Maalt af GPT 8/12-2026.
    #
    # `\u003c` er ikke en ny escape-vej: det ER `<` efter parse, saa dataene er
    # uaendrede for widget'en. Det er kun HTML-parseren der aldrig ser et `<`.
    tekst = tekst.replace("<", "\\u003c")
    return f'<script type="application/json" id="jarvis-data">{tekst}</script>\n'


#: Hvilke kilder en flade maa abonnere paa. Et WHITELIST af symboler — ikke en
#: URL. Klienten ejer forbindelsen (se `_LIVE_JS_TMPL`), og en widget maa
#: aldrig kunne pege den mod en vilkaarlig adresse. Kildenavnet er noget
#: serveren kender og har autoriseret; det er ikke et maal.
LIVE_KILDER: frozenset[str] = frozenset({"system", "visible_runs", "heartbeat", "agents"})

#: En flade der ikke har hoert fra sin kilde i saa mange sekunder skal VISE at
#: den er foraeldet frem for at se levende ud. Det er forskellen paa «jeg ved
#: det ikke» og «jeg viser det jeg sidst vidste, som om det gaelder nu».
LIVE_STALE_EFTER_S = 20


def _live_js(kilde: str, stale_efter_ms: int, instans: str = "") -> str:
    return _LIVE_JS_TMPL % (_json.dumps(kilde), int(stale_efter_ms), _json.dumps(instans).replace("<", "\\u003c"))


def _live_tag(live: dict) -> str:
    """Deskriptoren klienten laeser for at aabne den autoriserede forbindelse.

    Den staar som JSON i dokumentet — ikke som kode — fordi det er ÉT dokument
    til baade desk og mobil. Skrev hver klient sin egen kopi af «hvad abonnerer
    denne flade paa», ville de drive fra hinanden (samme fejlform som
    `tool_text_two_copies`).
    """
    tekst = _json.dumps(live, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/json" id="jarvis-live">{tekst}</script>\n'


#: Sandkassens side af den levende bro. Klienten sender STRUKTUREREDE
#: dataopdateringer ind; dette script kalder abonnenterne. Det modtager ALDRIG
#: kode der skal eksekveres — `data` skal vaere et objekt eller en array, og en
#: streng afvises. Det er den graense der goer broen til data og ikke til en
#: eksekveringsvej.
#:
#: Formen er laant fra `_PALET_JS_TMPL`: lyt paa `message`, validér typen,
#: accepter kun kendte felter. Forskellen er at paletten skriver CSS, mens
#: dette kalder JS-callbacks med et objekt.
#:
#: Revisionen skal STIGE. En forsinket eller genafspillet opdatering maa ikke
#: overskrive en nyere — det er hvad revisionen findes for.
_LIVE_JS_TMPL = """
(function () {
  var KILDE = %s;
  var STALE_MS = %d;
  var INSTANS = %s;
  var subs = [];
  var sidsteRev = -1;
  var sidsteData = null;
  var timer = null;
  var EPOCH = null;
  function sigStale() {
    document.documentElement.setAttribute('data-jarvis-stale', '1');
    for (var i = 0; i < subs.length; i++) {
      try { subs[i]({ stale: true, revision: sidsteRev, data: sidsteData, kilde: KILDE }); } catch (e) {}
    }
  }
  function arm() {
    if (timer) clearTimeout(timer);
    timer = setTimeout(sigStale, STALE_MS);
  }
  function paa(e) {
    var d = e && e.data;
    // Mobilens WebView.postMessage leverer en STRENG; Desks iframe et objekt.
    if (typeof d === 'string') { try { d = JSON.parse(d); } catch (x) { return; } }
    if (!d || typeof d !== 'object' || d.type !== 'jarvis-live') return;
    if (d.kilde !== KILDE) return;
    // Older installed hosts omit instans in their envelope. Keep that legacy
    // path until native clients are upgraded; modern hosts filter it upstream.
    if (!INSTANS || (d.instans !== undefined && d.instans !== INSTANS)) return;
    // TO TYPER, IKKE ÉN (9/12-2026, GPT-review). `type: 'jarvis-live'` er
    // TRANSPORTEN — hvorfor beskeden kom ind i iframen. Rammens egen art
    // ligger i `ramme`. Laa begge i `type`, kraevede heartbeat-grenen at typen
    // var baade 'jarvis-live' og 'heartbeat' paa samme tid: den var
    // utilgaengelig, og hver ramme blev afvist i linjen ovenfor.
    if (d.ramme !== undefined && d.ramme !== 'data' && d.ramme !== 'heartbeat') return;
    // En NY servergeneration nulstiller revisionsregningen: revisionen er
    // proces-global og starter forfra ved genstart, mens denne iframe har
    // beholdt sin. Uden dette ville en frisk ramme efter en genstart blive
    // afvist som foraeldet (1 <= 7) og fladen se doed ud.
    var ep = d.epoch;
    if (ep && ep !== EPOCH) { EPOCH = ep; sidsteRev = -1; }
    // HEARTBEAT: forbindelsen lever, data er uaendrede. Nulstil uret — men
    // kald ALDRIG abonnenterne: der er ingen ny data at give dem.
    if (d.ramme === 'heartbeat') {
      // Et heartbeat der bekraefter NETOP den revision vi viser, er et bevis
      // for at kilden stadig staar bag disse data: en flade der var meldt
      // foraeldet er frisk igen. En anden revision (vi har misset data) goer
      // den IKKE — saa ville gamle data se friske ud.
      if (document.documentElement.hasAttribute('data-jarvis-stale')
          && sidsteRev >= 0 && Number(d.revision) === sidsteRev) {
        document.documentElement.removeAttribute('data-jarvis-stale');
        for (var j = 0; j < subs.length; j++) {
          try { subs[j]({ stale: false, revision: sidsteRev, data: sidsteData, kilde: KILDE }); } catch (e) {}
        }
      }
      arm(); return;
    }
    var rev = Number(d.revision);
    if (!isFinite(rev) || rev <= sidsteRev) return;
    var data = d.data;
    // Data er DATA: objekt eller array. En streng med kode afvises.
    if (data !== null && typeof data !== 'object') return;
    sidsteRev = rev;
    sidsteData = data;
    document.documentElement.removeAttribute('data-jarvis-stale');
    for (var i = 0; i < subs.length; i++) {
      try { subs[i]({ stale: false, revision: rev, data: data, kilde: KILDE }); } catch (e) {}
    }
    arm();
  }
  window.addEventListener('message', paa);
  document.addEventListener('message', paa);
  var forrige = window.jarvis || {};
  window.jarvis = Object.freeze(Object.assign({}, forrige, {
    live: Object.freeze({
      kilde: KILDE,
      revision: function () { return sidsteRev; },
      erStale: function () { return document.documentElement.hasAttribute('data-jarvis-stale'); },
      abonner: function (cb) {
        if (typeof cb !== 'function') return function () {};
        subs.push(cb);
        if (sidsteRev >= 0) {
          try { cb({ stale: document.documentElement.hasAttribute('data-jarvis-stale'), revision: sidsteRev, data: sidsteData, kilde: KILDE }); } catch (e) {}
        }
        return function () { var i = subs.indexOf(cb); if (i >= 0) subs.splice(i, 1); };
      }
    })
  }));
  arm();
})();
"""


def pak(html: str, *, titel: str = "", luft: bool = True, data: object = None,
        live: dict | None = None) -> str:
    """Model-HTML → et komplet dokument med CSP, klar til en sandkasse.

    ``luft`` (2/12-2026): en widget faar 12 px luft og en graa tekstfarve,
    fordi den er en selvstaendig flade nogen har hentet. En ``html``-flade inde
    i en besked er det MODSATTE — den skal smelte ind i teksten og eje sin egen
    indpakning. Maalt i Chromium: med luft meldte dokumentet 186 px hvor
    indholdet fyldte 162, saa rammen blev praecis 24 px for hoej. En
    ``margin:-12px`` i fragmentet kunne ikke baere rettelsen — den flyttede kun
    den visuelle kant, ikke maalet. Uden luft er maal og indhold samme tal.
    """
    raa = (html or "").strip()
    if not raa:
        raise WidgetFejl("html er tom — der er ingenting at vise")
    n = len(raa.encode("utf-8"))
    if n > MAX_HTML_BYTES:
        raise WidgetFejl(
            f"html er {n} bytes (hoejst {MAX_HTML_BYTES}) — en widget er en visning, "
            f"ikke en applikation"
        )
    if "<!doctype" in raa[:200].lower() or "<html" in raa[:200].lower():
        # Et helt dokument ville baere sin EGEN <head> og dermed sin egen
        # (manglende) CSP. Vi pakker fragmenter, saa CSP'en altid er vores.
        raise WidgetFejl(
            "send et HTML-FRAGMENT uden <html>/<head>/<!doctype> — dokumentet "
            "og dets sikkerheds-politik laegges af serveren"
        )
    t = (titel or "widget").replace("<", "").replace(">", "").strip() or "widget"
    # Maerket bages ind som en JSON-streng, saa en titel med citationstegn eller
    # en afsluttende `</script>` ikke kan bryde ud af scriptet.
    _SEND_PROMPT_JS = _SEND_PROMPT_JS_TMPL % _json.dumps(
        maerke(titel), ensure_ascii=False
    ).replace("</", "<\\/")
    _PALET_JS = _PALET_JS_TMPL % _json.dumps(list(PALET_NOEGLER)).replace("</", "<\\/")
    # Den levende bro (8/12-2026). Kun naar fladen faktisk abonnerer: en widget
    # uden en kilde skal ikke baere et script der venter paa noget der aldrig
    # kommer, eller et deskriptor-tag klienten ville proeve at aabne.
    _LIVE_JS = ""
    _LIVE_TAG = ""
    _LIVE_JS_TAG = ""
    if live:
        try:
            _stale_s = int(live.get("stale_efter_s") or LIVE_STALE_EFTER_S)
        except (TypeError, ValueError):
            _stale_s = LIVE_STALE_EFTER_S
        _LIVE_JS = _live_js(
            str(live.get("kilde") or ""), max(5, min(300, _stale_s)) * 1000,
            str(live.get("instans") or "")
        )
        _LIVE_TAG = _live_tag(live)
        _LIVE_JS_TAG = f"<script>{_LIVE_JS}</script>\n"
    return (
        f"{DOKUMENT_PRAEFIKS}"
        f"<title>{t}</title>\n"
        "<style>\n"
        f"  :root {{ color-scheme: light dark; {_palet_css()} }}\n"
        "  html,body { margin:0; padding:0; background:transparent; }\n"
        # 7/10-2026 (Bjoern): «widget i desk boer foelge stoerrelsen paa
        # widget'et — det ender i en frame med scroll». Aarsagen var her:
        # uden en overflow-regel kunne dokumentet selv scrolle internt, og
        # `scrollHeight` maaler saa kun det SYNLIGE — hoejden blev meldt for
        # lavt, og rammen fik sit eget rullepanel. Dokumentet skal vokse med
        # sit indhold, ikke klippe det: klienten saetter hoejden.
        #
        # 13/10-2026 — LINJEN HER VAR IKKE FEJLEN, og paastanden ovenfor staar
        # ved magt: `scrollHeight` maaler ALTID hele indholdet; det er
        # `clientHeight` der maaler det synlige. Jeg tilskrev foerst klippet
        # `overflow:hidden` og skiftede til `overflow:visible`. Maalt i Chrome i
        # en sandkasset iframe giver BEGGE former 724 px — `scrollHeight`
        # kollapser IKKE, og linjen var uskyldig.
        #
        # Den aegte aarsag var TIMING: klientens hoejde-script maalte SYNKRONT
        # ved parse, foer layoutet fandtes — 0 px ved parse, 724 px efter load,
        # samme dokument. Rettelsen ligger i `WidgetBlock.tsx`, ikke her.
        #
        # Vi beholder `overflow:visible` fordi et dokument der skal vokse med
        # sit indhold ikke skal klippe sig selv — men den baerer IKKE rettelsen.
        "  html,body { overflow:visible; }\n"
        "  body { font:14px/1.5 system-ui,-apple-system,'Segoe UI',sans-serif;\n"
        f"         {_BODY_LUFT if luft else _BODY_UDEN_LUFT} }}\n"
        "  a { pointer-events:none; text-decoration:none; color:inherit; }\n"
        "</style>\n"
        f"<script>{_SEND_PROMPT_JS}</script>\n"
        f"<script>{_PALET_JS}</script>\n"
        f"{_LIVE_JS_TAG}"
        "</head><body>\n"
        # Data ligger FOER model-markup: en widget der tegner ved parse skal
        # kunne laese den med det samme, ikke vente paa et load-event.
        f"{_data_tag(data)}"
        f"{_LIVE_TAG}"
        f"{raa}\n"
        "</body></html>\n"
    )


#: `jarvis.sendPrompt(tekst)` — widget'ens eneste vej TILBAGE i samtalen.
#:
#: Maerket foelger med i beskeden, saa klienten ikke skal kende formatet.
#: Klienten validerer alligevel afsender, form og takt: en widget koerer
#: model-skrevet JS, og en loekke der kalder sendPrompt ville ellers kunne
#: spamme samtalen.
_SEND_PROMPT_JS_TMPL = """
(function () {
  var MAERKE = %s;
  var portSend = typeof window.__jarvisPortSend === 'function' ? window.__jarvisPortSend : null;
  try { delete window.__jarvisPortSend; } catch (e) {}
  function send(tekst) {
    if (typeof tekst !== 'string') return false;
    var t = tekst.trim();
    if (!t) return false;
    var pakke = { type: 'jarvis-widget-prompt', tekst: t, maerke: MAERKE };
    try {
      if (portSend) {
        return portSend(pakke) !== false;
      } else if (window.ReactNativeWebView) {
        window.ReactNativeWebView.postMessage(JSON.stringify(pakke));
      } else {
        parent.postMessage(pakke, '*');
      }
      return true;
    } catch (e) { return false; }
  }
  window.jarvis = Object.freeze({ sendPrompt: send });
})();
"""

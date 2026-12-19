# Android-widgetbarriere: isoleret forsøg

Produktets widgetfallback forbliver lukket. Forsøget konstruerer en selvstændig
Android WebView med netværksindlæsning slået fra før første dokument, alle
subresource-forespørgsler afvist nativt, navigation afvist uden JS-callback,
fil-/indholdsadgang og vinduesoprettelse lukket samt eksplicit destruktion.
Ingen React Native-bro eller brugerdata kobles til forsøget.

Instrumentation skal sammenligne en positiv kontrol med den beskyttede view
mod en lokal server på en isoleret emulator. Negative prøver omfatter
subresources, fetch/XHR, navigation og sen lukning; brugbarhed og dækningshuller
skal angives. Dette beviser hverken alle Android-versioner, fysisk hardware,
iOS, Desk, alle browser-URL-schemes, RN-livscyklus eller server-egress. En
lokal fixtures succes giver ikke ret til at åbne produktfallbacken.

## Målt på Android 35-emulator

En almindelig WebView i appens proces nåede en lokal HTTP-server. Den første
native prøve med `blockNetworkLoads` og begge `shouldInterceptRequest`-overrides
stoppede image/fetch, men en WebSocket nåede alligevel serveren. Det er en
reproduceret sikkerhedsbrist; denne implementering findes kun i androidTest og
må ikke anvendes som produktbarriere. En samtidighedstest fandt også, at to
indlæsninger kunne påbegyndes før første callback; forsøgsviewet har nu en
synkron engangskontrol.

En service med `android:isolatedProcess=true` og dermed særskilt isoleret UID
kunne i denne emulator ikke konstruere WebView: `ViewConfiguration` fik en
null `IWindowManager`. Det er ikke bevis for, at alle andre isolerede
arkitekturer er umulige.

Et andet syntetisk forsøg brugte androidTest-APK'en som separat pakke/UID uden
INTERNET, en almindelig serviceproces og en WebView, som bevisligt udførte JS.
Billedindlæsning, fetch, XHR, WebSocket, iframe og top-level navigation nåede
ikke loopbackserveren; hver af de seks positive kontroller nåede den fra appens
almindelige WebView. Test-APK'en og servicen er kun et fixture. Testen beviser
ikke fysisk visning eller integration med React Native, input, livetid ved
processedød, anden Android-version, WebRTC/DNS, eksterne intents/andre apps,
permission-delegation eller korrekt installation/opdatering af en separat
hjælpe-APK. Uden signaturkontrolleret IPC, input-/outputkontrakt og bevis for
livscyklus kan dette ikke bruges til brugerdokumenter. Ingen iOS- eller
Desk-barriere følger af Android-resultatet.

Produktets fallback og pilot forbliver slukket. Serverens klassifikation er
fortsat afgrænset som beskrevet i widget-navigation-containment-notatet;
generativ HTML i tekst/SSE/history, fejlmærkede filer, andre filruter, gamle
arbejdere/klienter og allerede leverede bytes har særskilte begrænsninger.

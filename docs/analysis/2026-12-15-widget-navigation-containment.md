# Midlertidig afbrydelse af widget-HTML

Et dokument kan selv navigere en sandboxet iframe. `WindowProxy` overlever
navigation, så `postMessage('*')` kan levere live-data til det nye dokument,
og beskeder der ser ud til at komme fra vinduet kan forfalskes. Android
WebView-bibliotekets JS-navigationskontrol har timeout, og whitelist-behandling
kan åbne URL'er uden om widgetens callback. Hverken CSP eller JS-callback er
bevis for en netværksbarriere.

Desk WidgetBlock og mobil WidgetVedhaeftning/WidgetFlade viser derfor midlertidigt
utilgængelighed uden hentning eller HTML-rendering. Live-data og promptbro er
ligeledes lukket. Det stopper også legitime widgets, liveopdateringer og deres
prompts. Attachment-ruterne afviser dokumenterede `generated` HTML/XHTML-rækker
på både gammel og scoped adgangsvej, inkl. protected stream. Denne klassifikation
bygger på DB-metadata; den er ikke en generel indholdsklassifikation.

Dette er ikke en fuldstændig barriere for fejlmærket HTML, HTML i andre API'er
eller historik, publicerede filer, gamle serverprocesser/klienter eller data,
der allerede er leveret til et dokument. Et client-update kan ikke tilbagekalde
allerede udleverede bytes. Gamle widget-kompatibilitetstests, der forventer
aktiv rendering og bro, er nu uforenelige med den midlertidige lukning: to
Desk-suiter har 23 fejl og tre mobilsuiter 25 fejl. For
sikker genåbning kræves en dokumenteret native/browser-netværks- og
navigationsgrænse, testet på faktiske klienter, samt særskilt mixed-version-
og egressafklaring. Intet pilotflag aktiveres af denne ændring.

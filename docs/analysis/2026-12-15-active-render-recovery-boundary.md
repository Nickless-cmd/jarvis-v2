# Active render recovery: midlertidig afgrænsning

Render-ACK-piloten er som udgangspunkt slukket. En autentificeret aktiv
`render_failed` kan nu kun give den neutrale besked «Fladens visning kan ikke
bekræftes.» i samme tur. Den kopierer ikke fladens fakta til stream eller
persistens. Dermed er samme-tur-tekstfallback og specifikationens acceptpunkt 22
midlertidigt ikke opfyldt.

Årsagen er en reproduceret race: en ticket og et ACK kan være gyldige, når de
committes, hvorefter sessionens ejer eller generation ændres inden aktiv
recovery. Det eksisterende checkpoint bruger processens broker; efterfølgende
SSE-output, proxy og den generelle appendvej er ikke samlet bundet til den
oprindelige autoritet. En isoleret DB-kontrol før `yield` ville ikke binde den
senere transmission og persistens. Regressionen
`test_active_recovery_does_not_emit_after_owner_aba` holder kopierede fakta ude
efter et faktisk A→B→A-ejerskift.

Separat sen recovery fra en terminal ticket har sin egen scoped kontrakt og
begrænsninger; denne ændring er ikke bevis for at ledger-, fleet-, proxy- eller
crash-recovery generelt er sikker. For at genåbne samme-tur-fallback kræves et
samlet generationstilknyttet emissions- og lagringshegn, en defineret
lineariseringsgrænse, samt race- og toprocestests for ejerskift, sletning,
genskabelse, frakobling og genindlæsning.

## Tekstprojektionens kataloggrænse

Den eksisterende sene, scoped projektion dækker konservative, validerede
varianter af `stats`, `comparison`, `timeline`, `chart`, `maaling-over-tid`,
`table`, `keyvalue`, `progress`, `tree`, `leverance-status`, `callout`, `quote`,
`location`, `choices`, `beslutningsvalg`, `tool`, `form` og sammensatte `box`
med tilladte børn. Dækningen er ikke fuld: ukendte felter, klippede rækker,
markup og visse flydende tal eller for lange tekster afvises. Actions, tool- og
promptargumenter, kortkoordinater, kildelinkets URL og skjulte faner kopieres ikke.
En `location` med adresse og et gyldigt koordinatpar gengiver adressen;
koordinaterne bruges kun af den utilgængelige korthandling.

`code`, `diff` og `fil-diff` er ikke projekteret: vilkårligt kodeindhold skal
bevares byte- og Markdown-sikkert, herunder indlejrede fences, uden at blive
fortolket som en ny flade; det er endnu ikke bevist gennem både stream og
historik. `tabs` er ikke projekteret, da kun den aktive fane vises, og den
faktiske klienttilstand ikke kendes sikkert. `control` og `scene` er ikke
projekteret; deres synlige værdi og interpolerede udtryk afhænger af klientens
lokale tilstand. `html` er ikke projekteret, fordi vilkårlig interaktiv DOM ikke
har en klassificeret faktakontrakt. Disse typer degraderes generisk, og fuld
katalogparitet er dermed fortsat åben.

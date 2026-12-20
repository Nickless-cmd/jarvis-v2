# Én fold pr. tur — godkendt kontrakt

Godkendt i samtalen 20/12/2026 via interaktiv gennemspilning; brugeren har givet mandat til implementering, E2E, rigtige DeepSeek-kald, lokal appinstallation og videodemo.

Stream og pacing løber uafhængigt af foldet. Første synlige slutbesked fastlægger én uforanderlig foldgrænse pr. tur. Arbejdet før den glider sammen. Senere tools/runder må aldrig udløse en ny foldning, omklassificere slutbeskeden eller flytte grænsen. Sene runder er synlige til turen og den synlige strøm er færdig; derefter glider de væk på deres oprindelige plads. Manuel udfoldning viser både tidlige og sene runder kronologisk. Slutbesked og efterfølgende synteser bevares ordret som ét sammenhængende svar.

Billeder og videoer vises kun i præsentationen efter foldgrænsen, aldrig i arbejdsrunder, heller ikke ved manuel udfoldning. Publicering er ikke præsentation. Placering fra forfatterens svarmarkør respekteres. Uplacerede medier holdes tilbage, indtil svaret er afsluttet, og vises da efter svarteksten. Dette sidste er implementeringsvalget for medier uden markør; streamindholdet ændres ikke.

Chat og Code bruger den samme kontrakt og renderer. Rækkevisning og jævnstrøm skal være slået til ved accept.

Tilgang: udbyg den eksisterende fælles roundPresentation/ChatFlowPresentation fra 3aacf964a. Ingen parallel renderer eller tekstomskrivning. In-memory svaranker knyttes til turens identitet og kildens blokidentitet, så senere metadata ikke kan omklassificere et allerede vist svar. Ved reload bruges persistensens autoritative stempel.

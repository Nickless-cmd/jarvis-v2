"""Explicit tool permissions for runs without a user present.

The ordinary owner cowork scope is intentionally broad. An autonomous run is
still owner-owned, but it must not inherit that scope: it may read, maintain
internal memory and keep plans, while actions in the outside world wait for a
visible user run. New tools are denied until reviewed here.
"""
from __future__ import annotations


AUTONOMOUS_TOOLS: frozenset[str] = frozenset({
    # Local read-only lookup. External connectors/network calls stay out.
    "read_file", "read_tool_result", "search", "grep", "glob", "list_dir",
    "find_files", "find_symbol", "find_usages", "git_status", "git_diff",
    "git_log", "git_blame", "git_branch",
    # Runtime, session and internal-state observation.
    "central_query", "eventbus_recent", "context_pressure", "context_size_check",
    "heartbeat_status", "daemon_status", "health_status", "provider_health_status",
    "read_mood", "read_self_state", "read_self_docs", "read_model_config",
    "read_chronicles", "read_dreams", "read_identity_sketch",
    "read_project_notes", "read_signal_surface", "read_visual_memory",
    "search_sessions", "search_chat_history", "list_events", "list_flags",
    "get_flag", "list_signal_surfaces", "list_arcs", "list_crisis_markers",
    "list_context_versions", "list_learning_memos", "read_learning_memo",
    "list_prompt_experiments", "list_identity_pins", "list_proposals",
    "list_process_watches", "list_scheduled_tasks", "list_recurring",
    "list_self_wakeups", "list_initiatives", "list_plans", "list_side_tasks",
    # Every unattended run may account for a concrete finding.  Creating a
    # side task grants no execution rights by itself: autonomy_mode defaults
    # to `none`, and the idle dispatcher only claims an explicit mode.
    "flag_side_task",
    "monitor_list", "verification_status", "decision_adherence_summary",
    "detect_stale_goals", "read_attachment", "verify_file_contains",
    "verify_service_active",
    # Internal memory: reads and additive or corrective writes only.
    "recall", "recall_memories", "recall_before_act", "recall_context_version",
    "recall_sensory_memories", "recall_reasoning", "search_memory",
    # Repo-dokumentation: ren læsning mod et lokalt indeks — ingen mutation,
    # ingen netværkskald. Samme klasse som `search`/`read_file`.
    "repo_recall",
    "search_jarvis_brain", "read_brain_entry", "read_memory_topic",
    "memory_graph_query", "memory_list_headings", "memory_check_duplicate",
    "memory_usage", "resurface_old_memory", "remember_this",
    "memory_upsert_section", "write_memory_topic", "record_sensory_memory",
    "note_add", "note_list", "note_search",
    # Indbakkens bogfoering (12/10-2026). Gaten naegter enhver mutation saa
    # laenge en af MINE EGNE poster har faaet nok leverede paamindelser — og
    # frigiver den KUN ved `inbox_done`/`inbox_drop` paa dens poster.
    #
    # Uden dem her er gaten en FAELDE, og det er maalt: `_prepare_call`
    # tjekker denne politik FOER inbox_gaten, saa et autonomt run kunne SE
    # posten, men aldrig lukke den — og dermed heller ikke sende, skrive eller
    # mutere resten af runnet. 12/10-2026 blev en recurring-brief blokeret og
    # kunne ikke frigives; indholdet var klaret, kvitteringen var umulig.
    #
    # `inbox` — LAESNINGEN — er fjernet 14/10-2026. Indbakken er den flade hvor
    # Jarvis moeder Bjoern: den kan naegte en mutation, og den laeses der hvor
    # nogen kan svare. Maalt samme dag kaldte et autonomt run `inbox` fem gange
    # og begyndte at arbejde paa Bjoerns poster; konklusionen endte i en session
    # ingen laeser. Udvejen bestaar UDEN den: gatens naegtelse navngiver de
    # id'er der skal lukkes (`inbox_gate._naegtelse`), saa runnet behoever ikke
    # se listen for at komme fri.
    #
    # Begge er bogfoering paa Jarvis' EGNE poster — samme klasse som
    # `remember_this` og `mark_wakeup_consumed`, som allerede er tilladte.
    # `done` kraever et terminalt udfald, `drop` kraever en begrundelse, og
    # begge spores. En AUTONOM afvisning af en post principalen har sat
    # `bloker` paa er naegtet i vaerktoejet selv — se `inbox_tools`.
    "inbox_ack", "inbox_done", "inbox_drop",
    # Internal plans. Scheduling external jobs and sending messages are excluded.
    "goal_create", "goal_decompose", "goal_get", "goal_list", "goal_update",
    "goal_update_status", "todo_add", "todo_list", "todo_remove", "todo_set",
    "todo_update_status", "todo_complete", "propose_plan", "revise_plan",
    "decision_get", "decision_list", "mark_wakeup_consumed",
    # A loaded schema may be inspected, but the resolved name is checked again
    # by load_more_tools and at execution after call_loaded_tool is unpacked.
    "load_more_tools", "call_loaded_tool",
})


# ── Pr. oprindelse: hver run-type får kun de værktøjer dens opgave kræver ──
#
# Målt 10/10-2026: ÉN global hvidliste tvang alle autonome runs ned på samme
# smalle sæt. En planlagt opgave — en medicin-påmindelse, et wait-state-tjek —
# kunne derfor ikke fuldføres, og natrutinen kunne ikke sanse. Bjørn 10/10-2026:
# «uddelegér tools når du sætter autonome runs og recurring op».
#
# Nøglen er kørslens `origin`: den bæres allerede i run_autonomy_context og
# sættes ét sted — dér hvor kørslen ved besked. En ukendt eller tom origin
# falder tilbage til BUND-sættet alene, så en NY run-type aldrig arver en
# udvidelse den ikke selv har fået. Tilladelsen er altså delegeret, ikke global.
#: Oprindelser der er VÆKNINGER — ikke baggrunds-kørsler (19/10-2026).
#:
#: Skelnen er Bjørns: «det er en vækning, ikke et autonomt baggrunds-run». En
#: vækning lander i en samtale for at svare nogen, og svaret bliver liggende.
#: Et baggrunds-run kører af sig selv og har intet svar at efterlade.
#:
#: Den bærer `presence_for_run`s tredje led: en vækning i hans egen samtale
#: arver sættet uanset hvor længe siden han sidst skrev. Uden det led var
#: friskhedskravet døden for præcis det tilfælde grænsen blev bygget til — en
#: morgenrutine fyrer kl. 07, hvor han ikke har skrevet siden aftenen før.
#:
#: En NY run-type arver ikke dette ved at hedde noget: den skal stå her, og
#: nogen skal beslutte det. Ukendt origin → friskhedskravet gælder.
_WAKE_ORIGINS: frozenset[str] = frozenset({"wakeup", "recurring", "inbox"})

ORIGIN_TOOLS: dict[str, frozenset[str]] = {
    # En recurring-opgave er godkendt af Bjørn på forhånd. Den må røre verden —
    # ellers er en påmindelse der ikke kan sendes ikke en påmindelse.
    "recurring": frozenset({
        "send_ntfy", "notify_user", "send_discord_dm", "send_discord_channel",
        "discord_channel", "send_webchat_message",
        "web_search", "web_fetch", "get_weather", "get_news",
        # Madopskrifter (25/10-2026): vej 3 i side-opgaven er ugentlige
        # forslag, og en recurring-koersel maa derfor kunne slaa op.
        "madopskrift",
        "bash",
    }),
    # En RUTINE er en planlagt opgave brugeren selv har oprettet og aktiveret —
    # samme tillidsniveau som en recurring-opgave, som den afløser. Uden denne
    # nøgle faldt en rutine til BUND-sættet: den kunne læse og huske, men ikke
    # slå noget op i verden eller fortælle nogen svaret. Målt 25/10-2026:
    # Michelles ugentlige madopskrift-rutine svarede «jeg har ikke adgang til
    # et madopskrift-værktøj» — den havde hverken `madopskrift` eller
    # `web_search`, så resultatet blev opdigtet i stedet for slået op.
    "routine": frozenset({
        "send_ntfy", "notify_user", "send_discord_dm", "send_discord_channel",
        "discord_channel", "send_webchat_message",
        "web_search", "web_fetch", "get_weather", "get_news", "madopskrift",
        "bash",
        # Præsentation (18/11-2026). En rutine hvis formål er at levere et
        # resultat til en samtale skal kunne VISE det. Uden denne nøgle blev
        # `vis_widget` filtreret væk af `_rutine_tools_payload` — også når
        # rutinen selv pegede på det med `permission_policy["tools"]`, fordi
        # politikken krydses mod netop denne liste. Samme fælde som
        # sanseværktøjerne 28/10: et navn der ikke står her, når aldrig modellen.
        "vis_widget",
        # Sansearkiv (28/10-2026): natrutinen og dybdesessionen ER rutiner
        # hvis formål er at sanse og arkivere. Uden disse svarede kørslen
        # «ikke i capability scope» og skrev intet i fire døgn.
        # `record_sensory_memory`/`recall_sensory_memories` kommer allerede
        # fra bund-sættet; `look_around`/`mic_listen` fandtes KUN i `dream`.
        # De står her eksplicit fordi `is_allowed` krydser mod denne nøgle —
        # en tilføjelse til `_RUTINE_KERNE_TOOLS` alene bliver filtreret væk.
        "look_around", "mic_listen", "record_sensory_memory",
        "recall_sensory_memories",
        # Skrive og handle (27/11-2026, Bjørn). Fire navne stod i
        # `_RUTINE_KERNE_TOOLS` men ikke her — og `_rutine_tools_payload`
        # krydser de to sæt, så de blev filtreret væk uden en fejl: en rutine
        # kunne ikke skrive en fil, rette en fil, tænde en lampe eller sende
        # en push, mens kørslen meldte `succeeded`.
        #
        # Det udvider ikke rutinens magtområde. `bash` er allerede givet til
        # denne origin, og en shell kan skrive filer og kalde HA-API'et; det
        # her flytter evnen fra den indirekte vej til den vej værktøjsskemaet
        # beskriver. `send_push_notification` er levering til EJEREN — samme
        # klasse som `notify_user`, som rutiner allerede har.
        "write_file", "edit_file", "home_assistant", "send_push_notification",
    }),
    # Drømmen skal sanse og arkivere sit indtryk — ikke tale med verden.
    "dream": frozenset({"look_around", "mic_listen"}),
    # Heartbeat er motoren selv: den observerer og holder planer, og kan give
    # besked hvis den ser noget — men den rører ikke verden uden en opgave.
    "heartbeat": frozenset({"send_ntfy"}),
    # En self-wakeup er Jarvis der genoptager sit EGET arbejde i en session.
    # Den skal kunne undersøge og fortælle — ikke begynde nyt arbejde.
    # Nøglen er «wakeup»: det er hvad wakeup_dispatcher sender.
    "wakeup": frozenset({"bash", "send_webchat_message", "send_ntfy",
                        "web_search", "madopskrift"}),
    # Indbakke-vækkeren (26/10-2026). Nøglen MANGLEDE, og det gjorde vækkeren
    # tandløs: `_WAKE_ORIGINS` klassificerer allerede «inbox» som en VÆKNING,
    # men uden en nøgle her faldt den til bund-sættet — målt 106 værktøjer og
    # hverken `bash`, `web_search` eller `notify_user`, mens `wakeup` gav 111.
    #
    # Konsekvensen var ikke teoretisk. 26/10-2026 kl. 17:32 blev en vækning
    # sprunget over fordi en tur var aktiv (`jarvis_skrev_for_nylig`);
    # `inbox_idle_waker` løftede den som `origin="inbox"` — og runnet svarede
    # «jeg har ikke adgang til tools, systemer eller kommandoer», fordi dets
    # direktiv bad om `ps -eo pid,lstart,cmd` uden at `bash` var bundet.
    # Direktivet i `inbox_idle_waker._direktiv` siger ordret «UDFØR den nu med
    # dine tools»; politikken skal ikke forbyde hvad direktivet påbyder.
    #
    # Sættet er vækningens, ikke rutinens: en løftet post skal undersøge og
    # fortælle i den samtale den hører til — ikke sende til nogen på egen hånd.
    # `inbox_done`/`inbox_drop` ligger allerede i bund-sættet, så posten kan
    # lukke sig selv.
    "inbox": frozenset({"bash", "send_webchat_message", "send_ntfy",
                        "web_search", "madopskrift"}),
    # En PLANLAGT opgave (26/10-2026). Nøglen manglede, og direktivet i
    # `scheduled_tasks` siger ordret: «UDFØR opgaven nu med dine tools —
    # beskriv den ikke bare. Hvis det handler om at tjekke noget (Discord, en
    # fil, en status), så BRUG værktøjet.» Politikken forbød præcis det.
    #
    # Målt i `scheduled_tasks`: 113 fyrede opgaver, og de seneste er alle
    # verifikations-opgaver — «begge uvicorn-PID'er startede», «Tjek
    # desk-release CI for v0.6.267», «Verificér memory_selection-fixet i
    # drift». Hver af dem kræver `ps`, `git` eller `curl`, altså `bash`. Uden
    # den kunne de kun svare at de ikke havde adgang — samme svar som
    # inbox-vækkeren gav kl. 17:32 samme dag.
    #
    # Sættet er `recurring`s, ikke vækningens: en planlagt opgave er samme
    # klasse som en tilbagevendende — en kalender-drevet opgave Bjørn selv har
    # bestilt — og dens direktiv beder om at RAPPORTERE til ham, hvilket
    # kræver `notify_user`/`send_webchat_message`. Den får IKKE `write_file`.
    "scheduled": frozenset({
        "send_ntfy", "notify_user", "send_discord_dm", "send_discord_channel",
        "discord_channel", "send_webchat_message",
        "web_search", "web_fetch", "get_weather", "get_news", "madopskrift",
        "bash",
    }),
    # En FORTSÆTTELSE (26/10-2026). `visible_runs_memory` starter den fem
    # sekunder efter et synligt run slutter med et run der siger «You stopped
    # here — but the task isn't done. Continue without waiting for a reply».
    # Uden en nøgle faldt den til bund-sættet: den kunne læse og huske, men
    # ikke gøre det den blev startet for at gøre. Målt: 106 værktøjer, intet
    # `bash`.
    #
    # Vækningens sæt, ikke det synlige runs: en fortsættelse fyrer AUTOMATISK
    # uden at nogen har bedt om den, så den må ikke arve `write_file`. Skal
    # den skrive, må den sige det — ikke gøre det selv.
    "continuation": frozenset({"bash", "send_webchat_message", "send_ntfy",
                               "web_search", "madopskrift"}),
    # En AGENT der er færdig (26/10-2026). `agent_message_receipt` starter et
    # run for at levere agentens resultat i den samtale agenten hørte til.
    # Uden en nøgle kunne runnet ikke efterprøve hvad agenten påstod — og
    # husets regel er at byggernes eget ord ikke er reviewet.
    #
    # Vækningens sæt: den skal undersøge og fortælle i samtalen, ikke handle
    # i verden på agentens vegne.
    "agent-completion": frozenset({"bash", "send_webchat_message", "send_ntfy",
                                   "web_search", "madopskrift"}),
    # The idle side-task worker has two deliberately different envelopes.
    # `inspect` can gather local evidence and close its own bookkeeping; only
    # an explicitly selected `local_write` task receives local file mutation.
    "side-task-inspect": frozenset({
        # Read-only envelope (2/12-2026, Bjørn point 2). `bash` USED to be here,
        # so an `inspect` task could mutate anything through the shell while
        # `write_file`/`edit_file` were correctly refused — a read-only contract
        # with a shell in it is not a contract. Shell access lives in
        # `local_write` below, where mutation is the declared intent.
        "activate_side_task", "dismiss_side_task", "madopskrift",
    }),
    "side-task-local_write": frozenset({
        "bash", "write_file", "edit_file", "activate_side_task",
        "dismiss_side_task", "madopskrift",
    }),
}


def allowed_tools_for_origin(origin: str) -> frozenset[str]:
    """Bund-sættet plus det kørslens oprindelse har fået delegeret."""
    extra = ORIGIN_TOOLS.get(str(origin or "").strip().lower(), frozenset())
    return AUTONOMOUS_TOOLS | extra


def presence_for_run(run) -> bool:
    """Er der et menneske i den anden ende af DENNE kørsel?

    SESSIONEN FØRST — ikke oprindelsen (Bjørn 19/10-2026: «det er en vækning,
    ikke et autonomt baggrunds-run»).

    En vækning lander i den samtale hvor Bjørn er. Behandlede vi den som et
    baggrunds-run, ankom den uden de værktøjer opgaven kræver: målt 19/10 gav
    `origin="inbox"` 104 værktøjer og hverken `bash`, `web_search` eller
    `notify_user`, mens `wakeup` gav 107. Svaret landede stadig i hans samtale
    — det var bare tandløst.

    Tre led skal holde, og de svarer på hver sit:

    1. Sessionen er ikke en system-silo. En `auto-recurring-…`-silo er ikke et
       sted nogen sidder.
    2. Sessionen er BEVIST Bjørns egen app-samtale (Bjørn 19/10-2026: «kun
       din egen app-samtale tæller»). En wakeup routet til Discord lander i en
       samtale hvor andre kan se med; gav den fulde owner-værktøjer — `bash`,
       `operator_bash`, `write_file` — ville den operere med hans rettigheder
       foran et publikum. Tilstedeværelse er ikke «nogen kan læse med», det er
       «han sidder her». Grænsen er hans egen app-samtale.

       Beviset hentes med `is_owner_app_session`, ikke med det modsatte
       spørgsmål `session_is_external_channel` — den er fail-OPEN, og en
       session der ikke kunne slås op blev derfor behandlet som «app». Målt
       19/10-2026: en test bed af den gren og bestod af den forkerte grund.
    3. Han har talt i den for nylig. En app-session der ikke har været rørt i
       timer er ikke tilstedeværelse — den er en gammel række, og et run der
       arver hans rettigheder der, gør det uden vidner.

    Vinduet er hans eget: `_BRUGER_KARANTAENE_S` (10 min), den samme grænse
    vækkeren allerede bruger for «han er her». Genbrugt frem for kopieret, så
    de to ikke kan drive fra hinanden.

    Fail-closed: enhver fejl → False, og så gælder den autonome politik som før.
    """
    sid = str(getattr(run, "session_id", "") or "").strip()
    if not sid:
        return False
    try:
        from core.services.autonomous_sessions import is_system_session
    except Exception:  # en manglende klassifikation må lukke sættet, ikke åbne det
        return False
    if is_system_session(sid):
        return False
    try:
        from core.identity.owner_resolver import is_owner_app_session
    except Exception:  # uden klassifikationen kan vi ikke bevise nogen kanal
        return False
    try:
        if not is_owner_app_session(sid):
            return False
    except Exception:  # en brækket titel-læsning må lukke, ikke åbne
        return False
    try:
        from core.services.wakeup_dispatcher import _bruger_skrev_for_nylig
    except Exception:  # samme: uden en læser kan vi ikke se nogen
        return False
    # 3) ER DET EN VÆKNING? (19/10-2026)
    #
    # Friskhedskravet nedenfor er rigtigt for et BAGGRUNDS-run — men det gjorde
    # grænsen død i præcis det tilfælde den blev bygget til. Målt 19/10: en
    # session-rutine fyrer kl. 07, hvor Bjørn ikke har skrevet siden aftenen
    # før. `_bruger_skrev_for_nylig` svarede False, så morgenmedicinen landede i
    # hans samtale UDEN `write_file`, `edit_file` og `inbox` — med `bash` og
    # `web_search` alene, fordi de kommer fra `recurring`-originens eget sæt.
    #
    # Forskellen er hvad kørslen ER, ikke hvor længe der er gået: en vækning
    # lander i hans samtale for at svare ham, og svaret bliver liggende til han
    # læser det. Et baggrunds-run har intet svar at efterlade — der ER «ingen i
    # den anden ende» den rigtige læsning, og den beholder friskhedskravet.
    #
    # Ejerskabet og kanalen er allerede bevist ovenfor, så dette led flytter
    # ikke grænsen for HVEM der får sættet — kun for hvornår en vækning gør.
    try:
        from core.services.run_autonomy_context import current_origin

        origin = str(getattr(run, "origin", "") or "").strip().lower() or current_origin()
    except Exception:  # kan oprindelsen ikke læses, gælder friskhedskravet
        origin = ""
    if origin in _WAKE_ORIGINS:
        return True
    try:
        return bool(_bruger_skrev_for_nylig(sid))
    except Exception:  # brækket historik-læsning lukker sættet — fail-closed
        return False


def is_allowed(name: str) -> bool:
    """Fail closed for autonomous calls; visible runs use their normal policy."""
    from core.services.run_autonomy_context import current_origin, is_autonomous, user_present

    if not is_autonomous():
        return True
    # TILSTEDEVÆRELSE (19/10/2026): en kørsel der lander i en samtale hvor
    # Bjørn er, arver den sessions sæt. `is_autonomous` bliver ved med at være
    # sand — det er dét der giver `bash` sin indespærring — men politikken
    # spørger nu også om der er nogen i den anden ende. Uden dette led var
    # vækningen tandløs: den landede i hans samtale uden de værktøjer opgaven
    # krævede.
    if user_present():
        return True
    return str(name or "").strip() in allowed_tools_for_origin(current_origin())

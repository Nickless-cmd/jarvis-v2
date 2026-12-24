"""Modelvalg for agenter: premium-agentpulje -> ejerafhaengig fallback (agent-contract-v1 D, spec 7.1).

Raekkefoelgen er en regel, ikke en praeference:

1. ``explicit`` - kun hvis modellen er blandt ejerens tilladte ruter OG ikke er DeepSeek-API'et mens
   puljen har en egnet kandidat. Et haardt krav der ikke kan opfyldes fejler; en praeference falder
   tilbage til puljen.
2. ``agent_pool`` - de betalte (premium) kandidater i agent-lanen, rangeret af ``central_route``.
   Puljen er foerst udtoemt naar HVER kandidat er afvist paa dokumenteret grundlag; en fejl paa den
   oeverste model er ikke udtoemning.
3. Udtoemt pulje, derefter ejeren: Bjoern -> ``owner_deepseek_fallback`` (under budget); alle andre ->
   ``cheap_lane_fallback`` (en faktisk egnet gratis rute; en tom/degraderet bund er et afslag).
4. Ellers ``MODEL_UNAVAILABLE`` med alle aarsager.

DeepSeek-API'et (``OWNER_ONLY_PROVIDERS``) er Bjoerns penge. Det naas aldrig for en anden ejer - hverken
som eksplicit valg, rollemodel, retry, barnebarn eller default - og rettigheden kontrolleres igen VED
providerkaldet (``guard_call``), ikke kun her. Ejeren kommer fra den autentificerede opgave, aldrig fra
et toolargument.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

OWNER_ONLY_PROVIDERS: frozenset[str] = frozenset({"deepseek", "claude-cli", "codex-cli", "agy-cli"})
DEFAULT_OWNER_FALLBACK = ("deepseek", "deepseek-v4-flash")
TOOL_CAPABILITY_FLOOR = 0.6          # samme gulv som agent_runtime_spawn bruger for vaerktoejsroller
DEFAULT_EST_TOKENS = 20_000


def _navnet_udsiger_svaghed(model: str) -> bool:
    """Udsiger MODELNAVNET selv at modellen er lille — eller er det bare ukendt?

    ``_model_capability`` gaetter ud fra navnet og falder tilbage paa 0.45 naar
    navnet intet siger. Det tal er fint til at RANGERE kandidater, men som DOER
    lukker det ruter der virker: ``codex-cli/default`` har hverken parameter-tal
    eller kendt familie og blev afvist med ``kapabilitet:under_vaerktoejsgulvet``
    — ikke fordi nogen har maalt den svag, men fordi funktionen ikke kender
    navnet. MAALT 18/11-2026: den rute leverede filer hele dagen.

    Derfor spoerger doeren her, om navnet faktisk BAERER et svaghedstegn. Goer
    det ikke, er der intet grundlag for at lukke — samme fail-open som
    ``kan_kalde_vaerktoejer`` bruger for umaalte modeller.
    """
    from core.services.central_route import _WEAK_MARKERS

    m = (model or "").lower()
    if any(k in m for k in _WEAK_MARKERS):
        return True
    # Et lille parameter-tal skrevet ind i navnet (7b, 3b, 1.8b) er ogsaa et
    # udsagn — men kun naar det staar som en stoerrelse, ikke som en dato.
    import re as _re
    for num, unit in _re.findall(r"(\d+(?:\.\d+)?)\s*([bm])\b", m):
        try:
            stoerrelse = float(num) * (0.001 if unit == "m" else 1.0)
        except ValueError:  # regex'en giver kun tal; en ikke-parsbar streng siger intet om modellen
            continue
        if stoerrelse < 12:
            return True
    return False


MAX_REJECTED = 40          # CT105 maalte 86 afvisninger for en almindelig bruger; raekken skal ikke vokse med dem


def _capped(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(rows) <= MAX_REJECTED:
        return rows
    return rows[:MAX_REJECTED] + [{"stage": "summary", "provider": "", "model": "",
                                   "reason": f"{len(rows) - MAX_REJECTED}_flere_afvisninger_udeladt"}]


class ModelUnavailable(RuntimeError):
    """``MODEL_UNAVAILABLE``: ingen tilladt rute. ``reasons`` er hver afvisning med aarsag."""

    code = "MODEL_UNAVAILABLE"

    def __init__(self, detail: str, reasons: list[dict[str, Any]] | None = None) -> None:
        super().__init__(detail)
        self.detail, self.reasons = detail, _capped(list(reasons or []))


class ProviderDenied(RuntimeError):
    """Ejeren maa ikke bruge denne provider (haandhaevet ved selve kaldet)."""

    code = "POLICY_DENIED"


# --------------------------------------------------------------- ejer og rettigheder


def is_platform_owner(owner_user_id: str) -> bool:
    """Bjoern? Fail-closed: kan ejeren ikke afgoeres, er svaret nej."""
    uid = str(owner_user_id or "").strip()
    if not uid:
        return False
    try:
        from core.identity.owner_resolver import owner_user_id as platform_owner
        platform = str(platform_owner() or "").strip()
    except Exception:
        logger.warning("platformens ejer kunne ikke afgoeres - behandler %r som ikke-ejer", uid,
                       exc_info=True)
        return False
    if not platform:
        return False
    if uid == platform:
        return True
    # 24/12-2026: samme person har to former — Discord-id'et (owner_resolver) og
    # den kanoniske principal som chat_sessions.owner_user_id bærer. En vækning i
    # ejerens egen session udledte principalen og blev afvist på rå sammenligning.
    # resolve_canonical_identity er fail-closed (None ved tvetydighed/ukendt), og
    # begge sider skal kanonisere til et ikke-tomt, ens id — en fremmed ejer
    # kanoniserer til sig selv (eller None) og afvises fortsat.
    try:
        from core.services.routine_migration import resolve_canonical_identity
        canon_uid = resolve_canonical_identity(uid)
        canon_platform = resolve_canonical_identity(platform)
    except Exception:
        logger.warning("kanonisering af ejer fejlede - behandler %r som ikke-ejer", uid,
                       exc_info=True)
        return False
    return bool(canon_uid) and canon_uid == canon_platform


def provider_denied_reason(owner_user_id: str, provider: str) -> str:
    """Tom streng = tilladt, ellers aarsagen."""
    if str(provider or "").strip() in OWNER_ONLY_PROVIDERS and not is_platform_owner(owner_user_id):
        return f"{provider}_er_kun_for_platformens_ejer"
    return ""


def guard_call(*, owner_user_id: str, provider: str, model: str = "") -> None:
    """Kontrollen VED providerkaldet. Kaldes af hver modelanmodning for en bundet agent."""
    if not str(owner_user_id or "").strip():
        raise ProviderDenied("agenten har ingen autentificeret ejer")
    if (why := provider_denied_reason(owner_user_id, provider)):
        raise ProviderDenied(f"{provider}/{model}: {why}")


# --------------------------------------------------------------- kandidater


def _agent_candidates(*, role: str, min_tokens: int, exclude: frozenset[str],
                      allow_paid: bool) -> list[tuple[str, str]]:
    from core.services import central_route
    scored = central_route._scored_candidates(
        "agent", {"kind": role, "min_tokens": min_tokens, "allow_paid": allow_paid}, exclude)
    return [(p, m) for _c, _r, p, m in scored]


def _cost_class(provider: str) -> str:
    from core.services.cheap_provider_runtime_adapters import provider_cost_class
    return provider_cost_class(provider)


def _evaluate(provider: str, model: str, *, owner: str, role: str, needs_tools: bool) -> tuple[str, bool]:
    """(afvisningsaarsag eller '', fitness_ukendt)."""
    if (why := provider_denied_reason(owner, provider)):
        return why, False
    ukendt = False
    try:
        from core.services.agent_model_fitness import er_blokeret
        if er_blokeret(provider, model, rolle=role):
            return "fitness:maalt_uegnet", False
    except Exception:
        logger.warning("fitness-kontrollen fejlede for %s/%s - ukendt, ikke godkendt", provider, model,
                       exc_info=True)
        ukendt = True
    if needs_tools:
        from core.services.central_route import _model_capability
        from core.services.tool_calling_evidence import kan_kalde_vaerktoejer
        if not kan_kalde_vaerktoejer(provider, model):
            return "kapabilitet:maalt_til_ikke_at_kalde_vaerktoejer", ukendt
        if _navnet_udsiger_svaghed(model) and _model_capability(provider, model) < TOOL_CAPABILITY_FLOOR:
            return "kapabilitet:under_vaerktoejsgulvet", ukendt
    return "", ukendt


def _split_requested(requested: str) -> tuple[str, str]:
    """('provider','model') for ``provider/model`` eller et bart modelnavn fra kataloget; ellers ('','')."""
    from core.services.cheap_provider_runtime_adapters import CHEAP_PROVIDER_DEFAULTS
    req = str(requested or "").strip()
    if not req:
        return "", ""
    from core.services.agent_cli_backend import parse_preference
    cli = parse_preference(req)
    if cli is not None:
        return cli
    if "/" in req:
        prov, _, mod = req.partition("/")
        if prov in CHEAP_PROVIDER_DEFAULTS and mod:
            return prov, mod
    owners = [p for p, cfg in CHEAP_PROVIDER_DEFAULTS.items()
              if req in (cfg.get("static_models") or [])]
    if len(owners) == 1:
        return owners[0], req
    if "deepseek" in owners:        # DeepSeek-navne maa aldrig staa uafklaret
        return "deepseek", req
    return "", ""


def _deepseek_budget_reason() -> str:
    """Tom = indenfor budget. Fail-closed: et ukendt budget er et afslag, ikke et ja."""
    try:
        from core.costing.ledger import today_cost
        from core.services.cost_optimization_daemon import _load_budgets
        cap = float((_load_budgets() or {}).get("cost_daily_budget_usd", 0) or 0)
        if cap <= 0:
            return "budget:ukendt_dagsloft"
        spent = float(today_cost() or 0.0)
    except Exception:
        logger.warning("DeepSeek-budgettet kunne ikke laeses", exc_info=True)
        return "budget:kunne_ikke_laeses"
    return "" if spent < cap else f"budget:dagsloftet_naaet({spent:.2f}/{cap:.2f})"


def _estimate_cost(provider: str, model: str, budget_tokens: int) -> dict[str, Any]:
    tokens = int(budget_tokens or 0) or DEFAULT_EST_TOKENS
    if provider in {"claude-cli", "codex-cli", "agy-cli"}:
        return {"estimated_cost_usd": None, "cost_basis": "abonnements_cli_kvote", "tokens": tokens}
    if provider == "deepseek":
        from core.services.cheap_provider_runtime_adapters import _estimate_deepseek_cost
        usd = float(_estimate_deepseek_cost({"model": model, "prompt_tokens": int(tokens * 0.7),
                                             "completion_tokens": int(tokens * 0.3)}))
        return {"estimated_cost_usd": round(usd, 6), "cost_basis": "deepseek_prisliste", "tokens": tokens}
    if _cost_class(provider) == "paid":
        return {"estimated_cost_usd": None, "cost_basis": "premium_request_uden_dollarpris",
                "tokens": tokens}
    return {"estimated_cost_usd": 0.0, "cost_basis": "gratis", "tokens": tokens}


# --------------------------------------------------------------- CLI-modellen pr. rolle

#: Rolle -> CLI-model. Aksen er «taenkning paa den staerke, haandvaerk paa den
#: billige» — samme akse som Claude Codes eget ``opusplan``-alias («Opus in plan
#: mode, Sonnet otherwise», maalt i version 2.1.161). Aliaset er FJERNET i 2.1.318,
#: saa det kan ikke arves; valget maa traeffes her.
#:
#: Aksen er ikke «lille budget = billig model». En planner bruger faa tokens (p90
#: 12.792), men en daarlig PLAN forgrener sig i alt det efterfoelgende arbejde, og
#: en critic der overser fejlen sender den i drift. Bygge- og laese-rollerne fejler
#: derimod lokalt og fanges af test eller critic.
#:
#: Maalt 10/11-2026: claude-cli brugte 215.000 tokens paa 21 koersler, ALLE med
#: model=``default`` — CLI'ens egen dyreste. Valget blev aldrig taget.
#:
#: Kun ``claude-cli`` staar her. ``codex-cli`` har ingen maalbar model-liste i sin
#: ``--help``, og et gættet modelnavn ville fejle hele koerslen i stedet for at
#: spare kvote.
_CLI_MODEL_FOR_ROLE: dict[str, str] = {
    "planner": "opus",
    "critic": "opus",
    "executor": "sonnet",
    "researcher": "sonnet",
    "watcher": "sonnet",
}

#: Ukendt rolle faar den billige: en forkert billig model koster en gentagelse, en
#: forkert dyr model koster kvote hver gang.
_CLI_MODEL_FALLBACK = "sonnet"


def _cli_model_for(provider: str, role: str, requested: str) -> str:
    """Rollens model — men KUN naar intet valg er taget.

    ``default`` er ikke et modelnavn; det er FRAVAERET af et valg, og
    ``agent_cli_backend._command`` sender derfor slet ikke ``--model``. Det er samme
    regel som ``_budget_for``: udledning maa kun udfylde et fravaer, aldrig overrule
    et valg. Skriver nogen ``claude-cli/opus``, er det deres beslutning.
    """
    valgt = str(requested or "").strip()
    if valgt and valgt != "default":
        return valgt
    if str(provider or "") != "claude-cli":
        return valgt or "default"
    return _CLI_MODEL_FOR_ROLE.get(str(role or "").strip().lower(), _CLI_MODEL_FALLBACK)


# --------------------------------------------------------------- beslutningen


def decide_route(*, owner_user_id: str, requested_model: str = "", hard: bool = False,
                 role: str = "researcher", needs_tools: bool = True, min_tokens: int = 0,
                 budget_tokens: int = 0, exclude: frozenset[str] = frozenset()) -> dict[str, Any]:
    """Faststil ruten FOER agenten oprettes. Rejser ``ModelUnavailable`` hvis ingen rute er tilladt."""
    owner = str(owner_user_id or "").strip()
    if not owner:
        raise ModelUnavailable("ejeren er ukendt", [{"stage": "owner", "reason": "owner_ukendt"}])
    owner_is_platform = is_platform_owner(owner)
    rejected: list[dict[str, Any]] = []
    fitness_ukendt = False

    def reject(stage: str, p: str, m: str, why: str) -> None:
        row = {"stage": stage, "provider": p, "model": m, "reason": why}
        # Ejerens eget krav staar FOERST: det er den afgoerende aarsag, ikke de maalte uegnede modeller
        rejected.insert(0, row) if stage == "explicit" else rejected.append(row)

    pool_ok: list[tuple[str, str]] = []
    for p, m in _agent_candidates(role=role, min_tokens=min_tokens, exclude=exclude, allow_paid=True):
        if _cost_class(p) != "paid":
            continue                                   # puljen er de betalte premium-kandidater
        why, ukendt = _evaluate(p, m, owner=owner, role=role, needs_tools=needs_tools)
        fitness_ukendt = fitness_ukendt or ukendt
        if why:
            reject("agent_pool", p, m, why)
        else:
            pool_ok.append((p, m))

    # NEDFLYTNING paa LEVERINGSSIGNAL: ruter der maalt ikke faerdiggoer skrivearbejde
    # (AGENT_NO_WRITE) staar sidst i puljen for skriveroller. Ikke fjernet, kun
    # rangeret ned; laeseroller beroeres ikke. Stabil sortering bevarer ellers raekkefoelgen.
    nedflyttet: set[tuple[str, str]] = set()
    try:
        from core.services.agent_model_fitness import skal_nedflyttes
        nedflyttet = {(p, m) for p, m in pool_ok if skal_nedflyttes(p, m, rolle=role)}
        if nedflyttet:
            pool_ok = [pm for pm in pool_ok if pm not in nedflyttet]
            for p, m in nedflyttet:
                rejected.append({"stage": "agent_pool", "provider": p, "model": m,
                                 "reason": "levering:nedflyttet_hoej_fejlrate_paa_skriverolle"})
    except Exception:
        logger.warning("leveringssignalet fejlede - ingen nedflytning", exc_info=True)

    chain: list[dict[str, str]] = []

    def add(source: str, p: str, m: str) -> None:
        if not any(c["provider"] == p and c["model"] == m for c in chain):
            chain.append({"route_source": source, "provider": p, "model": m})

    from core.services.agent_cli_backend import is_cli_provider

    wants_deepseek_model = ""
    requested = str(requested_model or "").strip()
    if requested:
        rp, rm = _split_requested(requested)
        if not rp:
            reject("explicit", requested, "", "ukendt_model")
            if hard:
                raise ModelUnavailable(f"modelkravet {requested!r} kan ikke opfyldes", rejected)
        elif is_cli_provider(rp):
            if (why := provider_denied_reason(owner, rp)):
                reject("explicit", rp, rm, why)
            else:
                from core.services.agent_cli_backend import admission_reason
                try:
                    why = admission_reason(rp, rm)
                except TypeError:
                    # Test-mocks binder ofte et ét-argument lambda. Kaldet
                    # falder tilbage til provider-only saa de mocks bliver
                    # ved med at virke; produktionens funktion tager begge.
                    why = admission_reason(rp)
                if why:
                    reject("explicit", rp, rm, why)
                else:
                    add("explicit", rp, _cli_model_for(rp, role, rm))
            if hard and not chain:
                raise ModelUnavailable(f"modelkravet {rp}/{rm} kan ikke opfyldes", rejected)
        elif rp in OWNER_ONLY_PROVIDERS:
            if (why := provider_denied_reason(owner, rp)):
                reject("explicit", rp, rm, why)
                if hard:
                    raise ModelUnavailable(f"modelkravet {rp}/{rm} er ikke tilladt for ejeren", rejected)
            elif pool_ok:
                reject("explicit", rp, rm, "agentpuljen_har_en_egnet_kandidat")
                if hard:
                    raise ModelUnavailable(f"modelkravet {rp}/{rm} afvises mens puljen har en egnet "
                                           "kandidat", rejected)
            else:
                wants_deepseek_model = rm
        else:
            allowed = {(p, m) for p, m in _agent_candidates(role=role, min_tokens=min_tokens,
                                                           exclude=exclude, allow_paid=True)}
            if (rp, rm) not in allowed:
                reject("explicit", rp, rm, "ikke_i_ejerens_tilladte_ruter")
            else:
                why, ukendt = _evaluate(rp, rm, owner=owner, role=role, needs_tools=needs_tools)
                fitness_ukendt = fitness_ukendt or ukendt
                if why:
                    reject("explicit", rp, rm, why)
                else:
                    add("explicit", rp, rm)
            if hard and not chain:
                raise ModelUnavailable(f"modelkravet {rp}/{rm} kan ikke opfyldes", rejected)

    if not (hard and chain):
        for p, m in pool_ok:
            add("agent_pool", p, m)
        # Ejerens fallback staar ALTID efter puljens kandidater i kaeden: runtime proever andre
        # puljekandidater foer den, og den er det eneste valg naar puljen er udtoemt.
        if owner_is_platform:
            dp, dm = DEFAULT_OWNER_FALLBACK[0], wants_deepseek_model or DEFAULT_OWNER_FALLBACK[1]
            if (why := _deepseek_budget_reason()):
                reject("owner_deepseek_fallback", dp, dm, why)
            else:
                add("owner_deepseek_fallback", dp, dm)
        else:
            from core.services.cheap_lane_floor import floor_targets
            for p, m in _agent_candidates(role=role, min_tokens=min_tokens, exclude=exclude,
                                          allow_paid=False):
                if _cost_class(p) == "paid":
                    continue
                why, ukendt = _evaluate(p, m, owner=owner, role=role, needs_tools=needs_tools)
                fitness_ukendt = fitness_ukendt or ukendt
                if why:
                    reject("cheap_lane_fallback", p, m, why)
                else:
                    add("cheap_lane_fallback", p, m)
            if not chain:
                reject("cheap_lane_fallback", "", "",
                       "ingen_egnet_kandidat" if floor_targets() else "bunden_er_tom")
        # Nedflyttede ruter er sidste udvej: stadig mulige, men efter alt der ikke fejler.
        for p, m in sorted(nedflyttet):
            add("agent_pool_nedflyttet", p, m)
    if not chain:
        raise ModelUnavailable("ingen tilladt og egnet model", rejected)
    if hard and requested:
        # FAIL CLOSED: et haardt modelkrav forlader aldrig sit eget lag. Hovedet skal vaere den bestilte
        # rute (eller ejerens deepseek-valg), og intet fra et senere lag maa staa i kaeden som failover.
        _hoved = chain[0]["route_source"]
        if _hoved not in ("explicit", "owner_deepseek_fallback") or (
                _hoved == "owner_deepseek_fallback" and not wants_deepseek_model):
            raise ModelUnavailable(f"modelkravet {requested!r} kan ikke opfyldes uden at skifte rute", rejected)
        chain = [c for c in chain if c["route_source"] == _hoved]
    head = chain[0]
    # Kvoten foelger med bestillingen, ikke kun naar den blokerer. Uden den
    # er den ugentlige kvote foerst synlig i det oejeblik den har stoppet
    # arbejdet — og saa er det for sent at vaelge en anden rute.
    _quota: dict[str, Any] = {}
    if head["provider"] in {"claude-cli", "codex-cli", "agy-cli"}:
        from core.services.agent_cli_backend import _QUOTA_BACKEND
        from core.services.dispatch_quota import quota_advisory

        _quota = quota_advisory(_QUOTA_BACKEND[head["provider"]])
    # SPOR: et afvist (ikke-haardt) modelønske erstattet af en anden rute maa ikke ske tavst.
    substitution: dict[str, Any] = {}
    if requested and head["route_source"] != "explicit":
        why_rows = [r for r in rejected if r.get("stage") == "explicit"]
        substitution = {
            "requested": requested,
            "actual": f"{head['provider']}/{head['model']}",
            "actual_route_source": head["route_source"],
            "reason": "; ".join(str(r.get("reason") or "") for r in why_rows) or "ukendt_afvisning",
        }
        # (10/12-2026) Erstatningen stod KUN i svar-JSON'en, som kalderen skal huske at læse.
        # Målt 10/12: syv agenter kørte på en død premium-pulje fordi `ukendt_model` blev
        # behandlet som en stille præference. Nu står den i loggen, hvor den bliver set.
        logger.warning("agentruten erstattede det bestilte modelvalg: %s -> %s (%s)",
                       requested, substitution["actual"], substitution["reason"])
    return {"contract": "agent-route-v1", "route_source": head["route_source"],
            "substitution": substitution,
            "provider": head["provider"], "model": head["model"], "candidates": chain,
            "rejected": _capped(rejected), "rejected_total": len(rejected), "owner_user_id": owner, "hard": bool(hard),
            "requested_model": requested, "role": role, "fitness_ukendt": fitness_ukendt,
            "decided_at": datetime.now(UTC).isoformat(),
            "quota": _quota,
            **_estimate_cost(head["provider"], head["model"], budget_tokens)}

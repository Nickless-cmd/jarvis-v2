"""Candidate discovery and ordering shared by the primary and central cheap routes."""
from __future__ import annotations

from core.services import cheap_lane_timing as probe


def build_candidates(
    *, include_public_proxy: bool, skip_providers: frozenset[str] = frozenset()
) -> list[dict[str, object]]:
    """Build candidates with the same live provider and quota dependencies as selection."""
    from core.services import cheap_provider_runtime_selection as selection

    registry = probe.call("registry", selection.load_provider_router_registry)
    provider_entries = {
        str(item.get("provider") or "").strip(): item
        for item in registry.get("providers") or []
        if bool(item.get("enabled", True))
    }
    # Slået fra i registret. Løkken over katalogets static_models nedenfor slog
    # op i `provider_entries` (kun de TÆNDTE) og fik {} for en slukket udbyder —
    # og tilføjede den så alligevel. `enabled: false` virkede altså kun for
    # modeller registreret i selve registret (fundet 17/9-2026 da cerebras,
    # cline og requesty skulle slukkes).
    deaktiverede = {
        str(item.get("provider") or "").strip()
        for item in registry.get("providers") or []
        if not bool(item.get("enabled", True))
    }
    candidates: list[dict[str, object]] = []
    seen: set[tuple[str, str]] = set()
    emitted: set[tuple[str, str, str]] = set()
    multiprofile = selection._flag_multiprofile()
    roundrobin = multiprofile and selection._flag_profile_roundrobin()
    # A (2026-07-24): rotate profile emit-order per provider ONCE per call (shared
    # across the model loop and the static-models loop) so the account split is
    # consistent within a call and advances between calls.
    call_rr: dict[str, list[str]] = {}
    if multiprofile:
        from core.services.auth_profile_scan import ready_profiles_for

    # 24/10-2026: memoizér readiness per unik (provider, profile)-slot INDE for
    # ét kald. Målt før: tre modeller hos samme provider læste de samme
    # credentials tre gange, og hvert `selection.provider_auth_ready()` læser både
    # state.json og credentials.json. Ét svar skal ikke koste seks fil-læsninger.
    _slot_ready: dict[tuple[str, str], bool] = {}

    def _ready_for(prov: str, prof: str) -> bool:
        key = (prov, prof)
        if key not in _slot_ready:
            _slot_ready[key] = probe.call(
                "auth_ready", selection.provider_auth_ready, provider=prov, auth_profile=prof
            )
        return _slot_ready[key]

    def _profiles_for(prov: str, fallback_profile: str) -> list[str]:
        if not multiprofile:
            return [fallback_profile]
        if roundrobin:
            if prov not in call_rr:
                profiles = list(probe.call("profiles", ready_profiles_for, prov))
                call_rr[prov] = selection._roundrobin_profiles(prov, profiles)
            return call_rr[prov]
        return list(probe.call("profiles", ready_profiles_for, prov))

    with probe.span("registry_models"):
        for item in registry.get("models") or []:
            if not bool(item.get("enabled", True)):
                # Samme hul på modelniveau: `continue` FØR `seen.add` lod løkken over
                # katalogets static_models tilføje modellen igen. Ugeprøven slog
                # hy3-free, laguna og copilots sonnet-4.6 fra 14/9 — og de blev
                # kaldt videre (fundet 17/9-2026).
                if str(item.get("lane") or "").strip() == "cheap":
                    seen.add((str(item.get("provider") or "").strip(), str(item.get("model") or "").strip()))
                continue
            if str(item.get("lane") or "").strip() != "cheap":
                continue
            provider = str(item.get("provider") or "").strip()
            model = str(item.get("model") or "").strip()
            if provider in ("ollamafreeapi", "arko") and not include_public_proxy:
                # Both are third-party public-proxy lanes — only enabled when
                # callers explicitly opt in (e.g. final-fallback chains).
                continue
            if skip_providers and provider in skip_providers:
                continue
            if not provider or not model:
                continue
            key = (provider, model)
            if key in seen:
                continue
            seen.add(key)
            provider_entry = provider_entries.get(provider, {})
            defaults = selection.provider_runtime_defaults(provider)
            registry_profile = str(provider_entry.get("auth_profile") or "").strip()
            # Multiprofil (flag ON): én kandidat pr. klar auth-profil for provideren.
            # Flag OFF (default): uændret — kun registry-entry'ens egen auth_profile.
            # roundrobin (flag ON): profil-rækkefølgen roteres pr. kald (se _profiles_for).
            auth_profiles = _profiles_for(provider, registry_profile)
            for auth_profile in auth_profiles:
                triple = (provider, model, auth_profile)
                if triple in emitted:
                    continue
                emitted.add(triple)
                candidates.append(
                    {
                        "active": True,
                        "lane": "cheap",
                        "provider": provider,
                        "model": model,
                        "auth_profile": auth_profile,
                        "auth_mode": str(provider_entry.get("auth_mode") or "").strip(),
                        "base_url": str(provider_entry.get("base_url") or defaults.get("base_url") or "").strip(),
                        "credentials_ready": _ready_for(provider, auth_profile),
                        "priority": int(defaults.get("priority") or 9999),
                        "rpm_limit": defaults.get("rpm_limit"),
                        "daily_limit": defaults.get("daily_limit"),
                        "daily_neurons": defaults.get("daily_neurons"),
                        "routing_bias": float(item.get("routing_bias") or 0.0),
                        "source": "provider-router-registry",
                        "updated_at": str(item.get("updated_at") or ""),
                    }
                )
    # Phase D (2026-05-14): also inject models from provider defaults' static_models
    # for providers that have no explicit model entries in the registry.
    # This lets us remove redundant model entries for providers like opencode
    # whose models are already declared in selection.CHEAP_PROVIDER_DEFAULTS.
    with probe.span("static_models"):
        for provider_name, provider_cfg in selection.CHEAP_PROVIDER_DEFAULTS.items():
            static_models = provider_cfg.get("static_models") or []
            if not static_models or provider_name in deaktiverede:
                continue
            provider_entry = provider_entries.get(provider_name, {})
            registry_profile = str(provider_entry.get("auth_profile") or "").strip()
            # Multiprofil (flag ON): iterér klare auth-profiler; OFF: kun entry-profilen.
            # roundrobin deler samme call_rr så profil-splittet er konsistent i kaldet.
            static_profiles = _profiles_for(provider_name, registry_profile)
            for sm in static_models:
                key = (provider_name, sm)
                if key in seen:
                    continue
                if skip_providers and provider_name in skip_providers:
                    continue
                if provider_name in ("ollamafreeapi", "arko") and not include_public_proxy:
                    continue
                seen.add(key)
                for auth_profile in static_profiles:
                    triple = (provider_name, sm, auth_profile)
                    if triple in emitted:
                        continue
                    emitted.add(triple)
                    candidates.append(
                        {
                            "active": True,
                            "lane": "cheap",
                            "provider": provider_name,
                            "model": sm,
                            "auth_profile": auth_profile,
                            "auth_mode": str(provider_entry.get("auth_mode") or "").strip(),
                            "base_url": str(
                                provider_entry.get("base_url")
                                or provider_cfg.get("base_url")
                                or ""
                            ).strip(),
                            "credentials_ready": _ready_for(provider_name, auth_profile),
                            "priority": int(provider_cfg.get("priority") or 9999),
                            "rpm_limit": provider_cfg.get("rpm_limit"),
                            "daily_limit": provider_cfg.get("daily_limit"),
                            "daily_neurons": provider_cfg.get("daily_neurons"),
                            "source": "provider-defaults-static-models",
                            "updated_at": "",
                        }
                    )
    # 2026-10-12: batch-læs runtime-states ÉN gang før sorteringen. Før kaldte
    # sort-nøglen selection._candidate_adaptive_snapshot pr. kandidat, og hver af dem
    # hentede sin egen state med sit eget SQLite-opslag (målt: 245 kald pr.
    # central_route.route(lane="cheap")). Rækkerne er unikke pr.
    # (provider, model, lane), så batch-opslaget giver samme svar som enkeltkaldet.
    _runtime_states = {
        (str(_it["provider"]), str(_it["model"])): _it
        for _it in probe.call("sort_states", selection.list_cheap_provider_runtime_states, lane="cheap")
    }

    def _adaptive_sort_key(item: dict[str, object]) -> tuple[int, str]:
        _state = _runtime_states.get(
            (str(item.get("provider") or ""), str(item.get("model") or "")), {}
        )
        return (
            int(selection._candidate_adaptive_snapshot(item, state=_state)["effective_priority"]),
            str(item.get("updated_at") or ""),
        )

    with probe.span("sort_candidates"):
        candidates.sort(key=_adaptive_sort_key)
    # Routable-filter (2026-07-14): hold betalte providers (deepseek routable=False)
    # ude af den routbare cheap-pool — kun de gratis modeller tager last. deepseek
    # bevares som nød-bund (cheap_lane_floor), ikke i normal routing.
    from core.services.cheap_provider_runtime_adapters import is_routable_provider
    candidates = [c for c in candidates
                  if is_routable_provider(str(c.get("provider") or ""))]
    return candidates

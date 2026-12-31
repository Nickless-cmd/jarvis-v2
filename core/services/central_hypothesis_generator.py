"""core/services/central_hypothesis_generator.py

Lag 3 (LivingNeuron v3 §11 Fase 2): den GOVERNED hypotese-generator — Centralens første ægte læring.

Danner FALSIFICERBARE hypoteser om tvær-temporale/tvær-modale korrelationer fra det målte substrat
(Fase 1) og router ALT gennem dødsmekanismen (§8, central_hypothesis_governance). Konsoliderer under
ÉN governed tabel (`central_hypotheses`) i stedet for at genopfinde de spredte organer (§6): kilde-
organer (meta_learning/dream/curiosity/causal) FODRER kandidater ind; denne tabel er det ENESTE
governede livscyklus-hjem. Ingen dual-truth.

⛔ OBSERVE-ONLY (rådets krav: byg IKKE Lag 4 endnu). Generatoren DANNER + SPORER hypoteser og opdaterer
confidence via evaluate() — men HANDLER aldrig på dem (ingen selv-mutation). Lag 4 (aktiv adaptation)
kræver shadow-first + Bjørn-godkendelse, som ikke er bygget.

TRIGGER v1 (grounded i Fase 1d): tilbagevendende MENINGSFULDE (Tier-1/2, ikke Tier-3-støj) kausal-kanter
mellem samme to event-familier → "familie X forudsiger familie Y"-hypotese. Divergens-trigger (2
subsystemer i modstrid) + GWT-convergens er v2 (rådets dybeste indsigt, noteret).

Alt read/observe, self-safe, kaster ALDRIG.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from core.services import central_hypothesis_governance as gov

logger = logging.getLogger(__name__)

# Trigger-parametre.
_EDGE_WINDOW = 2000          # seneste kanter der scannes
_MIN_RECURRENCE = 3          # familie-par skal optræde ≥ dette (crude multiple-comparisons-gulv)
_DEFAULT_TTL_S = 7 * 24 * 3600
_DEFAULT_SAMPLE_SIZE = 5
_INITIAL_CONFIDENCE = 0.3
_MEANINGFUL_SOURCES = ("inferred-kind", "inferred-id", "explicit")   # ikke Tier-3 temporal-støj


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_schema() -> None:
    """Idempotent — CREATE IF NOT EXISTS køres hver gang (billigt; tåler per-test-isolerede DB'er)."""
    try:
        from core.runtime.db import connect
        with connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS central_hypotheses (
                  hyp_id TEXT PRIMARY KEY,
                  source TEXT NOT NULL,
                  statement TEXT NOT NULL,
                  prediction TEXT NOT NULL,
                  null_hypothesis TEXT NOT NULL,
                  success_criterion TEXT NOT NULL,
                  sample_size INTEGER NOT NULL,
                  ttl_seconds INTEGER NOT NULL,
                  provenance_json TEXT NOT NULL,
                  confidence REAL NOT NULL,
                  status TEXT NOT NULL,
                  outcome TEXT,
                  grounded_samples INTEGER NOT NULL DEFAULT 0,
                  created_at TEXT NOT NULL,
                  resolved_at TEXT,
                  notation_il TEXT,
                  test_contract_json TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_ch_status ON central_hypotheses(status);
                CREATE INDEX IF NOT EXISTS idx_ch_provfam ON central_hypotheses(source, status);
                -- Matrix counts outcomes and the resolved window on every observation.
                CREATE INDEX IF NOT EXISTS idx_ch_outcome ON central_hypotheses(outcome)
                    WHERE outcome IS NOT NULL;
                CREATE INDEX IF NOT EXISTS idx_ch_resolved_at ON central_hypotheses(resolved_at DESC)
                    WHERE resolved_at IS NOT NULL;
                CREATE TABLE IF NOT EXISTS central_hypothesis_samples (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  hyp_id TEXT NOT NULL,
                  supports INTEGER NOT NULL,
                  falsifies INTEGER NOT NULL,
                  source TEXT NOT NULL,
                  ground_ref TEXT,
                  triggered_by TEXT,
                  created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_chs_hyp ON central_hypothesis_samples(hyp_id);
                """
            )
            # Migration: notation_il på eksisterende tabeller (interlanguage-notation, Fase 0).
            cols = [r[1] for r in c.execute("PRAGMA table_info(central_hypotheses)").fetchall()]
            if "notation_il" not in cols:
                c.execute("ALTER TABLE central_hypotheses ADD COLUMN notation_il TEXT")
            # Migration: test_contract_json (4/11-2026). Kontrakten gemmes PÅ hypotesen —
            # en fil-reference ville kunne ændre betydningen af en hypotese oprettet for
            # måneder siden. Legacy-rækker får NULL og fortsætter gennem broen: ingen
            # automatisk migrering og ingen kontrakt-generering ud fra prosafelterne.
            if "test_contract_json" not in cols:
                c.execute("ALTER TABLE central_hypotheses ADD COLUMN test_contract_json TEXT")
            c.commit()
    except Exception:
        pass


def _notation_for(source: str, provenance: dict[str, Any]) -> str | None:
    """Rendér en hypotese til interlanguage-notation via lexicon-bindingen. None hvis leddene er
    ubundne (sproget kan ikke sige det endnu). Self-safe."""
    try:
        from core.services import central_lexicon
        fam = str(provenance.get("family") or "")
        if source == "causal_convergence" and "->" in fam:
            x, y = fam.split("->", 1)
            return central_lexicon.render_relation(x, y, relation="causal_convergence")
        if source == "causal_divergence" and ":" in fam:
            # "parent:good|bad" → parent ↔ ! (spænding om udfald)
            parent = fam.split(":", 1)[0]
            t = central_lexicon.to_term(parent)
            return f"{t} ↔ !udfald" if t else None
        if source == "prediction_error" and "->" in fam:
            x, y = fam.split("->", 1)
            return central_lexicon.render_relation(x, y, relation="prediction_error")
    except Exception:
        pass
    return None


def _stable_id(provenance: dict[str, Any], created_at: str) -> str:
    """Immutabelt server-tildelt id (ikke statement-afledt → ingen kontrol-arm-p-hacking)."""
    raw = json.dumps(provenance, sort_keys=True) + "|" + created_at
    return "clh-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


# ── Registrering: governance-gated ───────────────────────────────────────────────────
def register_governed_hypothesis(candidate: dict[str, Any]) -> dict[str, Any]:
    """Registrér en kandidat SOM governed hypotese — men KUN hvis den er fuldt pre-registreret
    (§8 validate_preregistration). Tildeler stabilt server-id. Self-safe.

    Bærer kandidaten en `test_contract`, VALIDERES den her mod `CONTRACT_TYPES` før indsættelse.
    En model må foreslå en kontrakt; Centralen afviser den hvis typen, versionen eller
    evaluatoren ikke findes. Et gyldigt JSON-objekt er ikke en gyldig kontrakt — og en
    hypotese der ikke kan efterprøves må ikke se ud som om den kan.
    """
    ensure_schema()
    created = _now()
    prov = candidate.get("provenance") or {}
    hyp = {
        "statement": candidate.get("statement"),
        "prediction": candidate.get("prediction"),
        "null_hypothesis": candidate.get("null_hypothesis"),
        "success_criterion": candidate.get("success_criterion"),
        "sample_size": int(candidate.get("sample_size") or _DEFAULT_SAMPLE_SIZE),
        "ttl_seconds": int(candidate.get("ttl_seconds") or _DEFAULT_TTL_S),
        "provenance": prov,
    }
    ok, missing = gov.validate_preregistration(hyp)
    if not ok:
        return {"status": "rejected", "missing": missing}
    contract = candidate.get("test_contract")
    if contract is not None:
        from core.services import central_test_contract as tc
        cok, cmissing = tc.validate(contract)
        if not cok:
            return {"status": "rejected", "missing": cmissing, "reason": "ugyldig test_contract"}
    hyp_id = _stable_id(prov, created)
    try:
        from core.runtime.db import connect
        with connect() as c:
            exists = c.execute("SELECT 1 FROM central_hypotheses WHERE hyp_id=?", (hyp_id,)).fetchone()
            if exists:
                return {"status": "duplicate", "hyp_id": hyp_id}
            src = str(candidate.get("source") or "causal_convergence")
            notation = _notation_for(src, prov)
            c.execute(
                "INSERT INTO central_hypotheses (hyp_id, source, statement, prediction, null_hypothesis, "
                "success_criterion, sample_size, ttl_seconds, provenance_json, confidence, status, "
                "outcome, grounded_samples, created_at, resolved_at, notation_il, test_contract_json) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,'active',NULL,0,?,NULL,?,?)",
                (hyp_id, src, hyp["statement"],
                 hyp["prediction"], hyp["null_hypothesis"], hyp["success_criterion"],
                 hyp["sample_size"], hyp["ttl_seconds"], json.dumps(prov),
                 float(candidate.get("confidence") or _INITIAL_CONFIDENCE), created, notation,
                 json.dumps(contract) if contract is not None else None),
            )
            c.commit()
        return {"status": "registered", "hyp_id": hyp_id,
                "contract": bool(contract)}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _load(hyp_id: str) -> dict[str, Any] | None:
    try:
        from core.runtime.db import connect
        with connect() as c:
            row = c.execute("SELECT * FROM central_hypotheses WHERE hyp_id=?", (hyp_id,)).fetchone()
            if not row:
                return None
            h = dict(row)
            samples = c.execute(
                "SELECT supports, falsifies, source, ground_ref, triggered_by, created_at "
                "FROM central_hypothesis_samples WHERE hyp_id=?", (hyp_id,)).fetchall()
        h["_samples"] = [dict(s) for s in samples]
        return h
    except Exception:
        return None


def _to_evidence(samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"supports": bool(s.get("supports")), "falsifies": bool(s.get("falsifies")),
             "source": s.get("source"), "ground_ref": s.get("ground_ref"),
             "triggered_by": s.get("triggered_by")} for s in samples]


def record_governed_sample(hyp_id: str, *, supports: bool, falsifies: bool = False,
                           source: str = "", ground_ref: str = "",
                           triggered_by: str = "", verifier=None) -> dict[str, Any]:
    """Registrér ét udfald-sample + re-evaluér hypotesen gennem hele dødsmekanismen (evaluate).
    Opdaterer confidence/status/outcome. OBSERVE-ONLY: handler aldrig på resultatet. Self-safe."""
    ensure_schema()
    h = _load(hyp_id)
    if not h:
        return {"status": "error", "error": f"unknown hyp_id {hyp_id}"}
    status_now = str(h.get("status") or "")
    if status_now not in ("active", "expired"):
        return {"status": "noop", "reason": f"hypotese er {status_now!r}"}
    if status_now == "expired":
        # 30/10-2026: udloeb er en TILSTAND, ikke en endelig dom. Et nyt grounded sample er
        # praecis den evidens der manglede, saa hypotesen vaagner og gaar gennem den fulde
        # doedsmekanisme (evaluate) som enhver anden — den faar ikke lov at overleve uden.
        try:
            from core.runtime.db import connect
            with connect() as c:
                c.execute("UPDATE central_hypotheses SET status='active', resolved_at=NULL "
                          "WHERE hyp_id=? AND status='expired'", (hyp_id,))
                c.commit()
        except Exception as exc:  # en fejlet genoplivning maa ikke se ud som et gemt sample
            return {"status": "error", "error": f"kunne ikke genoplive udloebet hypotese: {exc}"}
    # VARIG IDEMPOTENS (målt 4/11-2026): dedup'en i `gov.evaluate()` virker kun INDEN FOR én
    # evaluering. Her blev samme observation indsat som en NY række hver gang, og `evaluate()`
    # tager udgangspunkt i den GEMTE confidence — så samme falsifikation leveret ved to
    # evalueringer gav 0,8 → 0,4 → 0,2. Målt i drift: 4.815 hypoteser havde samme
    # (source, ground_ref) mere end én gang (op til 5×), 13.744 overskydende evidensposter.
    # Nøglen er den samme som i evaluate(): (source, ground_ref) — det anker der gør evidensen
    # eksternt jordet. Et sample UDEN ground_ref er ikke jordet og flytter ikke confidence, så
    # det indsættes uændret (det er stadig et spor).
    _key_source = str(source or "")
    _key_ref = str(ground_ref or "").strip()
    try:
        from core.runtime.db import connect
        with connect() as c:
            if _key_ref:
                dup = c.execute(
                    "SELECT 1 FROM central_hypothesis_samples "
                    "WHERE hyp_id=? AND source=? AND ground_ref=? LIMIT 1",
                    (hyp_id, _key_source, _key_ref)).fetchone()
                if dup:
                    # Set før: rør ikke evidenssættet. Hypotesens tilstand er allerede
                    # resultatet af denne observation, så vi gen-evaluerer ikke.
                    return {"status": "noop", "reason": "duplikat-evidens", "hyp_id": hyp_id,
                            "source": _key_source, "ground_ref": _key_ref}
            c.execute(
                "INSERT INTO central_hypothesis_samples (hyp_id, supports, falsifies, source, "
                "ground_ref, triggered_by, created_at) VALUES (?,?,?,?,?,?,?)",
                (hyp_id, 1 if supports else 0, 1 if falsifies else 0, _key_source,
                 _key_ref, str(triggered_by), _now()))
            c.commit()
    except Exception as exc:
        return {"status": "error", "error": str(exc)}

    # Re-hent + evaluér gennem governance.
    h = _load(hyp_id) or h
    # TIDSLIG INVARIANT (maalt 4/11-2026): et sample der ankommer EFTER den
    # praeregistrerede TTL maa ikke aendre dommen. Maalt gennem hele kaeden:
    # fire supports foer fristen + det femte 23 doegn efter gav status='resolved',
    # saa det sene sample forlaengede kontrakten bagudrettet og sweeperen fik
    # aldrig chancen. Dommen beregnes derfor KUN paa evidens inden for horisonten;
    # det sene sample gemmes stadig som spor.
    _deadline = _ttl_deadline_iso(h.get("created_at"), h.get("ttl_seconds"))
    _samples = h.get("_samples") or []
    if _deadline:
        _samples = [x for x in _samples
                    if str(x.get("created_at") or "") <= _deadline]
    evidence = _to_evidence(_samples)
    # Jordet evidens maales ÉN gang og genbruges: baade sample_size-gaten og
    # retningen af dommen skal bygge paa praecis samme maengde. At taelle
    # `ground_ref` direkte her ville vaere en ANDEN definition end den
    # `is_externally_grounded` giver — og saa kunne de to dele af dommen
    # vaere uenige om hvad der overhovedet er evidens.
    _jordet = [e for e in evidence if gov.is_externally_grounded(e, verifier=verifier)]
    grounded_n = len(_jordet)
    hyp_for_eval = {
        "id": hyp_id, "statement": h["statement"], "prediction": h["prediction"],
        "null_hypothesis": h["null_hypothesis"], "success_criterion": h["success_criterion"],
        "sample_size": int(h["sample_size"]), "ttl_seconds": int(h["ttl_seconds"]),
        "provenance": json.loads(h.get("provenance_json") or "{}"),
        "confidence": float(h.get("confidence") or 0.0), "created_at": h["created_at"],
    }
    verdict = gov.evaluate(hyp_for_eval, confirming_evidence=evidence,
                           grounded_sample_count=grounded_n, verifier=verifier)

    # Persistér ny confidence + evt. resolution (dødsmekanismen EKSEKVERER).
    new_status, outcome, resolved_at = "active", None, None
    if verdict.quarantined:
        new_status = "quarantined"
    elif not verdict.alive:
        new_status, outcome, resolved_at = "dead", "falsified", _now()
    elif grounded_n >= int(h["sample_size"]):
        # OUTCOME FRA EVIDENS, IKKE FRA ET TAL (maalt 4/11-2026): den gamle regel
        # satte 'contradicted' naar confidence < 0,5. Maalt i drift: 16.658 af 32.983
        # contradicted (50,5 %) havde stoette >= modsigelse — fx 4 stoettende mod 1
        # modsigende, stemplet 'modbevist' fordi confidence var 0,22. Samme fejlform
        # som 0/0 -> 0.0: et tal der ikke maaler det navnet siger. Kontrakten siger
        # "uden lige saa mange der modsiger den".
        _stott = sum(1 for e in _jordet if e.get("supports"))
        _mods = sum(1 for e in _jordet if e.get("falsifies"))
        if _stott > _mods:
            new_status, resolved_at, outcome = "resolved", _now(), "supported"
        elif _mods > _stott:
            new_status, resolved_at, outcome = "resolved", _now(), "contradicted"
        # Ellers: jordede observationer UDEN flertal — enten retningsneutrale (0-0)
        # eller lige mange (fx 2-2). Kontrakten kraever at overgangen GENTAGER sig,
        # og det er ikke observeret; der findes ingen side der har flertal. En dom
        # ville vaere en pastand uden grundlag, saa ingen afsiges — TTL-sweep'en
        # afgoer senere. Maalt 4/11-2026: 4.936 af 140.775 afgjorte (3,5 %) havde
        # denne form; 2.896 var stemplet 'supported' og 2.040 'contradicted' paa et
        # grundlag der hverken stottede eller modsagde hypotesen.
    try:
        from core.runtime.db import connect
        with connect() as c:
            c.execute("UPDATE central_hypotheses SET confidence=?, status=?, outcome=?, "
                      "grounded_samples=?, resolved_at=? WHERE hyp_id=?",
                      (float(verdict.confidence), new_status, outcome, grounded_n, resolved_at, hyp_id))
            c.commit()
    except Exception:
        pass

    # 29/10-2026: den LEVENDE kaldevej til drømmene. `meta_learning_hypotheses`
    # er tom (0 rækker målt i dag), så broen derfra fyrer aldrig — dette er det
    # maskineri der faktisk afgør hypoteser (134.765 resolved). En afgjort
    # hypotese er netop den eksterne evidens `confirm_dream` aldrig fik, fordi
    # intet kaldte den. `record_dream_evidence` kræver stadig to uafhængige
    # pegepinde, så én afgørelse bekræfter intet alene.
    if new_status in {"resolved", "dead"} and outcome:
        try:
            from core.services.dream_carry_over import record_evidence_for_hypothesis
            from core.services.dream_domains import domaene_for_tur

            # Domænet kommer af hypotesens EGEN påstand (ikke en gættet etiket).
            # None → beviset afvises i broen (husets fejlmodel: intet grundlag
            # tæller ikke som svagt grundlag) og løftet udebliver.
            record_evidence_for_hypothesis(
                hyp_id,
                domain=domaene_for_tur(str(h.get("statement") or "")),
                supports=outcome == "supported",
                source="central_hypothesis_generator",
                evidence=(
                    f"hypotese {hyp_id} afgjort som {outcome} "
                    f"(status {new_status}, {grounded_n} grounded samples)"
                ),
                evidence_ref=f"central-hypothesis:{hyp_id}:{resolved_at}",
            )
        except Exception as exc:
            # En drøm der ikke kan opdateres må ikke vælte en gennemført
            # hypotese-afgørelse — men fejlen skal kunne forklares bagefter.
            logger.warning("central_hypothesis_generator: drømme-bro fejlede: %s", exc)

    return {"status": "ok", "confidence": verdict.confidence, "hyp_status": new_status,
            "outcome": outcome, "acts": verdict.acts, "reason": verdict.reason}


# ── Trigger-detektion: tilbagevendende meningsfulde kausal-kanter ────────────────────
def detect_causal_convergence_candidates(*, window: int = _EDGE_WINDOW,
                                         min_recurrence: int = _MIN_RECURRENCE) -> list[dict[str, Any]]:
    """Find familie-par (X→Y) der optræder ≥ min_recurrence gange blandt de seneste MENINGSFULDE
    kausal-kanter (Tier-1/2/explicit, ikke Tier-3-støj — bygger på Fase 1d). Self-safe."""
    try:
        from core.runtime.db import connect
        placeholders = ",".join("?" for _ in _MEANINGFUL_SOURCES)
        with connect() as c:
            rows = c.execute(
                f"SELECT pe.kind AS pk, che.kind AS ck, ce.id AS eid "
                f"FROM causal_edges ce "
                f"JOIN events pe ON pe.id = ce.parent_event_id "
                f"JOIN events che ON che.id = ce.child_event_id "
                f"WHERE ce.source IN ({placeholders}) "
                f"ORDER BY ce.id DESC LIMIT ?",
                (*_MEANINGFUL_SOURCES, max(int(window), 1))).fetchall()
    except Exception:
        return []
    pairs: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:
        pf = str(r["pk"] or "").split(".", 1)[0]
        cf = str(r["ck"] or "").split(".", 1)[0]
        if not pf or not cf or pf == cf:
            continue
        key = (pf, cf)
        d = pairs.setdefault(key, {"count": 0, "cursor": 0})
        d["count"] += 1
        d["cursor"] = max(d["cursor"], int(r["eid"] or 0))
    out = []
    for (pf, cf), d in pairs.items():
        if d["count"] >= int(min_recurrence):
            out.append({"parent_family": pf, "child_family": cf,
                        "count": d["count"], "cursor": d["cursor"]})
    out.sort(key=lambda x: x["count"], reverse=True)
    return out


def formulate_correlation_hypothesis(cand: dict[str, Any]) -> dict[str, Any]:
    """Omsæt en detekteret korrelation til en EKSPLICIT, menneske-læsbar, pre-registreret hypotese
    (så cellen kan have URET synligt — rådets falsifikations-etik)."""
    x, y, n = cand["parent_family"], cand["child_family"], cand["count"]
    return {
        "source": "causal_convergence",
        "statement": f"Events i '{x}' forudsiger events i '{y}' (set {n}× i kausalgrafen)",
        "prediction": f"Efter en '{x}'-event følger en '{y}'-event inden for samme session/vindue "
                      f"oftere end baseline",
        "null_hypothesis": f"'{y}'-events er uafhængige af '{x}'-events (ingen forhøjet rate)",
        "success_criterion": f">= {_DEFAULT_SAMPLE_SIZE} jordede samples hvor '{y}' følger '{x}'",
        "sample_size": _DEFAULT_SAMPLE_SIZE,
        "ttl_seconds": _DEFAULT_TTL_S,
        "provenance": {"mechanism": "causal_edges", "family": f"{x}->{y}", "cursor_id": cand["cursor"]},
        "confidence": _INITIAL_CONFIDENCE,
    }


# ── Trigger v2: OUTCOME-DIVERGENS (rådets dybeste indsigt: konflikt, ikke konvergens) ─
# Samme årsag → MODSATTE udfald = en skjult faktor afgør. Det er dér refleksion/vækst opstår.
# Kuraterede modsat-udfald-par (gode ↔ dårlige) — grounded i eksisterende event-kinds.
_OPPOSING_OUTCOMES = (
    ("tool.completed", "tool.error"),
    ("behavioral_decision_review.kept", "behavioral_decision_review.broken"),
)


def detect_outcome_divergence_candidates(*, window: int = _EDGE_WINDOW,
                                         min_each: int = 2) -> list[dict[str, Any]]:
    """Find parent-familier der MENINGSFULDT fører til BEGGE sider af et modsat-udfald-par (≥ min_each
    hver). Samme årsag, modsatte udfald = divergens → en skjult indre faktor afgør. Self-safe."""
    try:
        from core.runtime.db import connect
        placeholders = ",".join("?" for _ in _MEANINGFUL_SOURCES)
        with connect() as c:
            rows = c.execute(
                f"SELECT pe.kind AS pk, che.kind AS ck, ce.id AS eid "
                f"FROM causal_edges ce "
                f"JOIN events pe ON pe.id = ce.parent_event_id "
                f"JOIN events che ON che.id = ce.child_event_id "
                f"WHERE ce.source IN ({placeholders}) "
                f"ORDER BY ce.id DESC LIMIT ?",
                (*_MEANINGFUL_SOURCES, max(int(window), 1))).fetchall()
    except Exception:
        return []
    # family → {child_kind: {count, cursor}}
    fam_children: dict[str, dict[str, dict[str, int]]] = {}
    for r in rows:
        pf = str(r["pk"] or "").split(".", 1)[0]
        ck = str(r["ck"] or "")
        if not pf or not ck:
            continue
        d = fam_children.setdefault(pf, {}).setdefault(ck, {"count": 0, "cursor": 0})
        d["count"] += 1
        d["cursor"] = max(d["cursor"], int(r["eid"] or 0))
    out = []
    for fam, children in fam_children.items():
        for good, bad in _OPPOSING_OUTCOMES:
            g = children.get(good)
            b = children.get(bad)
            if g and b and g["count"] >= min_each and b["count"] >= min_each:
                out.append({"parent_family": fam, "good": good, "bad": bad,
                            "good_count": g["count"], "bad_count": b["count"],
                            "cursor": max(g["cursor"], b["cursor"])})
    out.sort(key=lambda x: (x["good_count"] + x["bad_count"]), reverse=True)
    return out


def formulate_divergence_hypothesis(cand: dict[str, Any]) -> dict[str, Any]:
    """Divergens → hypotese om en SKJULT diskriminerende faktor. Rådet: 'konflikt mellem organer er
    kilden til refleksion' — denne hypotese peger direkte på at finde den faktor der afgør udfaldet."""
    fam, good, bad = cand["parent_family"], cand["good"], cand["bad"]
    gc, bc = cand["good_count"], cand["bad_count"]
    return {
        "source": "causal_divergence",
        "statement": f"'{fam}' fører nogle gange til '{good}' ({gc}×) og andre gange til '{bad}' ({bc}×) "
                     f"— en skjult indre faktor afgør udfaldet",
        "prediction": f"Der findes en målbar indre tilstand (somatik/affekt/kontekst) der adskiller "
                      f"'{fam}'→'{good}' fra '{fam}'→'{bad}'",
        "null_hypothesis": f"'{fam}'-udfaldet er uafhængigt af indre tilstand (ren tilfældighed)",
        "success_criterion": f">= {_DEFAULT_SAMPLE_SIZE} jordede samples der forbinder en indre "
                             f"tilstand med udfaldet",
        "sample_size": _DEFAULT_SAMPLE_SIZE,
        "ttl_seconds": _DEFAULT_TTL_S,
        "provenance": {"mechanism": "causal_divergence", "family": f"{fam}:{good}|{bad}",
                       "cursor_id": cand["cursor"]},
        "confidence": _INITIAL_CONFIDENCE,
    }


def detect_stance_divergence_candidates(*, min_count: int = 3) -> list[dict[str, Any]]:
    """Trigger v3: tvær-modal stance-divergens ('organer uenige i nuet'). Læser GENTAGNE tensions
    fra central_stance (to organer der holder modsatte holdninger samtidig, set ≥ min_count gange).
    Rådets dybeste: konflikt mellem organer er kilden til refleksion. Self-safe."""
    try:
        from core.services.central_stance import recurring_tensions
        return recurring_tensions(min_count=min_count)
    except Exception:
        return []


def formulate_stance_divergence_hypothesis(t: dict[str, Any]) -> dict[str, Any]:
    """Tvær-modal tension → hypotese om hvad uenigheden mellem organerne forudsiger/afgør."""
    key, desc, n = t["key"], t.get("desc", ""), t.get("count", 0)
    return {
        "source": "stance_divergence",
        "statement": f"To af dine organer er gentagne gange UENIGE: {desc or key} (set {n}×)",
        "prediction": f"Når denne uenighed ({key}) opstår, adskiller run-udfaldet sig målbart fra "
                      f"når organerne er enige",
        "null_hypothesis": f"Uenigheden ({key}) er uden betydning for udfaldet",
        "success_criterion": f">= {_DEFAULT_SAMPLE_SIZE} jordede samples der forbinder uenigheden "
                             f"med et udfald",
        "sample_size": _DEFAULT_SAMPLE_SIZE,
        "ttl_seconds": _DEFAULT_TTL_S,
        "provenance": {"mechanism": "stance_divergence", "family": key, "cursor_id": int(n)},
        "confidence": _INITIAL_CONFIDENCE,
    }


def detect_prediction_error_candidates() -> list[dict[str, Any]]:
    """Tråd 4-bro: overraskelser fra den lokale sekvens-model (Markov) — overgange den forudsagde
    som usandsynlige men som SKETE. Prediktions-fejl = hypotese-signal (§6). Self-safe."""
    try:
        from core.services import central_sequence as seq
        return seq.detect_surprises()
    except Exception:
        return []


def formulate_prediction_error_hypothesis(s: dict[str, Any]) -> dict[str, Any]:
    """Overraskelse (X→Y som modellen troede usandsynlig) → falsificerbar hypotese om at modellen
    mangler et regime: verden har en overgang vægtene ikke kendte. Testbar = gentager X→Y sig over
    baseline i friske data (samme conditional-rate-test som causal-korrelation)."""
    x, y = s["from_family"], s["to_family"]
    p = s.get("prob", 0.0)
    return {
        "source": "prediction_error",
        "statement": f"Sekvens-modellen blev overrasket: '{x}' → '{y}' skete, men modellen gav P={p}",
        "prediction": f"Overgangen '{x}'→'{y}' er IKKE støj — den gentager sig OVER baseline i friske "
                      f"data (modellen manglede et regime)",
        "null_hypothesis": f"'{x}'→'{y}' var et engangstilfælde uden forhøjet rate (ren støj)",
        "success_criterion": f">= {_DEFAULT_SAMPLE_SIZE} jordede observationer af at overgangen "
                             f"gentager sig over baseline",
        "sample_size": _DEFAULT_SAMPLE_SIZE,
        "ttl_seconds": _DEFAULT_TTL_S,
        "provenance": {"mechanism": "prediction_error", "family": f"{x}->{y}",
                       "cursor_id": int(s.get("cursor") or 0)},
        "confidence": _INITIAL_CONFIDENCE,
    }


def _active_provenance_families() -> set[str]:
    try:
        from core.runtime.db import connect
        with connect() as c:
            rows = c.execute("SELECT provenance_json FROM central_hypotheses "
                             "WHERE status='active'").fetchall()
        fams = set()
        for r in rows:
            try:
                fams.add(json.loads(r["provenance_json"]).get("family"))
            except Exception:
                pass
        return fams
    except Exception:
        return set()


def run_hypothesis_generation_tick(*, trigger: str = "cadence",
                                   last_visible_at: str = "") -> dict[str, object]:
    """Cadence-producer: detektér KONVERGENS (korrelation) + DIVERGENS (konflikt) → formulér →
    governance-gated registrér. OBSERVE-ONLY (handler aldrig). Dedup mod aktive. Egress-fri. Self-safe."""
    ensure_schema()
    conv = [formulate_correlation_hypothesis(c) for c in detect_causal_convergence_candidates()]
    div = [formulate_divergence_hypothesis(c) for c in detect_outcome_divergence_candidates()]
    stance = [formulate_stance_divergence_hypothesis(t) for t in detect_stance_divergence_candidates()]
    perr = [formulate_prediction_error_hypothesis(s) for s in detect_prediction_error_candidates()]
    candidates = conv + div + stance + perr
    existing = _active_provenance_families()
    registered, rejected, dup, divergence = 0, 0, 0, 0
    for hyp in candidates:
        if hyp["provenance"]["family"] in existing:
            dup += 1
            continue
        res = register_governed_hypothesis(hyp)
        st = res.get("status")
        if st == "registered":
            registered += 1
            if hyp["source"] in ("causal_divergence", "stance_divergence"):
                divergence += 1
        elif st == "rejected":
            rejected += 1
        elif st == "duplicate":
            dup += 1
    # Egress-fri observe (kun tællere — hypotese-STATEMENTS er meta-niveau, men holdes owner-lokalt).
    try:
        from core.services.central_private_observe import record_private
        record_private("cognition", "hypothesis_generation",
                       value=float(registered),
                       meta={"candidates": len(candidates), "registered": registered,
                             "divergence": divergence, "rejected": rejected, "duplicate": dup})
    except Exception:
        pass
    return {"status": "ok", "candidates": len(candidates), "registered": registered,
            "divergence": divergence, "convergence": len(conv), "rejected": rejected, "duplicate": dup}


def register_hypothesis_generator_producer() -> None:
    """Registrér Lag 3-generatoren som cadence-producer (~hvert 60 min, lav prioritet)."""
    from core.services.internal_cadence import ProducerSpec, register_producer
    register_producer(ProducerSpec(
        name="central_hypothesis_generator",
        cooldown_minutes=60,
        visible_grace_minutes=0,
        run_fn=run_hypothesis_generation_tick,
        priority=7,
    ))


def list_active_hypotheses(*, limit: int = 10) -> list[dict[str, Any]]:
    """Aktive hypoteser der IKKE har passeret deres TTL, sorteret på confidence.

    30/10-2026: TTL-filteret manglede her. Målt i den levende base stod 478 af 872
    aktive rækker med en passeret frist — op til 118 dage gamle — og denne funktion
    føder `format_governed_hypotheses_for_awareness()`, altså Jarvis' egen prompt.
    Filtreringen sker i Python via SAMME `gov.is_expired` som dødsdommen bruger, fordi
    `created_at` er ISO med tidszone-offset som SQLites `strftime` ikke læser ensartet.
    LIMIT anvendes EFTER filtreringen, så udløbne ikke brænder pladser.
    """
    ensure_schema()
    try:
        from core.runtime.db import connect
        with connect() as c:
            rows = c.execute(
                "SELECT hyp_id, statement, confidence, grounded_samples, sample_size, "
                "created_at, ttl_seconds "
                "FROM central_hypotheses WHERE status='active' "
                "ORDER BY confidence DESC").fetchall()
        now = datetime.now(timezone.utc)
        out: list[dict[str, Any]] = []
        for r in rows:
            if gov.is_expired(r["created_at"], r["ttl_seconds"], now=now):
                continue
            d = dict(r)
            d.pop("ttl_seconds", None)
            out.append(d)
            if len(out) >= max(int(limit), 1):
                break
        return out
    except Exception:
        return []


def _ttl_deadline_iso(created_at_iso: Any, ttl_seconds: Any) -> str | None:
    """Tidspunktet hvor fristen udløb — None hvis datoen ikke kan læses."""
    try:
        t = datetime.fromisoformat(str(created_at_iso).replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return (t + timedelta(seconds=float(ttl_seconds))).isoformat()
    except Exception:  # ulaeselig dato er ikke et bevis paa liv — samme kontrakt som is_expired
        return None


def _sen_sample_afgjorde(conn: Any, hyp_id: str, deadline: str) -> bool:
    """Flyttede et sample EFTER fristen hypotesens dom — eller findes det bare?

    Målt 4/11-2026: det gamle tjek spurgte kun om der FANDTES et sample efter fristen.
    56 af 58 udløbne aktive havde et, og alle 58 var uafgjorte både ved fristen og nu —
    så værnet mod at afslutte forkert blev et værnet mod at afslutte. Her sammenlignes
    dommen på evidensen FØR fristen med dommen på al evidens: kun hvis de er forskellige,
    har det sene sample faktisk flyttet hypotesen og skal holde den i live.
    """
    try:
        row = conn.execute(
            "SELECT sample_size FROM central_hypotheses WHERE hyp_id=?", (hyp_id,)).fetchone()
        krav = int((row["sample_size"] if row else 0) or 5)
        samples = conn.execute(
            "SELECT supports, falsifies, ground_ref, created_at "
            "FROM central_hypothesis_samples WHERE hyp_id=?", (hyp_id,)).fetchall()

        def _dom(sup: int, fal: int) -> str:
            if sup >= krav and fal < sup:
                return "contract_met"
            if fal >= krav and fal >= sup:
                return "contradicted"
            return "undecided"

        pre_sup = pre_fal = all_sup = all_fal = 0
        seneste = ""
        for s in samples:
            if not s["ground_ref"]:
                continue
            ts = str(s["created_at"] or "")
            if ts > seneste:
                seneste = ts
            if s["supports"]:
                all_sup += 1
            if s["falsifies"]:
                all_fal += 1
            if ts <= deadline:
                if s["supports"]:
                    pre_sup += 1
                if s["falsifies"]:
                    pre_fal += 1
        # Et sent sample der FLYTTEDE dommen (fx opfyldte kontrakten) er en gyldig afgoerelse
        # og maa ikke udloebes. Flyttede det den ikke, er der intet nyt at vente paa.
        # Maalt 4/11-2026: 56 af 58 udloebne aktive havde et sent sample, og ALLE 58 var
        # uafgjorte baade ved fristen og nu — de sad fast i 'active' for evigt.
        # BEMAERK: en genoplivet hypotese (sweep -> nyt sample -> naeste sweep) er i databasen
        # IDENTISK med en der aldrig blev genoplivet: status='active', resolved_at=None, ét
        # sent sample. Der findes ingen markoer der skelner dem, saa reglen her lukker BEGGE.
        # Det er en bevidst kontrakt: TTL er en del af den praeregistrerede testbetingelse, og
        # et sent sample maa ikke bagudrettet forlaenge den. Skal en hypotese undersoeges
        # videre, kraever det en NY evalueeringsperiode — ikke en tavs genoplivning.
        return _dom(pre_sup, pre_fal) != _dom(all_sup, all_fal)
    except Exception:  # kan det ikke maales, maa det ikke holde hypotesen fanget for evigt
        return False


def expire_overdue_hypotheses(*, now: datetime | None = None) -> dict[str, Any]:
    """Sweep: skriv døden for hypoteser hvis TTL er udløbet, men som stadig står 'active'.

    30/10-2026: dødsdommen i `gov.evaluate()` fyrer KUN når et sample ankommer — og en
    udløbet hypotese er netop den der ikke får samples. Den blev derfor stående som
    'active' i op til 118 dage (målt: 478 rækker, 315 med nul samples), stadig testet af
    sampler'en hvert 30. minut og stadig vist i awareness-prompten. Denne sweep eksekverer
    den samme dom uden at vente på et sample, så tabellen afspejler virkeligheden.

    TTL måler tid UDEN ny evidens: har hypotesen fået et grounded sample efter sin frist,
    er den ikke længere «udløbet uden bekræftelse» og springes over — ellers ville en
    genoplivet hypotese blive dræbt igen ved næste sweep, og genoplivningen var meningsløs.

    Udløbet er IKKE falsificeret: rækken bevares, `outcome` røres ikke, og et nyt grounded
    sample genopliver hypotesen (se `record_governed_sample`). Self-safe — kaster ALDRIG.
    """
    ensure_schema()
    n = now or datetime.now(timezone.utc)
    try:
        from core.runtime.db import connect
        with connect() as c:
            rows = c.execute(
                "SELECT hyp_id, created_at, ttl_seconds FROM central_hypotheses "
                "WHERE status='active'").fetchall()
            overdue: list[str] = []
            for r in rows:
                hyp_id = str(r["hyp_id"])
                if not gov.is_expired(r["created_at"], r["ttl_seconds"], now=n):
                    continue
                deadline = _ttl_deadline_iso(r["created_at"], r["ttl_seconds"])
                # 4/11-2026: beskyttelsen mod at udloebe en hypotese hvis sene sample
                # "afgjorde" den er FJERNET. Den var noedvendig saa laenge dommen blev
                # beregnet paa AL evidens — men netop derfor var den ogsaa et vaern mod at
                # afslutte: 56 af 58 udloebne aktive havde et sent sample og sad fast i
                # 'active' for evigt. Nu beregner record_governed_sample dommen KUN paa
                # evidens inden for horisonten (tidslig invariant), saa et sent sample kan
                # per konstruktion ikke flytte dommen. Der er intet at beskytte.
                overdue.append(hyp_id)
            if overdue:
                c.executemany(
                    "UPDATE central_hypotheses SET status='expired', resolved_at=? "
                    "WHERE hyp_id=? AND status='active'",
                    [(n.isoformat(), h) for h in overdue])
                c.commit()
        if overdue:
            logger.info("expire_overdue_hypotheses: %d hypoteser markeret udloebet", len(overdue))
        return {"status": "ok", "expired": len(overdue), "ids": overdue[:20]}
    except Exception as exc:
        # En fejlende sweep maa ikke vaekke noget — men den skal kunne forklares bagefter.
        logger.warning("expire_overdue_hypotheses fejlede: %s", exc)
        return {"status": "error", "error": str(exc), "expired": 0}


def run_hypothesis_expiry_tick(*, trigger: str = "cadence",
                               last_visible_at: str = "") -> dict[str, object]:
    """Cadence-producer: sweep udløbne hypoteser. Kaldes af internal_cadence — ikke kun defineret."""
    return expire_overdue_hypotheses()


def register_hypothesis_expiry_producer() -> None:
    """Registrér TTL-sweep'en som cadence-producer (hvert 30. min, samme kadence som sampler'en).

    Uden denne registrering ville sweep'en være død kode: defineret, testet og aldrig kaldt.
    Det er præcis den fejlform der blev målt 29/10 (en guard-emitter med nul kaldere).
    """
    from core.services.internal_cadence import ProducerSpec, register_producer
    register_producer(ProducerSpec(
        name="central_hypothesis_expiry",
        cooldown_minutes=30,
        visible_grace_minutes=0,
        run_fn=run_hypothesis_expiry_tick,
        priority=8,
    ))


def format_governed_hypotheses_for_awareness(*, limit: int = 3) -> str | None:
    """Gør Centralens SELV-GENEREREDE hypoteser synlige for Jarvis selv (awareness). Rådets visionær:
    'et system hvis emergens ingen kan SE, kan ingen stole på.' Kun observerende — Jarvis VED at
    Centralen har bemærket disse mønstre om ham selv; han HANDLER ikke tvunget på dem. Self-safe."""
    active = list_active_hypotheses(limit=limit)
    if not active:
        return None
    lines = ["Centralen har (fra runtime-mønstre, IKKE fra din model) dannet disse falsificerbare "
             "formodninger om dig selv — under observation, endnu ikke bekræftet:"]
    for h in active:
        conf = float(h.get("confidence") or 0.0)
        gs, ss = int(h.get("grounded_samples") or 0), int(h.get("sample_size") or 0)
        lines.append(f"  • {h.get('statement')} (tiltro {conf:.2f}, {gs}/{ss} jordede samples)")
    return "\n".join(lines)


def build_central_hypothesis_generator_surface() -> dict[str, object]:
    """Mission Control surface — read-only projektion af den governede hypotese-population."""
    ensure_schema()
    counts: dict[str, int] = {}
    try:
        from core.runtime.db import connect
        with connect() as c:
            for r in c.execute("SELECT status, COUNT(*) n FROM central_hypotheses GROUP BY status"):
                counts[str(r["status"])] = int(r["n"])
    except Exception:
        pass
    return {"active": True, "by_status": counts, "top_active": list_active_hypotheses(limit=5)}

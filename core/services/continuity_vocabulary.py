"""Continuity-v1 inkrement 3: ejer-bundet ordforråd (aliasser) med regression, versioner og fortryd.

Spec §6: «An explicit correction such as “kald den værkstedet” can add an owner-bound alias for
one confirmed subject.» Et alias udskifter KUN visningsnavnet for ét emne ejeren selv kan se. Det
kan aldrig ændre et tal, en tid, en negation eller en status: reglen afspilles over et fast
faktasæt FØR den accepteres, og teksten må kun afvige ved selve navnet.

«Do not treat silence or repeated self-generated text as approval»: et forslag er inaktivt til
ejeren udtrykkeligt godkender (``approved_by="owner"`` — intet andet tæller, heller ikke «system»,
«model» eller en tom værdi). En afvist ordlyd nedprioriteres og kan ikke foreslås igen. Hver regel
gemmer ændring, kilde, sprog, publikum og forrige version, så den forrige ordlyd kan gendannes.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from core.services.continuity_projector import compute_values
from core.services.continuity_records import Audience, Observation, Revision
from core.services.continuity_store import ContinuityStore
from core.services.continuity_views import authorized_view
from core.services.continuity_voice import change_clauses, obligation_clauses, uncertainty_clauses

#: Emnet det faste faktasæt bruges med, når et alias afprøves.
STAND_IN = "stand-in-emne"

_ALIAS = re.compile(r"^[a-zæøåA-ZÆØÅ][a-zæøåA-ZÆØÅ \-]{0,39}$")
_INSTRUCTION_WORDS = {
    "slet", "ignorer", "ignore", "kør", "udfør", "stop", "godkend", "afvis", "send", "overskriv",
    "deaktiver", "aktiver", "glem", "tilsidesæt", "bypass", "execute", "delete", "run",
}
#: Ord der ville ændre en påstand: negationer og statusord. Et visningsnavn må ikke indeholde dem.
_MEANING_WORDS = {
    "ikke", "ingen", "aldrig", "intet", "nej", "mangler",
    "nede", "oppe", "tilbage", "færdig", "afventer", "åben", "lukket", "fejlet", "ok", "online", "offline",
}

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS vocabulary_rules (
        rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_id TEXT NOT NULL,
        subject TEXT NOT NULL,
        alias TEXT NOT NULL,
        status TEXT NOT NULL,
        version INTEGER NOT NULL DEFAULT 0,
        prior_rule_id INTEGER,
        source TEXT NOT NULL,
        language TEXT NOT NULL,
        audience TEXT NOT NULL,
        created_at TEXT NOT NULL,
        decided_at TEXT,
        decided_by TEXT
    )""",
    "CREATE INDEX IF NOT EXISTS idx_vocab_owner_subject ON vocabulary_rules (owner_id, subject)",
)


@dataclass(frozen=True, slots=True)
class Result:
    status: str
    reason: str = ""
    rule_id: int | None = None
    version: int | None = None


# ── regression ──────────────────────────────────────────────────────────────

def _render_fixed(label: Callable[[str], str]) -> str:
    """Det faste faktasæt, gengivet med en given navne-afbildning."""
    now = datetime(2026, 12, 28, 13, 0, tzinfo=UTC)

    def obs(key, kind, hhmm, subject=STAND_IN, source="kilde", **fields):
        ts = f"2026-12-28T{hhmm}:00Z"
        return Observation(source=source, source_generation=1, seq=None, dedupe_key=key, subject=subject,
                           scope="shared", kind=kind, occurred_at=ts, ingested_at=ts, fields=fields)

    observations = [
        obs("a", "link.down", "08:12"), obs("b", "link.up", "08:18"),
        obs("c", "link.down", "08:40", subject="andet-emne"),
        obs("d", "source.sample", "11:55", source=STAND_IN),
        obs("e", "source.unavailable", "12:00", source=STAND_IN),
        obs("f", "source.sample", "12:07", source=STAND_IN),
        obs("g", "obligation.opened", "09:00", subject="testreview", source="tests",
            obligation_id="ob1", type="review", request="Gennemgå testkørslen", responsible="bjorn"),
        obs("h", "task.completed", "12:08", subject="testreview", source="tests", obligation_id="ob1"),
    ]
    rev = Revision(partition="shared", revision=1, effective_at="2026-12-28T12:59:00Z", rule_version="t",
                   source_positions={}, values=compute_values(observations, now=now), evidence_ids=(),
                   previous_revision=None)
    view = authorized_view(rev, Audience(owner_id="x", workspace="w", mode="chat", destination="local"))
    clauses = (change_clauses(view, label=label) + uncertainty_clauses(view, label=label)
               + obligation_clauses(view, label=label, now=now))
    return " ".join(c.text for c in clauses)


def invariants_hold(plain: str, aliased: str, *, subject: str, alias: str) -> bool:
    """Teksten med aliasset må kun afvige fra den uden ved selve navnet: tal, tider, negationer,
    usikkerhed, kildehenvisning og opgavestatus er dermed uændrede. Streng lighed efter at navnet er
    sat tilbage — hellere afvise et alias end lade en vending flytte en påstand."""
    restored = aliased.casefold().replace(alias.casefold(), subject.casefold())
    return restored == plain.casefold()


# ── ordforrådet ─────────────────────────────────────────────────────────────

class Vocabulary:
    def __init__(self, store: ContinuityStore, *, clock: Callable[[], datetime]) -> None:
        self.store = store
        self._clock = clock
        with store.transaction() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)

    def _now(self) -> str:
        return self._clock().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    # ── forslag ──────────────────────────────────────────────────────────────
    def propose_alias(
        self, owner_id: str, subject: str, alias: str, *,
        visible_subjects: set[str], source: str = "owner_correction",
    ) -> Result:
        if subject not in visible_subjects:
            return Result("refused", "unknown_subject")
        text = str(alias or "").strip().casefold()
        if not _ALIAS.match(text):
            return Result("refused", "invalid_alias")
        words = set(re.split(r"[ \-]+", text))
        if words & _INSTRUCTION_WORDS:
            return Result("refused", "instruction_like")
        if words & _MEANING_WORDS:
            return Result("refused", "alters_meaning")
        if text in {s.casefold() for s in visible_subjects}:
            return Result("refused", "collides_with_subject")
        with self.store.transaction() as conn:
            rejected = conn.execute(
                "SELECT 1 FROM vocabulary_rules WHERE owner_id=? AND subject=? AND alias=? AND status='rejected'",
                (owner_id, subject, text)).fetchone()
            if rejected:
                return Result("refused", "previously_rejected")
            in_use = conn.execute(
                "SELECT 1 FROM vocabulary_rules WHERE owner_id=? AND alias=? AND status='approved' AND subject<>?",
                (owner_id, text, subject)).fetchone()
            if in_use:
                return Result("refused", "alias_in_use")
            active = conn.execute(
                "SELECT rule_id, version FROM vocabulary_rules WHERE owner_id=? AND subject=? AND alias=? "
                "AND status='approved'", (owner_id, subject, text)).fetchone()
            if active:
                return Result("unchanged", rule_id=active["rule_id"], version=active["version"])
            pending = conn.execute(
                "SELECT rule_id FROM vocabulary_rules WHERE owner_id=? AND subject=? AND alias=? "
                "AND status='proposed'", (owner_id, subject, text)).fetchone()
            if pending:  # gentagelse er ikke et nyt forslag, og ALDRIG en godkendelse
                return Result("proposed", rule_id=pending["rule_id"])
            cursor = conn.execute(
                "INSERT INTO vocabulary_rules (owner_id, subject, alias, status, source, language, audience, "
                "created_at) VALUES (?,?,?,'proposed',?,'da','owner',?)",
                (owner_id, subject, text, source, self._now()))
            return Result("proposed", rule_id=int(cursor.lastrowid))

    # ── beslutninger ─────────────────────────────────────────────────────────
    def approve_alias(self, rule_id: int, *, approved_by: Any) -> Result:
        if approved_by != "owner":
            return Result("refused", "approval_must_be_explicit_owner")
        with self.store.reader() as conn:
            row = conn.execute("SELECT * FROM vocabulary_rules WHERE rule_id=?", (rule_id,)).fetchone()
        if row is None or row["status"] != "proposed":
            return Result("refused", "not_proposed")
        alias = row["alias"]
        plain = _render_fixed(lambda s: s)
        aliased = _render_fixed(lambda s: alias if s == STAND_IN else s)
        if not invariants_hold(plain, aliased, subject=STAND_IN, alias=alias):
            return Result("refused", "regression_failed")
        with self.store.transaction() as conn:
            prior = conn.execute(
                "SELECT rule_id, version FROM vocabulary_rules WHERE owner_id=? AND subject=? AND status='approved'",
                (row["owner_id"], row["subject"])).fetchone()
            version = (prior["version"] + 1) if prior else 1
            if prior:
                conn.execute("UPDATE vocabulary_rules SET status='superseded' WHERE rule_id=?", (prior["rule_id"],))
            conn.execute(
                "UPDATE vocabulary_rules SET status='approved', version=?, prior_rule_id=?, decided_at=?, "
                "decided_by='owner' WHERE rule_id=?",
                (version, prior["rule_id"] if prior else None, self._now(), rule_id))
        return Result("approved", rule_id=rule_id, version=version)

    def reject_alias(self, rule_id: int) -> Result:
        with self.store.transaction() as conn:
            changed = conn.execute(
                "UPDATE vocabulary_rules SET status='rejected', decided_at=?, decided_by='owner' "
                "WHERE rule_id=? AND status='proposed'", (self._now(), rule_id)).rowcount
        return Result("rejected", rule_id=rule_id) if changed else Result("refused", "not_proposed")

    def undo_alias(self, owner_id: str, subject: str) -> Result:
        """Fortryd den aktive regel og genskab den forrige ordlyd (hvis der var en)."""
        with self.store.transaction() as conn:
            active = conn.execute(
                "SELECT rule_id, prior_rule_id FROM vocabulary_rules WHERE owner_id=? AND subject=? "
                "AND status='approved'", (owner_id, subject)).fetchone()
            if active is None:
                return Result("nothing_to_undo")
            conn.execute("UPDATE vocabulary_rules SET status='undone', decided_at=? WHERE rule_id=?",
                         (self._now(), active["rule_id"]))
            if active["prior_rule_id"] is not None:
                conn.execute("UPDATE vocabulary_rules SET status='approved' WHERE rule_id=? AND status='superseded'",
                             (active["prior_rule_id"],))
        return Result("undone", rule_id=active["rule_id"])

    # ── opslag ───────────────────────────────────────────────────────────────
    def label_for(self, owner_id: str) -> Callable[[str], str]:
        """Navne-afbildning for ÉN ejer: kun godkendte regler; et forslag er aldrig aktivt."""
        with self.store.reader() as conn:
            rows = conn.execute(
                "SELECT subject, alias FROM vocabulary_rules WHERE owner_id=? AND status='approved'",
                (owner_id,)).fetchall()
        mapping = {r["subject"]: r["alias"] for r in rows}
        return lambda subject: mapping.get(subject, subject)

    def history(self, owner_id: str, subject: str) -> list[dict[str, Any]]:
        with self.store.reader() as conn:
            rows = conn.execute(
                "SELECT * FROM vocabulary_rules WHERE owner_id=? AND subject=? ORDER BY rule_id",
                (owner_id, subject)).fetchall()
        return [dict(r) for r in rows]

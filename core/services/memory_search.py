"""Semantic memory search — embeddings-based search over Jarvis's workspace memory files.

Uses nomic-embed-text via Ollama for embeddings, numpy for cosine similarity.
Index is cached to disk and invalidated when source files change (mtime check).
Falls back to TF-IDF (sklearn) if Ollama is unavailable.
"""
from __future__ import annotations

import json
import logging
import os
import pickle
import threading
import uuid
from collections import OrderedDict
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

import numpy as np

logger = logging.getLogger(__name__)

_INDEX_LOCK = threading.Lock()
_EMBED_MODEL = "nomic-embed-text"


def _model_tag() -> str:
    """Modellen indekset er bygget med: nomic som standard, OpenAI (1024-dim) naar ``memory_search_embed_provider=openai``."""
    from core.services.embed_surface import model_tag
    return model_tag("memory_search", _EMBED_MODEL)
def _ollama_base() -> str:
    """Hvor embeddings skal hen — SAMME sandhed som resten af systemet.

    Var en modul-konstant paa `localhost:11434`, altsaa det GPU Jarvis'
    arbejdsmodel koerer paa. Maalt 24/9-2026: under belastning gik et
    embed-kald derhen fra 0,14 s til 26 s, fordi `qwen3:4b` maettede kortet.
    `embed_base_url()` honorerer runtime-noeglen `embed_ollama_base_url` og
    peger paa den dedikerede instans paa det tomme GPU.
    """
    # Dedikeret vaert for memory_search's TUNGE batch (maalt 10/10-2026).
    #
    # memory_search er den tungeste embed-forbruger: en fuld gen-indeksering
    # sender ~2.859 chunks (MEMORY.md alene) gennem /api/embed. Den laa paa den
    # FAELLES embed-vaert (11435), som routeren ogsaa bruger — og den koerer med
    # -np 1 (én slot). Maalt: et embed-kald midt i stormen ventede 7,65 s, og
    # routeren har 4 s-deadline, saa den gav op og valgte faerre vaerktoejer.
    # Denne noegle flytter BATCHEN vaek fra den latency-kritiske sti uden at
    # roere de andre forbrugere. Tom/udefineret → samme vaert som foer.
    _egen = ""
    try:
        from core.runtime.secrets import read_runtime_key
        _egen = str(read_runtime_key("memory_search_embed_ollama_base_url") or "").strip()
    except Exception:  # noeglen er valgfri — mangler den, bruges den faelles vaert nedenfor
        _egen = ""
    if _egen:
        return _egen.rstrip("/")
    try:
        from core.services.semantic_memory import embed_base_url
        return embed_base_url()
    except Exception:
        # Kan resolveren ikke naas, falder vi tilbage paa en adresse der
        # VIRKER. Et embed-kald der kaster er vaerre end et der er langsomt:
        # recall ville forsvinde helt i stedet for bare at vente.
        return "http://localhost:11434"

# In-memory cache of the unpickled index, per-workspace (keyed by .pkl path).
# Avoids re-unpickling the on-disk index (multi-MB) on every search_memory call.
# Guarded by _INDEX_LOCK (all reads/writes happen inside _load_or_build_index,
# which search_memory only calls while holding _INDEX_LOCK).
_MEM_INDEX: dict[str, dict] = {}


class Chunk(NamedTuple):
    text: str
    source: str       # relative filename
    section: str      # nearest heading above this chunk


def _workspace_dir() -> Path:
    """Workspace for the current user, falling back to the owner's workspace.

    2026-09-04 (memory repair, R5): autonomous/heartbeat runs have no user
    context, and ``search_memory`` crashed with NoUserContextError instead of
    searching Jarvis' own (= owner's) workspace.
    """
    from core.runtime.workspace_paths import workspace_dir_or_owner
    return workspace_dir_or_owner()


#: Kvoten gælder KUN den rullende log (`memory/daily`) — ikke varig viden.
#:
#: HVORFOR (18/10-2026, målt i drift): kvoten var 30 og gjaldt BEGGE mapper.
#: `memory/curated` havde 115 filer, men kun **32 var indekseret** — 83 varige
#: vidensfiler var ikke søgbare, uden fejl og uden advarsel. Hver gang 30 nyere
#: filer kom til, faldt en ældre tavst ud, og intet i systemet fortalte det.
#:
#: Varig viden skal ikke konkurrere med en daglig log om pladser. `curated` er
#: per definition kurateret: vokser den for meget, er svaret at rydde op i
#: noterne, ikke at kaste dem ud af indekset. `daily` vokser derimod med 1-3
#: filer i døgnet og skal have et loft, ellers vokser indekset ubegrænset.
_DAILY_FILE_LIMIT = 30

#: Filnavn der ALTID indekseres, uanset mtime-vinduet ovenfor.
#:
#: HVORFOR (18/10-2026): kvoten er en mtime-kvote, og `memory/daily` får nye
#: filer hver dag. En pinnet fil overlever uanset hvor mange nyere der er kommet
#: til. Pin er et TILLÆG, ikke en udskiftning: de pinnede filer lægges oveni
#: kvoten, så de ikke stjæler en plads fra vinduet. En pinnet fil tæller heller
#: ikke med i sit eget vindue — ellers ville pin være en omfordeling i stedet for
#: en garanti. I `memory/curated` er der ingen kvote, så pin er harmløs der; den
#: bevares fordi den samme kode betjener begge mapper.
#:
#: Navnet er et præfiks-match, så flere filer kan pinnes ved at give dem
#: præfikset. Filen skal ligge direkte i `memory/curated` eller `memory/daily`.
_PINNED_PREFIX = "pin-"

#: Importeret viden der skal være SØGBAR uden at fortrænge egne noter.
#:
#: HVORFOR (18/10-2026): Bjørn bad om at få de 101 claude-mem-filer fra 2026 ind
#: i søgeindekset — ikke som rå filer på disken, men som noget `recall` faktisk
#: finder. Målt før: 0 chunks fra `imports/`; de to pinnede destillater (54
#: chunks) var alt der var kommet ind.
#:
#: De ligger i en DEDIKERET mappe og læses UDEN kvote fordi importeret
#: materiale ikke er mine egne noter: det skal kunne slettes som én mappe uden
#: at røre den øvrige hukommelse. (Før 18/10-2026 var et argument også at
#: kvoten var 30 og curated havde 115 filer — det argument er væk nu, da
#: curated ikke længere har en kvote; sletbarheden er den ægte grund.)
#:
#: Filtreret ved KOPI-tid, ikke her: kun filer med `metadata.modified: 2026` blev
#: kopieret ind (33 aug, 67 sep, 1 okt). De øvrige 428 har intet `modified`-felt
#: og beskriver en kodebase der har flyttet sig — de ville give selvsikker viden
#: om filer der ikke findes længere.
_IMPORTED_SUBDIRS = ["memory/imported"]


#: Workspace-filer på roden der SKAL være søgbare via `recall`.
#:
#: HVORFOR PLAYBOOKS.md er med (målt 23/10-2026): filen blev oprettet samme dag
#: som opskrifter og fælder blev flyttet UD af QUICK_FACTS. Målt i indekset:
#: 1.225 chunks og NUL fra PLAYBOOKS — så `recall("mobil-APK byg og udgiv")`
#: svarede kun med MEMORY-sektioner. Filen var on-demand og usøgelig, altså
#: reelt glemt medmindre nogen huskede at læse den. Det er samme fejl som
#: QUICK_FACTS-loftet, bare med omvendt fortegn: før var indholdet usynligt
#: fordi det blev klippet, nu fordi det aldrig blev indekseret.
#:
#: QUICK_FACTS.md er bevidst IKKE med: den injiceres UBETINGET i prompten hver
#: tur, så dens chunks ville stjæle plads i recall-resultaterne uden at give
#: konteksten noget den ikke allerede har. (Er loftet på 20.000 tegn engang
#: overskredet, skal det valg tages om — så er filen ikke længere altid synlig.)
_ROOT_MEMORY_FILES = [
    "MEMORY.md",
    "USER.md",
    "SOUL.md",
    "STANDING_ORDERS.md",
    "SKILLS.md",
    "PLAYBOOKS.md",
]


def _memory_files(ws: Path | None = None) -> list[Path]:
    ws = ws or _workspace_dir()
    files: list[Path] = []
    for name in _ROOT_MEMORY_FILES:
        p = ws / name
        if p.exists():
            files.append(p)
    # Importeret materiale: UDEN kvote (se _IMPORTED_SUBDIRS). rglob fordi
    # hver import ligger i sin egen undermappe (fx claude-mem/).
    for subdir in _IMPORTED_SUBDIRS:
        d = ws / subdir
        if d.is_dir():
            files.extend(sorted(f for f in d.rglob("*.md") if f.is_file()))
    # Varig viden (`memory/curated`): ALLE filer, ingen kvote — se _DAILY_FILE_LIMIT.
    # Rullende log (`memory/daily`): de nyeste efter mtime.
    #
    # 2026-09-04 (memory repair, R3): sortering er MTIME, ikke navn. Navnesortering
    # droppede tavst curated-memory.md (promotion-target, 3.460 linjer) fordi "c"
    # sorterer før "sansernes-arkiv-…".
    for subdir, limit in (("memory/curated", None), ("memory/daily", _DAILY_FILE_LIMIT)):
        d = ws / subdir
        if d.is_dir():
            candidates = [f for f in d.glob("*.md") if f.is_file()]
            # Pinnede filer holdes UDEN FOR kvoten (se _PINNED_PREFIX).
            pinned = [f for f in candidates if f.name.startswith(_PINNED_PREFIX)]
            candidates = [f for f in candidates if not f.name.startswith(_PINNED_PREFIX)]
            candidates.sort(key=_file_mtime)
            if limit is None:
                files.extend(candidates)
            else:
                files.extend(candidates[-limit:])
            files.extend(sorted(pinned, key=_file_mtime))
    return files


def _file_mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


#: Maks tegn i én chunks tekst — stien tæller med.
_CHUNK_MAX = 800
#: Mindste krop der er værd at indeksere.
_CHUNK_MIN = 20
#: Adskiller i overskrifts-stien. Valgt fordi den ikke optræder i overskrifter.
_STI = " › "

#: Filer hvor hvert PUNKT er sin egen chunk, ikke hvert 800-tegns vindue.
#:
#: HVORFOR (5/11-2026, målt): Bjørn spurgte «hvad har jeg af køretøjer? og hvilke
#: motor har de?». Faktaen står i `USER.md` under `## Personal` — men sektionen er
#: 27 linjer og blev delt i 6 vilkårlige 800-tegns vinduer. El-cykel-faktaen landede
#: i chunk 5 SAMMEN med drone-app, drone og en sætning der var klippet midt over, så
#: vektoren blev et gennemsnit af fem ubeslægtede emner. Søgningen gav dagens egen
#: samtale i top-3 og faktaen uden for top-12. Fejlen gentager sig for HVER fakta i
#: filen: en vektor kan ikke pege på én ting når den bærer ti.
#:
#: Vinduer er det rigtige valg for prosa (MEMORY.md-sektioner, daglige noter), hvor
#: en chunk ER et sammenhængende ræsonnement. Fakta-filer er det modsatte: hver linje
#: er en selvstændig sandhed der skal kunne findes alene.
_FAKTA_FILES = ("USER.md",)


def _chunk_fakta(text: str, source: str) -> list[Chunk]:
    """Del en fakta-fil i chunks pr. PUNKT, så én fakta bliver én vektor.

    Hver chunk bærer sin overskrifts-sti (samme kontrakt som ``_chunk_markdown``),
    så «Personal: - **Køretøjer:** El-cykel 2× 1000 W» kan findes på både emne og
    sti. Et punkt der i sig selv er længere end ``_CHUNK_MAX`` deles stadig i
    vinduer — ellers ville den lange post være usøgelig i sin helhed.
    """
    chunks: list[Chunk] = []
    stak: list[tuple[int, str]] = []
    post: list[str] = []

    def sti() -> str:
        return _STI.join(h for niv, h in stak if niv > 1)

    def flush() -> None:
        nonlocal post
        samlet = " ".join(l for l in (x.strip() for x in post) if l)
        post = []
        if len(samlet) < _CHUNK_MIN:
            return
        s = sti()
        praefiks = f"{s}: " if s else ""
        plads = max(_CHUNK_MAX - len(praefiks), _CHUNK_MIN)
        for i in range(0, len(samlet), plads):
            stykke = samlet[i:i + plads]
            if len(stykke) < _CHUNK_MIN and chunks:
                break
            chunks.append(Chunk(text=praefiks + stykke, source=source, section=s))

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            flush()
            niveau = len(stripped) - len(stripped.lstrip("#"))
            titel = stripped.lstrip("#").strip()
            while stak and stak[-1][0] >= niveau:
                stak.pop()
            if titel:
                stak.append((niveau, titel))
            continue
        # Et nyt punkt starter på en liste-markør. Fortsættelseslinjer (indrykket
        # eller uden markør) hører til punktet ovenfor — de er samme fakta.
        if stripped[:2] in ("- ", "* ", "+ ") or (stripped[:3].rstrip(".").isdigit() and stripped[2:4] in (". ", ") ")):
            flush()
            post.append(stripped)
        elif stripped:
            post.append(stripped)
    flush()
    return chunks


def _chunk_markdown(text: str, source: str) -> list[Chunk]:
    """Del markdown i chunks der hver BÆRER sin overskrifts-sti i teksten.

    ## Hvorfor overskriften står i TEKSTEN (5/10-2026)

    Målt på Bjørns MEMORY.md (980 KB, 792 `##`-sektioner): den gamle chunker
    gav **2.859 chunks, og 2.844 af dem (99,5 %) indeholdt IKKE sin egen
    overskrift** i den tekst der blev embeddet. Forespørgslen «VESC hardware
    status» gav derfor «Curated Memory», «Årsagen», «Læren» og «Hairline-kanten
    i mørkt tema» — mens filen har en 8.281-tegns sektion der HEDDER
    «VESC — hardware-status». Titlen var usynlig for vektoren.

    Scorerne lå inden for 0,007 af hinanden på tværs af urelaterede sektioner
    (0,688–0,695), altså ren støj, og `raw_score == score` så ingen
    transformation fladede dem. 2.859 embeddings kostede 6.121 ms pr. søgning,
    mens den leksikalske fallback fandt de rigtige sektioner på 262 ms.

    ## Tre ændringer

    * **Stien står foran kroppen i `text`**, så den embeddes med.
    * **`section` er STIEN**, ikke den nærmeste overskrift. Før blev
      «VESC — hardware-status › Læren» bare «Læren» — og «Læren» optrådte 14
      gange i filen med hver sin betydning, «Fejlen» 14, «Rettelsen» 13.
    * **Der flushes på OVERSKRIFTER, ikke på blanke linjer.** En sektion med ti
      afsnit blev ti chunks. Lange sektioner deles stadig, men i vinduer der
      hver bærer stien — den gamle `joined[:800]` SMED resten væk, så 12.040 af
      den største sektions 12.840 tegn var usøgbare.
    """
    chunks: list[Chunk] = []
    stak: list[tuple[int, str]] = []
    krop: list[str] = []

    def sti() -> str:
        # H1 udelades: det er filens titel, og `source` baerer allerede hvilken
        # fil det er. Stod den med, ville «Jarvis Memory» vaere en KONSTANT paa
        # hver af de 1.997 chunks — den udvander vektoren og spiser plads i
        # prompt-linjen uden at skelne noget fra noget.
        return _STI.join(h for niv, h in stak if niv > 1)

    def flush() -> None:
        nonlocal krop
        samlet = " ".join(l for l in (x.strip() for x in krop) if l)
        krop = []
        if len(samlet) < _CHUNK_MIN:
            return
        s = sti()
        praefiks = f"{s}: " if s else ""
        plads = max(_CHUNK_MAX - len(praefiks), _CHUNK_MIN)
        # Vinduer, ikke afklipning: en lang sektion skal stadig kunne soeges
        # frem i sin helhed.
        for i in range(0, len(samlet), plads):
            stykke = samlet[i:i + plads]
            if len(stykke) < _CHUNK_MIN and chunks:
                break
            chunks.append(Chunk(text=praefiks + stykke, source=source, section=s))

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            flush()
            niveau = len(stripped) - len(stripped.lstrip("#"))
            titel = stripped.lstrip("#").strip()
            while stak and stak[-1][0] >= niveau:
                stak.pop()
            if titel:
                stak.append((niveau, titel))
        else:
            krop.append(stripped)
    flush()
    return chunks


def _embed_ollama(texts: list[str]) -> np.ndarray | None:
    """Embed a list of texts via Ollama. Returns (N, D) array or None on failure.

    Batch-kald (/api/embed, ÉT round-trip for hele listen) i stedet for N serielle
    /api/embeddings-kald. Dette var den STØRSTE assembly-hotspot: recall-søgningen
    embeddede memory-korpusset 85-229× ét ad gangen (~1,8s på idle GPU, kø'er under
    load). Vektorerne er identiske med per-tekst (cosine 1.0, verificeret). Falder
    tilbage til per-tekst-loopet hvis batch-endpointet mangler (ældre ollama)."""
    if not texts:
        return None
    import time as _t_e
    _t0_e = _t_e.monotonic()
    try:
        import httpx
        # DELT I PORTIONER (18/10-2026): ét kald med HELE korpus kan ikke naa
        # igennem. Maalt: en fuld gen-indeksering sender 7.574 chunks, og med
        # ``timeout=30`` timede batch-kaldet ud efter 568 s — hvorefter
        # per-tekst-fallbacken (timeout 20 pr. tekst) heller ikke kunne naa
        # det, og indekset blev bygget UDEN embeddings. Portionen er sat efter
        # maalt gennemloeb: ~130 ms pr. chunk paa GTX 1070 → 128 chunks ≈ 17 s,
        # altsaa rigelig margin til 90 s-timeouten ogsaa naar GPU'en er travl.
        _EMBED_BATCH = 128
        _EMBED_TIMEOUT_S = 90
        _all_embs: list[list[float]] = []
        for _start in range(0, len(texts), _EMBED_BATCH):
            _portion = list(texts[_start:_start + _EMBED_BATCH])
            resp = httpx.post(
                f"{_ollama_base()}/api/embed",
                json={"model": _EMBED_MODEL, "input": _portion},
                timeout=_EMBED_TIMEOUT_S,
            )
            if resp.status_code != 200:
                logger.debug(
                    "memory_search: batch embed uventet svar (%s) — falder til per-tekst",
                    resp.status_code,
                )
                _all_embs = []
                break
            embs = resp.json().get("embeddings")
            if not (isinstance(embs, list) and len(embs) == len(_portion) and embs):
                logger.debug("memory_search: batch embed gav uventet svar — falder til per-tekst")
                _all_embs = []
                break
            _all_embs.extend(embs)
        if len(_all_embs) == len(texts):
            try:
                from core.services import turn_trace as _tt
                _tt.mark("embed", f"ms-corpus n={len(texts)}",
                         int((_t_e.monotonic() - _t0_e) * 1000))
            except Exception:
                pass
            return np.array(_all_embs, dtype=np.float32)
    except Exception as exc:
        logger.debug("memory_search: batch embed fejlede — falder til per-tekst: %s", exc)
    # Fallback: per-tekst (bevarer korrekthed hvis batch-endpointet ikke virker).
    try:
        import httpx
        embeddings = []
        for text in texts:
            resp = httpx.post(
                f"{_ollama_base()}/api/embeddings",
                json={"model": _EMBED_MODEL, "prompt": text},
                timeout=20,
            )
            if resp.status_code != 200:
                return None
            emb = resp.json().get("embedding")
            if not emb:
                return None
            embeddings.append(emb)
        return np.array(embeddings, dtype=np.float32)
    except Exception as exc:
        logger.warning("memory_search: Ollama embed failed: %s", exc)
        return None


def _embed_single(text: str) -> np.ndarray | None:
    """Query-vektor i SAMME rum som memory_search-indekset (OpenAI eller nomic efter flade-nøglen)."""
    from core.services.embed_surface import embed_query
    return embed_query("memory_search", text, _embed_single_nomic)


def _embed_corpus(texts: list[str]) -> np.ndarray | None:
    from core.services.embed_surface import embed_corpus
    return embed_corpus("memory_search", texts, _embed_ollama)


def _embed_single_nomic(text: str) -> np.ndarray | None:
    # Delegér til semantic_memory's CACHEDE embedder, så query-embeddet deles med
    # search_brain/private_brain (samme tekst embeddes ellers 4-5× pr. assembly).
    # Samme model/endpoint/output-form; falder tilbage til lokal impl ved fejl.
    try:
        from core.services.semantic_memory import _embed_ollama as _shared_embed
        return _shared_embed(text)
    except Exception:
        result = _embed_ollama([text])
        return result[0] if result is not None else None


def _cosine_sim(query_vec: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """Cosine similarity between query (D,) and matrix (N, D)."""
    q = query_vec / (np.linalg.norm(query_vec) + 1e-10)
    return _normalized_rows(matrix) @ q


def _normalized_rows(matrix):
    norms = np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-10
    return matrix / norms


#: Fittet TF-IDF-model pr. korpus (21/12-2026). ``fit_transform`` paa bjorns 16.894
#: chunks koster 3-3,6 s, og fallbacken rammes netop naar serveren er presset
#: (query-embeddet fejler) — uden cache gjorde belastningen hvert opslag dyrere.
#: Noeglen er korpussets indhold, saa en aendret memory-fil giver et nyt fit.
_TFIDF_CACHE: "OrderedDict[tuple[int, int], tuple]" = OrderedDict()
_TFIDF_CACHE_MAX = 4  # en pr. workspace i brug; matricen er sparse, men ikke gratis
_TFIDF_LOCK = threading.Lock()
_TFIDF_FIT_LOCK = threading.Lock()  # samtidige miss paa samme korpus fitter EN gang


def _fit_tfidf(texts):
    from sklearn.feature_extraction.text import TfidfVectorizer
    vec = TfidfVectorizer(ngram_range=(1, 2), max_features=10000)
    return vec, vec.fit_transform(texts)


def _tfidf_model(texts: list[str]):
    """(vectorizer, matrix) for ``texts``; fittes kun naar korpus er nyt."""

    key = (len(texts), hash(tuple(texts)))
    with _TFIDF_LOCK:
        hit = _TFIDF_CACHE.get(key)
        if hit is not None:
            _TFIDF_CACHE.move_to_end(key)
            return hit
    with _TFIDF_FIT_LOCK:
        with _TFIDF_LOCK:  # en anden traad kan have fittet mens vi ventede
            hit = _TFIDF_CACHE.get(key)
            if hit is not None:
                _TFIDF_CACHE.move_to_end(key)
                return hit
        vec, matrix = _fit_tfidf(texts)
        with _TFIDF_LOCK:
            _TFIDF_CACHE[key] = (vec, matrix)
            while len(_TFIDF_CACHE) > _TFIDF_CACHE_MAX:
                _TFIDF_CACHE.popitem(last=False)
        return vec, matrix


def _tfidf_search(query: str, chunks: list[Chunk], limit: int, *, prepared=None) -> list[dict]:
    """Fallback TF-IDF search when Ollama is unavailable."""
    try:
        from sklearn.metrics.pairwise import cosine_similarity as sk_cosine
        if not chunks:
            return []
        vec, matrix = prepared or _tfidf_model([c.text for c in chunks])
        q_vec = vec.transform([query])
        scores = sk_cosine(q_vec, matrix)[0]
        top_idx = np.argsort(scores)[::-1][:limit]
        return [
            {
                "text": chunks[i].text,
                "source": chunks[i].source,
                "section": chunks[i].section,
                "score": float(scores[i]),
                "method": "tfidf",
            }
            for i in top_idx
            if scores[i] > 0.01
        ]
    except Exception as exc:
        logger.error("memory_search: tfidf failed: %s", exc)
        return []


# Index structure stored on disk
_INDEX_CACHE_PATH_NAME = "runtime/memory_search_index.pkl"


def _cache_path(ws: Path | None = None) -> Path:
    return (ws or _workspace_dir()) / _INDEX_CACHE_PATH_NAME


_REBUILD_LOCK = threading.Lock()
_REBUILD_ACTIVE = False

#: Hvor mange nye chunks der embeddes mellem hvert checkpoint (3/11-2026).
_REBUILD_CHECKPOINT_EVERY = 1024


def _chunk_all_files(files: list[Path], ws: Path | None = None) -> list[Chunk]:
    """Læs + chunk alle memory-filer. HURTIGT — kun fil-I/O, INGEN embedding."""
    all_chunks: list[Chunk] = []
    ws = ws or _workspace_dir()
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
            try:
                rel = str(f.relative_to(ws))
            except ValueError:
                rel = f.name
            # Fakta-filer chunkes pr. punkt, ikke pr. 800-tegns vindue — se
            # _FAKTA_FILES. Prosa-filer beholder vinduerne.
            if f.name in _FAKTA_FILES:
                all_chunks.extend(_chunk_fakta(text, rel))
            else:
                all_chunks.extend(_chunk_markdown(text, rel))
        except Exception as exc:
            logger.warning("memory_search: failed to read %s: %s", f, exc)
    return all_chunks


def _load_cached_vectors(ws: Path | None = None) -> dict[str, "np.ndarray"]:
    """chunk-tekst → vektor fra den eksisterende cache, til INKREMENTEL reindex.

    Tom dict betyder "ingen brugbar cache" → kalderen laver en fuld embed.
    Modelskift invaliderer alt (vektorer fra to modeller må aldrig blandes).
    Self-safe: enhver fejl → {} → fuld embed, som før."""
    try:
        cache = _cache_path(ws) if ws is not None else _cache_path()
        if not cache.exists():
            return {}
        with open(cache, "rb") as fh:
            data = pickle.load(fh)
        if data.get("model") != _model_tag():
            return {}
        chunks = data.get("chunks") or []
        embs = data.get("embeddings")
        if embs is None or len(chunks) != len(embs):
            return {}
        return {c.text: embs[i] for i, c in enumerate(chunks)}
    except Exception:
        return {}


def _progress_path(ws: Path | None = None) -> Path:
    """Checkpoint-fil for en rebuild der ikke er færdig. Ligger ved siden af cachen,
    så den følger samme workspace (og de samme test-monkeypatches)."""
    cache = _cache_path(ws) if ws is not None else _cache_path()
    return cache.with_name(f"{cache.name}.progress")


def _load_progress_vectors(ws: Path | None = None) -> dict[str, "np.ndarray"]:
    """Vektorer fra en AFBRUDT rebuild, så den genoptages i stedet for at starte forfra.

    Rod (målt 3/11-2026): rebuild'en kørte i en daemon-tråd og embeddede hele
    korpuset i ét hug. En proces der stoppede midt i (genstart, nedlukning, et
    script der faldt tilbage) kastede ALLE ~30 minutter væk — og intet i
    tilstanden viste at det var sket; næste søgning startede blot forfra.
    Nu skrives hver portion til en sidecar, som næste rebuild læser som genbrug.
    Self-safe: enhver fejl → {} (fuld embed, som før)."""
    try:
        path = _progress_path(ws) if ws is not None else _progress_path()
        if not path.exists():
            return {}
        with open(path, "rb") as fh:
            data = pickle.load(fh)
        if data.get("model") != _model_tag():
            return {}
        vecs = data.get("vectors")
        return vecs if isinstance(vecs, dict) else {}
    except Exception as exc:
        logger.warning("memory_search: kunne ikke læse rebuild-checkpoint: %s", exc)
        return {}


def _save_progress_vectors(vecs: dict[str, "np.ndarray"], ws: Path | None = None) -> None:
    """Atomisk checkpoint, så en afbrudt rebuild højst mister én portion."""
    try:
        path = _progress_path(ws) if ws is not None else _progress_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}-{uuid.uuid4().hex[:8]}")
        try:
            with open(tmp, "wb") as fh:
                pickle.dump({"model": _model_tag(), "vectors": vecs,
                             "saved_at": datetime.now(UTC).isoformat()}, fh)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning("memory_search: kunne ikke gemme rebuild-checkpoint: %s", exc)


def _clear_progress_vectors(ws: Path | None = None) -> None:
    """Fjern checkpointet når cachen er skrevet — ellers vokser det ubrugt."""
    try:
        path = _progress_path(ws) if ws is not None else _progress_path()
        path.unlink(missing_ok=True)
    except Exception as exc:
        logger.debug("memory_search: kunne ikke rydde rebuild-checkpoint: %s", exc)


def _build_and_cache_index(
    files: list[Path], current_mtimes: dict[str, float], ws: Path | None = None
) -> None:
    """Byg indeks og skriv cache. Kaldes KUN fra baggrunds-tråden.

    INKREMENTEL siden 2026-08-20 (Bjørn: "kold start tog over 40 sek?"). FØR blev
    HELE korpuset re-embeddet hver gang ÉN memory-fil skiftede mtime — og Jarvis
    skriver til sine memory-filer under stort set hver tur. Målt i produktion:
    `ms-corpus n=658` tog 14,5-16,4 s, TRE ture i træk. Baggrundstråden beskyttede
    ganske vist kalderens TRÅD, men ikke den delte RESSOURCE: ollama serialiserer
    pr. model, så assemblyens egne embeds stod i kø bag de 658 → recall_bundle
    +16,5 s, cognitive state +10,7 s, assembly 2 s → 15-17 s.

    Nu genbruges vektoren for hver chunk hvis TEKST er uændret; kun ægte nye/ændrede
    chunks embeddes. Typisk tur: 1-5 embeds i stedet for 658. Resultatet er
    bit-identisk med en fuld rebuild (samme model, samme tekst → samme vektor)."""
    # Legacy-compatible: only pass the workspace down when the caller gave one
    # (tests monkeypatch _chunk_all_files/_cache_path with the old signatures).
    if ws is None:
        all_chunks = _chunk_all_files(files)
        if not all_chunks:
            return
        reuse = _load_cached_vectors()
    else:
        all_chunks = _chunk_all_files(files, ws)
        if not all_chunks:
            return
        reuse = _load_cached_vectors(ws)
    # Genbrug = cache + checkpoint fra en AFBRUDT rebuild. Sidstnævnte er grunden
    # til at et afbrud ikke længere koster hele arbejdet.
    progress = _load_progress_vectors(ws)
    if progress:
        reuse = {**progress, **reuse}
        logger.warning(
            "memory_search: genoptager afbrudt rebuild — %d chunks hentet fra checkpoint",
            sum(1 for c in all_chunks if c.text in progress),
        )
    todo = [i for i, c in enumerate(all_chunks) if c.text not in reuse]
    embeddings: "np.ndarray | None" = None
    if todo:
        # I PORTIONER med checkpoint efter hver: en rebuild der dør midt i
        # (proces-stop, genstart) mister højst én portion i stedet for alle ~30 min.
        nye: dict[str, "np.ndarray"] = {}
        for start in range(0, len(todo), _REBUILD_CHECKPOINT_EVERY):
            portion = [all_chunks[i].text for i in todo[start:start + _REBUILD_CHECKPOINT_EVERY]]
            arr = _embed_corpus(portion)
            if arr is None or len(arr) != len(portion):
                # Skriv ALDRIG en cache med huller: de huller ville være usøgbare
                # for evigt, fordi cachen så matcher mtimes og aldrig bygges om.
                logger.warning(
                    "memory_search: rebuild afbrudt efter %d/%d nye chunks — checkpoint bevaret",
                    len(nye), len(todo),
                )
                return
            for i, text in enumerate(portion):
                nye[text] = arr[i]
            _save_progress_vectors({**progress, **nye}, ws)
            logger.info("memory_search: rebuild %d/%d nye chunks",
                        min(start + len(portion), len(todo)), len(todo))
        reuse = {**reuse, **nye}
    if reuse:
        dim = len(next(iter(reuse.values())))
        embeddings = np.zeros((len(all_chunks), dim), dtype=np.float32)
        mangler = 0
        for i, c in enumerate(all_chunks):
            v = reuse.get(c.text)
            if v is None:
                mangler += 1
            else:
                embeddings[i] = v
        if mangler:
            logger.warning("memory_search: %d chunks uden vektor — cachen skrives ikke", mangler)
            return
        logger.info("memory_search: inkrementel reindex — %d genbrugt, %d embeddet",
                    len(all_chunks) - len(todo), len(todo))
    try:
        cache = _cache_path(ws) if ws is not None else _cache_path()
        cache.parent.mkdir(parents=True, exist_ok=True)
        # ATOMISK (3/11-2026). Før blev den LEVENDE cache skrevet direkte med
        # open(cache, "wb") + pickle.dump. Rebuild'en kører i en daemon-tråd, så
        # en proces der stopper midt i skrivningen efterlod en AFKORTET pickle —
        # og hver efterfølgende søgning fejlede med "Ran out of input" og faldt
        # til tfidf, indtil nogen slettede filen i hånden. Målt 3/11: 12.953
        # chunks / 29,5 min spildt, og fejlen var usynlig i svaret.
        # Nu: skriv til en tmp-fil i SAMME mappe, fsync, og omdøb atomisk. En
        # læser ser enten den gamle eller den nye fil — aldrig en halv.
        tmp = cache.with_name(f"{cache.name}.tmp-{os.getpid()}-{uuid.uuid4().hex[:8]}")
        try:
            from core.services.prompt_sections.central_workspace_recall import replace_index
            data = {
                "chunks": list(all_chunks), "embeddings": embeddings,
                "mtimes": dict(current_mtimes), "model": _model_tag(),
                "built_at": datetime.now(UTC).isoformat(),
            }
            with open(tmp, "wb") as fh:
                pickle.dump(data, fh)
                fh.flush()
                os.fsync(fh.fileno())
                replace_index(tmp, cache, fh, data)
        finally:
            tmp.unlink(missing_ok=True)
        _clear_progress_vectors(ws)
        logger.info("memory_search: index rebuilt in bg (%d chunks, embeddings=%s)",
                    len(all_chunks), embeddings is not None)
    except Exception as exc:
        logger.warning("memory_search: cache save failed: %s", exc)


def _schedule_background_rebuild(
    files: list[Path], current_mtimes: dict[str, float], ws: Path | None = None
) -> None:
    """Kør en fuld re-embed i BAGGRUNDEN (fire-and-forget, kun én ad gangen). Så en bruger-søgning
    ALDRIG blokerer på et fuldt re-embed (Bjørn 9. jul: 'search_memory hænger' — hver memory-fil-
    ændring invaliderede HELE indekset → inline re-embed af alle chunks = minutter → run/stream-hang)."""
    global _REBUILD_ACTIVE
    with _REBUILD_LOCK:
        if _REBUILD_ACTIVE:
            return
        _REBUILD_ACTIVE = True

    # Propagér kalderens kontekst (bl.a. user_id) til baggrunds-tråden — ContextVars arves IKKE af
    # nye tråde, og _chunk_all_files → _workspace_dir() KRÆVER et user-context. Uden dette fejler
    # rebuild'en (kan ikke læse workspace-filer) og indekset genopbygges aldrig.
    import contextvars
    ctx = contextvars.copy_context()

    def _run() -> None:
        global _REBUILD_ACTIVE
        try:
            # EN proces ad gangen: api og runtime genopbyggede ellers det samme indeks samtidig (dobbelte
            # OpenAI-kald og 429'ere). Den anden proces genbruger den foerstes faerdige cache.
            from core.runtime.process_lock import run_exclusive_rebuild
            cache = _cache_path(ws) if ws is not None else _cache_path()
            run_exclusive_rebuild(
                cache.with_name(cache.name + ".rebuild.lock"), cache,
                lambda: _build_and_cache_index(files, current_mtimes, ws),
            )
        except Exception as exc:
            logger.warning("memory_search: background rebuild failed: %s", exc)
        finally:
            with _REBUILD_LOCK:
                _REBUILD_ACTIVE = False

    threading.Thread(target=lambda: ctx.run(_run), name="memory-search-reindex", daemon=True).start()


def _index_version(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _load_or_build_index(
    ws: Path | None = None,
) -> tuple[list[Chunk], np.ndarray | None, dict[str, float]]:
    """Returnér (chunks, embeddings, mtimes). BLOKERER ALDRIG på et fuldt re-embed:
      - frisk cache → brug den (semantisk søgning).
      - FORÆLDET cache → server den STRAKS + genopbyg i baggrunden (let-forældet ≫ hængende).
      - ingen/brudt cache → chunk filerne hurtigt (ingen embed) → embeddings=None → tfidf-fallback,
        og embed i baggrunden.
    Kun-fil-mtime-ændring invaliderer ikke længere søgningen synkront (den var roden til hanget).

    2026-07-18: det unpicklede indeks holdes nu i memory (per-workspace, nøglet på .pkl-
    filens mtime). FØR: hvert search_memory-kald `pickle.load`'ede HELE indekset fra disk
    (Bjørns var 4,6 MB) under _INDEX_LOCK → samtidige ture serialiserede på ~2-3s unpickle
    pr. tur = den næststørste synlige svartid-post efter experience-embedderen. Nu unpickles
    kun når .pkl'en faktisk skifter (filidentitet, størrelse og tider); ellers genbruges den in-memory-kopi. Awareness-
    neutralt (identisk indhold/resultat)."""
    ws = ws or _workspace_dir()
    files = _memory_files(ws)
    current_mtimes = {str(f): _file_mtime(f) for f in files}
    cache = _cache_path(ws)
    if cache.exists():
        try:
            key = str(cache)
            version = _index_version(cache.stat())
            mem = _MEM_INDEX.get(key)
            if mem is not None and mem.get("version") == version:
                cached = mem["data"]  # in-memory hit — ingen disk-unpickle
            else:
                with open(cache, "rb") as fh:
                    actual = _index_version(os.fstat(fh.fileno()))
                    cached = pickle.load(fh)
                _MEM_INDEX[key] = {"version": actual, "data": cached}
            if cached.get("mtimes") == current_mtimes and cached.get("model") == _model_tag():
                return cached["chunks"], cached.get("embeddings"), current_mtimes
            # Forældet → server den gamle index straks, genopbyg async.
            _schedule_background_rebuild(files, current_mtimes, ws)
            return cached.get("chunks", []), cached.get("embeddings"), cached.get("mtimes", current_mtimes)
        except Exception as exc:
            logger.warning("memory_search: cache load failed: %s", exc)
            # Læg den brudte fil til side ÉN gang (3/11-2026). Uden dette blev den
            # samme afkortede pickle forsøgt indlæst ved HVER søgning: log-støj,
            # tfidf-fallback — og rebuild'en blev aldrig færdig, fordi filen stadig
            # "fandtes" og hvert kald fejlede på den. Navnet bevares til undersøgelse.
            try:
                _MEM_INDEX.pop(str(cache), None)
                cache.replace(cache.with_name(
                    f"{cache.name}.corrupt-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
                ))
            except Exception as exc2:
                logger.warning("memory_search: kunne ikke flytte brudt cache: %s", exc2)
    # Ingen/brudt cache: chunk hurtigt (ingen embed) → tfidf-fallback nu; embed i baggrunden.
    all_chunks = _chunk_all_files(files, ws)
    _schedule_background_rebuild(files, current_mtimes, ws)
    return all_chunks, None, current_mtimes


def _is_quarantined(text: str) -> bool:
    """True if a chunk has been marked as retracted/false.

    2026-05-22 (Claude): added so search_memory cannot resurface
    chunks that contain known-false claims. Quarantine marker is the
    literal token "[QUARANTINED" anywhere in the chunk text. The
    marker is written by humans (or by Claude during review) after a
    hallucination has been identified and corrected — the entry stays
    in the file for audit trail, but ranking treats it as filtered.

    Examples that match:
      "[QUARANTINED 2026-05-22 — HALLUCINATION] ~~Assets domain ...~~"
      "[QUARANTINE NOTE 2026-05-22 (Claude)] ..."
    """
    if not text:
        return False
    return "[QUARANTINED" in text or "[QUARANTINE NOTE" in text


def _candidate_er_primaer(text: str) -> bool:
    """True når `[CANDIDATE→`-markøren er chunkens PRIMÆRE indhold.

    ## Hvorfor (28/10-2026, målt slut-til-slut)

    Penaltyen fra 22/5-2026 var skrevet til legacy `[CANDIDATE→...]`-hint-linjer
    fra en bulk-rewrite af MEMORY.md. Men `_chunk_markdown` joiner alle linjer
    med mellemrum, så betingelsen `"[CANDIDATE→" in text` ramte ALT der blot
    indeholdt markøren — inklusive `carried:`-metadata midt i en ellers
    værdifuld daily-entry.

    Målt på `memory/daily/2026-10-18.md`: 119 af 130 chunks (91 %) bar markøren,
    og i ALLE stod den som `carried:`-metadata i slutningen (position 405-473 af
    528-622 tegn). De blev demoteret til 0,3× — under `adjusted_scores <= 0.1`-
    filteret — og kunne derfor aldrig surface. Probe: en næsten ordret streng
    fra filen scorer raw cosine 0,763 (rank #0 af 12.696 chunks) men var
    FRAVÆRENDE fra top-8; semantisk fjerne imported-filer vandt i stedet.

    Skelnen er ikke «indeholder markøren» men «ER markøren indholdet». Målt på
    samme fil: 0 af 119 daily-chunks er primære, og MEMORY.md har kun 2 chunks
    med markøren tilbage — bulk-rewriten er forbi, så penaltyen vogter reelt
    intet længere.
    """
    pos = text.find("[CANDIDATE→")
    if pos < 0:
        return False
    # Metadata-formen: markøren står EFTER en `carried:`-linje i samme chunk.
    if "carried:" in text[:pos]:
        return False
    # Ellers kun primær når den står forrest — efter et sti-præfiks som
    # `_chunk_markdown` sætter foran kroppen ("<sektion>: <krop>").
    hoved = text[:pos]
    if hoved and not hoved.rstrip().endswith(":"):
        return False
    return True


def _source_matches(chunk_source: str, sources: list[str] | None) -> bool:
    if not sources:
        return True
    name = chunk_source.replace("\\", "/").split("/")[-1]
    return chunk_source in sources or name in sources


def search_memory(
    query: str,
    *,
    limit: int = 5,
    sources: list[str] | None = None,
    workspace_dir: Path | None = None,
) -> list[dict]:
    """Search workspace memory files by semantic similarity.

    Returns a list of matching chunks with source, section, and score.

    Quarantined chunks (containing "[QUARANTINED" or "[QUARANTINE NOTE"
    markers) are excluded — they remain in the source files for audit
    but cannot resurface as evidence in recall.

    ``sources`` (2026-09-04): restrict to these file names / relative paths,
    e.g. ``["MEMORY.md"]``. ``workspace_dir``: search an explicit workspace
    instead of resolving it from the user context.
    """
    query = query.strip()
    if not query:
        return []

    with _INDEX_LOCK:
        chunks, embeddings, _ = _load_or_build_index(workspace_dir)

    if not chunks:
        return []

    if sources:
        keep = [i for i, c in enumerate(chunks) if _source_matches(c.source, sources)]
        if not keep:
            return []
        chunks = [chunks[i] for i in keep]
        if embeddings is not None:
            embeddings = embeddings[keep]

    from core.services.prompt_sections import central_workspace_recall as prepared
    if embeddings is not None:
        # Semantic search
        q_emb = _embed_single(query)
        if q_emb is not None:
            rows = None if sources else prepared.normalized_rows(workspace_dir, embeddings)
            if rows is not None:
                from core.services.prompt_sections.central_recall_candidates import workspace_scores
                scores = workspace_scores(rows, q_emb, lambda: rows @ (q_emb / (np.linalg.norm(q_emb) + 1e-10)))
            else:
                scores = _cosine_sim(q_emb, embeddings)
            # 2026-05-22 (Claude): apply CANDIDATE penalty BEFORE picking
            # top_idx so genuinely-curated entries surface above legacy
            # [CANDIDATE→...] entries that the bulk-rewrite preserved as
            # low-confidence hints. 0.3x penalty matches recall_engine.
            #
            # 28/10-2026: penaltyen rammer nu KUN chunks hvor markøren er det
            # PRIMÆRE indhold (`_candidate_er_primaer`). Den brede betingelse
            # demoterede 89 % af alle daily-chunks fordi de bærer markøren som
            # `carried:`-metadata — se helperens docstring for målingen.
            adjusted_scores = scores.copy()
            if rows is not None:
                chunks = tuple(chunks)  # Keep the checked immutable chunks aligned through ranking.
            penalties = prepared.penalty_indices(workspace_dir, rows, chunks)
            if penalties is None:
                penalties = (i for i, chunk in enumerate(chunks) if _candidate_er_primaer(chunk.text))
            for i in penalties:
                adjusted_scores[i] = adjusted_scores[i] * 0.3
            top_idx = np.argsort(adjusted_scores)[::-1][:limit * 3]
            results = []
            for i in top_idx:
                if adjusted_scores[i] <= 0.1:
                    continue
                if _is_quarantined(chunks[i].text):
                    continue
                results.append({
                    "text": chunks[i].text,
                    "source": chunks[i].source,
                    "section": chunks[i].section,
                    "score": float(adjusted_scores[i]),
                    "raw_score": float(scores[i]),
                    "candidate_penalty": _candidate_er_primaer(chunks[i].text),
                    "method": "embedding",
                })
                if len(results) >= limit:
                    break
            return results

    # Fallback (also applies quarantine filter)
    lexical = None if sources else prepared.lexical_model(workspace_dir, [c.text for c in chunks])
    raw = (_tfidf_search(query, chunks, limit * 2, prepared=lexical)
           if lexical else _tfidf_search(query, chunks, limit * 2))
    filtered = [r for r in raw if not _is_quarantined(r.get("text", ""))]
    return filtered[:limit]


def invalidate_index() -> None:
    """Force index rebuild on next search (call after memory file writes)."""
    try:
        _cache_path().unlink(missing_ok=True)
        logger.info("memory_search: index invalidated")
    except Exception as exc:
        logger.warning("memory_search: invalidate failed: %s", exc)


def get_index_stats() -> dict:
    """Return stats about the current index (without rebuilding)."""
    cache = _cache_path()
    if not cache.exists():
        return {"status": "not_built", "chunk_count": 0}
    try:
        with open(cache, "rb") as fh:
            cached = pickle.load(fh)
        chunks = cached.get("chunks") or []
        has_embeddings = cached.get("embeddings") is not None
        return {
            "status": "ready",
            "chunk_count": len(chunks),
            "has_embeddings": has_embeddings,
            "model": cached.get("model", ""),
            "built_at": cached.get("built_at", ""),
            "file_count": len(cached.get("mtimes") or {}),
        }
    except Exception:
        return {"status": "corrupt", "chunk_count": 0}

#!/usr/bin/env bash
# Deploy efter commit — den ENESTE vej (7/11-2026).
#
# ## Hvorfor denne fil findes
#
# Målt 7/11-2026: jeg havde lavet en ny /tmp/deploy_*.sh til hver deploy den
# uge — seks styk. De var kopier af hinanden, og de havde alle samme fejl:
#
#   1. Drain-kaldet pegede på `scripts/drain_visible_runs.py`, et filnavn der
#      ikke findes NOGEN steder i repoet. Jeg havde opfundet det. Husets eget
#      script heder `drain_before_restart.py`.
#   2. Exit-koden blev læst som `echo "$(date -Is) drain rc=$?"`. `$(date -Is)`
#      er en kommando-substitution inde i samme streng, og den kører FØRST —
#      så `$?` var `date`s exit-kode, altid 0. Fejlen var tavs i alle seks
#      logs, og jeg citerede «drain rc=0» som bevis for at det gik fint.
#   3. Derfor genstartede scriptet midt i en levende tur. Kl. 18:11:29 blev
#      `visible-369960d3f5554ae4` stemplet `interrupted` / `shutdown`.
#
# Bjørn, samme aften: «Du glemte defer». Han havde ret. `deferred_restart.py`
# har eksisteret siden 3/10 og gør præcis det jeg havde bygget en dårlig
# efterligning af: venter til MIT run er dødt OG ingen andre kører, og
# ABBRYDER hellere end at dræbe en tur (30 min vindue).
#
# Et løfte om at «huske defer» er ikke et værn — det er den samme fejlform som
# `genstart_sikkert.sh` selv skriver om: «Efter den første sagde jeg at jeg
# ville tjekke først. Det gjorde jeg ikke; jeg genstartede fire gange til. Et
# løfte er ikke et værn.» Derfor dette script: vejen er scriptet, ikke hukommelsen.
#
# ## Brug
#
#   setsid nohup scripts/deploy_efter_commit.sh > /dev/null 2>&1 < /dev/null
#
# Kør den AFKOBLET: den venter på idle, og en tur der venter på sig selv
# venter for evigt.
#
# Exit-koder: 0 = genstartet og verificeret. 2 = UDSKUDT, der kørte noget.
#             1 = genstart fejlede. 3 = koden i processen matcher ikke commit.
set -uo pipefail

REPO="${REPO:-/media/projects/jarvis-v2}"
LOG="${LOG:-/tmp/deploy.log}"
PY="${PY:-/opt/conda/envs/ai/bin/python3}"
TJENESTER="${TJENESTER:-jarvis-api,jarvis-runtime}"

: > "$LOG"

COMMIT_SHORT=$(git -C "$REPO" rev-parse --short HEAD)
COMMIT_FULL=$(git -C "$REPO" rev-parse HEAD)
COMMIT_EPOCH=$(git -C "$REPO" show -s --format=%ct HEAD)
echo "$(date -Is) START — $COMMIT_SHORT, venter paa idle (defer)" >> "$LOG"

# Varig historik (24/12-2026). $LOG overskrives ved hvert deploy og ligger paa tmpfs, saa «hvem genstartede api'et kl.
# 21:50?» kunne ikke besvares bagefter: sudo-loggen viste kun `bs` paa pts/4. Her gemmes hvert deploy med commit, bruger,
# terminal og foraelder-proces, og slutstatus (exit-kode) — append-only, aldrig overskrevet.
HISTORIK="${HISTORIK:-$HOME/.jarvis-v2/logs/deploy-historik.log}"
_historik() {
  local t; t=$(tty 2>/dev/null) || t="ingen"   # `tty` skriver «not a tty» paa stdout uden terminal
  mkdir -p "$(dirname "$HISTORIK")" 2>/dev/null
  printf '%s %s commit=%s bruger=%s tty=%s forælder=%s\n' "$(date -Is)" "$1" "$COMMIT_SHORT" "$(id -un)" \
    "$t" "$(ps -o comm= -p "$PPID" 2>/dev/null | tr -d ' ')" >> "$HISTORIK" 2>/dev/null || true
}
trap '_historik "SLUT rc=$?"' EXIT
_historik START

# Trin 1: DEFER. Dette er husets egen mekanisme — ikke en drain jeg selv har
# opfundet. Tomt run-id betyder «vent paa at INTET lever», hvilket er praecis
# hvad en genstart kraever: den draeber alle koersler, ikke kun min.
cd "$REPO" || exit 1
JARVIS_DEPLOY_REPO="$REPO" JARVIS_DEPLOY_EXPECTED_OID="$COMMIT_FULL" \
  "$PY" "$REPO/scripts/deferred_restart.py" "" "$TJENESTER" >> "$LOG" 2>&1
# Exit-koden laeses PAA SIN EGEN LINJE, foer nogen kommando-substitution.
# Det er hele grunden til at den gamle form loej: `$(date)` inde i samme
# streng nulstillede `$?` inden det blev laest.
rc=$?
echo "$(date -Is) deferred_restart rc=$rc" >> "$LOG"

if [ "$rc" -eq 2 ]; then
  echo "$(date -Is) UDSKUDT — der koerte stadig noget. Ingen genstart, intet tabt." >> "$LOG"
  exit 2
fi
if [ "$rc" -ne 0 ]; then
  echo "$(date -Is) FEJL — genstarten lykkedes ikke (rc=$rc)." >> "$LOG"
  exit 1
fi

# Trin 2: BEVIS at den koerende proces er startet EFTER commit. En genstart
# der ikke naaede frem ser identisk ud med en der gjorde, hvis man kun læser
# «rc=0».
API_START=$(systemctl show jarvis-api -p ActiveEnterTimestamp --value \
  | xargs -I{} date -d {} +%s 2>/dev/null || echo 0)
RT_START=$(systemctl show jarvis-runtime -p ActiveEnterTimestamp --value \
  | xargs -I{} date -d {} +%s 2>/dev/null || echo 0)
echo "$(date -Is) api-start epoch=$API_START · rt-start epoch=$RT_START · commit=$COMMIT_EPOCH" >> "$LOG"

if [ "$API_START" -lt "$COMMIT_EPOCH" ] || [ "$RT_START" -lt "$COMMIT_EPOCH" ]; then
  echo "$(date -Is) FEJL — en tjeneste koerer stadig fra FOER commit." >> "$LOG"
  exit 3
fi

# Trin 3: STIKPROEVE. Maalt 7/11-2026 fejlede den HVER gang: den importerede
# `deferred_restart` fra `core.services`, men scriptet ligger i `scripts/` —
# importen kunne aldrig lykkes. En vagt der altid fejler, og som alligevel blev
# efterfulgt af «FAERDIG», maaler intet; den gjorde kun loggen utryg at laese.
#
# Nu maaler den det der faktisk kan vaere brudt: hvert `core/`-modul commit'en
# aendrede skal kunne importeres af samme Python som tjenesten bruger. En
# manglende afhaengighed eller syntaksfejl fanges her i stedet for foerst naar
# tjenesten skal bruge modulet — og fejler den, faeldes deployet (exit 1).
echo "--- stikproeve ---" >> "$LOG"
CHANGED_CORE=$(git -C "$REPO" show --name-only --pretty=format: "$COMMIT_SHORT" \
  | grep -E '^core/.*\.py$' | sort -u)
if [ -z "$CHANGED_CORE" ]; then
  echo "stikproeve: ingen core-moduler aendret i $COMMIT_SHORT — intet at importere" >> "$LOG"
else
  STIKPROEVE_RC=0
  while IFS= read -r f; do
    MOD=$(printf '%s' "$f" | sed 's#/#.#g; s#\.py$##')
    if "$PY" -c "import sys; sys.path.insert(0, '$REPO'); import $MOD" >> "$LOG" 2>&1; then
      echo "stikproeve OK: $MOD" >> "$LOG"
    else
      echo "stikproeve FEJL: $MOD kunne ikke importeres" >> "$LOG"
      STIKPROEVE_RC=1
    fi
  done <<< "$CHANGED_CORE"
  if [ "$STIKPROEVE_RC" -ne 0 ]; then
    echo "$(date -Is) AFBRUDT — $COMMIT_SHORT koerer, men stikproeven fejlede" >> "$LOG"
    exit 1
  fi
fi

# Trin 4: MAAL kodeidentitet. /health.commit_full er læst af processen ved
# DENS start (apps/api/jarvis_api/process_identity.py) — ikke ved forespørgsel.
# Faerdig maa ikke paastaas; den skal maales. Tom/ulaeselig svar = ikke bevist.
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8080/health}"
RUNNING=""
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
  RUNNING=$(curl -fsS --max-time 3 "$HEALTH_URL" 2>/dev/null \
    | "$PY" -c 'import sys,json; print(json.load(sys.stdin).get("commit_full",""))' 2>/dev/null || true)
  [ -n "$RUNNING" ] && break
  sleep 2
done
echo "$(date -Is) kodeidentitet: koerende=${RUNNING:-<ukendt>} forventet=$COMMIT_FULL" >> "$LOG"
if [ "$RUNNING" != "$COMMIT_FULL" ]; then
  echo "$(date -Is) ADVARSEL — processen koerer ${RUNNING:-<ukendt>}, ikke $COMMIT_SHORT. IKKE levende paa den nye kode." >> "$LOG"
  exit 3
fi

# Trin 4b: BEGGE enheder. jarvis-api (8080) og jarvis-runtime (8011) kører samme app og læser hver deres BOOT_COMMIT ved processtart; en
# blandet tilstand (den ene på ny kode, den anden på gammel) er målt 23/12-2026 (api på 758ef7dda, runtime på b06e89acb). Begge skal måles.
RUNTIME_HEALTH_URL="${RUNTIME_HEALTH_URL:-http://127.0.0.1:8011/health}"
RUNNING_RT=""
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
  RUNNING_RT=$(curl -fsS --max-time 3 "$RUNTIME_HEALTH_URL" 2>/dev/null \
    | "$PY" -c 'import sys,json; print(json.load(sys.stdin).get("commit_full",""))' 2>/dev/null || true)
  [ -n "$RUNNING_RT" ] && break
  sleep 2
done
echo "$(date -Is) kodeidentitet runtime: koerende=${RUNNING_RT:-<ukendt>} forventet=$COMMIT_FULL" >> "$LOG"
if [ "$RUNNING_RT" != "$COMMIT_FULL" ]; then
  echo "$(date -Is) ADVARSEL — jarvis-runtime koerer ${RUNNING_RT:-<ukendt>}, ikke $COMMIT_SHORT. BLANDET kodeidentitet." >> "$LOG"
  exit 3
fi

echo "$(date -Is) FAERDIG — $COMMIT_SHORT er levende i BEGGE enheder" >> "$LOG"
exit 0

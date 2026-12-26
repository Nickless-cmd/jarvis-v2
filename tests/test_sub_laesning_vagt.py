"""AST-vagt (trin 1.1, 25/12-2026): skelner LEGITIM protokollæsning af ``claims['sub']`` fra brug af den som IDENTITETSNØGLE.

Ca. 30 steder læser tokenets ``sub`` direkte. Det er først et problem når værdien bruges som nøgle til data/registre: ``sub`` er K for en token fra den
kanoniske login-vej og L (Discord-id) for en legacy-owner-token, mens al kontekst og alle rækker er nøglet på L. Vagten klassificerer hver læsning ud fra hvad
der SKER med værdien:

* ``sammenligning`` — indgår i ``==``/``!=`` (autorisationstjek mod en principal): legitim protokol.
* ``kanonisk`` — gives til en resolver (``canonical_principal``, ``bro_noegle``, ``samme_identitet``, ``validate_claim`` …): legitim.
* ``tilstede`` — kun testet for tilstedeværelse (``if not claims.get('sub')``): legitim.
* ``NOEGLE`` — alt andet: værdien flyder videre som data/nøgle. KRÆVER en eksplicit post i ``TILLADT`` med en begrundelse; en ny ukendt post fejler vagten, og en
  post der ikke længere findes (forældet) fejler også, så listen aldrig bliver en gravplads.

Poster markeret ``UDESTAAENDE`` er kendte raa-nøgle-forbrugere der skal gøres kanoniske før generation-piloten kan aktiveres
(docs/specs/2026-12-25-owner-identitet-kortlaegning-og-migrationsplan.md §3B).
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KANON = {'canonical_principal', 'bro_noegle', 'samme_identitet', 'kanonisk_ejer', 'validate_claim', 'require_generation',
         'account_blocked', 'resolve_canonical_identity', 'kontekst_id'}

PROTOKOL = 'PROTOKOL'
UDESTAAENDE = 'UDESTAAENDE'
TILLADT = {
    ('apps/api/jarvis_api/middleware/jarvisx_user_routing.py', 'jarvisx_user_routing_middleware'): (PROTOKOL, 'opløser sub til konto/arbejdsrum og binder kontekst-id (L) — roden til identitetsbindingen'),
    ('apps/api/jarvis_api/middleware/security_headers.py', '_authenticated_subject'): (PROTOKOL, 'afgør kun om kaldet er autentificeret (headers/audit)'),
    ('apps/api/jarvis_api/nexus_request_metadata.py', 'verified_token_metadata'): (PROTOKOL, 'principalen er det PRÆCISE id tokenet bærer; opløsningen er alias-bevidst nedstrøms (resolve_registered_owner/_er_tilbagekaldt, trin 1.4)'),
    ('apps/api/jarvis_api/routes/auth.py', 'pair_create'): (PROTOKOL, 'telefonens token udstedes for tokenets EGEN sub (samme_identitet mod kontekst-id); enheds-ejeren forbliver kontekst-id (trin 1.3)'),
    ('apps/api/jarvis_api/routes/auth_enheder.py', '_token_med_app_id'): (PROTOKOL, 'tokenet med app_id udstedes for kalderens EGEN sub (samme_identitet mod kontekst-id); jti bogføres på samme id (trin 1.3)'),
    ('apps/api/jarvis_api/routes/jarvisx_authtokens.py', 'whoami_token'): (PROTOKOL, 'rapporterer tokenets subject tilbage til klienten; broen opløser det nu kanonisk'),
    ('apps/api/jarvis_api/routes/jarvisx_bridge.py', 'jarvisx_bridge_ws'): (PROTOKOL, 'registreringsidentitet; sammenlignes med samme_identitet og nøgles kanonisk af registret (trin 1.1)'),
    ('apps/api/jarvis_api/routes/jarvisx_processes.py', 'operator_wakeup_fired'): (PROTOKOL, 'get_user_row(sub) kræver en aktiv owner-RÆKKE: en K-token virker, en legacy-token afvises (ønsket)'),
    ('apps/api/jarvis_api/routes/users.py', 'delete_one'): (PROTOKOL, 'audit-actor (streng i log), ikke en datanøgle'),
    ('apps/api/jarvis_api/routes/users.py', 'patch_one'): (PROTOKOL, 'audit-actor (streng i log), ikke en datanøgle'),
    ('apps/api/jarvis_api/routes/voice_live.py', 'aabn_samtale'): (PROTOKOL, 'agent-billetten skal bære kalderens EGEN sub og generation (ingen omskrivning/hævning); ikke en data-nøgle — kontekst bindes af middlewaren (trin 1.2)'),
    ('core/runtime/jarvisx_auth.py', 'verify_token'): (PROTOKOL, 'tjekker præfikset «external:» for jti-kravet'),
    ('core/runtime/token_renewal.py', 'renew'): (PROTOKOL, 'fornyelse; sub valideres straks mod generationen (validate_claim)'),
    ('core/services/attachment_authorization.py', 'current_verified_principal'): (PROTOKOL, 'returnerer den VERIFICEREDE sub (jti + frisk tilbagekaldelsesliste); ejerskab afgøres af require_session_owner (resolve_canonical_identity) og rutine-sammenligninger bruger samme_identitet; de øvrige != sammenligner kilder med samme token (trin 3a)'),
    ('core/services/flade_ack_authority.py', '_record_scoped_inner'): (PROTOKOL, 'fallback EFTER canonical_principal; sammenlignes derefter med scope.principal'),
    ('core/services/flade_late_followup.py', 'deliver'): (PROTOKOL, 'fallback EFTER canonical_principal; sammenlignes derefter med scope.principal'),
    ('core/services/flade_late_positive.py', 'record'): (PROTOKOL, 'fallback EFTER canonical_principal; sammenlignes derefter med scope.principal'),
    ('core/services/service_principal_token.py', 'valider_claims'): (PROTOKOL, 'serviceprincipalens EGET id sammenlignes med claimet service_principal og registret — aldrig en brugernoegle'),
    ('core/services/routine_pause_transaction.py', '_claims'): (PROTOKOL, 'læses til sammenligning med kontoens id i samme transaktion'),
}


def _er_sub(n):
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'get' and n.args \
            and isinstance(n.args[0], ast.Constant) and n.args[0].value == 'sub':
        return True
    return isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and n.slice.value == 'sub'


def _navn(c):
    return c.id if isinstance(c, ast.Name) else (c.attr if isinstance(c, ast.Attribute) else '')


def klassificer(kilde: str) -> list[tuple[str, str, int]]:
    træ = ast.parse(kilde)
    forælder = {c: p for p in ast.walk(træ) for c in ast.iter_child_nodes(p)}

    def omgivende(n):
        while n in forælder:
            n = forælder[n]
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return n.name
        return '<modul>'

    ud = []
    for n in ast.walk(træ):
        if not _er_sub(n):
            continue
        rod = n
        while rod in forælder:
            p = forælder[rod]
            if (isinstance(p, (ast.BoolOp, ast.IfExp)) or (isinstance(p, ast.Call) and _navn(p.func) == 'str' and rod in p.args)
                    or (isinstance(p, ast.Attribute) and p.attr in {'strip', 'lower'})
                    or (isinstance(p, ast.Call) and isinstance(p.func, ast.Attribute) and p.func.attr in {'strip', 'lower'})):
                rod = p
                continue
            break
        p = forælder.get(rod)
        if isinstance(p, ast.Compare):
            art = 'sammenligning'
        elif isinstance(p, ast.Call) and _navn(p.func) in KANON:
            art = 'kanonisk'
        elif isinstance(p, (ast.If, ast.UnaryOp, ast.IfExp)):
            art = 'tilstede'
        else:
            art = 'NOEGLE'
        ud.append((art, omgivende(n), n.lineno))
    return ud


def _find_noegle_poster():
    poster = {}
    for mappe in ('core', 'apps/api'):
        for f in sorted((ROOT / mappe).rglob('*.py')):
            if 'tests' in f.parts:
                continue
            try:
                kilde = f.read_text(encoding='utf-8')
            except OSError:
                continue
            if "'sub'" not in kilde and '"sub"' not in kilde:
                continue
            for art, funktion, _ in klassificer(kilde):
                if art == 'NOEGLE':
                    poster.setdefault((str(f.relative_to(ROOT)), funktion), 0)
    return set(poster)


def test_hver_noegle_brug_af_claims_sub_er_kendt_og_begrundet():
    fundet = _find_noegle_poster()
    ukendte = sorted(fundet - set(TILLADT))
    assert not ukendte, (
        'ny læsning af claims[\'sub\'] der flyder videre som nøgle: %s — brug canonical_principal/bro_noegle/samme_identitet, '
        'eller tilføj en BEGRUNDET post i TILLADT' % ukendte)
    forældede = sorted(set(TILLADT) - fundet)
    assert not forældede, f'poster i TILLADT findes ikke længere (ryd op): {forældede}'


def test_der_er_ingen_udestaaende_raa_noegle_forbrugere_tilbage():
    """Alle kendte rå `sub`-forbrugere er enten legitim protokol (med begrundelse) eller gjort kanoniske (trin 1.1–1.4 og 3a). En NY udestående post kræver en bevidst ændring her."""
    udestaaende = sorted(k for k, (art, _) in TILLADT.items() if art == UDESTAAENDE)
    assert udestaaende == []
    assert all(begrundelse for _, begrundelse in TILLADT.values())


def test_klassificeringen_skelner_protokol_fra_noegle():
    kilde = '''
def a(claims, principal):
    return claims.get("sub") != principal                      # sammenligning
def b(claims):
    return canonical_principal(str(claims.get("sub") or ""))   # kanonisk
def c(claims):
    if not claims.get("sub"):                                   # tilstede
        return None
def d(claims):
    uid = str(claims.get("sub") or "")                          # nøgle
    return REGISTER[uid]
def e(claims):
    return {"owner": claims["sub"]}                            # nøgle (dict-værdi)
def f(claims):
    return samme_identitet(claims.get("sub"), "x")             # kanonisk
'''
    art = {funktion: a for a, funktion, _ in klassificer(kilde)}
    assert art == {'a': 'sammenligning', 'b': 'kanonisk', 'c': 'tilstede', 'd': 'NOEGLE', 'e': 'NOEGLE', 'f': 'kanonisk'}

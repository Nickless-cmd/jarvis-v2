/**
 * DEN VALGTE KONFIGURATION: H (fastholdt tempo) ved 80 %, som den stod i fart-lab (1/12-2026).
 *
 *   node valgt.mjs --skriv <ud.json>   skriver konfigurationen og golden-sporene
 *   node valgt.mjs --tjek <golden.json> sammenligner nuværende motor med de frosne spor (exit 1 ved afvigelse)
 *
 * «Golden-spor» = en kontrolsum af hele den viste-tekst-serie pr. frame (60 Hz, fase 0) for hvert scenarie. En senere
 * implementering (fx i produktionen) skal give PRÆCIS samme serie for samme leveringsplan, ellers er det ikke den oplevelse,
 * der blev valgt. Dette er ikke en accepttest af oplevelsen, men en detektor for utilsigtet ændring.
 */
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { execSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { simulate, holdCfg } from "./candidates.mjs";
import { LAB_SCENARIER } from "./lab.mjs";

const hit = dirname(fileURLToPath(import.meta.url));
const src = resolve(hit, "../..");
const F = 0.8;
const sha = (b) => "sha256:" + createHash("sha256").update(b).digest("hex");

export function spor() {
  const ud = {};
  for (const sc of LAB_SCENARIER) {
    const { serie } = simulate(sc.plan, holdCfg(F), { tailMs: 40000 });
    const total = sc.plan.reduce((s, [, n]) => s + n, 0);
    const tekst = serie.map((p) => `${p.t}:${p.shown}`).join(",");
    const rate = [];
    for (
      let a = 0;
      a + 1000 <= (serie.find((p) => p.shown >= total)?.t ?? 0);
      a += 1000
    ) {
      const v = (t) => serie.filter((p) => p.t <= t).at(-1).shown;
      rate.push(v(a + 1000) - v(a));
    }
    ud[sc.navn] = {
      frames: serie.length,
      totalTegn: total,
      faerdigMs: Math.round(serie.find((p) => p.shown >= total)?.t ?? NaN),
      sekvens: sha(tekst),
      tegnPrSekund: rate,
    };
  }
  return ud;
}

const arg = process.argv[2],
  fil = process.argv[3];
if (arg === "--skriv") {
  const git = (a) =>
    execSync(`git ${a}`, { cwd: hit, encoding: "utf-8" }).trim();
  const filer = [
    "harness/pacer-isolation/candidates.mjs",
    "harness/pacer-isolation/fart-lab.tsx",
    "harness/pacer-isolation/lab.mjs",
    "lib/paceFade.ts",
    "lib/streamingTextTail.ts",
    "components/rich/MarkdownRenderer.tsx",
  ];
  const cfg = holdCfg(F);
  const ud = {
    valgt: "H (fastholdt tempo) ved 80 %",
    valgtAf: "Bjørn, efter visuel afprøvning i fart-lab, 1/12-2026",
    motor: {
      fil: "apps/jarvis-desk/src/harness/pacer-isolation/candidates.mjs",
      funktion: "advance(holdCfg(0.8), clock, now, target, shown)",
      commit: git("log -1 --format=%H -- " + resolve(hit, "candidates.mjs")),
    },
    konfiguration: cfg,
    forklaring: {
      "hold.f": "hastighedsfaktor 0,8 (80 %)",
      "hold.sDef": "antaget kildetempo før det er målt, tegn/s",
      "hold.vindue": "sekunder bagud til gennemsnitligt kildetempo",
      "hold.minData":
        "sekunder mellem første og seneste ankomst før estimatet bruges",
      "hold.tauUp / tauDown":
        "tidskonstant (s) når det låste tempo stiger / falder",
      "hold.smax": "loft for kildetempoet, tegn/s",
      "hold.lMax": "blød forsinkelsesgrænse: tempo ≥ pending / lMax",
      "hold.min": "laveste tempo, tegn/s",
      glideTau: "glidningens tidskonstant, s",
    },
    ordanimation: {
      beskrivelse:
        "Uændret fra main: MarkdownRenderer med bevarBlokke; ordenes fade følger pacerens tempo via CSS-variablerne --pace-fade-ms og --pace-delay-ms på .msg-jarvis-wrap.",
      tempoTilFade:
        "rateRef.current = clock.rate (H bærer selv hastigheden; ingen ekstra faktor)",
      fadeMsForRate: "min(220, max(70, 1000·6 / rate))",
      delayMsForFade: "min(60, 0,33 · fade)",
      veed80Procent:
        "tempo ca. 141 tegn/s → fade 70 ms (gulvet), forsinkelse 23 ms",
    },
    frameloekke: {
      kilde: "requestAnimationFrame",
      ved_aktivering: "clock.lastFrame = performance.now()",
      stop: "når alt er vist; genstart ved ny levering",
    },
    filer: Object.fromEntries(
      filer.map((f) => [f, sha(readFileSync(resolve(src, f)))]),
    ),
    golden: spor(),
  };
  writeFileSync(fil, JSON.stringify(ud, null, 2));
  console.log("skrevet", fil, Object.keys(ud.golden).length, "golden-spor");
} else if (arg === "--tjek") {
  const g = JSON.parse(readFileSync(fil)).golden;
  const nu = spor();
  let afv = 0;
  for (const [navn, v] of Object.entries(g)) {
    const ok = nu[navn]?.sekvens === v.sekvens;
    if (!ok) afv++;
    console.log(`${ok ? "OK  " : "AFVIGER"} ${navn}  (${v.frames} frames)`);
  }
  console.log(
    afv
      ? `\n${afv} scenarier afviger fra den frosne oplevelse`
      : "\nalle scenarier giver præcis samme serie som den valgte konfiguration",
  );
  process.exit(afv ? 1 : 0);
} else {
  console.error("brug: valgt.mjs --skriv <ud.json> | --tjek <golden.json>");
  process.exit(2);
}

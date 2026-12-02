import { chromium } from 'playwright'
import { readFileSync } from 'node:fs'

const A = JSON.parse(readFileSync('/tmp/doc.json', 'utf8')).doc          // pak m. padding:12px + margin-hack
const C = JSON.parse(readFileSync('/tmp/doc_neutral.json', 'utf8')).doc  // pak u. padding

const probe = (luft) => `
<script>
(function () {
  var sidste = -1;
  function sig() {
    try {
      var b = document.body;
      var h = Math.max(b ? b.scrollHeight : 0, b ? b.offsetHeight : 0);
      if (h <= 0 || h === sidste) return;
      sidste = h;
      parent.postMessage({ type: 'maal', raa: h, meldt: h + ${luft} }, '*');
    } catch (e) {}
  }
  function over() {
    try {
      var d = document.documentElement;
      parent.postMessage({
        type: 'over',
        lodret: d.scrollHeight - window.innerHeight,
        vandret: d.scrollWidth - window.innerWidth,
        ramme: window.innerHeight,
        bredde: window.innerWidth
      }, '*');
    } catch (e) {}
  }
  sig();
  window.addEventListener('load', function () { sig(); setTimeout(over, 80) });
  [150, 400, 800].forEach(function (ms) { setTimeout(function () { sig(); over() }, ms) });
})();
</script>
`

async function kør(navn, srcdoc) {
  const browser = await chromium.launch()
  const page = await browser.newPage({ viewport: { width: 820, height: 900 } })
  await page.setContent('<body style="margin:0"><div id="v"></div></body>')
  const r = await page.evaluate(({ srcdoc }) => new Promise((resolve) => {
    const ud = { raa: null, meldt: null, lodret: null, vandret: null, ramme: null, bredde: null }
    const f = document.createElement('iframe')
    f.sandbox = 'allow-scripts'
    f.style.cssText = 'width:100%;border:0;display:block;height:160px'
    window.addEventListener('message', (e) => {
      if (e.source !== f.contentWindow) return
      const d = e.data || {}
      if (d.type === 'maal') { ud.raa = d.raa; ud.meldt = d.meldt; f.style.height = d.meldt + 'px' }
      if (d.type === 'over') {
        ud.lodret = d.lodret; ud.vandret = d.vandret; ud.ramme = d.ramme; ud.bredde = d.bredde
        resolve(ud)
      }
    })
    f.srcdoc = srcdoc
    document.getElementById('v').appendChild(f)
    setTimeout(() => resolve(ud), 3000)
  }), { srcdoc })
  await browser.close()
  const flag = []
  if (r.lodret > 0) flag.push('LODRET SCROLL')
  if (r.vandret > 0) flag.push('VANDRET SCROLL')
  console.log(
    `${navn}\n  raa=${r.raa}  meldt=${r.meldt}  ramme=${r.ramme}px  ` +
    `overlodret=${r.lodret}  overvandret=${r.vandret}  ${flag.length ? '← ' + flag.join(' + ') : '← ingen scroll'}`
  )
  return r
}

console.log('=== A: som i dag — pak m. padding:12px, mit margin:-12px, script +24 ===')
await kør('A', A + probe(24))
console.log('\n=== C: neutral pakning (padding:0), intet hack, script +0 ===')
await kør('C', C + probe(0))

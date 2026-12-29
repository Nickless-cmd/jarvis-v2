// Original vector landscape from the supplied Companion v1 design.
export const landscape = `<svg viewBox="0 0 360 142" preserveAspectRatio="xMidYMid slice"><defs>
<linearGradient id="sky" x2="0" y2="1">
<stop stop-color="#335b72"/>
<stop offset=".43" stop-color="#b4a893"/>
<stop offset=".65" stop-color="#ffce91"/>
<stop offset="1" stop-color="#387579"/>
</linearGradient>
<linearGradient id="skys">
<stop stop-color="#152e38"/>
<stop offset=".34" stop-color="#183442" stop-opacity=".88"/>
<stop offset=".76" stop-color="#183442" stop-opacity="0"/>
</linearGradient>
<radialGradient id="skyr">
<stop stop-color="#ffedb9"/>
<stop offset="1" stop-color="#ffd381" stop-opacity="0"/>
</radialGradient>
</defs>
<rect width="360" height="142" fill="url(#sky)"/>
<circle cx="262" cy="68" r="58" fill="url(#skyr)"/>
<circle cx="262" cy="68" r="17" fill="#fff2c9"/>
<path d="M140 47h61l32 2h-84M273 41l63-3h24v4M255 57l71-3-18 3" fill="#ffe5c0" opacity=".37"/>
<path d="M0 76Q67 54 156 78T289 80Q320 69 360 71V100H0" fill="#657f7c"/>
<path d="M0 90Q127 65 212 91L360 85V142H0" fill="#518184"/>
<path d="M235 92h53m-47 4h35m-44 4h52m-62 4h70m-60 5h40m-41 5h33" stroke="#fdddaa" opacity=".68"/>
<path d="M140 113L237 105 209 102 172 88 140 87M360 78L323 86 289 99 337 103H360" fill="#2c5e62"/>
<path d="M360 91Q313 100 284 112T134 142H360" fill="#153d41"/>
<path d="M360 106Q290 115 251 142H360" fill="#102c31"/>
<path d="M0 0l-7 16h4l-7 10h8v6h4v-6h8L3 16h4Z" transform="translate(310 85) scale(0.5)" fill="#173f42"/>
<path d="M0 0l-7 16h4l-7 10h8v6h4v-6h8L3 16h4Z" transform="translate(319 79) scale(0.66)" fill="#173f42"/>
<path d="M0 0l-7 16h4l-7 10h8v6h4v-6h8L3 16h4Z" transform="translate(333 73) scale(0.8200000000000001)" fill="#173f42"/>
<path d="M0 0l-7 16h4l-7 10h8v6h4v-6h8L3 16h4Z" transform="translate(346 67) scale(0.98)" fill="#173f42"/>
<path d="M0 0l-7 16h4l-7 10h8v6h4v-6h8L3 16h4Z" transform="translate(354 61) scale(1.1400000000000001)" fill="#173f42"/>
<g stroke="#394f53" fill="none">
<path d="M210 51q4-1 6 3 3-5 7-5m5-9q3 0 4 3 2-4 6-4"/>
</g>
<rect width="360" height="142" fill="url(#skys)"/>
</svg>`

// Keep the original lake and forest. Only fixed assets enter the SVG.
const nightSky = landscape
  .replace('#335b72', '#121e39').replace('#b4a893', '#34527a')
  .replace('#ffce91', '#768fa8').replace('#387579', '#253f59')
  .replace('#ffedb9', '#accff7').replace('#ffd381', '#7694bf')
  .replace('#fff2c9', '#e3efff').replace('#fdddaa', '#c4e7ff')
  .replace('#657f7c', '#334b63').replace('#518184', '#36566d')
  .replace('<circle cx="262"', '<path d="M143 31h2m29 7h1m17-24h2m42 9h1m32 4h2m30-13h1m-13 34h2m33-21h1" stroke="#deedff" stroke-width="1.7" stroke-linecap="round"/><circle cx="262"')

const clouds = '<path d="M159 56q20-11 38-5 8-21 34-10 23-26 56-3 19-9 38 6 22-4 35 6v14H159" fill="#8095a8" opacity=".83"/>'
const rain = '<path d="M205 61l-7 12m26-8-7 12m28-16-7 12m33-10-7 12m25-15-7 12m30-8-7 12m29-15-7 12m23-9-7 12" stroke="#d3e6f4" stroke-width="1.6" stroke-linecap="round" opacity=".8"/>'
export function weatherLandscape(night?: boolean, description = '') {
  const base = night ? nightSky : landscape
  const wet = /regn|byge|rain|drizzle|torden/i.test(description)
  if (!wet && !/skyet|skydække|cloud|tåge|sne|snow/i.test(description)) return base
  const sky = night ? base : base.replace('#ffce91', '#abc5cd').replace('#b4a893', '#7895a7')
  return sky.replace('<path d="M0 76', clouds + (wet ? rain : '') + '<path d="M0 76')
}

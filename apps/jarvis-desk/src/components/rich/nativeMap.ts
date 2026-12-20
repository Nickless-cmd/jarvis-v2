/** Geographic evidence stays distinct from a list of marker names. */
export type RouteData = { provider: 'osrm'; profile: 'driving'; geometry_status: 'available'; attribution: string; geometry: { type: 'LineString'; coordinates: [number, number][] }; distance_km: number; duration_min: number }
export function parseRouteData(raw: unknown): RouteData | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>, g = r.geometry as Record<string, unknown> | undefined
  if (r.geometry_status !== 'available' || r.provider !== 'osrm' || r.profile !== 'driving' || typeof r.attribution !== 'string' || !r.attribution.trim() || r.attribution.length > 200 || !g || g.type !== 'LineString' || !Array.isArray(g.coordinates) || g.coordinates.length < 2 || g.coordinates.length > 2048) return null
  if (!g.coordinates.every(p => Array.isArray(p) && p.length === 2 && p.every(v => typeof v === 'number' && Number.isFinite(v)) && Math.abs(p[0]) <= 180 && Math.abs(p[1]) <= 90)) return null
  if (![r.distance_km,r.duration_min].every(v => typeof v === 'number' && Number.isFinite(v) && v >= 0)) return null
  return {geometry_status:'available',provider:'osrm',profile:'driving',attribution:r.attribution,geometry:{type:'LineString',coordinates:g.coordinates as [number,number][]},distance_km:r.distance_km as number,duration_min:r.duration_min as number}
}
/** Spherical Mercator normalized world coordinates. Polar points remain explicit. */
export function projectCoordinate(longitude: number, latitude: number): [number,number] {
  const lat = Math.max(-85.05112878, Math.min(85.05112878, latitude)) * Math.PI / 180
  return [(longitude + 180) / 360, (1 - Math.log(Math.tan(lat) + 1 / Math.cos(lat)) / Math.PI) / 2]
}

export type MapView = { x: number; y: number; zoom: number }
const wrap = (n: number) => ((n % 1) + 1) % 1
const clamp = (n: number, min: number, max: number) => Math.max(min, Math.min(max, n))
/** Smallest longitude interval, including coordinates straddling the date line. */
export function fitMapView(coordinates: [number, number][]): MapView {
  const points = coordinates.map(p => projectCoordinate(...p))
  if (!points.length) return { x: .5, y: .5, zoom: 0 }
  const xs = points.map(p => wrap(p[0])).sort((a,b) => a-b)
  let gap = -1, start = xs[0]!
  for (let i=0; i<xs.length; i++) {
    const next = xs[(i+1)%xs.length]! + (i===xs.length-1 ? 1 : 0)
    if (next-xs[i]! > gap) { gap = next-xs[i]!; start = wrap(next) }
  }
  const unwrapped = xs.map(x => x < start ? x+1 : x)
  const minX = Math.min(...unwrapped), maxX = Math.max(...unwrapped)
  const minY = Math.min(...points.map(p=>p[1])), maxY = Math.max(...points.map(p=>p[1]))
  const span = Math.max(maxX-minX, maxY-minY, 1/2**16)
  return {x:wrap((minX+maxX)/2), y:clamp((minY+maxY)/2,0,1), zoom:clamp(Math.floor(Math.log2(240/(256*span))),0,18)}
}
export function mapPosition(longitude: number, latitude: number, view: MapView): [number,number] {
  const [x,y] = projectCoordinate(longitude,latitude), scale=256*2**view.zoom
  return [150 + (wrap(x-view.x+.5)-.5)*scale,150+(y-view.y)*scale]
}
/** Pixel drag follows the pointer; arrow panning uses the same bounded transform. */
export function panMapView(view: MapView, dx: number, dy: number): MapView {
  const scale=256*2**view.zoom
  return {...view,x:wrap(view.x-dx/scale),y:clamp(view.y-dy/scale,0,1)}
}
export function visibleMapTiles(view: MapView) {
  const z=clamp(Math.round(view.zoom),0,18), count=2**z
  const left=wrap(view.x)*count*256-150, top=clamp(view.y,0,1)*count*256-150
  const tiles: {key:string;x:number;y:number;left:number;top:number;url:string}[]=[]
  for(let row=Math.floor(top/256);row<=Math.floor((top+299.999)/256);row++) {
    if(row<0||row>=count) continue
    for(let col=Math.floor(left/256);col<=Math.floor((left+299.999)/256);col++) {
      const x=((col%count)+count)%count
      tiles.push({key:`${z}/${col}/${row}`,x,y:row,left:col*256-left,top:row*256-top,url:`https://tile.openstreetmap.org/${z}/${x}/${row}.png`})
    }
  }
  return tiles.slice(0,9)
}
/** Split wrap discontinuities rather than drawing a fictitious cross-world segment. */
export function routeMapPaths(coordinates: [number,number][], view: MapView): string[] {
  const paths: string[]=[]
  let current: [number,number][]=[]
  for(const p of coordinates) {
    const point=mapPosition(...p,view)
    if(current.length && Math.abs(point[0]-current[current.length-1]![0])>128*2**view.zoom) {
      if(current.length>1) paths.push(current.map(x=>x.join(',')).join(' '))
      current=[]
    }
    current.push(point)
  }
  if(current.length>1) paths.push(current.map(x=>x.join(',')).join(' '))
  return paths
}

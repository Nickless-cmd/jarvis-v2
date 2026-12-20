import {render,screen,fireEvent,cleanup} from '@testing-library/react'
import {afterEach,it,expect,vi} from 'vitest'
import {NativeMap} from './NativeMap'
afterEach(()=>{cleanup();vi.unstubAllGlobals()})
it('never presents a straight marker join as a road route; local accessible controls',()=>{
 const {container}=render(<NativeMap spec={{type:'mapview',title:'Steder',points:[{label:'A',latitude:55,longitude:12,address:''},{label:'B',latitude:56,longitude:13,address:''}],route:['A','B']}}/>);
 expect(container.querySelector('polyline')).toBeNull()
 expect(screen.getByText(/Ingen dokumenteret rute/)).toBeTruthy()
 fireEvent.click(screen.getByRole('button',{name:'2. B'}));expect(screen.getByRole('status').textContent).toContain('B: 56, 13')
 const initialX=container.querySelector('circle')!.getAttribute('cx')
 fireEvent.click(screen.getByRole('button',{name:'Zoom ind'}));expect(screen.getByRole('button',{name:'Zoom ud'})).not.toBeDisabled()
 fireEvent.click(screen.getByRole('button',{name:'Vis alle steder'}));expect(container.querySelector('circle')).toHaveAttribute('cx',initialX)
 expect(container.querySelector('img,iframe')).toBeNull()
})

it('loads only after explicit consent, never persists it, and falls back on tile error',()=>{
 const spec={type:'mapview' as const,title:'Kort',points:[{label:'A',latitude:55,longitude:12,address:''}],route:[]}
 const first=render(<NativeMap spec={spec}/>);
 expect(first.container.querySelectorAll('img')).toHaveLength(0)
 fireEvent.click(screen.getByRole('button',{name:'Vis OpenStreetMap-kort'}))
 const tiles=first.container.querySelectorAll('img')
 expect(tiles.length).toBeGreaterThan(0);expect(tiles.length).toBeLessThanOrEqual(9)
 expect(tiles[0]).toHaveAttribute('referrerpolicy','strict-origin-when-cross-origin')
 expect(screen.getByRole('link',{name:'OpenStreetMap'})).toHaveAttribute('href','https://www.openstreetmap.org/copyright')
 fireEvent.error(tiles[0]!)
 expect(first.container.querySelectorAll('img')).toHaveLength(0)
 expect(screen.getByText(/Kortbaggrunden kunne ikke indlæses/)).toBeTruthy()
 fireEvent.click(screen.getByRole('button',{name:'Prøv kortbaggrunden igen'}))
 expect(first.container.querySelectorAll('img').length).toBeGreaterThan(0)
 first.unmount()
 const second=render(<NativeMap spec={spec}/>);
 expect(second.container.querySelectorAll('img')).toHaveLength(0)
})
it('explains polar projection limits and retains the actual coordinates',()=>{
 render(<NativeMap spec={{type:'mapview',title:'Pol',points:[{label:'Nordpol',latitude:90,longitude:0,address:''}],route:[]}}/>);
 expect(screen.getByText(/85,05/)).toBeTruthy()
 expect(screen.getByRole('status')).toHaveTextContent('90, 0')
})
it('pans by keyboard and touch drag locally and fits markers plus provider geometry',()=>{
 vi.stubGlobal('PointerEvent',MouseEvent)
 const {container}=render(<NativeMap spec={{type:'mapview',title:'Rute',points:[{label:'A',latitude:0,longitude:0,address:''}],route:[],routeData:{provider:'osrm',profile:'driving',geometry_status:'available',attribution:'OSM / OSRM',distance_km:2,duration_min:3,geometry:{type:'LineString',coordinates:[[0,0],[1,1]]}}}}/>);
 const frame=screen.getByRole('group',{name:/Kortområde/})
 const before=container.querySelector('circle')!.getAttribute('cx')
 fireEvent.keyDown(frame,{key:'ArrowRight'})
 expect(container.querySelector('circle')!.getAttribute('cx')).not.toBe(before)
 frame.getBoundingClientRect=()=>({width:300,height:300,x:0,y:0,left:0,top:0,right:300,bottom:300,toJSON:()=>({})})
 const panned=container.querySelector('circle')!.getAttribute('cx')
 fireEvent.pointerDown(frame,{button:0,clientX:100,clientY:100})
 fireEvent.pointerMove(frame,{clientX:120,clientY:100})
 fireEvent.pointerUp(frame)
 expect(container.querySelector('circle')!.getAttribute('cx')).not.toBe(panned)
 fireEvent.click(screen.getByRole('button',{name:'Vis alle steder'}))
 expect(container.querySelector('circle')).toHaveAttribute('cx',before)
 for(const pair of container.querySelector('polyline')!.getAttribute('points')!.split(' ')) {
  for(const n of pair.split(',').map(Number)){expect(n).toBeGreaterThanOrEqual(20);expect(n).toBeLessThanOrEqual(280)}
 }
 expect(container.querySelector('img')).toBeNull()
})

import {describe,it,expect} from 'vitest'
import {parseRouteData,projectCoordinate} from './nativeMapModel'
describe('provider geometry',()=>{
 const good={provider:'osrm',profile:'driving',geometry_status:'available',attribution:'OSM / OSRM',distance_km:2,duration_min:3,geometry:{type:'LineString',coordinates:[[12,55],[12.1,55.1]]}}
 it('retains exact supported provider geometry',()=>expect(parseRouteData(good)?.geometry.coordinates).toEqual(good.geometry.coordinates))
 it('rejects unsupported, absent and invalid geometry',()=>{
  for(const raw of [{...good,profile:'walking'},{...good,geometry_status:'missing'},{...good,distance_km:NaN},{...good,geometry:{type:'LineString',coordinates:[[181,0],[12,55]]}}])expect(parseRouteData(raw)).toBeNull()
 })
 it('projects equator and clamps poles without nonfinite output',()=>{
  expect(projectCoordinate(0,0)).toEqual([.5,.5]);expect(projectCoordinate(180,90).every(Number.isFinite)).toBe(true)
 })
})

import {fitMapView,visibleMapTiles,mapPosition,panMapView} from './nativeMapModel'
it('fits markers across the antimeridian without a world-spanning chord',()=>{
 const view=fitMapView([[179.8,20],[-179.8,20.1]])
 expect(view.zoom).toBeGreaterThan(7)
 const a=mapPosition(179.8,20,view),b=mapPosition(-179.8,20.1,view)
 expect(Math.abs(a[0]-b[0])).toBeLessThan(260)
 expect(a.every(Number.isFinite)).toBe(true)
})
it('only enumerates intersecting tiles, wraps longitude and bounds polar rows',()=>{
 for(const zoom of [0,1,8,18]){
  const tiles=visibleMapTiles({x:.999,y:0,zoom})
  expect(tiles.length).toBeLessThanOrEqual(9)
  for(const t of tiles){expect(t.y).toBeGreaterThanOrEqual(0);expect(t.y).toBeLessThan(2**zoom);expect(t.x).toBeGreaterThanOrEqual(0);expect(t.x).toBeLessThan(2**zoom);expect(t.url).toMatch(/^https:\/\/tile.openstreetmap.org\//)}
 }
})
it('keeps panning and fit finite for singleton and polar coordinates',()=>{
 const view=fitMapView([[0,90]])
 expect(view.zoom).toBeLessThanOrEqual(18)
 const moved=panMapView(view,1e9,-1e9)
 expect(moved.x).toBeGreaterThanOrEqual(0);expect(moved.x).toBeLessThan(1)
 expect(moved.y).toBeGreaterThanOrEqual(0);expect(moved.y).toBeLessThanOrEqual(1)
})

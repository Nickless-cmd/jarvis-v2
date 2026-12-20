import {afterEach,expect,it} from 'vitest'
import {cleanup,fireEvent,render,screen} from '@testing-library/react'
import {BilledeFlade,GalleriFlade,YoutubeFlade,VendekortFlade} from './NativeMedia'
afterEach(cleanup)
it('reserves media space and offers truthful failure/retry without replacing the frame',()=>{
 const {container}=render(<BilledeFlade spec={{type:'image',title:'Kilde',src:'https://example.com/a.png',alt:'Måling',caption:'Kilde A'}} />)
 const frame=container.querySelector('.native-media-frame')
 fireEvent.error(screen.getByAltText('Måling'))
 expect(screen.getByRole('status')).toHaveTextContent('kunne ikke')
 fireEvent.click(screen.getByRole('button',{name:'Prøv billedet igen'}))
 expect(container.querySelector('.native-media-frame')).toBe(frame)
 fireEvent.load(screen.getByAltText('Måling'))
 expect(screen.queryByText('Indlæser billede…')).not.toBeInTheDocument()
})
it('keeps gallery navigation local and resets loading for the selected image',()=>{
 render(<GalleriFlade spec={{type:'carousel',title:'Kilder',items:[{label:'A',src:'https://example.com/a.png',detail:''},{label:'B',src:'https://example.com/b.png',detail:''}]}} />)
 fireEvent.click(screen.getByRole('button',{name:'Næste'}))
 expect(screen.getByAltText('B')).toHaveAttribute('src','https://example.com/b.png')
 expect(screen.getByText('2 / 2')).toBeInTheDocument()
})
it('does not contact an external video provider until the user chooses playback',()=>{
 const {container}=render(<YoutubeFlade spec={{type:'youtube',title:'Forklaring',videoId:'abcdefghijk',caption:'Kilde'}} />)
 expect(container.querySelector('iframe')).toBeNull()
 fireEvent.click(screen.getByRole('button',{name:/Indlæs video/}))
 expect(container.querySelector('iframe')).toHaveAttribute('src','https://www.youtube-nocookie.com/embed/abcdefghijk?rel=0')
 expect(screen.getByText(/Afspilning kan ikke bekræftes/)).toBeInTheDocument()
})
it('supports a local flashcard session with reveal, feedback and bounded progression',()=>{
 render(<VendekortFlade spec={{type:'flashcard',title:'Enheder',front:'A',back:'1',cards:[{front:'A',back:'1'},{front:'B',back:'2'}]}} />)
 fireEvent.click(screen.getByRole('button',{name:/A/}))
 fireEvent.click(screen.getByRole('button',{name:'Jeg vidste det'}))
 expect(screen.getByText('1 af 2 gennemgået')).toBeInTheDocument()
 expect(screen.getByRole('button',{name:/B/})).toBeInTheDocument()
 fireEvent.click(screen.getByRole('button',{name:/B/}))
 fireEvent.click(screen.getByRole('button',{name:'Øv igen'}))
 expect(screen.getByText(/Session færdig/)).toBeInTheDocument()
})
it('does not load OSM tiles through ordinary image or gallery surfaces',()=>{
 for(const src of ['https://tile.openstreetmap.org/0/0/0.png','//tile.openstreetmap.org/0/0/0.png']) {
  const {container,unmount}=render(<><BilledeFlade spec={{type:'image',title:'Kort',src,alt:'Kort',caption:''}}/><GalleriFlade spec={{type:'carousel',title:'Kort',items:[{label:'Kort',detail:'',src}]}}/></>)
  expect(container.querySelector('img')).toBeNull();unmount()
 }
})
